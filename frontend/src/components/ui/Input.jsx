import React, { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { cn } from './cn';

// Wrapper-driven focus/error styling: the inner <input> is borderless and the
// wrapper carries border + ring (the pattern already used across the app).
// Keep it this way — @tailwindcss/forms resets are neutralized by the
// focus:outline-none inner input.
export const Input = ({
  label,
  icon: Icon,
  error,
  hint,
  type = 'text',
  disabled = false,
  className = '',
  id,
  ...rest
}) => {
  const [revealed, setRevealed] = useState(false);
  const isPassword = type === 'password';
  const inputId = id || (label ? `input-${label.replace(/\s+/g, '-').toLowerCase()}` : undefined);

  return (
    <div className={cn('w-full', className)}>
      {label && (
        <label htmlFor={inputId} className="block text-sm font-medium text-gray-700 mb-1.5">
          {label}
        </label>
      )}
      <div
        className={cn(
          'flex items-center gap-2.5 border-[1.5px] rounded-lg px-3.5 transition-all duration-200 bg-white',
          error
            ? 'border-error-500 bg-error-50 focus-within:ring-4 focus-within:ring-error-100'
            : 'border-gray-300 focus-within:border-brand-600 focus-within:ring-4 focus-within:ring-brand-100',
          disabled && 'bg-gray-50 opacity-60',
        )}
      >
        {Icon && <Icon className="w-[18px] h-[18px] text-gray-400 flex-shrink-0" />}
        <input
          id={inputId}
          type={isPassword && revealed ? 'text' : type}
          disabled={disabled}
          className="w-full py-3 text-sm text-gray-900 placeholder-gray-400 bg-transparent border-0 p-0 focus:outline-none focus:ring-0"
          {...rest}
        />
        {isPassword && (
          <button
            type="button"
            tabIndex={-1}
            onClick={() => setRevealed((v) => !v)}
            className="text-gray-400 hover:text-gray-600 flex-shrink-0"
            aria-label={revealed ? 'Hide password' : 'Show password'}
          >
            {revealed ? <EyeOff className="w-[18px] h-[18px]" /> : <Eye className="w-[18px] h-[18px]" />}
          </button>
        )}
      </div>
      {error && <p className="mt-1.5 text-xs text-error-600">{error}</p>}
      {!error && hint && <p className="mt-1.5 text-xs text-gray-500">{hint}</p>}
    </div>
  );
};

export const Select = ({ label, error, disabled = false, className = '', id, children, ...rest }) => {
  const selectId = id || (label ? `select-${label.replace(/\s+/g, '-').toLowerCase()}` : undefined);
  return (
    <div className={cn('w-full', className)}>
      {label && (
        <label htmlFor={selectId} className="block text-sm font-medium text-gray-700 mb-1.5">
          {label}
        </label>
      )}
      <select
        id={selectId}
        disabled={disabled}
        className={cn(
          'w-full rounded-lg border-[1.5px] py-3 text-sm text-gray-900 transition-all duration-200',
          error
            ? 'border-error-500 bg-error-50 focus:border-error-500 focus:ring-4 focus:ring-error-100'
            : 'border-gray-300 focus:border-brand-600 focus:ring-4 focus:ring-brand-100',
          disabled && 'bg-gray-50 opacity-60',
        )}
        {...rest}
      >
        {children}
      </select>
      {error && <p className="mt-1.5 text-xs text-error-600">{error}</p>}
    </div>
  );
};

export default Input;
