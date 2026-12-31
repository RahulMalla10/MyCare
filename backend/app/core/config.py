from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    database_url: str = f"sqlite:///{ROOT / 'data' / 'mycare.db'}"
    allow_multiple_accounts: bool = False
    allowed_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000,http://testserver"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    session_idle_minutes: int = 30
    session_absolute_hours: int = 8
    session_cookie_name: str = "mycare_session"
    cookie_secure: bool = False
    document_storage_dir: Path = ROOT / "data" / "documents"
    seed_document_dir: Path = ROOT / "seed" / "documents"
    reviewed_facts_path: Path = ROOT / "prototype" / "data" / "facts.json"
    max_document_bytes: int = 20 * 1024 * 1024
    max_document_pages: int = 100
    max_image_pixels: int = 40_000_000
    tesseract_command: str = "tesseract"


def get_settings() -> Settings:
    settings = Settings()
    url = make_url(settings.database_url)
    if url.drivername == "sqlite" and url.database not in (None, "", ":memory:"):
        database_path = Path(url.database)
        if not database_path.is_absolute():
            database_path = ROOT / database_path
        settings.database_url = url.set(database=str(database_path.resolve())).render_as_string(hide_password=False)
    return settings
