import React from 'react';
import { cn } from './cn';

const VARIANTS = {
  success: 'bg-success-100 text-success-700',
  error: 'bg-error-100 text-error-700',
  warning: 'bg-warning-100 text-warning-700',
  info: 'bg-info-100 text-info-700',
  neutral: 'bg-gray-100 text-gray-600',
  accent: 'bg-accent-100 text-accent-700',
};

const Badge = ({ variant = 'neutral', icon: Icon, className = '', children }) => (
  <span
    className={cn(
      'inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium capitalize whitespace-nowrap',
      VARIANTS[variant],
      className,
    )}
  >
    {Icon && <Icon className="w-3 h-3" />}
    {children}
  </span>
);

// Session/job status → badge variant, shared by History, Upload, Admin, Audit.
// eslint-disable-next-line react-refresh/only-export-components -- variant maps belong with the Badge API
export const sessionStatusVariant = {
  completed: 'success',
  failed: 'error',
  error: 'error',
  processing: 'warning',
  running: 'warning',
  queued: 'warning',
  pending: 'warning',
  uploaded: 'neutral',
};

// Extraction-confidence → badge variant (absorbs the per-file color helpers).
// eslint-disable-next-line react-refresh/only-export-components -- variant maps belong with the Badge API
export const confidenceVariant = (confidence) => {
  if (confidence >= 0.8) return 'success';
  if (confidence >= 0.6) return 'warning';
  return 'error';
};

export default Badge;
