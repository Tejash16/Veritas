// src/components/Viewer/ExcelViewer.jsx
import React, { useEffect, useMemo, useRef, useState, useCallback } from "react";
import { FixedSizeGrid as Grid } from "react-window";
import { ZoomIn, ZoomOut, ChevronLeft, ChevronRight, Table2 } from "lucide-react";
import { getExcelMeta } from "../../services/api";
import { useExcelTiles } from "../../hooks/useExcelTiles";

function colToLetter(col) {
  let letter = '';
  while (col > 0) {
    const remainder = (col - 1) % 26;
    letter = String.fromCharCode(65 + remainder) + letter;
    col = Math.floor((col - 1) / 26);
  }
  return letter;
}

function a1ToRC(a1) {
  const match = /^([A-Z]+)(\d+)$/i.exec(String(a1).toUpperCase());
  if (!match) return null;

  const letters = match[1];
  let col = 0;
  for (const ch of letters) {
    col = col * 26 + (ch.charCodeAt(0) - 64);
  }

  return { row: parseInt(match[2], 10), col };
}

export default function ExcelViewer({
  fileId,
  activeSheet,
  highlightedCells = [],
  onSheetChange,
  onSheetsLoaded,
  height = 600,
  width
}) {
  const [meta, setMeta] = useState([]);
  const [sheet, setSheet] = useState(activeSheet || "");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [zoom, setZoom] = useState(100);
  const [scrollPos, setScrollPos] = useState({ scrollLeft: 0, scrollTop: 0 });
  const [tilesLoaded, setTilesLoaded] = useState(false);
  const [sheetScrollPos, setSheetScrollPos] = useState(0);
  const [containerWidth, setContainerWidth] = useState(1000);

  const mainGridRef = useRef(null);
  const sheetContainerRef = useRef(null);
  const containerRef = useRef(null);

  const ROW_HEIGHT = Math.round(28 * (zoom / 100));
  const COL_WIDTH = Math.round(100 * (zoom / 100));
  const FONT_SIZE = Math.round(13 * (zoom / 100));
  const HEADER_SIZE = 30;
  const FOOTER_HEIGHT = 40;
  const BUFFER_ROWS = 100;
  const BUFFER_COLS = 26;

  const dims = useMemo(() => {
    const s = meta.find((x) => x.name === sheet);
    return {
      rows: (s?.rows || 1) + BUFFER_ROWS,
      cols: (s?.cols || 1) + BUFFER_COLS
    };
  }, [meta, sheet]);

  const { fetchTile, getCell, tileRows, tileCols, clearCache } = useExcelTiles(fileId);

  // Auto-detect container width for responsive behavior
  useEffect(() => {
    const updateWidth = () => {
      if (containerRef.current) {
        const newWidth = containerRef.current.offsetWidth;
        if (newWidth > 0) {
          setContainerWidth(newWidth);
        }
      }
    };

    updateWidth();
    window.addEventListener('resize', updateWidth);
    return () => window.removeEventListener('resize', updateWidth);
  }, []);

  // Use provided width or auto-detected container width
  const effectiveWidth = width || containerWidth;

  const highlightedCellsSet = useMemo(() => {
    const set = new Set();

    highlightedCells.forEach(({ sheet: cellSheet, cell }) => {
      if (cellSheet !== sheet) return;
      const parsed = a1ToRC(cell);
      if (!parsed) {
        // console.warn(`[ExcelViewer] Invalid cell reference: ${cell}`);
        return;
      }
      set.add(cell.toUpperCase());
    });

    return set;
  }, [highlightedCells, sheet]);

  useEffect(() => {
    if (!fileId) return;

    setLoading(true);
    setError(null);

    getExcelMeta(fileId)
      .then((data) => {
        // console.log('[ExcelViewer] Loaded meta:', data);
        const sheets = data.sheets || [];
        setMeta(sheets);

        // Notify parent component of loaded sheets
        if (onSheetsLoaded && sheets.length > 0) {
          onSheetsLoaded(sheets.map(s => s.name));
        }

        if (!sheet && sheets.length > 0) {
          const firstSheet = activeSheet || sheets[0].name;
          setSheet(firstSheet);
        }

        setLoading(false);
      })
      .catch((err) => {
        // console.error("[ExcelViewer] Failed to load Excel metadata:", err);
        setError("Failed to load Excel file");
        setLoading(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileId]);

  useEffect(() => {
    if (!activeSheet) return;

    const sheetExists = meta.some(s => s.name === activeSheet);
    if (!sheetExists) {
      // console.warn(`[ExcelViewer] Sheet "${activeSheet}" not found in meta. Available:`, meta.map(s => s.name));
      return;
    }

    if (sheet !== activeSheet) {
      // console.log('[ExcelViewer] Switching to sheet:', activeSheet);
      setSheet(activeSheet);
      setTilesLoaded(false);
      clearCache();
      onSheetChange?.(activeSheet);
    }
  }, [activeSheet, meta]);

  useEffect(() => {
    if (!sheet || tilesLoaded || !meta.length) return;

    const preloadVisibleTiles = async () => {
      const gridHeight = height - HEADER_SIZE - FOOTER_HEIGHT;
      const gridWidth = effectiveWidth - HEADER_SIZE;
      const visibleRows = Math.ceil(gridHeight / ROW_HEIGHT) + 5;
      const visibleCols = Math.ceil(gridWidth / COL_WIDTH) + 5;

      const promises = [];
      for (let r = 0; r < Math.min(visibleRows, dims.rows); r += tileRows) {
        for (let c = 0; c < Math.min(visibleCols, dims.cols); c += tileCols) {
          promises.push(fetchTile(sheet, r + 1, c + 1).catch(() => null));
        }
      }

      try {
        await Promise.allSettled(promises);
        setTilesLoaded(true);
      } catch (err) {
        // console.error('[ExcelViewer] Preload failed:', err);
        setTilesLoaded(true);
      }
    };

    const timer = setTimeout(preloadVisibleTiles, 100);
    return () => clearTimeout(timer);
  }, [sheet, height, effectiveWidth, ROW_HEIGHT, COL_WIDTH, meta, tilesLoaded]);

  useEffect(() => {
    if (highlightedCells.length === 0 || !mainGridRef.current || !tilesLoaded) return;

    const cellToScroll = highlightedCells.find(c => c.sheet === sheet);
    if (!cellToScroll) return;

    const parsed = a1ToRC(cellToScroll.cell);
    if (!parsed) return;

    const { row, col } = parsed;
    const rowIdx = row - 1;
    const colIdx = col - 1;

    if (rowIdx < 0 || rowIdx >= dims.rows || colIdx < 0 || colIdx >= dims.cols) return;

    setTimeout(() => {
      if (mainGridRef.current) {
        try {
          const outer = mainGridRef.current._outerRef;
          const targetTop = rowIdx * ROW_HEIGHT - Math.max(0, (outer.clientHeight) / 2 - ROW_HEIGHT / 2);
          const targetLeft = colIdx * COL_WIDTH - Math.max(0, (outer.clientWidth) / 2 - COL_WIDTH / 2);

          mainGridRef.current.scrollTo({
            scrollTop: Math.max(0, targetTop),
            scrollLeft: Math.max(0, targetLeft)
          });
        } catch (err) {
          // console.error('[ExcelViewer] Scroll failed:', err);
        }
      }
    }, 200);
  }, [highlightedCells, sheet, zoom, tilesLoaded]);

  const handleScroll = useCallback(({ scrollLeft, scrollTop }) => {
    setScrollPos({ scrollLeft, scrollTop });
  }, []);

  const Cell = useCallback(({ columnIndex, rowIndex, style }) => {
    const r = rowIndex + 1;
    const c = columnIndex + 1;
    const cellRef = `${colToLetter(c)}${r}`;

    const val = getCell(sheet, r, c);
    const isHighlighted = highlightedCellsSet.has(cellRef);

    const isNumber = val != null && !isNaN(val) && val !== '';
    const cellClass = isNumber ? 'justify-end' : 'justify-start';

    return (
      <div
        style={{
          ...style,
          fontSize: `${FONT_SIZE}px`,
          lineHeight: `${ROW_HEIGHT - 4}px`
        }}
        className={`border-r border-b border-gray-300 flex items-center px-2 ${cellClass} ${isHighlighted
            ? "bg-yellow-200 ring-2 ring-inset ring-blue-600 font-bold"
            : "bg-white hover:bg-gray-50"
          }`}
        title={val != null ? String(val) : ""}
      >
        <div className="truncate w-full">
          {val != null ? String(val) : ""}
        </div>
      </div>
    );
  }, [sheet, FONT_SIZE, ROW_HEIGHT, highlightedCellsSet, getCell]);

  const handleZoomIn = () => setZoom(Math.min(200, zoom + 10));
  const handleZoomOut = () => setZoom(Math.max(50, zoom - 10));
  const handleZoomReset = () => setZoom(100);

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
            <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600 mx-auto mb-3"></div>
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
            <p className="text-sm text-red-600 font-semibold">{error}</p>
            <p className="text-xs text-gray-500 mt-2">Please try refreshing or selecting a different file</p>
          </div>
        </div>
      </div>
    );
  }

  const gridHeight = height - HEADER_SIZE - FOOTER_HEIGHT;
  const gridWidth = effectiveWidth - HEADER_SIZE;

  return (
    <div ref={containerRef} className="flex flex-col bg-white overflow-hidden w-full" style={{ height, overflow: 'hidden' }}>
      {/* Header with zoom controls */}
      <div className="flex items-center justify-between gap-3 px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
        <div className="flex items-center gap-3 flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <div className="flex-shrink-0 w-8 h-8 bg-green-100 rounded-lg flex items-center justify-center">
              <Table2 className="h-4 w-4 text-green-600" />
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
      <div className="relative bg-gray-200 w-full" style={{ height: height - FOOTER_HEIGHT, overflow: 'hidden' }}>
        <div style={{ position: 'absolute', width: HEADER_SIZE, height: HEADER_SIZE, top: 0, left: 0, zIndex: 30 }} className="bg-gray-100 border-r border-b border-gray-300" />

        <div style={{ position: 'absolute', top: 0, left: HEADER_SIZE, width: gridWidth, height: HEADER_SIZE, zIndex: 20, overflow: 'hidden', backgroundColor: '#f3f4f6' }}>
          <div style={{ transform: `translateX(-${scrollPos.scrollLeft}px)`, width: dims.cols * COL_WIDTH }}>
            <div style={{ display: 'flex' }}>
              {Array.from({ length: dims.cols }, (_, i) => (
                <div key={i} style={{ width: COL_WIDTH, height: HEADER_SIZE, fontSize: '11px' }} className="flex items-center justify-center bg-gray-100 border-r border-b border-gray-300 font-semibold text-gray-700 flex-shrink-0">
                  {colToLetter(i + 1)}
                </div>
              ))}
            </div>
          </div>
        </div>

        <div style={{ position: 'absolute', top: HEADER_SIZE, left: 0, width: HEADER_SIZE, height: gridHeight, zIndex: 20, overflow: 'hidden', backgroundColor: '#f3f4f6' }}>
          <div style={{ transform: `translateY(-${scrollPos.scrollTop}px)`, height: dims.rows * ROW_HEIGHT }}>
            {Array.from({ length: dims.rows }, (_, i) => (
              <div key={i} style={{ width: HEADER_SIZE, height: ROW_HEIGHT, fontSize: '11px' }} className="flex items-center justify-center bg-gray-100 border-r border-b border-gray-300 font-semibold text-gray-700">
                {i + 1}
              </div>
            ))}
          </div>
        </div>

        <div style={{ position: 'absolute', top: HEADER_SIZE, left: HEADER_SIZE, width: gridWidth, height: gridHeight, zIndex: 10 }}>
          <Grid
            ref={mainGridRef}
            columnCount={dims.cols}
            columnWidth={COL_WIDTH}
            height={gridHeight}
            rowCount={dims.rows}
            rowHeight={ROW_HEIGHT}
            width={gridWidth}
            onScroll={handleScroll}
            overscanRowCount={5}
            overscanColumnCount={5}
            itemKey={({ columnIndex, rowIndex }) => `${sheet}-${rowIndex}-${columnIndex}`}
          >
            {Cell}
          </Grid>
        </div>
      </div>

      {/* Footer with sheet tabs */}
      <div className="border-t border-gray-200 bg-gradient-to-r from-gray-50 to-white" style={{ height: FOOTER_HEIGHT }}>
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
            {meta.map((s) => (
              <button
                key={s.name}
                onClick={() => {
                  setSheet(s.name);
                  setTilesLoaded(false);
                  clearCache();
                  onSheetChange?.(s.name);
                }}
                className={`px-4 py-2 text-xs font-medium whitespace-nowrap transition-all duration-200 rounded-md ${s.name === sheet
                    ? "bg-blue-600 text-white font-semibold shadow-md"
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