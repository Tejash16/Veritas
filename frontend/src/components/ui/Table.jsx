import React from 'react';
import { cn } from './cn';
import Card from './Card';

const ALIGN = { left: 'text-left', center: 'text-center', right: 'text-right' };

export const Table = ({ className = '', children }) => (
  <Card padded={false} className={cn('overflow-hidden', className)}>
    <div className="overflow-x-auto">
      <table className="w-full text-sm">{children}</table>
    </div>
  </Card>
);

export const THead = ({ children }) => (
  <thead>
    <tr className="bg-gray-50 border-b border-gray-200 text-xs font-semibold text-gray-500 uppercase tracking-wide">
      {children}
    </tr>
  </thead>
);

export const TH = ({ align = 'left', className = '', children }) => (
  <th className={cn('px-4 sm:px-6 py-3 font-semibold', ALIGN[align], className)}>{children}</th>
);

export const TBody = ({ children }) => (
  <tbody className="divide-y divide-gray-100">{children}</tbody>
);

export const TR = ({ onClick, className = '', children }) => (
  <tr
    onClick={onClick}
    className={cn('hover:bg-gray-50 transition-colors', onClick && 'cursor-pointer', className)}
  >
    {children}
  </tr>
);

export const TD = ({ align = 'left', className = '', children }) => (
  <td className={cn('px-4 sm:px-6 py-3.5 text-gray-700', ALIGN[align], className)}>{children}</td>
);

export default Table;
