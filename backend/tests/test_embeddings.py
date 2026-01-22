"""Phase 5 pgvector embedding-store tests — offline (real Postgres, no Vertex).

top_k_contexts takes precomputed query vectors by design, so cross-session
isolation is provable without any live API call.
"""

import numpy as np
import pytest


# ---- Helpers ----------------------------------------------------------------

def _make_session(kind="validation"):
    from app.db.models import AuditSession, User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "demo").first()
        session = AuditSession(user_id=user.id, kind=kind, status="completed", result={})
        db.add(session)
        db.commit()
        return session.id
    finally:
        db.close()


def _unit(dim: int, axis: int) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float32)
    v[axis] = 1.0
    return v


def _context(sheet: str, cell: str, value) -> dict:
    return {
        "sheet_name": sheet,
        "table_title": f"{sheet} table",
        "row_headers": ["Revenue"],
        "col_headers": ["FY26"],
        "value": value,
        "data_type": "integer",
        "cell_address": cell,
        "full_context": f"Revenue FY26 {value}",
        "confidence_score": 0.0,
    }


# ---- l2_normalize -------------------------------------------------------------

def test_l2_normalize_unit_norm():
    from app.services.ai.embeddings import l2_normalize

    v = np.array([3.0, 4.0], dtype=np.float32)
    normalized = l2_normalize(v)
    assert np.isclose(np.linalg.norm(normalized), 1.0)
    assert np.allclose(normalized, [0.6, 0.8])


def test_l2_normalize_zero_vector_raises():
    from app.services.ai.embeddings import l2_normalize

    with pytest.raises(ValueError):
        l2_normalize(np.zeros(768, dtype=np.float32))


# ---- chunk text ---------------------------------------------------------------

def test_chunk_text_falls_back_when_context_empty():
    from app.services.ai.embeddings import chunk_text_for

    ctx = _context("Sheet1", "B5", 42)
    ctx["full_context"] = ""
    text = chunk_text_for(ctx)
    assert text  # never empty
    assert "b5" in text.lower() or "B5" in text


# ---- Store / query ------------------------------------------------------------

def test_cross_session_isolation():
    """The plan.md Phase 5 verify item: retrieval never crosses sessions."""
    from app.services.ai.embeddings import store_embeddings, top_k_contexts

    session_a = _make_session()
    session_b = _make_session()

    # Session A: vectors near axis 0; session B: near axis 1
    store_embeddings(session_a, [_context("SheetA", "A1", 100), _context("SheetA", "A2", 200)],
                     [_unit(768, 0), _unit(768, 2)])
    store_embeddings(session_b, [_context("SheetB", "B1", 300)], [_unit(768, 1)])

    results_a = top_k_contexts(session_a, [_unit(768, 0)], k=5)
    assert len(results_a) == 1
    assert len(results_a[0]) == 2  # only A's two rows, never B's
    assert all(m["sheet_name"] == "SheetA" for m in results_a[0])
    # Best match is the exact-axis vector: cosine distance 0 → confidence 1
    assert results_a[0][0]["excel_location"] == "A1"
    assert results_a[0][0]["confidence"] == pytest.approx(1.0, abs=1e-5)

    results_b = top_k_contexts(session_b, [_unit(768, 1)], k=5)
    assert len(results_b[0]) == 1
    assert results_b[0][0]["sheet_name"] == "SheetB"
    assert results_b[0][0]["excel_value"] == "300" or results_b[0][0]["excel_value"] == 300


def test_clear_then_store_replaces_rows():
    from app.services.ai.embeddings import (
        clear_embeddings, count_embeddings, store_embeddings,
    )

    session_id = _make_session()
    store_embeddings(session_id, [_context("S", "A1", 1), _context("S", "A2", 2)],
                     [_unit(768, 0), _unit(768, 1)])
    assert count_embeddings(session_id) == 2

    clear_embeddings(session_id)
    assert count_embeddings(session_id) == 0

    store_embeddings(session_id, [_context("S", "A3", 3)], [_unit(768, 2)])
    assert count_embeddings(session_id) == 1


def test_store_meta_roundtrip_with_datetime():
    from datetime import datetime, timezone

    from app.services.ai.embeddings import store_embeddings, top_k_contexts

    session_id = _make_session()
    ctx = _context("S", "C7", datetime(2026, 1, 1, tzinfo=timezone.utc))
    store_embeddings(session_id, [ctx], [_unit(768, 5)])

    results = top_k_contexts(session_id, [_unit(768, 5)], k=1)
    match = results[0][0]
    assert match["excel_location"] == "C7"
    assert isinstance(match["excel_value"], str)  # datetime coerced via default=str


def test_load_fuzzy_contexts_cap_and_order():
    from app.services.ai.embeddings import load_fuzzy_contexts, store_embeddings

    session_id = _make_session()
    contexts = [_context("S", f"A{i}", i) for i in range(5)]
    vectors = [_unit(768, i) for i in range(5)]
    store_embeddings(session_id, contexts, vectors)

    capped = load_fuzzy_contexts(session_id, cap=3)
    assert len(capped) == 3
    # Insertion order (ORDER BY id)
    assert [c["cell_address"] for c in capped] == ["A0", "A1", "A2"]

    everything = load_fuzzy_contexts(session_id)
    assert len(everything) == 5
