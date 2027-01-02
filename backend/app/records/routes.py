import json
import logging
from collections.abc import Iterator
from queue import Queue
from threading import Thread

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import User
from app.auth.service import get_authenticated_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.records.document_analysis import AnalysisProgressStage, analyze_patient_documents
from app.records.schemas import PatientDocumentAnalysisResponse, PatientRecordsResponse
from app.records.service import get_patient_records


router = APIRouter(prefix="/api/v1", tags=["patient records"])
logger = logging.getLogger(__name__)


@router.get("/patient-records", response_model=PatientRecordsResponse)
def read_patient_records(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PatientRecordsResponse:
    user: User = get_authenticated_user(request, db, settings)
    return get_patient_records(db, user)


@router.post(
    "/patient-records/analyze-documents",
    response_model=PatientDocumentAnalysisResponse,
)
def analyze_documents(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PatientDocumentAnalysisResponse:
    user: User = get_authenticated_user(request, db, settings)
    return analyze_patient_documents(db, user, settings)


@router.post("/patient-records/analyze-documents/progress")
def analyze_documents_with_progress(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    user: User = get_authenticated_user(request, db, settings)
    user_id = user.id
    bind = db.get_bind()
    event_queue: Queue[str | None] = Queue()

    def publish(event_type: str, **payload: object) -> None:
        event_queue.put(json.dumps({"type": event_type, **payload}, separators=(",", ":")))

    def report_progress(stage: AnalysisProgressStage, current: int, total: int) -> None:
        publish("progress", stage=stage, current=current, total=total)

    def run_analysis() -> None:
        try:
            session_factory = sessionmaker(bind=bind, autoflush=False, autocommit=False)
            with session_factory() as analysis_db:
                analysis_user = analysis_db.get(User, user_id)
                if analysis_user is None:
                    raise ApiError(401, "Your session is no longer available.")
                result = analyze_patient_documents(
                    analysis_db,
                    analysis_user,
                    settings,
                    progress_callback=report_progress,
                )
            publish("result", data=result.model_dump(mode="json"))
        except ApiError as error:
            publish("error", message=error.detail)
        except Exception:
            logger.exception("Streaming patient document analysis failed.")
            publish("error", message="Documents could not be analyzed. Please try again.")
        finally:
            event_queue.put(None)

    def stream_events() -> Iterator[str]:
        worker = Thread(target=run_analysis, name="patient-document-analysis", daemon=True)
        worker.start()
        while (event := event_queue.get()) is not None:
            yield f"data: {event}\n\n"
        worker.join()

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
