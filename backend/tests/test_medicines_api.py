from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.documents.models import Document, DocumentPage, Fact


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}
PASSWORD = "A-valid-pass1!"
PRESCRIPTION_PDF = (
    Path(__file__).resolve().parents[2]
    / "seed"
    / "documents"
    / "03_prescription_2026-02-24.pdf"
)

MEDICINE_FACTS = (
    ("F04", "metformin started", "500 mg twice daily", "2026-02-10", "clinician_instruction"),
    ("F05", "amlodipine started", "5 mg once daily", "2026-02-10", "clinician_instruction"),
    ("F13", "atorvastatin started", "10 mg once daily at night", "2026-02-24", "clinician_instruction"),
    ("F14", "metformin continued", "500 mg twice daily", "2026-02-24", "clinician_instruction"),
    ("F15", "amlodipine continued", "5 mg once daily", "2026-02-24", "clinician_instruction"),
    ("F18", "amlodipine stopped", "Stopped; do not take", "2026-05-12", "clinician_instruction"),
    ("F19", "losartan started", "50 mg once daily, morning", "2026-05-12", "clinician_instruction"),
    ("F20", "metformin increased", "1000 mg twice daily, with meals", "2026-05-12", "clinician_instruction"),
    ("F21", "atorvastatin unchanged", "10 mg once daily, at night", "2026-05-12", "clinician_instruction"),
    ("F31", "patient-reported metformin", "500 mg twice daily", "2026-07-19", "patient_report_in_document"),
    ("F32", "patient-reported losartan", "50 mg once daily", "2026-07-19", "patient_report_in_document"),
    ("F33", "azithromycin course", "500 mg once daily for 3 days, then stop", "2026-07-19", "clinician_instruction"),
    ("F38", "atorvastatin increased", "20 mg once daily at night", "2026-11-10", "clinician_instruction"),
    (
        "F39",
        "May doses continued",
        "Continue all other regular medicines at the doses set on 2026-05-12",
        "2026-11-10",
        "clinician_instruction",
    ),
)


def register_and_login(client: TestClient, email: str = "medicines@example.com") -> None:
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


def add_reviewed_medicine_facts(db: Session, patient_id: int) -> None:
    documents_by_date: dict[str, tuple[Document, DocumentPage]] = {}
    for fact_id, label, value, event_date, statement_type in MEDICINE_FACTS:
        if event_date not in documents_by_date:
            parsed_date = date.fromisoformat(event_date)
            document = Document(
                patient_id=patient_id,
                title=f"Clinical record {event_date}",
                category="visit",
                document_date=parsed_date,
                original_filename=f"clinical-record-{event_date}.pdf",
                stored_name=f"test-{event_date}.pdf",
                mime_type="application/pdf",
                sha256=f"{len(documents_by_date) + 1:064x}",
                extraction_status="complete",
                extraction_error=None,
                page_count=1,
                created_at=datetime.combine(parsed_date, datetime.min.time()),
            )
            db.add(document)
            db.flush()
            page = DocumentPage(document_id=document.id, page_no=1, text=f"{label}: {value}")
            db.add(page)
            db.flush()
            documents_by_date[event_date] = (document, page)

        _, page = documents_by_date[event_date]
        db.add(
            Fact(
                patient_id=patient_id,
                page_id=page.id,
                fact_id=fact_id,
                category="medicine",
                label=label,
                value=value,
                unit="",
                event_date=date.fromisoformat(event_date),
                snippet=f"{label}: {value}",
                statement_type=statement_type,
                source_type="DOCUMENT_EXTRACTED",
                review_status="reviewed",
            )
        )
    db.commit()


@pytest.fixture
def seeded_medicines(test_context):
    client, db = test_context
    register_and_login(client)
    profile = client.get("/api/v1/profile")
    assert profile.status_code == 200
    add_reviewed_medicine_facts(db, profile.json()["id"])
    return client, db


def find_medicine(payload: dict, name: str) -> dict:
    return next(item for item in payload["medicines"] if item["name"].casefold() == name.casefold())


def test_t_med_1_latest_metformin_instruction_and_patient_conflict_remain_visible(seeded_medicines):
    client, _ = seeded_medicines

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    metformin = find_medicine(response.json(), "metformin")
    assert metformin["status"] == "current"
    assert metformin["needs_confirmation"] is True
    assert metformin["latest_instruction"]["fact_id"] == "F20"
    assert metformin["latest_instruction"]["value"] == "1000 mg twice daily, with meals"
    assert any(
        report["fact_id"] == "F31" and report["value"] == "500 mg twice daily"
        for report in metformin["patient_reports"]
    )


def test_t_med_2_amlodipine_stop_instruction_sets_discontinued_status(seeded_medicines):
    client, _ = seeded_medicines

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    amlodipine = find_medicine(response.json(), "amlodipine")
    assert amlodipine["status"] == "discontinued"
    assert amlodipine["latest_instruction"]["fact_id"] == "F18"
    assert amlodipine["latest_instruction"]["value"] == "Stopped; do not take"


def test_t_med_3_atorvastatin_history_preserves_old_strength(seeded_medicines):
    client, _ = seeded_medicines

    response = client.get("/api/v1/medicines")
    assert response.status_code == 200
    atorvastatin = find_medicine(response.json(), "atorvastatin")
    assert atorvastatin["status"] == "current"
    assert atorvastatin["latest_instruction"]["fact_id"] == "F38"
    assert atorvastatin["latest_instruction"]["value"] == "20 mg once daily at night"
    assert any(item["fact_id"] == "F13" for item in atorvastatin["instruction_history"])

    strip_check = client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Atorvastatin", "strength": "10 mg"},
    )
    assert strip_check.status_code == 200
    assert strip_check.json()["verdict"] == "old_strength"


def test_t_med_4_completed_azithromycin_course_is_historical(seeded_medicines):
    client, _ = seeded_medicines

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    azithromycin = find_medicine(response.json(), "azithromycin")
    assert azithromycin["status"] == "historical"
    assert azithromycin["latest_instruction"]["fact_id"] == "F33"
    assert azithromycin["course_end_date"] == "2026-07-22"

    strip_check = client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Azithromycin", "strength": "500 mg"},
    )
    assert strip_check.status_code == 200
    assert strip_check.json()["verdict"] == "course_finished"


def test_t_med_5_patient_entered_medicine_does_not_change_document_status(seeded_medicines):
    client, _ = seeded_medicines
    saved = client.post(
        "/api/v1/my-medicines",
        headers=STATE_HEADERS,
        json={
            "name": "Metformin",
            "strength": "500 mg",
            "frequency": "Twice daily",
            "still_taking": True,
        },
    )
    assert saved.status_code == 201

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    payload = response.json()
    metformin = find_medicine(payload, "metformin")
    assert metformin["latest_instruction"]["fact_id"] == "F20"
    assert metformin["latest_instruction"]["value"] == "1000 mg twice daily, with meals"
    assert payload["patient_medicines"][0]["strength"] == "500 mg"
    assert any(item["name"] == "Metformin" for item in payload["comparison"]["different"])


def test_t_med_6_old_metformin_strip_returns_current_check_without_advice(seeded_medicines):
    client, _ = seeded_medicines

    response = client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Metformin", "strength": "500 mg"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["verdict"] == "current_check"
    assert payload["medicine"]["latest_instruction"]["fact_id"] == "F20"
    assert "safe" not in payload["message"].casefold()
    assert "take" not in payload["message"].casefold()


def test_same_date_conflicting_clinician_instructions_remain_visible(seeded_medicines):
    client, db = seeded_medicines
    page = db.scalar(
        select(DocumentPage)
        .join(Document, DocumentPage.document_id == Document.id)
        .where(Document.document_date == date(2026, 5, 12))
    )
    assert page is not None
    db.add(
        Fact(
            patient_id=page.document.patient_id,
            page_id=page.id,
            fact_id="F20-CONFLICT",
            category="medicine",
            label="metformin reduced",
            value="500 mg twice daily",
            unit="mg",
            event_date=date(2026, 5, 12),
            snippet="Metformin reduced to 500 mg twice daily.",
            statement_type="clinician_instruction",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.commit()

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    metformin = find_medicine(response.json(), "metformin")
    assert metformin["status"] == "uncertain"
    assert metformin["needs_confirmation"] is True
    assert {item["fact_id"] for item in metformin["instruction_history"]} >= {
        "F20",
        "F20-CONFLICT",
    }
    strip_check = client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Metformin", "strength": "500 mg"},
    )
    assert strip_check.status_code == 200
    assert strip_check.json()["verdict"] == "current_check"


def test_patient_report_after_stop_flags_confirmation_without_changing_status(seeded_medicines):
    client, db = seeded_medicines
    page = db.scalar(
        select(DocumentPage)
        .join(Document, DocumentPage.document_id == Document.id)
        .where(Document.document_date == date(2026, 7, 19))
    )
    assert page is not None
    db.add(
        Fact(
            patient_id=page.document.patient_id,
            page_id=page.id,
            fact_id="F18-REPORT",
            category="medicine",
            label="patient-reported amlodipine",
            value="5 mg once daily",
            unit="mg",
            event_date=date(2026, 7, 19),
            snippet="Amlodipine 5 mg once daily",
            statement_type="patient_report_in_document",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.commit()

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    amlodipine = find_medicine(response.json(), "amlodipine")
    assert amlodipine["status"] == "discontinued"
    assert amlodipine["needs_confirmation"] is True
    assert any(item["fact_id"] == "F18-REPORT" for item in amlodipine["patient_reports"])


def test_medicine_endpoints_require_authentication(test_context):
    client, _ = test_context

    assert client.get("/api/v1/medicines").status_code == 401
    assert client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Metformin", "strength": "500 mg"},
    ).status_code == 401


def test_medicine_records_are_scoped_to_the_authenticated_patient(seeded_medicines):
    client, _ = seeded_medicines
    client.app.dependency_overrides[get_settings]().allow_multiple_accounts = True
    register_and_login(client, "second@example.com")

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    assert response.json()["medicines"] == []


def test_newly_uploaded_prescription_shows_unreviewed_medicine_mentions(test_context):
    client, db = test_context
    register_and_login(client)
    uploaded = client.post(
        "/api/v1/documents",
        headers=STATE_HEADERS,
        files={
            "file": (
                PRESCRIPTION_PDF.name,
                PRESCRIPTION_PDF.read_bytes(),
                "application/pdf",
            )
        },
    )
    assert uploaded.status_code == 201
    assert db.scalars(select(Fact)).all() == []

    response = client.get("/api/v1/medicines")

    assert response.status_code == 200
    payload = response.json()
    assert payload["medicines"] == []
    mention_names = {item["name"].casefold() for item in payload["unreviewed_mentions"]}
    assert {"atorvastatin", "metformin", "amlodipine"} <= mention_names
    assert "ldl cholesterol" not in mention_names
    atorvastatin = next(
        item for item in payload["unreviewed_mentions"]
        if item["name"].casefold() == "atorvastatin"
    )
    assert "10 mg" in atorvastatin["excerpt"]
    assert atorvastatin["source"]["document_id"] == uploaded.json()["id"]

    strip_check = client.post(
        "/api/v1/medicines/check",
        headers=STATE_HEADERS,
        json={"name": "Atorvastatin", "strength": "10 mg"},
    )
    assert strip_check.status_code == 200
    assert strip_check.json()["verdict"] == "not_found"
