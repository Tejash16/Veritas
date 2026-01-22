// On-demand tile loading for the Excel viewer (Phase 7).
//
// Tile data lives in refs (a 60-tile LRU + an in-flight map of
// AbortControllers); a single `tileVersion` counter is the only state, bumped
// when a tile arrives so the grid re-renders exactly then. Every returned
// function has a stable identity and reads the current documentId/sheetIndex
// through a ref, so consumers can safely memoize on them.

import { useCallback, useEffect, useRef, useState } from 'react';
import axios from 'axios';

import { getExcelTile } from '../services/api';
import { createLru } from '../utils/lruCache';
import { collectMerges, mergeCovering, mergesIntersecting } from '../utils/merges';
import { tileKey, tileOf, tilesForRange } from '../utils/tileMath';

const MAX_CACHED_TILES = 60;

/**
 * @param {object} opts
 * @param {string} opts.documentId  Excel document UUID
 * @param {number} opts.sheetIndex  0-based sheet index (meta order)
 * @param {number} opts.tileRows    tile height from /meta (100)
 * @param {number} opts.tileCols    tile width from /meta (50)
 * @param {{rows:number, cols:number}} opts.sheetDims  current sheet extent
 */
export function useExcelTiles({ documentId, sheetIndex, tileRows, tileCols, sheetDims }) {
  const [tileVersion, setTileVersion] = useState(0);

  const lruRef = useRef(null);
  if (!lruRef.current) lruRef.current = createLru(MAX_CACHED_TILES);
  const inflightRef = useRef(new Map()); // tileKey -> AbortController

  // Callbacks read the latest identifiers here instead of closing over them.
  const ctxRef = useRef({});
  ctxRef.current = { documentId, sheetIndex, tileRows, tileCols, sheetDims };

  // Leaving a sheet/document (or unmounting) aborts everything in flight.
  // Old tiles stay in the LRU — keys embed document and sheet, so switching
  // back is instant and stale data can never be served.
  useEffect(() => {
    const inflight = inflightRef.current;
    return () => {
      for (const controller of inflight.values()) controller.abort();
      inflight.clear();
    };
  }, [documentId, sheetIndex]);

  /** Fetch every uncached tile intersecting a buffered 0-based grid range;
   *  abort in-flight fetches that left it. Called from onItemsRendered. */
  const requestRange = useCallback((range) => {
    const { documentId: docId, sheetIndex: sheet, tileRows: tRows, tileCols: tCols, sheetDims: dims } = ctxRef.current;
    if (!docId || sheet == null || !tRows || !tCols || !dims) return;

    const wanted = new Map();
    for (const { tr, tc } of tilesForRange(range, dims, tRows, tCols)) {
      wanted.set(tileKey(docId, sheet, tr, tc), { tr, tc });
    }

    for (const [key, controller] of inflightRef.current) {
      if (!wanted.has(key)) {
        controller.abort();
        inflightRef.current.delete(key);
      }
    }

    for (const [key, { tr, tc }] of wanted) {
      if (lruRef.current.has(key) || inflightRef.current.has(key)) continue;
      const controller = new AbortController();
      inflightRef.current.set(key, controller);
      getExcelTile(docId, { sheet, tr, tc }, controller.signal)
        .then((tile) => {
          if (inflightRef.current.get(key) !== controller) return; // superseded
          inflightRef.current.delete(key);
          lruRef.current.set(key, tile);
          setTileVersion((v) => v + 1);
        })
        .catch((err) => {
          if (inflightRef.current.get(key) === controller) {
            inflightRef.current.delete(key);
          }
          // Aborts are expected; real failures stay uncached so the next
          // onItemsRendered retries them (the skeleton persists meanwhile).
          if (!axios.isCancel(err)) {
            console.error('[useExcelTiles] tile fetch failed:', err);
          }
        });
    }
  }, []);

  const tileFor = (row, col) => {
    const { documentId: docId, sheetIndex: sheet, tileRows: tRows, tileCols: tCols } = ctxRef.current;
    const { tr, tc } = tileOf(row, col, tRows, tCols);
    return { key: tileKey(docId, sheet, tr, tc), tr, tc };
  };

  /** O(1) cell lookup, 1-based coords. '' for empty, undefined if not loaded. */
  const getCell = useCallback((row, col) => {
    const { tileRows: tRows, tileCols: tCols } = ctxRef.current;
    const { key, tr, tc } = tileFor(row, col);
    const tile = lruRef.current.get(key);
    if (!tile) return undefined;
    const value = tile.values[row - 1 - tr * tRows]?.[col - 1 - tc * tCols];
    return value == null ? '' : value; // trimmed arrays read as empty
  }, []);

  /** 'loaded' | 'pending' | 'unrequested' — drives skeleton rendering. */
  const getCellState = useCallback((row, col) => {
    const { key } = tileFor(row, col);
    if (lruRef.current.has(key)) return 'loaded';
    if (inflightRef.current.has(key)) return 'pending';
    return 'unrequested';
  }, []);

  /** The merge covering a cell (from its own tile's merge list), or null. */
  const getMergeAt = useCallback((row, col) => {
    const { key } = tileFor(row, col);
    const tile = lruRef.current.get(key);
    return tile ? mergeCovering(tile.merges, row, col) : null;
  }, []);

  /** Merges overlapping a 0-based grid range, deduped by anchor across all
   *  cached tiles that intersect it (for the overlay layer). */
  const getVisibleMerges = useCallback((range) => {
    const { documentId: docId, sheetIndex: sheet, tileRows: tRows, tileCols: tCols, sheetDims: dims } = ctxRef.current;
    if (!range || !dims || !tRows || !tCols) return [];
    const tiles = [];
    for (const { tr, tc } of tilesForRange(range, dims, tRows, tCols)) {
      const tile = lruRef.current.get(tileKey(docId, sheet, tr, tc));
      if (tile) tiles.push(tile);
    }
    return mergesIntersecting(collectMerges(tiles), range);
  }, []);

  return { getCell, getCellState, getMergeAt, getVisibleMerges, requestRange, tileVersion };
}
