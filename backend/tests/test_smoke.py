"""Phase 1 smoke tests — run fully offline (no GCP/Vertex configuration required)."""

import os
from pathlib import Path


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ---- Health / root ----------------------------------------------------------

def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "operational"


def test_health_without_ai_key(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["ai_enabled"] is False  # no GCP_PROJECT in the test env


# ---- Auth -------------------------------------------------------------------

def test_login_success(client, demo_token):
    assert demo_token


def test_login_bad_password(client):
    response = client.post("/api/auth/login", json={"username": "demo", "password": "wrong"})
    assert response.status_code == 401


def test_validate_token(client, demo_token):
    response = client.get("/api/auth/validate", headers=_auth(demo_token))
    assert response.status_code == 200
    assert response.json()["username"] == "demo"


def test_validate_missing_header(client):
    # HTTPBearer returns 403 for a missing Authorization header
    assert client.get("/api/auth/validate").status_code == 403


def test_validate_garbage_token(client):
    response = client.get("/api/auth/validate", headers=_auth("not-a-jwt"))
    assert response.status_code == 401


# ---- Uploads ----------------------------------------------------------------

def test_upload_happy_path(uploaded_session):
    assert uploaded_session["session_id"]
    assert uploaded_session["total_files"] == 2
    types = sorted(d["document_type"] for d in uploaded_session["documents"])
    assert types == ["excel", "pdf"]

    # Files stored under UPLOAD_DIR/{session_id}/
    session_dir = Path(os.environ["UPLOAD_DIR"]) / uploaded_session["session_id"]
    assert session_dir.is_dir()
    assert len(list(session_dir.iterdir())) == 2


def test_upload_requires_pdf(client, demo_token, tiny_xlsx_bytes):
    response = client.post(
        "/api/upload/documents",
        headers=_auth(demo_token),
        files=[("files", ("data.xlsx", tiny_xlsx_bytes,
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    assert response.status_code == 400


def test_upload_rejects_fake_pdf_magic_bytes(client, demo_token, tiny_xlsx_bytes):
    response = client.post(
        "/api/upload/documents",
        headers=_auth(demo_token),
        files=[
            ("files", ("evil.pdf", b"this is not a pdf at all", "application/pdf")),
            ("files", ("data.xlsx", tiny_xlsx_bytes,
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 400


def test_upload_rejects_oversize(client, demo_token, tiny_xlsx_bytes):
    big_pdf = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024)  # 2 MB > MAX_UPLOAD_MB=1
    response = client.post(
        "/api/upload/documents",
        headers=_auth(demo_token),
        files=[
            ("files", ("big.pdf", big_pdf, "application/pdf")),
            ("files", ("data.xlsx", tiny_xlsx_bytes,
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 413


def test_uploads_static_mount_removed(client):
    assert client.get("/uploads/anything.pdf").status_code == 404


# ---- Excel viewer -----------------------------------------------------------

def test_excel_meta_requires_auth(client):
    assert client.get("/api/excel/meta", params={"file_id": "abc"}).status_code == 403


def test_excel_meta_traversal_is_dead(client, demo_token):
    response = client.get(
        "/api/excel/meta",
        params={"file_id": "../../app/main.py"},
        headers=_auth(demo_token),
    )
    assert response.status_code == 404


def test_excel_meta_unknown_id(client, demo_token):
    response = client.get(
        "/api/excel/meta",
        params={"file_id": "00000000-0000-0000-0000-000000000000"},
        headers=_auth(demo_token),
    )
    assert response.status_code == 404


def _excel_file_id(uploaded_session):
    return next(d["id"] for d in uploaded_session["documents"] if d["document_type"] == "excel")


def test_excel_meta_real_file(client, demo_token, uploaded_session):
    response = client.get(
        "/api/excel/meta",
        params={"file_id": _excel_file_id(uploaded_session)},
        headers=_auth(demo_token),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sheets"][0]["name"] == "Sheet1"


def test_excel_page_frontend_tile_size(client, demo_token, uploaded_session):
    # The current frontend requests 1250x250 tiles — must stay under the cap
    response = client.get(
        "/api/excel/page",
        params={"file_id": _excel_file_id(uploaded_session), "sheet": "Sheet1",
                "r0": 1, "r1": 1250, "c0": 1, "c1": 250},
        headers=_auth(demo_token),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data"][1][1] == 1234  # B2 clamped into the tile


def test_excel_page_range_cap(client, demo_token, uploaded_session):
    response = client.get(
        "/api/excel/page",
        params={"file_id": _excel_file_id(uploaded_session), "sheet": "Sheet1",
                "r0": 1, "r1": 10_000, "c0": 1, "c1": 100},  # 1,000,000 cells
        headers=_auth(demo_token),
    )
    assert response.status_code == 400


def test_excel_meta_ownership(client, admin_token, uploaded_session):
    # admin does not own demo's document -> 404, no existence leak
    response = client.get(
        "/api/excel/meta",
        params={"file_id": _excel_file_id(uploaded_session)},
        headers=_auth(admin_token),
    )
    assert response.status_code == 404


# ---- Files endpoint ---------------------------------------------------------

def test_files_requires_auth(client):
    assert client.get("/api/files/abc").status_code == 403


def test_files_roundtrip(client, demo_token, uploaded_session, tiny_pdf_bytes):
    pdf_id = next(d["id"] for d in uploaded_session["documents"] if d["document_type"] == "pdf")
    response = client.get(f"/api/files/{pdf_id}", headers=_auth(demo_token))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content == tiny_pdf_bytes


def test_files_ownership(client, admin_token, uploaded_session):
    pdf_id = next(d["id"] for d in uploaded_session["documents"] if d["document_type"] == "pdf")
    assert client.get(f"/api/files/{pdf_id}", headers=_auth(admin_token)).status_code == 404


def test_files_unknown_id(client, demo_token):
    assert client.get("/api/files/does-not-exist", headers=_auth(demo_token)).status_code == 404
