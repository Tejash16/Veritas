"""Serialized progress writes to audit_sessions.result.

Once the PDF and Excel extraction branches run in parallel, result.progress
has concurrent writers (page coroutines, embed batches) each doing an ORM
read-modify-write through merge_result. Every write therefore goes through
update_session_progress: its own short-lived session plus a row lock, so no
writer ever merges against a stale snapshot and clobbers another's keys.
"""

from app.db.models import AuditSession, merge_result
from app.db.session import SessionLocal


def update_session_progress(
    session_id: str,
    patch: dict,
    *,
    progress_value: int | None = None,
) -> bool:
    """Merge `patch` into result.progress under a row lock.

    Returns False when the row no longer exists — the session was deleted
    mid-job; callers treat that as a cancellation signal.
    """
    db = SessionLocal()
    try:
        session = (
            db.query(AuditSession)
            .filter(AuditSession.id == session_id)
            .with_for_update()
            .one_or_none()
        )
        if session is None:
            return False
        if progress_value is not None:
            session.progress = progress_value
        merge_result(session, {"progress": patch})
        db.commit()
        return True
    finally:
        db.close()
