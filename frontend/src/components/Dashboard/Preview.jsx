// src/components/Dashboard/Preview.jsx
import React, { useState, useEffect, useRef } from 'react';
import { CheckCircle2, XCircle, FileText, Table2, TrendingUp, Search, Maximize2, Minimize2 } from 'lucide-react';
import ExcelViewer from '../Viewer/ExcelViewer';
import apiService from '../../services/api';
import { parseMultipleCells, parseMultipleSheets } from '../../utils/cellRefs';

const Preview = ({ preview, sessionId }) => {
  const [active, setActive] = useState(null);
  const [excelFileId, setExcelFileId] = useState(null);
  const [availableSheets, setAvailableSheets] = useState([]);
  const [defaultSheet, setDefaultSheet] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [pageFilter, setPageFilter] = useState('all');
  const [pageDropdownOpen, setPageDropdownOpen] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);
  const pageDropdownRef = useRef(null);

  // Fullscreen mode: Escape closes, page behind doesn't scroll.
  useEffect(() => {
    if (!isExpanded) return;
    const handleKey = (event) => {
      if (event.key === 'Escape') setIsExpanded(false);
    };
    window.addEventListener('keydown', handleKey);
    document.body.classList.add('overflow-hidden');
    return () => {
      window.removeEventListener('keydown', handleKey);
      document.body.classList.remove('overflow-hidden');
    };
  }, [isExpanded]);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (pageDropdownRef.current && !pageDropdownRef.current.contains(event.target)) {
        setPageDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const transformedValues = React.useMemo(() => {
    if (!preview || !Array.isArray(preview)) {
      return [];
    }

    const statusCounts = {
      matched: 0,
      mismatched: 0,
      unverifiable: 0,
      other: 0
    };

    preview.forEach(item => {
      const status = item.validation_status?.toLowerCase();
      if (status === 'matched') statusCounts.matched++;
      else if (status === 'mismatched') statusCounts.mismatched++;
      else if (status === 'unverifiable') statusCounts.unverifiable++;
      else statusCounts.other++;
    });

    const values = preview
      .filter(result => {
        const status = result.validation_status?.toLowerCase();
        const shouldInclude = status === 'matched' || status === 'mismatched';
        return shouldInclude;
      })
      .map((result, index) => {
        const excelMatch = result.excel_match || {};

        const rawSheetName = excelMatch.Source_Sheet || '';
        const rawCellRef = excelMatch.Excel_Cell_used_for_match || '';

        // Parse cells first: a qualified ref ("Sheet1!B5") can carry the sheet
        // when Source_Sheet is empty.
        const cellInfo = parseMultipleCells(rawCellRef);
        const sheetInfo = parseMultipleSheets(
          rawSheetName || cellInfo.embeddedSheets,
          availableSheets
        );

        // Determine if this item can be clicked (all data is valid)
        const canHighlight =
          sheetInfo.sheets.length === 1 &&
          sheetInfo.allValid &&
          cellInfo.validCells.length > 0 &&
          !cellInfo.hasInvalidFormat;

        // Highlight with the canonical sheet name (the viewer compares exactly),
        // falling back to the raw text for display when no sheet matched
        const primarySheet = sheetInfo.validSheets.length > 0
          ? sheetInfo.validSheets[0]
          : (sheetInfo.sheets.length > 0 ? sheetInfo.sheets[0] : '');

        return {
          id: result.pdf_value_id || `value_${index}`,
          display: result.pdf_value || '',
          status: result.validation_status || 'unverified',
          confidence: result.confidence || 0,
          page: result.page || 1,

          // Sheet information
          sheet: primarySheet,
          rawSheetName: rawSheetName,
          sheetInfo: sheetInfo,

          // Cell information
          cells: cellInfo.validCells,
          allCells: cellInfo.allCells,
          cellsDisplay: cellInfo.allCells.join(', '),
          rawCellRef: rawCellRef,
          hasInvalidCellFormat: cellInfo.hasInvalidFormat,

          // Clickability
          canHighlight: canHighlight,

          // Other data
          context: result.pdf_context || '',
          auditReasoning: result.audit_reasoning || '',
          excelValue: excelMatch.excel_value || '',
          calculationBasis: excelMatch.calculation_basis || null,
          matchSource: excelMatch.match_source || null,
          matchConfidence: excelMatch.match_confidence || 0
        };
      });

    return values;
  }, [preview, availableSheets]);

  useEffect(() => {
    const loadExcelData = async () => {
      if (!sessionId) {
        setError('No session ID provided');
        setLoading(false);
        return;
      }

      try {
        setLoading(true);
        setError(null);

        // Get audit results with Excel file information included
        const auditResults = await apiService.getAuditResults(sessionId);

        // Set Excel file ID directly from audit results
        // Sheet metadata will be loaded by ExcelViewer component
        if (auditResults.excel_file_id) {
          setExcelFileId(auditResults.excel_file_id);
        } else if (auditResults.excel_documents?.[0]?.file_id) {
          setExcelFileId(auditResults.excel_documents[0].file_id);
        } else {
          setError('No Excel file found for this session');
        }

        setLoading(false);
      } catch (err) {
        setError(`Failed to load Excel file: ${err.message}`);
        setLoading(false);
      }
    };

    loadExcelData();
  }, [sessionId]);

  // Callback to receive sheet metadata from ExcelViewer
  const handleSheetsLoaded = React.useCallback((sheets) => {
    setAvailableSheets(sheets);
    // Set default sheet to the first one if not already set
    setDefaultSheet(prevSheet => prevSheet || (sheets.length > 0 ? sheets[0] : null));
  }, []);

  // Get unique page numbers for filter dropdown
  const uniquePages = React.useMemo(() => {
    const pages = new Set();
    transformedValues.forEach(v => {
      const pageNum = v?.id?.split("_")?.[1];
      if (pageNum) pages.add(pageNum);
    });
    return Array.from(pages).sort((a, b) => parseInt(a) - parseInt(b));
  }, [transformedValues]);

  // Apply filters
  const filteredValues = React.useMemo(() => {
    return transformedValues.filter(v => {
      const matchesStatus = statusFilter === 'all' || v.status.toLowerCase() === statusFilter;
      const pageNum = v?.id?.split("_")?.[1];
      const matchesPage = pageFilter === 'all' || pageNum === pageFilter;
      return matchesStatus && matchesPage;
    });
  }, [transformedValues, statusFilter, pageFilter]);

  // Stable identity: ExcelViewer's scroll/highlight effects depend on this array
  const highlightedCellsToShow = React.useMemo(
    () => (active ? active.cells.map(cell => ({ sheet: active.sheet, cell })) : []),
    [active]
  );

  const handleValueClick = (value) => {
    if (!value.canHighlight) {
      return;
    }
    setActive(value);
  };

  const handlePageSelect = (page) => {
    setPageFilter(page);
    setPageDropdownOpen(false);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-96 bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl shadow-sm">
        <div className="text-center">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-brand-100 rounded-xl mb-4">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-brand-600"></div>
          </div>
          <p className="text-sm font-medium text-gray-900 mb-1">Loading Validation Data</p>
          <p className="text-xs text-gray-500">Analyzing document relationships...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-96 bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl shadow-sm">
        <div className="text-center max-w-md px-6">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-error-100 rounded-xl mb-4">
            <XCircle className="h-8 w-8 text-error-600" />
          </div>
          <p className="text-sm font-semibold text-gray-900 mb-2">Unable to Load Data</p>
          <p className="text-xs text-error-600 mb-3">{error}</p>
          <p className="text-xs text-gray-500">Please refresh the page or contact support if the issue persists</p>
        </div>
      </div>
    );
  }

  if (transformedValues.length === 0) {
    return (
      <div className="flex items-center justify-center h-96 bg-gradient-to-br from-white to-gray-50 border border-gray-200 rounded-xl shadow-sm">
        <div className="text-center max-w-md px-6">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-gray-100 rounded-xl mb-4">
            <Search className="h-8 w-8 text-gray-400" />
          </div>
          <p className="text-sm font-semibold text-gray-900 mb-2">No Validation Results</p>
          <p className="text-xs text-gray-600 leading-relaxed">
            No matched or mismatched values were found in this validation session.
            Only values with "matched" or "mismatched" status are displayed here.
          </p>
        </div>
      </div>
    );
  }

  // Determine which sheet to show in Excel
  const activeSheetToShow = active?.sheet || defaultSheet;

  return (
    <div className={isExpanded
      ? 'fixed inset-0 z-50 bg-white p-4 flex flex-col gap-3'
      : 'space-y-3'
    }>
      {/* Expand / exit-fullscreen toggle */}
      <div className="flex justify-end flex-shrink-0">
        <button
          type="button"
          onClick={() => setIsExpanded((v) => !v)}
          className="inline-flex items-center gap-2 px-3 py-1.5 text-xs font-semibold text-gray-700 bg-white border border-gray-200 rounded-lg hover:bg-gray-50 hover:border-gray-300 shadow-sm transition-all duration-150"
          title={isExpanded ? 'Exit full screen (Esc)' : 'Full screen'}
        >
          {isExpanded ? (
            <>
              <Minimize2 className="h-3.5 w-3.5" />
              Exit full screen
            </>
          ) : (
            <>
              <Maximize2 className="h-3.5 w-3.5" />
              Full screen
            </>
          )}
        </button>
      </div>

      {/* Main Content Grid */}
      <div className={`grid grid-cols-1 lg:grid-cols-[420px,1fr] gap-6 ${isExpanded
        ? 'flex-1 min-h-0'
        : 'h-auto lg:h-[calc(100vh-350px)] lg:min-h-[600px]'
      }`}>
        {/* LEFT PANEL: PDF Values */}
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden flex flex-col shadow-sm">
          <div className="px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
            <div className="flex items-center gap-2 mb-1">
              <Search className="h-4 w-4 text-brand-600" />
              <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">
                PDF Values
              </h3>
            </div>
            <p className="text-xs text-gray-600">Select a value to view source in Excel</p>

          {/* Filters */}
          <div className="flex flex-col sm:flex-row gap-3 mt-4">
            <div className="flex-1">
              <label className="block text-xs font-medium text-gray-700 mb-1.5">
                Status
              </label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-4 focus:ring-brand-100 focus:border-brand-600 bg-white transition-all duration-200"
              >
                <option value="all">All Statuses</option>
                <option value="matched">Matched</option>
                <option value="mismatched">Mismatched</option>
              </select>
            </div>

            <div className="flex-1">
              <label className="block text-xs font-medium text-gray-700 mb-1.5">
                PDF Page
              </label>
              {/* Custom Dropdown with Scrolling */}
              <div ref={pageDropdownRef} className="relative">
                <button
                  type="button"
                  onClick={() => setPageDropdownOpen(!pageDropdownOpen)}
                  className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-4 focus:ring-brand-100 focus:border-brand-600 bg-white text-left flex items-center justify-between transition-all duration-200 hover:border-gray-400"
                >
                  <span className="text-gray-900">
                    {pageFilter === 'all' ? 'All Pages' : `Page ${pageFilter}`}
                  </span>
                  <svg
                    className={`w-4 h-4 text-gray-500 transition-transform ${pageDropdownOpen ? 'rotate-180' : ''}`}
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                  </svg>
                </button>

                {pageDropdownOpen && (
                  <div className="absolute z-10 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-60 overflow-y-auto">
                    <button
                      type="button"
                      onClick={() => handlePageSelect('all')}
                      className={`w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 transition-colors ${
                        pageFilter === 'all' ? 'bg-brand-50 text-brand-700 font-semibold' : 'text-gray-700'
                      }`}
                    >
                      All Pages
                    </button>
                    {uniquePages.map(page => (
                      <button
                        key={page}
                        type="button"
                        onClick={() => handlePageSelect(page)}
                        className={`w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 transition-colors ${
                          pageFilter === page ? 'bg-brand-50 text-brand-700 font-semibold' : 'text-gray-700'
                        }`}
                      >
                        Page {page}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Results count */}
          <div className="mt-4 flex items-center gap-2 text-xs">
            <div className="h-1 w-1 rounded-full bg-brand-600"></div>
            <span className="text-gray-600 font-medium">
              Showing {filteredValues.length} of {transformedValues.length} values
            </span>
          </div>
        </div>

        <div className="overflow-y-auto flex-1 bg-gray-50 p-4 space-y-3">
          {filteredValues.map((value) => {
            const isActive = active?.id === value.id;
            const isClickable = value.canHighlight;

            // Determine what warnings to show
            const hasMultipleSheets = value.sheetInfo.hasMultipleSheets;
            const hasInvalidSheets = value.sheetInfo.sheets.length > 0 && !value.sheetInfo.allValid;
            const hasInvalidCells = value.hasInvalidCellFormat;
            const hasNoData = !value.rawSheetName && !value.rawCellRef;

            return (
              <button
                key={value.id}
                onClick={() => handleValueClick(value)}
                disabled={!isClickable}
                className={`w-full text-left p-5 rounded-xl transition-all duration-200 border-2 ${!isClickable
                  ? 'opacity-60 cursor-not-allowed bg-gray-100 border-gray-200'
                  : 'cursor-pointer bg-white border-gray-200 hover:border-brand-300 hover:shadow-lg'
                  } ${isActive
                    ? 'bg-brand-50 border-brand-600 shadow-lg ring-2 ring-brand-100'
                    : ''
                  }`}
              >
                <div className="flex justify-between items-start gap-3 mb-3">
                  <div className="font-semibold text-base text-gray-900 flex-1">
                    {value.display}
                  </div>
                  <div className="flex items-center gap-1.5">
                    {value.status.toLowerCase() === 'matched' ? (
                      <>
                        <CheckCircle2 className="h-3.5 w-3.5 text-success-600" />
                        <span className="text-xs px-2.5 py-1 rounded-md font-semibold whitespace-nowrap bg-success-100 text-success-700 border border-success-200">
                          MATCHED
                        </span>
                      </>
                    ) : (
                      <>
                        <XCircle className="h-3.5 w-3.5 text-error-600" />
                        <span className="text-xs px-2.5 py-1 rounded-md font-semibold whitespace-nowrap bg-error-100 text-error-700 border border-error-200">
                          MISMATCHED
                        </span>
                      </>
                    )}
                  </div>
                </div>

                {value.context && (
                  <div className="text-xs text-gray-600 mb-3 leading-relaxed bg-gray-50 px-3 py-2.5 rounded-md border border-gray-100">
                    {value.context}
                  </div>
                )}

                <div className="space-y-2 text-xs">
                  <div className="flex items-center gap-2 flex-wrap">
                    <div className="bg-gray-50 px-2.5 py-1.5 rounded-md border border-gray-100 inline-flex items-center gap-1.5">
                      <span className="font-semibold text-gray-700">Confidence:</span>
                      <span className="text-gray-900 font-medium">
                        {value.matchConfidence ? `${(value.matchConfidence * 100).toFixed(0)}%` : 'N/A'}
                      </span>
                    </div>
                    <div className="bg-gray-50 px-2.5 py-1.5 rounded-md border border-gray-100 inline-flex items-center gap-1.5">
                      <span className="font-semibold text-gray-700">PDF Slide:</span>
                      <span className="text-gray-900 font-medium">{value?.id?.split("_")?.[1] ?? ""}</span>
                    </div>
                  </div>

                  {/* Excel Source with appropriate display based on validity */}
                  {!hasNoData && (
                    <div className="bg-brand-50/50 px-2.5 py-1.5 rounded-md border border-brand-100">
                      <span className="font-semibold text-gray-700">Excel Source:</span>{' '}
                      <span className="text-gray-900 font-medium font-mono text-xs">
                        {value.rawSheetName || '(No sheet)'} : {value.cellsDisplay || '(No cells)'}
                      </span>
                      {value.cells.length > 1 && !hasInvalidCells && (
                        <span className="ml-1.5 text-brand-700 font-semibold text-xs">
                          ({value.cells.length} cells)
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {value.excelValue && value.excelValue !== value.display && (
                  <div className="mt-2.5 bg-warning-50 border border-warning-200 rounded-md px-2.5 py-1.5">
                    <div className="text-xs">
                      <span className="font-semibold text-warning-900">Excel Value:</span>{' '}
                      <span className="text-warning-800 font-medium">{value.excelValue}</span>
                    </div>
                  </div>
                )}

                {/* Warning messages for invalid data */}
                {!isClickable && (
                  <div className="mt-3 bg-error-50 border border-error-200 rounded-md px-3 py-2.5">
                    <div className="text-xs text-error-700 space-y-1">
                      <span className="font-semibold block mb-1">Cannot auto-highlight in Excel</span>

                      {hasNoData && (
                        <div className="text-error-600">No sheet or cell information provided</div>
                      )}

                      {hasMultipleSheets && (
                        <div className="text-error-600">
                          Multiple sheets detected: {value.sheetInfo.sheets.join(', ')}
                        </div>
                      )}

                      {hasInvalidSheets && !hasMultipleSheets && (
                        <div className="text-error-600">
                          Sheet "{value.rawSheetName}" not found in Excel file
                        </div>
                      )}

                      {hasInvalidCells && (
                        <div className="text-error-600">
                          Invalid cell format: {value.rawCellRef}
                        </div>
                      )}

                      <div className="text-error-600 italic mt-1 pt-1 border-t border-error-200">
                        Please use the AI Analysis below to manually locate this value in the Excel viewer
                      </div>
                    </div>
                  </div>
                )}

                {/* Always show AI Analysis if available */}
                {value.auditReasoning && (
                  <div className="mt-3 bg-brand-50 border border-brand-200 rounded-md px-3 py-2.5">
                    <div className="text-xs">
                      <span className="font-semibold text-brand-900 block mb-1">AI Analysis</span>
                      <div className="text-brand-800 leading-relaxed italic">
                        {value.auditReasoning}
                      </div>
                    </div>
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>

        {/* RIGHT PANEL: Excel Viewer */}
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden shadow-sm flex flex-col">
          {excelFileId ? (
            // Mobile (stacked) needs an explicit height; on lg the panel's
            // grid-row height drives the viewer via flex-fill + ResizeObserver.
            <div className="w-full h-[600px] lg:h-auto lg:flex-1 lg:min-h-0">
              <ExcelViewer
                fileId={excelFileId}
                activeSheet={activeSheetToShow}
                highlightedCells={highlightedCellsToShow}
                onSheetsLoaded={handleSheetsLoaded}
              />
            </div>
          ) : (
            <div className="flex items-center justify-center h-full min-h-[400px] bg-gradient-to-br from-white to-gray-50">
              <div className="text-center">
                <div className="inline-flex items-center justify-center w-16 h-16 bg-brand-100 rounded-xl mb-4">
                  <Table2 className="h-8 w-8 text-brand-600 animate-pulse" />
                </div>
                <p className="text-sm font-medium text-gray-900 mb-1">Loading Excel Viewer</p>
                <p className="text-xs text-gray-500">Preparing spreadsheet data...</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default Preview;