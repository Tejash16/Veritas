// src/components/Dashboard/Preview.jsx
import React, { useState, useEffect, useRef } from 'react';
import { CheckCircle2, XCircle, FileText, Table2, TrendingUp, Search } from 'lucide-react';
import ExcelViewer from '../Viewer/ExcelViewer';
import { enhancedApiService } from '../../services/api';

const Preview = ({ preview, sessionId }) => {
  const [active, setActive] = useState(null);
  const [excelFileId, setExcelFileId] = useState(null);
  const [uploadSessionId, setUploadSessionId] = useState(null);
  const [availableSheets, setAvailableSheets] = useState([]);
  const [defaultSheet, setDefaultSheet] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState('all');
  const [pageFilter, setPageFilter] = useState('all');
  const [pageDropdownOpen, setPageDropdownOpen] = useState(false);
  const pageDropdownRef = useRef(null);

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

  const parseMultipleCells = (cellRef) => {
    if (!cellRef || typeof cellRef !== 'string') return { validCells: [], allCells: [], hasInvalidFormat: false };

    // Split by common delimiters: comma, semicolon, pipe, or "and"
    const cells = cellRef
      .split(/[,!|]|\s+and\s+/i)
      .map(c => c.trim())
      .filter(c => c.length > 0);

    const cellPattern = /^[A-Z]+\d+$/i;
    const validCells = cells.filter(cell => cellPattern.test(cell));
    const hasInvalidFormat = validCells.length !== cells.length;

    if (hasInvalidFormat) {
      const invalid = cells.filter(cell => !cellPattern.test(cell));
      console.warn('[Preview] Invalid cell references found:', invalid, 'from:', cellRef);
    }

    return {
      validCells,
      allCells: cells,
      hasInvalidFormat
    };
  };

  const parseMultipleSheets = (sheetName) => {
    if (!sheetName || typeof sheetName !== 'string') {
      return { sheets: [], hasMultipleSheets: false, allValid: false };
    }

    // Split by common delimiters: comma, semicolon, pipe, or "and"
    const sheets = sheetName
      .split(/[,;|]|\s+and\s+/i)
      .map(s => s.trim())
      .filter(s => s.length > 0);

    const hasMultipleSheets = sheets.length > 1;

    // Check if at least one sheet is valid
    const validSheets = sheets.filter(sheet =>
      availableSheets.some(s => s.toLowerCase() === sheet.toLowerCase())
    );

    const allValid = validSheets.length === sheets.length && sheets.length > 0;
    const someValid = validSheets.length > 0;

    return {
      sheets,
      validSheets,
      hasMultipleSheets,
      allValid,
      someValid
    };
  };

  const isValidSheet = (sheetName) => {
    if (!sheetName) return false;
    return availableSheets.some(s =>
      s.toLowerCase() === sheetName.toLowerCase()
    );
  };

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

        // Parse sheets and cells
        const sheetInfo = parseMultipleSheets(rawSheetName);
        const cellInfo = parseMultipleCells(rawCellRef);

        // Determine if this item can be clicked (all data is valid)
        const canHighlight =
          sheetInfo.sheets.length === 1 &&
          sheetInfo.allValid &&
          cellInfo.validCells.length > 0 &&
          !cellInfo.hasInvalidFormat;

        // Use the first valid sheet for highlighting, or the first sheet if none are valid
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

        const auditResults = await enhancedApiService.getAuditResults(sessionId);

        const uploadSessionIdFromAudit = auditResults.upload_session_id;
        if (!uploadSessionIdFromAudit) {
          throw new Error('Upload session ID not found in audit results');
        }

        setUploadSessionId(uploadSessionIdFromAudit);

        const validationData = await enhancedApiService.getValidationData(uploadSessionIdFromAudit);

        if (validationData.excel_documents || validationData.excel_file_id) {
          try {
            const fileId = validationData.excel_file_id || validationData.excel_documents[0]?.file_id;
            if (fileId) {
              const meta = await enhancedApiService.getExcelMeta(fileId);
              const sheets = meta.sheets?.map(s => s.name) || [];
              setAvailableSheets(sheets);
              if (sheets.length > 0) {
                setDefaultSheet(sheets[0]);
              }
            }
          } catch (err) {
            // Sheet loading failed
          }
        }

        if (validationData.excel_file_id) {
          setExcelFileId(validationData.excel_file_id);
        } else if (validationData.excel_documents?.[0]?.file_id) {
          setExcelFileId(validationData.excel_documents[0].file_id);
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

  const getStatusClass = (status) => {
    const statusLower = status?.toLowerCase();
    switch (statusLower) {
      case 'matched':
        return 'bg-green-100 text-green-700 border-green-300';
      case 'mismatched':
        return 'bg-red-100 text-red-700 border-red-300';
      case 'unverifiable':
        return 'bg-yellow-100 text-yellow-700 border-yellow-300';
      default:
        return 'bg-gray-100 text-gray-700 border-gray-300';
    }
  };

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

  const matchedCount = transformedValues.filter(v => v.status === 'matched').length;
  const mismatchedCount = transformedValues.filter(v => v.status === 'mismatched').length;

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
          <div className="inline-flex items-center justify-center w-16 h-16 bg-blue-100 rounded-xl mb-4">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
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
          <div className="inline-flex items-center justify-center w-16 h-16 bg-red-100 rounded-xl mb-4">
            <XCircle className="h-8 w-8 text-red-600" />
          </div>
          <p className="text-sm font-semibold text-gray-900 mb-2">Unable to Load Data</p>
          <p className="text-xs text-red-600 mb-3">{error}</p>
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
  const highlightedCellsToShow = active ? active.cells.map(cell => ({
    sheet: active.sheet,
    cell: cell
  })) : [];

  return (
    <div className="space-y-6">
      {/* Main Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-[420px,1fr] gap-6 h-auto lg:h-[calc(100vh-350px)] lg:min-h-[600px]">
        {/* LEFT PANEL: PDF Values */}
        <div className="bg-white border border-gray-200 rounded-xl overflow-hidden flex flex-col shadow-sm">
          <div className="px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-white">
            <div className="flex items-center gap-2 mb-1">
              <Search className="h-4 w-4 text-blue-600" />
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
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-4 focus:ring-blue-100 focus:border-blue-600 bg-white transition-all duration-200"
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
                  className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-4 focus:ring-blue-100 focus:border-blue-600 bg-white text-left flex items-center justify-between transition-all duration-200 hover:border-gray-400"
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
                        pageFilter === 'all' ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-gray-700'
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
                          pageFilter === page ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-gray-700'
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
            <div className="h-1 w-1 rounded-full bg-blue-600"></div>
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
                  : 'cursor-pointer bg-white border-gray-200 hover:border-blue-300 hover:shadow-lg'
                  } ${isActive
                    ? 'bg-blue-50 border-blue-600 shadow-lg ring-2 ring-blue-100'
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
                        <CheckCircle2 className="h-3.5 w-3.5 text-green-600" />
                        <span className="text-xs px-2.5 py-1 rounded-md font-semibold whitespace-nowrap bg-green-100 text-green-700 border border-green-200">
                          MATCHED
                        </span>
                      </>
                    ) : (
                      <>
                        <XCircle className="h-3.5 w-3.5 text-red-600" />
                        <span className="text-xs px-2.5 py-1 rounded-md font-semibold whitespace-nowrap bg-red-100 text-red-700 border border-red-200">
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
                    <div className="bg-blue-50/50 px-2.5 py-1.5 rounded-md border border-blue-100">
                      <span className="font-semibold text-gray-700">Excel Source:</span>{' '}
                      <span className="text-gray-900 font-medium font-mono text-xs">
                        {value.rawSheetName || '(No sheet)'} : {value.cellsDisplay || '(No cells)'}
                      </span>
                      {value.cells.length > 1 && !hasInvalidCells && (
                        <span className="ml-1.5 text-blue-700 font-semibold text-xs">
                          ({value.cells.length} cells)
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {value.excelValue && value.excelValue !== value.display && (
                  <div className="mt-2.5 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1.5">
                    <div className="text-xs">
                      <span className="font-semibold text-amber-900">Excel Value:</span>{' '}
                      <span className="text-amber-800 font-medium">{value.excelValue}</span>
                    </div>
                  </div>
                )}

                {/* Warning messages for invalid data */}
                {!isClickable && (
                  <div className="mt-3 bg-red-50 border border-red-200 rounded-md px-3 py-2.5">
                    <div className="text-xs text-red-700 space-y-1">
                      <span className="font-semibold block mb-1">⚠️ Cannot auto-highlight in Excel</span>

                      {hasNoData && (
                        <div className="text-red-600">No sheet or cell information provided</div>
                      )}

                      {hasMultipleSheets && (
                        <div className="text-red-600">
                          Multiple sheets detected: {value.sheetInfo.sheets.join(', ')}
                        </div>
                      )}

                      {hasInvalidSheets && !hasMultipleSheets && (
                        <div className="text-red-600">
                          Sheet "{value.rawSheetName}" not found in Excel file
                        </div>
                      )}

                      {hasInvalidCells && (
                        <div className="text-red-600">
                          Invalid cell format: {value.rawCellRef}
                        </div>
                      )}

                      <div className="text-red-600 italic mt-1 pt-1 border-t border-red-200">
                        Please use the AI Analysis below to manually locate this value in the Excel viewer
                      </div>
                    </div>
                  </div>
                )}

                {/* Always show AI Analysis if available */}
                {value.auditReasoning && (
                  <div className="mt-3 bg-blue-50 border border-blue-200 rounded-md px-3 py-2.5">
                    <div className="text-xs">
                      <span className="font-semibold text-blue-900 block mb-1">AI Analysis</span>
                      <div className="text-blue-800 leading-relaxed italic">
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
          {excelFileId && activeSheetToShow ? (
            <div className="flex-1 w-full">
              <ExcelViewer
                fileId={excelFileId}
                activeSheet={activeSheetToShow}
                highlightedCells={highlightedCellsToShow}
                height={600}
              />
            </div>
          ) : (
            <div className="flex items-center justify-center h-full min-h-[400px] bg-gradient-to-br from-white to-gray-50">
              <div className="text-center">
                <div className="inline-flex items-center justify-center w-16 h-16 bg-blue-100 rounded-xl mb-4">
                  <Table2 className="h-8 w-8 text-blue-600 animate-pulse" />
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