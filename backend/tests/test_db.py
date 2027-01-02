from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.core.db import engine
from scripts import reset_db


def test_sqlite_engine_does_not_keep_connections_after_reset():
    assert isinstance(engine.pool, NullPool)


def test_reset_database_can_be_reopened_without_restarting_engine(tmp_path, monkeypatch):
    data_root = tmp_path.resolve()
    database_path = data_root / "mycare.db"
    storage_path = data_root / "documents"
    storage_path.mkdir()
    (storage_path / "uploaded.pdf").write_bytes(b"document")
    monkeypatch.setattr(reset_db, "_local_data_root", lambda: data_root)

    sqlite_engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
        poolclass=NullPool,
    )
    with sqlite_engine.begin() as connection:
        connection.execute(text("CREATE TABLE stale_data (value INTEGER)"))
        connection.execute(text("INSERT INTO stale_data VALUES (1)"))

    def migrate() -> None:
        with sqlite_engine.begin() as connection:
            connection.execute(text("CREATE TABLE fresh_data (value INTEGER)"))
            connection.execute(text("INSERT INTO fresh_data VALUES (2)"))

    reset_db.reset_local_data(database_path, storage_path, migrate)
    with sqlite_engine.connect() as connection:
        value = connection.scalar(text("SELECT value FROM fresh_data"))

    assert value == 2
    assert not storage_path.exists()
    sqlite_engine.dispose()
