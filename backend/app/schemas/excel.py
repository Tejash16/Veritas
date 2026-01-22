"""Excel viewer response schemas (tile-based, Phase 7).

The /tile response is a raw precomputed JSON file and intentionally has no
pydantic model — its shape ({"values": [...], "merges": [...]}) is documented
in app/services/excel_tiler.py.
"""

from typing import List

from pydantic import BaseModel


class SheetMeta(BaseModel):
    name: str
    rows: int
    cols: int


class TileMetaResponse(BaseModel):
    document_id: str
    tile_rows: int
    tile_cols: int
    sheets: List[SheetMeta]
