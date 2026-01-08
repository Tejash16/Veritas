"""Document upload endpoints."""

import shutil
import uuid
from typing import Any, Dict, List

import structlog
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.models import Document, EnhancedUploadSession, User
from app.db.session import get_db
from app.services.storage import UploadRejected, save_upload

logger = structlog.get_logger()

router = APIRouter()


@router.post("/api/upload/documents")
async def upload_documents_enhanced(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Upload documents into a per-session directory under UPLOAD_DIR."""
    logger.info("upload_started", username=current_user.username, file_count=len(files))

    # Validate files
    pdf_files = [f for f in files if f.content_type == "application/pdf"]
    excel_files = [f for f in files if f.content_type in [
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel"
    ]]

    if len(pdf_files) != 1:
        raise HTTPException(status_code=400, detail="Exactly one PDF required")
    if len(excel_files) == 0:
        raise HTTPException(status_code=400, detail="At least one Excel file required")

    session_id = str(uuid.uuid4())
    upload_session = EnhancedUploadSession(
        session_id=session_id,
        user_id=current_user.user_id,
        total_files=len(files)
    )
    db.add(upload_session)

    uploaded_documents: List[Dict[str, Any]] = []
    total_size = 0

    try:
        for file in files:
            file_id = str(uuid.uuid4())

            # Chunked async write with magic-byte and size validation
            file_path, file_size = await save_upload(file, session_id, file_id)
            total_size += file_size

            # Persist document metadata
            document = Document(
                file_id=file_id,
                filename=file.filename,
                file_path=file_path,
                content_type=file.content_type,
                file_size=file_size,
                document_type="pdf" if file.content_type == "application/pdf" else "excel",
                session_id=session_id,
                user_id=current_user.user_id,
                processing_status="uploaded"
            )
            db.add(document)

            uploaded_documents.append({
                "id": document.file_id,
                "filename": document.filename,
                "file_size": file_size,
                "content_type": document.content_type,
                "document_type": document.document_type,
                "processing_status": document.processing_status
            })

            # Update session pointers
            if document.document_type == "pdf":
                upload_session.pdf_document_id = file_id
            else:
                excel_ids = upload_session.excel_document_ids or []
                excel_ids.append(file_id)
                upload_session.excel_document_ids = excel_ids
    except UploadRejected as e:
        # Discard the partially-written session directory
        shutil.rmtree(get_settings().UPLOAD_DIR / session_id, ignore_errors=True)
        raise HTTPException(status_code=e.status_code, detail=e.detail)

    upload_session.total_size = total_size
    upload_session.status = "completed"
    db.commit()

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
