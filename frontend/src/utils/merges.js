// Merged-cell helpers. A merge is [r0, c0, r1, c1, anchorValue] with absolute
// 1-based inclusive bounds; the same merge is embedded in every tile it
// intersects (see backend/app/services/excel_tiler.py), so renderers must
// dedupe by anchor.

export function mergeAnchorKey(merge) {
  return `${merge[0]}:${merge[1]}`;
}

/** Dedupe merges across an iterable of tile objects ({ merges: [...] }). */
export function collectMerges(tiles) {
  const seen = new Map();
  for (const tile of tiles) {
    for (const merge of tile.merges || []) {
      const key = mergeAnchorKey(merge);
      if (!seen.has(key)) seen.set(key, merge);
    }
  }
  return [...seen.values()];
}

/** The merge containing 1-based (row, col), or null. Anchor cells count. */
export function mergeCovering(merges, row, col) {
  for (const merge of merges || []) {
    if (merge[0] <= row && row <= merge[2] && merge[1] <= col && col <= merge[3]) {
      return merge;
    }
  }
  return null;
}

/** Merges overlapping a 0-based inclusive grid range (for overlay rendering). */
export function mergesIntersecting(merges, range) {
  const r0 = range.rowStart + 1;
  const r1 = range.rowStop + 1;
  const c0 = range.colStart + 1;
  const c1 = range.colStop + 1;
  return merges.filter((m) => m[0] <= r1 && m[2] >= r0 && m[1] <= c1 && m[3] >= c0);
}
