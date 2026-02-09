import React from 'react';
import { AlertTriangle } from 'lucide-react';
import Spinner from '../ui/Spinner';

// Presentational card for a process in flight (or failed): the extraction
// bars, the matching bar, or the failure message. Fed by the unified session
// summary's `phase` / `progress_detail` / `error`.
const ProgressBar = ({ done, total }) => (
  <div className="w-full bg-gray-200 rounded-full h-2">
    <div
      className="bg-brand-600 h-2 rounded-full transition-all duration-300"
      style={{ width: `${Math.min(100, ((done || 0) / total) * 100)}%` }}
    ></div>
  </div>
);

const ProcessingProgress = ({ phase, progressDetail, error, actions }) => {
  const detail = progressDetail || {};

  if (phase === 'failed') {
    return (
      <div className="bg-white border border-gray-300 rounded-lg p-10 shadow-lg flex flex-col items-center space-y-5 max-w-md w-full">
        <div className="inline-flex items-center justify-center w-12 h-12 bg-error-100 rounded-lg">
          <AlertTriangle className="h-6 w-6 text-error-600" />
        </div>
        <div className="text-center space-y-3 w-full">
          <p className="text-lg font-semibold text-gray-900">Processing Failed</p>
          <p className="text-sm text-gray-700">{error || detail.message || 'Processing failed'}</p>
          {actions}
        </div>
      </div>
    );
  }

  return (
    <div className="bg-white border border-gray-300 rounded-lg p-10 shadow-lg flex flex-col items-center space-y-5 max-w-md w-full">
      <Spinner size="xl" />
      <div className="text-center space-y-3 w-full">
        <p className="text-lg font-semibold text-gray-900">
          {phase === 'matching' ? 'Running Validation Audit' : 'Processing Documents'}
        </p>

        {phase === 'matching' ? (
          detail.total_batches > 0 ? (
            <div className="space-y-2">
              <ProgressBar done={Math.max(0, (detail.current_batch || 0) - 1)} total={detail.total_batches} />
              <p className="text-sm font-medium text-gray-700">
                Batch {detail.current_batch || 0} of {detail.total_batches}
              </p>
              {detail.message && (
                <p className="text-sm text-gray-600 leading-relaxed">{detail.message}</p>
              )}
            </div>
          ) : (
            <p className="text-sm text-gray-600">Initializing audit process. This may take a moment...</p>
          )
        ) : phase === 'extracting' ? (
          <div className="space-y-2">
            <p className="text-sm text-gray-700 font-medium">{detail.message || 'Processing...'}</p>
            {detail.total_pages > 0 && (
              <div className="space-y-1">
                <div className="flex justify-between text-xs text-gray-600">
                  <span>PDF Pages</span>
                  <span>{detail.pages_completed || 0}/{detail.total_pages}</span>
                </div>
                <ProgressBar done={detail.pages_completed} total={detail.total_pages} />
              </div>
            )}
            {detail.pdf_values_extracted > 0 && (
              <p className="text-xs text-gray-600">
                {detail.pdf_values_extracted} PDF values extracted
              </p>
            )}
            {detail.total_excel_cells > 0 && (
              <div className="space-y-1">
                <div className="flex justify-between text-xs text-gray-600">
                  <span>Excel embeddings</span>
                  <span>{detail.excel_embeddings_created || 0}/{detail.total_excel_cells}</span>
                </div>
                <ProgressBar done={detail.excel_embeddings_created} total={detail.total_excel_cells} />
              </div>
            )}
          </div>
        ) : (
          <p className="text-sm text-gray-600">Waiting for processing to start...</p>
        )}

        {actions}
      </div>
    </div>
  );
};

export default ProcessingProgress;
