import React, { useEffect } from 'react';
import { X } from 'lucide-react';
import { cn } from './cn';

const SIZES = { sm: 'max-w-md', md: 'max-w-lg' };

const TONES = {
  neutral: 'bg-brand-50 text-brand-600',
  danger: 'bg-error-50 text-error-600',
};

const Modal = ({
  open,
  onClose,
  title,
  icon: Icon,
  tone = 'neutral',
  size = 'sm',
  dismissable = true,
  footer,
  children,
}) => {
  useEffect(() => {
    if (!open || !dismissable) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, dismissable, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onMouseDown={dismissable ? onClose : undefined}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={typeof title === 'string' ? title : undefined}
        onMouseDown={(e) => e.stopPropagation()}
        className={cn('w-full bg-white rounded-card shadow-modal', SIZES[size])}
      >
        <div className="flex items-start justify-between gap-4 px-6 pt-6">
          <div className="flex items-center gap-3">
            {Icon && (
              <div className={cn('w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0', TONES[tone])}>
                <Icon className="w-5 h-5" />
              </div>
            )}
            <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
          </div>
          {dismissable && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="text-gray-400 hover:text-gray-600 transition-colors p-1 -m-1"
            >
              <X className="w-5 h-5" />
            </button>
          )}
        </div>
        <div className="px-6 py-4 text-sm text-gray-600">{children}</div>
        {footer && <div className="flex justify-end gap-3 px-6 pb-6">{footer}</div>}
      </div>
    </div>
  );
};

export default Modal;
