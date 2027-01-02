from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.history.schemas import PatientMedicineResponse


MedicineStatus = Literal["current", "historical", "discontinued", "uncertain"]
StripVerdict = Literal[
    "not_found",
    "stopped",
    "course_finished",
    "current",
    "current_check",
    "old_strength",
    "strength_unknown",
]


class MedicineSource(BaseModel):
    fact_id: str
    document_id: int
    document_title: str
    document_date: date | None
    page_no: int


class MedicineRecord(BaseModel):
    fact_id: str
    label: str
    value: str
    unit: str
    event_date: date | None
    action: str
    snippet: str
    statement_type: str
    source: MedicineSource


class DocumentMedicine(BaseModel):
    name: str
    status: MedicineStatus
    needs_confirmation: bool
    latest_instruction: MedicineRecord | None
    status_evidence: MedicineRecord | None
    instruction_history: list[MedicineRecord]
    patient_reports: list[MedicineRecord]
    course_end_date: date | None


class MedicineDifference(BaseModel):
    name: str
    patient_strength: str | None
    patient_frequency: str | None
    patient_still_taking: bool
    documented_strength: str | None
    documented_frequency: str | None
    documented_status: MedicineStatus | None


class MedicineComparison(BaseModel):
    missing: list[str]
    extra: list[str]
    different: list[MedicineDifference]


class UnreviewedMedicineSource(BaseModel):
    document_id: int
    document_title: str
    document_date: date | None
    page_no: int


class UnreviewedMedicineMention(BaseModel):
    name: str
    excerpt: str
    source: UnreviewedMedicineSource


class MedicineListResponse(BaseModel):
    medicines: list[DocumentMedicine]
    unreviewed_mentions: list[UnreviewedMedicineMention]
    patient_medicines: list[PatientMedicineResponse]
    comparison: MedicineComparison


class StripCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    strength: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Medicine name cannot be empty.")
        return name

    @field_validator("strength", mode="before")
    @classmethod
    def normalize_strength(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class StripCheckResponse(BaseModel):
    verdict: StripVerdict
    message: str
    medicine: DocumentMedicine | None


class MedicineReminderSuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: int = Field(gt=0)
    medicine_name: str = Field(min_length=1, max_length=160)

    @field_validator("medicine_name")
    @classmethod
    def normalize_medicine_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Medicine name cannot be empty.")
        return name


class MedicineReminderSuggestion(BaseModel):
    medicine_name: str
    instruction_quote: str
    instruction_date: date | None = None
    date_quote: str | None = None
    timing_quote: str | None = None
    suggested_time: str | None = None
    frequency_quote: str | None = None
    suggested_recurrence: Literal["once", "daily", "weekly"] | None = None
    source: UnreviewedMedicineSource


class MedicineReminderFinding(BaseModel):
    kind: Literal["active", "stopped", "changed", "uncertain"]
    instruction_quote: str
    instruction_date: date | None = None
    date_quote: str | None = None
    timing_quote: str | None = None
    suggested_time: str | None = None
    frequency_quote: str | None = None
    suggested_recurrence: Literal["once", "daily", "weekly"] | None = None
    source: UnreviewedMedicineSource


class MedicineReminderSuggestionResponse(BaseModel):
    suggestion: MedicineReminderSuggestion | None
    findings: list[MedicineReminderFinding] = Field(default_factory=list)
    review_required: bool = False
    incomplete_pages: list[int] = Field(default_factory=list)
    scan_complete: bool = True
