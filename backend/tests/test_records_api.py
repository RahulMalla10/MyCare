from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.auth.models import User
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.history.models import DoctorVisit, HistoryEntry, PatientMedicine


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
