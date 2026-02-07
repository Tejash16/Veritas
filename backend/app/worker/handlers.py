"""Job handlers: bodies of the old router background tasks, now run by the worker.

Handlers raise on failure — run_job() owns marking the job and session failed.
DB access follows the read → merge_result → commit burst pattern; no
transaction is ever held open across a Gemini call.
"""

import asyncio
import math
import threading
from datetime import datetime, timezone
from pathlib import Path

import structlog

from app.db.models import AuditSession, Document, merge_result
from app.db.session import SessionLocal
from app.services.ai.audit_service import AuditService
from app.services.ai.embeddings import clear_embeddings
from app.services.excel_tiler import build_tiles
from app.services.session_progress import update_session_progress
from app.services.storage import find_document_path, preview_dir, tiles_dir
from app.worker.queue import ClaimedJob, JobAborted, JobCancelled, job_alive

logger = structlog.get_logger()


class _SiblingAborted(JobAborted):
    """Internal: the other extraction branch failed — abandon remaining work
    quietly and let the sibling's real error surface."""


def _unwrap_branch_error(eg: BaseExceptionGroup) -> BaseException:
    """Flatten a TaskGroup failure into the one exception run_job should see.

    Priority: JobCancelled (session deleted — never a failure) beats the first
    real branch error; _SiblingAborted and CancelledError are echoes of the
    primary failure, never the cause.
    """
    def leaves(group):
        for exc in group.exceptions:
            if isinstance(exc, BaseExceptionGroup):
                yield from leaves(exc)
            else:
                yield exc

    flat = list(leaves(eg))
    for exc in flat:
        if isinstance(exc, JobCancelled):
            return exc
    for exc in flat:
        if not isinstance(exc, (_SiblingAborted, asyncio.CancelledError)):
            return exc
    return RuntimeError("processing branch failed")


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

        abort = threading.Event()

        def check_cancel() -> None:
            # Called from both branches, on the loop and in worker threads.
            # Job row gone => session deleted mid-run => stop quietly; sibling
            # branch failed => stop burning quota on work that can't complete.
            if not job_alive(job.id):
                raise JobCancelled(session_id)
            if abort.is_set():
                raise _SiblingAborted(session_id)

        def write_progress(message: str) -> None:
            if not update_session_progress(session_id, {"message": message}):
                raise JobCancelled(session_id)

        # Render page previews to disk (served by GET /api/sessions/{id}/preview/{page})
        merge_result(session, {"progress": {"message": "Rendering document previews..."}})
        db.commit()
        check_cancel()
        page_count = await asyncio.to_thread(render_previews, str(pdf_path), preview_dir(session_id))
        check_cancel()
        merge_result(session, {"preview": {"page_count": page_count}})
        db.commit()

        ai = AuditService(session_id)

        # The two extraction branches run concurrently: PDF pages hit the
        # Gemini generation model, Excel embeddings the embedding model —
        # separate Vertex quota buckets, so neither throttle starves the
        # other. Each branch writes progress via update_session_progress
        # (own session + row lock); the handler's `db` stays out of them.

        async def pdf_branch() -> dict:
            logger.info(f"COMPREHENSIVE PDF processing: {pdf_doc.original_filename}")
            write_progress(f"Extracting data from PDF: {pdf_doc.original_filename}")
            analysis = await ai.extract_pdf(str(pdf_path), cancel_check=check_cancel)
            write_progress("PDF extraction completed")
            return analysis

        async def excel_branch() -> tuple[dict, dict, dict]:
            # Delete-before-insert: reprocessing the same session never leaves
            # stale embedding rows behind (a crash mid-job restarts clean).
            await asyncio.to_thread(clear_embeddings, session_id)

            # Canonical internal shape for excel values: {"count": int, "values": list}
            excel_summary = {"count": 0, "values": []}
            excel_analyses = {}
            statistics = {
                "total_excel_files": len(excel_docs),
                "files_processed": 0,
                "total_excel_values_extracted": 0,
                "extraction_start_time": start_time.isoformat()
            }

            # Any Excel failure (parse, embed, store) propagates and fails the
            # job — partially-indexed sessions are never marked completed.
            for excel_doc in excel_docs:
                check_cancel()
                logger.info(f"COMPREHENSIVE Excel processing: {excel_doc.original_filename}")
                write_progress(f"Extracting data from Excel: {excel_doc.original_filename}")

                excel_path = find_document_path(excel_doc)
                if excel_path is None:
                    raise RuntimeError(f"Excel file missing on disk: {excel_doc.stored_path}")

                # Precompute viewer tiles first (fast) so the Excel viewer is
                # usable while the slow AI step runs. Failure is non-fatal:
                # tiles are a viewer artifact; the lazy fallback rebuilds them.
                try:
                    await asyncio.to_thread(
                        build_tiles, Path(excel_path), tiles_dir(session_id, str(excel_doc.id))
                    )
                except Exception:
                    logger.warning(
                        "Tile precompute failed; viewer will fall back to lazy tiling",
                        document_id=str(excel_doc.id), exc_info=True,
                    )

                # Comprehensive Excel extraction → per-session pgvector embeddings
                excel_analysis = await ai.analyze_excel(str(excel_path), cancel_check=check_cancel)

                excel_analyses[excel_doc.id] = excel_analysis
                # potential_sources is a count (the extracted values live in the vector DB)
                extracted_count = int(excel_analysis.get("potential_sources") or 0)
                excel_summary["count"] += extracted_count
                statistics["total_excel_values_extracted"] += extracted_count
                statistics["files_processed"] += 1

            return excel_summary, excel_analyses, statistics

        async def _guarded(branch):
            try:
                return await branch()
            except BaseException:
                abort.set()  # the sibling sees this at its next check_cancel()
                raise

        try:
            async with asyncio.TaskGroup() as tg:
                pdf_task = tg.create_task(_guarded(pdf_branch))
                excel_task = tg.create_task(_guarded(excel_branch))
        except BaseExceptionGroup as eg:
            raise _unwrap_branch_error(eg) from eg

        pdf_analysis = pdf_task.result()
        excel_summary, excel_analyses, comprehensive_statistics = excel_task.result()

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

        # Both branches wrote result.progress through their own sessions —
        # re-read the row so the final merge builds on their keys instead of
        # this handler's stale snapshot. No concurrent writers remain here.
        db.refresh(session)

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
    """Direct comprehensive audit of validated PDF values against the parent
    session's pgvector embeddings. Safe to run concurrently — all retrieval
    state is per-session in the database."""
    audit_session_id = job.session_id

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

        if not parent_id:
            raise RuntimeError("Audit session has no parent validation session")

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

        def check_cancel() -> None:
            # Job rows cascade with the audit session — a missing row means
            # this audit (or its whole parent) was deleted mid-run.
            if not job_alive(job.id):
                raise JobCancelled(audit_session_id)

        # Per-job stateless service; retrieval keyed by the parent session
        ai = AuditService(audit_session_id, source_session_id=parent_id)
        audit_results = await ai.run_direct_audit(
            pdf_values,
            batch_size=batch_size,
            cancel_check=check_cancel,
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

        # Batch progress was written through separate row-locked sessions —
        # re-read before the final merge so it builds on those keys.
        db.refresh(audit_session)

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
