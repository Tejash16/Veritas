"""Document upload endpoints."""

import shutil
import uuid
from typing import Any, Dict, List

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User
from app.db.session import get_db
from app.services.retention import enforce_retention
from app.services.storage import UploadRejected, save_upload

logger = structlog.get_logger()

router = APIRouter()


@router.post("/api/upload/documents")
async def upload_documents_enhanced(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Upload documents into a per-session directory under UPLOAD_DIR."""
    logger.info("upload_started", username=current_user.username, file_count=len(files))

    # Validate files
    pdf_files = [f for f in files if f.content_type == "application/pdf"]
    excel_files = [f for f in files if f.content_type in [
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "application/vnd.ms-excel.sheet.macroEnabled.12",
    ]]

    if len(pdf_files) != 1:
        raise HTTPException(status_code=400, detail="Exactly one PDF required")
    if len(excel_files) == 0:
        raise HTTPException(status_code=400, detail="At least one Excel file required")

    session_id = str(uuid.uuid4())
    upload_session = AuditSession(
        id=session_id,
        user_id=current_user.id,
        kind="validation",
        status="uploaded",
    )
    db.add(upload_session)

    uploaded_documents: List[Dict[str, Any]] = []
    pdf_document_id: str | None = None
    excel_document_ids: List[str] = []
    total_size = 0

    try:
        for file in files:
            file_id = str(uuid.uuid4())

            # Chunked async write with magic-byte and size validation
            stored_path, file_size = await save_upload(file, session_id, file_id)
            total_size += file_size

            document_kind = "pdf" if file.content_type == "application/pdf" else "excel"

            # Persist document metadata (stored_path is relative to UPLOAD_DIR)
            document = Document(
                id=file_id,
                session_id=session_id,
                kind=document_kind,
                original_filename=file.filename,
                stored_path=stored_path,
                size_bytes=file_size,
                content_type=file.content_type,
            )
            db.add(document)

            uploaded_documents.append({
                "id": file_id,
                "filename": file.filename,
                "file_size": file_size,
                "content_type": file.content_type,
                "document_type": document_kind,
                "processing_status": "uploaded"
            })

            if document_kind == "pdf":
                pdf_document_id = file_id
            else:
                excel_document_ids.append(file_id)
    except UploadRejected as e:
        # Discard the partially-written session directory
        shutil.rmtree(get_settings().UPLOAD_DIR / session_id, ignore_errors=True)
        raise HTTPException(status_code=e.status_code, detail=e.detail)

    upload_session.result = {
        "documents": {"pdf": pdf_document_id, "excel": excel_document_ids},
        "totals": {"files": len(files), "size": total_size},
    }
    db.commit()

    # The session count only grows here, so retention runs synchronously after
    # the commit. A retention failure must not fail the successful upload.
    try:
        enforce_retention(db, current_user.id)
    except Exception:
        db.rollback()
        logger.exception("retention_failed", session_id=session_id)

    logger.info("upload_completed", session_id=session_id, file_count=len(uploaded_documents))

    return {
        "session_id": session_id,
        "documents": uploaded_documents,
        "total_files": len(uploaded_documents),
        "total_size": total_size,
        "uploaded_by": current_user.username,
        "approach": "comprehensive_direct_validation",
        "extraction_mode": "comprehensive_no_limits",
        "message": f"Successfully uploaded {len(uploaded_documents)} files for comprehensive analysis (no previous files deleted)."
    }
