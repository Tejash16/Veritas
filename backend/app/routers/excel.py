"""Excel viewer endpoints (tile-based data fetching).

Secured in Phase 1: Bearer auth + DB-based path resolution (no user input ever
joined into a filesystem path) + an interim cap on requested range size. The
full tile redesign lands in Phase 7.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user
from app.db.models import AuditSession, Document, User, uuid_or_none
from app.db.session import get_db
from app.schemas.excel import MetaResponse, PageResponse, SheetMeta
from app.services.storage import resolve_document_path

router = APIRouter()

# Interim hard cap on cells per request. The current frontend tile is
# 1250 rows x 250 cols = 312,500 cells; Phase 7 shrinks tiles to 100x50.
MAX_CELLS = 320_000


def _get_owned_excel_document(file_id: str, current_user: User, db: Session) -> Document:
    # 404 on malformed, missing, and not-owned alike: no existence leak.
    # Ownership goes through the session (documents no longer carry user_id).
    fid = uuid_or_none(file_id)
    if fid is None:
        raise HTTPException(status_code=404, detail=f"Excel file not found: {file_id}")

    document = db.query(Document).join(
        AuditSession, Document.session_id == AuditSession.id
    ).filter(
        Document.id == fid,
        AuditSession.user_id == current_user.id,
        Document.kind == "excel"
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail=f"Excel file not found: {file_id}")
    return document


@router.get("/meta", response_model=MetaResponse)
def excel_meta(
    file_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Get sheet list and dimensions for an Excel file.
    GET /api/excel/meta?file_id=xxx
    """
    document = _get_owned_excel_document(file_id, current_user, db)
    path = resolve_document_path(document)

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                sheets.append(SheetMeta(
                    name=sheet_name,
                    rows=ws.max_row or 1,
                    cols=ws.max_column or 1
                ))
        finally:
            wb.close()
        return MetaResponse(file_id=file_id, sheets=sheets)

    except Exception:
        raise HTTPException(400, detail="Workbook open error")


@router.get("/page", response_model=PageResponse)
def excel_page(
    file_id: str,
    sheet: str,
    r0: int = Query(..., ge=1, description="Start row (1-based)"),
    r1: int = Query(..., ge=1, description="End row (1-based, inclusive)"),
    c0: int = Query(..., ge=1, description="Start column (1-based)"),
    c1: int = Query(..., ge=1, description="End column (1-based, inclusive)"),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Return a tile of Excel data (e.g., 200 rows × 50 cols).
    GET /api/excel/page?file_id=xxx&sheet=Sheet1&r0=1&r1=200&c0=1&c1=50
    """
    if r1 < r0 or c1 < c0:
        raise HTTPException(400, detail="Invalid range: end must be >= start")

    if (r1 - r0 + 1) * (c1 - c0 + 1) > MAX_CELLS:
        raise HTTPException(400, detail=f"Requested range too large (max {MAX_CELLS} cells)")

    document = _get_owned_excel_document(file_id, current_user, db)
    path = resolve_document_path(document)

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet not in wb.sheetnames:
                raise HTTPException(404, detail=f"Sheet not found: {sheet}")

            ws = wb[sheet]
            max_r = ws.max_row or 1
            max_c = ws.max_column or 1

            # Clamp to actual bounds
            r0_clamped = max(1, min(r0, max_r))
            r1_clamped = max(1, min(r1, max_r))
            c0_clamped = max(1, min(c0, max_c))
            c1_clamped = max(1, min(c1, max_c))

            # Fetch data using iter_rows for efficiency
            rows = ws.iter_rows(
                min_row=r0_clamped,
                max_row=r1_clamped,
                min_col=c0_clamped,
                max_col=c1_clamped,
                values_only=True
            )

            # Convert to list, replacing None with empty string
            data = [[("" if v is None else v) for v in row] for row in rows]
        finally:
            wb.close()

        return PageResponse(
            sheet=sheet,
            r0=r0_clamped,
            r1=r1_clamped,
            c0=c0_clamped,
            c1=c1_clamped,
            data=data
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, detail="Read error")
