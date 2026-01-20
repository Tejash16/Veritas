"""Per-session pgvector embeddings — Phase 5 replaces the FAISS files.

The vector extension is created in 0001_baseline. No ANN index: retrieval is a
per-session exact scan (matches the old FAISS IndexFlatIP behavior) bounded by
ix_embeddings_session_id. Vectors are stored L2-normalized, so cosine distance
(<=>) ranks identically to inner product.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "embeddings",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("audit_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sheet", sa.String(255), nullable=True),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_embeddings_session_id", "embeddings", ["session_id"])


def downgrade() -> None:
    op.drop_table("embeddings")
