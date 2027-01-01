from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


HistoryKind = Literal["illness", "allergy", "family_history", "symptom"]
PatientEntered = Literal["PATIENT_ENTERED"]


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str | None
    birth_year: int | None
    date_of_birth: date | None
    emergency_contact: str | None
    version: int
    source_type: PatientEntered = "PATIENT_ENTERED"


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=160)
    birth_year: int | None = Field(default=None, ge=1900)
    date_of_birth: date | None = None
    emergency_contact: str | None = Field(default=None, max_length=255)
    version: int = Field(ge=1)

    @field_validator("full_name", "emergency_contact", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("birth_year")
    @classmethod
    def reject_future_birth_year(cls, value: int | None) -> int | None:
        if value is not None and value > date.today().year:
            raise ValueError("Birth year cannot be in the future.")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def reject_future_birth_date(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value


class HistoryEntryFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: HistoryKind
    title: str = Field(min_length=1, max_length=160)
    details: str | None = Field(default=None, max_length=4000)
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("Title cannot be empty.")
        return title

    @field_validator("details", mode="before")
    @classmethod
    def normalize_details(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def reject_future_dates(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Historical dates cannot be in the future.")
        return value

    @model_validator(mode="after")
    def validate_date_order(self) -> "HistoryEntryFields":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date cannot be before start date.")
        return self


class HistoryEntryCreate(HistoryEntryFields):
    pass


class HistoryEntryUpdate(HistoryEntryFields):
    version: int = Field(ge=1)


class HistoryEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: HistoryKind
    title: str
    details: str | None
    start_date: date | None
    end_date: date | None
    version: int
    created_at: datetime
    updated_at: datetime
    source_type: PatientEntered = "PATIENT_ENTERED"


class PatientMedicineFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    strength: str | None = Field(default=None, max_length=120)
    frequency: str | None = Field(default=None, max_length=255)
    still_taking: bool

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Medicine name cannot be empty.")
        return name

    @field_validator("strength", "frequency", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class PatientMedicineCreate(PatientMedicineFields):
    pass


class PatientMedicineUpdate(PatientMedicineFields):
    version: int = Field(ge=1)


class PatientMedicineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    strength: str | None
    frequency: str | None
    still_taking: bool
    version: int
    created_at: datetime
    updated_at: datetime
    source_type: PatientEntered = "PATIENT_ENTERED"


class HabitsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity: str | None = Field(default=None, max_length=1000)
    tobacco: str | None = Field(default=None, max_length=1000)
    alcohol: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=10000)
    version: int = Field(ge=1)

    @field_validator("activity", "tobacco", "alcohol", "notes", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class HabitsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activity: str | None
    tobacco: str | None
    alcohol: str | None
    notes: str | None
    version: int
    updated_at: datetime
    source_type: PatientEntered = "PATIENT_ENTERED"


class DoctorVisitFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution_name: str = Field(min_length=1, max_length=200)
    doctor_name: str = Field(min_length=1, max_length=160)
    visit_date: date
    follow_up_needed: bool = False
    follow_up_date: date | None = None
    follow_up_notes: str | None = Field(default=None, max_length=2000)

    @field_validator("institution_name", "doctor_name")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be empty.")
        return normalized

    @field_validator("follow_up_notes", mode="before")
    @classmethod
    def normalize_follow_up_notes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("visit_date")
    @classmethod
    def reject_future_visit_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Visit date cannot be in the future.")
        return value

    @model_validator(mode="after")
    def validate_follow_up(self) -> "DoctorVisitFields":
        if self.follow_up_date and self.follow_up_date < self.visit_date:
            raise ValueError("Follow-up date cannot be before the visit date.")
        if not self.follow_up_needed and (self.follow_up_date or self.follow_up_notes):
            raise ValueError("Follow-up details require follow-up to be selected.")
        return self


class DoctorVisitCreate(DoctorVisitFields):
    pass


class DoctorVisitUpdate(DoctorVisitFields):
    version: int = Field(ge=1)


class DoctorVisitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    institution_name: str
    doctor_name: str
    visit_date: date
    follow_up_needed: bool
    follow_up_date: date | None
    follow_up_notes: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    source_type: PatientEntered = "PATIENT_ENTERED"
