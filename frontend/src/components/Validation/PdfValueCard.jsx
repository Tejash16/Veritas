import React from 'react';

import Badge, { confidenceVariant } from '../ui/Badge';
import { cn } from '../ui/cn';

const PdfValueCard = ({ value, isSelected, onSelect }) => (
  <div
    onClick={() => onSelect(value.id)}
    className={cn(
      'px-6 py-4 border-b border-gray-200 cursor-pointer transition-colors bg-white',
      isSelected ? 'border-l-4 border-l-brand-600 bg-brand-50/30' : 'hover:bg-gray-50/50',
    )}
  >
    <div className="flex items-start justify-between">
      <div className="flex-1">
        <div className="flex items-center gap-2 mb-2 flex-wrap">
          <span className="text-sm font-semibold text-gray-900">{value.value}</span>
          <Badge variant={value.confidence ? confidenceVariant(value.confidence) : 'neutral'}>
            {Math.round((value.confidence || 0) * 100)}%
          </Badge>
          {value.user_modified && <Badge variant="accent">Modified</Badge>}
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

export default PdfValueCard;
