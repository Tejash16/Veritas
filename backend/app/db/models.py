"""SQLAlchemy models for Veritas AI Auditor — Postgres-only unified schema.

The schema is owned by Alembic (alembic/versions/0001_baseline.py); these
models must stay in sync with it.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _new_uuid() -> str:
    return str(uuid.uuid4())


def uuid_or_none(value: str) -> str | None:
    """Normalize an externally-supplied id, or None if it is not a UUID.

    Binding a malformed string against a native uuid column raises at query
    time (a 500); callers must guard with this and 404/401 instead.
    """
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return None


def merge_result(session: "AuditSession", patch: dict) -> None:
    """One-level-deep merge into session.result.

    JSONB columns do not track in-place mutation — writes must reassign the
    attribute, which this helper guarantees.
    """
    base = dict(session.result or {})
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = {**base[key], **value}
        else:
            base[key] = value
    session.result = base


class User(Base):
    """Application user. The initial admin is seeded by app/scripts/seed_admin.py."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16))  # 'admin' | 'auditor'
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (CheckConstraint("role IN ('admin','auditor')", name="ck_users_role"),)


class RefreshToken(Base):
    """Opaque refresh token, stored as a sha256 hexdigest — never the raw token.

    Rotation: consuming a token sets revoked_at and issues a new row; a revoked
    or expired token is rejected. Logout / password change / deactivation revoke
    all of a user's outstanding tokens.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginAttempt(Base):
    """One row per login attempt (success or failure), for DB-backed rate limiting.

    username is recorded as attempted, even when no such user exists. Old rows
    are pruned opportunistically from the login endpoint.
    """

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str] = mapped_column(String(45))  # IPv6 max textual length
    success: Mapped[bool] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_login_attempts_username_created_at", "username", "created_at"),
        Index("ix_login_attempts_ip_created_at", "ip", "created_at"),
    )


class AuditSession(Base):
    """Unified session row for both upload/validation flows and direct audits.

    kind='validation': the upload + comprehensive-processing session.
        result = {documents: {pdf, excel[]}, totals, extraction, validation_data,
                  validated: {pdf_values, excel_values}, statistics, performance,
                  progress: {...}}
    kind='direct_audit': one audit run; parent_id links back to its
        validation session.
        result = {input: {pdf_values, excel_values}, metadata, audit_results,
                  progress: {...}}

    All result writes go through merge_result() — never mutate in place.
    """

    __tablename__ = "audit_sessions"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("audit_sessions.id", ondelete="CASCADE"),
        nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(16))  # 'validation' | 'direct_audit'
    status: Mapped[str] = mapped_column(String(16), default="uploaded", server_default="uploaded")
    progress: Mapped[int] = mapped_column(default=0, server_default="0")
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("kind IN ('validation','direct_audit')", name="ck_audit_sessions_kind"),
    )


class Job(Base):
    """One background job, claimed by a worker via FOR UPDATE SKIP LOCKED.

    type: 'process_comprehensive' | 'direct_audit'
    status: 'queued' | 'running' | 'succeeded' | 'failed'
    session_id: the audit_sessions row the handler operates on (the validation
        session for process_comprehensive, the direct_audit session for
        direct_audit). All handler inputs live on that row, so payload stays {}.
    attempts increments on claim; the reaper requeues running jobs with a stale
    heartbeat while attempts < max_attempts, else fails them (and the session).
    """

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_uuid)
    session_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("audit_sessions.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(16), default="queued", server_default="queued")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(default=2, server_default="2")
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (Index("ix_jobs_status_run_after", "status", "run_after"),)


class Embedding(Base):
    """One embedded Excel cell context, keyed by its validation session.

    embedding is stored L2-normalized (gemini-embedding-001 truncated to 768
    dims is NOT unit-norm — services/ai/embeddings.py re-normalizes before
    insert), so cosine distance ranks identically to inner product.
    meta holds the full CellContext dict (value, cell_address, full_context,
    table_title, sheet_name, data_type, ...) used to rebuild audit contexts.
    """

    __tablename__ = "embeddings"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("audit_sessions.id", ondelete="CASCADE"), index=True
    )
    sheet: Mapped[str | None] = mapped_column(String(255), nullable=True)
    chunk_text: Mapped[str] = mapped_column(Text)
    # Attribute must not be `metadata` (reserved by DeclarativeBase); the
    # column name in Postgres stays "metadata".
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, server_default=text("'{}'::jsonb"))
    embedding: Mapped[list[float]] = mapped_column(Vector(768))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    """Uploaded file metadata. stored_path is relative to settings.UPLOAD_DIR."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_new_uuid)
    session_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("audit_sessions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(8))  # 'pdf' | 'excel'
    original_filename: Mapped[str] = mapped_column(String(512))
    stored_path: Mapped[str] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (CheckConstraint("kind IN ('pdf','excel')", name="ck_documents_kind"),)
