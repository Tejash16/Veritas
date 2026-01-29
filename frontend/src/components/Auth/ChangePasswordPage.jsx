import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Lock, ShieldAlert, KeyRound } from 'lucide-react';
import { authService } from '../../services/auth';
import { Input } from '../ui/Input';
import Button from '../ui/Button';
import Card from '../ui/Card';
import PageHeader from '../ui/PageHeader';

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
      toast.error(error.message || 'Password change failed');
    } finally {
      setSubmitting(false);
    }
  };

  const form = (
    <form onSubmit={handleSubmit} className="space-y-5">
      <Input
        id="current-password"
        type="password"
        label="Current password"
        icon={Lock}
        value={currentPassword}
        onChange={(e) => setCurrentPassword(e.target.value)}
        error={errors.currentPassword}
        disabled={submitting}
        autoComplete="current-password"
      />
      <Input
        id="new-password"
        type="password"
        label="New password"
        icon={Lock}
        value={newPassword}
        onChange={(e) => setNewPassword(e.target.value)}
        error={errors.newPassword}
        disabled={submitting}
        autoComplete="new-password"
      />
      <Input
        id="confirm-password"
        type="password"
        label="Confirm new password"
        icon={Lock}
        value={confirmPassword}
        onChange={(e) => setConfirmPassword(e.target.value)}
        error={errors.confirmPassword}
        disabled={submitting}
        autoComplete="new-password"
      />

      <Button
        type="submit"
        fullWidth
        size="lg"
        loading={submitting}
        className="mt-6"
      >
        {submitting ? 'Changing password...' : 'Change password'}
      </Button>

      {!forced && (
        <Button
          type="button"
          variant="secondary"
          fullWidth
          size="lg"
          onClick={() => navigate(-1)}
          disabled={submitting}
        >
          Cancel
        </Button>
      )}
    </form>
  );

  if (forced) {
    // Forced mode: centered standalone card — the user must set a new password
    // before continuing anywhere else in the app.
    return (
      <div className="flex items-center justify-center px-4 py-8 sm:py-16">
        <Card className="w-full max-w-[420px] sm:p-8">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 bg-brand-50 rounded-lg flex items-center justify-center">
              <KeyRound className="w-5 h-5 text-brand-600" />
            </div>
            <h1 className="text-xl sm:text-2xl font-semibold text-gray-900 tracking-tight">
              Change Password
            </h1>
          </div>

          <div className="flex gap-3 mt-4 mb-6 p-3.5 bg-warning-50 border border-warning-200 rounded-lg">
            <ShieldAlert className="w-5 h-5 text-warning-600 flex-shrink-0 mt-0.5" />
            <p className="text-sm text-warning-800">
              You must set a new password before you can continue.
            </p>
          </div>

          {form}
        </Card>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <PageHeader
        icon={KeyRound}
        title="Change Password"
        subtitle="Choose a new password for your account."
      />
      <Card className="max-w-md">
        {form}
      </Card>
    </div>
  );
};

export default ChangePasswordPage;
