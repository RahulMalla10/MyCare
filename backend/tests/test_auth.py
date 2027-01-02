from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import select

from app.auth import service as auth_service
from app.auth.models import Session as SessionModel, User
from app.auth.service import utc_now
from app.core.config import Settings, get_settings


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}


def register(client, email="maya@example.com", password="A-valid-pass1!") -> dict:
    return client.post(
        "/api/v1/auth/register",
        headers=STATE_HEADERS,
        json={"email": email, "password": password, "confirmation": password},
    )


def test_health_is_available(test_context):
    client, _ = test_context
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_registration_login_logout_and_session_revoke(test_context):
    client, db = test_context
    response = register(client)
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "maya@example.com"

    user = db.scalar(select(User).where(User.email == "maya@example.com"))
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")

    login = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "A-valid-pass1!"},
    )
    assert login.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=STATE_HEADERS)
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_duplicate_and_closed_registration(test_context):
    client, _ = test_context
    assert register(client).status_code == 200
    duplicate = register(client)
    closed = register(client, email="second@example.com")
    assert duplicate.status_code == closed.status_code == 400
    assert duplicate.json() == closed.json()


def test_multiple_accounts_are_allowed_by_default(test_context):
    client, _ = test_context
    settings = client.app.dependency_overrides[get_settings]()
    settings.allow_multiple_accounts = Settings(_env_file=None).allow_multiple_accounts

    first = register(client, email="first@example.com")
    second = register(client, email="second@example.com")

    assert settings.allow_multiple_accounts is True
    assert first.status_code == second.status_code == 200


def test_password_validation_and_confirmation(test_context):
    client, _ = test_context
    too_short = register(client, password="Ab3!xyZ")
    assert too_short.status_code == 422
    assert "Ab3!xyZ" not in too_short.text
    assert register(client, email="eight@example.com", password="A2!bcdef").status_code == 200
    missing_symbol = register(client, email="missing-symbol@example.com", password="Abcdef12")
    assert missing_symbol.status_code == 400
    assert "symbol" in missing_symbol.json()["detail"]
    missing_uppercase = register(client, email="missing-uppercase@example.com", password="abcde12!")
    assert missing_uppercase.status_code == 400
    assert "uppercase" in missing_uppercase.json()["detail"]


def test_wrong_login_is_generic_and_throttled(test_context):
    client, db = test_context
    assert register(client).status_code == 200
    invalid_credentials = {"detail": "Invalid credentials."}
    for attempt in range(6):
        response = client.post(
            "/api/v1/auth/login",
            headers=STATE_HEADERS,
            json={"email": "maya@example.com", "password": f"wrong-password-{attempt}!"},
        )
        assert response.status_code == 401
        assert response.json() == invalid_credentials

    locked_account = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "A-valid-pass1!"},
    )
    assert locked_account.status_code == 401
    assert locked_account.json() == invalid_credentials

    unknown_email = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )
    assert unknown_email.status_code == 401
    assert unknown_email.json() == invalid_credentials

    malformed_login = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "not-an-email", "password": "do-not-echo-this"},
    )
    assert malformed_login.status_code == 401
    assert malformed_login.json() == invalid_credentials
    assert "do-not-echo-this" not in malformed_login.text

    user = db.scalar(select(User).where(User.email == "maya@example.com"))
    assert user is not None
    user.locked_until = utc_now() - timedelta(seconds=1)
    db.commit()
    recovered = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "A-valid-pass1!"},
    )
    assert recovered.status_code == 200


def test_unknown_login_uses_dummy_password_hash(test_context, monkeypatch):
    client, _ = test_context
    password_hashes = []

    def verify(password: str, password_hash: str) -> bool:
        password_hashes.append(password_hash)
        return False

    monkeypatch.setattr(auth_service, "verify_password", verify)
    response = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials."}
    assert password_hashes == [auth_service.DUMMY_PASSWORD_HASH]


def test_private_routes_require_session(test_context):
    client, _ = test_context
    assert client.get("/api/v1/auth/me").status_code == 401


def test_session_status_is_safe_for_signed_out_and_stale_sessions(test_context):
    client, db = test_context
    signed_out = client.get("/api/v1/auth/session")
    assert signed_out.status_code == 200
    assert signed_out.json() == {"user": None}

    assert register(client).status_code == 200
    login = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "A-valid-pass1!"},
    )
    assert login.status_code == 200
    authenticated = client.get("/api/v1/auth/session")
    assert authenticated.status_code == 200
    assert authenticated.json()["user"]["email"] == "maya@example.com"

    user = db.scalar(select(User).where(User.email == "maya@example.com"))
    assert user is not None
    auth_service.revoke_sessions(db, user.id)
    db.commit()
    stale = client.get("/api/v1/auth/session")
    assert stale.status_code == 200
    assert stale.json() == {"user": None}
    assert "mycare_session" in stale.headers.get("set-cookie", "")


def test_account_deactivation_revokes_sessions_and_retains_records(test_context):
    client, db = test_context
    assert register(client).status_code == 200
    client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "A-valid-pass1!"},
    )
    from app.documents.models import PatientProfile

    profile = client.get("/api/v1/profile").json()
    result = client.delete("/api/v1/auth/account", headers=STATE_HEADERS)
    assert result.status_code == 200
    assert result.json() == {"status": "deactivated"}
    assert client.get("/api/v1/auth/me").status_code == 401

    user = db.scalar(select(User).where(User.email == "maya@example.com"))
    assert user is not None and user.is_active is False
    assert db.get(PatientProfile, profile["id"]) is not None
    assert db.scalar(select(SessionModel).where(SessionModel.user_id == user.id, SessionModel.revoked_at.is_(None))) is None


def test_deactivated_account_reactivates_with_existing_password(test_context):
    client, db = test_context
    assert register(client).status_code == 200
    credentials = {
        "email": "maya@example.com",
        "password": "A-valid-pass1!",
    }
    assert client.post("/api/v1/auth/login", headers=STATE_HEADERS, json=credentials).status_code == 200
    profile = client.get("/api/v1/profile").json()

    deactivated = client.delete("/api/v1/auth/account", headers=STATE_HEADERS)
    assert deactivated.status_code == 200

    duplicate = register(client)
    assert duplicate.status_code == 400
    assert "reactivate" in duplicate.json()["detail"].lower()

    wrong_password = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "Wrong-password1!"},
    )
    assert wrong_password.status_code == 401
    user = db.scalar(select(User).where(User.email == "maya@example.com"))
    assert user is not None and user.is_active is False

    reactivated = client.post("/api/v1/auth/login", headers=STATE_HEADERS, json=credentials)
    assert reactivated.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200

    db.refresh(user)
    assert user is not None and user.is_active is True
    assert client.get("/api/v1/profile").json()["id"] == profile["id"]


def test_state_change_requires_csrf_header(test_context):
    client, _ = test_context
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "maya@example.com", "password": "A-valid-pass1!", "confirmation": "A-valid-pass1!"},
    )
    assert response.status_code == 403
