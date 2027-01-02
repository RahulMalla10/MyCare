from datetime import date, timedelta

from app.main import app
from app.core.config import get_settings


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}
PASSWORD = "A-valid-pass1!"


def register_and_login(client, email: str) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        headers=STATE_HEADERS,
        json={"email": email, "password": PASSWORD, "confirmation": PASSWORD},
    )
    assert registered.status_code == 200
    logged_in = client.post(
        "/api/v1/auth/login",
        headers=STATE_HEADERS,
        json={"email": email, "password": PASSWORD},
    )
    assert logged_in.status_code == 200


def medicine_event(**overrides):
    return {
        "event_type": "medicine",
        "title": "Patient-entered reminder",
        "notes": "Reminder only; follow clinician instructions.",
        "start_date": date.today().isoformat(),
        "start_time": "08:30",
        "recurrence": "daily",
        "repeat_days": [],
        "recurrence_end_date": None,
        "patient_medicine_id": None,
        **overrides,
    }


def test_calendar_requires_authentication_and_empty_account_has_no_events(test_context):
    client, _ = test_context
    response = client.get(
        "/api/v1/calendar",
        params={"start_date": "2027-01-01", "end_date": "2027-01-31"},
    )
    assert response.status_code == 401

    register_and_login(client, "calendar@example.com")
    empty = client.get(
        "/api/v1/calendar",
        params={"start_date": "2027-01-01", "end_date": "2027-01-31"},
    )
    assert empty.status_code == 200
    assert empty.json() == {"events": [], "completions": []}


def test_calendar_supports_recurring_crud_and_occurrence_completion(test_context):
    client, _ = test_context
    register_and_login(client, "calendar@example.com")
    today = date.today()
    end_date = today + timedelta(days=2)

    created = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(),
    )
    assert created.status_code == 201
    event = created.json()
    assert event["title"] == "Patient-entered reminder"
    assert event["recurrence"] == "daily"

    completion_url = f"/api/v1/calendar/{event['id']}/occurrences/{today.isoformat()}"
    completed = client.put(
        completion_url,
        headers=STATE_HEADERS,
        json={"occurrence_date": today.isoformat(), "completed": True},
    )
    assert completed.status_code == 200
    assert completed.json()["completed"] is True
    assert completed.json()["completed_at"]

    listed = client.get(
        "/api/v1/calendar",
        params={"start_date": today.isoformat(), "end_date": end_date.isoformat()},
    )
    assert [item["id"] for item in listed.json()["events"]] == [event["id"]]
    assert listed.json()["completions"][0]["occurrence_date"] == today.isoformat()

    uncompleted = client.put(
        completion_url,
        headers=STATE_HEADERS,
        json={"occurrence_date": today.isoformat(), "completed": False},
    )
    assert uncompleted.status_code == 200
    assert uncompleted.json()["completed"] is False

    update = {
        **medicine_event(title="Updated reminder", start_time="09:15"),
        "version": event["version"],
    }
    updated = client.put(
        f"/api/v1/calendar/{event['id']}",
        headers=STATE_HEADERS,
        json=update,
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated reminder"
    assert updated.json()["version"] == event["version"] + 1

    stale = client.put(
        f"/api/v1/calendar/{event['id']}",
        headers=STATE_HEADERS,
        json=update,
    )
    assert stale.status_code == 409

    deleted = client.delete(
        f"/api/v1/calendar/{event['id']}?version={updated.json()['version']}",
        headers=STATE_HEADERS,
    )
    assert deleted.status_code == 200
    assert client.get(
        "/api/v1/calendar",
        params={"start_date": today.isoformat(), "end_date": end_date.isoformat()},
    ).json()["events"] == []


def test_calendar_rejects_invalid_recurrence_dates_and_completion(test_context):
    client, _ = test_context
    register_and_login(client, "calendar@example.com")
    today = date.today()

    no_time = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(start_time=None),
    )
    assert no_time.status_code == 422

    no_weekdays = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(recurrence="weekly"),
    )
    assert no_weekdays.status_code == 422

    weekly = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(recurrence="weekly", repeat_days=[today.weekday()]),
    )
    assert weekly.status_code == 201
    event_id = weekly.json()["id"]
    tomorrow = today + timedelta(days=1)
    wrong_day = client.put(
        f"/api/v1/calendar/{event_id}/occurrences/{tomorrow.isoformat()}",
        headers=STATE_HEADERS,
        json={"occurrence_date": tomorrow.isoformat(), "completed": True},
    )
    assert wrong_day.status_code == 422

    daily = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(),
    )
    future = client.put(
        f"/api/v1/calendar/{daily.json()['id']}/occurrences/{tomorrow.isoformat()}",
        headers=STATE_HEADERS,
        json={"occurrence_date": tomorrow.isoformat(), "completed": True},
    )
    assert future.status_code == 422

    too_wide = client.get(
        "/api/v1/calendar",
        params={"start_date": today.isoformat(), "end_date": (today + timedelta(days=94)).isoformat()},
    )
    assert too_wide.status_code == 422


def test_calendar_items_and_linked_medicines_are_user_scoped(test_context):
    client, _ = test_context
    settings = app.dependency_overrides[get_settings]()
    settings.allow_multiple_accounts = True
    register_and_login(client, "first-calendar@example.com")
    medicine = client.post(
        "/api/v1/my-medicines",
        headers=STATE_HEADERS,
        json={"name": "Reported medicine", "strength": None, "frequency": None, "still_taking": True},
    )
    assert medicine.status_code == 201
    event = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(title=None, patient_medicine_id=medicine.json()["id"]),
    )
    assert event.status_code == 201

    register_and_login(client, "second-calendar@example.com")
    today = date.today()
    listing = client.get(
        "/api/v1/calendar",
        params={"start_date": today.isoformat(), "end_date": today.isoformat()},
    )
    assert listing.status_code == 200
    assert listing.json()["events"] == []

    foreign_update = client.put(
        f"/api/v1/calendar/{event.json()['id']}",
        headers=STATE_HEADERS,
        json={**medicine_event(patient_medicine_id=medicine.json()["id"], title=None), "version": 1},
    )
    assert foreign_update.status_code == 404
    foreign_reference = client.post(
        "/api/v1/calendar",
        headers=STATE_HEADERS,
        json=medicine_event(title=None, patient_medicine_id=medicine.json()["id"]),
    )
    assert foreign_reference.status_code == 404
