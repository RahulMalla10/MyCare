from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.documents.extraction import DocumentValidationError
from app.documents.models import Document
from app.documents.schemas import (
    DocumentDetailResponse,
    DocumentBulkDelete,
    DocumentFactResponse,
    DocumentListItem,
    DocumentPageResponse,
    DocumentUploadResponse,
    DocumentUpdate,
)
from app.documents.service import (
    count_reviewed_facts_for_document,
    delete_patient_document,
    delete_patient_documents,
    ensure_patient_profile,
    get_patient_document,
    get_patient_document_detail,
    get_patient_profile,
    ingest_document,
    list_patient_documents,
    replace_patient_document_file,
    update_patient_document,
)

router = APIRouter(prefix="/api/v1", tags=["documents"])


def _get_user(request: Request, db: Session, settings: Settings) -> User:
    return get_authenticated_user(request, db, settings)


def _list_item(document: Document, reviewed_fact_count: int) -> DocumentListItem:
    return DocumentListItem.model_validate(document).model_copy(
        update={"reviewed_fact_count": reviewed_fact_count}
    )


@router.get("/documents", response_model=list[DocumentListItem])
def list_documents(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[DocumentListItem]:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    if not profile:
        return []
    return [
        _list_item(document, reviewed_fact_count)
        for document, reviewed_fact_count in list_patient_documents(db, profile.id)
    ]


@router.post("/documents", response_model=DocumentUploadResponse, status_code=201)
def upload_document(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentUploadResponse:
    user = _get_user(request, db, settings)
    filename = file.filename or ""
    try:
        data = file.file.read(settings.max_document_bytes + 1)
    finally:
        file.file.close()

    if len(data) > settings.max_document_bytes:
        limit_mb = settings.max_document_bytes // (1024 * 1024)
        raise ApiError(413, f"File exceeds the {limit_mb} MB limit.")

    profile = ensure_patient_profile(db, user)
    try:
        document, added = ingest_document(
            db,
            profile.id,
            filename,
            data,
            settings,
        )
    except DocumentValidationError as error:
        raise ApiError(422, str(error)) from error

    response.status_code = 201 if added else 200
    reviewed_fact_count = count_reviewed_facts_for_document(db, profile.id, document.id)
    return DocumentUploadResponse(
        **_list_item(document, reviewed_fact_count).model_dump(),
        already_present=not added,
    )


@router.put("/documents/{document_id}/file", response_model=DocumentListItem)
def replace_document_file(
    document_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentListItem:
    user = _get_user(request, db, settings)
    filename = file.filename or ""
    try:
        data = file.file.read(settings.max_document_bytes + 1)
    finally:
        file.file.close()
    if len(data) > settings.max_document_bytes:
        limit_mb = settings.max_document_bytes // (1024 * 1024)
        raise ApiError(413, f"File exceeds the {limit_mb} MB limit.")

    profile = get_patient_profile(db, user.id)
    if profile is None:
        raise ApiError(404, "Document not found.")
    try:
        document = replace_patient_document_file(
            db,
            profile.id,
            document_id,
            filename,
            data,
            settings,
        )
    except DocumentValidationError as error:
        raise ApiError(422, str(error)) from error
    return _list_item(
        document,
        count_reviewed_facts_for_document(db, profile.id, document.id),
    )


@router.get("/documents/{document_id}", response_model=DocumentDetailResponse)
def read_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDetailResponse:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    detail = (
        get_patient_document_detail(db, profile.id, document_id)
        if profile
        else None
    )
    if not detail:
        raise ApiError(404, "Document not found.")

    document, pages, fact_rows, reviewed_fact_count = detail
    return DocumentDetailResponse(
        **_list_item(document, reviewed_fact_count).model_dump(),
        pages=[DocumentPageResponse.model_validate(page) for page in pages],
        facts=[
            DocumentFactResponse(
                fact_id=fact.fact_id,
                category=fact.category,
                label=fact.label,
                value=fact.value,
                unit=fact.unit,
                event_date=fact.event_date,
                page_no=page_no,
                snippet=fact.snippet,
                statement_type=fact.statement_type,
                source_type=fact.source_type,
                review_status=fact.review_status,
            )
            for fact, page_no in fact_rows
        ],
        summary_available=reviewed_fact_count > 0,
    )


@router.put("/documents/{document_id}", response_model=DocumentListItem)
def write_document(
    document_id: int,
    update: DocumentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentListItem:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    if profile is None:
        raise ApiError(404, "Document not found.")
    document = update_patient_document(db, profile.id, document_id, update)
    return _list_item(document, count_reviewed_facts_for_document(db, profile.id, document.id))


@router.delete("/documents/{document_id}")
def remove_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    if profile is None:
        raise ApiError(404, "Document not found.")
    delete_patient_document(db, profile.id, document_id, settings)
    return {"status": "deleted"}


@router.delete("/documents")
def remove_documents(
    payload: DocumentBulkDelete,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str | int]:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    if profile is None:
        raise ApiError(404, "One or more documents were not found.")
    deleted_count = delete_patient_documents(
        db,
        profile.id,
        payload.document_ids,
        settings,
    )
    return {"status": "deleted", "deleted_count": deleted_count}


@router.get("/documents/{document_id}/file")
def read_document_file(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    user = _get_user(request, db, settings)
    profile = get_patient_profile(db, user.id)
    document = (
        get_patient_document(db, profile.id, document_id)
        if profile
        else None
    )
    if not document:
        raise ApiError(404, "Document not found.")

    if not document.stored_name or Path(document.stored_name).name != document.stored_name:
        raise ApiError(404, "Document file is unavailable.")
    storage_root = settings.document_storage_dir.resolve()
    file_path = (storage_root / document.stored_name).resolve()
    if file_path.parent != storage_root:
        raise ApiError(404, "Document file is unavailable.")
    if not file_path.is_file():
        raise ApiError(404, "Document file is unavailable.")
    return FileResponse(
        file_path,
        media_type=document.mime_type,
        headers={
            "Content-Disposition": "inline",
            "X-Content-Type-Options": "nosniff",
        },
    )
