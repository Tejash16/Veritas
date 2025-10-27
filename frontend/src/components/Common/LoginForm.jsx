import React, { useState } from 'react';
import { User, Lock, Eye, EyeOff, CheckCircle2, Loader, AlertCircle } from 'lucide-react';

const LoginForm = ({ onLogin, loading, error }) => {
  const [credentials, setCredentials] = useState({ username: '', password: '' });
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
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

  const togglePasswordVisibility = () => {
    setShowPassword(!showPassword);
  };

  const getInputStatus = (fieldName) => {
    if (!touched[fieldName] && !isSubmitted) return '';
    if (validationErrors[fieldName]) return 'error';
    if (credentials[fieldName] && !validationErrors[fieldName]) return 'success';
    return '';
  };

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

      {/* Error Alert */}
      {error && (
        <div className="flex items-start gap-3 bg-red-50 border border-red-200 rounded-lg p-4 mb-6">
          <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
          <span className="text-sm font-medium text-red-700">{error}</span>
        </div>
      )}

      {/* Form */}
      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Username Input */}
        <div>
          <label htmlFor="username" className="block text-sm font-medium text-gray-700 mb-2">
            Username
          </label>
          <div className={`relative flex items-center bg-white border-[1.5px] rounded-lg transition-all duration-200
            ${validationErrors.username && (touched.username || isSubmitted)
              ? 'border-red-500 bg-red-50'
              : credentials.username && !validationErrors.username
                ? 'border-green-500'
                : 'border-gray-300 hover:border-gray-400 focus-within:border-blue-600 focus-within:ring-4 focus-within:ring-blue-100'
            }`}
          >
            <User className={`absolute left-3.5 w-[18px] h-[18px] transition-colors duration-200
              ${validationErrors.username && (touched.username || isSubmitted)
                ? 'text-red-500'
                : credentials.username && !validationErrors.username
                  ? 'text-green-500'
                  : 'text-gray-500'
              }`}
            />
            <input
              type="text"
              id="username"
              name="username"
              placeholder="Enter your username"
              className="w-full pl-11 pr-4 py-3 bg-transparent border-none text-gray-900 text-sm placeholder:text-gray-400 focus:outline-none disabled:opacity-50 disabled:cursor-not-allowed"
              value={credentials.username}
              onChange={handleInputChange}
              onBlur={handleInputBlur}
              disabled={loading || submitting}
              autoComplete="username"
            />
            {getInputStatus('username') === 'success' && (
              <CheckCircle2 className="absolute right-3.5 w-[18px] h-[18px] text-green-500" />
            )}
          </div>
          {validationErrors.username && (touched.username || isSubmitted) && (
            <p className="mt-1.5 text-xs font-medium text-red-600">{validationErrors.username}</p>
          )}
        </div>

        {/* Password Input */}
        <div>
          <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-2">
            Password
          </label>
          <div className={`relative flex items-center bg-white border-[1.5px] rounded-lg transition-all duration-200
            ${validationErrors.password && (touched.password || isSubmitted)
              ? 'border-red-500 bg-red-50'
              : credentials.password && !validationErrors.password
                ? 'border-green-500'
                : 'border-gray-300 hover:border-gray-400 focus-within:border-blue-600 focus-within:ring-4 focus-within:ring-blue-100'
            }`}
          >
            <Lock className={`absolute left-3.5 w-[18px] h-[18px] transition-colors duration-200
              ${validationErrors.password && (touched.password || isSubmitted)
                ? 'text-red-500'
                : credentials.password && !validationErrors.password
                  ? 'text-green-500'
                  : 'text-gray-500'
              }`}
            />
            <input
              type={showPassword ? 'text' : 'password'}
              id="password"
              name="password"
              placeholder="Enter your password"
              className="w-full pl-11 pr-12 py-3 bg-transparent border-none text-gray-900 text-sm placeholder:text-gray-400 focus:outline-none disabled:opacity-50 disabled:cursor-not-allowed"
              value={credentials.password}
              onChange={handleInputChange}
              onBlur={handleInputBlur}
              disabled={loading || submitting}
              autoComplete="current-password"
            />
            <button
              type="button"
              className="absolute right-3 p-1.5 hover:bg-gray-100 rounded-md transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-40"
              onClick={togglePasswordVisibility}
              disabled={loading || submitting}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? (
                <EyeOff className="w-[18px] h-[18px] text-gray-600" />
              ) : (
                <Eye className="w-[18px] h-[18px] text-gray-600" />
              )}
            </button>
          </div>
          {validationErrors.password && (touched.password || isSubmitted) && (
            <p className="mt-1.5 text-xs font-medium text-red-600">{validationErrors.password}</p>
          )}
        </div>

        {/* Submit Button */}
        <button
          type="submit"
          className="w-full mt-6 px-6 py-3 bg-blue-600 hover:bg-blue-700 active:scale-[0.98] text-white text-sm font-semibold rounded-lg transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          disabled={loading || submitting}
        >
          {submitting ? (
            <>
              <Loader className="w-[18px] h-[18px] animate-spin" />
              <span>Signing in...</span>
            </>
          ) : (
            <span>Sign in</span>
          )}
        </button>
      </form>

      {/* Footer */}
      <div className="mt-7 pt-4 border-t border-gray-200 text-center">
        <p className="text-sm text-gray-600">
          Powered by{' '}
          <a
            href="https://docrack.ai"
            className="text-blue-600 font-semibold hover:text-blue-700 hover:underline transition-colors duration-200"
            target="_blank"
            rel="noopener noreferrer"
          >
            Orbicle Labs
          </a>
        </p>
        <p className="text-xs text-gray-500 mt-2">Secure • Compliant • Trusted by Enterprises</p>
      </div>
    </div>
  );
};

export default LoginForm;