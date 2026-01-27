import React from 'react';
import { cn } from './cn';

const TONES = {
  neutral: 'bg-gray-100 text-gray-400',
  error: 'bg-error-50 text-error-500',
};

const EmptyState = ({
  icon: Icon,
  tone = 'neutral',
  title,
  description,
  action,
  bordered = true,
  className = '',
}) => (
  <div
    className={cn(
      'flex flex-col items-center justify-center text-center px-6 py-12',
      bordered && 'bg-white border-2 border-dashed border-gray-200 rounded-card',
      className,
    )}
  >
    {Icon && (
      <div className={cn('w-12 h-12 rounded-full flex items-center justify-center mb-4', TONES[tone])}>
        <Icon className="w-6 h-6" />
      </div>
    )}
    <h3 className="text-base font-semibold text-gray-900 mb-1">{title}</h3>
    {description && <p className="text-sm text-gray-500 max-w-sm mb-4">{description}</p>}
    {action}
  </div>
);

export default EmptyState;
