import { describe, expect, it } from 'vitest';

import { expandRange, tileKey, tileOf, tilesForRange } from './tileMath';

const TR = 100;
const TC = 50;

describe('tileOf', () => {
  it('maps 1-based cells onto 0-based tiles at the seams', () => {
    expect(tileOf(1, 1, TR, TC)).toEqual({ tr: 0, tc: 0 });
    expect(tileOf(100, 50, TR, TC)).toEqual({ tr: 0, tc: 0 });   // last cell of tile 0,0
    expect(tileOf(101, 51, TR, TC)).toEqual({ tr: 1, tc: 1 });   // first cell of tile 1,1
    expect(tileOf(20000, 200, TR, TC)).toEqual({ tr: 199, tc: 3 });
  });
});

describe('tileKey', () => {
  it('embeds document and sheet', () => {
    expect(tileKey('doc-1', 2, 3, 1)).toBe('doc-1:2:3:1');
  });
});

describe('tilesForRange', () => {
  const dims = { rows: 20000, cols: 200 };

  it('returns the single tile for a range inside one tile', () => {
    expect(
      tilesForRange({ rowStart: 0, rowStop: 20, colStart: 0, colStop: 10 }, dims, TR, TC)
    ).toEqual([{ tr: 0, tc: 0 }]);
  });

  it('returns all four tiles when the range straddles both seams', () => {
    const tiles = tilesForRange(
      { rowStart: 99, rowStop: 100, colStart: 49, colStop: 50 }, dims, TR, TC
    );
    expect(tiles).toEqual([
      { tr: 0, tc: 0 },
      { tr: 0, tc: 1 },
      { tr: 1, tc: 0 },
      { tr: 1, tc: 1 },
    ]);
  });

  it('clamps to the sheet extent', () => {
    const tiles = tilesForRange(
      { rowStart: 19990, rowStop: 25000, colStart: 190, colStop: 400 }, dims, TR, TC
    );
    expect(tiles).toEqual([{ tr: 199, tc: 3 }]);
  });

  it('returns nothing for a range entirely past the sheet', () => {
    expect(
      tilesForRange({ rowStart: 30000, rowStop: 30010, colStart: 0, colStop: 5 }, dims, TR, TC)
    ).toEqual([]);
  });
});

describe('expandRange', () => {
  const dims = { rows: 20000, cols: 200 };

  it('grows by one tile each side', () => {
    expect(
      expandRange({ rowStart: 500, rowStop: 520, colStart: 60, colStop: 70 }, TR, TC, dims)
    ).toEqual({ rowStart: 400, rowStop: 620, colStart: 10, colStop: 120 });
  });

  it('clamps at the sheet edges', () => {
    expect(
      expandRange({ rowStart: 10, rowStop: 19990, colStart: 5, colStop: 195 }, TR, TC, dims)
    ).toEqual({ rowStart: 0, rowStop: 19999, colStart: 0, colStop: 199 });
  });
});
