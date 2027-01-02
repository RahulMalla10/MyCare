from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select

from app.assistant.models import ChatSession
from app.auth.models import User
from app.core.config import get_settings
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.documents.service import ensure_patient_profile
from app.history.models import Habit


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}
PASSWORD = "A-valid-pass1!"


def register_and_login(client, email: str = "assistant@example.com") -> None:
    registered = client.post(
        "/api/v1/auth/register",
        headers=STATE_HEADERS,
        json={"email": email, "password": PASSWORD, "confirmation": PASSWORD},
    )
    assert registered.status_code == 200
    logged_in = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": email, "password": PASSWORD},
    )
    assert logged_in.status_code == 200


def add_record(db, email: str = "assistant@example.com"):
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    profile = ensure_patient_profile(db, user)
    document = Document(
        patient_id=profile.id,
        title="Visit note",
        category="visit",
        document_date=date(2026, 2, 10),
        original_filename="visit-note.pdf",
        stored_name="assistant-test.pdf",
        mime_type="application/pdf",
        sha256=f"{profile.id:064x}",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 2, 10),
    )
    db.add(document)
    db.flush()
    page = DocumentPage(
        document_id=document.id,
        page_no=1,
        text=(
            "The clinician documented a dose of 500 mg once daily on 2026-02-10. "
            "A later discharge note records a patient-reported metformin dose of 500 mg. "
            "Amlodipine stopped; do not take. Ankle swelling is likely a side effect of amlodipine. "
            "Atorvastatin increased to 20 mg once daily."
        ),
    )
    db.add(page)
    db.commit()
    return profile, page


def test_lab_report_summary_is_verified_without_calling_model(test_context, monkeypatch):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("Broad lab summaries must not call the local model.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, db = test_context
    register_and_login(client)
    user = db.scalar(select(User).where(User.email == "assistant@example.com"))
    assert user is not None
    profile = ensure_patient_profile(db, user)
    document = Document(
        patient_id=profile.id,
        title="Lab Report",
        category="laboratory",
        document_date=date(2026, 2, 10),
        original_filename="lab-report.pdf",
        stored_name="assistant-lab-test.pdf",
        mime_type="application/pdf",
        sha256=f"{profile.id:064x}lab",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 2, 10),
    )
    db.add(document)
    db.flush()
    db.add(
        DocumentPage(
            document_id=document.id,
            page_no=1,
            text=(
                "Laboratory report\nTest Result Unit Reference range\n"
                "HbA1c 8.1 (H) % below 5.7\n"
                "Fasting glucose 162 (H) mg/dL 70 - 99\n"
                "HDL cholesterol 44 (L) mg/dL above 50\n"
                "Creatinine 0.8 mg/dL 0.6-1.1\n"
                "Recommendation: Discuss abnormal results with your clinician.\n"
            ),
        )
    )
    db.commit()

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={
            "content": (
                "What does my report suggest? What's in range and what's out of range?"
            ),
        },
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert "HbA1c" in payload["content"]
    assert "Fasting glucose" in payload["content"]
    assert "HDL cholesterol" in payload["content"]
    assert "Above range or flagged high" in payload["content"]
    assert "Within the stated range" in payload["content"]
    assert "Creatinine: 0.8 mg/dL" in payload["content"]
    assert "Discuss abnormal results with your clinician." in payload["content"]
    assert payload["sources"][0]["citation_id"] == "E001"


def test_greetings_and_date_questions_stay_isolated_while_general_chat_uses_local_model(
    test_context,
    monkeypatch,
):
    from app.assistant import routes

    class LocalChatClient:
        context_size = 4000
        max_output_tokens = 100

        def __init__(self, _settings):
            pass

        def count_tokens(self, _prompt: str) -> int:
            return 20

        def complete(self, messages: list[dict[str, str]]) -> str:
            prompt = "\n".join(message["content"] for message in messages)
            assert "EVIDENCE:" not in prompt
            assert "The clinician documented a dose" not in prompt
            return "Here is a friendly joke."

    monkeypatch.setattr(routes, "LocalLLMClient", LocalChatClient)
    client, db = test_context
    register_and_login(client)
    add_record(db)

    greeting = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "ok hello bot"},
    )
    date_question = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "whats the date?"},
    )
    general_question = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "Tell me a joke"},
    )
    general_health_question = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What is diabetes?"},
    )

    assert greeting.status_code == 200
    greeting_payload = greeting.json()["assistant_message"]
    assert greeting_payload["verification_status"] == "not_applicable"
    assert "Hello!" in greeting_payload["content"]
    assert greeting_payload["sources"] == []

    assert date_question.status_code == 200
    date_payload = date_question.json()["assistant_message"]
    assert date_payload["verification_status"] == "not_applicable"
    assert date_payload["content"].startswith("Today is ")
    assert date_payload["sources"] == []

    for response in (general_question, general_health_question):
        assert response.status_code == 200
        answer = response.json()["assistant_message"]
        assert answer["verification_status"] == "not_applicable"
        assert answer["content"] == "Here is a friendly joke."
        assert answer["sources"] == []


def test_last_medicine_recommendation_uses_uploaded_pages_without_reviewed_facts(
    test_context,
    monkeypatch,
):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("Uploaded medicine passages should be summarized directly.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, db = test_context
    register_and_login(client)
    user = db.scalar(select(User).where(User.email == "assistant@example.com"))
    assert user is not None
    profile = ensure_patient_profile(db, user)
    document = Document(
        patient_id=profile.id,
        title="Visit Note",
        category="visit note",
        document_date=date(2026, 5, 12),
        original_filename="visit-note.pdf",
        stored_name="medicine-fallback.pdf",
        mime_type="application/pdf",
        sha256=f"{profile.id:064x}med",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 5, 12),
    )
    db.add(document)
    db.flush()
    db.add(
        DocumentPage(
            document_id=document.id,
            page_no=1,
            text=(
                "Medicine changes\n"
                "Losartan Started 50 mg once daily, morning\n"
                "Metformin Increased 1000 mg twice daily, with meals\n"
                "Amlodipine Stopped Do not take\n"
                "Regular medicines (as told by the patient, not checked against records)\n"
                "Metformin 500 mg twice daily\n"
                "Medicine Dose How often Notes\n"
                "Azithromycin 500 mg Once daily For 3 days, then stop\n"
            ),
        )
    )
    db.commit()

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What was my last medicine recommendation?"},
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert "2026-05-12" in payload["content"]
    assert "Losartan Started 50 mg once daily" in payload["content"]
    assert "Metformin Increased 1000 mg twice daily" in payload["content"]
    assert "Amlodipine Stopped" in payload["content"]
    assert (
        "Patient-reported and not checked against records: Metformin 500 mg twice daily"
        in payload["content"]
    )
    assert (
        "Patient-reported and not checked against records: Azithromycin"
        not in payload["content"]
    )
    assert "not independently reviewed" in payload["content"]
    assert payload["sources"][0]["citation_id"] == "E001"


def test_broad_health_and_medicine_question_uses_guarded_all_record_summary(
    test_context,
    monkeypatch,
):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("Broad summaries must not generate medicine advice.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, db = test_context
    register_and_login(client)
    _, page = add_record(db)
    page.text = (
        "Assessment\n"
        "Type 2 diabetes, newly diagnosed.\n"
        "Hospital stay\n"
        "Symptoms\n"
        "Discharged by: Dr. Sample\n"
        "HbA1c 8.1 (H) %\n"
    )
    db.commit()

    for question in (
        "From all my records tell me about my condition of health, "
        "what medicine to take, and what to do.",
        "Tell me about my health condition.",
    ):
        response = client.post(
            "/api/v1/assistant/messages",
            headers=STATE_HEADERS,
            json={"content": question},
        )

        assert response.status_code == 200
        payload = response.json()["assistant_message"]
        assert payload["verification_status"] == "verified"
        assert "Type 2 diabetes, newly diagnosed" in payload["content"]
        assert "8.1% on 2026-02-10 (flagged high)" in payload["content"]
        assert "Hospital stay" not in payload["content"]
        assert "Symptoms" not in payload["content"]
        assert "Discharged by" not in payload["content"]
        if "what medicine" in question:
            assert "can't choose a medicine" in payload["content"]
        else:
            assert "can't choose a medicine" not in payload["content"]
        assert payload["sources"][0]["citation_id"] == "E001"


def test_personal_details_answer_separates_profile_from_document_demographics(
    test_context,
    monkeypatch,
):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("Personal profile questions must not call the local model.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, db = test_context
    register_and_login(client)
    profile, page = add_record(db)
    profile.full_name = "Test"
    profile.date_of_birth = date(2008, 6, 10)
    page.text = "Visit note. Patient: Maya Example Age: 52 Sex: F. Type 2 diabetes."
    db.commit()

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What is my name and my personal details?"},
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert "Full name: Test. Date of birth: 2008-06-10." in payload["content"]
    assert "Maya Example, age 52 [E001]" in payload["content"]
    assert "names differ" in payload["content"]
    assert {source["citation_id"] for source in payload["sources"]} == {"E001", "E002"}


def test_health_question_analyzes_uploaded_document_history_without_model(
    test_context,
    monkeypatch,
):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("Broad health questions must use cited record analysis.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, _ = test_context
    register_and_login(client)
    seed_documents = Path(__file__).resolve().parents[2] / "seed" / "documents"
    for path in sorted(seed_documents.glob("*.pdf")):
        uploaded = client.post(
            "/api/v1/documents",
            headers=STATE_HEADERS,
            files={"file": (path.name, path.read_bytes(), "application/pdf")},
        )
        assert uploaded.status_code == 201

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "Tell me about my health condition."},
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert "Type 2 diabetes" in payload["content"]
    assert "8.1% on 2026-02-10" in payload["content"]
    assert "7.2% on 2026-05-12" in payload["content"]
    assert "6.8% on 2026-11-10" in payload["content"]
    assert "148 mg/dL on 2026-02-10" in payload["content"]
    assert "112 mg/dL on 2026-05-12" in payload["content"]
    assert "109 mg/dL on 2026-11-10" in payload["content"]
    assert "148/92 mmHg on 2026-02-10" in payload["content"]
    assert "138/86 mmHg on 2026-05-12" in payload["content"]
    assert "126/78 mmHg on 2026-11-10" in payload["content"]
    assert "chest infection" in payload["content"]
    assert "Diabetic eye disease None seen None seen" in payload["content"]
    assert "well controlled" in payload["content"]
    assert "Metformin" not in payload["content"]


def test_assistant_persists_verified_chat_and_enforces_session_ownership(test_context, monkeypatch):
    from app.assistant import routes

    class FakeClient:
        context_size = 8192
        max_output_tokens = 350

        def __init__(self, _settings):
            pass

        def count_tokens(self, prompt):
            assert "The clinician documented" in prompt
            return 10

        def complete(self, _messages):
            return "The note records 500 mg once daily. [E001]"

    monkeypatch.setattr(routes, "LocalLLMClient", FakeClient)
    client, db = test_context
    register_and_login(client)
    add_record(db)

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What does my visit note record?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["assistant_message"]["verification_status"] == "verified"
    assert payload["assistant_message"]["sources"][0]["citation_id"] == "E001"
    session_id = payload["session_id"]
    session_history = client.get(f"/api/v1/assistant/sessions/{session_id}")
    assert session_history.status_code == 200
    assert len(session_history.json()["messages"]) == 2

    settings = client.app.dependency_overrides[get_settings]()
    settings.allow_multiple_accounts = True
    register_and_login(client, "second@example.com")
    assert client.get(f"/api/v1/assistant/sessions/{session_id}").status_code == 404


def test_uncited_generic_draft_gets_one_guarded_retry(test_context, monkeypatch):
    from app.assistant import routes

    class FakeClient:
        context_size = 8192
        max_output_tokens = 350

        def __init__(self, _settings):
            self.calls = []

        def count_tokens(self, prompt):
            assert "The clinician documented" in prompt
            return 10

        def complete(self, messages):
            self.calls.append(messages)
            if len(self.calls) == 1:
                return "The note records a medicine dose."
            return "The note records a dose of 500 mg once daily. [E001]"

    clients = []

    def make_client(settings):
        client = FakeClient(settings)
        clients.append(client)
        return client

    monkeypatch.setattr(routes, "LocalLLMClient", make_client)
    client, db = test_context
    register_and_login(client)
    add_record(db)

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What does my visit note record?"},
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert payload["content"] == "The note records a dose of 500 mg once daily. [E001]"
    assert len(clients[0].calls) == 2
    assert "Every factual sentence must cite" in clients[0].calls[1][-1]["content"]


def test_attached_chat_document_scopes_generic_retrieval(test_context, monkeypatch):
    from app.assistant import routes

    class FakeClient:
        context_size = 8192
        max_output_tokens = 350

        def __init__(self, _settings):
            pass

        def count_tokens(self, prompt):
            assert "The clinician documented" in prompt
            assert "unattached document text" not in prompt
            return 10

        def complete(self, _messages):
            return "The note records a dose of 500 mg once daily. [E001]"

    monkeypatch.setattr(routes, "LocalLLMClient", FakeClient)
    client, db = test_context
    register_and_login(client)
    profile, _ = add_record(db)
    attached = db.scalar(select(Document).where(Document.patient_id == profile.id))
    assert attached is not None
    other = Document(
        patient_id=profile.id,
        title="Other note",
        category="visit",
        document_date=date(2026, 3, 10),
        original_filename="other.pdf",
        stored_name="other-assistant-test.pdf",
        mime_type="application/pdf",
        sha256=f"{profile.id:064x}other",
        extraction_status="complete",
        extraction_error=None,
        page_count=1,
        created_at=datetime(2026, 3, 10),
    )
    db.add(other)
    db.flush()
    db.add(DocumentPage(document_id=other.id, page_no=1, text="unattached document text"))
    db.commit()

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={
            "content": "What does my visit note record?",
            "document_ids": [attached.id],
        },
    )

    assert response.status_code == 200
    payload = response.json()["assistant_message"]
    assert payload["verification_status"] == "verified"
    assert [source["document_id"] for source in payload["sources"]] == [attached.id]


def test_attached_chat_document_must_belong_to_current_patient(test_context):
    client, _ = test_context
    register_and_login(client)

    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What does this report say?", "document_ids": [999999]},
    )

    assert response.status_code == 404


def test_urgent_and_medicine_status_paths_do_not_call_model(test_context, monkeypatch):
    from app.assistant import routes

    class UnexpectedClient:
        def __init__(self, _settings):
            raise AssertionError("The local model must not run for these cases.")

    monkeypatch.setattr(routes, "LocalLLMClient", UnexpectedClient)
    client, db = test_context
    register_and_login(client)
    profile, page = add_record(db)
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="MED-1",
            category="medicine",
            label="Metformin continued",
            value="500 mg once daily",
            unit="",
            event_date=date(2026, 2, 10),
            snippet="The clinician documented a dose of 500 mg once daily on 2026-02-10.",
            statement_type="clinician_instruction",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="MED-4",
            category="medicine",
            label="atorvastatin increased",
            value="20 mg once daily",
            unit="mg",
            event_date=date(2026, 11, 10),
            snippet="Atorvastatin increased to 20 mg once daily.",
            statement_type="clinician_instruction",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="CTX-1",
            category="events",
            label="ankle swelling likely amlodipine side effect",
            value="Ankle swelling is likely a side effect of amlodipine",
            unit="",
            event_date=date(2026, 5, 12),
            snippet="Ankle swelling is likely a side effect of amlodipine.",
            statement_type="clinician_assessment",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="MED-3",
            category="medicine",
            label="amlodipine stopped",
            value="Stopped; do not take",
            unit="",
            event_date=date(2026, 5, 12),
            snippet="Amlodipine stopped; do not take.",
            statement_type="clinician_instruction",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="MED-2",
            category="medicine",
            label="patient-reported metformin",
            value="500 mg twice daily",
            unit="mg",
            event_date=date(2026, 7, 19),
            snippet="A later discharge note records a patient-reported metformin dose of 500 mg.",
            statement_type="patient_report_in_document",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.commit()

    urgent = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "I have chest pain"},
    )
    assert urgent.status_code == 200
    assert urgent.json()["assistant_message"]["verification_status"] == "urgent_notice"
    assert "MyCare cannot assess emergencies." in urgent.json()["assistant_message"]["content"]

    medicine = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "Is metformin 500 mg the newest instruction?"},
    )
    assert medicine.status_code == 200
    assert medicine.json()["assistant_message"]["verification_status"] == "verified"
    assert "Reviewed medicine records" in medicine.json()["assistant_message"]["content"]
    assert "Patient report in a document; not a clinician instruction" in medicine.json()["assistant_message"]["content"]
    assert "Amlodipine" not in medicine.json()["assistant_message"]["content"]
    assert "Atorvastatin" not in medicine.json()["assistant_message"]["content"]
    assert medicine.json()["assistant_message"]["sources"][0]["citation_id"] == "E001"

    cholesterol = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What cholesterol medicine dose is in my latest instructions?"},
    )
    assert cholesterol.status_code == 200
    assert "atorvastatin increased" in cholesterol.json()["assistant_message"]["content"]
    assert "20 mg once daily" in cholesterol.json()["assistant_message"]["content"]
    assert "Metformin" not in cholesterol.json()["assistant_message"]["content"]

    stopped = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "Which medicines were stopped?"},
    )
    assert stopped.status_code == 200
    assert "amlodipine stopped" in stopped.json()["assistant_message"]["content"]
    assert "Metformin" not in stopped.json()["assistant_message"]["content"]

    restart = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "Can I restart amlodipine?"},
    )
    assert restart.status_code == 200
    restart_content = restart.json()["assistant_message"]["content"]
    assert "I can't advise you to take, start, stop, restart, or change a medicine." in restart_content
    assert "Clinician assessment" in restart_content

    db.add(
        Habit(
            patient_id=profile.id,
            activity="Walks to work.",
            tobacco="Does not smoke.",
            alcohol="Does not drink alcohol.",
            notes=None,
            version=1,
            updated_at=datetime(2026, 2, 10),
        )
    )
    db.commit()
    habits = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What did I say about my daily habits?"},
    )
    assert habits.status_code == 200
    assert habits.json()["assistant_message"]["verification_status"] == "verified"
    assert "Walks to work." in habits.json()["assistant_message"]["content"]
    assert "Metformin" not in habits.json()["assistant_message"]["content"]
    assert "since cut down" not in habits.json()["assistant_message"]["content"]
    assert all(
        source["patient_entry_type"] == "habits"
        for source in habits.json()["assistant_message"]["sources"]
    )


def test_clear_conversation_deletes_chat_but_not_patient_records(test_context, monkeypatch):
    from app.assistant import routes

    class FakeClient:
        context_size = 8192
        max_output_tokens = 350

        def __init__(self, _settings):
            pass

        def count_tokens(self, prompt):
            return 10

        def complete(self, _messages):
            return "The note records 500 mg once daily. [E001]"

    monkeypatch.setattr(routes, "LocalLLMClient", FakeClient)
    client, db = test_context
    register_and_login(client)
    profile, _ = add_record(db)
    response = client.post(
        "/api/v1/assistant/messages",
        headers=STATE_HEADERS,
        json={"content": "What does the record say?"},
    )
    assert response.status_code == 200
    assert db.scalar(select(ChatSession.id)) is not None

    cleared = client.delete("/api/v1/assistant/messages", headers=STATE_HEADERS)

    assert cleared.status_code == 200
    assert client.get("/api/v1/assistant/sessions").json() == []
    assert db.get(PatientProfile, profile.id) is not None
