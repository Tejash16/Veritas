"""Test fixtures.

Tests run against a real Postgres (Phase 2 dropped SQLite entirely). Start the
compose database first:

    docker compose up -d postgres

then run `pytest` from backend/. Override the connection with TEST_DATABASE_URL
if your Postgres lives elsewhere (the user must be able to create databases).
The veritas_test database is dropped and recreated on every run.

IMPORTANT: the environment overrides below must run before any `app.*` import —
`get_settings()` is lru_cached, so the first import freezes the configuration.
"""

import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))  # backend/ on sys.path

_tmp = tempfile.mkdtemp(prefix="veritas-test-")
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://veritas:change-me-dev-only@127.0.0.1:5432/veritas_test",
)
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MAX_UPLOAD_MB"] = "1"  # keeps the oversize test cheap (~1.1 MB payload)
os.environ["CORS_ORIGINS"] = ""
# Empty string overrides any value in backend/.env (env vars beat env_file):
# proves the app boots without any GCP/Vertex configuration
os.environ["GCP_PROJECT"] = ""
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = ""


def _recreate_test_database() -> None:
    """Drop and recreate the test database, then migrate and seed it."""
    import psycopg
    from sqlalchemy.engine.url import make_url

    url = make_url(os.environ["DATABASE_URL"])
    test_db_name = url.database

    # Connect to the maintenance DB to drop/create the test DB
    admin_dsn = (
        f"postgresql://{url.username}:{url.password}"
        f"@{url.host}:{url.port or 5432}/postgres"
    )
    try:
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{test_db_name}" WITH (FORCE)')
            conn.execute(f'CREATE DATABASE "{test_db_name}"')
    except psycopg.OperationalError as e:
        raise RuntimeError(
            "Cannot reach Postgres for tests — start it with "
            "`docker compose up -d postgres` (or set TEST_DATABASE_URL)."
        ) from e

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")

    _seed_test_users()


def _seed_test_users() -> None:
    """Seed the two accounts the fixtures log in as (demo seeding is gone in Phase 3)."""
    from app.core.security import hash_password
    from app.db.models import User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        for username, password, role in (("demo", "demo123", "auditor"), ("admin", "admin123", "admin")):
            db.add(User(
                username=username,
                password_hash=hash_password(password),
                role=role,
                must_change_password=False,
            ))
        db.commit()
    finally:
        db.close()


_recreate_test_database()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    # Context manager triggers lifespan (logging setup + upload dir creation)
    with TestClient(create_app()) as c:
        yield c


def _login(client, username, password):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture(scope="session")
def demo_token(client):
    return _login(client, "demo", "demo123")


@pytest.fixture(scope="session")
def admin_token(client):
    return _login(client, "admin", "admin123")


@pytest.fixture(scope="session")
def tiny_pdf_bytes():
    import fitz  # PyMuPDF

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Veritas test PDF: revenue 1234")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(scope="session")
def tiny_xlsx_bytes():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = "Metric"
    ws["B1"] = "Value"
    ws["A2"] = "Revenue"
    ws["B2"] = 1234
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="session")
def uploaded_session(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    """One successful upload shared by the excel/files tests."""
    response = client.post(
        "/api/upload/documents",
        headers={"Authorization": f"Bearer {demo_token}"},
        files=[
            ("files", ("report.pdf", tiny_pdf_bytes, "application/pdf")),
            ("files", ("data.xlsx", tiny_xlsx_bytes,
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 200, response.text
    return response.json()
