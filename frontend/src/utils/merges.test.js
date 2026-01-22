import { describe, expect, it } from 'vitest';

import { collectMerges, mergeAnchorKey, mergeCovering, mergesIntersecting } from './merges';

// A99:B102 merge with anchor value, as embedded in all four intersecting tiles
const ROW_SEAM = [99, 1, 102, 2, 'Anchor'];
const OTHER = [10, 50, 12, 52, 'Col'];

describe('mergeAnchorKey', () => {
  it('keys by the anchor coordinates', () => {
    expect(mergeAnchorKey(ROW_SEAM)).toBe('99:1');
  });
});

describe('collectMerges', () => {
  it('dedupes the same merge arriving from four tiles', () => {
    const tiles = [
      { merges: [ROW_SEAM] },
      { merges: [ROW_SEAM, OTHER] },
      { merges: [ROW_SEAM] },
      { merges: [ROW_SEAM] },
    ];
    const merged = collectMerges(tiles);
    expect(merged).toHaveLength(2);
    expect(merged).toContainEqual(ROW_SEAM);
    expect(merged).toContainEqual(OTHER);
  });

  it('tolerates tiles without a merges array', () => {
    expect(collectMerges([{ values: [] }, { merges: [OTHER] }])).toEqual([OTHER]);
  });
});

describe('mergeCovering', () => {
  it('covers every cell of the rect including the anchor', () => {
    expect(mergeCovering([ROW_SEAM], 99, 1)).toEqual(ROW_SEAM);  // anchor
    expect(mergeCovering([ROW_SEAM], 102, 2)).toEqual(ROW_SEAM); // far corner
    expect(mergeCovering([ROW_SEAM], 98, 1)).toBeNull();
    expect(mergeCovering([ROW_SEAM], 99, 3)).toBeNull();
    expect(mergeCovering(undefined, 1, 1)).toBeNull();
  });
});

describe('mergesIntersecting', () => {
  it('filters to merges overlapping a 0-based grid range', () => {
    // grid rows 95-99 (0-based) = sheet rows 96-100 -> overlaps ROW_SEAM
    const range = { rowStart: 95, rowStop: 99, colStart: 0, colStop: 9 };
    expect(mergesIntersecting([ROW_SEAM, OTHER], range)).toEqual([ROW_SEAM]);
  });

  it('excludes merges just outside the range', () => {
    const range = { rowStart: 0, rowStop: 97, colStart: 0, colStop: 9 }; // sheet rows 1-98
    expect(mergesIntersecting([ROW_SEAM], range)).toEqual([]);
  });
});
