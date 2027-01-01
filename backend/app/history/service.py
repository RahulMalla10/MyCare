from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.auth.models import User
from app.core.errors import ApiError
from app.documents.models import PatientProfile
from app.documents.service import ensure_patient_profile, get_patient_profile
from app.history.models import DoctorVisit, Habit, HistoryEntry, PatientMedicine
from app.history.schemas import (
    DoctorVisitCreate,
    DoctorVisitUpdate,
    HabitsUpdate,
    HistoryEntryCreate,
    HistoryEntryUpdate,
    PatientMedicineCreate,
    PatientMedicineUpdate,
    ProfileUpdate,
)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def get_or_create_profile(db: Session, user: User) -> PatientProfile:
    profile = ensure_patient_profile(db, user)
    db.commit()
    db.refresh(profile)
    return profile


def update_profile(
    db: Session,
    user: User,
    update: ProfileUpdate,
) -> PatientProfile:
    profile = get_patient_profile(db, user.id)
    if profile is None:
        profile = ensure_patient_profile(db, user)
    if profile.version != update.version:
        raise ApiError(409, "Your profile changed since you opened it. Reload and try again.")

    profile.full_name = update.full_name
    if "date_of_birth" in update.model_fields_set:
        profile.date_of_birth = update.date_of_birth
        if update.date_of_birth is not None:
            profile.birth_year = update.date_of_birth.year
    elif "birth_year" in update.model_fields_set:
        profile.birth_year = update.birth_year
    profile.emergency_contact = update.emergency_contact
    _commit_versioned(db, profile, "Your profile changed while it was being saved.")
    return profile


def list_history_entries(db: Session, patient_id: int) -> list[HistoryEntry]:
    return list(
        db.scalars(
            select(HistoryEntry)
            .where(
                HistoryEntry.patient_id == patient_id,
                HistoryEntry.deleted_at.is_(None),
            )
            .order_by(HistoryEntry.updated_at.desc(), HistoryEntry.id.desc())
        )
    )


def create_history_entry(
    db: Session,
    patient_id: int,
    create: HistoryEntryCreate,
) -> HistoryEntry:
    now = _now()
    entry = HistoryEntry(
        patient_id=patient_id,
        **create.model_dump(),
        created_at=now,
        updated_at=now,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def update_history_entry(
    db: Session,
    patient_id: int,
    entry_id: int,
    update: HistoryEntryUpdate,
) -> HistoryEntry:
    entry = db.scalar(
        select(HistoryEntry).where(
            HistoryEntry.id == entry_id,
            HistoryEntry.patient_id == patient_id,
            HistoryEntry.deleted_at.is_(None),
        )
    )
    if entry is None:
        raise ApiError(404, "History entry not found.")
    if entry.version != update.version:
        raise ApiError(409, "This history entry changed since you opened it. Reload and try again.")

    for field, value in update.model_dump(exclude={"version"}).items():
        setattr(entry, field, value)
    entry.updated_at = _now()
    _commit_versioned(db, entry, "This history entry changed while it was being saved.")
    return entry


def delete_history_entry(
    db: Session,
    patient_id: int,
    entry_id: int,
    version: int,
) -> None:
    entry = db.scalar(
        select(HistoryEntry).where(
            HistoryEntry.id == entry_id,
            HistoryEntry.patient_id == patient_id,
            HistoryEntry.deleted_at.is_(None),
        )
    )
    if entry is None:
        raise ApiError(404, "History entry not found.")
    if entry.version != version:
        raise ApiError(409, "This history entry changed since you opened it. Reload and try again.")

    entry.deleted_at = _now()
    entry.updated_at = entry.deleted_at
    _commit_versioned(db, entry, "This history entry changed while it was being deleted.")


def list_patient_medicines(db: Session, patient_id: int) -> list[PatientMedicine]:
    return list(
        db.scalars(
            select(PatientMedicine)
            .where(
                PatientMedicine.patient_id == patient_id,
                PatientMedicine.deleted_at.is_(None),
            )
            .order_by(PatientMedicine.updated_at.desc(), PatientMedicine.id.desc())
        )
    )


def create_patient_medicine(
    db: Session,
    patient_id: int,
    create: PatientMedicineCreate,
) -> PatientMedicine:
    now = _now()
    medicine = PatientMedicine(
        patient_id=patient_id,
        **create.model_dump(),
        created_at=now,
        updated_at=now,
    )
    db.add(medicine)
    db.commit()
    db.refresh(medicine)
    return medicine


def update_patient_medicine(
    db: Session,
    patient_id: int,
    medicine_id: int,
    update: PatientMedicineUpdate,
) -> PatientMedicine:
    medicine = db.scalar(
        select(PatientMedicine).where(
            PatientMedicine.id == medicine_id,
            PatientMedicine.patient_id == patient_id,
            PatientMedicine.deleted_at.is_(None),
        )
    )
    if medicine is None:
        raise ApiError(404, "Patient-reported medicine not found.")
    if medicine.version != update.version:
        raise ApiError(409, "This medicine changed since you opened it. Reload and try again.")

    for field, value in update.model_dump(exclude={"version"}).items():
        setattr(medicine, field, value)
    medicine.updated_at = _now()
    _commit_versioned(db, medicine, "This medicine changed while it was being saved.")
    return medicine


def delete_patient_medicine(
    db: Session,
    patient_id: int,
    medicine_id: int,
    version: int,
) -> None:
    medicine = db.scalar(
        select(PatientMedicine).where(
            PatientMedicine.id == medicine_id,
            PatientMedicine.patient_id == patient_id,
            PatientMedicine.deleted_at.is_(None),
        )
    )
    if medicine is None:
        raise ApiError(404, "Patient-reported medicine not found.")
    if medicine.version != version:
        raise ApiError(409, "This medicine changed since you opened it. Reload and try again.")

    medicine.deleted_at = _now()
    medicine.updated_at = medicine.deleted_at
    _commit_versioned(db, medicine, "This medicine changed while it was being deleted.")


def get_or_create_habits(db: Session, patient_id: int) -> Habit:
    habits = db.scalar(select(Habit).where(Habit.patient_id == patient_id))
    if habits is None:
        habits = Habit(patient_id=patient_id, updated_at=_now())
        db.add(habits)
        try:
            db.commit()
            db.refresh(habits)
        except IntegrityError:
            db.rollback()
            habits = db.scalar(select(Habit).where(Habit.patient_id == patient_id))
            if habits is None:
                raise
    return habits


def update_habits(db: Session, patient_id: int, update: HabitsUpdate) -> Habit:
    habits = get_or_create_habits(db, patient_id)
    if habits.version != update.version:
        raise ApiError(409, "Your lifestyle information changed since you opened it. Reload and try again.")

    for field, value in update.model_dump(exclude={"version"}).items():
        setattr(habits, field, value)
    habits.updated_at = _now()
    _commit_versioned(db, habits, "Your lifestyle information changed while it was being saved.")
    return habits


def list_doctor_visits(db: Session, patient_id: int) -> list[DoctorVisit]:
    return list(
        db.scalars(
            select(DoctorVisit)
            .where(
                DoctorVisit.patient_id == patient_id,
                DoctorVisit.deleted_at.is_(None),
            )
            .order_by(DoctorVisit.visit_date.desc(), DoctorVisit.id.desc())
        )
    )


def create_doctor_visit(
    db: Session,
    patient_id: int,
    create: DoctorVisitCreate,
) -> DoctorVisit:
    now = _now()
    visit = DoctorVisit(
        patient_id=patient_id,
        **create.model_dump(),
        created_at=now,
        updated_at=now,
    )
    db.add(visit)
    db.commit()
    db.refresh(visit)
    return visit


def update_doctor_visit(
    db: Session,
    patient_id: int,
    visit_id: int,
    update: DoctorVisitUpdate,
) -> DoctorVisit:
    visit = db.scalar(
        select(DoctorVisit).where(
            DoctorVisit.id == visit_id,
            DoctorVisit.patient_id == patient_id,
            DoctorVisit.deleted_at.is_(None),
        )
    )
    if visit is None:
        raise ApiError(404, "Doctor visit not found.")
    if visit.version != update.version:
        raise ApiError(409, "This doctor visit changed since you opened it. Reload and try again.")

    for field, value in update.model_dump(exclude={"version"}).items():
        setattr(visit, field, value)
    visit.updated_at = _now()
    _commit_versioned(db, visit, "This doctor visit changed while it was being saved.")
    return visit


def delete_doctor_visit(db: Session, patient_id: int, visit_id: int, version: int) -> None:
    visit = db.scalar(
        select(DoctorVisit).where(
            DoctorVisit.id == visit_id,
            DoctorVisit.patient_id == patient_id,
            DoctorVisit.deleted_at.is_(None),
        )
    )
    if visit is None:
        raise ApiError(404, "Doctor visit not found.")
    if visit.version != version:
        raise ApiError(409, "This doctor visit changed since you opened it. Reload and try again.")
    visit.deleted_at = _now()
    visit.updated_at = visit.deleted_at
    _commit_versioned(db, visit, "This doctor visit changed while it was being deleted.")


def _commit_versioned(db: Session, record: object, conflict_detail: str) -> None:
    try:
        db.commit()
        db.refresh(record)
    except StaleDataError as error:
        db.rollback()
        raise ApiError(409, conflict_detail) from error
