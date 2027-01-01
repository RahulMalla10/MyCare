from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.documents.models import PatientProfile
from app.history.models import Habit, HistoryEntry, PatientMedicine
from app.history.schemas import (
    HabitsResponse,
    HabitsUpdate,
    DoctorVisitCreate,
    DoctorVisitResponse,
    DoctorVisitUpdate,
    HistoryEntryCreate,
    HistoryEntryResponse,
    HistoryEntryUpdate,
    PatientMedicineCreate,
    PatientMedicineResponse,
    PatientMedicineUpdate,
    ProfileResponse,
    ProfileUpdate,
)
from app.history.service import (
    create_doctor_visit,
    create_history_entry,
    create_patient_medicine,
    delete_doctor_visit,
    delete_history_entry,
    delete_patient_medicine,
    get_or_create_habits,
    get_or_create_profile,
    list_doctor_visits,
    list_history_entries,
    list_patient_medicines,
    update_doctor_visit,
    update_habits,
    update_history_entry,
    update_patient_medicine,
    update_profile,
)

router = APIRouter(prefix="/api/v1", tags=["patient history"])


def _get_user(request: Request, db: Session, settings: Settings) -> User:
    return get_authenticated_user(request, db, settings)


def _get_profile_for_user(db: Session, user: User) -> PatientProfile | None:
    return db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))


@router.get("/profile", response_model=ProfileResponse)
def read_profile(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProfileResponse:
    user = _get_user(request, db, settings)
    return ProfileResponse.model_validate(get_or_create_profile(db, user))


@router.put("/profile", response_model=ProfileResponse)
def write_profile(
    update: ProfileUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProfileResponse:
    user = _get_user(request, db, settings)
    profile = update_profile(db, user, update)
    return ProfileResponse.model_validate(profile)


@router.get("/history", response_model=list[HistoryEntryResponse])
def read_history(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[HistoryEntryResponse]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        return []
    entries: list[HistoryEntry] = list_history_entries(db, profile.id)
    return [HistoryEntryResponse.model_validate(entry) for entry in entries]


@router.post("/history", response_model=HistoryEntryResponse, status_code=201)
def add_history(
    create: HistoryEntryCreate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HistoryEntryResponse:
    user = _get_user(request, db, settings)
    profile = get_or_create_profile(db, user)
    entry = create_history_entry(db, profile.id, create)
    return HistoryEntryResponse.model_validate(entry)


@router.put("/history/{entry_id}", response_model=HistoryEntryResponse)
def write_history(
    entry_id: int,
    update: HistoryEntryUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HistoryEntryResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    entry = (
        update_history_entry(db, profile.id, entry_id, update)
        if profile
        else None
    )
    if entry is None:
        raise ApiError(404, "History entry not found.")
    return HistoryEntryResponse.model_validate(entry)


@router.delete("/history/{entry_id}")
def remove_history(
    entry_id: int,
    request: Request,
    version: int = Query(ge=1),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "History entry not found.")
    delete_history_entry(db, profile.id, entry_id, version)
    return {"status": "deleted"}


@router.get("/my-medicines", response_model=list[PatientMedicineResponse])
def read_patient_medicines(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[PatientMedicineResponse]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        return []
    medicines: list[PatientMedicine] = list_patient_medicines(db, profile.id)
    return [PatientMedicineResponse.model_validate(medicine) for medicine in medicines]


@router.post("/my-medicines", response_model=PatientMedicineResponse, status_code=201)
def add_patient_medicine(
    create: PatientMedicineCreate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PatientMedicineResponse:
    user = _get_user(request, db, settings)
    profile = get_or_create_profile(db, user)
    medicine = create_patient_medicine(db, profile.id, create)
    return PatientMedicineResponse.model_validate(medicine)


@router.put("/my-medicines/{medicine_id}", response_model=PatientMedicineResponse)
def write_patient_medicine(
    medicine_id: int,
    update: PatientMedicineUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PatientMedicineResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    medicine = (
        update_patient_medicine(db, profile.id, medicine_id, update)
        if profile
        else None
    )
    if medicine is None:
        raise ApiError(404, "Patient-reported medicine not found.")
    return PatientMedicineResponse.model_validate(medicine)


@router.delete("/my-medicines/{medicine_id}")
def remove_patient_medicine(
    medicine_id: int,
    request: Request,
    version: int = Query(ge=1),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Patient-reported medicine not found.")
    delete_patient_medicine(db, profile.id, medicine_id, version)
    return {"status": "deleted"}


@router.get("/habits", response_model=HabitsResponse)
def read_habits(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HabitsResponse:
    user = _get_user(request, db, settings)
    profile = get_or_create_profile(db, user)
    habits: Habit = get_or_create_habits(db, profile.id)
    return HabitsResponse.model_validate(habits)


@router.put("/habits", response_model=HabitsResponse)
def write_habits(
    update: HabitsUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HabitsResponse:
    user = _get_user(request, db, settings)
    profile = get_or_create_profile(db, user)
    habits = update_habits(db, profile.id, update)
    return HabitsResponse.model_validate(habits)


@router.get("/doctor-visits", response_model=list[DoctorVisitResponse])
def read_doctor_visits(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[DoctorVisitResponse]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        return []
    visits = list_doctor_visits(db, profile.id)
    return [DoctorVisitResponse.model_validate(visit) for visit in visits]


@router.post("/doctor-visits", response_model=DoctorVisitResponse, status_code=201)
def add_doctor_visit(
    create: DoctorVisitCreate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DoctorVisitResponse:
    user = _get_user(request, db, settings)
    profile = get_or_create_profile(db, user)
    visit = create_doctor_visit(db, profile.id, create)
    return DoctorVisitResponse.model_validate(visit)


@router.put("/doctor-visits/{visit_id}", response_model=DoctorVisitResponse)
def write_doctor_visit(
    visit_id: int,
    update: DoctorVisitUpdate,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DoctorVisitResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Doctor visit not found.")
    visit = update_doctor_visit(db, profile.id, visit_id, update)
    return DoctorVisitResponse.model_validate(visit)


@router.delete("/doctor-visits/{visit_id}")
def remove_doctor_visit(
    visit_id: int,
    request: Request,
    version: int = Query(ge=1),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = _get_user(request, db, settings)
    profile = _get_profile_for_user(db, user)
    if profile is None:
        raise ApiError(404, "Doctor visit not found.")
    delete_doctor_visit(db, profile.id, visit_id, version)
    return {"status": "deleted"}
