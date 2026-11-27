from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'app.db'}"
    uploads_dir: Path = BACKEND_DIR / "data" / "uploads"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    app_monthly_budget_usd: float = 5.0
    user_monthly_budget_usd: float = 0.25
    ai_max_input_tokens: int = 50_000
    ai_hourly_call_limit: int = 300
    ai_request_timeout_s: float = 60.0
    max_upload_bytes: int = 26214400
    max_pdf_pages: int = 150
    jobs_worker_enabled: bool = True
    jobs_poll_interval_s: float = 0.5
    log_level: str = "INFO"
    auth_mode: Literal["local", "password"] = "local"
    signup_code: SecretStr | None = None
    session_days: int = 30
    cookie_secure: bool = True
    static_dir: Path | None = None
    run_migrations_on_startup: bool = True
    r2_bucket: str | None = None
    r2_endpoint: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def _postgres_driver(cls, v: str) -> str:
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, v):
        if isinstance(v, SecretStr):
            v = v.get_secret_value()
        if isinstance(v, str) and not v.strip():
            return None
        if isinstance(v, str):
            return v.strip()
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
