import pytest
from argon2 import PasswordHasher
from sqlalchemy import select

from app.auth.models import Session as SessionModel, User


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
    assert register(client).status_code == 409
    assert register(client, email="second@example.com").status_code == 403


def test_password_validation_and_confirmation(test_context):
    client, _ = test_context
    assert register(client, password="short").status_code == 422
    assert register(client, password="A-valid-pass1!",).status_code == 200


def test_wrong_login_is_generic_and_throttled(test_context):
    client, _ = test_context
    assert register(client).status_code == 200
    for attempt in range(5):
        response = client.post(
            "/api/v1/auth/login",
            headers=STATE_HEADERS,
            json={"email": "maya@example.com", "password": f"wrong-password-{attempt}!"},
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Email or password is incorrect."

    sixth = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": "maya@example.com", "password": "another-wrong-password!"},
    )
    assert sixth.status_code == 429


def test_private_routes_require_session(test_context):
    client, _ = test_context
    assert client.get("/api/v1/auth/me").status_code == 401


def test_state_change_requires_csrf_header(test_context):
    client, _ = test_context
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "maya@example.com", "password": "A-valid-pass1!", "confirmation": "A-valid-pass1!"},
    )
    assert response.status_code == 403
