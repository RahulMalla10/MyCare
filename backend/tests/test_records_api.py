import json
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

import pytest

from app.auth.models import User
from app.core.config import Settings
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.history.models import DoctorVisit, HistoryEntry, PatientMedicine
from app.records import document_analysis


PASSWORD = "A-valid-pass1!"
STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}


def _register_and_login(client) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        headers=STATE_HEADERS,
        json={"email": "first@example.com", "password": PASSWORD, "confirmation": PASSWORD},
    )
    assert registered.status_code == 200
    logged_in = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "first@example.com", "password": PASSWORD},
    )
    assert logged_in.status_code == 200


def _add_document_fact(
    db,
    patient_id: int,
    *,
    fact_id: str,
    category: str,
    label: str,
    value: str,
    review_status: str = "reviewed",
) -> int:
    document = Document(
        patient_id=patient_id,
        title=f"{label} document",
        category="laboratory",
        document_date=date(2026, 4, 10),
        original_filename=f"{fact_id}.pdf",
        stored_name=f"{fact_id}.pdf",
        mime_type="application/pdf",
        sha256=f"{len(fact_id):064x}",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 4, 10),
    )
    db.add(document)
    db.flush()
    page = DocumentPage(document_id=document.id, page_no=1, text=f"{label}: {value}")
    db.add(page)
    db.flush()
    db.add(
        Fact(
            patient_id=patient_id,
            page_id=page.id,
            fact_id=fact_id,
            category=category,
            label=label,
            value=value,
            unit="",
            event_date=date(2026, 4, 10),
            snippet=f"{label}: {value}",
            statement_type="measured_result",
            source_type="DOCUMENT_EXTRACTED",
            review_status=review_status,
        )
    )
    return document.id


def test_patient_records_returns_empty_without_creating_a_profile(test_context):
    client, db = test_context
    assert client.get("/api/v1/patient-records").status_code == 401
    _register_and_login(client)

    response = client.get("/api/v1/patient-records")

    assert response.status_code == 200
    assert response.json() == {
        "profile": None,
        "document_count": 0,
        "facts": [],
        "history_entries": [],
        "patient_medicines": [],
        "doctor_visits": [],
    }
    assert db.query(PatientProfile).count() == 0


def test_patient_records_include_only_owned_reviewed_facts_with_source(test_context):
    client, db = test_context
    _register_and_login(client)
    profile_response = client.get("/api/v1/profile")
    profile_id = profile_response.json()["id"]
    owner = db.scalar(select(User).where(User.email == "first@example.com"))
    assert owner is not None

    other_user = User(
        email="other@example.com",
        password_hash="not-used",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(other_user)
    db.flush()
    other_profile = PatientProfile(
        user_id=other_user.id,
        full_name="Other patient",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(other_profile)
    db.flush()

    own_document_id = _add_document_fact(
        db,
        profile_id,
        fact_id="OWN-LAB-1",
        category="lab",
        label="HbA1c",
        value="7.2%",
    )
    _add_document_fact(
        db,
        profile_id,
        fact_id="OWN-PENDING",
        category="lab",
        label="Unreviewed result",
        value="999",
        review_status="pending",
    )
    _add_document_fact(
        db,
        other_profile.id,
        fact_id="OTHER-LAB-1",
        category="lab",
        label="Private result",
        value="123",
    )
    db.add(
        HistoryEntry(
            patient_id=profile_id,
            kind="allergy",
            title="Pollen",
            details="Patient reported",
            start_date=None,
            end_date=None,
            created_at=datetime(2026, 4, 10),
            updated_at=datetime(2026, 4, 10),
        )
    )
    db.add(
        PatientMedicine(
            patient_id=profile_id,
            name="Example medicine",
            strength="10 mg",
            frequency="As reported",
            still_taking=True,
            created_at=datetime(2026, 4, 10),
            updated_at=datetime(2026, 4, 10),
        )
    )
    db.add(
        DoctorVisit(
            patient_id=profile_id,
            institution_name="City Clinic",
            doctor_name="Dr. Lee",
            visit_date=date.today() - timedelta(days=2),
            follow_up_needed=True,
            follow_up_date=date.today() + timedelta(days=7),
            follow_up_notes="Bring results",
            created_at=datetime(2026, 4, 10),
            updated_at=datetime(2026, 4, 10),
        )
    )
    db.commit()

    response = client.get("/api/v1/patient-records")

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_count"] == 2
    assert [fact["fact_id"] for fact in payload["facts"]] == ["OWN-LAB-1"]
    assert payload["facts"][0]["source"] == {
        "document_id": own_document_id,
        "document_title": "HbA1c document",
        "document_date": "2026-04-10",
        "page_no": 1,
    }
    assert payload["history_entries"][0]["title"] == "Pollen"
    assert payload["history_entries"][0]["source_type"] == "PATIENT_ENTERED"
    assert payload["patient_medicines"][0]["name"] == "Example medicine"
    assert payload["doctor_visits"][0]["follow_up_date"] == (
        date.today() + timedelta(days=7)
    ).isoformat()


def test_local_document_analysis_scans_all_owned_pages_without_saving_facts(
    test_context,
    monkeypatch: pytest.MonkeyPatch,
):
    client, db = test_context
    assert client.post(
        "/api/v1/patient-records/analyze-documents",
        headers=STATE_HEADERS,
    ).status_code == 401
    _register_and_login(client)
    profile_id = client.get("/api/v1/profile").json()["id"]

    source_pages = [
        ("Lab report A", "Date: 10 Feb 2026. HbA1c 7.2% (H)."),
        ("Clinic report B", "Result date: 2026-10-11. Weight 72 kg."),
    ]
    document_ids = []
    for index, (title, text) in enumerate(source_pages, start=1):
        document = Document(
            patient_id=profile_id,
            title=title,
            category="unknown",
            document_date=None,
            original_filename=f"report-{index}.pdf",
            stored_name=f"report-{index}.pdf",
            mime_type="application/pdf",
            sha256=f"{index:064x}",
            extraction_status="complete",
            extraction_error=None,
            page_count=1,
            created_at=datetime(2026, 4, 10),
        )
        db.add(document)
        db.flush()
        document_ids.append(document.id)
        db.add(DocumentPage(document_id=document.id, page_no=1, text=text))

    foreign_user = User(
        email="foreign@example.com",
        password_hash="not-used",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(foreign_user)
    db.flush()
    foreign_profile = PatientProfile(
        user_id=foreign_user.id,
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(foreign_profile)
    db.flush()
    foreign_document = Document(
        patient_id=foreign_profile.id,
        title="Private report",
        category="laboratory",
        document_date=None,
        original_filename="private.pdf",
        stored_name="private.pdf",
        mime_type="application/pdf",
        sha256=f"{3:064x}",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 4, 10),
    )
    db.add(foreign_document)
    db.flush()
    db.add(DocumentPage(
        document_id=foreign_document.id,
        page_no=1,
        text="HbA1c 999% private result.",
    ))
    db.commit()

    prompts: list[str] = []

    class FakeClient:
        context_size = 4000
        max_output_tokens = 100

        def __init__(self, _settings):
            pass

        def count_tokens(self, prompt: str) -> int:
            return 20

        def complete(
            self,
            messages: list[dict[str, str]],
            *,
            response_format: dict[str, object] | None = None,
        ) -> str:
            assert response_format is not None
            assert response_format.get("type") == "json_schema"
            prompt = messages[1]["content"]
            prompts.append(prompt)
            results = []
            if "HbA1c 7.2% (H)" in prompt:
                results.append({
                    "document_id": document_ids[0],
                    "page_no": 1,
                    "category": "laboratory",
                    "label": "HbA1c",
                    "value": "7.2%",
                    "unit": "%",
                    "quote": "Date: 10 Feb 2026. HbA1c 7.2% (H).",
                    "date_quote": "10 Feb 2026",
                })
            if "Weight 72 kg." in prompt:
                results.append({
                    "document_id": document_ids[1],
                    "page_no": 1,
                    "category": "measurement",
                    "label": "Weight",
                    "value": "72",
                    "unit": "kg",
                    "quote": "Result date: 2026-10-11. Weight 72 kg.",
                    "date_quote": "2026-10-11",
                })
            return json.dumps({"results": results})

    monkeypatch.setattr(document_analysis, "LocalLLMClient", FakeClient)
    response = client.post(
        "/api/v1/patient-records/analyze-documents",
        headers=STATE_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["documents_scanned"] == 2
    assert payload["pages_scanned"] == 2
    assert len(prompts) == 2
    assert [result["event_date"] for result in payload["results"]] == [
        "2026-02-10",
        "2026-10-11",
    ]
    assert all("Private report" not in prompt and "999%" not in prompt for prompt in prompts)
    assert db.query(Fact).count() == 0
    assert client.get("/api/v1/patient-records").json()["facts"] == []


def test_local_document_analysis_splits_long_pages_without_duplicate_results(
    test_context,
    monkeypatch: pytest.MonkeyPatch,
):
    client, db = test_context
    _register_and_login(client)
    profile_id = client.get("/api/v1/profile").json()["id"]
    first_quote = "Date: 10 Feb 2026. HbA1c 7.2%."
    second_quote = "Date: 10 Aug 2026. HbA1c 6.9%."
    text = f"{first_quote}\n{'educational text ' * 500}\n{second_quote}"
    document = Document(
        patient_id=profile_id,
        title="Long laboratory report",
        category="laboratory",
        document_date=None,
        original_filename="long-report.pdf",
        stored_name="long-report.pdf",
        mime_type="application/pdf",
        sha256=f"{4:064x}",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 4, 10),
    )
    db.add(document)
    db.flush()
    document_id = document.id
    db.add(DocumentPage(document_id=document.id, page_no=1, text=text))
    db.commit()

    class FakeClient:
        context_size = 1200
        max_output_tokens = 350

        def __init__(self, _settings):
            pass

        def count_tokens(self, prompt: str) -> int:
            return len(prompt) // 4

        def complete(
            self,
            messages: list[dict[str, str]],
            *,
            response_format: dict[str, object] | None = None,
        ) -> str:
            assert response_format is not None
            assert response_format.get("type") == "json_schema"
            prompt = messages[1]["content"]
            results = []
            for quote, value, date_quote in (
                (first_quote, "7.2%", "10 Feb 2026"),
                (second_quote, "6.9%", "10 Aug 2026"),
            ):
                if quote in prompt:
                    results.append({
                        "document_id": document_id,
                        "page_no": 1,
                        "category": "laboratory",
                        "label": "HbA1c",
                        "value": value,
                        "unit": "%",
                        "quote": quote,
                        "date_quote": date_quote,
                    })
            return json.dumps({"results": results})

    monkeypatch.setattr(document_analysis, "LocalLLMClient", FakeClient)
    response = client.post(
        "/api/v1/patient-records/analyze-documents",
        headers=STATE_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["pages_scanned"] == 1
    assert [result["value"] for result in payload["results"]] == ["7.2%", "6.9%"]
    assert [result["event_date"] for result in payload["results"]] == [
        "2026-02-10",
        "2026-08-10",
    ]


def test_health_results_use_labeled_report_date_but_not_birth_date(
    test_context,
    monkeypatch: pytest.MonkeyPatch,
):
    client, db = test_context
    _register_and_login(client)
    profile_id = client.get("/api/v1/profile").json()["id"]
    document = Document(
        patient_id=profile_id,
        title="Laboratory report",
        category="laboratory",
        document_date=date(2027, 1, 1),
        original_filename="laboratory-report.pdf",
        stored_name="laboratory-report.pdf",
        mime_type="application/pdf",
        sha256=f"{5:064x}",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2027, 1, 1),
    )
    db.add(document)
    db.flush()
    db.add(DocumentPage(
        document_id=document.id,
        page_no=1,
        text=(
            "Report date: 2027-01-01. Date of birth: 1980-02-03. "
            "Urine albumin/creatinine 18 mg/g ratio. Potassium 4.1 mmol/L. "
            "Admitted 2026-07-17. Discharged 2026-07-19. "
            "Measurement On admission At discharge Temperature 38.7 C 36.9 C. "
            "Visit comparison Today May 2026 Blood pressure 126/78 mmHg 138/86 mmHg."
        ),
    ))
    db.commit()

    class FakeClient:
        context_size = 4000
        max_output_tokens = 100

        def __init__(self, _settings):
            pass

        def count_tokens(self, _prompt: str) -> int:
            return 20

        def complete(
            self,
            _messages: list[dict[str, str]],
            *,
            response_format: dict[str, object] | None = None,
        ) -> str:
            assert response_format is not None
            assert response_format.get("type") == "json_schema"
            return json.dumps({"results": [
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "laboratory",
                    "label": "Urine albumin/creatinine ratio",
                    "value": "18",
                    "unit": "mg/g",
                    "quote": "Urine albumin/creatinine 18 mg/g ratio.",
                    "date_quote": "1980-02-03",
                },
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "laboratory",
                    "label": "Potassium",
                    "value": "4.1",
                    "unit": "mmol/L",
                    "quote": "Potassium 4.1 mmol/L.",
                    "date_quote": "2027-01-01",
                },
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "measurement",
                    "label": "Temperature on admission",
                    "value": "38.7",
                    "unit": "C",
                    "quote": "On admission At discharge Temperature 38.7 C 36.9 C.",
                    "date_quote": "2027-01-01",
                },
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "measurement",
                    "label": "Temperature at discharge",
                    "value": "36.9",
                    "unit": "C",
                    "quote": "On admission At discharge Temperature 38.7 C 36.9 C.",
                    "date_quote": "2027-01-01",
                },
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "measurement",
                    "label": "Blood pressure May 2026",
                    "value": "138/86",
                    "unit": "mmHg",
                    "quote": "Today May 2026 Blood pressure 126/78 mmHg 138/86 mmHg.",
                    "date_quote": "May 2026",
                },
                {
                    "document_id": document.id,
                    "page_no": 1,
                    "category": "measurement",
                    "label": "Blood pressure Today",
                    "value": "126/78",
                    "unit": "mmHg",
                    "quote": "Today May 2026 Blood pressure 126/78 mmHg 138/86 mmHg.",
                    "date_quote": "2027-01-01",
                },
            ]})

    monkeypatch.setattr(document_analysis, "LocalLLMClient", FakeClient)
    response = client.post(
        "/api/v1/patient-records/analyze-documents",
        headers=STATE_HEADERS,
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["results"]) == 6
    assert payload["results"][0]["label"] == "Urine albumin/creatinine ratio"
    assert payload["results"][0]["event_date"] is None
    assert payload["results"][0]["date_quote"] is None
    assert payload["results"][1]["label"] == "Potassium"
    assert payload["results"][1]["event_date"] == "2027-01-01"
    assert payload["results"][1]["date_quote"] == "2027-01-01"
    assert payload["results"][2]["label"] == "Temperature on admission"
    assert payload["results"][2]["event_date"] == "2026-07-17"
    assert payload["results"][2]["date_quote"] == "2026-07-17"
    assert payload["results"][3]["label"] == "Temperature at discharge"
    assert payload["results"][3]["event_date"] == "2026-07-19"
    assert payload["results"][3]["date_quote"] == "2026-07-19"
    assert payload["results"][4]["event_date"] is None
    assert payload["results"][4]["date_quote"] == "May 2026"
    assert payload["results"][5]["label"] == "Blood pressure 2027-01-01"
    assert payload["results"][5]["event_date"] == "2027-01-01"
    assert payload["results"][5]["date_quote"] == "2027-01-01"
    assert payload["unverified_result_count"] == 0


def test_table_results_keep_contextual_columns_attached_to_their_values():
    discharge_source = (
        "Admitted 2026-07-17. Discharged 2026-07-19.\n"
        "Measurement On admission At discharge\n"
        "Temperature 38.7 C 36.9 C\n"
        "Blood pressure 118/74 mmHg 128/80 mmHg"
    )
    admission_quote = document_analysis._table_quote_for_result(
        discharge_source,
        "Temperature on admission",
        "38.7",
        "C",
    )
    discharge_quote = document_analysis._table_quote_for_result(
        discharge_source,
        "Temperature at discharge",
        "36.9",
        "C",
    )

    assert admission_quote is not None
    assert discharge_quote is not None
    assert "On admission" in admission_quote
    assert "At discharge" in discharge_quote
    assert document_analysis._table_quote_for_result(
        discharge_source,
        "Temperature at discharge",
        "38.7",
        "C",
    ) is None
    assert document_analysis._table_context_date(
        discharge_source,
        "Temperature on admission",
    ) == "2026-07-17"
    assert document_analysis._table_context_date(
        discharge_source,
        "Temperature at discharge",
    ) == "2026-07-19"

    comparison_source = (
        "Date: 2026-11-10.\n"
        "Measurement Today May 2026\n"
        "Blood pressure 126/78 mmHg 138/86 mmHg"
    )
    current_quote = document_analysis._table_quote_for_result(
        comparison_source,
        "Blood pressure Today",
        "126/78",
        "mmHg",
    )
    earlier_quote = document_analysis._table_quote_for_result(
        comparison_source,
        "Blood pressure May 2026",
        "138/86",
        "mmHg",
    )
    assert current_quote is not None
    assert earlier_quote is not None
    assert document_analysis._table_context_date(comparison_source, "Blood pressure Today") == "2026-11-10"
    assert document_analysis._table_context_date(comparison_source, "Blood pressure May 2026") == "May 2026"
    assert document_analysis._table_quote_for_result(
        comparison_source,
        "Blood pressure May 2026",
        "126/78",
        "mmHg",
    ) is None
    assert document_analysis._table_result_context(
        comparison_source,
        "Blood pressure Today",
        '{"126/78"}',
        "mmHg",
    ) == (current_quote, "126/78")

    eye_source = "Date: 2026-08-02.\nRight eye Left eye\nDistance vision 6/9 6/6"
    assert document_analysis._table_quote_for_result(
        eye_source,
        "Distance vision (Right eye)",
        "6/9",
        "",
    ) is not None
    assert document_analysis._table_quote_for_result(
        eye_source,
        "Distance vision (Left eye)",
        "6/6",
        "",
    ) is not None


def test_document_analysis_progress_streams_backend_stages(test_context, monkeypatch):
    client, _ = test_context
    assert client.post(
        "/api/v1/patient-records/analyze-documents/progress",
        headers=STATE_HEADERS,
    ).status_code == 401
    _register_and_login(client)

    def fake_analysis(db, user, settings, progress_callback=None):
        assert progress_callback is not None
        progress_callback("preparing_documents", 0, 1)
        progress_callback("reading_chunks", 0, 2)
        progress_callback("checking_sources", 1, 2)
        progress_callback("finalizing", 2, 2)
        return document_analysis.PatientDocumentAnalysisResponse(
            documents_scanned=1,
            pages_scanned=2,
            results=[],
        )

    monkeypatch.setattr("app.records.routes.analyze_patient_documents", fake_analysis)
    response = client.post(
        "/api/v1/patient-records/analyze-documents/progress",
        headers=STATE_HEADERS,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert [event["stage"] for event in events if event["type"] == "progress"] == [
        "preparing_documents",
        "reading_chunks",
        "checking_sources",
        "finalizing",
    ]
    assert events[-1]["data"]["pages_scanned"] == 2


def test_document_analysis_reports_work_completed_by_the_backend(
    test_context,
    monkeypatch: pytest.MonkeyPatch,
):
    client, db = test_context
    _register_and_login(client)
    profile_id = client.get("/api/v1/profile").json()["id"]
    _add_document_fact(
        db,
        profile_id,
        fact_id="PROGRESS-LAB-1",
        category="laboratory",
        label="HbA1c",
        value="7.2%",
    )
    user = db.scalar(select(User).where(User.email == "first@example.com"))
    assert user is not None

    class FakeClient:
        context_size = 4000
        max_output_tokens = 100

        def __init__(self, _settings):
            pass

        def count_tokens(self, _prompt: str) -> int:
            return 20

        def complete(self, _messages, *, response_format=None) -> str:
            assert response_format is not None
            return '{"results":[]}'

    monkeypatch.setattr(document_analysis, "LocalLLMClient", FakeClient)
    progress = []

    result = document_analysis.analyze_patient_documents(
        db,
        user,
        Settings(assistant_auto_start=False),
        progress_callback=lambda stage, current, total: progress.append((stage, current, total)),
    )

    assert result.documents_scanned == 1
    assert result.pages_scanned == 1
    assert progress == [
        ("preparing_documents", 0, 0),
        ("preparing_documents", 1, 1),
        ("reading_chunks", 0, 1),
        ("checking_sources", 1, 1),
        ("finalizing", 1, 1),
    ]


def test_incomplete_model_json_is_retried_in_smaller_page_batches():
    pages = [
        (
            DocumentPage(document_id=1, page_no=1, text="HbA1c 7.2%."),
            Document(id=1, title="Lab A"),
        ),
        (
            DocumentPage(document_id=2, page_no=1, text="Weight 72 kg."),
            Document(id=2, title="Visit B"),
        ),
    ]

    class FakeClient:
        calls = 0

        def complete(
            self,
            messages: list[dict[str, str]],
            *,
            response_format: dict[str, object] | None = None,
        ) -> str:
            assert response_format is not None
            assert response_format.get("type") == "json_schema"
            self.calls += 1
            prompt = messages[1]["content"]
            if 'document_id="1"' in prompt and 'document_id="2"' in prompt:
                return '{"results":[{"truncated":'
            if "HbA1c 7.2%." in prompt:
                return json.dumps({"results": [{
                    "document_id": 1,
                    "page_no": 1,
                    "category": "laboratory",
                    "label": "HbA1c",
                    "value": "7.2%",
                    "unit": "%",
                    "quote": "HbA1c 7.2%.",
                    "date_quote": None,
                }]})
            return json.dumps({"results": [{
                "document_id": 2,
                "page_no": 1,
                "category": "measurement",
                "label": "Weight",
                "value": "72",
                "unit": "kg",
                "quote": "Weight 72 kg.",
                "date_quote": None,
            }]})

    client = FakeClient()
    results, unverified_count = document_analysis._extract_batch_results(client, pages)

    assert client.calls == 3
    assert [result.label for result in results] == ["HbA1c", "Weight"]
    assert unverified_count == 0


def test_invalid_candidate_does_not_discard_other_extracted_results():
    valid_result = {
        "document_id": 1,
        "page_no": 1,
        "category": "measurement",
        "label": "Temperature",
        "value": "38.7",
        "unit": "C",
        "quote": "Temperature 38.7 C.",
    }

    class FakeClient:
        def complete(self, _messages, *, response_format=None) -> str:
            assert response_format is not None
            assert response_format.get("type") == "json_schema"
            return json.dumps({"results": [
                valid_result,
                {**valid_result, "label": "Temperature (fever)", "unsupported": True},
                {**valid_result, "label": "Oxygen level", "value": "92", "unit": "%"},
            ]})

    page = DocumentPage(document_id=1, page_no=1, text="Temperature 38.7 C. Oxygen level 92%.")
    document = Document(id=1, title="Discharge summary")
    results, unverified_count = document_analysis._extract_batch_results(
        FakeClient(),
        [(page, document)],
    )

    assert [result.label for result in results] == ["Temperature", "Oxygen level"]
    assert unverified_count == 1
