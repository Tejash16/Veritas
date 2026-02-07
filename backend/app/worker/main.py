"""Worker main loop: claim → run → mark, plus heartbeat and reaper tasks.

Concurrency is bounded by a semaphore; all queue SQL is sync and runs in
asyncio.to_thread so the loop stays responsive while handlers await Gemini.
"""

import asyncio
import contextlib
import os
import shutil
import signal
import socket

import structlog

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.models import AuditSession, merge_result
from app.db.session import SessionLocal
from app.services.storage import session_dir
from app.worker import queue
from app.worker.handlers import HANDLERS
from app.worker.queue import ClaimedJob, JobCancelled

logger = structlog.get_logger()

CONCURRENCY = 2
POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 15
STALE_AFTER_SECONDS = 300
REAPER_SECONDS = 60


def _fail_session(session_id: str, error: str) -> None:
    """Mark the linked audit_session failed (short session; skip if completed)."""
    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        if session and session.status != "completed":
            session.status = "failed"
            session.error = (error or "")[:2000]
            merge_result(session, {"progress": {"message": f"Processing failed: {error}"}})
            db.commit()
    except Exception as db_error:
        logger.error("failed to mark session failed", session_id=session_id, error=str(db_error))
    finally:
        db.close()


def _cleanup_cancelled(session_id: str) -> None:
    """Best-effort file cleanup after a cancelled job.

    A mid-flight handler can recreate UPLOAD_DIR/{sid}/ (previews, tiles)
    after the delete endpoint's rmtree — remove it again, but only when the
    session row is truly gone so a live session never loses its files.
    """
    db = SessionLocal()
    try:
        exists = db.query(AuditSession.id).filter(AuditSession.id == session_id).first()
    finally:
        db.close()
    if exists is None:
        shutil.rmtree(session_dir(session_id), ignore_errors=True)


async def run_job(job: ClaimedJob) -> None:
    """Execute one claimed job with uniform success/failure bookkeeping."""
    handler = HANDLERS.get(job.type)
    try:
        if handler is None:
            raise RuntimeError(f"Unknown job type: {job.type}")
        logger.info("job started", job_id=job.id, type=job.type,
                    session_id=job.session_id, attempt=job.attempts)
        await handler(job)
        await asyncio.to_thread(queue.mark_succeeded, job.id)
        logger.info("job succeeded", job_id=job.id, type=job.type)
    except JobCancelled:
        logger.info("job cancelled — session deleted", job_id=job.id,
                    type=job.type, session_id=job.session_id)
        await asyncio.to_thread(_cleanup_cancelled, job.session_id)
    except Exception as e:
        # A delete can land between cancellation checks and surface as a
        # StaleDataError, FK violation, or "session not found" — job row
        # gone means this was a cancellation, not a failure.
        try:
            alive = await asyncio.to_thread(queue.job_alive, job.id)
        except Exception:
            alive = True
        if not alive:
            logger.info("job cancelled (row gone after error)", job_id=job.id,
                        type=job.type, session_id=job.session_id, error=str(e))
            await asyncio.to_thread(_cleanup_cancelled, job.session_id)
            return
        logger.exception("job failed", job_id=job.id, type=job.type)
        await asyncio.to_thread(queue.mark_failed, job.id, str(e))
        await asyncio.to_thread(_fail_session, job.session_id, str(e))


async def _heartbeat_loop(locked_by: str, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(queue.beat, locked_by)
        except Exception as e:
            logger.error("heartbeat failed", error=str(e))
        await _wait(stop, HEARTBEAT_SECONDS)


async def _reaper_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        await _wait(stop, REAPER_SECONDS)
        if stop.is_set():
            break
        try:
            await asyncio.to_thread(queue.reap, STALE_AFTER_SECONDS)
        except Exception as e:
            logger.error("reaper failed", error=str(e))


async def _wait(stop: asyncio.Event, seconds: float) -> None:
    """Sleep up to `seconds`, waking early if stop is set."""
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(stop.wait(), timeout=seconds)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.DEBUG)
    locked_by = f"{socket.gethostname()}:{os.getpid()}"
    logger.info("worker starting", locked_by=locked_by, concurrency=CONCURRENCY)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows / non-main-loop dev fallback
            signal.signal(sig, lambda *_: stop.set())

    # Startup sweep: a restarted worker recovers its own orphaned jobs
    # immediately instead of waiting out the stale window elsewhere.
    try:
        await asyncio.to_thread(queue.reap, STALE_AFTER_SECONDS)
    except Exception as e:
        logger.error("startup reap failed", error=str(e))

    sem = asyncio.Semaphore(CONCURRENCY)
    heartbeat_task = asyncio.create_task(_heartbeat_loop(locked_by, stop))
    reaper_task = asyncio.create_task(_reaper_loop(stop))
    running: set[asyncio.Task] = set()

    def _release(task: asyncio.Task) -> None:
        running.discard(task)
        sem.release()

    while not stop.is_set():
        await sem.acquire()
        if stop.is_set():
            sem.release()
            break
        try:
            job = await asyncio.to_thread(queue.claim_one, locked_by)
        except Exception as e:
            logger.error("claim failed", error=str(e))
            job = None
        if job is None:
            sem.release()
            await _wait(stop, POLL_SECONDS)
            continue
        task = asyncio.create_task(run_job(job))
        running.add(task)
        task.add_done_callback(_release)

    # Graceful drain: give in-flight jobs a moment; anything cut off by
    # docker's SIGKILL is recovered by the reaper (requeue or fail).
    if running:
        logger.info("draining running jobs", count=len(running))
        await asyncio.wait(running, timeout=10)

    heartbeat_task.cancel()
    reaper_task.cancel()
    logger.info("worker stopped", locked_by=locked_by)
