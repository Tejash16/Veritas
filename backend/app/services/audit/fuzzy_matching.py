"""Fuzzy value matching between PDF values and Excel cell contexts.

The corpus is injected at construction (loaded per audit job from the
per-session pgvector store, capped at embeddings.FUZZY_CANDIDATE_CAP).
All methods are synchronous — the O(pdf_values x excel_cells) scan is CPU
bound, so callers run whole batches via asyncio.to_thread.
"""

from typing import Any, Dict, List

import structlog
from fuzzywuzzy import fuzz

logger = structlog.get_logger()


class FuzzyMatchService:
    def __init__(self, excel_data: List[Dict], similarity_threshold: float = 0.85):
        self.similarity_threshold = similarity_threshold
        self.excel_data = [
            {
                'value': ctx.get('value', ''),
                'cell_address': ctx.get('cell_address', ''),
                'full_context': ctx.get('full_context', ''),
                'table_title': ctx.get('table_title', ''),
                'sheet_name': ctx.get('sheet_name', ''),
                'data_type': ctx.get('data_type', ''),
            }
            for ctx in excel_data
        ]
        logger.info(f"Fuzzy Match Service initialized with {len(self.excel_data)} Excel records")

    def fuzzy_match_batch(self, pdf_batch: List[Dict]) -> List[Dict]:
        """Perform fuzzy matching on a batch of PDF values (CPU-bound, sync)."""

        if not self.excel_data:
            logger.warning("No Excel data loaded for fuzzy matching")
            return []

        fuzzy_results = []

        for pdf_value in pdf_batch:
            pdf_val_str = str(pdf_value.get('normalized_value', ''))
            pdf_context = pdf_value.get('business_context', {}).get('semantic_meaning', '')
            pdf_category = pdf_value.get('business_context', {}).get('business_category', '')

            matches = self._find_fuzzy_matches(pdf_val_str)

            fuzzy_results.append({
                "id": pdf_value.get('id'),
                "value": pdf_value.get('value'),
                "context": pdf_context,
                "business_category": pdf_category,
                "data_type": pdf_value.get('data_type'),
                "fuzzy_matches": matches
            })

        return fuzzy_results

    def _find_fuzzy_matches(self, pdf_value: str) -> List[Dict]:
        """Find fuzzy matches for a single PDF value"""
        matches = []

        try:
            pdf_lower = str(pdf_value).lower()
            pdf_len = len(pdf_lower)

            for excel_item in self.excel_data:
                excel_val = str(excel_item.get('value', ''))

                # Skip empty values
                if not excel_val or not pdf_value:
                    continue

                # Try exact match first
                if self._is_exact_match(pdf_value, excel_val):
                    matches.append({
                        "excel_value": excel_val,
                        "excel_location": excel_item.get('cell_address'),
                        "excel_context": excel_item.get('full_context'),
                        "confidence": 0.95,
                        "match_type": "exact_value",
                        "business_context": excel_item.get('table_title'),
                        "matching_algorithm": "exact",
                        "sheet_name": excel_item.get('sheet_name')
                    })
                    continue

                # Try numeric matching for numerical values
                if self._is_numeric_match(pdf_value, excel_val):
                    matches.append({
                        "excel_value": excel_val,
                        "excel_location": excel_item.get('cell_address'),
                        "excel_context": excel_item.get('full_context'),
                        "confidence": 0.95,
                        "match_type": "numeric",
                        "business_context": excel_item.get('table_title'),
                        "matching_algorithm": "numeric",
                        "sheet_name": excel_item.get('sheet_name')
                    })
                    continue

                # Length-band prefilter before the expensive Levenshtein call.
                # fuzz.ratio = 2M/(l1+l2) with M <= min(l1,l2), so when
                # 2*min(l1,l2) < threshold*(l1+l2) the ratio can never reach
                # the threshold — skipping is mathematically lossless.
                excel_lower = excel_val.lower()
                excel_len = len(excel_lower)
                if 2 * min(pdf_len, excel_len) < self.similarity_threshold * (pdf_len + excel_len):
                    continue

                # Try fuzzy string matching
                similarity = fuzz.ratio(pdf_lower, excel_lower) / 100.0

                if similarity >= self.similarity_threshold:
                    matches.append({
                        "excel_value": excel_val,
                        "excel_location": excel_item.get('cell_address'),
                        "excel_context": excel_item.get('full_context'),
                        "confidence": similarity,
                        "match_type": "fuzzy_value",
                        "business_context": excel_item.get('table_title'),
                        "matching_algorithm": "fuzzy_string",
                        "sheet_name": excel_item.get('sheet_name')
                    })

            # Sort by confidence and return top 5 matches
            matches.sort(key=lambda x: x['confidence'], reverse=True)
            return matches[:5]

        except Exception as e:
            logger.error(f"Fuzzy matching error for value '{pdf_value}': {e}")
            return []

    def _is_exact_match(self, pdf_value: str, excel_value: str) -> bool:
        """Check for exact match with normalization"""
        try:
            pdf_clean = str(pdf_value).strip().lower()
            excel_clean = str(excel_value).strip().lower()

            # Remove common formatting differences
            pdf_clean = pdf_clean.replace(',', '').replace(' ', '')
            excel_clean = excel_clean.replace(',', '').replace(' ', '')

            return pdf_clean == excel_clean
        except Exception:
            return False

    def _is_numeric_match(self, pdf_value: str, excel_value: str) -> bool:
        """Check for numeric equivalence within 1% relative tolerance"""
        try:
            # Try to convert to numbers
            pdf_num = float(str(pdf_value).replace(',', '').replace('%', '').strip())
            excel_num = float(str(excel_value).replace(',', '').replace('%', '').strip())

            if pdf_num == 0 and excel_num == 0:
                return True
            elif pdf_num == 0 or excel_num == 0:
                return False

            difference = abs(pdf_num - excel_num) / max(abs(pdf_num), abs(excel_num))
            return difference <= 0.01  # 1% tolerance

        except (ValueError, TypeError):
            return False

    def get_matching_summary(self, fuzzy_results: List[Dict]) -> Dict[str, Any]:
        """Generate summary statistics for fuzzy matching"""
        total_values = len(fuzzy_results)
        values_with_matches = sum(1 for item in fuzzy_results if item.get('fuzzy_matches'))
        total_matches = sum(len(item.get('fuzzy_matches', [])) for item in fuzzy_results)

        return {
            "total_pdf_values": total_values,
            "values_with_fuzzy_matches": values_with_matches,
            "total_fuzzy_matches": total_matches,
            "match_rate": values_with_matches / total_values if total_values > 0 else 0
        }
