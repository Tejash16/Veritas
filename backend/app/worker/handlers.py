"""Job handlers: bodies of the old router background tasks, now run by the worker.

Handlers raise on failure — run_job() owns marking the job and session failed.
DB access follows the read → merge_result → commit burst pattern; no
transaction is ever held open across a Gemini call.
"""

import asyncio
import math
from datetime import datetime, timezone
from pathlib import Path

import structlog

from app.db.models import AuditSession, Document, merge_result
from app.db.session import SessionLocal
from app.services.ai.enhanced_ai_service import get_ai_service
from app.services.storage import faiss_dir, find_document_path, preview_dir
from app.worker.queue import ClaimedJob

logger = structlog.get_logger()

# The EnhancedGeminiService singleton stores the loaded FAISS index/contexts on
# itself, so two concurrent direct audits in one process would clobber each
# other. Serialize them until Phase 5 replaces FAISS with per-session pgvector.
_direct_audit_lock = asyncio.Lock()


def render_previews(pdf_path: str, out_dir: Path) -> int:
    """Render every PDF page to out_dir/page_{n}.png (1-based). Returns page count."""
    import fitz  # PyMuPDF

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    try:
        mat = fitz.Matrix(2.0, 2.0)  # 2x zoom, same quality as the old inline preview
        for i, page in enumerate(doc, start=1):
            page.get_pixmap(matrix=mat).save(str(out_dir / f"page_{i}.png"))
        return len(doc)
    finally:
        doc.close()


async def process_comprehensive(job: ClaimedJob) -> None:
    """Comprehensive PDF + Excel extraction for a validation session."""
    session_id = job.session_id
    db = SessionLocal()

    try:
        start_time = datetime.now(timezone.utc)
        logger.info(f"Comprehensive processing started for: {session_id}")

        session = db.query(AuditSession).filter(
            AuditSession.id == session_id,
            AuditSession.kind == "validation"
        ).first()

        if not session:
            raise RuntimeError(f"Validation session not found: {session_id}")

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
            raise RuntimeError("Documents not found")

        pdf_path = find_document_path(pdf_doc)
        if pdf_path is None:
            raise RuntimeError(f"PDF file missing on disk: {pdf_doc.stored_path}")

        # Update status to processing
        session.status = "processing"
        merge_result(session, {"progress": {
            "message": "Initializing document processing...",
            "started_at": start_time.isoformat(),
        }})
        db.commit()

        # Render page previews to disk (served by GET /api/sessions/{id}/preview/{page})
        merge_result(session, {"progress": {"message": "Rendering document previews..."}})
        db.commit()
        page_count = await asyncio.to_thread(render_previews, str(pdf_path), preview_dir(session_id))
        merge_result(session, {"preview": {"page_count": page_count}})
        db.commit()

        # Process PDF with comprehensive extraction
        logger.info(f"COMPREHENSIVE PDF processing: {pdf_doc.original_filename}")
        merge_result(session, {"progress": {
            "message": f"Extracting data from PDF: {pdf_doc.original_filename}"
        }})
        db.commit()

        # Pass db session to PDF extraction for status updates
        pdf_analysis = await get_ai_service().extract_comprehensive_pdf_data(
            str(pdf_path),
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

        session_faiss_dir = str(faiss_dir(session_id))

        for excel_doc in excel_docs:
            logger.info(f"COMPREHENSIVE Excel processing: {excel_doc.original_filename}")
            merge_result(session, {"progress": {
                "message": f"Extracting data from Excel: {excel_doc.original_filename}"
            }})
            db.commit()

            try:
                excel_path = find_document_path(excel_doc)
                if excel_path is None:
                    raise RuntimeError(f"Excel file missing on disk: {excel_doc.stored_path}")

                # Use the comprehensive Excel extraction with status updates
                excel_analysis = await get_ai_service().analyze_excel_comprehensive(
                    str(excel_path),
                    session_id=session_id,
                    faiss_dir=session_faiss_dir,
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

    finally:
        db.close()


async def direct_audit(job: ClaimedJob) -> None:
    """Direct comprehensive audit of validated PDF values against the FAISS index."""
    audit_session_id = job.session_id

    async with _direct_audit_lock:
        db = SessionLocal()
        try:
            logger.info(f"Audit processing started for: {audit_session_id}")

            audit_session = db.query(AuditSession).filter(
                AuditSession.id == audit_session_id,
                AuditSession.kind == "direct_audit"
            ).first()

            if not audit_session:
                raise RuntimeError(f"Audit session not found: {audit_session_id}")

            audit_input = (audit_session.result or {}).get("input", {})
            audit_metadata = (audit_session.result or {}).get("metadata", {})
            pdf_values = audit_input.get("pdf_values") or []
            parent_id = audit_session.parent_id

            if not pdf_values:
                raise RuntimeError("No PDF values available for audit")

            fdir = faiss_dir(parent_id) if parent_id else None
            if fdir is None or not (fdir / "faiss_index.index").is_file():
                raise RuntimeError(
                    "Source data index not found — re-run document processing"
                )

            # Update status to processing
            audit_session.status = "processing"
            merge_result(audit_session, {"progress": {"message": "Initializing audit process..."}})
            db.commit()

            start_time = datetime.now(timezone.utc)

            # Calculate batches
            batch_size = 10
            total_batches = math.ceil(len(pdf_values) / batch_size)

            audit_session.progress = 0
            merge_result(audit_session, {"progress": {
                "total_batches": total_batches,
                "current_batch": 0,
            }})
            db.commit()

            # Use enhanced Gemini service for comprehensive direct audit with progress updates
            audit_results = await get_ai_service().run_direct_comprehensive_audit(
                pdf_json_data=pdf_values,
                batch_size=batch_size,
                db_session=db,
                audit_session_id=audit_session_id,
                faiss_dir=str(fdir),
            )

            if isinstance(audit_results, dict) and audit_results.get("error"):
                raise RuntimeError(str(audit_results["error"]))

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

            # Save results (merge_result reassigns — in-place JSONB mutation never persists)
            audit_session.status = "completed"
            merge_result(audit_session, {
                "audit_results": enhanced_audit_results,
                "metadata": {
                    "completion_timestamp": end_time.isoformat(),
                    "audit_duration_seconds": audit_duration,
                },
                "progress": {
                    "message": "Audit completed successfully",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            })

            db.commit()

            summary = audit_results.get("summary", {})
            matched = summary.get("matched", 0)
            total_audited = summary.get("total", len(pdf_values))

            logger.info(f"Audit completed: {audit_session_id}")
            logger.info(f"Results: {matched}/{total_audited} values matched")
            logger.info(f"Performance: {audit_duration:.2f}s, {len(pdf_values) / max(audit_duration, 1):.2f} values/sec")

        finally:
            db.close()


HANDLERS = {
    "process_comprehensive": process_comprehensive,
    "direct_audit": direct_audit,
}
