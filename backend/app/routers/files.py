"""Authenticated file downloads — replaces the old unauthenticated /uploads static mount."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Document, User
from app.db.session import get_db
from app.services.storage import resolve_document_path

router = APIRouter()


@router.get("/api/files/{document_id}")
def get_file(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Stream an uploaded document back to its owner."""
    document = db.query(Document).filter(
        Document.file_id == document_id,
        Document.user_id == current_user.user_id
    ).first()

    # 404 (not 403) on both missing and not-owned: no existence leak
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    path = resolve_document_path(document)
    return FileResponse(path, media_type=document.content_type, filename=document.filename)
