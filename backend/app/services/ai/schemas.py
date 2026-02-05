"""Pydantic response schemas for Gemini structured output (response_schema).

These replace the Phase 1 brace-parsing recovery code: the model is forced to
emit exactly these shapes, so downstream consumers keep the same dict layout
they always read (via .model_dump()).

Gemini's schema converter supports nested models, list[...], Literal and
Optional — no open dict fields are used (none are needed downstream).
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

# The models do double duty: pydantic exports them as the JSON schema *sent*
# to Gemini (where the Literals usefully constrain decoding) and validates the
# *response*. mode="before" validators loosen only the response side — they
# never appear in the exported schema — so a near-miss item can be salvaged
# instead of failing a whole page.

_CATEGORY_VALUES = {"revenue", "costs", "growth", "operational", "financial", "market"}
_PRIORITY_VALUES = {"primary", "secondary", "supporting"}


# --------------------------------------------------------------------------
# PDF page extraction (pdf_analysis.py)
# --------------------------------------------------------------------------

class BusinessContext(BaseModel):
    semantic_meaning: str = ""
    business_category: Optional[
        Literal["revenue", "costs", "growth", "operational", "financial", "market"]
    ] = None
    presentation_priority: Optional[Literal["primary", "secondary", "supporting"]] = None
    calculation_type: str = ""

    @field_validator("business_category", "presentation_priority", mode="before")
    @classmethod
    def _tolerate_unknown_labels(cls, v, info):
        if not isinstance(v, str):
            return None
        v = v.strip().lower()
        allowed = _CATEGORY_VALUES if info.field_name == "business_category" else _PRIORITY_VALUES
        return v if v in allowed else None


class Coordinates(BaseModel):
    bounding_box: list[float] = Field(
        description="[x1, y1, x2, y2] normalized to the 0-1 range"
    )


class ExtractedValue(BaseModel):
    id: str
    value: str
    normalized_value: str = ""
    data_type: str = ""
    business_context: BusinessContext
    coordinates: Optional[Coordinates] = None
    confidence: float = 0.0

    # id/value stay required — a value without them is useless (id is the
    # audit join key) and per-item salvage correctly drops it.
    @model_validator(mode="before")
    @classmethod
    def _default_business_context(cls, data):
        if isinstance(data, dict) and data.get("business_context") is None:
            data = {**data, "business_context": {}}
        return data


class PageExtraction(BaseModel):
    """Page with no business values → empty extracted_values list."""

    extracted_values: list[ExtractedValue] = []


# --------------------------------------------------------------------------
# Direct audit batch (audit_service.py)
# --------------------------------------------------------------------------

class ExcelMatch(BaseModel):
    source_cell: str = ""  # "SheetName!B5"
    Excel_Cell_used_for_match: str = Field(
        "", description="Cell reference, e.g. B5; multiple cells comma-joined: B5,O10"
    )
    Source_Sheet: str = ""
    excel_value: str = ""
    match_confidence: float = 0.0
    calculation_basis: Optional[Literal["direct_match", "calculated", "inferred"]] = None
    match_source: Optional[Literal["fuzzy", "vector", "both"]] = None


class AuditResult(BaseModel):
    pdf_value_id: str
    pdf_value: str = ""
    pdf_context: str = ""
    validation_status: Literal["matched", "mismatched", "unverifiable"]
    excel_match: Optional[ExcelMatch] = None
    confidence: float = 0.0
    audit_reasoning: str = ""


class AuditBatchResponse(BaseModel):
    batch_results: list[AuditResult]
