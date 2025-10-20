import React, { useState, useEffect } from 'react';
import { User, Lock, Eye, EyeOff, CheckCircle2, Loader, AlertCircle } from 'lucide-react';
import styles from '../../styles/Login.module.css';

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
    <div className={styles.formContainer}>
      <div className={styles.formHeader}>
        <h1 className={styles.title}>Sign in to your account</h1>
        <p className={styles.subtitle}>
          Enter your credentials to access your workspace
        </p>
      </div>

      <form onSubmit={handleSubmit} className={styles.form}>
        <div className={styles.inputGroup}>
          <label htmlFor="username" className={styles.label}>
            Username
          </label>
          <div className={`${styles.inputWrapper} ${styles[getInputStatus('username')]}`}>
            {/* <User className={styles.inputIcon} /> */}
            <input
              type="text"
              id="username"
              name="username"
              placeholder="Enter your username"
              className={styles.input}
              value={credentials.username}
              onChange={handleInputChange}
              onBlur={handleInputBlur}
              disabled={loading || submitting}
              autoComplete="username"
            />
            {getInputStatus('username') === 'success' && (
              <CheckCircle2 className={styles.successIcon} />
            )}
          </div>
          {validationErrors.username && (touched.username || isSubmitted) && (
            <span className={styles.fieldError}>{validationErrors.username}</span>
          )}
        </div>

        <div className={styles.inputGroup}>
          <label htmlFor="password" className={styles.label}>
            Password
          </label>
          <div className={`${styles.inputWrapper} ${styles[getInputStatus('password')]}`}>
            {/* <Lock className={styles.inputIcon} /> */}
            <input
              type={showPassword ? 'text' : 'password'}
              id="password"
              name="password"
              placeholder="Enter your password"
              className={styles.input}
              value={credentials.password}
              onChange={handleInputChange}
              onBlur={handleInputBlur}
              disabled={loading || submitting}
              autoComplete="current-password"
            />
            <button
              type="button"
              className={styles.eyeButton}
              onClick={togglePasswordVisibility}
              disabled={loading || submitting}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? <EyeOff className={styles.eyeIcon} /> : <Eye className={styles.eyeIcon} />}
            </button>
          </div>
          {validationErrors.password && (touched.password || isSubmitted) && (
            <span className={styles.fieldError}>{validationErrors.password}</span>
          )}
        </div>

        <button
          type="submit"
          className={`${styles.loginButton} ${(loading || submitting) ? styles.loading : ''}`}
          disabled={loading || submitting}
        >
          {submitting ? (
            <>
              <Loader className={styles.spinner} />
              <span>Signing in...</span>
            </>
          ) : (
            <span>Sign in</span>
          )}
        </button>
      </form>

      <div className={styles.footer}>
        <span className={styles.footerText}>
          Powered by{' '}
          <a href="https://docrack.ai" className={styles.poweredBy} target="_blank" rel="noopener noreferrer">
            Orbicle Labs
          </a>
        </span>
        <p className={styles.tagline}>Secure • Compliant • Trusted by Enterprises</p>
      </div>
    </div>
  );
};

export default LoginForm;