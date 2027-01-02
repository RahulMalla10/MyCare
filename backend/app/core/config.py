from pathlib import Path
from urllib.parse import urlparse

from pydantic import SecretStr, field_validator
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
    allow_multiple_accounts: bool = True
    allowed_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000,http://testserver"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"
    session_idle_minutes: int = 30
    session_absolute_hours: int = 8
    session_cookie_name: str = "mycare_session"
    cookie_secure: bool = False
    document_storage_dir: Path = ROOT / "data" / "documents"
    seed_document_dir: Path = ROOT / "seed" / "documents"
    reviewed_facts_path: Path = ROOT / "prototype" / "data" / "facts.json"
    assistant_url: str = "http://127.0.0.1:8081"
    assistant_api_key: SecretStr | None = None
    assistant_context_size: int = 8192
    assistant_max_output_tokens: int = 1200
    assistant_auto_start: bool = True
    assistant_server_executable: str = "llama-server"
    assistant_model_path: Path = ROOT / "models" / "Qwen3.5-4B-Q4_K_M.gguf"
    max_document_bytes: int = 20 * 1024 * 1024
    max_document_pages: int = 100
    max_image_pixels: int = 40_000_000
    tesseract_command: str = "tesseract"

    @field_validator("assistant_url")
    @classmethod
    def require_loopback_assistant_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Assistant URL must be an HTTP loopback address.")
        return value.rstrip("/")


def get_settings() -> Settings:
    settings = Settings()
    url = make_url(settings.database_url)
    if url.drivername == "sqlite" and url.database not in (None, "", ":memory:"):
        database_path = Path(url.database)
        if not database_path.is_absolute():
            database_path = ROOT / database_path
        settings.database_url = url.set(database=str(database_path.resolve())).render_as_string(hide_password=False)
    return settings
