import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import toast, { Toaster } from 'react-hot-toast';

import Header from './components/Common/Header.jsx';
import AuditDashboard from './components/Dashboard/AuditDashboard.jsx';
import ErrorBoundary from './components/Common/ErrorBoundary.jsx';
import LoadingSpinner from './components/Common/LoadingSpinner.jsx';
import InteractiveValidation from './components/Validation/InteractiveValidation.jsx';
import EnhancedFileUpload from './components/Upload/EnhancedFileUpload.jsx';
import { authService } from './services/auth';
import LoginForm from './components/Common/LoginForm.jsx';
import styles from './styles/Login.module.css';
import './App.css';

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState(null);
  const [loginError, setLoginError] = useState(null);

  useEffect(() => {
    checkAuthStatus();
  }, []);

  const checkAuthStatus = async () => {
    try {
      const token = localStorage.getItem('veritas_token');
      if (token) {
        const userData = await authService.validateToken(token);
        setUser(userData);
        setIsAuthenticated(true);
      }
    } catch (error) {
      const msg = String(error.message || '').toLowerCase();
      if (error.status === 401 && (msg.includes('expired') || msg.includes('invalid'))) {
        localStorage.removeItem('veritas_token');
        setIsAuthenticated(false);
        setUser(null);
      } else {
        // Keep the user signed in; maybe show a toast and retry later
        // toast.error('Temporary auth check issue. Retrying soon...');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (credentials) => {
    try {
      setLoading(true);
      setLoginError(null);
      const { token, user: userData } = await authService.login(credentials);
      localStorage.setItem('veritas_token', token);
      setUser(userData);
      setIsAuthenticated(true);
      toast.success(`Welcome back, ${userData.username}!`);
    } catch (error) {
      const errorMessage = error.message || 'Login failed. Please try again.';
      setLoginError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('veritas_token');
    setUser(null);
    setIsAuthenticated(false);
    toast.success('Logged out successfully');
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <LoadingSpinner size="xl" text="Loading Veritas AI Auditor..." />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <>
        <div className={styles.container}>
          {/* Left Panel - Branding */}
          <div className={styles.leftPanel}>
            <div className={styles.brandSection}>
              <div className={styles.logoContainer}>
                <div className={styles.brandLogo}>VA</div>
                <div className={styles.brandName}>
                  <span className={styles.brandTitle}>Veritas AI</span>
                  <span className={styles.brandSubtitle}>Enterprise Document Validation</span>
                </div>
              </div>

              <div className={styles.features}>
                <div className={styles.feature}>
                  <div className={styles.featureIcon}>✓</div>
                  <div className={styles.featureText}>
                    <h3>AI-Powered Validation</h3>
                    <p>Intelligent document analysis and verification using advanced AI</p>
                  </div>
                </div>
                <div className={styles.feature}>
                  <div className={styles.featureIcon}>✓</div>
                  <div className={styles.featureText}>
                    <h3>Automated Auditing</h3>
                    <p>Comprehensive audit trails and detailed validation reports</p>
                  </div>
                </div>
                <div className={styles.feature}>
                  <div className={styles.featureIcon}>✓</div>
                  <div className={styles.featureText}>
                    <h3>Enterprise Security</h3>
                    <p>Bank-grade security with compliance and data protection</p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Right Panel - Form */}
          <div className={styles.rightPanel}>
            <LoginForm onLogin={handleLogin} loading={loading} error={loginError} />
          </div>
        </div>
        <Toaster position="top-right" />
      </>
    );
  }

  return (
    <ErrorBoundary>
      <Router>
        <div className="min-h-screen bg-gray-50">
          <Header user={user} onLogout={handleLogout} />

          <main className="max-w-7xl mx-auto py-6 sm:px-6 lg:px-8">
            <Routes>
              <Route path="/" element={<Navigate to="/upload" replace />} />
              {/* Enhanced Routes */}
              <Route path="/upload" element={<EnhancedFileUpload />} />
              <Route path="/validation/:sessionId" element={<InteractiveValidation />} />
              <Route path="/audit/:sessionId" element={<AuditDashboard />} />
              <Route path="*" element={<Navigate to="/upload" replace />} />
            </Routes>
          </main>

          <Toaster
            position="top-right"
            toastOptions={{
              duration: 3000,
              style: {
                background: '#363636',
                color: '#fff',
              },
              success: {
                duration: 2000,
                iconTheme: {
                  primary: '#4ade80',
                  secondary: '#fff',
                },
              },
              error: {
                duration: 4000,
                iconTheme: {
                  primary: '#ef4444',
                  secondary: '#fff',
                },
              },
            }}
          />
        </div>
      </Router>
    </ErrorBoundary>
  );
}


export default App;