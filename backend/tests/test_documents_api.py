from pathlib import Path

from sqlalchemy import func, select

from app.core.config import get_settings
from app.documents.models import Document, DocumentPage, Fact, PatientProfile


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}
PASSWORD = "A-valid-pass1!"
PDF_PATH = Path(__file__).resolve().parents[2] / "seed" / "documents" / "01_visit_note_2026-02-10.pdf"


def register_and_login(client, email: str = "first@example.com") -> None:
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


def upload_pdf(client, data: bytes | None = None):
    return client.post(
        "/api/v1/documents",
        headers=STATE_HEADERS,
        files={"file": (PDF_PATH.name, data or PDF_PATH.read_bytes(), "application/pdf")},
    )


def test_upload_list_details_and_original_file(test_context):
    client, db = test_context
    assert client.get("/api/v1/documents").status_code == 401

    register_and_login(client)
    assert client.get("/api/v1/documents").json() == []

    source = PDF_PATH.read_bytes()
    uploaded = upload_pdf(client, source)
    assert uploaded.status_code == 201
    upload_result = uploaded.json()
    assert upload_result["already_present"] is False
    assert upload_result["original_filename"] == PDF_PATH.name
    assert upload_result["extraction_status"] == "complete"

    document = db.get(Document, upload_result["id"])
    assert document is not None
    profile = db.get(PatientProfile, document.patient_id)
    page = db.scalar(select(DocumentPage).where(DocumentPage.document_id == document.id))
    assert profile is not None and page is not None
    snippet = page.text[:80]
    db.add(
        Fact(
            patient_id=profile.id,
            page_id=page.id,
            fact_id="TEST-FACT-1",
            category="visit",
            label="Visit note",
            value="Recorded fact",
            unit="",
            event_date=None,
            snippet=snippet,
            statement_type="recorded",
            source_type="DOCUMENT_EXTRACTED",
            review_status="reviewed",
        )
    )
    db.commit()

    listed = client.get("/api/v1/documents")
    assert listed.status_code == 200
    assert listed.json()[0]["reviewed_fact_count"] == 1

    detail = client.get(f"/api/v1/documents/{document.id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["summary_available"] is True
    assert payload["facts"][0]["fact_id"] == "TEST-FACT-1"
    assert payload["facts"][0]["page_no"] == 1
    assert payload["facts"][0]["review_status"] == "reviewed"
    assert payload["pages"][0]["text"] == page.text

    original = client.get(f"/api/v1/documents/{document.id}/file")
    assert original.status_code == 200
    assert original.content == source
    assert original.headers["content-type"].startswith("application/pdf")
    assert original.headers["x-content-type-options"] == "nosniff"

    duplicate = upload_pdf(client, source)
    assert duplicate.status_code == 200
    assert duplicate.json()["already_present"] is True
    assert duplicate.json()["reviewed_fact_count"] == 1
    assert db.scalar(select(func.count(Document.id))) == 1


def test_document_endpoints_enforce_csrf_and_owner_isolation(test_context):
    client, db = test_context
    register_and_login(client)
    uploaded = upload_pdf(client)
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]

    csrf_rejected = client.post(
        "/api/v1/documents",
        headers={"Origin": "http://testserver"},
        files={"file": (PDF_PATH.name, PDF_PATH.read_bytes(), "application/pdf")},
    )
    assert csrf_rejected.status_code == 403

    settings = client.app.dependency_overrides[get_settings]()
    settings.allow_multiple_accounts = True
    register_and_login(client, "second@example.com")

    assert client.get("/api/v1/documents").json() == []
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 404
    assert client.get(f"/api/v1/documents/{document_id}/file").status_code == 404
    assert db.scalar(select(func.count(Document.id))) == 1


def test_upload_rejects_invalid_and_oversized_files(test_context):
    client, _ = test_context
    register_and_login(client)

    invalid = client.post(
        "/api/v1/documents",
        headers=STATE_HEADERS,
        files={"file": ("record.pdf", b"not a PDF", "application/pdf")},
    )
    assert invalid.status_code == 422

    settings = client.app.dependency_overrides[get_settings]()
    settings.max_document_bytes = 10
    oversized = upload_pdf(client)
    assert oversized.status_code == 413
