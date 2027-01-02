from datetime import datetime, timedelta

from fastapi import Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Session as SessionModel
from app.auth.models import User
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_session_token,
    hash_password,
    hash_session_token,
    needs_rehash,
    validate_password,
    verify_password,
)


LOGIN_FAILURE_MESSAGE = "Invalid credentials."
REGISTRATION_FAILURE_MESSAGE = (
    "Unable to create account. If this email was used before, sign in with its existing password "
    "to access or reactivate that account."
)


def utc_now() -> datetime:
    return datetime.utcnow()


def register(db: Session, email: str, password: str, confirmation: str, settings: Settings) -> User:
    if password != confirmation:
        raise ApiError(400, "Password confirmation does not match.")
    password_error = validate_password(password)
    if password_error:
        raise ApiError(400, password_error)

    existing = db.scalar(select(User).where(User.email == email.lower()))
    if existing:
        raise ApiError(400, REGISTRATION_FAILURE_MESSAGE)
    if not settings.allow_multiple_accounts and db.scalar(select(User).limit(1)):
        raise ApiError(400, REGISTRATION_FAILURE_MESSAGE)

    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        failed_count=0,
        locked_until=None,
        is_active=True,
        created_at=utc_now(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email.lower())) is not None:
            raise ApiError(400, REGISTRATION_FAILURE_MESSAGE) from exc
        raise
    db.refresh(user)
    return user


def login(db: Session, email: str, password: str, settings: Settings) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == email.lower()))
    now = utc_now()

    if user and user.locked_until:
        if user.locked_until > now:
            verify_password(password, DUMMY_PASSWORD_HASH)
            raise ApiError(401, LOGIN_FAILURE_MESSAGE)
        user.locked_until = None
        user.failed_count = 0

    password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
    password_matches = verify_password(password, password_hash)
    if not user or not password_matches:
        if user:
            user.failed_count += 1
            if user.failed_count >= 6:
                user.locked_until = now + timedelta(minutes=15)
        db.commit()
        raise ApiError(401, LOGIN_FAILURE_MESSAGE)

    user.is_active = True
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.failed_count = 0
    user.locked_until = None

    revoke_sessions(db, user.id)
    token = create_session_token()
    session = SessionModel(
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=now + timedelta(hours=settings.session_absolute_hours),
        idle_expires_at=now + timedelta(minutes=settings.session_idle_minutes),
        last_seen_at=now,
        created_at=now,
        revoked_at=None,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return user, token


def revoke_sessions(db: Session, user_id: int) -> None:
    now = utc_now()
    sessions = db.scalars(
        select(SessionModel).where(
            SessionModel.user_id == user_id,
            SessionModel.revoked_at.is_(None),
        )
    )
    for session in sessions:
        session.revoked_at = now
    db.flush()


def get_authenticated_user(request: Request, db: Session, settings: Settings) -> User:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise ApiError(401, "Authentication required.")

    now = utc_now()
    token_hash = hash_session_token(token)
    session = db.scalar(select(SessionModel).where(SessionModel.token_hash == token_hash))
    if (
        not session
        or session.revoked_at is not None
        or session.expires_at <= now
        or session.idle_expires_at <= now
    ):
        raise ApiError(401, "Authentication required.")

    session.last_seen_at = now
    session.idle_expires_at = now + timedelta(minutes=settings.session_idle_minutes)
    db.commit()
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise ApiError(401, "Authentication required.")
    return user


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        path="/",
        max_age=settings.session_absolute_hours * 60 * 60,
    )
