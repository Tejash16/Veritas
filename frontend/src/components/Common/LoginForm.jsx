import React, { useState } from 'react';
import { User, Lock } from 'lucide-react';
import { Input } from '../ui/Input';
import Button from '../ui/Button';
import { BRAND } from '../../config/branding.js';

// `error` stays in the prop contract; auth failures surface as toasts upstream.
// eslint-disable-next-line no-unused-vars
const LoginForm = ({ onLogin, loading, error }) => {
  const [credentials, setCredentials] = useState({ username: '', password: '' });
  const [submitting, setSubmitting] = useState(false);
  const [validationErrors, setValidationErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [isSubmitted, setIsSubmitted] = useState(false);

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setCredentials(prev => ({
      ...prev,
      [name]: value
    }));

    // Real-time validation
    if (touched[name] || isSubmitted) {
      validateField(name, value);
    }
  };

  const handleInputBlur = (e) => {
    const { name, value } = e.target;
    setTouched(prev => ({
      ...prev,
      [name]: true
    }));
    validateField(name, value);
  };

  const validateField = (name, value) => {
    const errors = { ...validationErrors };

    if (name === 'username') {
      if (!value.trim()) {
        errors.username = 'Username is required';
      } else if (value.length < 3) {
        errors.username = 'Username must be at least 3 characters';
      } else {
        delete errors.username;
      }
    }

    if (name === 'password') {
      if (!value) {
        errors.password = 'Password is required';
      } else if (value.length < 6) {
        errors.password = 'Password must be at least 6 characters';
      } else {
        delete errors.password;
      }
    }

    setValidationErrors(errors);
  };

  const validateForm = () => {
    const errors = {};

    if (!credentials.username.trim()) {
      errors.username = 'Username is required';
    } else if (credentials.username.length < 3) {
      errors.username = 'Username must be at least 3 characters';
    }

    if (!credentials.password) {
      errors.password = 'Password is required';
    } else if (credentials.password.length < 6) {
      errors.password = 'Password must be at least 6 characters';
    }

    setValidationErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsSubmitted(true);

    if (!validateForm()) return;

    setSubmitting(true);
    try {
      await onLogin(credentials);
    } finally {
      setSubmitting(false);
    }
  };

  // Field errors show only after the field is touched or the form submitted.
  const fieldError = (name) =>
    (touched[name] || isSubmitted) ? validationErrors[name] : undefined;

  return (
    <div className="w-full max-w-[420px]">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-2xl md:text-3xl font-semibold text-gray-900 mb-2 tracking-tight">
          Sign in to your account
        </h1>
        <p className="text-sm md:text-base text-gray-600 leading-relaxed">
          Enter your credentials to access your workspace
        </p>
      </div>

      {/* Form */}
      <form onSubmit={handleSubmit} className="space-y-5">
        <Input
          id="username"
          name="username"
          label="Username"
          icon={User}
          placeholder="Enter your username"
          value={credentials.username}
          onChange={handleInputChange}
          onBlur={handleInputBlur}
          error={fieldError('username')}
          disabled={loading || submitting}
          autoComplete="username"
        />

        <Input
          id="password"
          name="password"
          label="Password"
          type="password"
          icon={Lock}
          placeholder="Enter your password"
          value={credentials.password}
          onChange={handleInputChange}
          onBlur={handleInputBlur}
          error={fieldError('password')}
          disabled={loading || submitting}
          autoComplete="current-password"
        />

        <Button
          type="submit"
          fullWidth
          size="lg"
          loading={loading || submitting}
          className="mt-6"
        >
          {submitting ? 'Signing in...' : 'Sign in'}
        </Button>
      </form>

      {/* Footer */}
      <div className="mt-7 pt-4 border-t border-gray-200 text-center">
        <p className="text-sm text-gray-600">
          Powered by{' '}
          <a
            href={BRAND.companyUrl}
            className="text-brand-600 font-semibold hover:text-brand-700 hover:underline transition-colors duration-200"
            target="_blank"
            rel="noopener noreferrer"
          >
            {BRAND.companyShort}
          </a>
        </p>
        <p className="text-xs text-gray-500 mt-2">{BRAND.securityNote}</p>
      </div>
    </div>
  );
};

export default LoginForm;
