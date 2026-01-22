import React, { useState } from 'react';
import { AlertTriangle, CheckCircle, XCircle, Eye, ChevronDown, ChevronUp, FileText, Table2 } from 'lucide-react';

const DiscrepancyList = ({ discrepancies = [] }) => {
  const [filter, setFilter] = useState('all');
  const [sortBy, setSortBy] = useState('confidence');
  const [expandedItems, setExpandedItems] = useState(new Set());

  const getStatusIcon = (status) => {
    switch (status) {
      case 'matched':
        return <CheckCircle className="h-6 w-6 text-green-600" />;
      case 'mismatched':
        return <XCircle className="h-6 w-6 text-red-600" />;
      case 'formatting_error':
        return <AlertTriangle className="h-6 w-6 text-yellow-600" />;
      default:
        return <Eye className="h-6 w-6 text-gray-600" />;
    }
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'matched':
        return (
          <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-800 border border-green-200">
            Matched
          </span>
        );
      case 'mismatched':
        return (
          <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-red-100 text-red-800 border border-red-200">
            Mismatched
          </span>
        );
      case 'formatting_error':
        return (
          <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-800 border border-yellow-200">
            Formatting Error
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-gray-100 text-gray-800 border border-gray-200">
            Unverifiable
          </span>
        );
    }
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'matched':
        return 'bg-white border-green-200 hover:border-green-300';
      case 'mismatched':
        return 'bg-white border-red-200 hover:border-red-300';
      case 'formatting_error':
        return 'bg-white border-yellow-200 hover:border-yellow-300';
      default:
        return 'bg-white border-gray-200 hover:border-gray-300';
    }
  };

  const getConfidenceColor = (confidence) => {
    const score = (confidence || 0) * 100;
    if (score >= 90) return 'text-green-700 bg-green-50 border-green-200';
    if (score >= 70) return 'text-blue-700 bg-blue-50 border-blue-200';
    if (score >= 50) return 'text-yellow-700 bg-yellow-50 border-yellow-200';
    return 'text-red-700 bg-red-50 border-red-200';
  };

  const toggleExpanded = (index) => {
    const newExpanded = new Set(expandedItems);
    // console.log('newExpanded', discrepancies);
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
      <div className="bg-white border border-gray-200 rounded-lg shadow-sm">
        <div className="px-6 py-4 border-b border-gray-200 bg-gray-50">
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide">Filters & Sorting</h3>
        </div>
        <div className="p-6">
          <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
            <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 w-full lg:w-auto">
              {/* Filter Control */}
              <div className="flex flex-col gap-2 w-full sm:w-auto">
                <label htmlFor="filter" className="text-xs font-semibold text-gray-700 uppercase tracking-wide">
                  Filter By Status
                </label>
                <select
                  id="filter"
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                  className="w-full sm:w-48 px-4 py-2.5 text-sm border border-gray-300 rounded-lg bg-white text-gray-900 font-medium focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition-all duration-150"
                >
                  <option value="all">All Items</option>
                  <option value="matched">Matched</option>
                  <option value="mismatched">Mismatched</option>
                  <option value="formatting_error">Formatting Errors</option>
                  <option value="unverifiable">Unverifiable</option>
                </select>
              </div>

              {/* Sort Control */}
              <div className="flex flex-col gap-2 w-full sm:w-auto">
                <label htmlFor="sort" className="text-xs font-semibold text-gray-700 uppercase tracking-wide">
                  Sort By
                </label>
                <select
                  id="sort"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="w-full sm:w-48 px-4 py-2.5 text-sm border border-gray-300 rounded-lg bg-white text-gray-900 font-medium focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition-all duration-150"
                >
                  <option value="confidence">Confidence Score</option>
                  <option value="slide">Slide Number</option>
                  <option value="status">Validation Status</option>
                </select>
              </div>
            </div>

            {/* Results Counter */}
            <div className="flex items-center gap-2 px-4 py-2 bg-blue-50 border border-blue-200 rounded-lg">
              <div className="w-2 h-2 bg-blue-600 rounded-full"></div>
              <span className="text-sm font-semibold text-blue-900">
                {filteredDiscrepancies.length} of {discrepancies.length} results
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Results List */}
      <div className="space-y-4">
        {filteredDiscrepancies.map((item, index) => (
          <div
            key={index}
            className={`border-2 rounded-lg overflow-hidden transition-all duration-200 shadow-sm ${getStatusColor(item.validation_status)} hover:shadow-md`}
          >
            <div className="p-6">
              <div className="flex items-start justify-between gap-6">
                <div className="flex items-start gap-4 flex-1 min-w-0">
                  {/* Status Icon */}
                  <div className="flex-shrink-0 p-3 bg-gray-50 rounded-lg border border-gray-200">
                    {getStatusIcon(item.validation_status)}
                  </div>

                  {/* Content */}
                  <div className="flex-1 min-w-0">
                    {/* Header Row */}
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                      <div className="flex items-center gap-3">
                        <h4 className="text-base font-semibold text-gray-900">
                          Slide {item?.pdf_value_id?.split("_")?.[1] ?? "N/A"}
                        </h4>
                        {getStatusBadge(item.validation_status)}
                      </div>
                      <span className={`inline-flex items-center px-3 py-1.5 rounded-lg text-xs font-semibold border ${getConfidenceColor(item.confidence)}`}>
                        {Math.round((item.confidence || 0) * 100)}% Confidence
                      </span>
                    </div>

                    {/* Values Comparison */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
                      {/* Presentation Value */}
                      <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
                        <div className="flex items-center gap-2 mb-3">
                          <FileText className="h-4 w-4 text-red-600" />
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
                          <Table2 className="h-4 w-4 text-green-600" />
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
                        <span className="inline-flex items-center px-3 py-1 rounded-md text-xs font-semibold bg-gray-100 text-gray-800 border border-gray-300">
                          {item.discrepancy_type?.replace(/_/g, ' ').toUpperCase()}
                        </span>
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
                  <div className="bg-gradient-to-br from-blue-50 to-gray-50 rounded-lg p-5 border border-blue-100">
                    <div className="flex items-center gap-2 mb-3">
                      <div className="w-1 h-5 bg-blue-600 rounded-full"></div>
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
        <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg py-20 px-4 text-center">
          <div className="inline-flex items-center justify-center w-20 h-20 bg-gray-100 rounded-full mb-5">
            <Eye className="h-10 w-10 text-gray-400" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">No validation results found</h3>
          <p className="text-sm text-gray-600 max-w-md mx-auto">
            No items match your current filter criteria. Try adjusting your filter or sort settings to view different results.
          </p>
        </div>
      )}
    </div>
  );
};

export default DiscrepancyList;