"""Comprehensive document processing endpoints and background task."""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.core.tasks import spawn
from app.db.models import AuditSession, Document, User, merge_result, uuid_or_none
from app.db.session import SessionLocal, get_db
from app.services.ai.enhanced_ai_service import get_ai_service
from app.services.storage import resolve_document_path

logger = structlog.get_logger()

router = APIRouter()


async def process_comprehensive_in_background(session_id: str):
    """Background task to process documents comprehensively and update database"""
    db = SessionLocal()

    try:
        start_time = datetime.now(timezone.utc)
        logger.info(f"Background comprehensive processing started for: {session_id}")

        session = db.query(AuditSession).filter(
            AuditSession.id == session_id,
            AuditSession.kind == "validation"
        ).first()

        if not session:
            logger.error(f"Session not found: {session_id}")
            return

        # Get documents
        result = session.result or {}
        doc_ids = result.get("documents", {})
        pdf_doc = db.query(Document).filter(
            Document.id == doc_ids.get("pdf")
        ).first() if doc_ids.get("pdf") else None

        excel_docs = db.query(Document).filter(
            Document.id.in_(doc_ids.get("excel") or [])
        ).all()

        if not pdf_doc or not excel_docs:
            session.status = "failed"
            session.error = "Documents not found"
            merge_result(session, {"progress": {"message": "Documents not found"}})
            db.commit()
            return

        # Update status to processing
        session.status = "processing"
        merge_result(session, {"progress": {
            "message": "Initializing document processing...",
            "started_at": start_time.isoformat(),
        }})
        db.commit()

        # Process PDF with comprehensive extraction
        logger.info(f"COMPREHENSIVE PDF processing: {pdf_doc.original_filename}")
        merge_result(session, {"progress": {
            "message": f"Extracting data from PDF: {pdf_doc.original_filename}"
        }})
        db.commit()

        # Pass db session to PDF extraction for status updates
        pdf_analysis = await get_ai_service().extract_comprehensive_pdf_data(
            str(resolve_document_path(pdf_doc)),
            db_session=db,
            session_id=session_id
        )

        merge_result(session, {"progress": {"message": "PDF extraction completed"}})
        db.commit()

        # Process ALL Excel files with COMPREHENSIVE extraction (NO LIMITS)
        # Canonical internal shape for excel values: {"count": int, "values": list}
        excel_summary = {"count": 0, "values": []}
        excel_analyses = {}
        comprehensive_statistics = {
            "total_excel_files": len(excel_docs),
            "files_processed": 0,
            "total_excel_values_extracted": 0,
            "processing_errors": 0,
            "extraction_start_time": start_time.isoformat()
        }

        for excel_doc in excel_docs:
            logger.info(f"COMPREHENSIVE Excel processing: {excel_doc.original_filename}")
            merge_result(session, {"progress": {
                "message": f"Extracting data from Excel: {excel_doc.original_filename}"
            }})
            db.commit()

            try:
                # Use the NEW comprehensive Excel extraction with status updates
                excel_analysis = await get_ai_service().analyze_excel_comprehensive(
                    str(resolve_document_path(excel_doc)),
                    db_session=db,
                    session_id=session_id
                )

                excel_analyses[excel_doc.id] = excel_analysis
                # potential_sources is a count (the extracted values live in the vector DB)
                extracted_count = int(excel_analysis.get("potential_sources") or 0)
                excel_summary["count"] += extracted_count
                comprehensive_statistics["total_excel_values_extracted"] += extracted_count
                comprehensive_statistics["files_processed"] += 1

            except Exception as excel_error:
                logger.error(f"Error processing Excel file {excel_doc.original_filename}: {excel_error}")
                comprehensive_statistics["processing_errors"] += 1
                merge_result(session, {"progress": {
                    "message": f"Error processing {excel_doc.original_filename}: {str(excel_error)}"
                }})
                db.commit()
                # Continue with other files instead of failing completely
                continue

        # Calculate processing performance
        end_time = datetime.now(timezone.utc)
        processing_duration = (end_time - start_time).total_seconds()

        comprehensive_statistics.update({
            "extraction_end_time": end_time.isoformat(),
            "processing_duration_seconds": processing_duration,
            "excel_values_per_second": comprehensive_statistics["total_excel_values_extracted"] / max(processing_duration, 1),
            "average_values_per_file": comprehensive_statistics["total_excel_values_extracted"] / max(comprehensive_statistics["files_processed"], 1)
        })

        all_pdf_values = pdf_analysis.get('all_extracted_values', [])

        # Store COMPREHENSIVE extraction results + validated values + final status
        session.status = "completed"
        merge_result(session, {
            "extraction": {
                "pdf_analysis": pdf_analysis,
                "excel_analyses": excel_analyses,
                "all_pdf_values": all_pdf_values,
                "all_excel_values": excel_summary,  # {"count": int, "values": list}
                "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
                "approach": "comprehensive_no_limits",
                "comprehensive_statistics": comprehensive_statistics
            },
            "statistics": comprehensive_statistics,
            "performance": {
                "processing_duration_seconds": processing_duration,
                "total_values_extracted": len(all_pdf_values) + excel_summary["count"],
                "values_per_second": (len(all_pdf_values) + excel_summary["count"]) / max(processing_duration, 1),
                "files_processed": len(excel_docs) + 1,
                "success_rate": (comprehensive_statistics["files_processed"] + 1) / (len(excel_docs) + 1) * 100
            },
            # Initialize validated values with ALL extracted values
            "validated": {
                "pdf_values": all_pdf_values,
                "excel_values": excel_summary,
            },
            "progress": {
                "message": "Processing completed successfully",
                "completed_at": end_time.isoformat(),
            },
        })

        db.commit()

        pdf_count = len(all_pdf_values)
        excel_count = excel_summary["count"]

        logger.info(f"COMPREHENSIVE processing completed for session: {session_id}")
        logger.info(f"COMPREHENSIVE results: {pdf_count} PDF values + {excel_count} Excel values = {pdf_count + excel_count} total values")
        logger.info(f"Processing performance: {processing_duration:.2f}s, {comprehensive_statistics.get('excel_values_per_second', 0):.2f} values/sec")

    except Exception as e:
        logger.error(f"Comprehensive processing failed for session {session_id}: {e}")

        try:
            session = db.query(AuditSession).filter(
                AuditSession.id == session_id
            ).first()
            if session:
                session.status = "failed"
                session.error = str(e)
                merge_result(session, {"progress": {"message": f"Processing failed: {str(e)}"}})
                db.commit()
        except Exception as db_error:
            logger.error(f"Failed to update session status: {db_error}")
    finally:
        db.close()


# ENHANCED Document Processing with Comprehensive Extraction
@router.post("/api/process/comprehensive/{session_id}")
async def process_documents_comprehensive(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """COMPREHENSIVE document processing with no artificial limits - Returns immediately and processes in background"""
    logger.info(f"Starting COMPREHENSIVE processing for session: {session_id}")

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

    try:
        # Initialize processing status
        session.status = "pending"
        merge_result(session, {"progress": {
            "message": "Processing queued...",
            "started_at": datetime.now(timezone.utc).isoformat(),
        }})
        db.commit()

        logger.info(f"Processing session queued: {session_id}")

        # Start background processing (spawn keeps a strong task reference)
        spawn(process_comprehensive_in_background(sid))

        # Return immediately with session ID
        return {
            "status": "processing_started",
            "session_id": session_id
        }

    except Exception as e:
        logger.error(f"Failed to start comprehensive processing: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start processing: {str(e)}")


# Processing Status (for polling)
@router.get("/api/process/status/{session_id}")
async def get_processing_status(
    session_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get current status of document processing (for polling)"""
    sid = uuid_or_none(session_id)
    if sid is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # Expire all cached objects to force fresh read from database
    db.expire_all()

    session = db.query(AuditSession).filter(
        AuditSession.id == sid,
        AuditSession.user_id == current_user.id,
        AuditSession.kind == "validation"
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Refresh the session object to get the latest data from the database
    db.refresh(session)

    result = session.result or {}
    progress = result.get("progress", {})

    return {
        "session_id": session_id,
        "processing_status": session.status,
        "processing_message": progress.get("message"),
        "pages_completed": progress.get("pages_completed", 0),  # Use this for progress bar (monotonically increasing)
        "current_page": progress.get("current_page", 0),  # Deprecated: kept for backwards compatibility
        "total_pages": progress.get("total_pages", 0),
        "pdf_values_extracted": progress.get("pdf_values_extracted", 0),
        "excel_embeddings_created": progress.get("excel_embeddings_created", 0),
        "total_excel_cells": progress.get("total_excel_cells", 0),
        "processing_start_date": progress.get("started_at"),
        "processing_completion_date": progress.get("completed_at"),
        "extraction_results": result.get("extraction") if session.status == "completed" else None
    }
