from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.core.config import get_settings
from app.documents.models import PatientProfile
from app.history.models import DoctorVisit, Habit, HistoryEntry, PatientMedicine


STATE_HEADERS = {"X-MyCare-Request": "1", "Origin": "http://testserver"}
PASSWORD = "A-valid-pass1!"


def register_and_login(client, email: str = "first@example.com") -> None:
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


def test_profile_updates_require_current_version(test_context):
    client, _ = test_context
    assert client.get("/api/v1/profile").status_code == 401
    register_and_login(client)

    profile = client.get("/api/v1/profile")
    assert profile.status_code == 200
    assert profile.json()["version"] == 1
    assert profile.json()["source_type"] == "PATIENT_ENTERED"

    update = {
        "full_name": " Maya Example ",
        "birth_year": 1980,
        "emergency_contact": "Family contact",
        "version": 1,
    }
    saved = client.put("/api/v1/profile", headers=STATE_HEADERS, json=update)
    assert saved.status_code == 200
    assert saved.json()["full_name"] == "Maya Example"
    assert saved.json()["version"] == 2

    stale = client.put("/api/v1/profile", headers=STATE_HEADERS, json=update)
    assert stale.status_code == 409
    assert client.get("/api/v1/profile").json()["full_name"] == "Maya Example"

    future_birth_year = {**update, "birth_year": date.today().year + 1, "version": 2}
    invalid = client.put("/api/v1/profile", headers=STATE_HEADERS, json=future_birth_year)
    assert invalid.status_code == 422

    full_date = client.put(
        "/api/v1/profile",
        headers=STATE_HEADERS,
        json={
            "full_name": "Maya Example",
            "date_of_birth": "1980-04-12",
            "emergency_contact": "Family contact",
            "version": 2,
        },
    )
    assert full_date.status_code == 200
    assert full_date.json()["date_of_birth"] == "1980-04-12"
    assert full_date.json()["birth_year"] == 1980

    cleared_full_date = client.put(
        "/api/v1/profile",
        headers=STATE_HEADERS,
        json={
            "full_name": "Maya Example",
            "date_of_birth": None,
            "emergency_contact": "Family contact",
            "version": 3,
        },
    )
    assert cleared_full_date.status_code == 200
    assert cleared_full_date.json()["date_of_birth"] is None
    assert cleared_full_date.json()["birth_year"] == 1980


def test_parallel_first_profile_and_habits_reads_are_idempotent(test_context):
    client, db = test_context
    register_and_login(client)

    with ThreadPoolExecutor(max_workers=2) as executor:
        profile_request = executor.submit(client.get, "/api/v1/profile")
        habits_request = executor.submit(client.get, "/api/v1/habits")
        profile = profile_request.result()
        habits = habits_request.result()

    assert profile.status_code == 200
    assert habits.status_code == 200
    assert db.query(PatientProfile).count() == 1
    assert db.query(Habit).count() == 1


def test_history_validates_dates_versions_and_recoverable_deletion(test_context):
    client, db = test_context
    register_and_login(client)
    csrf_rejected = client.post(
        "/api/v1/history",
        headers={"Origin": "http://testserver"},
        json={"kind": "illness", "title": "Missing CSRF header"},
    )
    assert csrf_rejected.status_code == 403

    create = client.post(
        "/api/v1/history",
        headers=STATE_HEADERS,
        json={
            "kind": "symptom",
            "title": "  Headache  ",
            "details": "Occasional",
            "start_date": None,
            "end_date": None,
        },
    )
    assert create.status_code == 201
    entry = create.json()
    assert entry["title"] == "Headache"
    assert entry["start_date"] is None
    assert entry["source_type"] == "PATIENT_ENTERED"
    assert entry["version"] == 1

    future_date = (date.today() + timedelta(days=1)).isoformat()
    future = client.post(
        "/api/v1/history",
        headers=STATE_HEADERS,
        json={"kind": "illness", "title": "Future", "start_date": future_date},
    )
    assert future.status_code == 422

    date_order = client.post(
        "/api/v1/history",
        headers=STATE_HEADERS,
        json={
            "kind": "illness",
            "title": "Invalid dates",
            "start_date": date.today().isoformat(),
            "end_date": (date.today() - timedelta(days=1)).isoformat(),
        },
    )
    assert date_order.status_code == 422

    update = client.put(
        f"/api/v1/history/{entry['id']}",
        headers=STATE_HEADERS,
        json={
            "kind": "symptom",
            "title": "Recurring headache",
            "details": "Patient-reported",
            "start_date": None,
            "end_date": None,
            "version": 1,
        },
    )
    assert update.status_code == 200
    assert update.json()["version"] == 2

    stale = client.put(
        f"/api/v1/history/{entry['id']}",
        headers=STATE_HEADERS,
        json={
            "kind": "symptom",
            "title": "Stale edit",
            "details": None,
            "start_date": None,
            "end_date": None,
            "version": 1,
        },
    )
    assert stale.status_code == 409

    stale_delete = client.delete(
        f"/api/v1/history/{entry['id']}?version=1",
        headers=STATE_HEADERS,
    )
    assert stale_delete.status_code == 409

    deleted = client.delete(f"/api/v1/history/{entry['id']}?version=2", headers=STATE_HEADERS)
    assert deleted.status_code == 200
    assert client.get("/api/v1/history").json() == []
    tombstone = db.get(HistoryEntry, entry["id"])
    assert tombstone is not None and tombstone.deleted_at is not None


def test_patient_medicines_remain_patient_entered_and_are_soft_deleted(test_context):
    client, db = test_context
    register_and_login(client)

    created = client.post(
        "/api/v1/my-medicines",
        headers=STATE_HEADERS,
        json={
            "name": "Example medicine",
            "strength": "10 mg",
            "frequency": "As reported by patient",
            "still_taking": True,
        },
    )
    assert created.status_code == 201
    medicine = created.json()
    assert medicine["source_type"] == "PATIENT_ENTERED"
    assert medicine["still_taking"] is True

    updated = client.put(
        f"/api/v1/my-medicines/{medicine['id']}",
        headers=STATE_HEADERS,
        json={
            "name": "Example medicine",
            "strength": "10 mg",
            "frequency": "Updated patient report",
            "still_taking": False,
            "version": 1,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    deleted = client.delete(
        f"/api/v1/my-medicines/{medicine['id']}?version=2",
        headers=STATE_HEADERS,
    )
    assert deleted.status_code == 200
    assert client.get("/api/v1/my-medicines").json() == []
    tombstone = db.get(PatientMedicine, medicine["id"])
    assert tombstone is not None and tombstone.deleted_at is not None


def test_habits_version_and_patient_data_isolation(test_context):
    client, db = test_context
    register_and_login(client)

    profile = client.get("/api/v1/profile").json()
    profile_update = client.put(
        "/api/v1/profile",
        headers=STATE_HEADERS,
        json={
            "full_name": "Primary account",
            "birth_year": None,
            "emergency_contact": None,
            "version": profile["version"],
        },
    )
    assert profile_update.status_code == 200

    habits = client.get("/api/v1/habits")
    assert habits.status_code == 200
    assert habits.json()["version"] == 1
    assert habits.json()["source_type"] == "PATIENT_ENTERED"

    update = client.put(
        "/api/v1/habits",
        headers=STATE_HEADERS,
        json={
            "activity": "Walking",
            "tobacco": None,
            "alcohol": None,
            "notes": None,
            "version": 1,
        },
    )
    assert update.status_code == 200
    assert update.json()["version"] == 2
    assert db.query(Habit).one().activity == "Walking"

    stale = client.put(
        "/api/v1/habits",
        headers=STATE_HEADERS,
        json={
            "activity": "Stale",
            "tobacco": None,
            "alcohol": None,
            "notes": None,
            "version": 1,
        },
    )
    assert stale.status_code == 409

    entry = client.post(
        "/api/v1/history",
        headers=STATE_HEADERS,
        json={"kind": "allergy", "title": "Pollen"},
    ).json()
    medicine = client.post(
        "/api/v1/my-medicines",
        headers=STATE_HEADERS,
        json={"name": "Primary medicine", "still_taking": True},
    ).json()
    settings = client.app.dependency_overrides[get_settings]()
    settings.allow_multiple_accounts = True
    register_and_login(client, "second@example.com")

    assert client.get("/api/v1/profile").json()["full_name"] is None
    assert client.get("/api/v1/history").json() == []
    assert client.get("/api/v1/my-medicines").json() == []
    assert client.put(
        f"/api/v1/history/{entry['id']}",
        headers=STATE_HEADERS,
        json={
            "kind": "allergy",
            "title": "Changed by other account",
            "details": None,
            "start_date": None,
            "end_date": None,
            "version": 1,
        },
    ).status_code == 404
    assert client.put(
        f"/api/v1/my-medicines/{medicine['id']}",
        headers=STATE_HEADERS,
        json={
            "name": "Changed by other account",
            "strength": None,
            "frequency": None,
            "still_taking": True,
            "version": 1,
        },
    ).status_code == 404
    assert db.query(HistoryEntry).filter(HistoryEntry.id == entry["id"]).one().title == "Pollen"
    assert db.query(PatientMedicine).filter(PatientMedicine.id == medicine["id"]).one().name == "Primary medicine"


def test_doctor_visits_validate_follow_up_and_support_versioned_soft_delete(test_context):
    client, db = test_context
    register_and_login(client)
    visit_date = date.today() - timedelta(days=5)
    created = client.post(
        "/api/v1/doctor-visits",
        headers=STATE_HEADERS,
        json={
            "institution_name": "  City Clinic ",
            "doctor_name": " Dr. Lee ",
            "visit_date": visit_date.isoformat(),
            "follow_up_needed": True,
            "follow_up_date": (date.today() + timedelta(days=5)).isoformat(),
            "follow_up_notes": " Bring test results ",
        },
    )
    assert created.status_code == 201
    visit = created.json()
    assert visit["institution_name"] == "City Clinic"
    assert visit["doctor_name"] == "Dr. Lee"
    assert visit["follow_up_notes"] == "Bring test results"
    assert visit["version"] == 1

    invalid_follow_up = client.post(
        "/api/v1/doctor-visits",
        headers=STATE_HEADERS,
        json={
            "institution_name": "City Clinic",
            "doctor_name": "Dr. Lee",
            "visit_date": visit_date.isoformat(),
            "follow_up_needed": False,
            "follow_up_date": date.today().isoformat(),
        },
    )
    assert invalid_follow_up.status_code == 422

    updated = client.put(
        f"/api/v1/doctor-visits/{visit['id']}",
        headers=STATE_HEADERS,
        json={
            "institution_name": "City Clinic",
            "doctor_name": "Dr. Lee",
            "visit_date": visit_date.isoformat(),
            "follow_up_needed": False,
            "follow_up_date": None,
            "follow_up_notes": None,
            "version": 1,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    deleted = client.delete(
        f"/api/v1/doctor-visits/{visit['id']}?version=2",
        headers=STATE_HEADERS,
    )
    assert deleted.status_code == 200
    assert client.get("/api/v1/doctor-visits").json() == []
    stored = db.get(DoctorVisit, visit["id"])
    assert stored is not None and stored.deleted_at is not None
