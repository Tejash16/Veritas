"""Excel viewer response models."""

from typing import Any, List

from pydantic import BaseModel


class SheetMeta(BaseModel):
    name: str
    rows: int
    cols: int


class MetaResponse(BaseModel):
    file_id: str
    sheets: List[SheetMeta]


class PageResponse(BaseModel):
    sheet: str
    r0: int   # 1-based inclusive
    r1: int   # 1-based inclusive
    c0: int   # 1-based inclusive
    c1: int   # 1-based inclusive
    data: List[List[Any]]
