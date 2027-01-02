from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.core.db import Base
from app.history.models import Habit, HistoryEntry, PatientMedicine


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_patient_history_migration_adopts_existing_tables(monkeypatch, tmp_path):
    database_url = f"sqlite:///{tmp_path / 'legacy.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.chdir(BACKEND_ROOT)
    config = Config(str(BACKEND_ROOT / "alembic.ini"))

    command.upgrade(config, "20261231_002")
    engine = create_engine(database_url)
    try:
        Base.metadata.create_all(
            bind=engine,
            tables=[HistoryEntry.__table__, PatientMedicine.__table__, Habit.__table__],
        )
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (email, password_hash, failed_count, is_active, created_at) "
                    "VALUES ('legacy@example.com', 'hash', 0, 1, '2026-12-31 12:00:00')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO patient_profiles (user_id, created_at) "
                    "VALUES (1, '2026-12-31 12:00:00')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO history_entries "
                    "(patient_id, kind, title, version, created_at, updated_at) "
                    "VALUES (1, 'illness', 'preserved history', 1, "
                    "'2026-12-31 12:00:00', '2026-12-31 12:00:00')"
                )
            )

        command.upgrade(config, "head")
        with engine.connect() as connection:
            columns = {
                column["name"]
                for column in inspect(connection).get_columns("patient_profiles")
            }
            visit_columns = {
                column["name"]
                for column in inspect(connection).get_columns("doctor_visits")
            }
            title = connection.scalar(text("SELECT title FROM history_entries"))
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))

        assert {"emergency_contact", "version"} <= columns
        assert "date_of_birth" in columns
        assert {"institution_name", "doctor_name", "follow_up_date"} <= visit_columns
        assert title == "preserved history"
        assert revision == "20270101_006"

        command.downgrade(config, "20261231_003")
        command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20270101_006"
            tables = set(inspect(connection).get_table_names())
            assert {"calendar_events", "calendar_occurrences"} <= tables
    finally:
        engine.dispose()
