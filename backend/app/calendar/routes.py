from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.calendar.models import CalendarOccurrence
from app.calendar.schemas import (
    CalendarCompletionResponse,
    CalendarCompletionUpdate,
    CalendarEventCreate,
    CalendarEventResponse,
    CalendarEventUpdate,
    CalendarListResponse,
    CalendarOccurrenceResponse,
)
from app.calendar.service import (
    create_calendar_event,
    delete_calendar_event,
    list_calendar,
    set_calendar_occurrence,
    update_calendar_event,
)
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.documents.models import PatientProfile
from app.documents.service import ensure_patient_profile

router = APIRouter(prefix="/api/v1/calendar", tags=["calendar"])


def _get_user(request: Request, db: Session, settings: Settings) -> User:
    return get_authenticated_user(request, db, settings)


def _get_profile_for_user(db: Session, user: User) -> PatientProfile | None:
    return db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))


@router.get("", response_model=CalendarListResponse)
def read_calendar(
    request: Request,
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarListResponse:
    user = _get_user(request, db, settings)
    if end_date < start_date:
        raise ApiError(422, "Calendar end date cannot be before the start date.")
    if (end_date - start_date).days > 93:
        raise ApiError(422, "Calendar ranges cannot exceed 94 days.")
    profile = _get_profile_for_user(db, user)
    if profile is None:
        return CalendarListResponse(events=[], completions=[])
    events, completions = list_calendar(db, profile.id, start_date, end_date)
    return CalendarListResponse(
        events=[CalendarEventResponse.model_validate(event) for event in events],
        completions=[CalendarOccurrenceResponse.model_validate(completion) for completion in completions],
    )


@router.post("", response_model=CalendarEventResponse, status_code=201)
def add_calendar_event(
    create: CalendarEventCreate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarEventResponse:
    user = _get_user(request, db, settings)
    profile = ensure_patient_profile(db, user)
    event = create_calendar_event(db, profile.id, create)
    return CalendarEventResponse.model_validate(event)


@router.put("/{event_id}", response_model=CalendarEventResponse)
def write_calendar_event(
    event_id: int,
    update: CalendarEventUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarEventResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Calendar item not found.")
    event = update_calendar_event(db, profile.id, event_id, update)
    return CalendarEventResponse.model_validate(event)


@router.delete("/{event_id}")
def remove_calendar_event(
    event_id: int,
    request: Request,
    version: int = Query(ge=1),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Calendar item not found.")
    delete_calendar_event(db, profile.id, event_id, version)
    return {"status": "deleted"}


@router.put("/{event_id}/occurrences/{occurrence_date}", response_model=CalendarCompletionResponse)
def write_calendar_occurrence(
    event_id: int,
    occurrence_date: date,
    update: CalendarCompletionUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CalendarCompletionResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Calendar item not found.")
    if occurrence_date != update.occurrence_date:
        raise ApiError(422, "The calendar date in the URL and request body must match.")
    occurrence: CalendarOccurrence | None = set_calendar_occurrence(db, profile.id, event_id, update)
    return CalendarCompletionResponse(
        event_id=event_id,
        occurrence_date=occurrence_date,
        completed=occurrence is not None,
        completed_at=occurrence.completed_at if occurrence else None,
    )
