from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth.schemas import AuthResponse, AuthSessionResponse, AuthUser, LoginRequest, RegisterRequest
from app.auth.service import get_authenticated_user, login, register, revoke_sessions, set_session_cookie
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.errors import ApiError

router = APIRouter(prefix="/api/v1")


@router.post("/auth/register", response_model=AuthResponse)
def register_account(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    user = register(db, payload.email, payload.password, payload.confirmation, settings)
    return AuthResponse(user=AuthUser(id=user.id, email=user.email, created_at=user.created_at))


@router.post("/auth/login", response_model=AuthResponse)
def login_account(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    user, token = login(db, payload.email, payload.password, settings)
    set_session_cookie(response, token, settings)
    return AuthResponse(user=AuthUser(id=user.id, email=user.email, created_at=user.created_at))


@router.post("/auth/logout")
def logout_account(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = get_authenticated_user(request, db, settings)
    revoke_sessions(db, user.id)
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"status": "logged_out"}


@router.delete("/auth/account")
def deactivate_account(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    user = get_authenticated_user(request, db, settings)
    user.is_active = False
    revoke_sessions(db, user.id)
    db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"status": "deactivated"}


@router.get("/auth/me", response_model=AuthResponse)
def current_account(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    user = get_authenticated_user(request, db, settings)
    return AuthResponse(user=AuthUser(id=user.id, email=user.email, created_at=user.created_at))


@router.get("/auth/session", response_model=AuthSessionResponse)
def session_status(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    if not request.cookies.get(settings.session_cookie_name):
        return AuthSessionResponse(user=None)

    try:
        user = get_authenticated_user(request, db, settings)
    except ApiError as error:
        if error.status_code != 401:
            raise
        response.delete_cookie(settings.session_cookie_name, path="/")
        return AuthSessionResponse(user=None)

    return AuthSessionResponse(
        user=AuthUser(id=user.id, email=user.email, created_at=user.created_at)
    )
