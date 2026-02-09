"""Session retention: keep only the newest N upload sessions per user.

The session count can only exceed the limit when a new session is created, so
enforcement runs synchronously right after the upload commit — no cron needed.
Only kind='validation' rows count toward the limit; direct_audit runs are
children (parent_id FK, ON DELETE CASCADE) and live and die with their parent,
so an audit run never consumes a retention slot.

Deletion order is files first, DB second: a leftover directory from a partial
file delete is only wasted disk (logged, cleaned up whenever the row goes),
while a leftover row would keep resurfacing in the history list. Sessions that
still have a queued or running job — their own or a child audit's — are
skipped and reconsidered on the next upload.
"""

import shutil

import structlog
from sqlalchemy.orm import Session

from app.db.models import AuditSession, Job
from app.services.storage import session_dir

logger = structlog.get_logger()

RETAIN_SESSIONS_PER_USER = 10

_ACTIVE_JOB_STATUSES = ("queued", "running")


def active_job_session_ids(db: Session, session_ids: list[str]) -> set[str]:
    """Subset of session_ids that still have a queued or running job."""
    if not session_ids:
        return set()
    rows = db.query(Job.session_id).filter(
        Job.session_id.in_(session_ids),
        Job.status.in_(_ACTIVE_JOB_STATUSES),
    ).all()
    return {row.session_id for row in rows}


def child_session_ids(db: Session, session_ids: list[str]) -> dict[str, list[str]]:
    """Map each session id to its direct_audit children's ids."""
    if not session_ids:
        return {}
    rows = db.query(AuditSession.id, AuditSession.parent_id).filter(
        AuditSession.parent_id.in_(session_ids)
    ).all()
    children: dict[str, list[str]] = {}
    for child_id, parent_id in rows:
        children.setdefault(parent_id, []).append(child_id)
    return children


def delete_session_data(db: Session, session_ids: list[str]) -> None:
    """Delete sessions: files first, then rows.

    The row delete cascades in Postgres to documents, embeddings, jobs and
    child direct_audit sessions (all FKs are ON DELETE CASCADE). rmtree
    failures are logged but never fatal — the row delete is what makes the
    session disappear for good. direct_audit sessions have no directory on
    disk, hence the exists() guard.
    """
    for sid in session_ids:
        path = session_dir(sid)
        if path.exists():
            try:
                shutil.rmtree(path)
            except OSError as exc:
                logger.warning("session_rmtree_failed", session_id=sid, error=str(exc))
    db.query(AuditSession).filter(
        AuditSession.id.in_(session_ids)
    ).delete(synchronize_session=False)
    db.commit()


def enforce_retention(db: Session, user_id: str) -> list[str]:
    """Delete this user's validation sessions beyond the newest RETAIN_SESSIONS_PER_USER.

    Returns the ids of the sessions actually deleted.

    Intentional asymmetry with DELETE /api/sessions/{id}: a user-initiated
    delete cancels in-flight jobs (the worker notices its job row is gone),
    but auto-retention never kills running work — active sessions are skipped
    and reconsidered on the next upload.
    """
    excess = (
        db.query(AuditSession.id)
        .filter(AuditSession.user_id == user_id, AuditSession.kind == "validation")
        .order_by(AuditSession.created_at.desc(), AuditSession.id.desc())
        .offset(RETAIN_SESSIONS_PER_USER)
        .all()
    )
    excess_ids = [row.id for row in excess]
    if not excess_ids:
        return []

    children = child_session_ids(db, excess_ids)
    all_ids = excess_ids + [cid for ids in children.values() for cid in ids]
    active = active_job_session_ids(db, all_ids)

    deletable = [
        sid for sid in excess_ids
        if sid not in active and not (set(children.get(sid, ())) & active)
    ]
    if not deletable:
        return []

    delete_session_data(db, deletable)
    logger.info(
        "retention_deleted_sessions",
        user_id=user_id,
        deleted=deletable,
        skipped_active=len(excess_ids) - len(deletable),
    )
    return deletable
