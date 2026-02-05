"""Central application settings — the single source of truth for configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/ directory — env_file must be absolute because CWD differs between
# `uvicorn app.main:app` (backend/) and `pytest backend/tests` (repo root).
BACKEND_DIR = Path(__file__).resolve().parents[2]

# Single source for the API identity reported by FastAPI metadata and `/`.
APP_NAME = "Veritas API"
APP_VERSION = "1.0.0"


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

    # AI — Vertex AI via google-genai. Empty/unset GCP_PROJECT disables AI features.
    # Credentials come from GOOGLE_APPLICATION_CREDENTIALS (read by google-auth
    # directly from the process env, not through Settings).
    GCP_PROJECT: str | None = None
    GCP_LOCATION: str = "global"  # Gemini generation endpoint
    GCP_EMBED_LOCATION: str = "us-central1"  # gemini-embedding-001 is regional
    # Optional convenience for local dev: when set here (e.g. via backend/.env),
    # the client factory exports it to os.environ so google-auth can see it.
    # In Docker it is set directly in the container environment instead.
    GOOGLE_APPLICATION_CREDENTIALS: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-pro"
    EMBED_MODEL: str = "gemini-embedding-001"
    EMBED_DIM: int = 768
    EMBED_BATCH_SIZE: int = 100  # drop via env if Vertex rejects multi-instance requests
    # Vertex quota "online prediction requests per base model per minute" is 5
    # on unupgradable projects — pace embed calls client-side to stay under it.
    EMBED_REQUESTS_PER_MINUTE: int = 5
    # The same 5 RPM quota applies to the Gemini generation model (separate
    # per-base-model bucket) — pace generate calls client-side too.
    GEN_REQUESTS_PER_MINUTE: int = 5
    # gemini-2.5-pro spends thinking tokens from the same max_output_tokens
    # budget; bound it so value-dense pages don't truncate mid-JSON.
    # -1 = provider dynamic default (thinking cannot be fully disabled on pro).
    GEMINI_THINKING_BUDGET: int = 8192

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
