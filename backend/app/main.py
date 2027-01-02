from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.auth.routes import router as auth_router
from app.calendar.routes import router as calendar_router
from app.auth.service import LOGIN_FAILURE_MESSAGE
from app.assistant.routes import router as assistant_router
from app.assistant.server import LocalAssistantServer
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import validate_request_origin
from app.documents.routes import router as documents_router
from app.history.routes import router as history_router
from app.medicines.routes import router as medicines_router
from app.records.routes import router as records_router

settings = get_settings()


@asynccontextmanager
async def lifespan(application: FastAPI):
    assistant_settings = getattr(application.state, "settings", None) or get_settings()
    assistant_server = LocalAssistantServer(assistant_settings)
    try:
        assistant_server.start()
        yield
    finally:
        assistant_server.stop()


app = FastAPI(title="MyCare", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(history_router)
app.include_router(medicines_router)
app.include_router(assistant_router)
app.include_router(records_router)
app.include_router(calendar_router)


@app.middleware("http")
async def local_request_guard(request: Request, call_next):
    if not validate_request_origin(request, settings):
        return JSONResponse(status_code=403, content={"detail": "Invalid request origin"})
    return await call_next(request)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    if request.method == "POST" and request.url.path == "/api/v1/auth/login":
        return JSONResponse(status_code=401, content={"detail": LOGIN_FAILURE_MESSAGE})

    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
