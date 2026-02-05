"""Page-failure policy tests for PdfAnalysisService — no network.

A page that fails the parallel pass gets one sequential retry; any page still
failing fails the whole extraction (silent partial results are how values go
missing unnoticed). generate_structured is monkeypatched at the module seam.
"""

import asyncio
import threading

import pytest


def _api_error(code: int):
    from google.genai import errors

    return errors.APIError(code, {"error": {"message": f"http {code}", "status": str(code)}})


def _page_result(page_num: int):
    from app.services.ai.schemas import PageExtraction

    return PageExtraction.model_validate({
        "extracted_values": [{
            "id": f"value_{page_num}_001",
            "value": str(40 + page_num),
            "business_context": {"semantic_meaning": "revenue"},
        }]
    })


def _make_pdf(tmp_path, pages: int) -> str:
    import fitz

    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"page {i + 1}: revenue {40 + i}")
    path = tmp_path / "test.pdf"
    doc.save(str(path))
    doc.close()
    return str(path)


def _stub_extraction(monkeypatch, behaviors: dict):
    """behaviors: context -> list of exceptions/results, consumed per call.
    The last entry repeats once the list is exhausted."""
    from app.services.audit import pdf_analysis as pdf_mod

    lock = threading.Lock()
    consumed: dict = {}

    def fake(model, contents, schema, context="", salvage_list_field=None):
        with lock:
            queue = consumed.setdefault(context, list(behaviors[context]))
            action = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(action, Exception):
            raise action
        return action

    monkeypatch.setattr(pdf_mod, "generate_structured", fake)


def _run(service, pdf_path):
    try:
        return asyncio.run(service.extract_comprehensive_pdf_data(pdf_path))
    finally:
        service.executor.shutdown(wait=True)


def test_transient_page_failure_recovers_on_retry_pass(tmp_path, monkeypatch):
    from app.services.audit.pdf_analysis import PdfAnalysisService

    pdf_path = _make_pdf(tmp_path, 1)
    _stub_extraction(monkeypatch, {"page_1": [_api_error(429), _page_result(1)]})

    result = _run(PdfAnalysisService(), pdf_path)

    assert result["document_summary"]["total_pages"] == 1
    assert result["document_summary"]["pages_analyzed"] == 1
    assert len(result["all_extracted_values"]) == 1


def test_permanent_page_failure_fails_extraction(tmp_path, monkeypatch):
    from app.services.audit.pdf_analysis import PdfAnalysisService

    pdf_path = _make_pdf(tmp_path, 1)
    _stub_extraction(monkeypatch, {"page_1": [_api_error(429)]})

    with pytest.raises(RuntimeError, match="1 of 1 pages"):
        _run(PdfAnalysisService(), pdf_path)


def test_one_bad_page_fails_whole_document(tmp_path, monkeypatch):
    from app.services.audit.pdf_analysis import PdfAnalysisService

    pdf_path = _make_pdf(tmp_path, 3)
    _stub_extraction(monkeypatch, {
        "page_1": [_page_result(1)],
        "page_2": [_api_error(429)],
        "page_3": [_page_result(3)],
    })

    with pytest.raises(RuntimeError, match="1 of 3 pages"):
        _run(PdfAnalysisService(), pdf_path)


def test_clean_run_reports_honest_page_counts(tmp_path, monkeypatch):
    from app.services.audit.pdf_analysis import PdfAnalysisService

    pdf_path = _make_pdf(tmp_path, 3)
    _stub_extraction(monkeypatch, {
        "page_1": [_page_result(1)],
        "page_2": [_page_result(2)],
        "page_3": [_page_result(3)],
    })

    result = _run(PdfAnalysisService(), pdf_path)

    assert result["document_summary"]["total_pages"] == 3
    assert result["document_summary"]["pages_analyzed"] == 3
    assert len(result["all_extracted_values"]) == 3
    pages = sorted(v["page_number"] for v in result["all_extracted_values"])
    assert pages == [1, 2, 3]
