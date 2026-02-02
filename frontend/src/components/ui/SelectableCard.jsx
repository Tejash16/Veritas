import React from 'react';
import { cn } from './cn';

// Radio-style option card: render a group of these inside a role="radiogroup"
// wrapper. Selection is fully controlled via `selected` / `onSelect`.
const SelectableCard = ({ icon: Icon, title, subtitle, selected = false, onSelect, className = '' }) => (
  <button
    type="button"
    role="radio"
    aria-checked={selected}
    onClick={onSelect}
    className={cn(
      'w-full flex items-start gap-3 p-4 text-left rounded-card shadow-card border transition-all',
      'focus:outline-none focus:ring-2 focus:ring-brand-600 focus:ring-offset-2',
      selected
        ? 'border-brand-600 bg-accent-50 ring-1 ring-brand-600'
        : 'border-gray-200 bg-white hover:border-brand-300',
      className,
    )}
  >
    {Icon && (
      <div
        className={cn(
          'w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0 transition-colors',
          selected ? 'bg-accent-400 text-brand-950' : 'bg-gray-100 text-gray-600',
        )}
      >
        <Icon className="w-5 h-5" />
      </div>
    )}
    <div className="min-w-0 pt-0.5">
      <p className="text-sm font-semibold text-gray-900">{title}</p>
      {subtitle && <p className="text-xs text-gray-500 mt-0.5">{subtitle}</p>}
    </div>
  </button>
);

export default SelectableCard;
