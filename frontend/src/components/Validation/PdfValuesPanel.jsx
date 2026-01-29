import React from 'react';
import { Search } from 'lucide-react';

import Card from '../ui/Card';
import EmptyState from '../ui/EmptyState';
import PageControls from './PageControls';
import PdfValueCard from './PdfValueCard';

const PdfValuesPanel = ({
  pdfValues, totalValues, selectedValueId, onValueSelect,
  pagination, setPagination, totalPages
}) => {
  return (
    <Card padded={false} className="overflow-hidden grid grid-rows-[auto_1fr] h-[570px]">
      <div className="px-6 py-5 border-b border-gray-200 flex items-center justify-between flex-shrink-0">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 uppercase tracking-wide mb-1">Extracted Values</h3>
          <p className="text-xs text-gray-500">{pdfValues.length} of {totalValues} displayed</p>
        </div>

        <PageControls
          variant="compact"
          page={pagination.currentPage}
          totalPages={totalPages}
          onChange={(page) => setPagination(prev => ({ ...prev, currentPage: page }))}
        />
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
          <EmptyState
            bordered={false}
            icon={Search}
            title="No values found"
            description="Try adjusting your search filters"
            className="h-full"
          />
        )}
      </div>
    </Card>
  );
};

export default PdfValuesPanel;
