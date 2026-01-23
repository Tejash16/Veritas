"""Generate stress-test workbooks for the Phase 7 Excel viewer verification.

    python scripts/make_big_xlsx.py [out_dir]

Writes two files (default out_dir: the current directory):

- big.xlsx    — one sheet "Big", 20,000 data rows x 200 cols (plus a header
  row), mixed labels/numerics so both cell alignments render. Streamed via
  write_only mode; ~25-40 MB.
- merged.xlsx — one sheet "Merged", 200x60, with merges crossing the 100-row
  and 50-col tile seams (A99:B102, AW1:BA2) for merge-overlay checks.
  (write_only worksheets don't support merge_cells, hence the separate file.)
"""

import sys
from pathlib import Path

from openpyxl import Workbook

ROWS = 20_000
COLS = 200


def make_big(path: Path) -> None:
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Big")
    ws.append([f"H{c}" for c in range(1, COLS + 1)])
    for r in range(1, ROWS + 1):
        ws.append([
            f"R{r}C{c}" if (r * COLS + c) % 13 == 0 else r * 1000 + c
            for c in range(1, COLS + 1)
        ])
    wb.save(path)


def make_merged(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Merged"
    for r in range(1, 201):
        for c in range(1, 61):
            if (r + c) % 7 == 0:
                ws.cell(row=r, column=c, value=f"{r}:{c}")
    ws["A99"] = "Row-seam merge (A99:B102)"
    ws.merge_cells("A99:B102")
    ws["AW1"] = "Col-seam merge (AW1:BA2)"
    ws.merge_cells("AW1:BA2")
    wb.save(path)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    out_dir.mkdir(parents=True, exist_ok=True)
    big, merged = out_dir / "big.xlsx", out_dir / "merged.xlsx"
    make_big(big)
    print(f"wrote {big} ({big.stat().st_size / 1e6:.1f} MB)")
    make_merged(merged)
    print(f"wrote {merged} ({merged.stat().st_size / 1e6:.1f} MB)")
