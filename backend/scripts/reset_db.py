from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.core.config import ROOT, Settings, get_settings


BACKEND_ROOT = Path(__file__).resolve().parents[1]
DATABASE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
SQLITE_DRIVERS = {"sqlite", "sqlite+pysqlite"}


def _safe_data_path(path: Path, label: str, data_root: Path) -> Path:
    absolute_path = Path(os.path.abspath(path))
    if absolute_path == data_root or not absolute_path.is_relative_to(data_root):
        raise ValueError(f"{label} must be inside {data_root}.")

    current = absolute_path
    while current != data_root:
        if current.is_symlink():
            raise ValueError(f"Refusing to reset {label} through a symbolic link: {current}")
        current = current.parent

    resolved_path = absolute_path.resolve()
    if not resolved_path.is_relative_to(data_root):
        raise ValueError(f"{label} resolves outside {data_root}.")
    return resolved_path


def _local_data_root() -> Path:
    project_root = ROOT.resolve()
    data_root = project_root / "data"
    if data_root.is_symlink() or not data_root.resolve().is_relative_to(project_root):
        raise ValueError(f"Refusing to reset through a symbolic or external data directory: {data_root}")
    return data_root.resolve()


def _validate_targets(database_path: Path, storage_path: Path) -> tuple[Path, Path]:
    data_root = _local_data_root()
    database_path = _safe_data_path(database_path, "Database file", data_root)
    if database_path.suffix.casefold() not in DATABASE_SUFFIXES:
        raise ValueError("The SQLite database file must use a .db, .sqlite, or .sqlite3 extension.")

    storage_path = _safe_data_path(storage_path, "Document storage directory", data_root)
    if storage_path.name != "documents":
        raise ValueError("Document storage must be a dedicated directory named 'documents' under data/.")
    if (
        database_path == storage_path
        or database_path.is_relative_to(storage_path)
        or storage_path.is_relative_to(database_path)
    ):
        raise ValueError("The database file and document storage directory must be separate.")

    return database_path, storage_path


def resolve_reset_targets(settings: Settings) -> tuple[Path, Path]:
    project_root = ROOT.resolve()

    database_url = make_url(settings.database_url)
    if database_url.drivername not in SQLITE_DRIVERS:
        raise ValueError("The development reset only supports a local SQLite database.")
    if (
        database_url.database in (None, "", ":memory:")
        or database_url.query.get("mode") == "memory"
    ):
        raise ValueError("The development reset requires a file-backed SQLite database.")

    database_path = Path(database_url.database)
    if not database_path.is_absolute():
        database_path = project_root / database_path

    storage_path = Path(settings.document_storage_dir)
    if not storage_path.is_absolute():
        storage_path = project_root / storage_path
    return _validate_targets(database_path, storage_path)


def _validate_existing_targets(database_path: Path, storage_path: Path) -> None:
    for path in (
        database_path,
        Path(f"{database_path}-wal"),
        Path(f"{database_path}-shm"),
        Path(f"{database_path}-journal"),
    ):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"Refusing to remove a non-file database target: {path}")

    if storage_path.is_symlink() or (storage_path.exists() and not storage_path.is_dir()):
        raise ValueError(f"Refusing to remove a non-directory document target: {storage_path}")


def upgrade_database() -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(config, "head")


def reset_local_data(
    database_path: Path,
    storage_path: Path,
    migrate: Callable[[], None],
) -> None:
    database_path, storage_path = _validate_targets(database_path, storage_path)
    _validate_existing_targets(database_path, storage_path)

    database_files = (
        database_path,
        Path(f"{database_path}-wal"),
        Path(f"{database_path}-shm"),
        Path(f"{database_path}-journal"),
    )
    for path in database_files:
        if path.exists():
            path.unlink()

    database_path.parent.mkdir(parents=True, exist_ok=True)
    migrate()

    if storage_path.exists():
        shutil.rmtree(storage_path)


def main() -> int:
    try:
        database_path, storage_path = resolve_reset_targets(get_settings())
    except ValueError as error:
        print(f"Refusing to reset local data: {error}", file=sys.stderr)
        return 2

    print("This will permanently remove all local MyCare account and health data.")
    print(f"SQLite database: {database_path}")
    print(f"Stored documents: {storage_path}")
    print("The database will be recreated at the current Alembic migration head.")
    print("Seed PDFs, source code, .env, and local model files will be preserved.")
    print(
        "The idle backend can remain running and will reconnect after reset. "
        "Do not send requests until the reset completes."
    )
    if input('Type "RESET" to continue: ') != "RESET":
        print("Reset cancelled; no data was removed.")
        return 0

    reset_local_data(database_path, storage_path, upgrade_database)
    print("Local MyCare data was reset.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
