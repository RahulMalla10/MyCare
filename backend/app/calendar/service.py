from datetime import UTC, date, datetime

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.errors import ApiError
from app.history.models import PatientMedicine
from app.calendar.models import CalendarEvent, CalendarOccurrence
from app.calendar.schemas import CalendarCompletionUpdate, CalendarEventCreate, CalendarEventUpdate


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def list_calendar(
    db: Session,
    patient_id: int,
    start_date: date,
    end_date: date,
) -> tuple[list[CalendarEvent], list[CalendarOccurrence]]:
    events = list(
        db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.patient_id == patient_id,
                CalendarEvent.deleted_at.is_(None),
                CalendarEvent.start_date <= end_date,
                or_(
                    CalendarEvent.recurrence != "once",
                    CalendarEvent.start_date >= start_date,
                ),
                or_(
                    CalendarEvent.recurrence_end_date.is_(None),
                    CalendarEvent.recurrence_end_date >= start_date,
                ),
            )
            .order_by(CalendarEvent.start_date, CalendarEvent.start_time, CalendarEvent.id)
        )
    )
    if not events:
        return [], []

    completions = list(
        db.scalars(
            select(CalendarOccurrence)
            .where(
                CalendarOccurrence.event_id.in_([event.id for event in events]),
                CalendarOccurrence.occurrence_date >= start_date,
                CalendarOccurrence.occurrence_date <= end_date,
            )
            .order_by(CalendarOccurrence.occurrence_date, CalendarOccurrence.id)
        )
    )
    return events, completions


def _get_event(db: Session, patient_id: int, event_id: int) -> CalendarEvent:
    event = db.scalar(
        select(CalendarEvent).where(
            CalendarEvent.id == event_id,
            CalendarEvent.patient_id == patient_id,
            CalendarEvent.deleted_at.is_(None),
        )
    )
    if event is None:
        raise ApiError(404, "Calendar item not found.")
    return event


def _resolve_title(db: Session, patient_id: int, event: CalendarEventCreate | CalendarEventUpdate) -> str:
    if event.event_type == "medicine" and event.patient_medicine_id is not None:
        medicine = db.scalar(
            select(PatientMedicine).where(
                PatientMedicine.id == event.patient_medicine_id,
                PatientMedicine.patient_id == patient_id,
                PatientMedicine.deleted_at.is_(None),
            )
        )
        if medicine is None:
            raise ApiError(404, "Patient-entered medicine not found.")
        if event.title and event.title.casefold() != medicine.name.casefold():
            raise ApiError(422, "The reminder name must match the selected patient-entered medicine.")
        return medicine.name
    if event.title is None:
        raise ApiError(422, "Enter a title for this calendar item.")
    return event.title


def create_calendar_event(
    db: Session,
    patient_id: int,
    create: CalendarEventCreate,
) -> CalendarEvent:
    now = _now()
    event = CalendarEvent(
        patient_id=patient_id,
        title=_resolve_title(db, patient_id, create),
        **create.model_dump(exclude={"title"}),
        created_at=now,
        updated_at=now,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def update_calendar_event(
    db: Session,
    patient_id: int,
    event_id: int,
    update: CalendarEventUpdate,
) -> CalendarEvent:
    event = _get_event(db, patient_id, event_id)
    if event.version != update.version:
        raise ApiError(409, "This calendar item changed since you opened it. Reload and try again.")

    values = update.model_dump(exclude={"version", "title"})
    values["title"] = _resolve_title(db, patient_id, update)
    for field, value in values.items():
        setattr(event, field, value)
    event.updated_at = _now()
    _commit_versioned(db, event, "This calendar item changed while it was being saved.")
    return event


def delete_calendar_event(db: Session, patient_id: int, event_id: int, version: int) -> None:
    event = _get_event(db, patient_id, event_id)
    if event.version != version:
        raise ApiError(409, "This calendar item changed since you opened it. Reload and try again.")
    event.deleted_at = _now()
    event.updated_at = event.deleted_at
    _commit_versioned(db, event, "This calendar item changed while it was being deleted.")


def set_calendar_occurrence(
    db: Session,
    patient_id: int,
    event_id: int,
    update: CalendarCompletionUpdate,
) -> CalendarOccurrence | None:
    event = _get_event(db, patient_id, event_id)
    occurrence_date = update.occurrence_date
    if not _is_scheduled_on(event, occurrence_date):
        raise ApiError(422, "That date is not part of this calendar schedule.")
    if update.completed and occurrence_date > date.today():
        raise ApiError(422, "A future calendar item cannot be marked complete.")

    occurrence = db.scalar(
        select(CalendarOccurrence).where(
            CalendarOccurrence.event_id == event_id,
            CalendarOccurrence.occurrence_date == occurrence_date,
        )
    )
    if not update.completed:
        if occurrence is not None:
            db.delete(occurrence)
            db.commit()
        return None

    if occurrence is not None:
        return occurrence

    occurrence = CalendarOccurrence(
        event_id=event_id,
        occurrence_date=occurrence_date,
        completed_at=_now(),
    )
    db.add(occurrence)
    try:
        db.commit()
        db.refresh(occurrence)
    except IntegrityError as error:
        db.rollback()
        occurrence = db.scalar(
            select(CalendarOccurrence).where(
                CalendarOccurrence.event_id == event_id,
                CalendarOccurrence.occurrence_date == occurrence_date,
            )
        )
        if occurrence is None:
            raise error
    return occurrence


def _is_scheduled_on(event: CalendarEvent, occurrence_date: date) -> bool:
    if occurrence_date < event.start_date:
        return False
    if event.recurrence_end_date and occurrence_date > event.recurrence_end_date:
        return False
    if event.recurrence == "once":
        return occurrence_date == event.start_date
    if event.recurrence == "daily":
        return True
    return occurrence_date.weekday() in event.repeat_days


def _commit_versioned(db: Session, record: CalendarEvent, conflict_detail: str) -> None:
    try:
        db.commit()
        db.refresh(record)
    except StaleDataError as error:
        db.rollback()
        raise ApiError(409, conflict_detail) from error
