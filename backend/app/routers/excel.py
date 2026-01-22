"""Excel viewer endpoints: fixed 100x50 tiles precomputed by the processing job.

Phase 7 replaced the client-chosen-range /page endpoint. Tiles are served
straight from disk (FileResponse — no workbook ever reopens per request);
an absent tile file means "empty" and returns a canned empty body. Sessions
processed before Phase 7 get their tiles built lazily on first meta request
(app/services/excel_tiler.ensure_tiles).
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User, uuid_or_none
from app.db.session import get_db
from app.schemas.excel import TileMetaResponse
from app.services.excel_tiler import ensure_tiles
from app.services.storage import tile_path

router = APIRouter()

# Tiles never change once a document is uploaded (documents are immutable),
# so the browser may cache them; `private` keeps shared caches out.
_CACHE_HEADERS = {"Cache-Control": "private, max-age=3600"}


def _get_owned_excel_document(document_id: str, current_user: User, db: Session) -> Document:
    # 404 on malformed, missing, and not-owned alike: no existence leak.
    # Ownership goes through the session (documents no longer carry user_id).
    did = uuid_or_none(document_id)
    if did is None:
        raise HTTPException(status_code=404, detail=f"Excel file not found: {document_id}")

    document = db.query(Document).join(
        AuditSession, Document.session_id == AuditSession.id
    ).filter(
        Document.id == did,
        AuditSession.user_id == current_user.id,
        Document.kind == "excel"
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail=f"Excel file not found: {document_id}")
    return document


@router.get("/{document_id}/meta", response_model=TileMetaResponse)
def excel_meta(
    document_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Sheet list, dimensions and the tile grid size for an Excel document.
    GET /api/excel/{document_id}/meta
    """
    document = _get_owned_excel_document(document_id, current_user, db)
    meta = ensure_tiles(document)
    return TileMetaResponse(
        document_id=document_id,
        tile_rows=meta["tile_rows"],
        tile_cols=meta["tile_cols"],
        sheets=meta["sheets"],
    )


@router.get("/{document_id}/tile")
def excel_tile(
    document_id: str,
    sheet: int = Query(..., ge=0, description="Sheet index (0-based, meta order)"),
    tr: int = Query(..., ge=0, description="Tile row (0-based)"),
    tc: int = Query(..., ge=0, description="Tile column (0-based)"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    One 100x50 tile: {"values": [...], "merges": [...]}.
    GET /api/excel/{document_id}/tile?sheet=0&tr=3&tc=1
    """
    document = _get_owned_excel_document(document_id, current_user, db)
    meta = ensure_tiles(document)

    if sheet >= len(meta["sheets"]):
        raise HTTPException(status_code=404, detail=f"Sheet not found: {sheet}")

    path = tile_path(str(document.session_id), str(document.id), sheet, tr, tc)
    if path.is_file():
        return FileResponse(path, media_type="application/json", headers=_CACHE_HEADERS)
    # Absent file = empty tile (out-of-range tr/tc lands here too — harmless)
    return JSONResponse({"values": [], "merges": []}, headers=_CACHE_HEADERS)
