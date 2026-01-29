import React from 'react';
import { cn } from '../ui/cn';

const pageButton = (key, label, onClick, active = false) => (
  <button
    key={key}
    onClick={onClick}
    className={cn(
      'w-8 h-8 text-xs font-medium rounded transition-colors',
      active ? 'bg-gray-900 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200',
    )}
  >
    {label}
  </button>
);

const navButton = (label, onClick, disabled, compact = false) => (
  <button
    onClick={onClick}
    disabled={disabled}
    className={cn(
      'text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md',
      'hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150',
      compact ? 'px-3 py-1.5' : 'px-4 py-2',
    )}
  >
    {label}
  </button>
);

/**
 * Shared pager (0-based `page`).
 * variant "numbered": prev/next + a 4-page window with first/last + ellipses.
 * variant "compact": prev/next around an "x / y" readout.
 */
const PageControls = ({ page, totalPages, onChange, variant = 'numbered' }) => {
  const prev = () => onChange(Math.max(0, page - 1));
  const next = () => onChange(Math.min(totalPages - 1, page + 1));

  if (variant === 'compact') {
    return (
      <div className="flex items-center gap-2">
        {navButton('Prev', prev, page === 0, true)}
        <span className="text-xs text-gray-700 min-w-[40px] text-center">
          {page + 1} / {totalPages}
        </span>
        {navButton('Next', next, page >= totalPages - 1, true)}
      </div>
    );
  }

  const maxVisiblePages = 4;
  let startPage = Math.max(0, page - Math.floor(maxVisiblePages / 2));
  const endPage = Math.min(totalPages, startPage + maxVisiblePages);
  if (endPage - startPage < maxVisiblePages) {
    startPage = Math.max(0, endPage - maxVisiblePages);
  }

  const pages = [];
  if (startPage > 0) {
    pages.push(pageButton(0, 1, () => onChange(0)));
    if (startPage > 1) {
      pages.push(<span key="ellipsis-start" className="text-gray-400 px-1">...</span>);
    }
  }
  for (let i = startPage; i < endPage; i++) {
    pages.push(pageButton(i, i + 1, () => onChange(i), page === i));
  }
  if (endPage < totalPages) {
    if (endPage < totalPages - 1) {
      pages.push(<span key="ellipsis-end" className="text-gray-400 px-1">...</span>);
    }
    pages.push(pageButton(totalPages - 1, totalPages, () => onChange(totalPages - 1)));
  }

  return (
    <div className="flex items-center justify-between w-full">
      {navButton('Previous', prev, page === 0)}
      <div className="flex items-center gap-1">{pages}</div>
      {navButton('Next', next, page >= totalPages - 1)}
    </div>
  );
};

export default PageControls;
