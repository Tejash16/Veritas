"""Phase 4 API tests — 202 enqueue, slim status shapes, preview endpoint,
validation data without base64.

No worker runs under pytest, so enqueued jobs stay 'queued'; these tests assert
the enqueue/response contracts only. Each test uploads its own session to keep
the shared uploaded_session fixture (and test_smoke's dir assertion) pristine.
"""


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes):
    response = client.post(
        "/api/upload/documents",
        headers=_auth(token),
        files=[
            ("files", ("report.pdf", tiny_pdf_bytes, "application/pdf")),
            ("files", ("data.xlsx", tiny_xlsx_bytes,
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def _seed_session_result(session_id, patch, status=None):
    from app.db.models import AuditSession, merge_result
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        merge_result(session, patch)
        if status is not None:
            session.status = status
        db.commit()
    finally:
        db.close()


def _get_session_result(session_id):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        return dict(session.result or {})
    finally:
        db.close()


# ---- Process start: 202 + job row --------------------------------------------

def test_process_start_enqueues_job(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    from app.db.models import Job
    from app.db.session import SessionLocal

    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)

    response = client.post(f"/api/process/comprehensive/{sid}", headers=_auth(demo_token))
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["job_id"]
    assert body["session_id"] == sid

    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == body["job_id"]).first()
        assert job is not None
        assert job.type == "process_comprehensive"
        assert job.status == "queued"
        assert job.session_id == sid
    finally:
        db.close()

    # Session flipped to queued
    status = client.get(f"/api/process/status/{sid}", headers=_auth(demo_token)).json()
    assert status["status"] == "queued"

    # Duplicate enqueue while the first job is still queued -> 409
    response = client.post(f"/api/process/comprehensive/{sid}", headers=_auth(demo_token))
    assert response.status_code == 409


def test_process_start_unknown_session(client, demo_token):
    response = client.post(
        "/api/process/comprehensive/00000000-0000-0000-0000-000000000000",
        headers=_auth(demo_token),
    )
    assert response.status_code == 404


# ---- Slim status endpoints ----------------------------------------------------

def test_process_status_is_slim(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)

    response = client.get(f"/api/process/status/{sid}", headers=_auth(demo_token))
    assert response.status_code == 200
    assert set(response.json().keys()) == {"status", "progress", "error"}
    assert len(response.content) < 1024

    # Even with a completed session carrying a huge extraction blob, the
    # status response must not ship it.
    _seed_session_result(
        sid,
        {
            "extraction": {"all_pdf_values": [{"value": str(i), "junk": "x" * 100} for i in range(2000)]},
            "progress": {"message": "Processing completed successfully", "pages_completed": 1, "total_pages": 1},
        },
        status="completed",
    )
    response = client.get(f"/api/process/status/{sid}", headers=_auth(demo_token))
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"status", "progress", "error"}
    assert body["status"] == "completed"
    assert body["progress"]["pages_completed"] == 1
    assert "extraction_results" not in body
    assert len(response.content) < 1024


def test_audit_status_is_slim(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    _seed_session_result(sid, {"validated": {
        "pdf_values": [{"id": "v1", "value": "1234"}],
        "excel_values": {"count": 1, "values": []},
    }})

    response = client.post(f"/api/validation/start-direct-audit/{sid}", headers=_auth(demo_token))
    assert response.status_code == 202, response.text
    aid = response.json()["audit_session_id"]

    # Seed a fat audit_results blob and confirm status stays slim
    _seed_session_result(
        aid,
        {"audit_results": {"detailed_results": [{"reasoning": "y" * 200} for _ in range(500)]},
         "progress": {"current_batch": 1, "total_batches": 1, "message": "done"}},
        status="completed",
    )
    response = client.get(f"/api/audit/status/{aid}", headers=_auth(demo_token))
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"status", "progress", "error"}
    assert body["progress"]["total_batches"] == 1
    assert len(response.content) < 1024

    # The heavy payload still flows through the results endpoint
    response = client.get(f"/api/audit/results/{aid}", headers=_auth(demo_token))
    assert response.status_code == 200
    assert response.json()["audit_results"]["detailed_results"]


# ---- Direct audit enqueue ------------------------------------------------------

def test_start_direct_audit_enqueues_job(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    from app.db.models import AuditSession, Job
    from app.db.session import SessionLocal

    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    _seed_session_result(sid, {"validated": {
        "pdf_values": [{"id": "v1", "value": "1234"}],
        "excel_values": {"count": 1, "values": []},
    }})

    response = client.post(f"/api/validation/start-direct-audit/{sid}", headers=_auth(demo_token))
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "audit_started"
    assert body["job_id"]
    aid = body["audit_session_id"]

    db = SessionLocal()
    try:
        audit_session = db.query(AuditSession).filter(AuditSession.id == aid).first()
        assert audit_session.kind == "direct_audit"
        assert audit_session.status == "queued"
        assert audit_session.parent_id == sid
        job = db.query(Job).filter(Job.id == body["job_id"]).first()
        assert job.type == "direct_audit"
        assert job.status == "queued"
        assert job.session_id == aid
    finally:
        db.close()


def test_start_direct_audit_requires_values(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    response = client.post(f"/api/validation/start-direct-audit/{sid}", headers=_auth(demo_token))
    assert response.status_code == 400


def test_start_direct_audit_conflicts_while_audit_active(
    client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes
):
    """One audit at a time per process: while the first audit job is still
    queued (no worker under pytest), a second start is a 409."""
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    _seed_session_result(sid, {"validated": {
        "pdf_values": [{"id": "v1", "value": "1234"}],
        "excel_values": {"count": 1, "values": []},
    }})

    first = client.post(f"/api/validation/start-direct-audit/{sid}", headers=_auth(demo_token))
    assert first.status_code == 202, first.text

    second = client.post(f"/api/validation/start-direct-audit/{sid}", headers=_auth(demo_token))
    assert second.status_code == 409


# ---- Preview endpoint -----------------------------------------------------------

def _write_preview(session_id, tiny_pdf_bytes, tmp_path):
    from app.services.storage import preview_dir
    from app.worker.handlers import render_previews

    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(tiny_pdf_bytes)
    return render_previews(str(pdf_path), preview_dir(session_id))


def test_preview_endpoint(client, demo_token, admin_token, tiny_pdf_bytes, tiny_xlsx_bytes, tmp_path):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    count = _write_preview(sid, tiny_pdf_bytes, tmp_path)
    assert count == 1

    # Happy path: PNG bytes with a cache header
    response = client.get(f"/api/sessions/{sid}/preview/1", headers=_auth(demo_token))
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert "private" in response.headers.get("cache-control", "")

    # Missing page -> 404
    assert client.get(f"/api/sessions/{sid}/preview/2", headers=_auth(demo_token)).status_code == 404

    # Ownership: another user -> 404, no existence leak
    assert client.get(f"/api/sessions/{sid}/preview/1", headers=_auth(admin_token)).status_code == 404

    # Malformed page numbers -> validation error
    assert client.get(f"/api/sessions/{sid}/preview/abc", headers=_auth(demo_token)).status_code == 422
    assert client.get(f"/api/sessions/{sid}/preview/0", headers=_auth(demo_token)).status_code == 422

    # No auth -> 403 (HTTPBearer)
    assert client.get(f"/api/sessions/{sid}/preview/1").status_code == 403

    # Unknown session -> 404
    assert client.get(
        "/api/sessions/00000000-0000-0000-0000-000000000000/preview/1",
        headers=_auth(demo_token),
    ).status_code == 404


# ---- Validation data: URLs, no base64, no DB write-back --------------------------

def test_validation_data_returns_preview_urls(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    _seed_session_result(
        sid,
        {
            "extraction": {
                "all_pdf_values": [{"id": "v1", "value": "1234"}],
                "all_excel_values": {"count": 1, "values": []},
            },
            "validated": {
                "pdf_values": [{"id": "v1", "value": "1234"}],
                "excel_values": {"count": 1, "values": []},
            },
            "preview": {"page_count": 1},
        },
        status="completed",
    )

    response = client.get(f"/api/validation/data/{sid}", headers=_auth(demo_token))
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["document_preview"]["total_pages"] == 1
    assert body["document_preview"]["pages"] == [
        {"page_number": 1, "url": f"/api/sessions/{sid}/preview/1"}
    ]
    assert "image_data" not in response.text
    assert body["validation_statistics"]["total_pages"] == 1

    # The endpoint is read-only now: no validation_data blob persisted
    assert "validation_data" not in _get_session_result(sid)


def test_validation_data_without_extraction_404(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    sid = _upload(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes)
    response = client.get(f"/api/validation/data/{sid}", headers=_auth(demo_token))
    assert response.status_code == 404
