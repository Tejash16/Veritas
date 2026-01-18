"""Session-scoped resources — currently the PDF preview pages.

Preview PNGs are written by the processing job to UPLOAD_DIR/{sid}/previews/.
Phase 6 extends this router with session history endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, User, uuid_or_none
from app.db.session import get_db
from app.services.storage import preview_page_path

router = APIRouter()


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
