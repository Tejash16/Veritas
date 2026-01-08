"""Audit status and results endpoints."""

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import DirectAuditSession, Document, EnhancedUploadSession, User
from app.db.session import get_db

logger = structlog.get_logger()

router = APIRouter()


# Audit Status (for polling)
@router.get("/api/audit/status/{audit_session_id}")
async def get_audit_status(
    audit_session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current status of audit processing (for polling)"""
    audit_session = db.query(DirectAuditSession).filter(
        DirectAuditSession.audit_session_id == audit_session_id,
        DirectAuditSession.user_id == current_user.user_id
    ).first()

    if not audit_session:
        raise HTTPException(status_code=404, detail="Audit session not found")

    return {
        "audit_session_id": audit_session.audit_session_id,
        "status": audit_session.status,
        "current_batch": audit_session.current_batch,
        "total_batches": audit_session.total_batches,
        "processing_message": audit_session.processing_message,
        "audit_results": audit_session.audit_results if audit_session.status == "completed" else None,
        "completion_date": audit_session.completion_date.isoformat() if audit_session.completion_date else None
    }


# Audit Results
@router.get("/api/audit/results/{audit_session_id}")
async def get_direct_audit_results(
    audit_session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive direct audit results"""
    audit_session = db.query(DirectAuditSession).filter(
        DirectAuditSession.audit_session_id == audit_session_id,
        DirectAuditSession.user_id == current_user.user_id
    ).first()

    if not audit_session:
        raise HTTPException(status_code=404, detail="Audit session not found")

    # Get the upload session to retrieve Excel file information
    upload_session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == audit_session.upload_session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    # Get Excel documents for the viewer
    excel_file_id = None
    excel_documents = []
    if upload_session and upload_session.excel_document_ids:
        excel_docs = db.query(Document).filter(
            Document.file_id.in_(upload_session.excel_document_ids)
        ).all()

        if excel_docs:
            excel_file_id = excel_docs[0].file_id  # Use first Excel file for viewer
            excel_documents = [
                {
                    "file_id": doc.file_id,
                    "filename": doc.filename,
                    "file_path": doc.file_path
                }
                for doc in excel_docs
            ]

    return {
        "audit_session_id": audit_session.audit_session_id,
        "upload_session_id": audit_session.upload_session_id,
        "status": audit_session.status,
        "approach": "comprehensive_direct_validation",
        "ai_model": "gemini-2.5-pro",
        "created_date": audit_session.created_date.isoformat(),
        "completion_date": audit_session.completion_date.isoformat() if audit_session.completion_date else None,
        "validated_pdf_values": audit_session.validated_pdf_values,
        "validated_excel_values": audit_session.validated_excel_values,
        "audit_results": audit_session.audit_results,
        "comprehensive_audit_metadata": audit_session.comprehensive_audit_metadata,
        "excel_file_id": excel_file_id,
        "excel_documents": excel_documents
    }
