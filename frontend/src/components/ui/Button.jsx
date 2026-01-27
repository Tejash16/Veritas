import React from 'react';
import { Loader2 } from 'lucide-react';
import { cn } from './cn';

const VARIANTS = {
  primary:
    'bg-brand-600 hover:bg-brand-700 text-white font-semibold border border-transparent',
  secondary:
    'bg-white hover:bg-gray-50 text-gray-700 font-medium border-[1.5px] border-gray-300',
  danger:
    'bg-error-600 hover:bg-error-700 text-white font-semibold border border-transparent',
  ghost:
    'bg-transparent hover:bg-gray-100 text-gray-600 font-medium border border-transparent',
};

const SIZES = {
  sm: 'px-3 py-1.5 text-xs gap-1.5',
  md: 'px-4 py-2 text-sm gap-2',
  lg: 'px-6 py-3 text-sm gap-2',
};

const ICON_SIZES = { sm: 'w-3.5 h-3.5', md: 'w-[18px] h-[18px]', lg: 'w-[18px] h-[18px]' };

const Button = ({
  variant = 'primary',
  size = 'md',
  icon: Icon,
  loading = false,
  fullWidth = false,
  disabled = false,
  type = 'button',
  className = '',
  children,
  ...rest
}) => (
  <button
    type={type}
    disabled={disabled || loading}
    className={cn(
      'inline-flex items-center justify-center rounded-lg transition-all duration-200',
      'active:scale-[0.98] focus:outline-none focus:ring-2 focus:ring-brand-600 focus:ring-offset-2',
      'disabled:opacity-60 disabled:cursor-not-allowed disabled:active:scale-100',
      VARIANTS[variant],
      SIZES[size],
      fullWidth && 'w-full',
      className,
    )}
    {...rest}
  >
    {loading ? (
      <Loader2 className={cn('animate-spin', ICON_SIZES[size])} />
    ) : (
      Icon && <Icon className={ICON_SIZES[size]} />
    )}
    {children}
  </button>
);

export default Button;
