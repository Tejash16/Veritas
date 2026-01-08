"""Test fixtures.

IMPORTANT: the environment overrides below must run before any `app.*` import —
`get_settings()` is lru_cached, so the first import freezes the configuration.
"""

import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/ on sys.path

_tmp = tempfile.mkdtemp(prefix="veritas-test-")
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["MAX_UPLOAD_MB"] = "1"  # keeps the oversize test cheap (~1.1 MB payload)
os.environ["CORS_ORIGINS"] = ""
# Empty string overrides any key in backend/.env (env vars beat env_file):
# proves the app boots without an AI key
os.environ["GOOGLE_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    # Context manager triggers lifespan (DB init + default-user seeding)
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
