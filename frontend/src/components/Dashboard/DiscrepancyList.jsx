import React, { useState } from 'react';
import { AlertTriangle, CheckCircle, XCircle, Eye, ChevronDown, ChevronUp, FileText, Table2 } from 'lucide-react';

import Badge, { confidenceVariant } from '../ui/Badge';
import Card from '../ui/Card';
import EmptyState from '../ui/EmptyState';
import { Select } from '../ui/Input';
import { cn } from '../ui/cn';

const STATUS = {
  matched: { label: 'Matched', variant: 'success', icon: <CheckCircle className="h-6 w-6 text-success-600" /> },
  mismatched: { label: 'Mismatched', variant: 'error', icon: <XCircle className="h-6 w-6 text-error-600" /> },
  formatting_error: { label: 'Formatting Error', variant: 'warning', icon: <AlertTriangle className="h-6 w-6 text-warning-600" /> },
};
const STATUS_FALLBACK = { label: 'Unverifiable', variant: 'neutral', icon: <Eye className="h-6 w-6 text-gray-600" /> };

const statusMeta = (status) => STATUS[status] || STATUS_FALLBACK;

const CARD_BORDER = {
  matched: 'border-success-200 hover:border-success-300',
  mismatched: 'border-error-200 hover:border-error-300',
  formatting_error: 'border-warning-200 hover:border-warning-300',
};

const DiscrepancyList = ({ discrepancies = [] }) => {
  const [filter, setFilter] = useState('all');
  const [sortBy, setSortBy] = useState('confidence');
  const [expandedItems, setExpandedItems] = useState(new Set());

  const toggleExpanded = (index) => {
    const newExpanded = new Set(expandedItems);
    if (newExpanded.has(index)) {
      newExpanded.delete(index);
    } else {
      newExpanded.add(index);
    }
    setExpandedItems(newExpanded);
  };

  const filteredDiscrepancies = discrepancies
    .filter(item => filter === 'all' || item.validation_status === filter)
    .sort((a, b) => {
      switch (sortBy) {
        case 'confidence':
          // Backend field is `confidence` (also rendered below) — not confidence_score
          return (b.confidence || 0) - (a.confidence || 0);
        case 'slide':
          return (a.pdf_slide || 0) - (b.pdf_slide || 0);
        case 'status':
          return a.validation_status.localeCompare(b.validation_status);
        default:
          return 0;
      }
    });

  return (
    <div className="space-y-6">
      {/* Header Section */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-4 border-b border-gray-200">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Validation Details</h2>
          <p className="text-sm text-gray-600 mt-1">
            Review and analyze individual validation results
          </p>
        </div>
      </div>

      {/* Filters and Controls */}
      <Card padded={false}>
        <div className="px-6 py-4 border-b border-gray-200 bg-gray-50">
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Filters & Sorting</h3>
        </div>
        <div className="p-6">
          <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
            <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 w-full lg:w-auto">
              <Select
                label="Filter by status"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                className="sm:w-48"
              >
                <option value="all">All Items</option>
                <option value="matched">Matched</option>
                <option value="mismatched">Mismatched</option>
                <option value="formatting_error">Formatting Errors</option>
                <option value="unverifiable">Unverifiable</option>
              </Select>

              <Select
                label="Sort by"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="sm:w-48"
              >
                <option value="confidence">Confidence Score</option>
                <option value="slide">Slide Number</option>
                <option value="status">Validation Status</option>
              </Select>
            </div>

            {/* Results Counter */}
            <div className="flex items-center gap-2 px-4 py-2 bg-brand-50 border border-brand-200 rounded-lg">
              <div className="w-2 h-2 bg-brand-600 rounded-full"></div>
              <span className="text-sm font-semibold text-brand-900">
                {filteredDiscrepancies.length} of {discrepancies.length} results
              </span>
            </div>
          </div>
        </div>
      </Card>

      {/* Results List */}
      <div className="space-y-4">
        {filteredDiscrepancies.map((item, index) => (
          <div
            key={index}
            className={cn(
              'bg-white border-2 rounded-lg overflow-hidden transition-all duration-200 shadow-sm hover:shadow-md',
              CARD_BORDER[item.validation_status] || 'border-gray-200 hover:border-gray-300',
            )}
          >
            <div className="p-6">
              <div className="flex items-start justify-between gap-6">
                <div className="flex items-start gap-4 flex-1 min-w-0">
                  {/* Status Icon */}
                  <div className="flex-shrink-0 p-3 bg-gray-50 rounded-lg border border-gray-200">
                    {statusMeta(item.validation_status).icon}
                  </div>

                  {/* Content */}
                  <div className="flex-1 min-w-0">
                    {/* Header Row */}
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                      <div className="flex items-center gap-3">
                        <h4 className="text-base font-semibold text-gray-900">
                          Slide {item?.pdf_value_id?.split("_")?.[1] ?? "N/A"}
                        </h4>
                        <Badge variant={statusMeta(item.validation_status).variant}>
                          {statusMeta(item.validation_status).label}
                        </Badge>
                      </div>
                      <Badge variant={confidenceVariant(item.confidence || 0)}>
                        {Math.round((item.confidence || 0) * 100)}% Confidence
                      </Badge>
                    </div>

                    {/* Values Comparison */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
                      {/* Presentation Value */}
                      <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
                        <div className="flex items-center gap-2 mb-3">
                          <FileText className="h-4 w-4 text-error-600" />
                          <p className="text-xs font-bold text-gray-700 uppercase tracking-wide">
                            PDF Presentation
                          </p>
                        </div>
                        <div className="space-y-2">
                          <p className="text-base font-semibold text-gray-900">{item.pdf_value}</p>
                          {item.pdf_context && (
                            <p className="text-xs text-gray-600 leading-relaxed line-clamp-2">
                              {item.pdf_context}
                            </p>
                          )}
                        </div>
                      </div>

                      {/* Excel Value */}
                      <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
                        <div className="flex items-center gap-2 mb-3">
                          <Table2 className="h-4 w-4 text-success-600" />
                          <p className="text-xs font-bold text-gray-700 uppercase tracking-wide">
                            Excel Source
                          </p>
                        </div>
                        <div className="space-y-2">
                          <p className="text-base font-semibold text-gray-900">
                            {item?.excel_match?.excel_value || 'Not Available'}
                          </p>
                          {item?.excel_match?.sheet_name && (
                            <p className="text-xs text-gray-600">
                              Sheet: {item.excel_match.sheet_name}
                            </p>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Discrepancy Type Badge */}
                    {item.validation_status !== 'matched' && item.discrepancy_type && (
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-gray-600 uppercase tracking-wide">
                          Issue Type:
                        </span>
                        <Badge variant="neutral">
                          {item.discrepancy_type?.replace(/_/g, ' ').toUpperCase()}
                        </Badge>
                      </div>
                    )}
                  </div>
                </div>

                {/* Expand Button */}
                <button
                  onClick={() => toggleExpanded(index)}
                  className="flex-shrink-0 p-2.5 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-all duration-150 border border-gray-200"
                  aria-label={expandedItems.has(index) ? 'Collapse details' : 'Expand details'}
                >
                  {expandedItems.has(index) ? (
                    <ChevronUp className="h-5 w-5" />
                  ) : (
                    <ChevronDown className="h-5 w-5" />
                  )}
                </button>
              </div>

              {/* Expanded Content */}
              {expandedItems.has(index) && (
                <div className="mt-6 pt-6 border-t border-gray-200">
                  <div className="bg-gradient-to-br from-brand-50 to-gray-50 rounded-lg p-5 border border-brand-100">
                    <div className="flex items-center gap-2 mb-3">
                      <div className="w-1 h-5 bg-brand-600 rounded-full"></div>
                      <h5 className="text-xs font-bold text-gray-900 uppercase tracking-wide">
                        AI Analysis & Reasoning
                      </h5>
                    </div>
                    <p className="text-sm text-gray-800 leading-relaxed">
                      {item.audit_reasoning || 'No detailed reasoning available.'}
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Empty State */}
      {filteredDiscrepancies.length === 0 && (
        <EmptyState
          icon={Eye}
          title="No validation results found"
          description="No items match your current filter criteria. Try adjusting your filter or sort settings to view different results."
        />
      )}
    </div>
  );
};

export default DiscrepancyList;
