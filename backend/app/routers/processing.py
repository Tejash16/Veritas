"""Comprehensive document processing endpoints and background task."""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.tasks import spawn
from app.db.models import Document, EnhancedUploadSession, User
from app.db.session import SessionLocal, get_db
from app.services.ai.enhanced_ai_service import get_ai_service

logger = structlog.get_logger()

router = APIRouter()


async def process_comprehensive_in_background(session_id: str):
    """Background task to process documents comprehensively and update database"""
    db = SessionLocal()

    try:
        start_time = datetime.now(timezone.utc)
        logger.info(f"Background comprehensive processing started for: {session_id}")

        session = db.query(EnhancedUploadSession).filter(
            EnhancedUploadSession.session_id == session_id
        ).first()

        if not session:
            logger.error(f"Session not found: {session_id}")
            return

        # Get documents
        pdf_doc = db.query(Document).filter(
            Document.file_id == session.pdf_document_id
        ).first()

        excel_docs = db.query(Document).filter(
            Document.file_id.in_(session.excel_document_ids or [])
        ).all()

        if not pdf_doc or not excel_docs:
            session.processing_status = "failed"
            session.processing_message = "Documents not found"
            db.commit()
            return

        # Update status to processing
        session.processing_status = "processing"
        session.processing_message = "Initializing document processing..."
        session.processing_start_date = start_time
        db.commit()

        # Process PDF with comprehensive extraction
        logger.info(f"COMPREHENSIVE PDF processing: {pdf_doc.filename}")
        pdf_doc.processing_status = "processing"
        session.processing_message = f"Extracting data from PDF: {pdf_doc.filename}"
        db.commit()

        # Pass db session to PDF extraction for status updates
        pdf_analysis = await get_ai_service().extract_comprehensive_pdf_data(
            pdf_doc.file_path,
            db_session=db,
            session_id=session_id
        )

        pdf_doc.comprehensive_analysis = pdf_analysis
        pdf_doc.processing_status = "processed"
        pdf_doc.processed_date = datetime.now(timezone.utc)
        session.processing_message = "PDF extraction completed"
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
            logger.info(f"COMPREHENSIVE Excel processing: {excel_doc.filename}")
            excel_doc.processing_status = "processing"
            session.processing_message = f"Extracting data from Excel: {excel_doc.filename}"
            db.commit()

            try:
                # Use the NEW comprehensive Excel extraction with status updates
                excel_analysis = await get_ai_service().analyze_excel_comprehensive(
                    excel_doc.file_path,
                    db_session=db,
                    session_id=session_id
                )

                excel_doc.comprehensive_analysis = excel_analysis
                excel_doc.processing_status = "processed"
                excel_doc.processed_date = datetime.now(timezone.utc)

                excel_analyses[excel_doc.file_id] = excel_analysis
                # potential_sources is a count (the extracted values live in the vector DB)
                extracted_count = int(excel_analysis.get("potential_sources") or 0)
                excel_summary["count"] += extracted_count
                comprehensive_statistics["total_excel_values_extracted"] += extracted_count
                comprehensive_statistics["files_processed"] += 1

            except Exception as excel_error:
                logger.error(f"Error processing Excel file {excel_doc.filename}: {excel_error}")
                excel_doc.processing_status = "failed_partial"
                comprehensive_statistics["processing_errors"] += 1
                session.processing_message = f"Error processing {excel_doc.filename}: {str(excel_error)}"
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

        # Store COMPREHENSIVE extraction results
        session.extraction_results = {
            "pdf_analysis": pdf_analysis,
            "excel_analyses": excel_analyses,
            "all_pdf_values": pdf_analysis.get('all_extracted_values', []),
            "all_excel_values": excel_summary,  # {"count": int, "values": list}
            "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
            "approach": "comprehensive_no_limits",
            "comprehensive_statistics": comprehensive_statistics
        }

        # Store comprehensive statistics
        session.comprehensive_statistics = comprehensive_statistics
        session.extraction_performance = {
            "processing_duration_seconds": processing_duration,
            "total_values_extracted": len(pdf_analysis.get('all_extracted_values', [])) + excel_summary["count"],
            "values_per_second": (len(pdf_analysis.get('all_extracted_values', [])) + excel_summary["count"]) / max(processing_duration, 1),
            "files_processed": len(excel_docs) + 1,
            "success_rate": (comprehensive_statistics["files_processed"] + 1) / (len(excel_docs) + 1) * 100
        }

        # Initialize validated values with ALL extracted values
        session.validated_pdf_values = pdf_analysis.get('all_extracted_values', [])
        session.validated_excel_values = excel_summary

        # Update final status
        session.processing_status = "completed"
        session.processing_message = "Processing completed successfully"
        session.processing_completion_date = end_time

        db.commit()

        pdf_count = len(pdf_analysis.get('all_extracted_values', []))
        excel_count = excel_summary["count"]

        logger.info(f"COMPREHENSIVE processing completed for session: {session_id}")
        logger.info(f"COMPREHENSIVE results: {pdf_count} PDF values + {excel_count} Excel values = {pdf_count + excel_count} total values")
        logger.info(f"Processing performance: {processing_duration:.2f}s, {comprehensive_statistics.get('excel_values_per_second', 0):.2f} values/sec")

    except Exception as e:
        logger.error(f"Comprehensive processing failed for session {session_id}: {e}")

        try:
            session = db.query(EnhancedUploadSession).filter(
                EnhancedUploadSession.session_id == session_id
            ).first()
            if session:
                session.processing_status = "failed"
                session.processing_message = f"Processing failed: {str(e)}"
                db.commit()
        except Exception as db_error:
            logger.error(f"Failed to update session status: {db_error}")
    finally:
        db.close()


# ENHANCED Document Processing with Comprehensive Extraction
@router.post("/api/process/comprehensive/{session_id}")
async def process_documents_comprehensive(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """COMPREHENSIVE document processing with no artificial limits - Returns immediately and processes in background"""
    logger.info(f"Starting COMPREHENSIVE processing for session: {session_id}")

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get documents
    pdf_doc = db.query(Document).filter(
        Document.file_id == session.pdf_document_id
    ).first()

    excel_docs = db.query(Document).filter(
        Document.file_id.in_(session.excel_document_ids or [])
    ).all()

    if not pdf_doc:
        raise HTTPException(status_code=400, detail="PDF document not found")

    if not excel_docs:
        raise HTTPException(status_code=400, detail="Excel documents not found")

    try:
        # Initialize processing status
        session.processing_status = "pending"
        session.processing_message = "Processing queued..."
        session.processing_start_date = datetime.now(timezone.utc)
        db.commit()

        logger.info(f"Processing session queued: {session_id}")

        # Start background processing (spawn keeps a strong task reference)
        spawn(process_comprehensive_in_background(session_id))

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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current status of document processing (for polling)"""
    # Expire all cached objects to force fresh read from database
    db.expire_all()

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Refresh the session object to get the latest data from the database
    db.refresh(session)

    return {
        "session_id": session.session_id,
        "processing_status": session.processing_status,
        "processing_message": session.processing_message,
        "pages_completed": session.pages_completed,  # Use this for progress bar (monotonically increasing)
        "current_page": session.current_page,  # Deprecated: kept for backwards compatibility
        "total_pages": session.total_pages,
        "pdf_values_extracted": session.pdf_values_extracted,
        "excel_embeddings_created": session.excel_embeddings_created,
        "total_excel_cells": session.total_excel_cells,
        "processing_start_date": session.processing_start_date.isoformat() if session.processing_start_date else None,
        "processing_completion_date": session.processing_completion_date.isoformat() if session.processing_completion_date else None,
        "extraction_results": session.extraction_results if session.processing_status == "completed" else None
    }
