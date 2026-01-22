"""Excel viewer tiling: precomputed 100x50 JSON tiles served without reopening workbooks.

On-disk layout (under UPLOAD_DIR/{session_id}/, removed wholesale by retention):

    tiles/{document_id}/meta.json                       <- written LAST: presence = complete build
    tiles/{document_id}/{sheet_index}/{tr}_{tc}.json    <- absent file = empty tile

Tile file format (also the exact /api/excel/{id}/tile response body):

    {"values": [[...], ...], "merges": [[r0, c0, r1, c1, anchorValue], ...]}

- values: row-major, tile-local (<=100 rows x <=50 cols). Trailing nulls per row
  and trailing empty rows are trimmed; the client reads out-of-array as "".
- merges: absolute 1-based rects for EVERY merge intersecting the tile (the full
  rect, even parts outside the tile) with the anchor cell's value embedded, so
  any single tile can render the merge alone. The same merge appears in all
  intersecting tiles; the client dedupes by (r0, c0).

All writes are tmp + os.replace, so concurrent duplicate builds are harmless
(byte-identical outputs) and readers never see torn JSON. Merge ranges are read
straight from the xlsx zip's sheet XML (public OOXML structure) because
openpyxl read-only worksheets don't expose merged_cells.
"""

import json
import math
import os
import threading
import time
import zipfile
from collections import defaultdict
from datetime import date, datetime, time as dt_time
from pathlib import Path
from xml.etree import ElementTree as ET

import structlog
from fastapi import HTTPException
from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

from app.services.storage import resolve_document_path, tiles_dir

logger = structlog.get_logger()

TILE_ROWS = 100
TILE_COLS = 50
TILE_FORMAT_VERSION = 1

_LOCK_POLL_SECONDS = 0.5
_LOCK_TIMEOUT_SECONDS = 60
_STALE_LOCK_SECONDS = 600

_SS_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_PKG_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

# Per-document build locks (work dedup within one process; correctness never
# depends on them — see module docstring). Cross-process dedup uses a lockfile.
_locks_guard = threading.Lock()
_document_locks: dict[str, threading.Lock] = {}


def _lock_for(document_id: str) -> threading.Lock:
    with _locks_guard:
        return _document_locks.setdefault(document_id, threading.Lock())


def _json_safe(value):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (datetime, date, dt_time)):
        return value.isoformat()
    return str(value)


def _atomic_write_json(path: Path, obj) -> None:
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def _row_width(row: tuple) -> int:
    """Index (1-based) of the rightmost non-None cell, 0 if the row is empty."""
    for i in range(len(row) - 1, -1, -1):
        if row[i] is not None:
            return i + 1
    return 0


def _read_merges(xlsx_path: Path) -> dict[str, list[tuple[int, int, int, int]]]:
    """Sheet name -> [(r0, c0, r1, c1), ...] merge rects, from the raw OOXML.

    Any failure degrades to "no merges" — merges are a rendering nicety and
    must never block tiling (e.g. exotic workbooks, future format quirks).
    """
    try:
        with zipfile.ZipFile(xlsx_path) as zf:
            rels: dict[str, str] = {}
            with zf.open("xl/_rels/workbook.xml.rels") as f:
                for _, el in ET.iterparse(f):
                    if el.tag == f"{_PKG_NS}Relationship":
                        rels[el.get("Id")] = el.get("Target")

            name_to_member: dict[str, str] = {}
            with zf.open("xl/workbook.xml") as f:
                for _, el in ET.iterparse(f):
                    if el.tag == f"{_SS_NS}sheet":
                        target = rels.get(el.get(_REL_ID))
                        if target:
                            member = target.lstrip("/")
                            if not member.startswith("xl/"):
                                member = f"xl/{member}"
                            name_to_member[el.get("name")] = member

            members = set(zf.namelist())
            merges: dict[str, list[tuple[int, int, int, int]]] = {}
            for name, member in name_to_member.items():
                if member not in members:
                    continue  # chartsheets etc.
                rects = []
                with zf.open(member) as f:
                    for _, el in ET.iterparse(f):
                        if el.tag == f"{_SS_NS}mergeCell":
                            ref = el.get("ref")
                            if ref:
                                c0, r0, c1, r1 = range_boundaries(ref)
                                rects.append((r0, c0, r1, c1))
                        elif el.tag == f"{_SS_NS}row":
                            el.clear()  # keep memory flat on huge sheets
                merges[name] = rects
            return merges
    except Exception:
        logger.warning("Merge extraction failed; tiles will carry no merges",
                       path=str(xlsx_path), exc_info=True)
        return {}


def _flush_band(sheet_dir: Path, tr: int, band_rows: list, band_merge_idxs: list,
                merge_rects: list, anchor_values: dict) -> None:
    """Write every non-empty tile of one 100-row band."""
    band_width = 0
    for row in band_rows:
        band_width = max(band_width, _row_width(row))

    tcs = set(range((band_width + TILE_COLS - 1) // TILE_COLS))
    for idx in band_merge_idxs:
        _, c0, _, c1 = merge_rects[idx]
        tcs.update(range((c0 - 1) // TILE_COLS, (c1 - 1) // TILE_COLS + 1))

    for tc in sorted(tcs):
        values = []
        for row in band_rows:
            seg = [_json_safe(v) for v in row[tc * TILE_COLS:(tc + 1) * TILE_COLS]]
            while seg and seg[-1] is None:
                seg.pop()
            values.append(seg)
        while values and not values[-1]:
            values.pop()

        tile_merges = []
        for idx in band_merge_idxs:
            r0, c0, r1, c1 = merge_rects[idx]
            if (c0 - 1) // TILE_COLS <= tc <= (c1 - 1) // TILE_COLS:
                tile_merges.append([r0, c0, r1, c1, anchor_values.get(idx)])

        if not values and not tile_merges:
            continue
        _atomic_write_json(sheet_dir / f"{tr}_{tc}.json",
                           {"values": values, "merges": tile_merges})


def _tile_sheet(ws, merge_rects: list, sheet_dir: Path) -> tuple[int, int]:
    """Stream one worksheet into tiles, buffering a single row band. Returns (rows, cols)."""
    sheet_dir.mkdir(parents=True, exist_ok=True)

    anchors_by_row = defaultdict(list)   # anchor row -> [(merge_idx, anchor_col)]
    merges_by_band = defaultdict(list)   # tr -> [merge_idx]
    for idx, (r0, c0, r1, _c1) in enumerate(merge_rects):
        anchors_by_row[r0].append((idx, c0))
        for tr in range((r0 - 1) // TILE_ROWS, (r1 - 1) // TILE_ROWS + 1):
            merges_by_band[tr].append(idx)

    anchor_values: dict[int, object] = {}
    band_rows: list = []
    band_tr = 0
    flushed: set[int] = set()
    last_data_row = 0
    max_cols = 0

    for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
        tr = (r - 1) // TILE_ROWS
        if tr != band_tr:
            _flush_band(sheet_dir, band_tr, band_rows,
                        merges_by_band.get(band_tr, []), merge_rects, anchor_values)
            flushed.add(band_tr)
            band_rows, band_tr = [], tr
        band_rows.append(row)
        width = _row_width(row)
        if width:
            last_data_row = r
            max_cols = max(max_cols, width)
        for idx, c0 in anchors_by_row.get(r, ()):
            anchor_values[idx] = _json_safe(row[c0 - 1]) if c0 - 1 < len(row) else None

    if band_rows:
        _flush_band(sheet_dir, band_tr, band_rows,
                    merges_by_band.get(band_tr, []), merge_rects, anchor_values)
        flushed.add(band_tr)

    # Bands touched only by merges (beyond the last data row, or in row gaps)
    for tr in sorted(merges_by_band):
        if tr not in flushed:
            _flush_band(sheet_dir, tr, [], merges_by_band[tr], merge_rects, anchor_values)

    rows = max(last_data_row, max((m[2] for m in merge_rects), default=0), 1)
    cols = max(max_cols, max((m[3] for m in merge_rects), default=0), 1)
    return rows, cols


def build_tiles(xlsx_path: Path, out_dir: Path) -> dict:
    """Stream the workbook once, write all tiles, then meta.json (atomically, last).

    Idempotent: safe to re-run over a partial or complete tile dir. Returns the
    meta dict. Raises on unreadable workbooks (callers decide the policy).
    """
    merges_by_sheet = _read_merges(xlsx_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        sheets_meta = []
        for sheet_index, name in enumerate(wb.sheetnames):
            ws = wb[name]
            if not hasattr(ws, "iter_rows"):  # chartsheet
                sheets_meta.append({"name": name, "rows": 1, "cols": 1})
                continue
            rows, cols = _tile_sheet(ws, merges_by_sheet.get(name, []),
                                     out_dir / str(sheet_index))
            sheets_meta.append({"name": name, "rows": rows, "cols": cols})
    finally:
        wb.close()

    meta = {
        "version": TILE_FORMAT_VERSION,
        "tile_rows": TILE_ROWS,
        "tile_cols": TILE_COLS,
        "sheets": sheets_meta,
    }
    _atomic_write_json(out_dir / "meta.json", meta)
    return meta


def read_meta(out_dir: Path) -> dict | None:
    """Parsed meta.json, or None if the tile set is absent/incomplete."""
    try:
        with open(out_dir / "meta.json", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def _try_acquire(lock_file: Path) -> bool:
    try:
        fd = os.open(lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        return True
    except FileExistsError:
        return False


def _build_or_400(xlsx_path: Path, out_dir: Path) -> dict:
    try:
        return build_tiles(xlsx_path, out_dir)
    except Exception:
        logger.warning("Lazy tile build failed", path=str(xlsx_path), exc_info=True)
        raise HTTPException(status_code=400, detail="Workbook open error")


def ensure_tiles(document, *, build_if_missing: bool = True) -> dict:
    """Return a document's tile meta, lazily building for pre-Phase-7 sessions.

    Safe under 2 uvicorn workers x threadpool concurrency: an in-process
    per-document lock plus a best-effort O_EXCL lockfile dedupe the work; if
    both fail (stale lock, crashed holder) a duplicate build is harmless.
    """
    session_id = str(document.session_id)
    document_id = str(document.id)
    out_dir = tiles_dir(session_id, document_id)

    meta = read_meta(out_dir)
    if meta is not None:
        return meta
    if not build_if_missing:
        raise HTTPException(status_code=404, detail="Tiles not found")

    with _lock_for(document_id):
        meta = read_meta(out_dir)  # double-checked inside the lock
        if meta is not None:
            return meta

        xlsx_path = resolve_document_path(document)  # 404 if gone from disk
        out_dir.mkdir(parents=True, exist_ok=True)
        lock_file = out_dir.parent / f"{document_id}.lock"

        if _try_acquire(lock_file):
            try:
                return _build_or_400(xlsx_path, out_dir)
            finally:
                lock_file.unlink(missing_ok=True)

        # Another process is building: wait for its meta.json.
        deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            meta = read_meta(out_dir)
            if meta is not None:
                return meta
            try:
                stale = (time.time() - lock_file.stat().st_mtime) > _STALE_LOCK_SECONDS
            except OSError:
                stale = True  # lock vanished without meta: holder died/failed
            if stale:
                return _build_or_400(xlsx_path, out_dir)
            time.sleep(_LOCK_POLL_SECONDS)

        raise HTTPException(status_code=503, detail="Tile build in progress; retry shortly")
