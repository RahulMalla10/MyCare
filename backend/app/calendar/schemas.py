from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CalendarEventType = Literal["medicine", "appointment", "task"]
CalendarRecurrence = Literal["once", "daily", "weekly"]


class CalendarEventFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: CalendarEventType
    title: str | None = Field(default=None, min_length=1, max_length=160)
    notes: str | None = Field(default=None, max_length=2000)
    start_date: date
    start_time: time | None = None
    recurrence: CalendarRecurrence = "once"
    repeat_days: list[int] = Field(default_factory=list, max_length=7)
    recurrence_end_date: date | None = None
    patient_medicine_id: int | None = Field(default=None, ge=1)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("repeat_days")
    @classmethod
    def validate_repeat_days(cls, value: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("Repeat days must use weekday values from 0 to 6.")
        if len(set(value)) != len(value):
            raise ValueError("Repeat days cannot contain duplicates.")
        return sorted(value)

    @model_validator(mode="after")
    def validate_schedule(self) -> "CalendarEventFields":
        if self.event_type == "medicine":
            if self.patient_medicine_id is None and not self.title:
                raise ValueError("Enter a medicine name or choose a patient-entered medicine.")
            if self.start_time is None:
                raise ValueError("A time is required for a medicine reminder.")
        elif not self.title:
            raise ValueError("Enter a title for this calendar item.")
        elif self.patient_medicine_id is not None:
            raise ValueError("Only medicine reminders can link to a patient-entered medicine.")

        if self.event_type != "medicine":
            if self.recurrence != "once" or self.repeat_days or self.recurrence_end_date:
                raise ValueError("Only medicine reminders can repeat.")

        if self.recurrence == "weekly" and not self.repeat_days:
            raise ValueError("Choose at least one weekday for a weekly reminder.")
        if self.recurrence != "weekly" and self.repeat_days:
            raise ValueError("Weekdays can only be set for a weekly reminder.")
        if self.recurrence == "once" and self.recurrence_end_date is not None:
            raise ValueError("A one-time calendar item cannot have a repeat end date.")
        if self.recurrence_end_date and self.recurrence_end_date < self.start_date:
            raise ValueError("The repeat end date cannot be before the start date.")
        return self


class CalendarEventCreate(CalendarEventFields):
    pass


class CalendarEventUpdate(CalendarEventFields):
    version: int = Field(ge=1)


class CalendarEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: CalendarEventType
    title: str
    notes: str | None
    start_date: date
    start_time: time | None
    recurrence: CalendarRecurrence
    repeat_days: list[int]
    recurrence_end_date: date | None
    patient_medicine_id: int | None
    version: int
    created_at: datetime
    updated_at: datetime


class CalendarOccurrenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: int
    occurrence_date: date
    completed_at: datetime


class CalendarListResponse(BaseModel):
    events: list[CalendarEventResponse]
    completions: list[CalendarOccurrenceResponse]


class CalendarCompletionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occurrence_date: date
    completed: bool


class CalendarCompletionResponse(BaseModel):
    event_id: int
    occurrence_date: date
    completed: bool
    completed_at: datetime | None
