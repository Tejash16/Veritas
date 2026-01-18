"""Authenticated file downloads — replaces the old unauthenticated /uploads static mount."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User, uuid_or_none
from app.db.session import get_db
from app.services.storage import resolve_document_path

router = APIRouter()


@router.get("/api/files/{document_id}")
def get_file(
    document_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Stream an uploaded document back to its owner."""
    # 404 (not 403) on malformed, missing, and not-owned alike: no existence leak.
    # Ownership goes through the session (documents no longer carry user_id).
    doc_id = uuid_or_none(document_id)
    if doc_id is None:
        raise HTTPException(status_code=404, detail="Document not found")

    document = db.query(Document).join(
        AuditSession, Document.session_id == AuditSession.id
    ).filter(
        Document.id == doc_id,
        AuditSession.user_id == current_user.id
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    path = resolve_document_path(document)
    return FileResponse(path, media_type=document.content_type, filename=document.original_filename)
