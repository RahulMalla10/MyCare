from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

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


class AnalyzedHealthResultSource(BaseModel):
    document_id: int
    document_title: str
    document_date: date | None
    page_no: int


class AnalyzedHealthResult(BaseModel):
    result_id: str
    category: Literal["laboratory", "measurement"]
    label: str
    value: str
    unit: str
    event_date: date | None
    date_quote: str | None
    quote: str
    source: AnalyzedHealthResultSource


class IncompleteHealthDocument(BaseModel):
    document_id: int
    document_title: str
    reason: str


class PatientDocumentAnalysisResponse(BaseModel):
    documents_scanned: int
    pages_scanned: int
    results: list[AnalyzedHealthResult] = Field(default_factory=list)
    incomplete_documents: list[IncompleteHealthDocument] = Field(default_factory=list)
    unverified_result_count: int = 0
