import React, { useState, useCallback, useEffect, useRef } from 'react';
import { useDropzone } from 'react-dropzone';
import { useNavigate } from 'react-router-dom';
import {
  Upload, CheckCircle, X, FileText, Table, Brain,
  ArrowRight, AlertTriangle, ArrowLeftRight
} from 'lucide-react';
import toast from 'react-hot-toast';

import apiService from '../../services/api';
import { BRAND } from '../../config/branding.js';
import { RECONCILIATION_TYPES } from '../../config/reconciliationTypes.js';
import Card, { CardHeader } from '../ui/Card';
import Button from '../ui/Button';
import Badge from '../ui/Badge';
import Spinner from '../ui/Spinner';
import SelectableCard from '../ui/SelectableCard';

// Polling bounds: give up after 5 consecutive failed polls, or when the
// worker reports no progress change for 10 minutes (embedding is quota-paced
// server-side, so total time is unbounded — only a stall means failure).
const POLL_INTERVAL_MS = 7000;
const POLL_STALL_MS = 10 * 60 * 1000;
const MAX_CONSECUTIVE_ERRORS = 5;

const PROCESS_STEPS = [
  { icon: Upload, title: 'Upload', description: 'Add your PDF and Excel source' },
  { icon: Brain, title: 'AI extraction', description: 'Values extracted with full context' },
  { icon: CheckCircle, title: 'Review & audit', description: 'Verify findings interactively' },
];

// One side of the document pair: overline label, dropzone box, staged-file row.
const DropSlot = ({ dropzone, file, overline, label, hint, kind, disabled, onClear }) => {
  const { getRootProps, getInputProps, isDragActive } = dropzone;
  const isPdf = kind === 'pdf';
  const SlotIcon = isPdf ? FileText : Table;
  return (
    <div>
      <p className="text-[11px] font-semibold tracking-widest uppercase text-gray-400 mb-2">
        {overline}
      </p>
      <div
        {...getRootProps()}
        className={`border-2 border-dashed rounded-lg p-6 min-h-[136px] flex items-center justify-center transition-all duration-150 ${disabled
          ? 'border-gray-200 bg-gray-50 opacity-60 cursor-not-allowed'
          : isDragActive
            ? 'border-brand-600 bg-accent-50 cursor-pointer'
            : 'border-gray-300 bg-white hover:border-brand-400 cursor-pointer'
          }`}
      >
        <input {...getInputProps()} />
        {file ? (
          <div className="flex items-center gap-3 text-left w-full">
            <div className={`flex-shrink-0 p-2 rounded-lg ${isPdf ? 'bg-error-50' : 'bg-success-50'}`}>
              <SlotIcon className={`h-5 w-5 ${isPdf ? 'text-error-600' : 'text-success-600'}`} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 truncate">{file.name}</p>
              <p className="text-xs text-gray-500">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
            </div>
            {!disabled && (
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); onClear(); }}
                className="flex-shrink-0 p-1.5 text-gray-400 hover:text-error-600 hover:bg-error-50 rounded-lg transition-colors duration-150"
                aria-label={`Remove ${isPdf ? 'PDF' : 'Excel'} file`}
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
        ) : (
          <div className="text-center space-y-2">
            <div className="inline-flex items-center justify-center w-10 h-10 bg-gray-100 rounded-lg">
              <Upload className="h-5 w-5 text-gray-500" />
            </div>
            <p className="text-sm font-medium text-gray-900">
              {isDragActive ? 'Drop file here' : label}
            </p>
            <p className="text-xs text-gray-500">{hint}</p>
          </div>
        )}
      </div>
    </div>
  );
};

const EnhancedFileUpload = () => {
  const navigate = useNavigate();

  // Core state (server side)
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);

  // NEW: local staging before hitting backend
  const [staged, setStaged] = useState({ pdf: null, excel: null });

  // Reconciliation category — only enabled types run the real pipeline
  const [selectedType, setSelectedType] = useState('reporting-source');
  const activeType = RECONCILIATION_TYPES.find((t) => t.id === selectedType);
  const isFunctional = activeType.enabled;

  // Processing status state
  const [processingStatus, setProcessingStatus] = useState(null);
  const [processingError, setProcessingError] = useState(null);
  const pollingIntervalRef = useRef(null);
  const pollStartRef = useRef(null);
  const lastProgressRef = useRef(null);
  const consecutiveErrorsRef = useRef(0);

  // Compute presence from staged files
  const hasPDF = !!staged.pdf;
  const hasExcel = !!staged.excel;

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
      toast.error(msg);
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

      // Any change in reported progress resets the stall clock
      const progressKey = JSON.stringify(status.progress ?? null);
      if (progressKey !== lastProgressRef.current) {
        lastProgressRef.current = progressKey;
        pollStartRef.current = Date.now();
      }

      // If processing is complete, stop polling and navigate
      if (status.status === 'completed') {
        stopPolling();
        setProcessing(false);
        toast.success('Processing completed successfully');
        navigate(`/validation/${sid}`);
      } else if (status.status === 'failed') {
        failProcessing(status.error || status.progress?.message || 'Processing failed');
        toast.error(status.error || 'Processing failed');
      } else if (Date.now() - pollStartRef.current > POLL_STALL_MS) {
        failProcessing('Processing stalled — no progress from the server for 10 minutes. Please try again later.');
      }
    } catch (error) {
      console.error('Error polling status:', error);
      consecutiveErrorsRef.current += 1;
      if (
        consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS ||
        Date.now() - pollStartRef.current > POLL_STALL_MS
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
      toast.error('Please upload both a PDF and an Excel file');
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

      // Start polling for status, bounded by stall detection + consecutive-error cap
      pollStartRef.current = Date.now();
      lastProgressRef.current = null;
      consecutiveErrorsRef.current = 0;
      pollingIntervalRef.current = setInterval(() => {
        pollProcessingStatus(sid);
      }, POLL_INTERVAL_MS);

      // Also poll immediately
      pollProcessingStatus(sid);
    } catch (error) {
      toast.error(error.message || 'Processing failed');
      setProcessing(false);
    }
  };

  const clearFiles = () => {
    setStaged({ pdf: null, excel: null });
    setUploadedFiles([]);
    setSessionId(null);
  };

  // Two typed dropzones feeding staged.{excel,pdf}; dropping again replaces
  const zonesDisabled = uploading || processing || !isFunctional;
  const onRejected = useCallback((rejections) => {
    rejections.forEach((r) => toast.error(`Unsupported file: ${r.file.name}`));
  }, []);

  const excelDrop = useDropzone({
    onDrop: (files) => files[0] && setStaged((prev) => ({ ...prev, excel: files[0] })),
    onDropRejected: onRejected,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
      'application/vnd.ms-excel.sheet.macroEnabled.12': ['.xlsm'],
    },
    maxFiles: 1,
    multiple: false,
    disabled: zonesDisabled,
  });

  const pdfDrop = useDropzone({
    onDrop: (files) => files[0] && setStaged((prev) => ({ ...prev, pdf: files[0] })),
    onDropRejected: onRejected,
    accept: { 'application/pdf': ['.pdf'] },
    maxFiles: 1,
    multiple: false,
    disabled: zonesDisabled,
  });

  return (
    <>
      {/* Processing Overlay */}
      {processing && (
        <div className="fixed inset-0 bg-white/98 backdrop-blur flex items-center justify-center z-50 p-4">
          <div className="bg-white border border-gray-300 rounded-lg p-10 shadow-lg flex flex-col items-center space-y-5 max-w-md w-full">
            {processingError ? (
              <>
                <div className="inline-flex items-center justify-center w-12 h-12 bg-error-100 rounded-lg">
                  <AlertTriangle className="h-6 w-6 text-error-600" />
                </div>
                <div className="text-center space-y-3 w-full">
                  <p className="text-lg font-semibold text-gray-900">Processing Failed</p>
                  <p className="text-sm text-gray-700">{processingError}</p>
                  <Button
                    className="mt-2"
                    onClick={() => {
                      setProcessing(false);
                      setProcessingError(null);
                      setProcessingStatus(null);
                    }}
                  >
                    Dismiss
                  </Button>
                </div>
              </>
            ) : (
              <>
                <Spinner size="xl" />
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
                              className="bg-brand-600 h-2 rounded-full transition-all duration-300"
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

      <div className="min-h-screen bg-gray-50">
        <div className="max-w-4xl mx-auto px-4 py-8 sm:py-12">
          {/* Heading */}
          <div className="space-y-1.5">
            <p className="text-xs font-semibold tracking-widest uppercase text-brand-600">
              New reconciliation
            </p>
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-gray-900">
              What would you like to reconcile?
            </h1>
            <p className="text-sm text-gray-500">
              Pick a document pair, then upload both sides for automated verification.
            </p>
          </div>

          {/* Reconciliation type cards */}
          <div role="radiogroup" aria-label="Reconciliation type" className="grid sm:grid-cols-2 gap-3 mt-6">
            {RECONCILIATION_TYPES.map((type) => (
              <SelectableCard
                key={type.id}
                icon={type.icon}
                title={type.title}
                subtitle={type.subtitle}
                selected={selectedType === type.id}
                onSelect={() => setSelectedType(type.id)}
              />
            ))}
          </div>

          {/* Upload panel for the selected type */}
          <Card padded={false} className="mt-6">
            <CardHeader
              icon={activeType.icon}
              title={activeType.title}
              subtitle={`Upload the ${activeType.sourceLabel.toLowerCase()} and the ${activeType.verifyLabel.toLowerCase()} to compare.`}
              actions={!isFunctional && <Badge variant="accent">Coming soon</Badge>}
            />
            <div className="p-6 grid sm:grid-cols-[1fr_auto_1fr] gap-4 items-center">
              <DropSlot
                dropzone={excelDrop}
                file={staged.excel}
                overline="Source"
                label={activeType.sourceLabel}
                hint={activeType.sourceHint}
                kind="excel"
                disabled={zonesDisabled}
                onClear={() => setStaged((prev) => ({ ...prev, excel: null }))}
              />
              <div className="hidden sm:flex items-center justify-center text-gray-400 pt-6">
                <ArrowLeftRight className="h-5 w-5" />
              </div>
              <DropSlot
                dropzone={pdfDrop}
                file={staged.pdf}
                overline="To verify"
                label={activeType.verifyLabel}
                hint={activeType.verifyHint}
                kind="pdf"
                disabled={zonesDisabled}
                onClear={() => setStaged((prev) => ({ ...prev, pdf: null }))}
              />
            </div>
            <div className="flex flex-col-reverse sm:flex-row justify-between items-center gap-4 border-t border-gray-200 px-6 py-4">
              <Button
                variant="ghost"
                className="w-full sm:w-auto"
                disabled={processing || (!hasPDF && !hasExcel)}
                onClick={clearFiles}
              >
                Clear files
              </Button>
              <Button
                className="w-full sm:w-auto"
                size="lg"
                onClick={startComprehensiveProcessing}
                disabled={processing || uploading || !hasPDF || !hasExcel || !isFunctional}
              >
                <span>Start validation analysis</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </Card>

          {/* Process Strip */}
          <div className="mt-10 grid sm:grid-cols-3 gap-4">
            {PROCESS_STEPS.map((step, index) => (
              <Card key={step.title} padded={false} className="flex items-center gap-3 p-4">
                <div className="w-9 h-9 bg-brand-50 rounded-lg flex items-center justify-center flex-shrink-0">
                  <step.icon className="w-[18px] h-[18px] text-brand-600" />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-gray-900">
                    {index + 1}. {step.title}
                  </p>
                  <p className="text-xs text-gray-500 truncate">{step.description}</p>
                </div>
              </Card>
            ))}
          </div>

          {/* Footer */}
          <p className="mt-10 text-center text-xs text-gray-500">
            Powered by {BRAND.company}
          </p>
        </div>
      </div>
    </>
  );
};

export default EnhancedFileUpload;
