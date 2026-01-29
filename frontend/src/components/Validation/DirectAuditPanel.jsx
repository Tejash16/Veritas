import React from 'react';
import {
  AlertTriangle, ArrowRight, CheckCircle, FileText, Play, Table
} from 'lucide-react';

import Card from '../ui/Card';
import Button from '../ui/Button';

const DirectAuditPanel = ({ pdfValues, excelValues, onStartAudit, loading }) => {
  const readyForAudit = pdfValues.length > 0;
  const excelCount = typeof excelValues === 'number' ? excelValues : (Array.isArray(excelValues) ? excelValues.length : 0);
  const totalValues = pdfValues.length + excelCount;

  return (
    <Card padded={false} className="overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-200">
        <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Initiate Validation Audit</h3>
      </div>

      <div className="p-6 space-y-6">
        {/* Coverage Stats */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          <Card className="hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-error-50 rounded-lg">
                <FileText className="h-6 w-6 text-error-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">PDF Values</p>
                <p className="text-2xl font-semibold text-gray-900">{pdfValues.length}</p>
                <p className="text-xs text-gray-500 mt-1">Ready for validation</p>
              </div>
            </div>
          </Card>
          <Card className="hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-success-50 rounded-lg">
                <Table className="h-6 w-6 text-success-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">Excel Sources</p>
                <p className="text-2xl font-semibold text-gray-900">{excelCount}</p>
                <p className="text-xs text-gray-500 mt-1">Reference data points</p>
              </div>
            </div>
          </Card>
        </div>

        {/* Start Audit Button */}
        <Button
          size="lg"
          fullWidth
          icon={Play}
          loading={loading}
          disabled={!readyForAudit}
          onClick={onStartAudit}
          className="py-3.5 text-base"
        >
          Start Validation Audit
          <ArrowRight className="h-5 w-5" />
        </Button>

        {/* Readiness Status */}
        <div className="pt-4 border-t border-gray-200">
          <div className="flex items-start gap-3">
            {readyForAudit ? (
              <div className="flex-shrink-0 p-2.5 bg-success-50 rounded-lg">
                <CheckCircle className="h-5 w-5 text-success-600" />
              </div>
            ) : (
              <div className="flex-shrink-0 p-2.5 bg-warning-50 rounded-lg">
                <AlertTriangle className="h-5 w-5 text-warning-600" />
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
    </Card>
  );
};

export default DirectAuditPanel;
