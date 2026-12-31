from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.auth.routes import router as auth_router
from app.core.config import get_settings
from app.core.db import init_db
from app.core.errors import ApiError
from app.core.security import validate_request_origin
from app.documents.routes import router as documents_router

settings = get_settings()
app = FastAPI(title="MyCare")
app.include_router(auth_router)
app.include_router(documents_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.middleware("http")
async def local_request_guard(request: Request, call_next):
    if not validate_request_origin(request, settings):
        return JSONResponse(status_code=403, content={"detail": "Invalid request origin"})
    return await call_next(request)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
