import hashlib
import secrets
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from argon2.low_level import Type
from fastapi import Request

from app.core.config import Settings


password_hasher = PasswordHasher(type=Type.ID)
DUMMY_PASSWORD_HASH = password_hasher.hash(secrets.token_urlsafe(32))

COMMON_PASSWORDS = {
    "Password123!",
    "MyPassword123",
    "Qwerty123456",
    "Welcome12345",
    "Admin123456!",
    "Letmein12345",
    "Abcdefgh123!",
    "Healthcare123",
}


def validate_password(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not any(character.isupper() for character in password):
        return "Password must include an uppercase letter."
    if not any(character.islower() for character in password):
        return "Password must include a lowercase letter."
    if not any(character.isdigit() for character in password):
        return "Password must include a number."
    if not any(not character.isalnum() and not character.isspace() for character in password):
        return "Password must include a symbol."
    if password in COMMON_PASSWORDS:
        return "Password is too common."
    return None


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def needs_rehash(password_hash: str) -> bool:
    return password_hasher.check_needs_rehash(password_hash)


def create_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def validate_request_origin(request: Request, settings: Settings) -> bool:
    host = request.headers.get("host", "").split(":")[0]
    allowed_hosts = {item.strip() for item in settings.allowed_hosts.split(",")}
    if host not in allowed_hosts:
        return False
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return True
    if request.headers.get("x-mycare-request") != "1":
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True
    allowed_origins = {item.strip() for item in settings.allowed_origins.split(",")}
    return origin in allowed_origins
