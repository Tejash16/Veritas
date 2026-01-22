"""Session-scoped resources: history endpoints and PDF preview pages.

Preview PNGs are written by the processing job to UPLOAD_DIR/{sid}/previews/.
The history list stays slim on purpose — AuditSession.result holds multi-MB
blobs (extraction, detailed_results) that must never ship on a list endpoint;
only the JSONB summary path is selected.
"""

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User, uuid_or_none
from app.db.session import get_db
from app.schemas.sessions import SessionDetail, SessionSummary
from app.services.retention import (
    RETAIN_SESSIONS_PER_USER,
    active_job_session_ids,
    child_session_ids,
    delete_session_data,
)
from app.services.storage import preview_page_path

logger = structlog.get_logger()

router = APIRouter()

# Slim projection shared by the list and detail endpoints. The JSONB path pulls
# only audit_results.summary ({total, matched, mismatched, unverifiable});
# it is NULL for validation rows.
_SUMMARY_COLUMNS = (
    AuditSession.id,
    AuditSession.kind,
    AuditSession.status,
    AuditSession.progress,
    AuditSession.parent_id,
    AuditSession.created_at,
    AuditSession.error,
    AuditSession.result["audit_results"]["summary"].label("summary"),
)


def _filenames_by_session(db: Session, session_ids: set[str]) -> dict[str, list[str]]:
    """Original filenames per session id, PDF first then Excel by name."""
    if not session_ids:
        return {}
    docs = db.query(Document.session_id, Document.kind, Document.original_filename).filter(
        Document.session_id.in_(session_ids)
    ).all()
    grouped: dict[str, list[tuple[str, str]]] = {}
    for session_id, kind, filename in docs:
        grouped.setdefault(session_id, []).append((kind, filename))
    return {
        sid: [name for _, name in sorted(entries, key=lambda e: (e[0] != "pdf", e[1]))]
        for sid, entries in grouped.items()
    }


def _findings_count(summary) -> int | None:
    if not isinstance(summary, dict):
        return None
    total = summary.get("total")
    matched = summary.get("matched")
    if not isinstance(total, int) or not isinstance(matched, int):
        return None
    return max(0, total - matched)


def _summary_out(row, filenames: dict[str, list[str]]) -> dict:
    # direct_audit sessions have no documents of their own — show the parent's
    docs_key = row.id if row.kind == "validation" else row.parent_id
    return {
        "session_id": row.id,
        "kind": row.kind,
        "status": row.status,
        "progress": row.progress,
        "parent_id": row.parent_id,
        "created_at": row.created_at.isoformat(),
        "filenames": filenames.get(docs_key, []),
        "findings_count": _findings_count(row.summary),
    }


def _get_owned_session(session_id: str, current_user: User, db: Session) -> AuditSession:
    """Ownership 404 convention: malformed, missing and not-owned look identical."""
    sid = uuid_or_none(session_id)
    if sid is None:
        raise HTTPException(status_code=404, detail="Session not found")

    session = db.query(AuditSession).filter(
        AuditSession.id == sid,
        AuditSession.user_id == current_user.id,
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.get("/api/sessions", response_model=list[SessionSummary])
def list_sessions(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """The current user's newest sessions (both kinds), for the history page."""
    rows = (
        db.query(*_SUMMARY_COLUMNS)
        .filter(AuditSession.user_id == current_user.id)
        .order_by(AuditSession.created_at.desc(), AuditSession.id.desc())
        .limit(RETAIN_SESSIONS_PER_USER)
        .all()
    )
    doc_session_ids = {
        row.id if row.kind == "validation" else row.parent_id for row in rows
    } - {None}
    filenames = _filenames_by_session(db, doc_session_ids)
    return [_summary_out(row, filenames) for row in rows]


@router.get("/api/sessions/{session_id}", response_model=SessionDetail)
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Slim session detail — full results stay on validation/data and audit/results."""
    sid = uuid_or_none(session_id)
    if sid is None:
        raise HTTPException(status_code=404, detail="Session not found")

    row = (
        db.query(*_SUMMARY_COLUMNS)
        .filter(AuditSession.id == sid, AuditSession.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")

    docs_key = row.id if row.kind == "validation" else row.parent_id
    filenames = _filenames_by_session(db, {docs_key} - {None})
    return {**_summary_out(row, filenames), "error": row.error}


@router.delete("/api/sessions/{session_id}")
def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete a session (files + rows; child audit runs cascade with a validation session)."""
    # Capture the id: the commit inside delete_session_data expires the ORM
    # object, and refreshing a deleted row raises.
    sid = _get_owned_session(session_id, current_user, db).id

    children = child_session_ids(db, [sid])
    all_ids = [sid] + children.get(sid, [])
    if active_job_session_ids(db, all_ids):
        raise HTTPException(
            status_code=409,
            detail="Session has a job in progress — try again once it finishes",
        )

    delete_session_data(db, [sid])
    logger.info("session_deleted", session_id=sid, username=current_user.username)
    return {"deleted": sid}


@router.get("/api/sessions/{session_id}/preview/{page}")
def get_preview_page(
    session_id: str,
    page: int = PathParam(ge=1),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Serve one pre-rendered PDF preview page as PNG (1-based page numbers)."""
    # 404 on malformed, missing, and not-owned alike: no existence leak.
    # No traversal risk: sid is a validated UUID, page a constrained int.
    sid = uuid_or_none(session_id)
    if sid is None:
        raise HTTPException(status_code=404, detail="Session not found")

    session = db.query(AuditSession).filter(
        AuditSession.id == sid,
        AuditSession.user_id == current_user.id,
        AuditSession.kind == "validation"
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    path = preview_page_path(sid, page)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Preview not found")

    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )
