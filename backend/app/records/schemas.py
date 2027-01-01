from datetime import date

from pydantic import BaseModel

from app.history.schemas import (
    DoctorVisitResponse,
    HistoryEntryResponse,
    PatientMedicineResponse,
    ProfileResponse,
)


class PatientRecordFactSource(BaseModel):
    document_id: int
    document_title: str
    document_date: date | None
    page_no: int


class PatientRecordFactResponse(BaseModel):
    fact_id: str
    category: str
    label: str
    value: str
    unit: str
    event_date: date | None
    snippet: str
    statement_type: str
    source_type: str
    review_status: str
    source: PatientRecordFactSource


class PatientRecordsResponse(BaseModel):
    profile: ProfileResponse | None
    document_count: int
    facts: list[PatientRecordFactResponse]
    history_entries: list[HistoryEntryResponse]
    patient_medicines: list[PatientMedicineResponse]
    doctor_visits: list[DoctorVisitResponse]
