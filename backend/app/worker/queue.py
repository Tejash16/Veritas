"""Job-queue SQL: claim, heartbeat, finish, reap.

All functions are synchronous (the engine is sync SQLAlchemy + psycopg); the
async worker loop calls them via asyncio.to_thread. Each function is a single
short transaction.
"""

from dataclasses import dataclass

import structlog
from sqlalchemy import text

from app.db.session import engine

logger = structlog.get_logger()


@dataclass
class ClaimedJob:
    id: str
    session_id: str
    type: str
    payload: dict
    attempts: int
    max_attempts: int


class JobAborted(Exception):
    """Base for cooperative aborts raised between units of work — never a real
    failure. Extraction code re-raises these instead of retrying them."""


class JobCancelled(JobAborted):
    """The job's row vanished mid-run — its session was deleted. Stop quietly."""


_CLAIM_SQL = text(
    """
    UPDATE jobs
    SET status = 'running', attempts = attempts + 1, locked_by = :locked_by,
        locked_at = now(), heartbeat_at = now(), updated_at = now()
    WHERE id = (
        SELECT id FROM jobs
        WHERE status = 'queued' AND run_after <= now()
        ORDER BY created_at
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    )
    RETURNING id, session_id, type, payload, attempts, max_attempts
    """
)

_BEAT_SQL = text(
    """
    UPDATE jobs SET heartbeat_at = now(), updated_at = now()
    WHERE locked_by = :locked_by AND status = 'running'
    """
)

_SUCCEED_SQL = text("UPDATE jobs SET status = 'succeeded', updated_at = now() WHERE id = :id")

_FAIL_SQL = text("UPDATE jobs SET status = 'failed', error = :error, updated_at = now() WHERE id = :id")

_REAP_REQUEUE_SQL = text(
    """
    UPDATE jobs
    SET status = 'queued', locked_by = NULL, locked_at = NULL, heartbeat_at = NULL,
        error = 'requeued after stale heartbeat', updated_at = now()
    WHERE status = 'running'
      AND heartbeat_at < now() - make_interval(secs => :stale_after)
      AND attempts < max_attempts
    RETURNING id
    """
)

_REAP_FAIL_SQL = text(
    """
    UPDATE jobs
    SET status = 'failed', error = 'worker died (stale heartbeat)', updated_at = now()
    WHERE status = 'running'
      AND heartbeat_at < now() - make_interval(secs => :stale_after)
      AND attempts >= max_attempts
    RETURNING id, session_id
    """
)

_REAP_FAIL_SESSIONS_SQL = text(
    """
    UPDATE audit_sessions
    SET status = 'failed',
        error = 'Processing was interrupted and could not be recovered',
        updated_at = now()
    WHERE id = ANY(:session_ids) AND status <> 'completed'
    """
)


def claim_one(locked_by: str) -> ClaimedJob | None:
    """Atomically claim the oldest runnable job, or None if the queue is empty."""
    with engine.begin() as conn:
        row = conn.execute(_CLAIM_SQL, {"locked_by": locked_by}).mappings().first()
    if row is None:
        return None
    return ClaimedJob(
        id=str(row["id"]),
        session_id=str(row["session_id"]),
        type=row["type"],
        payload=row["payload"] or {},
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
    )


def beat(locked_by: str) -> None:
    """Refresh heartbeat_at on every job this worker is running."""
    with engine.begin() as conn:
        conn.execute(_BEAT_SQL, {"locked_by": locked_by})


def mark_succeeded(job_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(_SUCCEED_SQL, {"id": job_id})


_ALIVE_SQL = text("SELECT 1 FROM jobs WHERE id = :id")


def job_alive(job_id: str) -> bool:
    """Whether the job row still exists. Job rows cascade with their session,
    so a missing row means the session was deleted — the cancellation signal
    handlers poll between units of work."""
    with engine.begin() as conn:
        return conn.execute(_ALIVE_SQL, {"id": job_id}).first() is not None


def mark_failed(job_id: str, error: str) -> None:
    with engine.begin() as conn:
        conn.execute(_FAIL_SQL, {"id": job_id, "error": (error or "")[:2000]})


def reap(stale_after_s: int) -> tuple[int, int]:
    """Recover jobs whose worker died: requeue retriable ones, fail the rest.

    Failing an exhausted job also fails its audit_session so the frontend sees
    a terminal state instead of polling forever. Returns (requeued, failed).
    """
    with engine.begin() as conn:
        requeued = conn.execute(_REAP_REQUEUE_SQL, {"stale_after": stale_after_s}).fetchall()
        failed = conn.execute(_REAP_FAIL_SQL, {"stale_after": stale_after_s}).fetchall()
        if failed:
            conn.execute(
                _REAP_FAIL_SESSIONS_SQL,
                {"session_ids": [str(row.session_id) for row in failed]},
            )
    if requeued:
        logger.warning("reaper requeued stale jobs", job_ids=[str(r.id) for r in requeued])
    if failed:
        logger.error("reaper failed exhausted jobs", job_ids=[str(r.id) for r in failed])
    return len(requeued), len(failed)
