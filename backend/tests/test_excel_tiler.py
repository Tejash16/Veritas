"""Unit tests for the Excel tiler (pure filesystem, no HTTP).

Workbook geometry used throughout (tile grid is 100 rows x 50 cols):

    A1   = "corner"                      -> tile 0_0
    C3   = datetime(2026, 1, 15, 10:30)  -> tile 0_0, serialized ISO
    A99  = "AnchorRow", merged A99:B102  -> crosses the tr0/tr1 row seam
    AX10 = "AnchorCol", merged AX10:AZ12 -> cols 50-52, crosses the tc0/tc1 col seam
    DP250 (r250, c120) = 42              -> tile 2_2
    E300:F310 merged, anchor empty       -> rows past the data: merge-only bands tr2/tr3
"""

import io
import json
import threading
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import Workbook

from app.services.excel_tiler import build_tiles, ensure_tiles, read_meta


def _workbook_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "corner"
    ws["C3"] = datetime(2026, 1, 15, 10, 30)
    ws["A99"] = "AnchorRow"
    ws.merge_cells("A99:B102")
    ws["AX10"] = "AnchorCol"
    ws.merge_cells("AX10:AZ12")
    ws.cell(row=250, column=120, value=42)
    ws.merge_cells("E300:F310")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="module")
def tiled(tmp_path_factory):
    """Build the fixture workbook's tiles once; return (xlsx_path, out_dir, meta)."""
    root = tmp_path_factory.mktemp("tiler")
    xlsx_path = root / "fixture.xlsx"
    xlsx_path.write_bytes(_workbook_bytes())
    out_dir = root / "tiles"
    meta = build_tiles(xlsx_path, out_dir)
    return xlsx_path, out_dir, meta


def _tile(out_dir: Path, tr: int, tc: int) -> dict:
    return json.loads((out_dir / "0" / f"{tr}_{tc}.json").read_text(encoding="utf-8"))


def test_meta_dimensions(tiled):
    _, out_dir, meta = tiled
    assert meta["version"] == 1
    assert meta["tile_rows"] == 100
    assert meta["tile_cols"] == 50
    # rows stretched to 310 by the E300:F310 merge; cols to 120 by DP250
    assert meta["sheets"] == [{"name": "Data", "rows": 310, "cols": 120}]
    assert read_meta(out_dir) == meta


def test_expected_tiles_exist_and_empties_are_absent(tiled):
    _, out_dir, _ = tiled
    present = {(0, 0), (0, 1), (1, 0), (2, 0), (2, 2), (3, 0)}
    absent = {(0, 2), (1, 1), (1, 2), (2, 1), (3, 1), (3, 2)}
    for tr, tc in present:
        assert (out_dir / "0" / f"{tr}_{tc}.json").is_file(), f"missing tile {tr}_{tc}"
    for tr, tc in absent:
        assert not (out_dir / "0" / f"{tr}_{tc}.json").exists(), f"unexpected tile {tr}_{tc}"


def test_values_trimming_and_datetime(tiled):
    _, out_dir, _ = tiled
    tile = _tile(out_dir, 0, 0)
    assert tile["values"][0] == ["corner"]                       # trailing None trimmed
    assert tile["values"][2] == [None, None, "2026-01-15T10:30:00"]
    assert tile["values"][98] == ["AnchorRow"]
    assert len(tile["values"]) == 99                             # trailing empty rows trimmed

    corner = _tile(out_dir, 2, 2)
    assert corner["values"][49][19] == 42                        # r250 c120, tile-local


def test_seam_merges_repeat_in_every_intersecting_tile(tiled):
    _, out_dir, _ = tiled
    row_merge = [99, 1, 102, 2, "AnchorRow"]
    col_merge = [10, 50, 12, 52, "AnchorCol"]

    t00 = _tile(out_dir, 0, 0)
    assert row_merge in t00["merges"] and col_merge in t00["merges"]

    # Col-seam neighbor: no values there, merge-only tile with the anchor value embedded
    t01 = _tile(out_dir, 0, 1)
    assert t01["values"] == []
    assert t01["merges"] == [col_merge]

    # Row-seam neighbor
    t10 = _tile(out_dir, 1, 0)
    assert t10["values"] == []
    assert t10["merges"] == [row_merge]


def test_merge_only_bands_past_the_data(tiled):
    _, out_dir, _ = tiled
    ghost = [300, 5, 310, 6, None]   # anchor cell is empty
    assert ghost in _tile(out_dir, 2, 0)["merges"]
    assert _tile(out_dir, 3, 0)["merges"] == [ghost]
    assert _tile(out_dir, 3, 0)["values"] == []


def test_rebuild_is_idempotent(tiled):
    xlsx_path, out_dir, meta = tiled
    before = _tile(out_dir, 0, 0)
    assert build_tiles(xlsx_path, out_dir) == meta
    assert _tile(out_dir, 0, 0) == before


def test_meta_is_the_completion_sentinel(tiled, tmp_path):
    xlsx_path, *_ = tiled
    out_dir = tmp_path / "tiles"
    meta = build_tiles(xlsx_path, out_dir)
    (out_dir / "meta.json").unlink()
    assert read_meta(out_dir) is None            # partial build reads as absent
    assert build_tiles(xlsx_path, out_dir) == meta   # rebuild over partials works


def test_ensure_tiles_lazy_build_is_thread_safe():
    from app.core.config import get_settings

    session_id, document_id = "tiler-sess", "tiler-doc"
    stored = f"{session_id}/{document_id}.xlsx"
    xlsx_path = get_settings().UPLOAD_DIR / stored
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    xlsx_path.write_bytes(_workbook_bytes())
    document = SimpleNamespace(session_id=session_id, id=document_id, stored_path=stored)

    results, errors = [], []

    def worker():
        try:
            results.append(ensure_tiles(document))
        except Exception as e:  # pragma: no cover - failure detail
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(results) == 2 and results[0] == results[1]
    assert results[0]["sheets"][0]["rows"] == 310
    lock_file = xlsx_path.parent / "tiles" / f"{document_id}.lock"
    assert not lock_file.exists()
    # second call is a pure cache read
    assert ensure_tiles(document) == results[0]
