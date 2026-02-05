"""Phase 5 response-schema contract tests.

Guards the field names the frontend reads (Preview.jsx, DiscrepancyList.jsx)
against accidental renames in services/ai/schemas.py.
"""

import pytest
from pydantic import ValidationError


def test_page_extraction_roundtrip():
    from app.services.ai.schemas import PageExtraction

    payload = {
        "extracted_values": [{
            "id": "value_1_001",
            "value": "2759",
            "normalized_value": "2759",
            "data_type": "currency",
            "business_context": {
                "semantic_meaning": "FY26 revenue",
                "business_category": "revenue",
                "presentation_priority": "primary",
                "calculation_type": "absolute",
            },
            "coordinates": {"bounding_box": [0.1, 0.2, 0.3, 0.4]},
            "confidence": 0.9,
        }]
    }
    parsed = PageExtraction.model_validate(payload)
    dumped = parsed.model_dump()
    value = dumped["extracted_values"][0]
    assert value["business_context"]["business_category"] == "revenue"
    assert value["coordinates"]["bounding_box"] == [0.1, 0.2, 0.3, 0.4]


def test_page_extraction_coordinates_optional():
    from app.services.ai.schemas import PageExtraction

    parsed = PageExtraction.model_validate({
        "extracted_values": [{
            "id": "value_1_001",
            "value": "42",
            "business_context": {"semantic_meaning": "x"},
        }]
    })
    assert parsed.extracted_values[0].coordinates is None


def test_page_extraction_empty_page():
    from app.services.ai.schemas import PageExtraction

    assert PageExtraction.model_validate({}).extracted_values == []


def test_business_category_unknown_becomes_none():
    """Salvage tolerance: an invented label must not kill the whole item."""
    from app.services.ai.schemas import BusinessContext

    assert BusinessContext.model_validate({"business_category": "profitability"}).business_category is None
    assert BusinessContext.model_validate({"presentation_priority": "critical"}).presentation_priority is None
    assert BusinessContext.model_validate({"business_category": 42}).business_category is None


def test_business_category_normalizes_case_and_whitespace():
    from app.services.ai.schemas import BusinessContext

    assert BusinessContext.model_validate({"business_category": " Revenue "}).business_category == "revenue"
    assert BusinessContext.model_validate({"presentation_priority": "PRIMARY"}).presentation_priority == "primary"


def test_missing_business_context_fills_empty():
    from app.services.ai.schemas import PageExtraction

    parsed = PageExtraction.model_validate({
        "extracted_values": [{"id": "value_1_001", "value": "42"}]
    })
    assert parsed.extracted_values[0].business_context.semantic_meaning == ""
    assert parsed.extracted_values[0].business_context.business_category is None


def test_extracted_value_still_requires_id_and_value():
    """id is the audit join key — items without id/value must keep failing."""
    from app.services.ai.schemas import ExtractedValue

    with pytest.raises(ValidationError):
        ExtractedValue.model_validate({"id": "value_1_001"})
    with pytest.raises(ValidationError):
        ExtractedValue.model_validate({"value": "42"})


def test_audit_batch_roundtrip():
    from app.services.ai.schemas import AuditBatchResponse

    payload = {
        "batch_results": [{
            "pdf_value_id": "value_1_001",
            "pdf_value": "2759",
            "pdf_context": "FY26 revenue",
            "validation_status": "matched",
            "excel_match": {
                "source_cell": "P&L!B5",
                "Excel_Cell_used_for_match": "B5",
                "Source_Sheet": "P&L",
                "excel_value": "2759",
                "match_confidence": 0.95,
                "calculation_basis": "direct_match",
                "match_source": "fuzzy",
            },
            "confidence": 0.95,
            "audit_reasoning": "exact match",
        }]
    }
    dumped = AuditBatchResponse.model_validate(payload).model_dump()
    result = dumped["batch_results"][0]
    # Frontend contract: these exact key names
    assert result["validation_status"] == "matched"
    assert result["excel_match"]["Excel_Cell_used_for_match"] == "B5"
    assert result["excel_match"]["Source_Sheet"] == "P&L"


def test_audit_batch_rejects_unknown_status():
    from app.services.ai.schemas import AuditBatchResponse

    with pytest.raises(ValidationError):
        AuditBatchResponse.model_validate({
            "batch_results": [{
                "pdf_value_id": "x",
                "validation_status": "kinda_matched",
            }]
        })


def test_audit_result_excel_match_optional():
    from app.services.ai.schemas import AuditBatchResponse

    parsed = AuditBatchResponse.model_validate({
        "batch_results": [{
            "pdf_value_id": "x",
            "validation_status": "unverifiable",
        }]
    })
    assert parsed.batch_results[0].excel_match is None
