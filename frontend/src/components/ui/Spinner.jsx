import React from 'react';
import { Loader2 } from 'lucide-react';
import { cn } from './cn';

const SIZES = {
  sm: 'h-4 w-4',
  md: 'h-8 w-8',
  lg: 'h-12 w-12',
  xl: 'h-16 w-16',
};

const Spinner = ({ size = 'md', text = '', className = '' }) => (
  <div className={cn('flex flex-col items-center justify-center space-y-2', className)}>
    <Loader2 className={cn('animate-spin text-brand-600', SIZES[size])} />
    {text && <p className="text-sm text-gray-600 animate-pulse">{text}</p>}
  </div>
);

export default Spinner;
