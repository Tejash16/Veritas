import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  X, AlertTriangle, TrendingUp, ArrowRight, CheckCircle, Play,
  FileText, Table,
  Filter, Search, Download, RefreshCw, SortAsc, SortDesc
} from 'lucide-react';
import toast from 'react-hot-toast';

import { apiService } from '../../services/api';
import LoadingSpinner from '../Common/LoadingSpinner';

// Polling bounds: give up after ~10 minutes or 5 consecutive failed polls
const AUDIT_POLL_INTERVAL_MS = 10000;
const AUDIT_POLL_DEADLINE_MS = 10 * 60 * 1000;
const MAX_CONSECUTIVE_ERRORS = 5;

const ComprehensiveValidation = () => {
  const { sessionId } = useParams();
  const navigate = useNavigate();

  // Core state
  const [validationData, setValidationData] = useState(null);
  const [pdfValues, setPdfValues] = useState([]);
  const [excelValues, setExcelValues] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [startingAudit, setStartingAudit] = useState(false);

  // Polling state
  const [auditSessionId, setAuditSessionId] = useState(null);
  const [auditStatus, setAuditStatus] = useState(null);
  const [auditError, setAuditError] = useState(null);
  const pollingIntervalRef = useRef(null);
  const auditPollStartRef = useRef(null);
  const auditErrorsRef = useRef(0);

  // Preview pages: fetched as blobs (authed), cached as object URLs per page
  const pageUrlCacheRef = useRef(new Map()); // page number (1-based) -> object URL
  const pageImageRef = useRef(null); // decoded Image for the current page

  // UI state
  const [currentPage, setCurrentPage] = useState(0);
  const [zoom, setZoom] = useState(1.0);
  const [selectedValueId, setSelectedValueId] = useState(null);
  const [hoveredValueId, setHoveredValueId] = useState(null);
  const [showBoundingBoxes, setShowBoundingBoxes] = useState(true);
  const [validationMode, setValidationMode] = useState('pdf');

  // Enhanced filtering and pagination for large datasets
  const [filters, setFilters] = useState({
    searchTerm: '',
    businessCategory: 'all',
    showModified: false
  });

  const [sorting, setSorting] = useState({
    field: 'confidence',
    direction: 'desc'
  });

  const [pagination, setPagination] = useState({
    currentPage: 0,
    itemsPerPage: 50,
    totalItems: 0
  });

  const [expandedSections, setExpandedSections] = useState({
    pdfStats: true,
    excelStats: true,
    filters: false
  });

  // Canvas refs
  const canvasRef = useRef(null);
  const overlayCanvasRef = useRef(null);

  // Helper to get excel values count (handles both number and array)
  const getExcelValuesCount = () => {
    if (typeof excelValues === 'number') return excelValues;
    if (Array.isArray(excelValues)) return excelValues.length;
    return 0;
  };

  useEffect(() => {
    loadValidationData();
  }, [sessionId]);

  // Load the current preview page (blob → object URL → Image), then draw.
  // Decoupled from hover/zoom so pointer moves never refetch or re-decode.
  useEffect(() => {
    const totalPages = validationData?.document_preview?.total_pages || 0;
    const pageNumber = currentPage + 1;
    if (!totalPages || pageNumber > totalPages) return;

    let cancelled = false;

    const loadPage = async () => {
      try {
        let url = pageUrlCacheRef.current.get(pageNumber);
        if (!url) {
          const blob = await apiService.getPreviewPage(sessionId, pageNumber);
          if (cancelled) return;
          url = URL.createObjectURL(blob);
          pageUrlCacheRef.current.set(pageNumber, url);
        }
        const img = new Image();
        img.onload = () => {
          if (cancelled) return;
          pageImageRef.current = img;
          drawDocumentPage();
          drawValueOverlays();
        };
        img.src = url;
      } catch (error) {
        console.error('Failed to load preview page:', error);
      }
    };

    loadPage();
    return () => { cancelled = true; };
  }, [validationData, currentPage, sessionId]);

  // Redraw (no refetch) when zoom/selection/hover/mode change
  useEffect(() => {
    drawDocumentPage();
    drawValueOverlays();
  }, [zoom, selectedValueId, hoveredValueId, showBoundingBoxes, validationMode]);

  // Cleanup polling + object URLs on unmount
  useEffect(() => {
    const cache = pageUrlCacheRef.current;
    return () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
      }
      cache.forEach((url) => URL.revokeObjectURL(url));
      cache.clear();
    };
  }, []);

  // Memoized filtering and sorting for performance with large datasets
  const filteredPdfValues = useMemo(() => {
    let filtered = pdfValues.filter(value => {
      // Search term filter
      if (filters.searchTerm) {
        const searchLower = filters.searchTerm.toLowerCase();
        const valueStr = (value.value || '').toString().toLowerCase();
        const contextStr = (value.business_context?.semantic_meaning || '').toLowerCase();
        if (!valueStr.includes(searchLower) && !contextStr.includes(searchLower)) return false;
      }

      // Business category filter
      if (filters.businessCategory !== 'all' &&
        value.business_context?.business_category !== filters.businessCategory) return false;

      // Show modified filter
      if (filters.showModified && !value.user_modified) return false;

      return true;
    });

    // Apply sorting
    filtered.sort((a, b) => {
      let aVal, bVal;

      switch (sorting.field) {
        case 'confidence':
          aVal = a.confidence || 0;
          bVal = b.confidence || 0;
          break;
        case 'value':
          aVal = parseFloat(a.value) || 0;
          bVal = parseFloat(b.value) || 0;
          break;
        case 'page':
          aVal = a.page_number || 0;
          bVal = b.page_number || 0;
          break;
        case 'category':
          aVal = a.business_context?.business_category || '';
          bVal = b.business_context?.business_category || '';
          break;
        default:
          aVal = a[sorting.field] || '';
          bVal = b[sorting.field] || '';
      }

      if (sorting.direction === 'asc') {
        return aVal > bVal ? 1 : -1;
      } else {
        return aVal < bVal ? 1 : -1;
      }
    });

    return filtered;
  }, [pdfValues, filters, sorting]);

  // Pagination for current dataset
  const currentDataset = validationMode === 'pdf' ? filteredPdfValues : filteredPdfValues;
  const totalPages = Math.ceil(currentDataset.length / pagination.itemsPerPage);
  const currentPageData = currentDataset.slice(
    pagination.currentPage * pagination.itemsPerPage,
    (pagination.currentPage + 1) * pagination.itemsPerPage
  );

  const loadValidationData = async () => {
    try {
      // console.log('[Comprehensive] Loading validation data for session:', sessionId);

      const data = await apiService.getValidationData(sessionId);
      // console.log('[Comprehensive] Validation data loaded:', data);

      setLoadError(null);
      setValidationData(data);
      setPdfValues(data.pdf_values || []);
      setExcelValues(data.excel_values || 0);

    } catch (error) {
      // 404 = session deleted (retention) or not yet processed; keep the
      // status so the empty state can say something accurate
      setLoadError(error);
      toast.error('Failed to load validation data: ' + error.message);
    } finally {
      setLoading(false);
    }
  };

  // Draw the already-loaded page image (pageImageRef) onto the main canvas
  const drawDocumentPage = () => {
    const canvas = canvasRef.current;
    const img = pageImageRef.current;
    if (!canvas || !img) return;

    const ctx = canvas.getContext('2d');
    const scaledWidth = img.width * zoom;
    const scaledHeight = img.height * zoom;

    canvas.width = scaledWidth;
    canvas.height = scaledHeight;

    ctx.clearRect(0, 0, scaledWidth, scaledHeight);
    ctx.drawImage(img, 0, 0, scaledWidth, scaledHeight);
  };

  const drawValueOverlays = () => {
    const overlayCanvas = overlayCanvasRef.current;
    const mainCanvas = canvasRef.current;

    if (!overlayCanvas || !mainCanvas) return;

    const ctx = overlayCanvas.getContext('2d');

    overlayCanvas.width = mainCanvas.width;
    overlayCanvas.height = mainCanvas.height;

    ctx.clearRect(0, 0, overlayCanvas.width, overlayCanvas.height);

    if (!showBoundingBoxes || validationMode !== 'pdf') return;

    const pageValues = filteredPdfValues.filter(value =>
      value.page_number === currentPage + 1 &&
      value.coordinates?.bounding_box
    );

    pageValues.forEach(value => {
      drawValueBoundingBox(ctx, value, overlayCanvas.width, overlayCanvas.height);
    });
  };

  const drawValueBoundingBox = (ctx, value, canvasWidth, canvasHeight) => {
    const bbox = value.coordinates.bounding_box;
    if (!bbox || bbox.length !== 4) return;

    const [x1, y1, x2, y2] = bbox;

    const canvasX1 = x1 * canvasWidth;
    const canvasY1 = y1 * canvasHeight;
    const canvasX2 = x2 * canvasWidth;
    const canvasY2 = y2 * canvasHeight;

    let strokeColor = getConfidenceColor(value.confidence);
    let fillColor = strokeColor + '20';
    let lineWidth = 2;
    let lineDash = [];

    if (selectedValueId === value.id) {
      strokeColor = '#3B82F6';
      fillColor = '#3B82F620';
      lineWidth = 3;
    } else if (hoveredValueId === value.id) {
      strokeColor = '#8B5CF6';
      fillColor = '#8B5CF620';
      lineWidth = 3;
      lineDash = [5, 5];
    }

    ctx.strokeStyle = strokeColor;
    ctx.fillStyle = fillColor;
    ctx.lineWidth = lineWidth;
    ctx.setLineDash(lineDash);

    ctx.fillRect(canvasX1, canvasY1, canvasX2 - canvasX1, canvasY2 - canvasY1);
    ctx.strokeRect(canvasX1, canvasY1, canvasX2 - canvasX1, canvasY2 - canvasY1);

    // Confidence indicator
    const confidenceWidth = (canvasX2 - canvasX1) * (value.confidence || 0);
    ctx.fillStyle = strokeColor;
    ctx.fillRect(canvasX1, canvasY1 - 4, confidenceWidth, 4);

    // Value label for selected/hovered items
    if (selectedValueId === value.id || hoveredValueId === value.id) {
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(canvasX1, canvasY1 - 24, Math.max(100, (value.value || '').length * 8), 20);

      ctx.fillStyle = '#1F2937';
      ctx.font = '12px Arial';
      ctx.fillText(value.value || '', canvasX1 + 4, canvasY1 - 8);
    }
  };

  const getConfidenceColor = (confidence) => {
    if (!confidence) return '#9CA3AF';
    if (confidence >= 0.8) return '#10B981';
    if (confidence >= 0.6) return '#F59E0B';
    return '#EF4444';
  };

  const handleCanvasClick = (event) => {
    if (validationMode !== 'pdf') return;

    const canvas = overlayCanvasRef.current;
    if (!canvas) return;

    const rect = canvas.getBoundingClientRect();
    const x = (event.clientX - rect.left) / canvas.width;
    const y = (event.clientY - rect.top) / canvas.height;

    const pageValues = filteredPdfValues.filter(value =>
      value.page_number === currentPage + 1 &&
      value.coordinates?.bounding_box
    );

    const clickedValue = pageValues.find(value => {
      const bbox = value.coordinates.bounding_box;
      if (!bbox || bbox.length !== 4) return false;

      const [x1, y1, x2, y2] = bbox;
      return x >= x1 && x <= x2 && y >= y1 && y <= y2;
    });

    if (clickedValue) {
      setSelectedValueId(clickedValue.id);
      toast.success(`Selected: ${clickedValue.value}`);
    } else {
      setSelectedValueId(null);
    }
  };

  const handleCanvasMouseMove = (event) => {
    if (validationMode !== 'pdf') return;

    const canvas = overlayCanvasRef.current;
    if (!canvas) return;

    const rect = canvas.getBoundingClientRect();
    const x = (event.clientX - rect.left) / canvas.width;
    const y = (event.clientY - rect.top) / canvas.height;

    const pageValues = filteredPdfValues.filter(value =>
      value.page_number === currentPage + 1 &&
      value.coordinates?.bounding_box
    );

    const hoveredValue = pageValues.find(value => {
      const bbox = value.coordinates.bounding_box;
      if (!bbox || bbox.length !== 4) return false;

      const [x1, y1, x2, y2] = bbox;
      return x >= x1 && x <= x2 && y >= y1 && y <= y2;
    });

    setHoveredValueId(hoveredValue?.id || null);
  };

  const stopAuditPolling = () => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current);
      pollingIntervalRef.current = null;
    }
  };

  // Terminal failure: stop polling, keep the overlay up in its error state
  const failAudit = (message) => {
    stopAuditPolling();
    setAuditError(message);
  };

  // Status endpoint returns only {status, progress, error}; full results come
  // from getAuditResults once the audit has completed.
  const pollAuditStatus = async (auditSessionId) => {
    try {
      const statusResponse = await apiService.getAuditStatus(auditSessionId);
      auditErrorsRef.current = 0;
      setAuditStatus(statusResponse);

      // Check if audit is completed
      if (statusResponse.status === 'completed') {
        stopAuditPolling();

        try {
          const results = await apiService.getAuditResults(auditSessionId);
          navigate(`/audit/${auditSessionId}`, {
            state: {
              auditResults: results.audit_results,
              auditSessionId: auditSessionId,
              sessionId: sessionId,
              approach: 'comprehensive_direct_validation'
            }
          });
          setStartingAudit(false);
          toast.success('Audit completed successfully!');
        } catch (error) {
          console.error('Failed to fetch audit results:', error);
          failAudit('Audit completed but the results could not be loaded. Please try again.');
        }
      } else if (statusResponse.status === 'failed') {
        failAudit(statusResponse.error || 'Audit processing failed');
        toast.error(statusResponse.error || 'Audit processing failed');
      } else if (Date.now() - auditPollStartRef.current > AUDIT_POLL_DEADLINE_MS) {
        failAudit('Audit timed out. The server may be overloaded — please try again later.');
      }
    } catch (error) {
      console.error('Polling error:', error);
      auditErrorsRef.current += 1;
      if (
        auditErrorsRef.current >= MAX_CONSECUTIVE_ERRORS ||
        Date.now() - auditPollStartRef.current > AUDIT_POLL_DEADLINE_MS
      ) {
        failAudit('Lost connection to the server during the audit. Please try again.');
      }
    }
  };

  const startDirectAudit = async () => {
    if (pdfValues.length === 0) {
      toast.error('Need both PDF and Excel values to start audit');
      return;
    }

    setStartingAudit(true);
    setAuditStatus(null);
    setAuditError(null);

    try {
      // Queue the audit (202 — the worker picks up the job)
      const auditResponse = await apiService.startDirectAudit(sessionId);

      const newAuditSessionId = auditResponse.audit_session_id;
      setAuditSessionId(newAuditSessionId);

      toast.success('Audit started! Processing in progress...');

      // Start polling, bounded by deadline + consecutive-error cap
      auditPollStartRef.current = Date.now();
      auditErrorsRef.current = 0;
      pollingIntervalRef.current = setInterval(() => {
        pollAuditStatus(newAuditSessionId);
      }, AUDIT_POLL_INTERVAL_MS);

      // Poll immediately once
      pollAuditStatus(newAuditSessionId);

    } catch (error) {
      console.error('[Comprehensive Audit] Direct audit failed:', error);
      toast.error('Failed to start audit: ' + error.message);
      setStartingAudit(false);
    }
  };

  const exportData = async (format) => {
    try {
      const exportData = {
        session_id: sessionId,
        pdf_values: filteredPdfValues,
        excel_values: excelValues,
        statistics: {
          total_pdf_values: pdfValues.length,
          total_excel_values: getExcelValuesCount(),
          filtered_pdf_values: filteredPdfValues.length,
        },
        export_timestamp: new Date().toISOString(),
        export_format: format
      };

      const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `comprehensive_validation_data_${sessionId}_${format}.json`;
      a.click();
      URL.revokeObjectURL(url);

      toast.success(`Data exported successfully as ${format.toUpperCase()}`);
    } catch (error) {
      toast.error('Export failed: ' + error.message);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center bg-white border border-gray-200 rounded-lg p-12 shadow-sm">
          <LoadingSpinner size="xl" />
          <p className="mt-6 text-base font-semibold text-gray-900">Loading Validation Review</p>
          <p className="mt-2 text-sm text-gray-600">Preparing document analysis interface...</p>
        </div>
      </div>
    );
  }

  if (!validationData) {
    const notFound = loadError?.status === 404;
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center p-4">
        <div className="text-center max-w-md bg-white border border-gray-200 rounded-lg p-12 shadow-sm">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-yellow-50 rounded-lg mb-6">
            <AlertTriangle className="h-8 w-8 text-yellow-600" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900 mb-3">
            {loadError && !notFound ? 'Failed to Load Validation Data' : 'No Validation Data Available'}
          </h3>
          <p className="text-sm text-gray-600 leading-relaxed mb-6">
            {notFound
              ? 'This session no longer exists or has not been processed yet — it may have been removed by the 10-session retention policy.'
              : loadError
                ? loadError.message
                : 'Please upload and process documents to begin validation.'}
          </p>
          <button
            onClick={() => navigate('/history')}
            className="inline-flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-lg transition-all duration-200 active:scale-[0.98]"
          >
            Back to History
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="w-full px-4 sm:px-6 lg:px-8 pt-8 pb-2 ">
        {/* Full-screen loading overlay with progress */}
        {startingAudit && (
          <div className="fixed inset-0 bg-gray-50/98 backdrop-blur-sm flex items-center justify-center z-50 p-4">
            <div className="bg-white border border-gray-200 rounded-lg p-12 shadow-lg flex flex-col items-center space-y-6 max-w-md w-full">
              {auditError ? (
                <>
                  <div className="inline-flex items-center justify-center w-12 h-12 bg-red-100 rounded-lg">
                    <AlertTriangle className="h-6 w-6 text-red-600" />
                  </div>
                  <div className="text-center space-y-3">
                    <p className="text-lg font-semibold text-gray-900">Audit Failed</p>
                    <p className="text-sm text-gray-700">{auditError}</p>
                    <button
                      onClick={() => {
                        setStartingAudit(false);
                        setAuditError(null);
                        setAuditStatus(null);
                      }}
                      className="mt-2 px-6 py-2.5 border border-transparent rounded-md text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 transition-colors duration-150"
                    >
                      Dismiss
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <LoadingSpinner size="xl" />
                  <div className="text-center space-y-3">
                    <p className="text-lg font-semibold text-gray-900">Running Validation Audit</p>

                    {auditStatus?.progress?.total_batches > 0 ? (
                      <>
                        <div className="w-full bg-gray-200 rounded-full h-2.5 my-4">
                          <div
                            className="bg-blue-600 h-2.5 rounded-full transition-all duration-300"
                            style={{ width: `${(Math.max(0, (auditStatus.progress.current_batch || 0) - 1) / auditStatus.progress.total_batches) * 100}%` }}
                          ></div>
                        </div>
                        <p className="text-sm font-medium text-gray-700">
                          Batch {auditStatus.progress.current_batch || 0} of {auditStatus.progress.total_batches}
                        </p>
                        {auditStatus.progress.message && (
                          <p className="text-sm text-gray-600 leading-relaxed">
                            {auditStatus.progress.message}
                          </p>
                        )}
                      </>
                    ) : (
                      <p className="text-sm text-gray-600 leading-relaxed">
                        Initializing audit process. This may take a moment...
                      </p>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        {/* Professional Header Section */}
        <div className="mb-10">
          <div className="border-l-4 border-blue-600 pl-6 mb-2">
            <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
              {/* Title Section */}
              <div>
                <h1 className="text-2xl sm:text-3xl font-semibold text-gray-900 tracking-tight mb-2">
                  Validation Review
                </h1>
                <p className="text-sm text-gray-600 leading-relaxed">
                  Review extracted data and initiate comprehensive validation analysis
                </p>
              </div>

              {/* Tab Navigation */}
              <div className="flex items-center gap-2 bg-gray-100 rounded-lg p-1.5">
                {[
                  { key: 'pdf', label: 'Review Values', icon: FileText, count: filteredPdfValues.length },
                  { key: 'audit', label: 'Start Audit', icon: Play, count: null }
                ].map((mode) => {
                  const Icon = mode.icon;
                  return (
                    <button
                      key={mode.key}
                      onClick={() => {
                        setValidationMode(mode.key);
                        setPagination(prev => ({ ...prev, currentPage: 0 }));
                      }}
                      className={`px-4 py-2.5 rounded-md font-medium text-sm transition-all duration-150 flex items-center gap-2 whitespace-nowrap ${validationMode === mode.key
                          ? 'bg-white text-blue-600 shadow-sm'
                          : 'text-gray-600 hover:text-gray-900'
                        }`}
                    >
                      <Icon className="h-4 w-4" />
                      <span>{mode.label}</span>
                      {mode.count !== null && (
                        <span className={`text-xs px-2 py-0.5 rounded font-medium ${validationMode === mode.key
                            ? 'bg-blue-100 text-blue-700'
                            : 'bg-gray-200 text-gray-700'
                          }`}>
                          {mode.count}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>

        {/* Data Extraction Summary - Professional */}
        <div className="bg-white border border-gray-200 rounded-lg shadow-sm mb-10">
          {/* Header */}
          <div className="px-6 py-5 border-b border-gray-200 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-1">Extraction Summary</h2>
              <p className="text-xs text-gray-500">Overview of extracted data points from documents</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => exportData('json')}
                className="px-4 py-2.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 flex items-center gap-2 transition-all duration-150 shadow-sm hover:shadow"
              >
                <Download className="h-4 w-4" />
                <span className="hidden sm:inline">Export</span>
              </button>
              <button
                onClick={() => loadValidationData()}
                className="p-2.5 text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 transition-all duration-150 shadow-sm hover:shadow"
                title="Refresh data"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Stats Cards - Professional */}
          <div className="p-8 bg-gray-50">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
              {/* PDF Values */}
              <div className="bg-white border border-gray-200 rounded-lg p-6 shadow-sm hover:shadow-md transition-all duration-200 hover:border-gray-300">
                <div className="flex items-start gap-4">
                  <div className="flex-shrink-0 p-3 bg-red-50 rounded-lg">
                    <FileText className="h-6 w-6 text-red-600" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-600 mb-2">PDF Values</p>
                    <p className="text-3xl font-semibold text-gray-900 mb-1">{pdfValues.length}</p>
                    <p className="text-xs text-gray-500">Extracted from presentation</p>
                  </div>
                </div>
              </div>

              {/* Excel Values */}
              <div className="bg-white border border-gray-200 rounded-lg p-6 shadow-sm hover:shadow-md transition-all duration-200 hover:border-gray-300">
                <div className="flex items-start gap-4">
                  <div className="flex-shrink-0 p-3 bg-green-50 rounded-lg">
                    <Table className="h-6 w-6 text-green-600" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-600 mb-2">Excel Values</p>
                    <p className="text-3xl font-semibold text-gray-900 mb-1">{getExcelValuesCount()}</p>
                    <p className="text-xs text-gray-500">Source data points</p>
                  </div>
                </div>
              </div>

              {/* Total */}
              <div className="bg-white border border-gray-200 rounded-lg p-6 shadow-sm hover:shadow-md transition-all duration-200 hover:border-gray-300">
                <div className="flex items-start gap-4">
                  <div className="flex-shrink-0 p-3 bg-blue-50 rounded-lg">
                    <TrendingUp className="h-6 w-6 text-blue-600" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-600 mb-2">Total Data Points</p>
                    <p className="text-3xl font-semibold text-gray-900 mb-1">{pdfValues.length + getExcelValuesCount()}</p>
                    <p className="text-xs text-gray-500">Combined extraction</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Search and Sort Controls */}
        {validationMode !== 'audit' && (
          <div className="mb-8">
            <div className="bg-white border border-gray-200 rounded-lg shadow-sm overflow-hidden">
              {/* Header */}
              <div className="px-6 py-4 bg-gray-50 border-b border-gray-200">
                <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Filter & Sort</h3>
              </div>

              {/* Controls */}
              <div className="p-6">
                <div className="flex flex-col lg:flex-row gap-4">
                  {/* Search Input */}
                  <div className="flex-1">
                    <label className="block text-xs font-medium text-gray-700 mb-2">Search</label>
                    <div className="relative">
                      <Search className="h-4 w-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400" />
                      <input
                        type="text"
                        placeholder="Search by value or context..."
                        value={filters.searchTerm}
                        onChange={(e) => setFilters(prev => ({ ...prev, searchTerm: e.target.value }))}
                        className="pl-10 w-full px-4 py-2.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition-all duration-150"
                      />
                      {filters.searchTerm && (
                        <button
                          onClick={() => setFilters({
                            searchTerm: '',
                            businessCategory: 'all',
                            showModified: false
                          })}
                          className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-red-600 rounded-full hover:bg-red-50 transition-all duration-150"
                          title="Clear search"
                        >
                          <X className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Sort By */}
                  <div className="w-full lg:w-64">
                    <label className="block text-xs font-medium text-gray-700 mb-2">Sort By</label>
                    <div className="flex gap-2">
                      <select
                        value={sorting.field}
                        onChange={(e) => setSorting(prev => ({ ...prev, field: e.target.value }))}
                        className="flex-1 pl-3 pr-10 py-2.5 border border-gray-300 rounded-md text-sm font-medium focus:outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition-all duration-150 bg-white"
                      >
                        <option value="confidence">Confidence</option>
                        <option value="value">Value</option>
                        <option value="page">Page Number</option>
                        <option value="category">Category</option>
                      </select>
                      <button
                        onClick={() => setSorting(prev => ({ ...prev, direction: prev.direction === 'asc' ? 'desc' : 'asc' }))}
                        className="px-3 py-2.5 border border-gray-300 bg-white hover:bg-blue-50 hover:border-blue-600 rounded-md transition-all duration-150 flex items-center"
                        title={sorting.direction === 'asc' ? 'Ascending Order' : 'Descending Order'}
                      >
                        {sorting.direction === 'asc' ? (
                          <SortAsc className="h-4 w-4 text-gray-700" />
                        ) : (
                          <SortDesc className="h-4 w-4 text-gray-700" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>

                {/* Results Summary */}
                <div className="mt-5 pt-5 border-t border-gray-200">
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <div className="flex items-center gap-2 text-sm text-gray-900">
                        <span className="font-medium">Results:</span>
                        <span className="inline-flex items-center px-2.5 py-1 bg-blue-100 text-blue-700 text-xs font-semibold rounded-md">
                          {filteredPdfValues.length} / {pdfValues.length}
                        </span>
                      </div>
                    </div>
                    {filters.searchTerm && (
                      <div className="flex items-center gap-2 text-xs text-gray-600">
                        <Filter className="h-3.5 w-3.5" />
                        <span>Active filter: <span className="font-medium text-gray-900">"{filters.searchTerm}"</span></span>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Main Content Grid - Changes based on validation mode */}
        {validationMode === 'audit' ? (
          // Full width audit panel when in audit mode
          <div className="w-full">
            <ComprehensiveDirectAuditPanel
              pdfValues={pdfValues}
              excelValues={excelValues}
              onStartAudit={startDirectAudit}
              loading={startingAudit}
            />
          </div>
        ) : (
          // Two-column layout for PDF mode
          <div className="flex flex-col lg:flex-row gap-6">
            {/* Document Viewer */}
            <div className='lg:w-1/2'>
              <InteractiveDocumentViewer
                validationData={validationData}
                currentPage={currentPage}
                setCurrentPage={setCurrentPage}
                showBoundingBoxes={showBoundingBoxes}
                canvasRef={canvasRef}
                overlayCanvasRef={overlayCanvasRef}
                onCanvasClick={handleCanvasClick}
                onCanvasMouseMove={handleCanvasMouseMove}
              />
            </div>

            {/* Validation Panel */}
            <div className="lg:w-1/2 flex flex-col">
              <ComprehensivePdfValuesPanel
                pdfValues={currentPageData}
                totalValues={filteredPdfValues.length}
                allValues={pdfValues.length}
                selectedValueId={selectedValueId}
                onValueSelect={setSelectedValueId}
                pagination={pagination}
                setPagination={setPagination}
                totalPages={totalPages}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const InteractiveDocumentViewer = ({
  validationData, currentPage, setCurrentPage,
  showBoundingBoxes,
  canvasRef, overlayCanvasRef, onCanvasClick, onCanvasMouseMove
}) => {
  const totalPages = validationData?.document_preview?.total_pages || 0;

  return (
    <div className="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm flex flex-col h-[570px]">
      <div className="px-6 py-5 border-b border-gray-200 flex items-center justify-between flex-shrink-0">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-1">Document Preview</h3>
          <p className="text-xs text-gray-500">Click highlighted values to inspect</p>
        </div>
        <div className="px-3 py-1.5 bg-blue-100 rounded-md text-xs font-semibold text-blue-700">
          Page {currentPage + 1} / {totalPages}
        </div>
      </div>

      <div className="relative bg-gray-100 overflow-auto p-4 flex-1">
        <div className="relative">
          <canvas
            ref={canvasRef}
            className="block"
            style={{ maxWidth: '100%', height: 'auto' }}
          />
          <canvas
            ref={overlayCanvasRef}
            onClick={onCanvasClick}
            onMouseMove={onCanvasMouseMove}
            className="absolute top-0 left-0 cursor-pointer"
            style={{
              maxWidth: '100%',
              height: 'auto',
              pointerEvents: showBoundingBoxes ? 'auto' : 'none'
            }}
          />
        </div>
      </div>

      <div className="flex items-center justify-between px-6 py-4 border-t border-gray-200 bg-white flex-shrink-0">
        <button
          onClick={() => setCurrentPage(Math.max(0, currentPage - 1))}
          disabled={currentPage === 0}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
        >
          Previous
        </button>

        <div className="flex items-center gap-1">
          {(() => {
            // Calculate which 4 pages to show
            const maxVisiblePages = 4;
            let startPage = Math.max(0, currentPage - Math.floor(maxVisiblePages / 2));
            let endPage = Math.min(totalPages, startPage + maxVisiblePages);

            // Adjust startPage if we're near the end
            if (endPage - startPage < maxVisiblePages) {
              startPage = Math.max(0, endPage - maxVisiblePages);
            }

            const pages = [];

            // Show first page and ellipsis if needed
            if (startPage > 0) {
              pages.push(
                <button
                  key={0}
                  onClick={() => setCurrentPage(0)}
                  className="w-8 h-8 text-xs font-medium rounded bg-gray-100 text-gray-700 hover:bg-gray-200 transition-colors"
                >
                  1
                </button>
              );
              if (startPage > 1) {
                pages.push(<span key="ellipsis-start" className="text-gray-400 px-1">...</span>);
              }
            }

            // Show the 4 visible pages
            for (let i = startPage; i < endPage; i++) {
              pages.push(
                <button
                  key={i}
                  onClick={() => setCurrentPage(i)}
                  className={`w-8 h-8 text-xs font-medium rounded transition-colors ${currentPage === i
                      ? 'bg-gray-900 text-white'
                      : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                    }`}
                >
                  {i + 1}
                </button>
              );
            }

            // Show ellipsis and last page if needed
            if (endPage < totalPages) {
              if (endPage < totalPages - 1) {
                pages.push(<span key="ellipsis-end" className="text-gray-400 px-1">...</span>);
              }
              pages.push(
                <button
                  key={totalPages - 1}
                  onClick={() => setCurrentPage(totalPages - 1)}
                  className="w-8 h-8 text-xs font-medium rounded bg-gray-100 text-gray-700 hover:bg-gray-200 transition-colors"
                >
                  {totalPages}
                </button>
              );
            }

            return pages;
          })()}
        </div>

        <button
          onClick={() => setCurrentPage(Math.min(totalPages - 1, currentPage + 1))}
          disabled={currentPage >= totalPages - 1}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
        >
          Next
        </button>
      </div>
    </div>
  );
};

const ComprehensivePdfValuesPanel = ({
  pdfValues, totalValues, allValues, selectedValueId, onValueSelect,
  pagination, setPagination, totalPages
}) => {
  return (
    <div className="bg-white border border-gray-200 rounded-lg overflow-hidden shadow-sm grid grid-rows-[auto_1fr] h-[570px]">
      <div className="px-6 py-5 border-b border-gray-200 flex items-center justify-between flex-shrink-0">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-1">Extracted Values</h3>
          <p className="text-xs text-gray-500">{pdfValues.length} of {totalValues} displayed</p>
        </div>

        {/* Pagination Controls */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setPagination(prev => ({ ...prev, currentPage: Math.max(0, prev.currentPage - 1) }))}
            disabled={pagination.currentPage === 0}
            className="px-3 py-1.5 text-sm font-medium border border-gray-300 bg-white rounded-md disabled:opacity-40 disabled:cursor-not-allowed hover:bg-gray-50 transition-colors"
          >
            Prev
          </button>
          <span className="text-xs text-gray-700 min-w-[40px] text-center">
            {pagination.currentPage + 1} / {totalPages}
          </span>
          <button
            onClick={() => setPagination(prev => ({ ...prev, currentPage: Math.min(totalPages - 1, prev.currentPage + 1) }))}
            disabled={pagination.currentPage >= totalPages - 1}
            className="px-3 py-1.5 text-sm font-medium border border-gray-300 bg-white rounded-md disabled:opacity-40 disabled:cursor-not-allowed hover:bg-gray-50 transition-colors"
          >
            Next
          </button>
        </div>
      </div>

      <div className="overflow-y-auto bg-gray-50 min-h-0">
        {pdfValues.map((value) => (
          <PdfValueCard
            key={value.id}
            value={value}
            isSelected={selectedValueId === value.id}
            onSelect={onValueSelect}
          />
        ))}

        {pdfValues.length === 0 && (
          <div className="flex items-center justify-center h-full">
            <div className="text-center">
              <div className="inline-flex items-center justify-center w-16 h-16 bg-gray-100 rounded-lg mb-4">
                <Search className="h-8 w-8 text-gray-400" />
              </div>
              <p className="text-sm font-medium text-gray-900 mb-1">No values found</p>
              <p className="text-xs text-gray-500">Try adjusting your search filters</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const PdfValueCard = ({ value, isSelected, onSelect }) => {
  const getConfidenceColor = (confidence) => {
    if (!confidence) return 'bg-gray-100 text-gray-700';
    if (confidence >= 0.8) return 'bg-green-100 text-green-700';
    if (confidence >= 0.6) return 'bg-yellow-100 text-yellow-700';
    return 'bg-red-100 text-red-700';
  };

  return (
    <div
      onClick={() => onSelect(value.id)}
      className={`px-6 py-4 border-b border-gray-200 cursor-pointer transition-colors bg-white ${isSelected
          ? 'border-l-4 border-l-blue-600 bg-blue-50/30'
          : 'hover:bg-gray-50/50'
        }`}
    >
      <div className="flex items-start justify-between">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-2 flex-wrap">
            <span className="text-sm font-semibold text-gray-900">{value.value}</span>
            <span className={`text-xs px-2 py-1 rounded font-medium ${getConfidenceColor(value.confidence)}`}>
              {Math.round((value.confidence || 0) * 100)}%
            </span>
            {value.user_modified && (
              <span className="text-xs px-2 py-1 rounded bg-purple-100 text-purple-700 font-medium">
                Modified
              </span>
            )}
          </div>
          <p className="text-sm text-gray-600 mb-2">
            {value.business_context?.semantic_meaning || 'No context available'}
          </p>
          <div className="flex items-center gap-2 text-xs text-gray-500">
            <span>Page {value.page_number}</span>
            <span>•</span>
            <span>{value.data_type}</span>
            <span>•</span>
            <span>{value.business_context?.business_category}</span>
          </div>
        </div>
      </div>
    </div>
  );
};

const ComprehensiveDirectAuditPanel = ({ pdfValues, excelValues, onStartAudit, loading }) => {
  const readyForAudit = pdfValues.length > 0;
  const excelCount = typeof excelValues === 'number' ? excelValues : (Array.isArray(excelValues) ? excelValues.length : 0);
  const totalValues = pdfValues.length + excelCount;

  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-200 bg-white">
        <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Initiate Validation Audit</h3>
      </div>

      <div className="p-6 bg-white space-y-6">
        {/* Coverage Stats */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          <div className="bg-white border border-gray-200 rounded-lg p-6 hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-red-50 rounded-lg">
                <FileText className="h-6 w-6 text-red-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">PDF Values</p>
                <p className="text-2xl font-semibold text-gray-900">{pdfValues.length}</p>
                <p className="text-xs text-gray-500 mt-1">Ready for validation</p>
              </div>
            </div>
          </div>
          <div className="bg-white border border-gray-200 rounded-lg p-6 hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-green-50 rounded-lg">
                <Table className="h-6 w-6 text-green-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">Excel Sources</p>
                <p className="text-2xl font-semibold text-gray-900">{excelCount}</p>
                <p className="text-xs text-gray-500 mt-1">Reference data points</p>
              </div>
            </div>
          </div>
        </div>

        {/* Start Audit Button */}
        <button
          onClick={onStartAudit}
          disabled={!readyForAudit || loading}
          className="w-full flex items-center justify-center gap-2 px-6 py-3.5 text-base font-semibold text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
        >
          <Play className="h-5 w-5" />
          <span>Start Validation Audit</span>
          <ArrowRight className="h-5 w-5" />
        </button>

        {/* Readiness Status */}
        <div className="pt-4 border-t border-gray-200">
          <div className="flex items-start gap-3">
            {readyForAudit ? (
              <div className="flex-shrink-0 p-2.5 bg-green-50 rounded-lg">
                <CheckCircle className="h-5 w-5 text-green-600" />
              </div>
            ) : (
              <div className="flex-shrink-0 p-2.5 bg-yellow-50 rounded-lg">
                <AlertTriangle className="h-5 w-5 text-yellow-600" />
              </div>
            )}
            <div>
              <p className="text-sm font-semibold text-gray-900 mb-0.5">
                {readyForAudit ? 'System Ready' : 'Processing Required'}
              </p>
              <p className="text-xs text-gray-600">
                {readyForAudit
                  ? `${totalValues} data points ready for validation`
                  : 'Complete document processing to enable audit'
                }
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ComprehensiveValidation;