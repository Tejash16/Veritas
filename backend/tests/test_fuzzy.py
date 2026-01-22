"""Phase 5 fuzzy-matching unit tests — pure CPU, no DB, no network."""

from fuzzywuzzy import fuzz


def _corpus():
    return [
        {"value": "2,759", "cell_address": "B5", "full_context": "revenue fy26 2759",
         "table_title": "Revenue", "sheet_name": "P&L", "data_type": "integer"},
        {"value": "0.42", "cell_address": "C9", "full_context": "growth rate 0.42",
         "table_title": "Growth", "sheet_name": "KPIs", "data_type": "percentage"},
        {"value": "Total operating expenses", "cell_address": "A12", "full_context": "totals",
         "table_title": "Costs", "sheet_name": "P&L", "data_type": "text"},
    ]


def _pdf_value(normalized_value, value=None):
    return {
        "id": "value_1_001",
        "value": value or normalized_value,
        "normalized_value": normalized_value,
        "data_type": "metric",
        "business_context": {"semantic_meaning": "test", "business_category": "revenue"},
    }


def _service(corpus=None, threshold=0.85):
    from app.services.audit.fuzzy_matching import FuzzyMatchService
    return FuzzyMatchService(corpus if corpus is not None else _corpus(),
                             similarity_threshold=threshold)


def test_exact_match_ignores_commas():
    results = _service().fuzzy_match_batch([_pdf_value("2759")])
    matches = results[0]["fuzzy_matches"]
    assert matches
    assert matches[0]["match_type"] == "exact_value"
    assert matches[0]["excel_location"] == "B5"


def test_numeric_match_within_one_percent():
    # 2759 vs 2780 → 0.76% difference: inside the 1% tolerance
    results = _service().fuzzy_match_batch([_pdf_value("2780")])
    types = [m["match_type"] for m in results[0]["fuzzy_matches"]]
    assert "numeric" in types


def test_numeric_match_rejects_beyond_one_percent():
    # 2759 vs 2900 → ~4.9%: matched under the old 5% tolerance, rejected at 1%
    results = _service().fuzzy_match_batch([_pdf_value("2900")])
    types = [m["match_type"] for m in results[0]["fuzzy_matches"]]
    assert "numeric" not in types


def test_fuzzy_string_match():
    results = _service().fuzzy_match_batch([_pdf_value("total operating expense")])
    matches = results[0]["fuzzy_matches"]
    assert any(m["match_type"] == "fuzzy_value" for m in matches)


def test_empty_corpus_returns_empty():
    assert _service(corpus=[]).fuzzy_match_batch([_pdf_value("2759")]) == []


def test_length_band_prefilter_is_lossless():
    """The prefilter may only skip pairs whose fuzz.ratio can never reach the
    threshold: 2*min(l1,l2) < threshold*(l1+l2) implies ratio < threshold."""
    threshold = 0.85
    pairs = [
        ("2759", "2759.00"),
        ("total operating expenses", "total operating expense"),
        ("abc", "abcdefghij"),
        ("revenue", "rev"),
        ("x" * 20, "x" * 17),
    ]
    for a, b in pairs:
        l1, l2 = len(a), len(b)
        skipped = 2 * min(l1, l2) < threshold * (l1 + l2)
        ratio = fuzz.ratio(a.lower(), b.lower()) / 100.0
        if skipped:
            assert ratio < threshold, f"prefilter would drop a passing pair: {a!r} vs {b!r}"


def test_top_five_matches_sorted_by_confidence():
    corpus = [
        {"value": "100", "cell_address": f"A{i}", "full_context": "c",
         "table_title": "t", "sheet_name": "s", "data_type": "integer"}
        for i in range(10)
    ]
    results = _service(corpus=corpus).fuzzy_match_batch([_pdf_value("100")])
    matches = results[0]["fuzzy_matches"]
    assert len(matches) == 5
    confidences = [m["confidence"] for m in matches]
    assert confidences == sorted(confidences, reverse=True)
