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
const MAX_TILE_RETRIES = 3;
const RETRY_BASE_MS = 1000;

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
  const failCountsRef = useRef(new Map()); // tileKey -> consecutive failures
  const retryTimersRef = useRef(new Map()); // tileKey -> timeout id
  const lastRequestRef = useRef(null); // last { range, visibleRange } args

  // Callbacks read the latest identifiers here instead of closing over them.
  const ctxRef = useRef({});
  ctxRef.current = { documentId, sheetIndex, tileRows, tileCols, sheetDims };

  // Leaving a sheet/document (or unmounting) aborts everything in flight and
  // cancels pending failure retries. Old tiles stay in the LRU — keys embed
  // document and sheet, so switching back is instant and stale data can never
  // be served.
  useEffect(() => {
    const inflight = inflightRef.current;
    const retryTimers = retryTimersRef.current;
    return () => {
      for (const controller of inflight.values()) controller.abort();
      inflight.clear();
      for (const timer of retryTimers.values()) clearTimeout(timer);
      retryTimers.clear();
    };
  }, [documentId, sheetIndex]);

  /** Fetch every uncached tile intersecting a buffered 0-based grid range;
   *  abort in-flight fetches that left it. Called from onItemsRendered.
   *  visibleRange (the unbuffered viewport, optional) is dispatched first so
   *  on-screen tiles never queue behind buffer tiles in the browser's
   *  per-host connection limit. */
  const requestRange = useCallback((range, visibleRange) => {
    const { documentId: docId, sheetIndex: sheet, tileRows: tRows, tileCols: tCols, sheetDims: dims } = ctxRef.current;
    if (!docId || sheet == null || !tRows || !tCols || !dims) return;
    lastRequestRef.current = { range, visibleRange };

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

    let entries = [...wanted.entries()];
    if (visibleRange) {
      const visibleKeys = new Set(
        tilesForRange(visibleRange, dims, tRows, tCols)
          .map(({ tr, tc }) => tileKey(docId, sheet, tr, tc)),
      );
      // Stable partition: visible tiles first, buffer tiles after.
      entries = [
        ...entries.filter(([key]) => visibleKeys.has(key)),
        ...entries.filter(([key]) => !visibleKeys.has(key)),
      ];
    }

    for (const [key, { tr, tc }] of entries) {
      if (lruRef.current.has(key) || inflightRef.current.has(key)) continue;
      const controller = new AbortController();
      inflightRef.current.set(key, controller);
      getExcelTile(docId, { sheet, tr, tc }, controller.signal)
        .then((tile) => {
          if (inflightRef.current.get(key) !== controller) return; // superseded
          inflightRef.current.delete(key);
          failCountsRef.current.delete(key);
          lruRef.current.set(key, tile);
          setTileVersion((v) => v + 1);
        })
        .catch((err) => {
          if (inflightRef.current.get(key) === controller) {
            inflightRef.current.delete(key);
          }
          if (axios.isCancel(err)) return; // aborts are expected
          console.error('[useExcelTiles] tile fetch failed:', err);
          // Failures stay uncached; re-request the last range after a backoff
          // so skeletons recover even if the user never scrolls (scrolling
          // still retries sooner via onItemsRendered). Cached/in-flight tiles
          // are skipped above, so the retry only refetches what's missing.
          const fails = (failCountsRef.current.get(key) || 0) + 1;
          failCountsRef.current.set(key, fails);
          if (fails <= MAX_TILE_RETRIES && !retryTimersRef.current.has(key)) {
            const timer = setTimeout(() => {
              retryTimersRef.current.delete(key);
              const last = lastRequestRef.current;
              if (last) requestRange(last.range, last.visibleRange);
            }, RETRY_BASE_MS * 2 ** (fails - 1));
            retryTimersRef.current.set(key, timer);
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
