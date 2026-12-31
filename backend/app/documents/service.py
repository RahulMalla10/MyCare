from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.config import Settings
from app.documents.extraction import (
    FILE_EXTENSIONS,
    DocumentValidationError,
    extract_document,
    normalize_evidence,
    validate_document,
)
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.documents.schemas import ReviewedFact


class ReviewedFactImportError(ValueError):
    pass


def ensure_patient_profile(db: Session, user: User) -> PatientProfile:
    profile = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
    if profile:
        return profile
    profile = PatientProfile(user_id=user.id, created_at=datetime.now(UTC).replace(tzinfo=None))
    db.add(profile)
    db.flush()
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
    from app.core.db import SessionLocal, init_db

    init_db()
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
