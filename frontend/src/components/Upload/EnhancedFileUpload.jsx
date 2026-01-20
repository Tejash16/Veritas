import React, { useState, useCallback, useEffect, useRef } from 'react';
import { useDropzone } from 'react-dropzone';
import { useNavigate } from 'react-router-dom';
import {
  Upload, CheckCircle, X, FileText, Table, Brain,
  ArrowRight, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

import { apiService } from '../../services/api';
import LoadingSpinner from '../Common/LoadingSpinner';

// Polling bounds: give up after ~10 minutes or 5 consecutive failed polls
const POLL_INTERVAL_MS = 7000;
const POLL_DEADLINE_MS = 10 * 60 * 1000;
const MAX_CONSECUTIVE_ERRORS = 5;

const EnhancedFileUpload = () => {
  const navigate = useNavigate();

  // Core state (server side)
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);

  // NEW: local staging before hitting backend
  const [staged, setStaged] = useState({ pdf: null, excel: null });

  // Processing status state
  const [processingStatus, setProcessingStatus] = useState(null);
  const [processingError, setProcessingError] = useState(null);
  const pollingIntervalRef = useRef(null);
  const pollStartRef = useRef(null);
  const consecutiveErrorsRef = useRef(0);

  // Compute presence from staged files
  const hasPDF = !!staged.pdf;
  const hasExcel = !!staged.excel;

  // File pick handling (stage locally, do NOT call backend here)
  const onDrop = useCallback(async (acceptedFiles) => {
    if (acceptedFiles.length === 0) return;

    const next = { ...staged };

    for (const f of acceptedFiles) {
      const name = (f.name || '').toLowerCase();
      const type = (f.type || '').toLowerCase();
      const ext = name.split('.').pop();

      const isPDF = type === 'application/pdf' || ext === 'pdf';
      const isExcel =
        type.startsWith('application/vnd.ms-excel') ||
        type === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' ||
        ['xls', 'xlsx', 'xlsm'].includes(ext);

      if (isPDF) {
        if (next.pdf) { toast.error('Only one PDF can be uploaded.'); continue; }
        next.pdf = f;
      } else if (isExcel) {
        if (next.excel) { toast.error('Only one Excel file can be uploaded.'); continue; }
        next.excel = f;
      } else {
        toast.error(`Unsupported file: ${f.name}`);
      }
    }

    setStaged(next);
  }, [staged]);

  // Keep this helper for server upload (used once when starting)
  const uploadFiles = async (files) => {
    setUploading(true);
    try {
      const formData = new FormData();
      files.forEach(file => formData.append('files', file));
      if (sessionId) formData.append('session_id', sessionId); // keep same session if exists

      const response = await apiService.uploadDocuments(formData);

      setUploadedFiles(prev => {
        const existingIds = new Set(prev.map(d => d.id));
        const incoming = (response.documents || []).filter(d => !existingIds.has(d.id));
        return [...prev, ...incoming];
      });
      setSessionId(response.session_id || sessionId);
      return response.session_id || sessionId;
    } catch (error) {
      const msg = error?.response?.data?.detail || error.message || 'Upload failed';
      toast.error('Upload failed: ' + msg);
      throw error;
    } finally {
      setUploading(false);
    }
  };

  const stopPolling = useCallback(() => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current);
      pollingIntervalRef.current = null;
    }
  }, []);

  // Terminal failure: stop polling, keep the overlay up in its error state
  const failProcessing = useCallback((message) => {
    stopPolling();
    setProcessingError(message);
  }, [stopPolling]);

  // Polling function to check processing status ({status, progress, error})
  const pollProcessingStatus = useCallback(async (sid) => {
    try {
      const status = await apiService.getProcessingStatus(sid);
      consecutiveErrorsRef.current = 0;
      setProcessingStatus(status);

      // If processing is complete, stop polling and navigate
      if (status.status === 'completed') {
        stopPolling();
        setProcessing(false);
        toast.success('Processing completed successfully!');
        navigate(`/validation/${sid}`);
      } else if (status.status === 'failed') {
        failProcessing(status.error || status.progress?.message || 'Processing failed');
        toast.error(status.error || 'Processing failed');
      } else if (Date.now() - pollStartRef.current > POLL_DEADLINE_MS) {
        failProcessing('Processing timed out. The server may be overloaded — please try again later.');
      }
    } catch (error) {
      console.error('Error polling status:', error);
      consecutiveErrorsRef.current += 1;
      if (
        consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS ||
        Date.now() - pollStartRef.current > POLL_DEADLINE_MS
      ) {
        failProcessing('Lost connection to the server while processing. Please try again.');
      }
    }
  }, [navigate, stopPolling, failProcessing]);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
      }
    };
  }, []);

  const startComprehensiveProcessing = async () => {
    if (!hasPDF || !hasExcel) {
      toast.error('Please upload both a PDF and an Excel file.');
      return;
    }

    setProcessing(true);
    setProcessingStatus(null);
    setProcessingError(null);

    try {
      // Send BOTH staged files together in one request (single session)
      const sid = await uploadFiles([staged.pdf, staged.excel]);

      // Queue processing for that session (202 — the worker picks up the job)
      await apiService.processDocuments(sid);

      // Start polling for status, bounded by deadline + consecutive-error cap
      pollStartRef.current = Date.now();
      consecutiveErrorsRef.current = 0;
      pollingIntervalRef.current = setInterval(() => {
        pollProcessingStatus(sid);
      }, POLL_INTERVAL_MS);

      // Also poll immediately
      pollProcessingStatus(sid);
    } catch (error) {
      const msg = error.message || 'Processing failed';
      toast.error('Processing failed: ' + msg);
      setProcessing(false);
    }
  };

  // Remove staged or server files
  const removeFile = (fileId) => {
    // For locally staged items we use synthetic ids: 'staged-pdf' / 'staged-excel'
    if (fileId === 'staged-pdf') {
      setStaged(prev => ({ ...prev, pdf: null }));
      return;
    }
    if (fileId === 'staged-excel') {
      setStaged(prev => ({ ...prev, excel: null }));
      return;
    }

    // If ever showing server docs (after upload), allow clearing UI state
    setUploadedFiles(prev => {
      const next = prev.filter(file => file.id !== fileId);
      if (next.length === 0) setSessionId(null);
      return next;
    });
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls']
    },
    disabled: uploading || processing || (hasPDF && hasExcel)
  });

  // Build a list to render (prefer staged before server docs)
  const stagedList = [
    staged.pdf && { id: 'staged-pdf', filename: staged.pdf.name, file_size: staged.pdf.size, document_type: 'pdf' },
    staged.excel && { id: 'staged-excel', filename: staged.excel.name, file_size: staged.excel.size, document_type: 'excel' },
  ].filter(Boolean);

  const showList = (stagedList.length > 0) ? stagedList : uploadedFiles;

  return (
    <>
      {/* Processing Overlay */}
      {processing && (
        <div className="fixed inset-0 bg-white/98 backdrop-blur flex items-center justify-center z-50 p-4">
          <div className="bg-white border border-gray-300 rounded-lg p-10 shadow-lg flex flex-col items-center space-y-5 max-w-md w-full">
            {processingError ? (
              <>
                <div className="inline-flex items-center justify-center w-12 h-12 bg-red-100 rounded-lg">
                  <AlertTriangle className="h-6 w-6 text-red-600" />
                </div>
                <div className="text-center space-y-3 w-full">
                  <p className="text-lg font-semibold text-gray-900">Processing Failed</p>
                  <p className="text-sm text-gray-700">{processingError}</p>
                  <button
                    onClick={() => {
                      setProcessing(false);
                      setProcessingError(null);
                      setProcessingStatus(null);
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
                <div className="text-center space-y-3 w-full">
                  <p className="text-lg font-semibold text-gray-900">Processing Documents</p>
                  {processingStatus?.progress ? (
                    <div className="space-y-2">
                      <p className="text-sm text-gray-700 font-medium">
                        {processingStatus.progress.message || 'Processing...'}
                      </p>
                      {processingStatus.progress.total_pages > 0 && (
                        <div className="space-y-1">
                          <div className="flex justify-between text-xs text-gray-600">
                            <span>PDF Pages</span>
                            <span>{processingStatus.progress.pages_completed || 0}/{processingStatus.progress.total_pages}</span>
                          </div>
                          <div className="w-full bg-gray-200 rounded-full h-2">
                            <div
                              className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                              style={{
                                width: `${((processingStatus.progress.pages_completed || 0) / processingStatus.progress.total_pages) * 100}%`
                              }}
                            ></div>
                          </div>
                        </div>
                      )}
                      {processingStatus.progress.pdf_values_extracted > 0 && (
                        <p className="text-xs text-gray-600">
                          {processingStatus.progress.pdf_values_extracted} PDF values extracted
                        </p>
                      )}
                      {processingStatus.progress.excel_embeddings_created > 0 && (
                        <p className="text-xs text-gray-600">
                          {processingStatus.progress.excel_embeddings_created}/{processingStatus.progress.total_excel_cells} Excel embeddings created
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className="text-sm text-gray-600">Initializing processing...</p>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      <div className="min-h-screen bg-white">
        <div className="w-full px-4 sm:px-6 lg:px-8 py-12 sm:py-16">
          {/* Header */}
          <div className="mb-12">
            <div className="border-l-4 border-blue-600 pl-6 mb-8">
              <h1 className="text-2xl sm:text-3xl font-semibold text-gray-900 tracking-tight mb-2">
                Document Upload & Validation
              </h1>
              <p className="text-sm text-gray-600">
                Upload your presentation and source files for automated validation
              </p>
            </div>
          </div>

          {/* Upload Section */}
          <div className="bg-gray-50 border border-gray-200 rounded-lg">
            {/* Section Header */}
            <div className="px-6 py-4 border-b border-gray-200 bg-white">
              <h2 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">File Upload</h2>
            </div>

            {/* Upload Zone */}
            <div className="p-6">
              <div
                {...getRootProps()}
                className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-all duration-150 ${isDragActive
                  ? 'border-blue-600 bg-blue-50'
                  : 'border-gray-300 bg-white hover:border-blue-400'
                  } ${(uploading || processing || (hasPDF && hasExcel)) ? 'pointer-events-none opacity-50' : ''}`}
              >
                <input {...getInputProps()} />
                {uploading ? (
                  <div className="py-6">
                    <LoadingSpinner size="xl" text="Uploading..." />
                  </div>
                ) : showList.length > 0 ? (
                  <div className="space-y-3">
                    <div className="inline-flex items-center justify-center w-12 h-12 bg-green-100 rounded-lg">
                      <CheckCircle className="h-6 w-6 text-green-700" />
                    </div>
                    <div>
                      <p className="text-base font-medium text-gray-900 mb-1">
                        {hasPDF && hasExcel ? 'Files Ready' : 'File Uploaded'}
                      </p>
                      <p className="text-sm text-gray-600">
                        {hasPDF && hasExcel
                          ? 'All required files uploaded. Review below and start analysis.'
                          : 'Upload the remaining file to proceed.'}
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="inline-flex items-center justify-center w-12 h-12 bg-gray-100 rounded-lg">
                      <Upload className="h-6 w-6 text-gray-600" />
                    </div>
                    <div className="space-y-1">
                      <p className="text-base font-medium text-gray-900">
                        {isDragActive ? 'Drop files here' : 'Select files to upload'}
                      </p>
                      <p className="text-sm text-gray-500">
                        Drag and drop or click to browse
                      </p>
                    </div>
                    <div className="pt-4 mt-4 border-t border-gray-200">
                      <div className="flex items-center justify-center gap-6 text-xs text-gray-600">
                        <div className="flex items-center gap-1.5">
                          <FileText className="h-3.5 w-3.5 text-red-600" />
                          <span>PDF Presentation</span>
                        </div>
                        <div className="w-px h-4 bg-gray-300"></div>
                        <div className="flex items-center gap-1.5">
                          <Table className="h-3.5 w-3.5 text-green-600" />
                          <span>Excel Spreadsheet</span>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Uploaded Files */}
          {showList.length > 0 && (
            <div className="mt-8 bg-gray-50 border border-gray-200 rounded-lg">
              <div className="px-6 py-4 border-b border-gray-200 bg-white">
                <h2 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Uploaded Documents</h2>
              </div>

              <div className="divide-y divide-gray-200 bg-white">
                {showList.map((file) => (
                  <div key={file.id} className="px-6 py-4 hover:bg-gray-50/50 transition-colors duration-100">
                    <div className="flex items-center gap-4">
                      {/* File Icon */}
                      <div className={`flex-shrink-0 p-2 rounded ${file.document_type === 'pdf'
                        ? 'bg-red-50'
                        : 'bg-green-50'
                        }`}>
                        {file.document_type === 'pdf' ? (
                          <FileText className="h-5 w-5 text-red-600" />
                        ) : (
                          <Table className="h-5 w-5 text-green-600" />
                        )}
                      </div>

                      {/* File Info */}
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-900 truncate mb-1">{file.filename}</p>
                        <div className="flex items-center gap-4 text-xs text-gray-500">
                          <span>{(((file.file_size ?? 0) / 1024 / 1024).toFixed(2))} MB</span>
                          <span className="w-px h-3 bg-gray-300"></span>
                          <span className="uppercase">{file.document_type}</span>
                          <span className="w-px h-3 bg-gray-300"></span>
                          <span className="inline-flex items-center gap-1.5 text-green-700 font-medium">
                            <div className="w-1.5 h-1.5 bg-green-600 rounded-full"></div>
                            Ready
                          </span>
                        </div>
                      </div>

                      {/* Remove Button */}
                      <button
                        onClick={() => removeFile(file.id)}
                        className="flex-shrink-0 p-2 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors duration-150 disabled:opacity-40"
                        disabled={processing}
                        aria-label="Remove file"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Actions */}
          {(hasPDF || hasExcel) && (
            <div className="mt-8 -mb-8 flex flex-col-reverse sm:flex-row justify-between items-center gap-4 border-t border-gray-200 pt-6">
              <button
                onClick={() => {
                  setStaged({ pdf: null, excel: null });
                  setUploadedFiles([]);
                  setSessionId(null);
                }}
                disabled={processing}
                className="w-full sm:w-auto px-5 py-2.5 border border-gray-300 rounded-md text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
              >
                Clear Files
              </button>

              <button
                onClick={startComprehensiveProcessing}
                disabled={processing || uploading || !hasPDF || !hasExcel}
                className="w-full sm:w-auto px-6 py-2.5 border border-transparent rounded-md text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-2 transition-colors duration-150"
              >
                <span>Start Validation Analysis</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Process Overview */}
          <div className="mt-16 border-t border-gray-200 pt-8 -mb-8">
            <div className="mb-8">
              <h3 className="text-lg font-semibold text-gray-900 mb-2 text-center">Validation Process</h3>
              <p className="text-sm text-gray-600 text-center">Automated document validation in four steps</p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-12 gap-y-8">
              {/* Step 1 */}
              <div className="flex gap-4">
                <div className="flex-shrink-0">
                  <div className="w-8 h-8 rounded bg-blue-600 flex items-center justify-center">
                    <span className="text-white text-sm font-semibold">1</span>
                  </div>
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 mb-1.5">Data Extraction</h4>
                  <p className="text-sm text-gray-600 leading-relaxed">
                    AI extracts all numerical values and data points from both documents with full context
                  </p>
                </div>
              </div>

              {/* Step 2 */}
              <div className="flex gap-4">
                <div className="flex-shrink-0">
                  <div className="w-8 h-8 rounded bg-blue-600 flex items-center justify-center">
                    <span className="text-white text-sm font-semibold">2</span>
                  </div>
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 mb-1.5">Cross-Reference Analysis</h4>
                  <p className="text-sm text-gray-600 leading-relaxed">
                    System validates extracted values against source data to identify discrepancies
                  </p>
                </div>
              </div>

              {/* Step 3 */}
              <div className="flex gap-4">
                <div className="flex-shrink-0">
                  <div className="w-8 h-8 rounded bg-blue-600 flex items-center justify-center">
                    <span className="text-white text-sm font-semibold">3</span>
                  </div>
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 mb-1.5">Review & Verification</h4>
                  <p className="text-sm text-gray-600 leading-relaxed">
                    Review flagged items and verify AI findings through an interactive interface
                  </p>
                </div>
              </div>

              {/* Step 4 */}
              <div className="flex gap-4">
                <div className="flex-shrink-0">
                  <div className="w-8 h-8 rounded bg-blue-600 flex items-center justify-center">
                    <span className="text-white text-sm font-semibold">4</span>
                  </div>
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 mb-1.5">Excel Viewer & Reports</h4>
                  <p className="text-sm text-gray-600 leading-relaxed">
                    View validation results alongside your spreadsheet with interactive source cell navigation.
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Footer */}
          <div className="mt-16 pt-12 border-t border-gray-200">
            <div className="flex flex-col sm:flex-row items-center justify-center gap-6 text-xs text-gray-500">
              <div className="flex items-center gap-2">
                <span>Powered by Orbicle Labs Pvt. Ltd.</span>
              </div>
              <div className="flex items-center gap-2">
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
};

export default EnhancedFileUpload;
