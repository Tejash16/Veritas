"""Phase 4 job-queue tests — claiming, reaping, run_job bookkeeping, previews.

No worker process runs under pytest; these tests drive the queue functions and
run_job() directly against the real test Postgres.
"""

import asyncio

from sqlalchemy import text


# ---- Helpers ----------------------------------------------------------------

def _make_session_and_job(kind="validation", job_type="process_comprehensive"):
    """Insert a session + queued job directly; returns (session_id, job_id)."""
    from app.db.models import AuditSession, Job, User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "demo").first()
        session = AuditSession(user_id=user.id, kind=kind, status="queued", result={})
        db.add(session)
        db.flush()
        job = Job(session_id=session.id, type=job_type, payload={})
        db.add(job)
        db.commit()
        return session.id, job.id
    finally:
        db.close()


def _job_row(job_id):
    from app.db.models import Job
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        db.refresh(job)
        return {
            "status": job.status, "attempts": job.attempts,
            "locked_by": job.locked_by, "error": job.error,
        }
    finally:
        db.close()


def _session_row(session_id):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        return {"status": session.status, "error": session.error}
    finally:
        db.close()


def _age_heartbeat(job_id, minutes=10):
    from app.db.session import engine

    with engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs SET heartbeat_at = now() - make_interval(mins => :m) WHERE id = :id"),
            {"m": minutes, "id": job_id},
        )


def _drain_queue():
    """Claim-and-fail everything queued so tests don't leak into each other."""
    from app.worker import queue

    while True:
        job = queue.claim_one("test:drain")
        if job is None:
            break
        queue.mark_failed(job.id, "drained by test cleanup")


# ---- Claiming ---------------------------------------------------------------

def test_claim_one_locks_and_increments(client):
    _drain_queue()
    from app.worker import queue

    session_id, job_id = _make_session_and_job()

    claimed = queue.claim_one("test:1")
    assert claimed is not None
    assert claimed.id == job_id
    assert claimed.session_id == session_id
    assert claimed.type == "process_comprehensive"
    assert claimed.attempts == 1

    row = _job_row(job_id)
    assert row["status"] == "running"
    assert row["locked_by"] == "test:1"

    # Nothing else queued — a second claim returns None
    assert queue.claim_one("test:2") is None

    queue.mark_failed(job_id, "test cleanup")


def test_claim_respects_run_after(client):
    _drain_queue()
    from app.db.session import engine
    from app.worker import queue

    _, job_id = _make_session_and_job()
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs SET run_after = now() + interval '1 hour' WHERE id = :id"),
            {"id": job_id},
        )

    assert queue.claim_one("test:1") is None

    with engine.begin() as conn:
        conn.execute(text("UPDATE jobs SET run_after = now() WHERE id = :id"), {"id": job_id})
    claimed = queue.claim_one("test:1")
    assert claimed is not None and claimed.id == job_id
    queue.mark_failed(job_id, "test cleanup")


def test_mark_succeeded(client):
    _drain_queue()
    from app.worker import queue

    _, job_id = _make_session_and_job()
    claimed = queue.claim_one("test:1")
    queue.mark_succeeded(claimed.id)
    assert _job_row(job_id)["status"] == "succeeded"


# ---- Reaper -----------------------------------------------------------------

def test_reaper_requeues_then_fails(client):
    _drain_queue()
    from app.worker import queue

    session_id, job_id = _make_session_and_job()

    # First crash: attempts=1 < max_attempts=2 -> requeued
    claimed = queue.claim_one("test:crash")
    assert claimed.attempts == 1
    _age_heartbeat(job_id)
    requeued, failed = queue.reap(stale_after_s=300)
    assert requeued >= 1
    row = _job_row(job_id)
    assert row["status"] == "queued"
    assert row["locked_by"] is None

    # Fresh heartbeat is NOT reaped
    claimed = queue.claim_one("test:crash2")
    assert claimed.attempts == 2
    requeued, failed = queue.reap(stale_after_s=300)
    assert _job_row(job_id)["status"] == "running"

    # Second crash: attempts=2 >= max_attempts -> job failed, session failed
    _age_heartbeat(job_id)
    requeued, failed = queue.reap(stale_after_s=300)
    assert failed >= 1
    row = _job_row(job_id)
    assert row["status"] == "failed"
    assert "stale heartbeat" in row["error"]

    session = _session_row(session_id)
    assert session["status"] == "failed"
    assert session["error"]


def test_reaper_leaves_completed_sessions_alone(client):
    _drain_queue()
    from app.db.models import AuditSession
    from app.db.session import SessionLocal
    from app.worker import queue

    session_id, job_id = _make_session_and_job()
    queue.claim_one("test:x")
    _age_heartbeat(job_id)
    # Exhaust attempts so the next reap fails the job
    from app.db.session import engine
    with engine.begin() as conn:
        conn.execute(text("UPDATE jobs SET attempts = max_attempts WHERE id = :id"), {"id": job_id})

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        session.status = "completed"
        db.commit()
    finally:
        db.close()

    queue.reap(stale_after_s=300)
    assert _job_row(job_id)["status"] == "failed"
    assert _session_row(session_id)["status"] == "completed"  # untouched


# ---- run_job ----------------------------------------------------------------

def test_run_job_success_path(client, monkeypatch):
    _drain_queue()
    from app.worker import queue
    from app.worker.handlers import HANDLERS
    from app.worker.main import run_job

    session_id, job_id = _make_session_and_job()
    claimed = queue.claim_one("test:run")

    async def ok_handler(job):
        return None

    monkeypatch.setitem(HANDLERS, "process_comprehensive", ok_handler)
    asyncio.run(run_job(claimed))

    assert _job_row(job_id)["status"] == "succeeded"


def test_run_job_failure_marks_job_and_session(client, monkeypatch):
    _drain_queue()
    from app.worker import queue
    from app.worker.handlers import HANDLERS
    from app.worker.main import run_job

    session_id, job_id = _make_session_and_job()
    claimed = queue.claim_one("test:run")

    async def boom_handler(job):
        raise RuntimeError("kaboom")

    monkeypatch.setitem(HANDLERS, "process_comprehensive", boom_handler)
    asyncio.run(run_job(claimed))

    row = _job_row(job_id)
    assert row["status"] == "failed"
    assert "kaboom" in row["error"]

    session = _session_row(session_id)
    assert session["status"] == "failed"
    assert "kaboom" in session["error"]


def test_run_job_unknown_type_fails_cleanly(client):
    _drain_queue()
    from app.worker import queue
    from app.worker.main import run_job

    session_id, job_id = _make_session_and_job(job_type="no_such_handler")
    claimed = queue.claim_one("test:run")

    asyncio.run(run_job(claimed))

    assert _job_row(job_id)["status"] == "failed"
    assert _session_row(session_id)["status"] == "failed"


# ---- Cancellation (delete-anytime) ------------------------------------------

def _delete_session_row(session_id):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        db.query(AuditSession).filter(AuditSession.id == session_id).delete()
        db.commit()
    finally:
        db.close()


def test_job_alive(client):
    _drain_queue()
    from app.worker import queue

    session_id, job_id = _make_session_and_job()
    assert queue.job_alive(job_id) is True

    # Deleting the session cascades the job row away — the cancellation signal
    _delete_session_row(session_id)
    assert queue.job_alive(job_id) is False


def test_run_job_cancelled_cleans_recreated_files(client, monkeypatch):
    _drain_queue()
    from app.services.storage import session_dir
    from app.worker import queue
    from app.worker.handlers import HANDLERS
    from app.worker.main import run_job
    from app.worker.queue import JobCancelled

    session_id, job_id = _make_session_and_job()
    claimed = queue.claim_one("test:cancel")

    async def cancelled_handler(job):
        # Mid-run delete: rows cascade away, then the handler re-writes files
        # (previews/tiles do exactly this in real life) before noticing.
        _delete_session_row(job.session_id)
        out = session_dir(job.session_id)
        out.mkdir(parents=True, exist_ok=True)
        (out / "orphan.png").write_bytes(b"x")
        raise JobCancelled(job.session_id)

    monkeypatch.setitem(HANDLERS, "process_comprehensive", cancelled_handler)
    asyncio.run(run_job(claimed))

    # No rows recreated, and the recreated directory was swept
    assert queue.job_alive(job_id) is False
    assert not session_dir(session_id).exists()


def test_run_job_generic_error_after_delete_is_cancellation(client, monkeypatch):
    _drain_queue()
    from app.services.storage import session_dir
    from app.worker import queue
    from app.worker.handlers import HANDLERS
    from app.worker.main import run_job

    session_id, job_id = _make_session_and_job()
    claimed = queue.claim_one("test:cancel2")

    async def stale_handler(job):
        # The delete lands between cancellation checks; the handler blows up
        # on the missing rows with an ordinary exception instead.
        _delete_session_row(job.session_id)
        out = session_dir(job.session_id)
        out.mkdir(parents=True, exist_ok=True)
        (out / "orphan.png").write_bytes(b"x")
        raise RuntimeError("expected to update 1 row(s); 0 were matched")

    monkeypatch.setitem(HANDLERS, "process_comprehensive", stale_handler)
    asyncio.run(run_job(claimed))

    assert queue.job_alive(job_id) is False
    assert not session_dir(session_id).exists()


# ---- Preview rendering ------------------------------------------------------

def test_render_previews(tmp_path, tiny_pdf_bytes):
    from app.worker.handlers import render_previews

    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(tiny_pdf_bytes)
    out_dir = tmp_path / "previews"

    count = render_previews(str(pdf_path), out_dir)

    assert count == 1
    page = out_dir / "page_1.png"
    assert page.is_file()
    assert page.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
