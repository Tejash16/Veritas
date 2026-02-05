"""Salvage-path tests for generate_structured — no network.

When response.parsed is None (truncation or schema violation) the raw text is
repaired and validated item by item, so a page keeps its complete values
instead of yielding zero.
"""

import pytest

# One complete item, second item truncated mid-key.
TRUNCATED_PAGE = (
    '{"extracted_values": ['
    '{"id": "value_1_001", "value": "42", "business_context": {"semantic_meaning": "revenue"}}, '
    '{"id": "value_1_002", "value": "17", "busin'
)

# Valid JSON, but the second item is missing the required "value" field.
MIXED_PAGE = (
    '{"extracted_values": ['
    '{"id": "value_1_001", "value": "42", "business_context": {}}, '
    '{"id": "value_1_002"}]}'
)


def test_repair_json_passthrough_on_valid_json():
    from app.services.ai.client import _repair_json

    assert _repair_json('{"extracted_values": []}') == {"extracted_values": []}


def test_repair_json_truncated_keeps_complete_items():
    from app.services.ai.client import _repair_json

    data = _repair_json(TRUNCATED_PAGE)
    assert data is not None
    assert len(data["extracted_values"]) == 1
    assert data["extracted_values"][0]["id"] == "value_1_001"


def test_repair_json_garbage_returns_none():
    from app.services.ai.client import _repair_json

    assert _repair_json("not json at all") is None
    assert _repair_json("") is None
    assert _repair_json('{"extracted_values": [') is None


def test_salvage_items_drops_invalid_keeps_valid():
    from app.services.ai.client import _salvage_items
    from app.services.ai.schemas import PageExtraction

    import json

    salvaged = _salvage_items(json.loads(MIXED_PAGE), PageExtraction, "extracted_values", "t")
    assert salvaged is not None
    assert len(salvaged.extracted_values) == 1
    assert salvaged.extracted_values[0].id == "value_1_001"


def test_salvage_items_none_when_nothing_survives():
    from app.services.ai.client import _salvage_items
    from app.services.ai.schemas import PageExtraction

    assert _salvage_items({"extracted_values": [{"id": "x"}]}, PageExtraction, "extracted_values", "t") is None
    assert _salvage_items(None, PageExtraction, "extracted_values", "t") is None


class FakeCandidate:
    def __init__(self, finish_reason):
        self.finish_reason = finish_reason


class FakeResponse:
    def __init__(self, parsed=None, finish_reason="STOP", text=""):
        self.parsed = parsed
        self.candidates = [FakeCandidate(finish_reason)]
        self.text = text


def _stub_generate(monkeypatch, responses):
    """Replace _generate_once with a scripted sequence; returns the call log."""
    from app.services.ai import client as client_mod

    calls = []

    def fake(model, contents, config):
        calls.append(model)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(client_mod, "_generate_once", fake)
    return calls


def test_max_tokens_salvages_after_one_call(monkeypatch):
    """Truncation at temperature 0 reproduces identically — no second call."""
    from app.services.ai.client import generate_structured
    from app.services.ai.schemas import PageExtraction

    calls = _stub_generate(
        monkeypatch,
        [FakeResponse(finish_reason="MAX_TOKENS", text=TRUNCATED_PAGE)],
    )
    result = generate_structured(
        "gemini-test", ["prompt"], PageExtraction,
        context="t", salvage_list_field="extracted_values",
    )
    assert len(calls) == 1
    assert len(result.extracted_values) == 1


def test_schema_violation_retries_then_salvages(monkeypatch):
    from app.services.ai.client import generate_structured
    from app.services.ai.schemas import PageExtraction

    calls = _stub_generate(
        monkeypatch,
        [FakeResponse(finish_reason="STOP", text=MIXED_PAGE)],
    )
    result = generate_structured(
        "gemini-test", ["prompt"], PageExtraction,
        context="t", salvage_list_field="extracted_values",
    )
    assert len(calls) == 2
    assert len(result.extracted_values) == 1


def test_parsed_response_returned_directly(monkeypatch):
    from app.services.ai.client import generate_structured
    from app.services.ai.schemas import PageExtraction

    page = PageExtraction(extracted_values=[])
    calls = _stub_generate(monkeypatch, [FakeResponse(parsed=page)])
    assert generate_structured("gemini-test", ["p"], PageExtraction, context="t") is page
    assert len(calls) == 1


def test_unsalvageable_raises(monkeypatch):
    from app.services.ai.client import generate_structured
    from app.services.ai.schemas import PageExtraction

    calls = _stub_generate(
        monkeypatch,
        [FakeResponse(finish_reason="STOP", text="garbage")],
    )
    with pytest.raises(RuntimeError):
        generate_structured(
            "gemini-test", ["p"], PageExtraction,
            context="t", salvage_list_field="extracted_values",
        )
    assert len(calls) == 2


def test_no_salvage_field_keeps_strict_behavior(monkeypatch):
    from app.services.ai.client import generate_structured
    from app.services.ai.schemas import PageExtraction

    _stub_generate(monkeypatch, [FakeResponse(finish_reason="STOP", text=MIXED_PAGE)])
    with pytest.raises(RuntimeError):
        generate_structured("gemini-test", ["p"], PageExtraction, context="t")
