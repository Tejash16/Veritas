import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'react-hot-toast';
import { Lock, Eye, EyeOff, Loader, ShieldAlert, KeyRound } from 'lucide-react';
import { authService } from '../../services/auth';

const PasswordField = ({ id, label, value, onChange, error, disabled, autoComplete }) => {
  const [show, setShow] = useState(false);

  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-gray-700 mb-2">
        {label}
      </label>
      <div
        className={`relative flex items-center bg-white border-[1.5px] rounded-lg transition-all duration-200
          ${error
            ? 'border-red-500 bg-red-50'
            : 'border-gray-300 hover:border-gray-400 focus-within:border-blue-600 focus-within:ring-4 focus-within:ring-blue-100'
          }`}
      >
        <Lock className="absolute left-3.5 w-[18px] h-[18px] text-gray-400" />
        <input
          id={id}
          type={show ? 'text' : 'password'}
          value={value}
          onChange={onChange}
          disabled={disabled}
          autoComplete={autoComplete}
          className="w-full pl-11 pr-12 py-3 bg-transparent border-none text-gray-900 text-sm placeholder:text-gray-400 focus:outline-none disabled:opacity-50"
        />
        <button
          type="button"
          onClick={() => setShow((s) => !s)}
          className="absolute right-3 p-1.5 hover:bg-gray-100 rounded-md text-gray-400"
          aria-label={show ? 'Hide password' : 'Show password'}
          tabIndex={-1}
        >
          {show ? <EyeOff className="w-[18px] h-[18px]" /> : <Eye className="w-[18px] h-[18px]" />}
        </button>
      </div>
      {error && <p className="mt-1.5 text-xs font-medium text-red-600">{error}</p>}
    </div>
  );
};

const ChangePasswordPage = ({ onSuccess, forced = false }) => {
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const validate = () => {
    const next = {};
    if (!currentPassword) next.currentPassword = 'Current password is required';
    if (!newPassword) {
      next.newPassword = 'New password is required';
    } else if (newPassword.length < 8) {
      next.newPassword = 'New password must be at least 8 characters';
    } else if (new TextEncoder().encode(newPassword).length > 72) {
      next.newPassword = 'New password must not exceed 72 bytes';
    } else if (newPassword === currentPassword) {
      next.newPassword = 'New password must differ from the current one';
    }
    if (confirmPassword !== newPassword) next.confirmPassword = 'Passwords do not match';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!validate()) return;

    try {
      setSubmitting(true);
      const tokenPair = await authService.changePassword(currentPassword, newPassword);
      toast.success('Password changed successfully');
      onSuccess?.(tokenPair);
      navigate('/upload', { replace: true });
    } catch (error) {
      toast.error(error.message || 'Failed to change password');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex items-center justify-center px-4 py-8 sm:py-16">
      <div className="w-full max-w-[420px] bg-white border border-gray-200 rounded-xl shadow-sm p-6 sm:p-8">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 bg-blue-50 rounded-lg flex items-center justify-center">
            <KeyRound className="w-5 h-5 text-blue-600" />
          </div>
          <h1 className="text-xl sm:text-2xl font-semibold text-gray-900 tracking-tight">
            Change Password
          </h1>
        </div>

        {forced ? (
          <div className="flex gap-3 mt-4 mb-6 p-3.5 bg-amber-50 border border-amber-200 rounded-lg">
            <ShieldAlert className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
            <p className="text-sm text-amber-800">
              You must set a new password before you can continue.
            </p>
          </div>
        ) : (
          <p className="text-sm text-gray-600 mb-6">
            Choose a new password for your account.
          </p>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <PasswordField
            id="current-password"
            label="Current password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            error={errors.currentPassword}
            disabled={submitting}
            autoComplete="current-password"
          />
          <PasswordField
            id="new-password"
            label="New password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            error={errors.newPassword}
            disabled={submitting}
            autoComplete="new-password"
          />
          <PasswordField
            id="confirm-password"
            label="Confirm new password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            error={errors.confirmPassword}
            disabled={submitting}
            autoComplete="new-password"
          />

          <button
            type="submit"
            disabled={submitting}
            className="w-full mt-6 px-6 py-3 bg-blue-600 hover:bg-blue-700 active:scale-[0.98] text-white text-sm font-semibold rounded-lg transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          >
            {submitting ? (
              <>
                <Loader className="w-[18px] h-[18px] animate-spin" />
                Changing password...
              </>
            ) : (
              'Change password'
            )}
          </button>

          {!forced && (
            <button
              type="button"
              onClick={() => navigate(-1)}
              disabled={submitting}
              className="w-full px-6 py-3 bg-white border-[1.5px] border-gray-300 hover:bg-gray-50 text-gray-700 text-sm font-semibold rounded-lg transition-all duration-200 disabled:opacity-60"
            >
              Cancel
            </button>
          )}
        </form>
      </div>
    </div>
  );
};

export default ChangePasswordPage;
