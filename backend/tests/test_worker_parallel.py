"""process_comprehensive parallelism — the PDF and Excel branches must truly
overlap, fail with the real branch error (not an ExceptionGroup wrapper), and
the final completed write must not clobber branch-written progress keys.

Uses a dedicated seeded user so no demo-account retention math is disturbed.
"""

import asyncio


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _seed_user(username, password="pw-parallel-tests"):
    from app.core.security import hash_password
    from app.db.models import User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        user = User(
            username=username,
            password_hash=hash_password(password),
            role="auditor",
            must_change_password=False,
        )
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def _login(client, username, password="pw-parallel-tests"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _upload_and_enqueue(client, token, tiny_pdf_bytes, tiny_xlsx_bytes):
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
    sid = response.json()["session_id"]
    response = client.post(f"/api/process/comprehensive/{sid}", headers=_auth(token))
    assert response.status_code == 202, response.text
    return sid


def _drain_queue():
    """Claim-and-fail everything queued so tests don't leak into each other."""
    from app.worker import queue

    while True:
        job = queue.claim_one("test:drain")
        if job is None:
            break
        queue.mark_failed(job.id, "drained by test cleanup")


def _claim(locked_by, session_id):
    from app.worker import queue

    claimed = queue.claim_one(locked_by)
    assert claimed is not None
    assert claimed.session_id == session_id
    return claimed


def _session_row(session_id):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        return {
            "status": session.status,
            "error": session.error,
            "result": dict(session.result or {}),
        }
    finally:
        db.close()


def test_branches_run_concurrently_and_final_merge_keeps_progress(
    client, tiny_pdf_bytes, tiny_xlsx_bytes, monkeypatch
):
    """Each branch stub waits for the other's started-event: passes only when
    the branches genuinely overlap. Both also write progress through their own
    sessions; the final completed merge must retain those keys."""
    from app.services.ai.audit_service import AuditService
    from app.services.session_progress import update_session_progress
    from app.worker.main import run_job

    _drain_queue()
    _seed_user("parallel_ok")
    token = _login(client, "parallel_ok")
    sid = _upload_and_enqueue(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)

    pdf_started = asyncio.Event()
    excel_started = asyncio.Event()

    async def fake_extract_pdf(self, pdf_path, cancel_check=None):
        pdf_started.set()
        await asyncio.wait_for(excel_started.wait(), timeout=10)
        update_session_progress(self.session_id, {"pages_completed": 5, "total_pages": 5})
        return {"all_extracted_values": [{"id": "v1", "value": "1234"}]}

    async def fake_analyze_excel(self, excel_path, cancel_check=None):
        excel_started.set()
        await asyncio.wait_for(pdf_started.wait(), timeout=10)
        update_session_progress(self.session_id, {"excel_embeddings_created": 7, "total_excel_cells": 7})
        return {"potential_sources": 3}

    monkeypatch.setattr(AuditService, "extract_pdf", fake_extract_pdf)
    monkeypatch.setattr(AuditService, "analyze_excel", fake_analyze_excel)

    asyncio.run(run_job(_claim("test:parallel-ok", sid)))

    row = _session_row(sid)
    assert row["status"] == "completed", row["error"]
    extraction = row["result"]["extraction"]
    assert extraction["all_pdf_values"] == [{"id": "v1", "value": "1234"}]
    assert extraction["all_excel_values"] == {"count": 3, "values": []}

    # Branch-written progress keys survived the final merge (db.refresh path)
    progress = row["result"]["progress"]
    assert progress["pages_completed"] == 5
    assert progress["excel_embeddings_created"] == 7
    assert progress["message"] == "Processing completed successfully"


def test_excel_failure_fails_job_with_real_error_and_aborts_sibling(
    client, tiny_pdf_bytes, tiny_xlsx_bytes, monkeypatch
):
    """An Excel failure must fail the session with the underlying error text
    (never an ExceptionGroup wrapper), and the PDF branch must stop at its
    next cancel check instead of running to completion."""
    from app.services.ai.audit_service import AuditService
    from app.worker.main import run_job

    _drain_queue()
    _seed_user("parallel_fail")
    token = _login(client, "parallel_fail")
    sid = _upload_and_enqueue(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)

    pdf_finished = asyncio.Event()

    async def fake_extract_pdf(self, pdf_path, cancel_check=None):
        # Poll the cancel check like real page loops do; a sibling failure
        # must abort this loop long before the 30s ceiling.
        for _ in range(600):
            cancel_check()
            await asyncio.sleep(0.05)
        pdf_finished.set()
        return {"all_extracted_values": []}

    async def fake_analyze_excel(self, excel_path, cancel_check=None):
        raise RuntimeError("excel exploded")

    monkeypatch.setattr(AuditService, "extract_pdf", fake_extract_pdf)
    monkeypatch.setattr(AuditService, "analyze_excel", fake_analyze_excel)

    asyncio.run(run_job(_claim("test:parallel-fail", sid)))

    row = _session_row(sid)
    assert row["status"] == "failed"
    assert "excel exploded" in row["error"]
    assert "TaskGroup" not in row["error"]
    assert not pdf_finished.is_set()  # sibling aborted, never ran to the end


def test_pdf_failure_fails_job_with_real_error(
    client, tiny_pdf_bytes, tiny_xlsx_bytes, monkeypatch
):
    from app.services.ai.audit_service import AuditService
    from app.worker.main import run_job

    _drain_queue()
    _seed_user("parallel_pdf_fail")
    token = _login(client, "parallel_pdf_fail")
    sid = _upload_and_enqueue(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)

    async def fake_extract_pdf(self, pdf_path, cancel_check=None):
        raise RuntimeError("pdf exploded")

    async def fake_analyze_excel(self, excel_path, cancel_check=None):
        for _ in range(600):
            cancel_check()
            await asyncio.sleep(0.05)
        return {"potential_sources": 0}

    monkeypatch.setattr(AuditService, "extract_pdf", fake_extract_pdf)
    monkeypatch.setattr(AuditService, "analyze_excel", fake_analyze_excel)

    asyncio.run(run_job(_claim("test:parallel-pdf-fail", sid)))

    row = _session_row(sid)
    assert row["status"] == "failed"
    assert "pdf exploded" in row["error"]
