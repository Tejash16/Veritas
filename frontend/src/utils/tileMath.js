// Pure tile-coordinate math for the Excel viewer (tiles are TILE_ROWS x TILE_COLS,
// sizes always come from the server's /meta response — never hardcoded here).

/** 1-based cell coordinates -> 0-based tile coordinates. */
export function tileOf(row1, col1, tileRows, tileCols) {
  return {
    tr: Math.floor((row1 - 1) / tileRows),
    tc: Math.floor((col1 - 1) / tileCols),
  };
}

/** Cache/in-flight key for one tile. Embeds document AND sheet so switching
 *  either can never serve stale data. */
export function tileKey(documentId, sheet, tr, tc) {
  return `${documentId}:${sheet}:${tr}:${tc}`;
}

/**
 * Tiles intersecting a grid range.
 * range: { rowStart, rowStop, colStart, colStop } — 0-based INCLUSIVE grid
 * indices (react-window's onItemsRendered convention), clamped to
 * dims { rows, cols } (1-based sheet extent). Returns [{ tr, tc }, ...].
 */
export function tilesForRange(range, dims, tileRows, tileCols) {
  const rowStart = Math.max(0, range.rowStart);
  const colStart = Math.max(0, range.colStart);
  const rowStop = Math.min(range.rowStop, dims.rows - 1);
  const colStop = Math.min(range.colStop, dims.cols - 1);
  if (rowStop < rowStart || colStop < colStart) return [];

  const tiles = [];
  const trStart = Math.floor(rowStart / tileRows);
  const trStop = Math.floor(rowStop / tileRows);
  const tcStart = Math.floor(colStart / tileCols);
  const tcStop = Math.floor(colStop / tileCols);
  for (let tr = trStart; tr <= trStop; tr++) {
    for (let tc = tcStart; tc <= tcStop; tc++) {
      tiles.push({ tr, tc });
    }
  }
  return tiles;
}

/** Grow a 0-based inclusive grid range by one tile in every direction,
 *  clamped to the sheet extent. */
export function expandRange(range, tileRows, tileCols, dims) {
  return {
    rowStart: Math.max(0, range.rowStart - tileRows),
    rowStop: Math.min(dims.rows - 1, range.rowStop + tileRows),
    colStart: Math.max(0, range.colStart - tileCols),
    colStop: Math.min(dims.cols - 1, range.colStop + tileCols),
  };
}
