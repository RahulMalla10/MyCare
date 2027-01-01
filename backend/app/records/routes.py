from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.records.schemas import PatientRecordsResponse
from app.records.service import get_patient_records


router = APIRouter(prefix="/api/v1", tags=["patient records"])


@router.get("/patient-records", response_model=PatientRecordsResponse)
def read_patient_records(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PatientRecordsResponse:
    user: User = get_authenticated_user(request, db, settings)
    return get_patient_records(db, user)
