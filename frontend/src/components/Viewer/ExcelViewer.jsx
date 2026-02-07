// src/components/Viewer/ExcelViewer.jsx
//
// On-demand tiled Excel viewer (Phase 7). The grid is the only scroll owner:
// its onScroll drives the two virtualized header lists imperatively (they have
// overflow:hidden and no handlers, so no feedback loop is possible), and its
// onItemsRendered fetches the tiles intersecting the viewport plus a one-tile
// buffer. Sheet identity is name-based at the prop boundary (activeSheet,
// highlightedCells, onSheetsLoaded — unchanged contract) and index-based below.
import React, { forwardRef, memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FixedSizeGrid as Grid, FixedSizeList as List, areEqual } from "react-window";
import { ZoomIn, ZoomOut, ChevronLeft, ChevronRight, Table2 } from "lucide-react";
import { getExcelTileMeta } from "../../services/api";
import { useExcelTiles } from "../../hooks/useExcelTiles";
import { a1ToRC, colToLetter } from "../../utils/cellRefs";
import { expandRange } from "../../utils/tileMath";
import { mergeAnchorKey } from "../../utils/merges";

const HEADER_SIZE = 30;
const FOOTER_HEIGHT = 40;

const headerCellClass =
  "flex items-center justify-center bg-gray-100 border-r border-b border-gray-300 font-semibold text-gray-700";

const ColHeaderCell = memo(({ index, style }) => (
  <div style={{ ...style, fontSize: "11px" }} className={headerCellClass}>
    {colToLetter(index + 1)}
  </div>
));

const RowHeaderCell = memo(({ index, style }) => (
  <div style={{ ...style, fontSize: "11px" }} className={headerCellClass}>
    {index + 1}
  </div>
));

// Rendered for every mounted grid cell. All inputs arrive via itemData, so
// tile arrivals (tileVersion bumps) re-render exactly the mounted cells.
const CellRenderer = memo(function CellRenderer({ columnIndex, rowIndex, style, data }) {
  const { getCell, getCellState, getMergeAt, highlightedCellsSet, fontSize, rowHeight, dims } = data;
  const r = rowIndex + 1;
  const c = columnIndex + 1;
  const cellStyle = { ...style, fontSize: `${fontSize}px`, lineHeight: `${rowHeight - 4}px` };

  // Beyond the used range: plain empty cell, no skeleton and no tile behind it
  // (the padded extent exists so the sheet scrolls like real Excel).
  if (r > dims.rows || c > dims.cols) {
    return <div style={cellStyle} className="border-r border-b border-gray-300 bg-white" />;
  }

  if (getCellState(r, c) !== "loaded") {
    return (
      <div style={cellStyle} className="border-r border-b border-gray-300 bg-white flex items-center px-2">
        <div className="animate-pulse bg-gray-200 rounded h-3 w-3/4" />
      </div>
    );
  }

  const cellRef = `${colToLetter(c)}${r}`;
  const isHighlighted = highlightedCellsSet.has(cellRef);

  if (getMergeAt(r, c)) {
    // The merge overlay draws the anchor value once across the whole rect;
    // covered cells (anchor included) stay blank underneath it.
    return (
      <div
        style={cellStyle}
        className={`border-r border-b border-gray-300 ${isHighlighted ? "bg-warning-200" : "bg-white"}`}
      />
    );
  }

  const val = getCell(r, c);
  const isNumber = val != null && !isNaN(val) && val !== "";
  const cellClass = isNumber ? "justify-end" : "justify-start";

  return (
    <div
      style={cellStyle}
      className={`border-r border-b border-gray-300 flex items-center px-2 ${cellClass} ${isHighlighted
          ? "bg-warning-200 ring-2 ring-inset ring-brand-600 font-bold"
          : "bg-white hover:bg-gray-50"
        }`}
      title={val != null ? String(val) : ""}
    >
      <div className="truncate w-full">
        {val != null ? String(val) : ""}
      </div>
    </div>
  );
}, areEqual);

export default function ExcelViewer({
  fileId,
  activeSheet,
  highlightedCells = [],
  onSheetChange,
  onSheetsLoaded,
}) {
  const [meta, setMeta] = useState(null); // { tile_rows, tile_cols, sheets: [{name, rows, cols}] }
  const [sheetIndex, setSheetIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [zoom, setZoom] = useState(100);
  const [sheetScrollPos, setSheetScrollPos] = useState(0);
  const [gridAreaSize, setGridAreaSize] = useState({ width: 0, height: 0 });

  const gridRef = useRef(null);
  const colHeaderRef = useRef(null);
  const rowHeaderRef = useRef(null);
  const sheetContainerRef = useRef(null);
  const resizeObserverRef = useRef(null);
  const visibleRangeRef = useRef(null); // buffered 0-based grid range, read by the merge overlay

  // Measure the grid area with a ResizeObserver attached via callback ref, so
  // it works no matter which render branch mounts first and tracks panel
  // resizes (including entering/leaving fullscreen) with no extra wiring.
  const gridAreaRef = useCallback((node) => {
    resizeObserverRef.current?.disconnect();
    resizeObserverRef.current = null;
    if (!node) return;
    const measure = () => {
      const { clientWidth: w, clientHeight: h } = node;
      setGridAreaSize((prev) => (prev.width === w && prev.height === h ? prev : { width: w, height: h }));
    };
    measure();
    resizeObserverRef.current = new ResizeObserver(measure);
    resizeObserverRef.current.observe(node);
  }, []);

  const ROW_HEIGHT = Math.round(28 * (zoom / 100));
  const COL_WIDTH = Math.round(100 * (zoom / 100));
  const FONT_SIZE = Math.round(13 * (zoom / 100));

  const sheets = useMemo(() => meta?.sheets || [], [meta]);
  const sheetName = sheets[sheetIndex]?.name || "";

  const dims = useMemo(() => {
    const s = sheets[sheetIndex];
    return { rows: s?.rows || 1, cols: s?.cols || 1 };
  }, [sheets, sheetIndex]);

  const { getCell, getCellState, getMergeAt, getVisibleMerges, requestRange, tileVersion } =
    useExcelTiles({
      documentId: fileId,
      sheetIndex,
      tileRows: meta?.tile_rows,
      tileCols: meta?.tile_cols,
      sheetDims: dims,
    });

  const highlightedCellsSet = useMemo(() => {
    const set = new Set();
    highlightedCells.forEach(({ sheet: cellSheet, cell }) => {
      if (cellSheet !== sheetName) return;
      if (!a1ToRC(cell)) return;
      set.add(cell.toUpperCase());
    });
    return set;
  }, [highlightedCells, sheetName]);

  // Load tile meta (also triggers the server's lazy tile build for old sessions)
  useEffect(() => {
    if (!fileId) return;
    let cancelled = false;

    setLoading(true);
    setError(null);
    setMeta(null);
    setSheetIndex(0);

    getExcelTileMeta(fileId)
      .then((data) => {
        if (cancelled) return;
        setMeta(data);
        if (onSheetsLoaded && data.sheets?.length > 0) {
          onSheetsLoaded(data.sheets.map((s) => s.name));
        }
        setLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        setError("Failed to load Excel file");
        setLoading(false);
      });

    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileId]);

  // activeSheet prop (a NAME, canonical casing) -> internal index
  useEffect(() => {
    if (!activeSheet || !meta) return;
    const idx = meta.sheets.findIndex((s) => s.name === activeSheet);
    if (idx >= 0 && idx !== sheetIndex) {
      setSheetIndex(idx);
      onSheetChange?.(activeSheet);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSheet, meta]);

  // Jump to the first highlighted cell on this sheet. Public API, no data
  // gate: the scroll fires onItemsRendered, which fetches the target's tiles;
  // the highlight ring is coordinate-based and shows immediately. hasGridSize
  // re-runs it once the grid area is measured (the grid doesn't exist before
  // that, so an early call would be lost); it stays true across resizes.
  const hasGridSize = gridAreaSize.width > 0 && gridAreaSize.height > 0;
  useEffect(() => {
    if (!meta || !hasGridSize || highlightedCells.length === 0) return;
    const target = highlightedCells.find((c) => c.sheet === sheetName);
    if (!target) return;
    const rc = a1ToRC(target.cell);
    if (!rc) return;
    gridRef.current?.scrollToItem({
      rowIndex: Math.min(rc.row - 1, dims.rows - 1),
      columnIndex: Math.min(rc.col - 1, dims.cols - 1),
      align: "center",
    });
  }, [highlightedCells, sheetName, meta, zoom, dims, hasGridSize]);

  // One-way header sync: no state updates, so scrolling never re-renders the
  // viewer root — each header list repaints only its own ~40 virtual items.
  const handleScroll = useCallback(({ scrollLeft, scrollTop }) => {
    colHeaderRef.current?.scrollTo(scrollLeft);
    rowHeaderRef.current?.scrollTo(scrollTop);
  }, []);

  const handleItemsRendered = useCallback(({
    visibleRowStartIndex, visibleRowStopIndex,
    visibleColumnStartIndex, visibleColumnStopIndex,
  }) => {
    const m = meta;
    if (!m) return;
    const visible = {
      rowStart: visibleRowStartIndex,
      rowStop: visibleRowStopIndex,
      colStart: visibleColumnStartIndex,
      colStop: visibleColumnStopIndex,
    };
    const buffered = expandRange(visible, m.tile_rows, m.tile_cols, dims);
    visibleRangeRef.current = buffered;
    // Visible range goes along so on-screen tiles are fetched before buffer.
    requestRange(buffered, visible);
  }, [meta, dims, requestRange]);

  const itemData = useMemo(() => ({
    tileVersion, // re-renders mounted cells when a tile arrives
    getCell,
    getCellState,
    getMergeAt,
    highlightedCellsSet,
    fontSize: FONT_SIZE,
    rowHeight: ROW_HEIGHT,
    dims, // used range — cells beyond it render empty, no tile fetch
  }), [tileVersion, getCell, getCellState, getMergeAt, highlightedCellsSet, FONT_SIZE, ROW_HEIGHT, dims]);

  // Merge overlays: one absolutely-positioned div per visible merge, deduped
  // by anchor, drawn above the (blanked) covered cells. Stable component
  // identity; fresh data is read from refs on every grid render.
  const overlayCtxRef = useRef({});
  overlayCtxRef.current = {
    getVisibleMerges,
    rowHeight: ROW_HEIGHT,
    colWidth: COL_WIDTH,
    fontSize: FONT_SIZE,
    highlightedCellsSet,
  };
  const InnerWithMergeOverlays = useMemo(() => forwardRef(function Inner({ children, ...rest }, ref) {
    const { getVisibleMerges, rowHeight, colWidth, fontSize, highlightedCellsSet } = overlayCtxRef.current;
    const merges = getVisibleMerges(visibleRangeRef.current) || [];
    return (
      <div ref={ref} {...rest}>
        {children}
        {merges.map((m) => {
          const anchorRef = `${colToLetter(m[1])}${m[0]}`;
          const isHighlighted = highlightedCellsSet.has(anchorRef);
          return (
            <div
              key={mergeAnchorKey(m)}
              style={{
                position: "absolute",
                top: (m[0] - 1) * rowHeight,
                left: (m[1] - 1) * colWidth,
                width: (m[3] - m[1] + 1) * colWidth,
                height: (m[2] - m[0] + 1) * rowHeight,
                fontSize: `${fontSize}px`,
              }}
              className={`border-r border-b border-gray-300 flex items-center px-2 ${isHighlighted
                  ? "bg-warning-200 ring-2 ring-inset ring-brand-600 font-bold"
                  : "bg-white"
                }`}
              title={m[4] != null ? String(m[4]) : ""}
            >
              <div className="truncate w-full">{m[4] != null ? String(m[4]) : ""}</div>
            </div>
          );
        })}
      </div>
    );
  }), []);

  const handleZoomIn = () => setZoom(Math.min(200, zoom + 10));
  const handleZoomOut = () => setZoom(Math.max(50, zoom - 10));
  const handleZoomReset = () => setZoom(100);

  const selectSheet = (index) => {
    if (index === sheetIndex) return;
    setSheetIndex(index);
    onSheetChange?.(sheets[index]?.name);
  };

  const scrollSheetTabs = (direction) => {
    if (!sheetContainerRef.current) return;
    const scrollAmount = 200;
    const newScroll = sheetScrollPos + (direction === 'left' ? -scrollAmount : scrollAmount);
    const maxScroll = sheetContainerRef.current.scrollWidth - sheetContainerRef.current.clientWidth;
    const clampedScroll = Math.max(0, Math.min(newScroll, maxScroll));
    setSheetScrollPos(clampedScroll);
    sheetContainerRef.current.scrollLeft = clampedScroll;
  };

  if (loading) {
    return (
      <div className="flex flex-col bg-white h-full">
        <div className="flex items-center justify-center flex-1 min-h-[400px]">
          <div className="text-center">
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-brand-600 mx-auto mb-3"></div>
            <p className="text-sm text-gray-600">Loading Excel data...</p>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col bg-white h-full">
        <div className="flex items-center justify-center flex-1 min-h-[400px]">
          <div className="text-center">
            <p className="text-sm text-error-600 font-semibold">{error}</p>
            <p className="text-xs text-gray-500 mt-2">Please try refreshing or selecting a different file</p>
          </div>
        </div>
      </div>
    );
  }

  const gridHeight = Math.max(0, gridAreaSize.height - HEADER_SIZE);
  const gridWidth = Math.max(0, gridAreaSize.width - HEADER_SIZE);
  // Padded extent: always fill the viewport (even for tiny sheets) and let the
  // user scroll a generous distance past the data, like real Excel. Fetches
  // stay clamped to the used range (tilesForRange), so the padding is free.
  const renderRows = Math.max(dims.rows, Math.ceil(gridHeight / Math.max(1, ROW_HEIGHT))) + 50;
  const renderCols = Math.max(dims.cols, Math.ceil(gridWidth / Math.max(1, COL_WIDTH))) + 15;
  // Remount grid + headers on sheet/zoom change: resets scroll to the origin
  // and flushes react-window's cached item styles.
  const gridKey = `${sheetIndex}-${zoom}`;

  return (
    <div className="flex flex-col bg-white overflow-hidden w-full h-full">
      {/* Header with zoom controls */}
      <div className="flex-shrink-0 flex items-center justify-between gap-3 px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
        <div className="flex items-center gap-3 flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <div className="flex-shrink-0 w-8 h-8 bg-success-100 rounded-lg flex items-center justify-center">
              <Table2 className="h-4 w-4 text-success-600" />
            </div>
            <div>
              <div className="text-sm font-semibold text-gray-900 uppercase tracking-wide">
                Excel Source
              </div>
              {highlightedCells.length > 0 && (
                <div className="text-xs text-gray-600 font-mono">
                  {highlightedCells.map(c => `${c.cell}`).join(', ')}
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <div className="flex items-center gap-1 bg-white border border-gray-200 rounded-lg p-1">
            <button
              onClick={handleZoomOut}
              className="p-1.5 hover:bg-gray-100 rounded-md transition-colors duration-150"
              title="Zoom out"
            >
              <ZoomOut className="h-4 w-4 text-gray-600" />
            </button>
            <button
              onClick={handleZoomReset}
              className="px-3 py-1.5 hover:bg-gray-100 rounded-md text-xs font-semibold text-gray-700 transition-colors duration-150 min-w-[50px]"
              title="Reset zoom"
            >
              {zoom}%
            </button>
            <button
              onClick={handleZoomIn}
              className="p-1.5 hover:bg-gray-100 rounded-md transition-colors duration-150"
              title="Zoom in"
            >
              <ZoomIn className="h-4 w-4 text-gray-600" />
            </button>
          </div>
        </div>
      </div>

      {/* Grid */}
      <div ref={gridAreaRef} className="relative bg-white w-full flex-1 min-h-0 overflow-hidden">
        {gridWidth > 0 && gridHeight > 0 && (
          <>
            <div style={{ position: 'absolute', width: HEADER_SIZE, height: HEADER_SIZE, top: 0, left: 0, zIndex: 30 }} className="bg-gray-100 border-r border-b border-gray-300" />

            {/* Column letters — virtualized, scrolled imperatively by the grid */}
            <div style={{ position: 'absolute', top: 0, left: HEADER_SIZE, width: gridWidth, height: HEADER_SIZE, zIndex: 20, backgroundColor: '#f3f4f6' }}>
              <List
                key={`col-${gridKey}`}
                ref={colHeaderRef}
                layout="horizontal"
                height={HEADER_SIZE}
                width={gridWidth}
                itemCount={renderCols}
                itemSize={COL_WIDTH}
                style={{ overflow: 'hidden' }}
              >
                {ColHeaderCell}
              </List>
            </div>

            {/* Row numbers — virtualized, scrolled imperatively by the grid */}
            <div style={{ position: 'absolute', top: HEADER_SIZE, left: 0, width: HEADER_SIZE, height: gridHeight, zIndex: 20, backgroundColor: '#f3f4f6' }}>
              <List
                key={`row-${gridKey}`}
                ref={rowHeaderRef}
                height={gridHeight}
                width={HEADER_SIZE}
                itemCount={renderRows}
                itemSize={ROW_HEIGHT}
                style={{ overflow: 'hidden' }}
              >
                {RowHeaderCell}
              </List>
            </div>

            <div style={{ position: 'absolute', top: HEADER_SIZE, left: HEADER_SIZE, width: gridWidth, height: gridHeight, zIndex: 10 }}>
              <Grid
                key={gridKey}
                ref={gridRef}
                columnCount={renderCols}
                columnWidth={COL_WIDTH}
                height={gridHeight}
                rowCount={renderRows}
                rowHeight={ROW_HEIGHT}
                width={gridWidth}
                onScroll={handleScroll}
                onItemsRendered={handleItemsRendered}
                overscanRowCount={5}
                overscanColumnCount={3}
                itemData={itemData}
                innerElementType={InnerWithMergeOverlays}
              >
                {CellRenderer}
              </Grid>
            </div>
          </>
        )}
      </div>

      {/* Footer with sheet tabs */}
      <div className="flex-shrink-0 border-t border-gray-200 bg-gradient-to-r from-gray-50 to-white" style={{ height: FOOTER_HEIGHT }}>
        <div className="flex items-center h-full px-4">
          {/* Navigation arrows */}
          <div className="flex items-center gap-1 mr-3">
            <button
              onClick={() => scrollSheetTabs('left')}
              className="p-1.5 hover:bg-white hover:shadow-sm rounded-md transition-all duration-150 border border-transparent hover:border-gray-200"
              title="Scroll left"
            >
              <ChevronLeft className="h-3.5 w-3.5 text-gray-600" />
            </button>
            <button
              onClick={() => scrollSheetTabs('right')}
              className="p-1.5 hover:bg-white hover:shadow-sm rounded-md transition-all duration-150 border border-transparent hover:border-gray-200"
              title="Scroll right"
            >
              <ChevronRight className="h-3.5 w-3.5 text-gray-600" />
            </button>
          </div>

          {/* Vertical separator */}
          <div className="h-6 w-px bg-gray-300 mr-3"></div>

          {/* Sheet tabs container */}
          <div
            ref={sheetContainerRef}
            className="flex-1 flex gap-1 overflow-x-auto scrollbar-hide"
            style={{
              scrollBehavior: 'smooth',
              scrollbarWidth: 'none',
              msOverflowStyle: 'none',
              overflowY: 'hidden'
            }}
          >
            {sheets.map((s, index) => (
              <button
                key={s.name}
                onClick={() => selectSheet(index)}
                className={`px-4 py-2 text-xs font-medium whitespace-nowrap transition-all duration-200 rounded-md ${index === sheetIndex
                    ? "bg-brand-600 text-white font-semibold shadow-md"
                    : "bg-white text-gray-700 hover:bg-gray-100 hover:text-gray-900 border border-gray-200"
                  }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
