import io
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import User
from app.core.config import Settings
from app.core.db import Base
from app.documents.extraction import (
    DocumentValidationError,
    extract_document,
    validate_document,
)
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.documents.service import (
    ReviewedFactImportError,
    ensure_patient_profile,
    import_reviewed_facts,
    ingest_document,
    load_demo_documents,
)


@pytest.fixture
def document_context(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    settings = Settings(
        database_url="sqlite://",
        document_storage_dir=tmp_path / "documents",
        seed_document_dir=tmp_path / "seed",
        reviewed_facts_path=tmp_path / "facts.json",
        max_document_bytes=20 * 1024 * 1024,
        max_document_pages=100,
        max_image_pixels=40_000_000,
        tesseract_command="tesseract",
    )
    try:
        yield db, settings, session_factory
    finally:
        db.close()
        engine.dispose()


def add_profile(db: Session, email: str) -> PatientProfile:
    user = User(
        email=email,
        password_hash="$argon2id$test",
        failed_count=0,
        is_active=True,
        created_at=datetime.utcnow(),
    )
    db.add(user)
    db.flush()
    return ensure_patient_profile(db, user)


def make_text_image() -> bytes:
    image = Image.new("RGB", (1400, 260), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 72)
    except OSError:
        font = ImageFont.load_default(size=72)
    draw.text((40, 60), "Patient record 2026", fill="black", font=font)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_imports_seed_pdfs_and_validates_reviewed_fact_pages(document_context):
    db, settings, _ = document_context
    profile = add_profile(db, "demo@example.com")
    repository_seed = Path(__file__).resolve().parents[2] / "seed" / "documents"
    settings.reviewed_facts_path = (
        Path(__file__).resolve().parents[2] / "prototype" / "data" / "facts.json"
    )

    for path in sorted(repository_seed.glob("*.pdf")):
        data = path.read_bytes()
        ingest_document(db, profile.id, path.name, data, settings)

    added, skipped = import_reviewed_facts(db, profile.id, settings.reviewed_facts_path)
    assert added == 62
    assert skipped == 0
    assert db.scalar(select(func.count(Document.id))) == 10
    assert db.scalar(select(func.count(DocumentPage.id))) == 10
    assert db.scalar(select(func.count(Fact.id))) == 62

    added, skipped = import_reviewed_facts(db, profile.id, settings.reviewed_facts_path)
    assert added == 0
    assert skipped == 62


def test_reimported_document_is_idempotent_and_owned_by_profile(document_context):
    db, settings, _ = document_context
    first_profile = add_profile(db, "first@example.com")
    second_profile = add_profile(db, "second@example.com")
    source = Path(__file__).resolve().parents[2] / "seed/documents/01_visit_note_2026-02-10.pdf"
    data = source.read_bytes()

    first, was_added = ingest_document(db, first_profile.id, source.name, data, settings)
    again, was_added_again = ingest_document(db, first_profile.id, source.name, data, settings)
    other_owner, was_added_for_other = ingest_document(db, second_profile.id, source.name, data, settings)

    assert was_added is True
    assert was_added_again is False
    assert was_added_for_other is True
    assert first.id == again.id
    assert first.patient_id != other_owner.patient_id
    assert first.stored_name != source.name
    assert (settings.document_storage_dir / first.stored_name).is_file()


def test_rejects_mismatched_file_and_oversized_upload(document_context):
    _, settings, _ = document_context
    with pytest.raises(DocumentValidationError, match="extension"):
        validate_document(b"%PDF-1.7\n", "record.jpg", settings)

    settings.max_document_bytes = 5
    with pytest.raises(DocumentValidationError, match="larger"):
        validate_document(b"%PDF-1.7\n", "record.pdf", settings)


def test_extracts_jpeg_png_and_scanned_pdf_with_local_ocr(document_context):
    _, settings, _ = document_context
    if not shutil.which(settings.tesseract_command):
        pytest.skip("Tesseract is not installed.")

    png = make_text_image()
    assert validate_document(png, "record.png", settings) == "image/png"
    image_result = extract_document(png, "image/png", settings)
    assert image_result.status == "complete"
    assert "patient" in image_result.pages[0].casefold()

    image = Image.open(io.BytesIO(png)).convert("RGB")
    jpeg_output = io.BytesIO()
    image.save(jpeg_output, format="JPEG")
    jpeg = jpeg_output.getvalue()
    assert validate_document(jpeg, "record.jpeg", settings) == "image/jpeg"
    jpeg_result = extract_document(jpeg, "image/jpeg", settings)
    assert jpeg_result.status == "complete"
    assert "patient" in jpeg_result.pages[0].casefold()

    pdf_output = io.BytesIO()
    image.save(pdf_output, format="PDF", resolution=150)
    scanned_pdf = pdf_output.getvalue()
    assert validate_document(scanned_pdf, "scan.pdf", settings) == "application/pdf"
    pdf_result = extract_document(scanned_pdf, "application/pdf", settings)
    assert pdf_result.status == "complete"
    assert "patient" in pdf_result.pages[0].casefold()


def test_ocr_unavailable_is_recorded_as_failed(document_context):
    _, settings, _ = document_context
    settings.tesseract_command = "missing-local-ocr-tool"
    result = extract_document(make_text_image(), "image/png", settings)
    assert result.status == "failed"
    assert result.error is not None
    assert "install Tesseract" in result.error


def test_rejects_seed_fact_when_page_evidence_does_not_match(document_context, tmp_path):
    db, settings, _ = document_context
    profile = add_profile(db, "demo@example.com")
    source = Path(__file__).resolve().parents[2] / "seed/documents/01_visit_note_2026-02-10.pdf"
    ingest_document(db, profile.id, source.name, source.read_bytes(), settings)
    bad_facts = tmp_path / "bad-facts.json"
    bad_facts.write_text(
        '[{"id":"FX","category":"allergy","label":"allergy","value":"invented",'
        '"unit":"","event_date":"2026-02-10","document":"01_visit_note_2026-02-10.pdf",'
        '"page":1,"snippet":"This phrase is not on the page.","statement_type":"patient_record",'
        '"source_type":"DOCUMENT_EXTRACTED","review_status":"reviewed"}]',
        encoding="utf-8",
    )

    with pytest.raises(ReviewedFactImportError, match="does not match"):
        import_reviewed_facts(db, profile.id, bad_facts)


def test_demo_loader_is_repeatable(document_context, monkeypatch, capsys):
    db, settings, session_factory = document_context
    profile = add_profile(db, "demo@example.com")
    db.commit()
    repository_root = Path(__file__).resolve().parents[2]
    settings.seed_document_dir = repository_root / "seed" / "documents"
    settings.reviewed_facts_path = repository_root / "prototype" / "data" / "facts.json"

    import app.core.db as database

    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(database, "init_db", lambda: None)

    assert load_demo_documents("demo@example.com", settings) == 0
    first_output = capsys.readouterr().out
    assert "Documents added: 10; already present: 0" in first_output
    assert "Reviewed facts added: 62; already present: 0" in first_output

    assert load_demo_documents("demo@example.com", settings) == 0
    second_output = capsys.readouterr().out
    assert "Documents added: 0; already present: 10" in second_output
    assert "Reviewed facts added: 0; already present: 62" in second_output


def test_blank_scanned_image_is_marked_no_text(document_context):
    _, settings, _ = document_context
    if not shutil.which(settings.tesseract_command):
        pytest.skip("Tesseract is not installed.")
    output = io.BytesIO()
    Image.new("RGB", (500, 200), "white").save(output, format="PNG")

    result = extract_document(output.getvalue(), "image/png", settings)

    assert result.status == "no_text"
