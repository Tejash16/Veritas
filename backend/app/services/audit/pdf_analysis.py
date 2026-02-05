import asyncio
import concurrent.futures
import io
import threading
from typing import Any, Dict, List, Tuple

import fitz  # PyMuPDF
import structlog
from PIL import Image

from app.core.config import get_settings
from app.services.ai.client import generate_structured
from app.services.ai.schemas import PageExtraction

logger = structlog.get_logger()

# Sequential re-try passes over pages that failed the parallel run. One is
# enough: each attempt already spans minutes of tenacity backoff internally.
PAGE_RETRY_PASSES = 1


class PdfAnalysisService:
    """Per-page PDF value extraction via Gemini structured output.

    Instantiated fresh per job; the caller owns executor shutdown (see
    AuditService.extract_pdf's finally block).
    """

    def __init__(self):
        self.semaphore = asyncio.Semaphore(4)
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    async def extract_comprehensive_pdf_data(
        self,
        pdf_path: str,
        db_session=None,
        session_id: str = None
    ) -> Dict[str, Any]:
        """
        Comprehensive PDF extraction using Gemini with bounding boxes.
        Updates processing status in database if db_session and session_id are provided.
        """
        logger.info(f"Starting comprehensive PDF extraction: {pdf_path}")

        try:
            doc = fitz.open(pdf_path)
            total_pages = len(doc)
            page_analyses = []

            # Thread lock for safe list operations
            page_analyses_lock = threading.Lock()

            # Update total pages if db session provided
            if db_session and session_id:
                from app.db.models import AuditSession, merge_result
                session = db_session.query(AuditSession).filter(
                    AuditSession.id == session_id
                ).first()
                if session:
                    session.progress = 0
                    merge_result(session, {"progress": {
                        "total_pages": total_pages,
                        "pages_completed": 0,
                        "message": f"Extracting PDF data (0/{total_pages} pages)",
                    }})
                    db_session.commit()
                    logger.info(f"✓ Initial status committed: {total_pages} pages to process")

            # Process pages with immediate progress updates. Failures propagate —
            # gather collects them and the retry pass below gets a second shot.
            async def process_page_with_progress(page, page_num):
                """Process a single page and update database immediately"""
                page_data = await self._extract_page_with_coordinates(page, page_num)

                # Use lock to safely modify shared list and database
                with page_analyses_lock:
                    page_analyses.append(page_data)

                    if db_session and session_id:
                        from app.db.models import AuditSession, merge_result
                        session = db_session.query(AuditSession).filter(
                            AuditSession.id == session_id
                        ).first()
                        if session:
                            # pages_completed is monotonically increasing
                            total_values = sum(len(p.get('extracted_values', [])) for p in page_analyses)
                            session.progress = len(page_analyses)
                            merge_result(session, {"progress": {
                                "pages_completed": len(page_analyses),
                                "pdf_values_extracted": total_values,
                                "message": f"Extracting PDF data ({len(page_analyses)}/{total_pages} pages, {total_values} values found)",
                            }})
                            db_session.commit()
                            logger.info(f"✓ Progress committed: {len(page_analyses)}/{total_pages} pages, {total_values} values")

                return page_data

            # Create tasks for parallel processing with immediate updates
            tasks = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                tasks.append(process_page_with_progress(page, page_num + 1))

            # Execute all pages in parallel
            page_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Sequential bounded retry for failed pages — each attempt already
            # carries a full minute-spanning tenacity budget of its own.
            failed = [
                (i + 1, r) for i, r in enumerate(page_results)
                if isinstance(r, BaseException)
            ]
            for _ in range(PAGE_RETRY_PASSES):
                if not failed:
                    break
                still_failed = []
                for page_num, exc in failed:
                    logger.warning(f"Retrying page {page_num} after failure: {exc}")
                    try:
                        await process_page_with_progress(doc[page_num - 1], page_num)
                    except Exception as e:
                        still_failed.append((page_num, e))
                failed = still_failed

            doc.close()

            # Silent partial results are how values go missing unnoticed —
            # if any page is still failing, fail the job loudly instead.
            if failed:
                failed_nums = sorted(n for n, _ in failed)
                raise RuntimeError(
                    f"PDF extraction failed for {len(failed)} of {total_pages} pages "
                    f"(pages {failed_nums}): {failed[0][1]}"
                )

            # Synthesize complete document analysis
            comprehensive_data = self._synthesize_document_analysis(page_analyses, total_pages)

            # Final status update
            if db_session and session_id:
                from app.db.models import AuditSession, merge_result
                session = db_session.query(AuditSession).filter(
                    AuditSession.id == session_id
                ).first()
                if session:
                    total_values = len(comprehensive_data.get('all_extracted_values', []))
                    session.progress = total_pages
                    merge_result(session, {"progress": {
                        "pages_completed": total_pages,  # All pages processed
                        "pdf_values_extracted": total_values,
                        "message": f"PDF extraction complete ({total_pages} pages, {total_values} values)",
                    }})
                    db_session.commit()
                    logger.info(f"✓ Final status committed: {total_values} values extracted")

            logger.info(f"PDF extraction completed: {len(comprehensive_data.get('all_extracted_values', []))} values found")
            return comprehensive_data

        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise

    async def _extract_page_with_coordinates(self, page, page_num: int) -> Dict[str, Any]:
        """
        Extract page data with precise coordinate mapping via structured output.
        """
        try:
            # Move CPU-bound image operations to executor
            loop = asyncio.get_event_loop()
            image = await loop.run_in_executor(
                self.executor,
                self._process_page_image,
                page
            )

            # The response shape is enforced by response_schema (PageExtraction);
            # the prompt only carries the semantic extraction rules.
            prompt = f"""
            Analyze this presentation slide (page {page_num}) and extract ONLY meaningful business-related numerical data.
            Focus strictly on quantitative or financial metrics that convey insight — such as revenues, profits, growth %, market share, and performance indicators.

            ❌ HARD DO NOT EXTRACT:
            - Section numbers, slide numbers, or page numbers (e.g., "1", "2", "Page 3")
            - Bullet or list numbers
            - Decorative numbers or formatting numbers (asterisks, superscripts, footnotes)
            - Standalone fiscal years or quarters (e.g., "FY26", "Q1 FY26") unless directly tied to a numeric metric (e.g., "Revenue grew 40% in FY26")
            - Any number that exists purely as a reference, label, or metadata

            ✅ ONLY EXTRACT:
            - Financial, market, or operational metrics with clear business meaning (check around the number for complete context)
            - Percentages, ratios, and growth figures
            - Quantitative data directly tied to tables, charts, or performance indicators
            - Dates or periods only if they are attached to a numeric metric (e.g., "Revenue in Q1 FY26: $10M")

            For each number, provide:
            - id following the pattern "value_{page_num}_001", "value_{page_num}_002", ...
            - Exact value as displayed (value) and a cleaned numeric format (normalized_value)
            - If value is like 20%, normalize to 0.20; do not include the % sign in value or normalized_value
            - data_type classification: currency|percentage|count|ratio|date|metric
            - Detailed business context: include the page heading present on the slide
              (example: "Plan Achievement for the period - Proprietary") in semantic_meaning
            - coordinates.bounding_box as [x1, y1, x2, y2] normalized to the 0-1 scale
            - Only include data points that provide measurable business insight

            If the only number on a page appears isolated (e.g., "1" or "2" in a corner or footer)
            with context related to page number or slide number, ignore it and return an empty
            extracted_values list.
            """
            async with self.semaphore:
                parsed = await loop.run_in_executor(
                    self.executor,
                    lambda: generate_structured(
                        get_settings().GEMINI_MODEL,
                        [prompt, image],
                        PageExtraction,
                        context=f"page_{page_num}",
                        salvage_list_field="extracted_values",
                    ),
                )

            # page_number / page_dimensions are facts we already know — inject
            # them in code instead of trusting the model with them.
            result = parsed.model_dump()
            result["page_number"] = page_num
            result["page_dimensions"] = {"width": image.width, "height": image.height}

            result = self._validate_and_enhance_coordinates(result, image.size)

            logger.info(f"Page {page_num}: Extracted {len(result.get('extracted_values', []))} values")
            return result

        except Exception as e:
            # Propagate — a swallowed page silently loses its values. The
            # caller retries the page and fails the job if it stays broken.
            logger.error(f"Page {page_num} extraction failed: {e}")
            raise

    def _validate_and_enhance_coordinates(self, result: Dict, image_size: Tuple[int, int]) -> Dict:
        """Clamp bounding boxes into range and derive center points."""
        for value in result.get('extracted_values', []):
            coordinates = value.get('coordinates')
            if not coordinates or not coordinates.get('bounding_box'):
                continue
            bbox = coordinates['bounding_box']

            # Ensure coordinates are valid
            if len(bbox) == 4:
                x1, y1, x2, y2 = bbox
                x1 = max(0, min(1, float(x1)))
                y1 = max(0, min(1, float(y1)))
                x2 = max(0, min(1, float(x2)))
                y2 = max(0, min(1, float(y2)))

                # Ensure logical ordering
                if x1 > x2:
                    x1, x2 = x2, x1
                if y1 > y2:
                    y1, y2 = y2, y1

                # Ensure minimum size
                if x2 - x1 < 0.01:
                    x2 = min(1, x1 + 0.01)
                if y2 - y1 < 0.01:
                    y2 = min(1, y1 + 0.01)

                coordinates['bounding_box'] = [x1, y1, x2, y2]
                coordinates['center_point'] = [(x1 + x2) / 2, (y1 + y2) / 2]
            else:
                # Set default coordinates if invalid
                coordinates['bounding_box'] = [0.1, 0.1, 0.2, 0.2]
                coordinates['center_point'] = [0.15, 0.15]

        return result

    def _synthesize_document_analysis(self, page_analyses: List[Dict], total_pages: int) -> Dict[str, Any]:
        """Combine per-page extractions into the document-level result shape."""
        all_values = []
        for page in page_analyses:
            page_values = page.get('extracted_values', [])
            for value in page_values:
                value['page_number'] = page.get('page_number', 0)
                all_values.append(value)

        synthesis = {
            "document_summary": {
                "total_pages": total_pages,
                "pages_analyzed": len(page_analyses),
                "document_type": "financial_presentation"
            },
            "all_extracted_values": all_values,
            "extraction_quality_metrics": {
                "total_values_extracted": len(all_values),
                "overall_confidence": 0.8
            }
        }
        logger.info(
            "pdf_extraction_summary",
            pages_ok=len(page_analyses),
            total_pages=total_pages,
            total_values=len(all_values),
        )
        return synthesis

    def _process_page_image(self, page) -> Image.Image:
        """CPU-bound image processing operations"""
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat)
        img_data = pix.tobytes("png")
        return Image.open(io.BytesIO(img_data))
