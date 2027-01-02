from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.documents.models import PatientProfile
from app.medicines.schemas import (
    MedicineListResponse,
    MedicineReminderSuggestionRequest,
    MedicineReminderSuggestionResponse,
    StripCheckRequest,
    StripCheckResponse,
)
from app.medicines.reminder_suggestions import analyze_medicine_reminder
from app.medicines.service import check_medicine_strip, get_medicine_list

router = APIRouter(prefix="/api/v1", tags=["medicines"])


def _get_user(request: Request, db: Session, settings: Settings) -> User:
    return get_authenticated_user(request, db, settings)


def _get_profile(db: Session, user: User) -> PatientProfile | None:
    return db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))


@router.get("/medicines", response_model=MedicineListResponse)
def read_medicines(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineListResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile(db, user)
    if profile is None:
        return MedicineListResponse(
            medicines=[],
            unreviewed_mentions=[],
            patient_medicines=[],
            comparison={"missing": [], "extra": [], "different": []},
        )
    return get_medicine_list(db, profile.id)


@router.post(
    "/medicines/reminder-suggestions",
    response_model=MedicineReminderSuggestionResponse,
)
def suggest_medicine_reminder(
    payload: MedicineReminderSuggestionRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineReminderSuggestionResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile(db, user)
    if profile is None:
        raise ApiError(404, "The selected document page was not found.")
    return analyze_medicine_reminder(db, profile.id, payload, settings)


@router.post("/medicines/check", response_model=StripCheckResponse)
def check_strip(
    create: StripCheckRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StripCheckResponse:
    user = _get_user(request, db, settings)
    profile = _get_profile(db, user)
    if profile is None:
        return check_medicine_strip(db, -1, create.name, create.strength)
    return check_medicine_strip(db, profile.id, create.name, create.strength)
