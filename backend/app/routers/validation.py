"""Validation data and direct-audit endpoints — job enqueue + read-only data.

Preview PNGs are rendered by the processing job and served by
GET /api/sessions/{session_id}/preview/{page}; the audit itself runs in the
worker container (app/worker/handlers.py).
"""

import uuid
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, Job, User, uuid_or_none
from app.db.session import get_db
from app.schemas.common import normalize_excel_values
from app.services.retention import active_job_session_ids

logger = structlog.get_logger()

router = APIRouter()


# Direct Validation Endpoints
@router.get("/api/validation/data/{session_id}")
async def get_validation_data(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive validation data for direct value validation"""
    logger.info(f"Loading validation data for session: {session_id}")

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

    result = session.result or {}
    extraction_results = result.get("extraction")
    if not extraction_results:
        raise HTTPException(status_code=404, detail="No extraction results available")

    try:
        doc_ids = result.get("documents", {})

        # Get PDF document
        pdf_doc = db.query(Document).filter(
            Document.id == doc_ids.get("pdf")
        ).first() if doc_ids.get("pdf") else None

        if not pdf_doc:
            raise HTTPException(status_code=404, detail="PDF document not found")

        # Get Excel documents in upload order - CRITICAL: file id drives the Excel viewer
        excel_ids = doc_ids.get("excel") or []
        excel_docs_by_id = {
            doc.id: doc
            for doc in db.query(Document).filter(Document.id.in_(excel_ids)).all()
        }
        excel_docs = [excel_docs_by_id[eid] for eid in excel_ids if eid in excel_docs_by_id]

        # Use first Excel file's ID for the viewer
        excel_file_id = None
        if excel_docs:
            excel_file_id = excel_docs[0].id
            logger.info(f"Excel file ID for viewer: {excel_file_id}")

        # Previews are pre-rendered to disk by the processing job — return URLs only
        page_count = (result.get("preview") or {}).get("page_count", 0)
        document_preview = {
            "total_pages": page_count,
            "pages": [
                {
                    "page_number": n,
                    "url": f"/api/sessions/{session_id}/preview/{n}",
                }
                for n in range(1, page_count + 1)
            ],
        }

        # Get extraction results
        validated = result.get("validated", {})
        pdf_values = validated.get("pdf_values") or extraction_results.get("all_pdf_values", [])
        excel_norm = normalize_excel_values(
            validated.get("excel_values") or extraction_results.get("all_excel_values")
        )
        excel_values_count = excel_norm["count"]

        # Prepare validation data (excel_values stays an int count — frontend contract)
        validation_data = {
            "session_id": session_id,
            "approach": "comprehensive_direct_value_validation",
            "document_preview": document_preview,
            "pdf_values": pdf_values,
            "excel_values": excel_values_count,
            "excel_file_id": excel_file_id,
            "excel_documents": [
                {
                    "file_id": doc.id,
                    "filename": doc.original_filename,
                    "file_path": doc.stored_path
                }
                for doc in excel_docs
            ],
            "validation_statistics": {
                "total_pdf_values": len(pdf_values),
                "total_excel_values": excel_values_count,
                "total_pages": page_count,
            },
            "validation_features": {
                "edit_pdf_values": True,
                "edit_excel_values": True,
                "coordinate_based_highlighting": True,
                "excel_viewer_enabled": excel_file_id is not None
            }
        }

        logger.info(f"Validation data prepared: {len(pdf_values)} PDF values, {excel_values_count} Excel values")
        logger.info(f"Excel viewer enabled: {excel_file_id is not None}")

        return validation_data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to prepare validation data: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to prepare validation data: {str(e)}")


# Comprehensive Direct Audit
@router.post("/api/validation/start-direct-audit/{session_id}", status_code=202)
async def start_direct_audit(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Queue a direct comprehensive audit — returns 202; the worker picks up the job."""
    logger.info(f"Queueing COMPREHENSIVE direct audit for session: {session_id}")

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

    # One audit at a time per process: mirror the processing enqueue guard,
    # but cover the parent AND its audit children (history shows them as one).
    child_ids = [
        row.id for row in
        db.query(AuditSession.id).filter(AuditSession.parent_id == sid).all()
    ]
    if active_job_session_ids(db, [sid, *child_ids]):
        raise HTTPException(
            status_code=409,
            detail="An audit is already running for this session",
        )

    # Get validated values
    validated = (session.result or {}).get("validated", {})
    pdf_values = validated.get("pdf_values") or []
    excel_norm = normalize_excel_values(validated.get("excel_values"))

    if len(pdf_values) == 0:
        raise HTTPException(status_code=400, detail="No PDF values available for audit")

    # Create direct audit session
    audit_session_id = str(uuid.uuid4())

    # Add comprehensive audit metadata
    audit_metadata = {
        "audit_type": "comprehensive_direct_validation",
        "ai_model": get_settings().GEMINI_MODEL,
        "pdf_values_count": len(pdf_values),
        "excel_values_count": excel_norm["count"],
        "total_values_to_audit": len(pdf_values),
        "total_excel_sources_available": excel_norm["count"],
        "extraction_approach": "comprehensive_no_limits",
        "coverage_percentage": 100.0,
        "initiated_by": current_user.username,
        "start_timestamp": datetime.now(timezone.utc).isoformat()
    }

    audit_session = AuditSession(
        id=audit_session_id,
        user_id=current_user.id,
        parent_id=session.id,
        kind="direct_audit",
        status="queued",
        result={
            "input": {
                "pdf_values": pdf_values,
                "excel_values": excel_norm,
            },
            "metadata": audit_metadata,
            "progress": {"message": "Audit queued for processing..."},
        },
    )

    job = Job(session_id=audit_session_id, type="direct_audit", payload={})

    db.add(audit_session)
    db.add(job)
    db.commit()

    logger.info(f"Audit session created: {audit_session_id} (job {job.id})")
    logger.info(f"Queued audit for {len(pdf_values)} PDF values against {excel_norm['count']} Excel values")

    return {
        "status": "audit_started",
        "job_id": job.id,
        "session_id": session_id,
        "audit_session_id": audit_session_id
    }
