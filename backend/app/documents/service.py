from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.config import Settings
from app.core.errors import ApiError
from app.documents.extraction import (
    FILE_EXTENSIONS,
    DocumentValidationError,
    extract_document,
    normalize_evidence,
    validate_document,
)
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.documents.schemas import DocumentUpdate, ReviewedFact


class ReviewedFactImportError(ValueError):
    pass


def get_patient_profile(db: Session, user_id: int) -> PatientProfile | None:
    return db.scalar(select(PatientProfile).where(PatientProfile.user_id == user_id))


def ensure_patient_profile(db: Session, user: User) -> PatientProfile:
    profile = get_patient_profile(db, user.id)
    if profile:
        return profile
    profile = PatientProfile(user_id=user.id, created_at=datetime.now(UTC).replace(tzinfo=None))
    db.add(profile)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        profile = get_patient_profile(db, user.id)
        if profile is None:
            raise
    return profile


def _document_metadata(filename: str) -> tuple[str, str, date | None]:
    stem = Path(filename).stem
    date_match = re.search(r"\d{4}-\d{2}-\d{2}", stem)
    try:
        document_date = date.fromisoformat(date_match.group()) if date_match else None
    except ValueError:
        document_date = None
    title = re.sub(r"^\d+_", "", stem)
    title = re.sub(r"_\d{4}-\d{2}-\d{2}$", "", title)
    title = " ".join(part for part in title.replace("-", "_").split("_") if part).strip().title()
    category = title.casefold() or "unknown"
    if "lab" in category:
        category = "laboratory"
    return title or "Medical document", category, document_date


def ingest_document(
    db: Session,
    patient_id: int,
    filename: str,
    data: bytes,
    settings: Settings,
) -> tuple[Document, bool]:
    mime_type = validate_document(data, filename, settings)
    checksum = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(Document).where(Document.patient_id == patient_id, Document.sha256 == checksum)
    )
    if existing:
        return existing, False

    original_filename = Path(filename.replace("\\", "/")).name
    title, category, document_date = _document_metadata(original_filename)
    stored_name = f"{uuid4().hex}{FILE_EXTENSIONS[mime_type]}"
    settings.document_storage_dir.mkdir(parents=True, exist_ok=True)
    storage_path = settings.document_storage_dir / stored_name
    with storage_path.open("xb") as stored_file:
        stored_file.write(data)

    try:
        extraction = extract_document(data, mime_type, settings)
        document = Document(
            patient_id=patient_id,
            title=title,
            category=category,
            document_date=document_date,
            original_filename=original_filename[:255],
            stored_name=stored_name,
            mime_type=mime_type,
            sha256=checksum,
            extraction_status=extraction.status,
            extraction_error=extraction.error,
            page_count=len(extraction.pages),
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
        db.add(document)
        db.flush()
        for page_no, text in enumerate(extraction.pages, start=1):
            db.add(DocumentPage(document_id=document.id, page_no=page_no, text=text))
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        storage_path.unlink(missing_ok=True)
        raise
    return document, True


def replace_patient_document_file(
    db: Session,
    patient_id: int,
    document_id: int,
    filename: str,
    data: bytes,
    settings: Settings,
) -> Document:
    document = get_patient_document(db, patient_id, document_id)
    if document is None:
        raise ApiError(404, "Document not found.")

    mime_type = validate_document(data, filename, settings)
    checksum = hashlib.sha256(data).hexdigest()
    duplicate = db.scalar(
        select(Document.id).where(
            Document.patient_id == patient_id,
            Document.sha256 == checksum,
            Document.id != document_id,
        )
    )
    if duplicate is not None:
        raise ApiError(409, "Another document with the same contents is already in your library.")

    original_filename = Path(filename.replace("\\", "/")).name
    title, category, document_date = _document_metadata(original_filename)
    stored_name = f"{uuid4().hex}{FILE_EXTENSIONS[mime_type]}"
    settings.document_storage_dir.mkdir(parents=True, exist_ok=True)
    storage_root = settings.document_storage_dir.resolve()
    new_file = storage_root / stored_name
    if not document.stored_name or Path(document.stored_name).name != document.stored_name:
        raise ApiError(404, "Document file is unavailable.")
    old_file = (storage_root / document.stored_name).resolve()
    if old_file.parent != storage_root:
        raise ApiError(404, "Document file is unavailable.")

    with new_file.open("xb") as stored_file:
        stored_file.write(data)

    try:
        extraction = extract_document(data, mime_type, settings)
        document.pages.clear()
        db.flush()
        document.title = title
        document.category = category
        document.document_date = document_date
        document.original_filename = original_filename[:255]
        document.stored_name = stored_name
        document.mime_type = mime_type
        document.sha256 = checksum
        document.extraction_status = extraction.status
        document.extraction_error = extraction.error
        document.page_count = len(extraction.pages)
        for page_no, text in enumerate(extraction.pages, start=1):
            document.pages.append(DocumentPage(page_no=page_no, text=text))
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        new_file.unlink(missing_ok=True)
        raise

    try:
        old_file.unlink(missing_ok=True)
    except OSError as error:
        raise ApiError(500, "The document was replaced, but its previous file could not be removed.") from error
    return document


def list_patient_documents(db: Session, patient_id: int) -> list[tuple[Document, int]]:
    reviewed_fact_count = (
        select(func.count(Fact.id))
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .where(
            DocumentPage.document_id == Document.id,
            Fact.patient_id == patient_id,
            Fact.review_status == "reviewed",
            Fact.source_type == "DOCUMENT_EXTRACTED",
        )
        .correlate(Document)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Document, reviewed_fact_count)
        .where(Document.patient_id == patient_id)
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return [(document, int(count or 0)) for document, count in rows]


def count_reviewed_facts_for_document(
    db: Session,
    patient_id: int,
    document_id: int,
) -> int:
    count = db.scalar(
        select(func.count(Fact.id))
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .where(
            DocumentPage.document_id == document_id,
            Fact.patient_id == patient_id,
            Fact.review_status == "reviewed",
            Fact.source_type == "DOCUMENT_EXTRACTED",
        )
    )
    return int(count or 0)


def get_patient_document(
    db: Session,
    patient_id: int,
    document_id: int,
) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.patient_id == patient_id,
        )
    )


def update_patient_document(
    db: Session,
    patient_id: int,
    document_id: int,
    update: DocumentUpdate,
) -> Document:
    document = get_patient_document(db, patient_id, document_id)
    if document is None:
        raise ApiError(404, "Document not found.")

    document.title = update.title
    document.category = update.category
    document.document_date = update.document_date
    db.commit()
    db.refresh(document)
    return document


def delete_patient_document(
    db: Session,
    patient_id: int,
    document_id: int,
    settings: Settings,
) -> None:
    document = get_patient_document(db, patient_id, document_id)
    if document is None:
        raise ApiError(404, "Document not found.")

    storage_root = settings.document_storage_dir.resolve()
    if not document.stored_name or Path(document.stored_name).name != document.stored_name:
        raise ApiError(404, "Document file is unavailable.")
    file_path = (storage_root / document.stored_name).resolve()
    if file_path.parent != storage_root:
        raise ApiError(404, "Document file is unavailable.")

    db.delete(document)
    db.commit()
    try:
        file_path.unlink(missing_ok=True)
    except OSError as error:
        raise ApiError(500, "Document record was removed, but its stored file could not be deleted.") from error


def delete_patient_documents(
    db: Session,
    patient_id: int,
    document_ids: list[int],
    settings: Settings,
) -> int:
    documents = list(
        db.scalars(
            select(Document).where(
                Document.patient_id == patient_id,
                Document.id.in_(document_ids),
            )
        )
    )
    if len(documents) != len(document_ids):
        raise ApiError(404, "One or more documents were not found.")

    storage_root = settings.document_storage_dir.resolve()
    file_paths: list[Path] = []
    for document in documents:
        if not document.stored_name or Path(document.stored_name).name != document.stored_name:
            raise ApiError(404, "A document file is unavailable.")
        file_path = (storage_root / document.stored_name).resolve()
        if file_path.parent != storage_root:
            raise ApiError(404, "A document file is unavailable.")
        file_paths.append(file_path)

    for document in documents:
        db.delete(document)
    db.commit()

    failed_deletions = False
    for file_path in file_paths:
        try:
            file_path.unlink(missing_ok=True)
        except OSError:
            failed_deletions = True
    if failed_deletions:
        raise ApiError(
            500,
            "Document records were deleted, but one or more stored files could not be removed.",
        )
    return len(documents)


def get_patient_document_detail(
    db: Session,
    patient_id: int,
    document_id: int,
) -> tuple[Document, list[DocumentPage], list[tuple[Fact, int]], int] | None:
    document = get_patient_document(db, patient_id, document_id)
    if not document:
        return None

    pages = list(
        db.scalars(
            select(DocumentPage)
            .where(DocumentPage.document_id == document.id)
            .order_by(DocumentPage.page_no)
        )
    )
    fact_rows = list(
        db.execute(
            select(Fact, DocumentPage.page_no)
            .join(DocumentPage, Fact.page_id == DocumentPage.id)
            .where(
                DocumentPage.document_id == document.id,
                Fact.patient_id == patient_id,
            )
            .order_by(DocumentPage.page_no, Fact.fact_id)
        )
    )
    reviewed_fact_count = sum(
        1
        for fact, _ in fact_rows
        if fact.review_status == "reviewed" and fact.source_type == "DOCUMENT_EXTRACTED"
    )
    return document, pages, [(fact, page_no) for fact, page_no in fact_rows], reviewed_fact_count


def import_reviewed_facts(
    db: Session,
    patient_id: int,
    facts_path: Path,
) -> tuple[int, int]:
    try:
        raw_facts = json.loads(facts_path.read_text(encoding="utf-8"))
        facts = TypeAdapter(list[ReviewedFact]).validate_python(raw_facts)
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise ReviewedFactImportError("Reviewed fact file is missing or invalid.") from error

    documents = {
        doc.original_filename: doc
        for doc in db.scalars(select(Document).where(Document.patient_id == patient_id))
    }
    added = 0
    skipped = 0
    for fact in facts:
        if fact.source_type != "DOCUMENT_EXTRACTED" or fact.review_status != "reviewed":
            raise ReviewedFactImportError(f"Fact {fact.id} does not have reviewed document provenance.")
        document = documents.get(fact.document)
        if not document:
            raise ReviewedFactImportError(
                f"Fact {fact.id} refers to a document that has not been imported: {fact.document}"
            )
        page = db.scalar(
            select(DocumentPage).where(
                DocumentPage.document_id == document.id,
                DocumentPage.page_no == fact.page,
            )
        )
        if not page:
            raise ReviewedFactImportError(f"Fact {fact.id} refers to a missing document page.")
        if normalize_evidence(fact.snippet) not in normalize_evidence(page.text):
            raise ReviewedFactImportError(
                f"Fact {fact.id} evidence does not match page {fact.page} of {fact.document}."
            )

        existing = db.scalar(
            select(Fact).where(Fact.patient_id == patient_id, Fact.fact_id == fact.id)
        )
        if existing:
            unchanged = (
                existing.page_id == page.id
                and existing.category == fact.category
                and existing.label == fact.label
                and existing.value == fact.value
                and existing.unit == fact.unit
                and existing.event_date == fact.event_date
                and existing.snippet == fact.snippet
                and existing.statement_type == fact.statement_type
                and existing.source_type == fact.source_type
                and existing.review_status == fact.review_status
            )
            if not unchanged:
                raise ReviewedFactImportError(f"Existing fact {fact.id} differs from the approved seed fact.")
            skipped += 1
            continue

        db.add(
            Fact(
                patient_id=patient_id,
                page_id=page.id,
                fact_id=fact.id,
                category=fact.category,
                label=fact.label,
                value=fact.value,
                unit=fact.unit,
                event_date=fact.event_date,
                snippet=fact.snippet,
                statement_type=fact.statement_type,
                source_type=fact.source_type,
                review_status=fact.review_status,
            )
        )
        added += 1
    db.commit()
    return added, skipped


def load_demo_documents(email: str, settings: Settings) -> int:
    from app.core.db import SessionLocal

    db = SessionLocal()
    added_documents = 0
    skipped_documents = 0
    failed_documents = 0
    try:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if not user:
            print(f"No account found for {email}.")
            return 1
        profile = ensure_patient_profile(db, user)
        db.commit()

        pdf_paths = sorted(settings.seed_document_dir.glob("*.pdf"))
        if not pdf_paths:
            print(f"No seed PDF documents found in {settings.seed_document_dir}.")
            return 1

        for path in pdf_paths:
            try:
                document, added = ingest_document(
                    db,
                    profile.id,
                    path.name,
                    path.read_bytes(),
                    settings,
                )
                if added:
                    added_documents += 1
                else:
                    skipped_documents += 1
                if document.extraction_status == "failed":
                    failed_documents += 1
                    print(f"Extraction failed for {path.name}: {document.extraction_error}")
            except (OSError, DocumentValidationError) as error:
                failed_documents += 1
                print(f"Could not import {path.name}: {error}")

        try:
            added_facts, skipped_facts = import_reviewed_facts(
                db,
                profile.id,
                settings.reviewed_facts_path,
            )
        except ReviewedFactImportError as error:
            db.rollback()
            print(f"Reviewed facts were not imported: {error}")
            added_facts = 0
            skipped_facts = 0
            failed_documents += 1

        total_pages = db.scalar(
            select(func.count(DocumentPage.id))
            .join(Document, DocumentPage.document_id == Document.id)
            .where(Document.patient_id == profile.id)
        ) or 0
        print(f"Documents added: {added_documents}; already present: {skipped_documents}")
        print(f"Pages stored: {total_pages}")
        print(f"Reviewed facts added: {added_facts}; already present: {skipped_facts}")
        print(f"Import errors: {failed_documents}")
        return 1 if failed_documents else 0
    finally:
        db.close()
