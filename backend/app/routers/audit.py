"""Audit status and results endpoints."""

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User, uuid_or_none
from app.db.session import get_db

logger = structlog.get_logger()

router = APIRouter()


def _get_owned_audit_session(audit_session_id: str, current_user: User, db: Session) -> AuditSession:
    aid = uuid_or_none(audit_session_id)
    if aid is None:
        raise HTTPException(status_code=404, detail="Audit session not found")

    audit_session = db.query(AuditSession).filter(
        AuditSession.id == aid,
        AuditSession.user_id == current_user.id,
        AuditSession.kind == "direct_audit"
    ).first()

    if not audit_session:
        raise HTTPException(status_code=404, detail="Audit session not found")
    return audit_session


# Audit Status (for polling)
@router.get("/api/audit/status/{audit_session_id}")
async def get_audit_status(
    audit_session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get current status of audit processing (for polling)"""
    audit_session = _get_owned_audit_session(audit_session_id, current_user, db)

    result = audit_session.result or {}
    progress = result.get("progress", {})

    return {
        "audit_session_id": audit_session.id,
        "status": audit_session.status,
        "current_batch": progress.get("current_batch", 0),
        "total_batches": progress.get("total_batches", 0),
        "processing_message": progress.get("message"),
        "audit_results": result.get("audit_results") if audit_session.status == "completed" else None,
        "completion_date": progress.get("completed_at")
    }


# Audit Results
@router.get("/api/audit/results/{audit_session_id}")
async def get_direct_audit_results(
    audit_session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive direct audit results"""
    audit_session = _get_owned_audit_session(audit_session_id, current_user, db)

    result = audit_session.result or {}
    progress = result.get("progress", {})

    # Get the upload/validation session to retrieve Excel file information
    upload_session = db.query(AuditSession).filter(
        AuditSession.id == audit_session.parent_id,
        AuditSession.user_id == current_user.id,
        AuditSession.kind == "validation"
    ).first() if audit_session.parent_id else None

    # Get Excel documents for the viewer (in upload order)
    excel_file_id = None
    excel_documents = []
    excel_ids = ((upload_session.result or {}).get("documents", {}).get("excel")
                 if upload_session else None) or []
    if excel_ids:
        excel_docs_by_id = {
            doc.id: doc
            for doc in db.query(Document).filter(Document.id.in_(excel_ids)).all()
        }
        excel_docs = [excel_docs_by_id[eid] for eid in excel_ids if eid in excel_docs_by_id]

        if excel_docs:
            excel_file_id = excel_docs[0].id  # Use first Excel file for viewer
            excel_documents = [
                {
                    "file_id": doc.id,
                    "filename": doc.original_filename,
                    "file_path": doc.stored_path
                }
                for doc in excel_docs
            ]

    audit_input = result.get("input", {})

    return {
        "audit_session_id": audit_session.id,
        "upload_session_id": audit_session.parent_id,
        "status": audit_session.status,
        "approach": "comprehensive_direct_validation",
        "ai_model": "gemini-2.5-pro",
        "created_date": audit_session.created_at.isoformat(),
        "completion_date": progress.get("completed_at"),
        "validated_pdf_values": audit_input.get("pdf_values"),
        "validated_excel_values": audit_input.get("excel_values"),
        "audit_results": result.get("audit_results"),
        "comprehensive_audit_metadata": result.get("metadata"),
        "excel_file_id": excel_file_id,
        "excel_documents": excel_documents
    }
