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
from app.services.retention import RETAIN_SESSIONS_PER_USER, delete_session_data
from app.services.storage import preview_page_path

logger = structlog.get_logger()

router = APIRouter()

# Slim projections shared by the list and detail endpoints. The JSONB paths
# pull only result.progress (small scalars for the live bars) and
# audit_results.summary ({total, matched, mismatched, unverifiable}) —
# never the multi-MB extraction/detailed_results blobs.
_PARENT_COLUMNS = (
    AuditSession.id,
    AuditSession.kind,
    AuditSession.status,
    AuditSession.progress,
    AuditSession.parent_id,
    AuditSession.created_at,
    AuditSession.error,
    AuditSession.result["progress"].label("progress_detail"),
)

_CHILD_COLUMNS = (
    AuditSession.id,
    AuditSession.parent_id,
    AuditSession.status,
    AuditSession.error,
    AuditSession.created_at,
    AuditSession.result["progress"].label("progress_detail"),
    AuditSession.result["audit_results"]["summary"].label("summary"),
)

# progress keys allowed onto the list payload (started_at etc. stay behind)
_PARENT_PROGRESS_KEYS = (
    "message", "total_pages", "pages_completed", "pdf_values_extracted",
    "excel_embeddings_created", "total_excel_cells",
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


def _derive_phase(parent_status: str, child_status: str | None) -> tuple[str, str | None]:
    """Whole-pipeline (phase, failed_phase) from the validation session's
    status and its latest audit child's status (None = no audit run yet).

    extracting → extraction_complete → matching → completed; failed at either
    end carries which half broke so the UI can route accordingly.
    """
    if parent_status in ("queued", "processing"):
        return "extracting", None
    if parent_status == "failed":
        return "failed", "extraction"
    if parent_status != "completed":  # 'uploaded' (or anything unexpected)
        return "uploaded", None
    if child_status is None:
        return "extraction_complete", None
    if child_status == "completed":
        return "completed", None
    if child_status == "failed":
        return "failed", "matching"
    return "matching", None  # child queued | processing | uploaded


def _children_by_parent(db: Session, parent_ids: list[str]) -> dict[str, tuple]:
    """Per parent id: (latest audit child, latest completed audit child)."""
    if not parent_ids:
        return {}
    rows = (
        db.query(*_CHILD_COLUMNS)
        .filter(AuditSession.parent_id.in_(parent_ids))
        .order_by(AuditSession.created_at, AuditSession.id)
        .all()
    )
    grouped: dict[str, list] = {}
    for row in rows:
        grouped.setdefault(row.parent_id, []).append(row)
    out: dict[str, tuple] = {}
    for parent_id, children in grouped.items():
        completed = [c for c in children if c.status == "completed"]
        out[parent_id] = (children[-1], completed[-1] if completed else None)
    return out


def _progress_detail(parent_progress, child, phase: str, failed_phase: str | None) -> dict:
    """Flat merged progress dict: parent extraction keys + the latest audit
    run's batch counters; the message follows whichever half is live."""
    parent_progress = parent_progress if isinstance(parent_progress, dict) else {}
    detail = {k: parent_progress[k] for k in _PARENT_PROGRESS_KEYS if k in parent_progress}
    if child is not None:
        child_progress = child.progress_detail if isinstance(child.progress_detail, dict) else {}
        for key in ("current_batch", "total_batches"):
            if key in child_progress:
                detail[key] = child_progress[key]
        if (phase == "matching" or failed_phase == "matching") and child_progress.get("message"):
            detail["message"] = child_progress["message"]
    return detail


def _summary_out(row, filenames: dict[str, list[str]], children: tuple | None) -> dict:
    latest_child, latest_completed = children or (None, None)
    child_status = latest_child.status if latest_child is not None else None
    phase, failed_phase = _derive_phase(row.status, child_status)
    if failed_phase == "extraction":
        error = row.error
    elif failed_phase == "matching":
        error = latest_child.error
    else:
        error = None
    return {
        "session_id": row.id,
        "kind": row.kind,
        "status": row.status,
        "progress": row.progress,
        "parent_id": row.parent_id,
        "created_at": row.created_at.isoformat(),
        "filenames": filenames.get(row.id, []),
        "findings_count": _findings_count(latest_completed.summary) if latest_completed is not None else None,
        "phase": phase,
        "failed_phase": failed_phase,
        "latest_audit_id": latest_child.id if latest_child is not None else None,
        "error": error,
        "progress_detail": _progress_detail(row.progress_detail, latest_child, phase, failed_phase),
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
    """The current user's newest processes for the history page: one row per
    validation session, enriched with the phase of its latest audit run."""
    rows = (
        db.query(*_PARENT_COLUMNS)
        .filter(
            AuditSession.user_id == current_user.id,
            AuditSession.kind == "validation",
        )
        .order_by(AuditSession.created_at.desc(), AuditSession.id.desc())
        .limit(RETAIN_SESSIONS_PER_USER)
        .all()
    )
    filenames = _filenames_by_session(db, {row.id for row in rows})
    children = _children_by_parent(db, [row.id for row in rows])
    return [_summary_out(row, filenames, children.get(row.id)) for row in rows]


@router.get("/api/sessions/{session_id}", response_model=SessionDetail)
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Slim unified process detail — full results stay on validation/data and
    audit/results. An audit child's id resolves to its parent's process row."""
    sid = uuid_or_none(session_id)
    if sid is None:
        raise HTTPException(status_code=404, detail="Session not found")

    row = (
        db.query(*_PARENT_COLUMNS)
        .filter(AuditSession.id == sid, AuditSession.user_id == current_user.id)
        .first()
    )
    if row is not None and row.kind == "direct_audit" and row.parent_id:
        row = (
            db.query(*_PARENT_COLUMNS)
            .filter(AuditSession.id == row.parent_id, AuditSession.user_id == current_user.id)
            .first()
        )
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")

    filenames = _filenames_by_session(db, {row.id})
    children = _children_by_parent(db, [row.id])
    return _summary_out(row, filenames, children.get(row.id))


@router.delete("/api/sessions/{session_id}")
def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete a session (files + rows; child audit runs cascade with a validation session).

    Works mid-process too: job rows cascade away with the session, and the
    worker treats a vanished job row as a cancellation signal (it stops at the
    next unit of work and re-removes any files it wrote after our rmtree).
    """
    # Capture the id: the commit inside delete_session_data expires the ORM
    # object, and refreshing a deleted row raises.
    sid = _get_owned_session(session_id, current_user, db).id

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
