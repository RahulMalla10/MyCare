from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.documents.models import Document, DocumentPage, Fact, PatientProfile
from app.history.schemas import (
    DoctorVisitResponse,
    HistoryEntryResponse,
    PatientMedicineResponse,
    ProfileResponse,
)
from app.history.service import (
    list_doctor_visits,
    list_history_entries,
    list_patient_medicines,
)
from app.records.schemas import (
    PatientRecordFactResponse,
    PatientRecordFactSource,
    PatientRecordsResponse,
)


def get_patient_records(db: Session, user: User) -> PatientRecordsResponse:
    profile = db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
    if profile is None:
        return PatientRecordsResponse(
            profile=None,
            document_count=0,
            facts=[],
            history_entries=[],
            patient_medicines=[],
            doctor_visits=[],
        )

    fact_rows = db.execute(
        select(Fact, Document, DocumentPage.page_no)
        .join(DocumentPage, Fact.page_id == DocumentPage.id)
        .join(Document, DocumentPage.document_id == Document.id)
        .where(
            Fact.patient_id == profile.id,
            Document.patient_id == profile.id,
            Fact.source_type == "DOCUMENT_EXTRACTED",
            Fact.review_status == "reviewed",
        )
        .order_by(
            Fact.event_date.asc().nulls_last(),
            Document.document_date.asc().nulls_last(),
            Document.id,
            DocumentPage.page_no,
            Fact.fact_id,
        )
    )
    facts = [
        PatientRecordFactResponse(
            fact_id=fact.fact_id,
            category=fact.category,
            label=fact.label,
            value=fact.value,
            unit=fact.unit,
            event_date=fact.event_date,
            snippet=fact.snippet,
            statement_type=fact.statement_type,
            source_type=fact.source_type,
            review_status=fact.review_status,
            source=PatientRecordFactSource(
                document_id=document.id,
                document_title=document.title,
                document_date=document.document_date,
                page_no=page_no,
            ),
        )
        for fact, document, page_no in fact_rows
    ]
    document_count = int(
        db.scalar(
            select(func.count(Document.id)).where(Document.patient_id == profile.id)
        )
        or 0
    )

    return PatientRecordsResponse(
        profile=ProfileResponse.model_validate(profile),
        document_count=document_count,
        facts=facts,
        history_entries=[
            HistoryEntryResponse.model_validate(entry)
            for entry in list_history_entries(db, profile.id)
        ],
        patient_medicines=[
            PatientMedicineResponse.model_validate(medicine)
            for medicine in list_patient_medicines(db, profile.id)
        ],
        doctor_visits=[
            DoctorVisitResponse.model_validate(visit)
            for visit in list_doctor_visits(db, profile.id)
        ],
    )
