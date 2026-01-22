"""Session history response schemas."""

from pydantic import BaseModel


class SessionSummary(BaseModel):
    session_id: str
    kind: str  # 'validation' | 'direct_audit'
    status: str
    progress: int
    parent_id: str | None
    created_at: str  # ISO 8601
    filenames: list[str]
    # For direct_audit rows: values the audit flagged (total - matched).
    # None for validation rows and for audits that have not completed.
    findings_count: int | None


class SessionDetail(SessionSummary):
    error: str | None
