"""Validation data and direct-audit endpoints, plus their background task."""

import base64
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.tasks import spawn
from app.db.models import DirectAuditSession, Document, EnhancedUploadSession, User
from app.db.session import SessionLocal, get_db
from app.schemas.common import normalize_excel_values
from app.services.ai.enhanced_ai_service import get_ai_service

logger = structlog.get_logger()

router = APIRouter()


# Document preview generation
async def generate_document_preview(pdf_path: str) -> Dict[str, Any]:
    """Generate document preview with page images for validation UI"""
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(pdf_path)
        pages = []

        for page_num in range(len(doc)):
            page = doc[page_num]

            # Generate high-quality image for preview
            mat = fitz.Matrix(2.0, 2.0)  # 2x zoom for good quality
            pix = page.get_pixmap(matrix=mat)
            img_data = pix.tobytes("png")

            # Convert to base64 for frontend
            img_base64 = base64.b64encode(img_data).decode('utf-8')

            pages.append({
                "page_number": page_num + 1,
                "image_data": img_base64,
                "width": pix.width,
                "height": pix.height,
                "format": "png"
            })

        doc.close()

        return {
            "total_pages": len(pages),
            "pages": pages,
            "preview_quality": "high",
            "coordinate_system": "normalized"
        }

    except Exception as e:
        logger.error(f"Document preview generation failed: {e}")
        return {
            "total_pages": 0,
            "pages": [],
            "error": str(e)
        }


# Direct Validation Endpoints
@router.get("/api/validation/data/{session_id}")
async def get_validation_data(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive validation data for direct value validation"""
    logger.info(f"Loading validation data for session: {session_id}")

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not session.extraction_results:
        raise HTTPException(status_code=404, detail="No extraction results available")

    try:
        # Get PDF document
        pdf_doc = db.query(Document).filter(
            Document.file_id == session.pdf_document_id
        ).first()

        if not pdf_doc:
            raise HTTPException(status_code=404, detail="PDF document not found")

        # Get Excel documents - CRITICAL: Get file_id for Excel viewer
        excel_docs = db.query(Document).filter(
            Document.file_id.in_(session.excel_document_ids or [])
        ).all()

        # Use first Excel file's ID for the viewer
        excel_file_id = None
        if excel_docs:
            excel_file_id = excel_docs[0].file_id  # This is the UUID file_id
            logger.info(f"Excel file ID for viewer: {excel_file_id}")

        # Generate document preview
        document_preview = await generate_document_preview(pdf_doc.file_path)

        # Get extraction results
        extraction_results = session.extraction_results
        pdf_values = session.validated_pdf_values or extraction_results.get("all_pdf_values", [])
        excel_norm = normalize_excel_values(
            session.validated_excel_values or extraction_results.get("all_excel_values")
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
                    "file_id": doc.file_id,
                    "filename": doc.filename,
                    "file_path": doc.file_path
                }
                for doc in excel_docs
            ],
            "validation_statistics": {
                "total_pdf_values": len(pdf_values),
                "total_excel_values": excel_values_count,
                "total_pages": document_preview.get("total_pages", 0),
            },
            "validation_features": {
                "edit_pdf_values": True,
                "edit_excel_values": True,
                "coordinate_based_highlighting": True,
                "excel_viewer_enabled": excel_file_id is not None
            }
        }

        session.validation_data = validation_data
        db.commit()

        logger.info(f"Validation data prepared: {len(pdf_values)} PDF values, {excel_values_count} Excel values")
        logger.info(f"Excel viewer enabled: {excel_file_id is not None}")

        return validation_data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to prepare validation data: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to prepare validation data: {str(e)}")


async def process_audit_in_background(audit_session_id: str, pdf_values: list, excel_values, audit_metadata: dict):
    """Background task to process audit and update database"""
    db = SessionLocal()

    try:
        logger.info(f"Background audit processing started for: {audit_session_id}")

        audit_session = db.query(DirectAuditSession).filter(
            DirectAuditSession.audit_session_id == audit_session_id
        ).first()

        if not audit_session:
            logger.error(f"Audit session not found: {audit_session_id}")
            return

        # Update status to processing
        audit_session.status = "processing"
        audit_session.processing_message = "Initializing audit process..."
        db.commit()

        start_time = datetime.now(timezone.utc)

        # Calculate batches
        batch_size = 10
        total_batches = math.ceil(len(pdf_values) / batch_size)

        audit_session.total_batches = total_batches
        audit_session.current_batch = 0
        db.commit()

        # Use enhanced Gemini service for comprehensive direct audit with progress updates
        audit_results = await get_ai_service().run_direct_comprehensive_audit(
            pdf_json_data=pdf_values,
            batch_size=batch_size,
            db_session=db,
            audit_session_id=audit_session_id
        )

        end_time = datetime.now(timezone.utc)
        audit_duration = (end_time - start_time).total_seconds()

        # Prepare audit results with metadata
        enhanced_audit_results = {
            **audit_results,
            "audit_metadata": {
                **audit_metadata,
                "completion_timestamp": end_time.isoformat(),
                "audit_duration_seconds": audit_duration,
                "values_per_second": len(pdf_values) / max(audit_duration, 1),
                "excel_comparison_scope": "comprehensive_all_sources",
                "limitations_removed": [
                    "excel_extraction_limits",
                    "mapping_bottlenecks",
                    "artificial_cell_limits",
                    "sheet_count_restrictions"
                ]
            }
        }

        # Save results
        audit_session.audit_results = enhanced_audit_results
        audit_session.status = "completed"
        audit_session.completion_date = datetime.now(timezone.utc)
        audit_session.processing_message = "Audit completed successfully"

        if audit_session.comprehensive_audit_metadata:
            audit_session.comprehensive_audit_metadata.update({
                "completion_timestamp": end_time.isoformat(),
                "audit_duration_seconds": audit_duration
            })

        db.commit()

        summary = audit_results.get("summary", {})
        matched = summary.get("matched", 0)
        total_audited = summary.get("total", len(pdf_values))

        logger.info(f"Background audit completed: {audit_session_id}")
        logger.info(f"Results: {matched}/{total_audited} values matched")
        logger.info(f"Performance: {audit_duration:.2f}s, {len(pdf_values) / max(audit_duration, 1):.2f} values/sec")

    except Exception as e:
        logger.error(f"Background audit failed for {audit_session_id}: {e}")
        try:
            audit_session = db.query(DirectAuditSession).filter(
                DirectAuditSession.audit_session_id == audit_session_id
            ).first()
            if audit_session:
                audit_session.status = "failed"
                audit_session.processing_message = f"Audit failed: {str(e)}"
                db.commit()
        except Exception as db_error:
            logger.error(f"Failed to update audit session status: {db_error}")
    finally:
        db.close()


# Comprehensive Direct Audit
@router.post("/api/validation/start-direct-audit/{session_id}")
async def start_direct_audit(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Start direct comprehensive audit of ALL PDF vs ALL Excel values - Returns immediately"""
    logger.info(f"Starting COMPREHENSIVE direct audit for session: {session_id}")

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get validated values
    pdf_values = session.validated_pdf_values or []
    excel_norm = normalize_excel_values(session.validated_excel_values)

    if len(pdf_values) == 0:
        raise HTTPException(status_code=400, detail="No PDF values available for audit")

    try:
        # Create direct audit session
        audit_session_id = str(uuid.uuid4())

        # Add comprehensive audit metadata
        audit_metadata = {
            "audit_type": "comprehensive_direct_validation",
            "ai_model": "gemini-2.5-pro-comprehensive",
            "pdf_values_count": len(pdf_values),
            "excel_values_count": excel_norm["count"],
            "total_values_to_audit": len(pdf_values),
            "total_excel_sources_available": excel_norm["count"],
            "extraction_approach": "comprehensive_no_limits",
            "coverage_percentage": 100.0,
            "initiated_by": current_user.username,
            "start_timestamp": datetime.now(timezone.utc).isoformat()
        }

        audit_session = DirectAuditSession(
            audit_session_id=audit_session_id,
            upload_session_id=session_id,
            user_id=current_user.user_id,
            validated_pdf_values=pdf_values,
            validated_excel_values=excel_norm,
            status="pending",
            comprehensive_audit_metadata=audit_metadata,
            processing_message="Audit queued for processing..."
        )

        db.add(audit_session)
        db.commit()

        logger.info(f"Audit session created: {audit_session_id}")
        logger.info(f"Queuing audit for {len(pdf_values)} PDF values against {excel_norm['count']} Excel values")

        # Start background processing (spawn keeps a strong task reference)
        spawn(process_audit_in_background(
            audit_session_id,
            pdf_values,
            excel_norm,
            audit_metadata
        ))

        # Return immediately with audit session ID
        return {
            "status": "audit_started",
            "session_id": session_id,
            "audit_session_id": audit_session_id
        }

    except Exception as e:
        logger.error(f"Failed to start comprehensive direct audit: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start audit: {str(e)}")
