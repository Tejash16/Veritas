"""Per-session pgvector embedding store: embed, normalize, store, query.

Replaces the FAISS files (faiss_index.index + contexts.json). Everything here
is synchronous — callers run these functions via asyncio.to_thread; each
function that touches the database opens its own short-lived SessionLocal.

Failure policy: there are NO fallback vectors. Any embedding failure after
tenacity retries propagates to the worker, which fails the job and session.
"""

import json
import threading
import time

import numpy as np
import structlog
from google.genai import types
from sqlalchemy import delete, func, insert

from app.core.config import get_settings
from app.db.models import Embedding
from app.db.session import SessionLocal
from app.services.ai.client import get_embed_client, retry_vertex_quota

logger = structlog.get_logger()

# Fuzzy matching scans every candidate cell per PDF value — cap the corpus.
FUZZY_CANDIDATE_CAP = 20_000

# EMBED_REQUESTS_PER_MINUTE is a hard per-minute Vertex quota shared by every
# job in this worker process — serialize the pacing across threads.
_throttle_lock = threading.Lock()
_next_call_at = 0.0


def _throttle_embed_call() -> None:
    global _next_call_at
    interval = 60.0 / max(1, get_settings().EMBED_REQUESTS_PER_MINUTE)
    with _throttle_lock:
        now = time.monotonic()
        wait = _next_call_at - now
        _next_call_at = max(now, _next_call_at) + interval
    if wait > 0:
        logger.info("embed_throttle_wait", seconds=round(wait, 1))
        time.sleep(wait)


def l2_normalize(v: np.ndarray) -> np.ndarray:
    """Normalize to unit length.

    gemini-embedding-001 truncated to output_dimensionality=768 is NOT
    unit-norm — skipping this silently degrades retrieval quality.
    """
    norm = float(np.linalg.norm(v))
    if norm == 0.0:
        raise ValueError("zero-norm embedding returned by the API")
    return v / norm


@retry_vertex_quota
def _embed_batch_once(batch: list[str], task_type: str) -> list[np.ndarray]:
    _throttle_embed_call()
    settings = get_settings()
    resp = get_embed_client().models.embed_content(
        model=settings.EMBED_MODEL,
        contents=batch,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=settings.EMBED_DIM,
        ),
    )
    if resp.embeddings is None or len(resp.embeddings) != len(batch):
        raise RuntimeError(
            f"Embedding API returned {len(resp.embeddings or [])} vectors for {len(batch)} texts"
        )
    return [l2_normalize(np.asarray(e.values, dtype=np.float32)) for e in resp.embeddings]


def embed_texts(
    texts: list[str],
    task_type: str,
    progress_callback=None,
    cancel_check=None,
) -> list[np.ndarray]:
    """Embed texts in EMBED_BATCH_SIZE batches; returns L2-normalized vectors.

    task_type: "RETRIEVAL_DOCUMENT" for stored chunks, "RETRIEVAL_QUERY" for
    audit queries. cancel_check (if given) runs before each batch — the
    longest quota-paced loop in the worker, so this is where a cancelled job
    stops burning quota.
    """
    batch_size = max(1, get_settings().EMBED_BATCH_SIZE)
    vectors: list[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        if cancel_check:
            cancel_check()
        batch = texts[start:start + batch_size]
        vectors.extend(_embed_batch_once(batch, task_type))
        if progress_callback:
            progress_callback(len(vectors), len(texts))
    return vectors


def chunk_text_for(context: dict) -> str:
    """The text that gets embedded and stored for one cell context.

    full_context can be empty for header-less numeric cells — fall back to a
    minimal positional description so we never embed an empty string.
    """
    text = str(context.get("full_context") or "").lower().strip()
    if not text:
        text = (
            f"{context.get('sheet_name', '')} "
            f"{context.get('cell_address', '')} "
            f"{context.get('value', '')}"
        ).strip()
    return text


def clear_embeddings(session_id: str) -> None:
    """Delete all embeddings for a session (delete-before-insert on reprocess)."""
    db = SessionLocal()
    try:
        result = db.execute(delete(Embedding).where(Embedding.session_id == session_id))
        db.commit()
        logger.info("embeddings_cleared", session_id=session_id, rows=result.rowcount)
    finally:
        db.close()


def store_embeddings(session_id: str, contexts: list[dict], vectors: list[np.ndarray]) -> int:
    """Bulk-insert embedding rows for a session. Returns the row count."""
    if len(contexts) != len(vectors):
        raise ValueError(f"{len(contexts)} contexts but {len(vectors)} vectors")

    rows = []
    for context, vector in zip(contexts, vectors):
        # Same JSON coercion contexts.json used (default=str handles datetimes)
        meta = json.loads(json.dumps(context, default=str))
        rows.append({
            "session_id": session_id,
            "sheet": (meta.get("sheet_name") or None),
            "chunk_text": chunk_text_for(meta),
            "meta": meta,
            "embedding": vector.tolist(),
        })

    db = SessionLocal()
    try:
        for start in range(0, len(rows), 1000):
            db.execute(insert(Embedding), rows[start:start + 1000])
        db.commit()
    finally:
        db.close()
    logger.info("embeddings_stored", session_id=session_id, rows=len(rows))
    return len(rows)


def count_embeddings(session_id: str) -> int:
    db = SessionLocal()
    try:
        return db.query(func.count(Embedding.id)).filter(Embedding.session_id == session_id).scalar() or 0
    finally:
        db.close()


def top_k_contexts(
    session_id: str,
    query_vectors: list[np.ndarray],
    k: int = 5,
) -> list[list[dict]]:
    """Per-session nearest neighbors for each (normalized) query vector.

    Exact scan ordered by cosine distance (<=>). On unit vectors
    1 - cosine_distance == inner product, so `confidence` matches the old
    FAISS IndexFlatIP scores.
    """
    results: list[list[dict]] = []
    db = SessionLocal()
    try:
        for qvec in query_vectors:
            distance = Embedding.embedding.cosine_distance(qvec.tolist()).label("distance")
            rows = (
                db.query(Embedding, distance)
                .filter(Embedding.session_id == session_id)
                .order_by(distance)
                .limit(k)
                .all()
            )
            matches = []
            for row, dist in rows:
                meta = row.meta or {}
                matches.append({
                    "excel_value": meta.get("value"),
                    "excel_location": meta.get("cell_address"),
                    "excel_context": meta.get("full_context"),
                    "confidence": float(1.0 - dist),
                    "match_type": "vector_match",
                    "business_context": meta.get("table_title"),
                    "sheet_name": meta.get("sheet_name"),
                })
            results.append(matches)
    finally:
        db.close()
    return results


def load_fuzzy_contexts(session_id: str, cap: int = FUZZY_CANDIDATE_CAP) -> list[dict]:
    """Load up to `cap` cell contexts for fuzzy matching, in insertion order."""
    db = SessionLocal()
    try:
        total = db.query(func.count(Embedding.id)).filter(Embedding.session_id == session_id).scalar() or 0
        rows = (
            db.query(Embedding.meta)
            .filter(Embedding.session_id == session_id)
            .order_by(Embedding.id)
            .limit(cap)
            .all()
        )
    finally:
        db.close()
    if total > cap:
        logger.warning("fuzzy_corpus_truncated", session_id=session_id, total=total, cap=cap)
    return [row[0] or {} for row in rows]
