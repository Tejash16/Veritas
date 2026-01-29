"""Upload storage: chunked async writes, magic-byte validation, size limits, path resolution."""

import os
from pathlib import Path

import aiofiles
from fastapi import HTTPException, UploadFile

from app.core.config import get_settings

CHUNK_SIZE = 1024 * 1024  # 1 MB

_PDF_MAGIC = b"%PDF"
_ZIP_MAGIC = b"PK\x03\x04"                        # .xlsx / .xlsm (Office Open XML is a zip)
_OLE2_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")   # legacy .xls (OLE2 compound file)


class UploadRejected(Exception):
    """Raised when an upload fails validation; mapped to HTTPException by the router."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def validate_magic_bytes(header: bytes, content_type: str, filename: str) -> None:
    if content_type == "application/pdf":
        if not header.startswith(_PDF_MAGIC):
            raise UploadRejected(400, f"File '{filename}' is not a valid PDF")
    elif content_type in (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel.sheet.macroEnabled.12",
    ):
        if not header.startswith(_ZIP_MAGIC):
            raise UploadRejected(400, f"File '{filename}' is not a valid Excel workbook")
    elif content_type == "application/vnd.ms-excel":
        # Legacy .xls is OLE2, but some clients label .xlsx with this type too
        if not (header.startswith(_OLE2_MAGIC) or header.startswith(_ZIP_MAGIC)):
            raise UploadRejected(400, f"File '{filename}' is not a valid Excel workbook")
    else:
        raise UploadRejected(400, f"Unsupported content type: {content_type}")


async def save_upload(file: UploadFile, session_id: str, file_id: str) -> tuple[str, int]:
    """Stream an upload into UPLOAD_DIR/{session_id}/{file_id}{ext} in 1 MB chunks.

    Validates magic bytes on the first chunk and aborts (deleting the partial
    file) as soon as the size limit is exceeded. Returns (stored_path, size),
    where stored_path is RELATIVE to UPLOAD_DIR — the DB must never hold
    host-absolute paths (they don't survive the host/container boundary).
    """
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024

    file_extension = os.path.splitext(file.filename or "")[1]
    session_dir = settings.UPLOAD_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    file_path = session_dir / f"{file_id}{file_extension}"

    size = 0
    first_chunk = True
    try:
        async with aiofiles.open(file_path, "wb") as out:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                if first_chunk:
                    validate_magic_bytes(chunk[:8], file.content_type, file.filename)
                    first_chunk = False
                size += len(chunk)
                if size > max_bytes:
                    raise UploadRejected(
                        413, f"File '{file.filename}' exceeds the {settings.MAX_UPLOAD_MB} MB limit"
                    )
                await out.write(chunk)
        if first_chunk:
            raise UploadRejected(400, f"File '{file.filename}' is empty")
    except UploadRejected:
        file_path.unlink(missing_ok=True)
        raise

    return f"{session_id}/{file_id}{file_extension}", size


def resolve_document_path(document) -> Path:
    """Resolve a Document row's relative stored_path against UPLOAD_DIR."""
    path = get_settings().UPLOAD_DIR / document.stored_path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found on disk")
    return path


def find_document_path(document) -> Path | None:
    """Worker-safe variant of resolve_document_path: None instead of HTTPException."""
    path = get_settings().UPLOAD_DIR / document.stored_path
    return path if path.is_file() else None


def session_dir(session_id: str) -> Path:
    """Root directory for one session's files (uploads, previews)."""
    return get_settings().UPLOAD_DIR / session_id


def preview_dir(session_id: str) -> Path:
    """Where the processing job writes PDF page previews as PNGs."""
    return session_dir(session_id) / "previews"


def preview_page_path(session_id: str, page: int) -> Path:
    """Path of one rendered preview page (1-based)."""
    return preview_dir(session_id) / f"page_{page}.png"


def tiles_dir(session_id: str, document_id: str) -> Path:
    """Where the Excel viewer tiles for one document live.

    Keyed by document_id (not just sheet index) because a session may hold
    several Excel documents. Segments are DB-issued UUIDs, never user input.
    """
    return session_dir(session_id) / "tiles" / document_id


def tile_meta_path(session_id: str, document_id: str) -> Path:
    """meta.json for one document's tiles; written last, so its presence
    means the tile set is complete."""
    return tiles_dir(session_id, document_id) / "meta.json"


def tile_path(session_id: str, document_id: str, sheet_index: int, tr: int, tc: int) -> Path:
    """Path of one 100x50 tile (absent file = empty tile)."""
    return tiles_dir(session_id, document_id) / str(sheet_index) / f"{tr}_{tc}.json"
