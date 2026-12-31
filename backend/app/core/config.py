from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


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


def get_settings() -> Settings:
    return Settings()
