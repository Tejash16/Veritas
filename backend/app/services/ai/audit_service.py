"""Stateless per-job AI orchestration — replaces the EnhancedGeminiService singleton.

An AuditService instance holds only ids; no model handles, no loaded index,
no cached contexts. All retrieval goes through the per-session pgvector store
(services/ai/embeddings.py), so concurrent jobs cannot clobber each other and
the worker needs no cross-job locking.

session_id:        the audit_sessions row this job writes progress/results to.
source_session_id: the validation session whose embeddings are queried
                   (direct_audit jobs pass their parent_id; processing jobs
                   write embeddings under their own session_id).
"""

import asyncio
import json
import math
from datetime import datetime, timezone
from typing import Any, Dict, List

import structlog

from app.core.config import get_settings
from app.services.ai import embeddings as emb
from app.services.ai.client import generate_structured
from app.services.ai.schemas import AuditBatchResponse
from app.services.audit.excel_analysis import ExcelAuditSystem
from app.services.audit.fuzzy_matching import FuzzyMatchService
from app.services.audit.pdf_analysis import PdfAnalysisService

logger = structlog.get_logger()


class AuditService:
    def __init__(self, session_id: str, source_session_id: str | None = None):
        self.session_id = session_id
        self.source_session_id = source_session_id or session_id

    # ------------------------------------------------------------------
    # PDF extraction
    # ------------------------------------------------------------------

    async def extract_pdf(self, pdf_path: str, db_session=None) -> Dict[str, Any]:
        """Comprehensive PDF extraction with per-page progress updates."""
        logger.info(f"Starting PDF extraction: {pdf_path}")

        pdf_service = PdfAnalysisService()
        try:
            return await pdf_service.extract_comprehensive_pdf_data(
                pdf_path,
                db_session=db_session,
                session_id=self.session_id,
            )
        finally:
            # PdfAnalysisService creates a ThreadPoolExecutor per instance —
            # shut it down here so the long-lived worker never leaks threads.
            pdf_service.executor.shutdown(wait=True)

    # ------------------------------------------------------------------
    # Excel analysis → per-session pgvector embeddings
    # ------------------------------------------------------------------

    async def analyze_excel(self, excel_path: str) -> Dict[str, Any]:
        """Parse an Excel workbook, embed every cell context, store in pgvector.

        Any parse or embedding failure propagates — the worker fails the job
        (no partial/poisoned retrieval state is ever left behind).
        """
        logger.info(f"Starting Excel analysis: {excel_path}")

        progress = self._excel_progress_writer()

        # CPU-bound workbook parse + table detection — off the event loop
        analysis = await asyncio.to_thread(
            ExcelAuditSystem().analyse_excel_comprehensive, excel_path, progress
        )
        contexts = analysis.contexts

        if contexts:
            texts = [emb.chunk_text_for(c) for c in contexts]
            total = len(texts)
            progress("creating_embeddings", 0, total, f"Creating embeddings (0/{total} cells)...")

            def embed_progress(done: int, total_texts: int) -> None:
                progress(
                    "creating_embeddings", done, total_texts,
                    f"Creating embeddings ({done}/{total_texts} cells)...",
                )

            vectors = await asyncio.to_thread(
                emb.embed_texts, texts, "RETRIEVAL_DOCUMENT", embed_progress
            )
            stored = await asyncio.to_thread(
                emb.store_embeddings, self.session_id, contexts, vectors
            )
            progress("creating_embeddings", total, total, f"Stored {stored} embeddings")

        logger.info(f"Excel analysis completed: {analysis.count} potential sources identified")
        return {
            "workbook_summary": {
                "total_sheets_processed": "",
                "total_potential_sources": "",
                "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
            },
            "potential_sources": analysis.count,
            "sheet_analyses": "",
        }

    def _excel_progress_writer(self):
        """Progress callback(phase, current, total, message) — runs in worker
        threads, so it opens its own short-lived DB session per write."""
        session_id = self.session_id

        def progress_callback(phase: str, current: int, total: int, message: str) -> None:
            try:
                from app.db.models import AuditSession, merge_result
                from app.db.session import SessionLocal
                db = SessionLocal()
                try:
                    session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
                    if session:
                        merge_result(session, {"progress": {
                            "excel_embeddings_created": current,
                            "total_excel_cells": total,
                            "message": message,
                        }})
                        db.commit()
                finally:
                    db.close()
            except Exception as e:
                logger.error(f"Failed to update Excel progress: {e}")

        return progress_callback

    # ------------------------------------------------------------------
    # Direct audit
    # ------------------------------------------------------------------

    async def run_direct_audit(
        self,
        pdf_values: List[Dict],
        batch_size: int = 10,
        db_session=None,
    ) -> Dict[str, Any]:
        """Validate PDF values against the source session's pgvector store."""
        logger.info(f"Processing {len(pdf_values)} PDF values against session {self.source_session_id}")

        source_count = await asyncio.to_thread(emb.count_embeddings, self.source_session_id)
        if source_count == 0:
            raise RuntimeError(
                "No source embeddings found for this session — re-run document processing"
            )

        fuzzy_contexts = await asyncio.to_thread(emb.load_fuzzy_contexts, self.source_session_id)
        fuzzy_service = FuzzyMatchService(fuzzy_contexts)

        all_results = []
        total_batches = math.ceil(len(pdf_values) / batch_size)

        for batch_num in range(total_batches):
            start_idx = batch_num * batch_size
            end_idx = min((batch_num + 1) * batch_size, len(pdf_values))
            batch = pdf_values[start_idx:end_idx]

            logger.info(f"Processing batch {batch_num + 1}/{total_batches} ({len(batch)} values)")

            if db_session is not None:
                await self._write_audit_progress(db_session, batch_num + 1, total_batches)

            batch_results = await self._process_audit_batch(
                fuzzy_service, batch, batch_num + 1, total_batches
            )
            all_results.extend(batch_results)

            await asyncio.sleep(0.1)  # rate limiting

        return {
            "summary": self._calculate_audit_summary(all_results),
            "detailed_results": all_results,
            "total_processed": len(pdf_values),
        }

    async def _write_audit_progress(self, db_session, current_batch: int, total_batches: int) -> None:
        try:
            from app.db.models import AuditSession, merge_result
            session_id = self.session_id

            def update_progress():
                audit_session = db_session.query(AuditSession).filter(
                    AuditSession.id == session_id
                ).first()
                if audit_session:
                    audit_session.progress = current_batch
                    merge_result(audit_session, {"progress": {
                        "current_batch": current_batch,
                        "message": f"Processing batch {current_batch} of {total_batches}",
                    }})
                    db_session.commit()

            await asyncio.to_thread(update_progress)
        except Exception as e:
            logger.error(f"Failed to update progress in database: {e}")

    async def _process_audit_batch(
        self,
        fuzzy_service: FuzzyMatchService,
        pdf_batch: List[Dict],
        batch_num: int,
        total_batches: int,
    ) -> List[Dict]:
        """Fuzzy + vector retrieval, then one structured Gemini validation call."""

        # CPU-bound scan over the candidate corpus — off the event loop
        fuzzy_results = await asyncio.to_thread(fuzzy_service.fuzzy_match_batch, pdf_batch)
        logger.info(f"Fuzzy matching: {fuzzy_service.get_matching_summary(fuzzy_results)}")

        # One embed call for the whole batch's query texts
        query_texts = [self._build_query_text(v) for v in pdf_batch]
        query_vectors = await asyncio.to_thread(emb.embed_texts, query_texts, "RETRIEVAL_QUERY")
        vector_matches_per_value = await asyncio.to_thread(
            emb.top_k_contexts, self.source_session_id, query_vectors, 5
        )

        enhanced_batch = []
        for i, pdf_value in enumerate(pdf_batch):
            fuzzy_matches = []
            if i < len(fuzzy_results) and fuzzy_results[i]:
                fuzzy_matches = fuzzy_results[i].get("fuzzy_matches", [])

            business_context = pdf_value.get("business_context", {})
            enhanced_batch.append({
                "id": pdf_value.get("id"),
                "value": pdf_value.get("value"),
                "context": business_context.get("semantic_meaning", ""),
                "business_category": business_context.get("business_category", ""),
                "data_type": pdf_value.get("data_type"),
                "fuzzy_matches": fuzzy_matches,
                "vector_matches": vector_matches_per_value[i],
            })

        # The response shape is enforced by response_schema (AuditBatchResponse);
        # the prompt carries only the audit rules.
        prompt = f"""
    You are auditing presentation values against Excel source data using FUZZY matches and VECTOR database matches.

    BATCH {batch_num}/{total_batches} PDF VALUES TO VALIDATE:
    {json.dumps(enhanced_batch, indent=1)}

    For EACH PDF value (process them in order):
    1. FIRST check FUZZY matches (exact, numeric, similar values)
    2. THEN check VECTOR matches (semantic/contextual similarity)
    3. If no direct match, check if it's a derived metric (growth rate, percentage, ratio)
    4. For derived metrics, attempt calculation using relevant Excel data
    5. Assign appropriate validation status
    6. The pdf context and excel context matching takes priority while matching, if these contexts are not related even if there is a direct match in values, mark it as unverifiable

    PRIORITIZATION:
    - Use fuzzy matches first when confidence > 0.9
    - Fall back to vector matches when fuzzy matches are weak
    - Consider both match types in your reasoning

    For each result:
    - excel_match.source_cell is "SheetName!B5"; Excel_Cell_used_for_match is the cell
      reference (comma-joined like "B5,O10" when more than one cell was used);
      Source_Sheet is the sheet name.
    - audit_reasoning must explain which match type was used and show calculation
      steps when applicable.

    When comparing values:
    - Round Excel floats to nearest 2 decimal places.
    - Convert decimals to percentages if context mentions "%".
    - Treat values within ±3% difference as equivalent matches.
    - Use Excel context (row/column headers, table titles) to determine if a PDF label corresponds to that Excel value.

    Validation Status Guide:
    - matched: Exact or equivalent value found, match_confidence greater than 0.90. Calculated values also have validation status as matched. PDF or Excel match also fall under this category.
    - mismatched: Different values but related context
    - unverifiable: Cannot verify relationship. Also when the value is only present in pdf

    IMPORTANT RULES:
    1. Return EXACTLY {len(pdf_batch)} results, one for each PDF value IN ORDER
    2. For calculated values, set the validation_status as matched and show the calculation in audit_reasoning
"""

        parsed = await asyncio.to_thread(
            generate_structured,
            get_settings().GEMINI_MODEL,
            [prompt],
            AuditBatchResponse,
            context=f"audit_batch_{batch_num}",
            # Truncated batches salvage their complete items; the padding
            # loop below back-fills the rest as unverifiable.
            salvage_list_field="batch_results",
        )
        batch_results = parsed.model_dump()["batch_results"]

        # sheet_name alias the frontend reads with optional chaining
        for result in batch_results:
            match = result.get("excel_match")
            if match and match.get("Source_Sheet"):
                match["sheet_name"] = match["Source_Sheet"]

        # The schema cannot enforce cardinality — pad short responses so every
        # PDF value gets a result, in order.
        final_results = []
        for i, pdf_value in enumerate(pdf_batch):
            if i < len(batch_results):
                final_results.append(batch_results[i])
            else:
                final_results.append({
                    "pdf_value_id": pdf_value.get("id"),
                    "pdf_value": pdf_value.get("value"),
                    "validation_status": "unverifiable",
                    "confidence": 0.0,
                })

        logger.info(f"Audit batch {batch_num}: processed {len(final_results)} PDF values")
        return final_results

    @staticmethod
    def _build_query_text(pdf_value: Dict) -> str:
        """Query text for vector retrieval — mirrors the stored chunk text style."""
        business_context = pdf_value.get("business_context", {})
        semantic = business_context.get("semantic_meaning", "No context")

        query_parts = []
        if business_context.get("business_category"):
            query_parts.append(str(business_context["business_category"]).lower().strip())
        if semantic and semantic != "No context":
            query_parts.append(str(semantic).lower().strip())
        query_parts.append(
            f"{str(pdf_value.get('value', '')).lower().strip()} "
            f"{str(pdf_value.get('data_type', '')).lower().strip()}"
        )
        return " ".join(filter(None, query_parts)).lower().strip()

    @staticmethod
    def _calculate_audit_summary(results: list) -> dict:
        """Simple summary statistics"""
        total = len(results)
        matched = sum(1 for r in results if r.get("validation_status") == "matched")
        mismatched = sum(1 for r in results if r.get("validation_status") == "mismatched")
        unverifiable = total - matched - mismatched
        return {
            "total": total,
            "matched": matched,
            "mismatched": mismatched,
            "unverifiable": unverifiable,
        }
