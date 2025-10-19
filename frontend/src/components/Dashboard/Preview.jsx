// src/components/Dashboard/Preview.jsx
import React, { useState, useEffect, useRef } from 'react';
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
    if (!cellRef || typeof cellRef !== 'string') return [];
    const cells = cellRef.split('!').map(c => c.trim()).filter(c => c.length > 0);
    const cellPattern = /^[A-Z]+\d+$/i;
    const validCells = cells.filter(cell => cellPattern.test(cell));

    if (validCells.length !== cells.length) {
      const invalid = cells.filter(cell => !cellPattern.test(cell));
      console.warn('[Preview] Invalid cell references filtered out:', invalid, 'from:', cellRef);
    }

    return validCells;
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

        if (!excelMatch.Source_Sheet && !excelMatch.Excel_Cell_used_for_match) {
          return null;
        }

        const sheetName = excelMatch.Source_Sheet || '';
        const rawCellRef = excelMatch.Excel_Cell_used_for_match || '';
        const cellRefs = parseMultipleCells(rawCellRef);

        if (!sheetName || cellRefs.length === 0) {
          return null;
        }

        return {
          id: result.pdf_value_id || `value_${index}`,
          display: result.pdf_value || '',
          status: result.validation_status || 'unverified',
          confidence: result.confidence || 0,
          page: result.page || 1,
          sheet: sheetName,
          cells: cellRefs,
          cellsDisplay: cellRefs.join(', '),
          rawCellRef: rawCellRef,
          context: result.pdf_context || '',
          auditReasoning: result.audit_reasoning || '',
          excelValue: excelMatch.excel_value || '',
          calculationBasis: excelMatch.calculation_basis || null,
          matchSource: excelMatch.match_source || null,
          matchConfidence: excelMatch.match_confidence || 0
        };
      })
      .filter(v => v !== null);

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
    const isSheetValid = isValidSheet(value.sheet);
    if (!isSheetValid) {
      return;
    }

    const cellPattern = /^[A-Z]+\d+$/i;
    const allCellsValid = value.cells.every(cell => cellPattern.test(cell));
    if (!allCellsValid) {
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
      <div className="flex items-center justify-center h-96">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
          <p className="mt-4 text-gray-600">Loading preview...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-center">
          <p className="text-red-600 font-medium">{error}</p>
          <p className="text-sm text-gray-500 mt-2">Please try refreshing the page</p>
        </div>
      </div>
    );
  }

  if (transformedValues.length === 0) {
    return (
      <div className="flex items-center justify-center h-96">
        <div className="text-center">
          <p className="text-gray-600">No matched or mismatched values found</p>
          <p className="text-sm text-gray-500 mt-2">
            Only showing values with status "matched" or "mismatched"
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
    <div className="grid grid-cols-[400px,1fr] gap-4 h-[calc(100vh-400px)] min-h-[600px]">
      {/* LEFT PANEL: PDF Values */}
      <div className="border rounded-lg overflow-hidden flex flex-col bg-white shadow-sm">
        <div className="px-4 py-3 border-b bg-gray-50">
          <h3 className="text-sm font-semibold text-gray-900">
            PDF Values
          </h3>

          {/* Filters */}
          <div className="flex gap-2 mt-3">
            <div className="flex-1">
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Status
              </label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-2 py-1.5 text-xs border border-gray-300 rounded-md focus:ring-2 focus:ring-blue-500 focus:border-blue-500 bg-white"
              >
                <option value="all">All Statuses</option>
                <option value="matched">Matched</option>
                <option value="mismatched">Mismatched</option>
              </select>
            </div>

            <div className="flex-1">
              <label className="block text-xs font-medium text-gray-700 mb-1">
                PDF Page
              </label>
              {/* Custom Dropdown with Scrolling */}
              <div ref={pageDropdownRef} className="relative">
                <button
                  type="button"
                  onClick={() => setPageDropdownOpen(!pageDropdownOpen)}
                  className="w-full px-2 py-1.5 text-xs border border-gray-300 rounded-md focus:ring-2 focus:ring-blue-500 focus:border-blue-500 bg-white text-left flex items-center justify-between"
                >
                  <span>
                    {pageFilter === 'all' ? 'All Pages' : `Page ${pageFilter}`}
                  </span>
                  <svg 
                    className={`w-4 h-4 transition-transform ${pageDropdownOpen ? 'rotate-180' : ''}`} 
                    fill="none" 
                    stroke="currentColor" 
                    viewBox="0 0 24 24"
                  >
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                  </svg>
                </button>

                {pageDropdownOpen && (
                  <div className="absolute z-10 w-full mt-1 bg-white border border-gray-300 rounded-md shadow-lg max-h-60 overflow-y-auto">
                    <button
                      type="button"
                      onClick={() => handlePageSelect('all')}
                      className={`w-full text-left px-3 py-2 text-xs hover:bg-gray-100 ${
                        pageFilter === 'all' ? 'bg-blue-50 text-blue-700 font-medium' : ''
                      }`}
                    >
                      All Pages
                    </button>
                    {uniquePages.map(page => (
                      <button
                        key={page}
                        type="button"
                        onClick={() => handlePageSelect(page)}
                        className={`w-full text-left px-3 py-2 text-xs hover:bg-gray-100 ${
                          pageFilter === page ? 'bg-blue-50 text-blue-700 font-medium' : ''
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
          <div className="mt-2 text-xs text-gray-600">
            Showing {filteredValues.length} of {transformedValues.length} values
          </div>
        </div>

        <div className="overflow-y-auto flex-1">
          {filteredValues.map((value) => {
            const isSheetValid = isValidSheet(value.sheet);
            const cellPattern = /^[A-Z]+\d+$/i;
            const allCellsValid = value.cells.every(cell => cellPattern.test(cell));
            const isClickable = isSheetValid && allCellsValid;

            return (
              <button
                key={value.id}
                onClick={() => handleValueClick(value)}
                disabled={!isClickable}
                className={`w-full text-left px-4 py-3 border-b transition-colors ${!isClickable
                  ? 'opacity-50 cursor-not-allowed bg-gray-50'
                  : 'hover:bg-gray-50'
                  } ${active?.id === value.id
                    ? 'bg-blue-50 border-l-4 border-l-blue-600'
                    : 'border-l-4 border-l-transparent'
                  }`}
              >
                <div className="flex justify-between items-start mb-2">
                  <div className="font-semibold text-lg text-gray-900 truncate pr-2">
                    {value.display}
                  </div>
                  <span
                    className={`text-xs px-2 py-1 rounded-full font-medium border whitespace-nowrap ${getStatusClass(
                      value.status
                    )}`}
                  >
                    {value.status.toUpperCase()}
                  </span>
                </div>

                {value.context && (
                  <div className="text-xs text-gray-600 mb-2 line-clamp-2">
                    {value.context}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-2 text-xs text-gray-500">
                  <div>
                    <span className="font-medium">Confidence:</span>{' '}
                    {value.matchConfidence ? `${(value.matchConfidence * 100).toFixed(0)}%` : 'N/A'}
                  </div>
                  <div>
                    <span className="font-medium">PDF Slide:</span> {value?.id?.split("_")?.[1] ?? ""}
                  </div>
                  <div className="col-span-2">
                    <span className="font-medium">Excel:</span>{' '}
                    {value.sheet} : {value.cellsDisplay}
                    {value.cells.length > 1 && (
                      <span className="ml-1 text-blue-600 font-semibold">
                        ({value.cells.length} cells)
                      </span>
                    )}
                    {!isSheetValid && (
                      <span className="ml-1 text-red-500">(Invalid sheet)</span>
                    )}
                    {!allCellsValid && (
                      <span className="ml-1 text-red-500">(Invalid cells)</span>
                    )}
                  </div>
                </div>

                {value.excelValue && value.excelValue !== value.display && (
                  <div className="mt-2 pt-2 border-t border-gray-200">
                    <div className="text-xs text-gray-500">
                      <span className="font-medium">Excel Value:</span>{' '}
                      <span className="text-gray-700">{value.excelValue}</span>
                    </div>
                  </div>
                )}

                {!isClickable && (
                  <div className="mt-2 pt-2 border-t border-red-200 bg-red-50 -mx-4 px-4 py-2">
                    <div className="text-xs text-red-600">
                      <span className="font-medium">Cannot highlight:</span>
                      {!isSheetValid && <div>Sheet "{value.sheet}" not found</div>}
                      {!allCellsValid && (
                        <div>Invalid cell format: {value.rawCellRef}</div>
                      )}
                    </div>
                  </div>
                )}

                {active?.id === value.id && value.auditReasoning && (
                  <div className="mt-2 pt-2 border-t border-gray-200">
                    <div className="text-xs text-gray-600 italic">
                      {value.auditReasoning}
                    </div>
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* RIGHT PANEL: Excel Viewer */}
      <div className="border rounded-lg overflow-hidden bg-white shadow-sm">
        {excelFileId && activeSheetToShow ? (
          <ExcelViewer
            fileId={excelFileId}
            activeSheet={activeSheetToShow}
            highlightedCells={highlightedCellsToShow}
            height={600}
            width={window.innerWidth - 500}
          />
        ) : (
          <div className="flex items-center justify-center h-full">
            <div className="text-center">
              <p className="text-gray-600">Loading Excel viewer...</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default Preview;