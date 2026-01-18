"""Comprehensive document processing endpoints — job enqueue + slim status polling.

The actual processing runs in the worker container (app/worker/handlers.py).
"""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, Job, User, merge_result, uuid_or_none
from app.db.session import get_db

logger = structlog.get_logger()

router = APIRouter()


# ENHANCED Document Processing with Comprehensive Extraction
@router.post("/api/process/comprehensive/{session_id}", status_code=202)
async def process_documents_comprehensive(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Queue comprehensive document processing — returns 202; the worker picks up the job."""
    logger.info(f"Queueing COMPREHENSIVE processing for session: {session_id}")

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

    # Get documents
    doc_ids = (session.result or {}).get("documents", {})
    pdf_doc = db.query(Document).filter(
        Document.id == doc_ids.get("pdf")
    ).first() if doc_ids.get("pdf") else None

    excel_docs = db.query(Document).filter(
        Document.id.in_(doc_ids.get("excel") or [])
    ).all()

    if not pdf_doc:
        raise HTTPException(status_code=400, detail="PDF document not found")

    if not excel_docs:
        raise HTTPException(status_code=400, detail="Excel documents not found")

    # Reject a second enqueue while one is still pending/running
    active_job = db.query(Job).filter(
        Job.session_id == sid,
        Job.status.in_(("queued", "running"))
    ).first()
    if active_job:
        raise HTTPException(status_code=409, detail="Processing already in progress")

    session.status = "queued"
    merge_result(session, {"progress": {
        "message": "Processing queued...",
        "started_at": datetime.now(timezone.utc).isoformat(),
    }})
    job = Job(session_id=sid, type="process_comprehensive", payload={})
    db.add(job)
    db.commit()

    logger.info(f"Processing job queued: session={session_id} job={job.id}")

    return {
        "status": "queued",
        "job_id": job.id,
        "session_id": session_id
    }


# Processing Status (for polling)
@router.get("/api/process/status/{session_id}")
async def get_processing_status(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Slim processing status for polling: {status, progress, error} only.

    Full results are served by GET /api/validation/data/{session_id} once completed.
    """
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

    return {
        "status": session.status,
        "progress": (session.result or {}).get("progress", {}),
        "error": session.error,
    }
