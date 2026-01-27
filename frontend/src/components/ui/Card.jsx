import React from 'react';
import { cn } from './cn';

const Card = ({ padded = true, className = '', children }) => (
  <div
    className={cn(
      'bg-white border border-gray-200 rounded-card shadow-card',
      padded && 'p-6',
      className,
    )}
  >
    {children}
  </div>
);

export const CardHeader = ({ icon: Icon, title, subtitle, actions, className = '' }) => (
  <div className={cn('flex items-center justify-between gap-4 border-b border-gray-200 px-6 py-5', className)}>
    <div className="flex items-center gap-3 min-w-0">
      {Icon && (
        <div className="w-10 h-10 bg-brand-50 rounded-lg flex items-center justify-center flex-shrink-0">
          <Icon className="w-5 h-5 text-brand-600" />
        </div>
      )}
      <div className="min-w-0">
        <h2 className="text-base font-semibold text-gray-900 truncate">{title}</h2>
        {subtitle && <p className="text-sm text-gray-500 truncate">{subtitle}</p>}
      </div>
    </div>
    {actions && <div className="flex items-center gap-2 flex-shrink-0">{actions}</div>}
  </div>
);

export default Card;
