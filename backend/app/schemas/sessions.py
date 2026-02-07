"""Session history response schemas.

History is one row per overall process: the validation session enriched with
a `phase` derived from itself and its latest direct_audit child. Audit runs
never appear as their own rows.
"""

from pydantic import BaseModel


class SessionSummary(BaseModel):
    session_id: str
    kind: str  # always 'validation' on the list — kept for API compat
    status: str
    progress: int
    parent_id: str | None
    created_at: str  # ISO 8601
    filenames: list[str]
    # Values the latest completed audit run flagged (total - matched);
    # None until an audit run has completed.
    findings_count: int | None
    # Whole-pipeline phase: uploaded | extracting | extraction_complete |
    # matching | completed | failed
    phase: str
    failed_phase: str | None  # 'extraction' | 'matching' | None
    latest_audit_id: str | None
    error: str | None
    # Slim live-progress fields for history bars and the processing page:
    # message, total_pages, pages_completed, pdf_values_extracted,
    # excel_embeddings_created, total_excel_cells, current_batch, total_batches
    progress_detail: dict


class SessionDetail(SessionSummary):
    pass
