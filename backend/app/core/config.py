"""Central application settings — the single source of truth for configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/ directory — env_file must be absolute because CWD differs between
# `uvicorn app.main:app` (backend/) and `pytest backend/tests` (repo root).
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Security — SECRET_KEY is required: the app refuses to start without it
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Initial admin seeding (app/scripts/seed_admin.py, run from the entrypoint).
    # Both unset → seeding is skipped with a warning.
    ADMIN_USERNAME: str | None = None
    ADMIN_INITIAL_PASSWORD: str | None = None

    # Database — required, no default: the app refuses to start without it
    # (Postgres-only since Phase 2; SQLite support is gone)
    DATABASE_URL: str

    # File uploads
    UPLOAD_DIR: Path = Path("./uploads")
    MAX_UPLOAD_MB: int = 100

    # CORS — empty list disables the middleware entirely
    CORS_ORIGINS: Annotated[list[str], NoDecode] = []

    # AI
    GOOGLE_API_KEY: str | None = None

    # Application
    DEBUG: bool = False
    ENV: str = "development"

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    @field_validator("UPLOAD_DIR", mode="after")
    @classmethod
    def _resolve_upload_dir(cls, v: Path) -> Path:
        return v.expanduser().resolve()

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
