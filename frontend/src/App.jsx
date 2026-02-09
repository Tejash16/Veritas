import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import toast from 'react-hot-toast';

import Header from './components/Common/Header.jsx';
import AuditDashboard from './components/Dashboard/AuditDashboard.jsx';
import ErrorBoundary from './components/Common/ErrorBoundary.jsx';
import Spinner from './components/ui/Spinner.jsx';
import AppToaster from './components/ui/AppToaster.jsx';
import InteractiveValidation from './components/Validation/InteractiveValidation.jsx';
import EnhancedFileUpload from './components/Upload/EnhancedFileUpload.jsx';
import ProcessingPage from './components/Processing/ProcessingPage.jsx';
import ChangePasswordPage from './components/Auth/ChangePasswordPage.jsx';
import AdminUsersPage from './components/Admin/AdminUsersPage.jsx';
import HistoryPage from './components/History/HistoryPage.jsx';
import { authService } from './services/auth';
import LoginForm from './components/Common/LoginForm.jsx';
import { BRAND } from './config/branding.js';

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
        // Returns { user_id, username, role, must_change_password }
        const userData = await authService.validateToken();
        setUser(userData);
        setIsAuthenticated(true);
      }
    } catch (error) {
      if (error.status === 401) {
        localStorage.removeItem('veritas_token');
        localStorage.removeItem('veritas_refresh_token');
        setIsAuthenticated(false);
        setUser(null);
      }
      // Other errors (network, 5xx): keep the stored token and stay logged out
      // for this load; the next successful validate signs the user back in.
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (credentials) => {
    try {
      setLoading(true);
      setLoginError(null);
      const { token, refreshToken, mustChangePassword, user: userData } =
        await authService.login(credentials);
      localStorage.setItem('veritas_token', token);
      localStorage.setItem('veritas_refresh_token', refreshToken);
      setUser({ ...userData, must_change_password: mustChangePassword });
      setIsAuthenticated(true);
      if (mustChangePassword) {
        toast(`Welcome, ${userData.username} — please set a new password.`);
      } else {
        toast.success(`Welcome back, ${userData.username}!`);
      }
    } catch (error) {
      const errorMessage = error.message || 'Login failed. Please try again.';
      setLoginError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    authService.logout(localStorage.getItem('veritas_refresh_token')); // fire-and-forget
    localStorage.removeItem('veritas_token');
    localStorage.removeItem('veritas_refresh_token');
    setUser(null);
    setIsAuthenticated(false);
    toast.success('Logged out');
  };

  const handlePasswordChanged = (tokenPair) => {
    localStorage.setItem('veritas_token', tokenPair.access_token);
    localStorage.setItem('veritas_refresh_token', tokenPair.refresh_token);
    setUser((current) => ({ ...current, must_change_password: false }));
  };

  let content;

  if (loading) {
    content = (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <Spinner size="xl" text={`Loading ${BRAND.appName}...`} />
      </div>
    );
  } else if (!isAuthenticated) {
    content = (
      <div className="flex min-h-screen w-full bg-white overflow-hidden">
        {/* Left Panel - Branding */}
        <div className="hidden lg:flex flex-1 bg-gradient-to-br from-brand-950 via-brand-900 to-brand-700 items-center justify-center p-12 xl:p-16 relative overflow-hidden">
          {/* Decorative circles */}
          <div className="absolute -top-1/2 -right-1/4 w-[500px] h-[500px] bg-white/10 rounded-full pointer-events-none"></div>
          <div className="absolute -bottom-1/3 -left-1/6 w-[400px] h-[400px] bg-white/8 rounded-full pointer-events-none"></div>

          <div className="max-w-lg w-full z-10">
            {/* Logo */}
            <div className="flex items-center gap-4 mb-12 xl:mb-16">
              <div className="w-14 h-14 bg-accent-400 rounded-xl flex items-center justify-center text-2xl font-bold text-brand-950">
                {BRAND.monogram}
              </div>
              <div className="flex flex-col">
                <span className="text-3xl font-bold text-white tracking-tight">{BRAND.appName}</span>
                <span className="text-sm text-white/80 font-medium">{BRAND.tagline}</span>
              </div>
            </div>

            {/* Features */}
            <div className="flex flex-col gap-8">
              {BRAND.loginFeatures.map((feature) => (
                <div key={feature.title} className="flex gap-4">
                  <div className="w-8 h-8 bg-white/15 rounded-lg flex items-center justify-center text-white text-lg font-semibold flex-shrink-0">
                    ✓
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold text-white mb-1.5">{feature.title}</h3>
                    <p className="text-sm text-white/80 leading-relaxed">{feature.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Panel - Form */}
        <div className="flex flex-1 items-center justify-center p-6 sm:p-8 lg:p-12 bg-gray-50 overflow-y-auto">
          <LoginForm onLogin={handleLogin} loading={loading} error={loginError} />
        </div>
      </div>
    );
  } else {
    content = (
      <ErrorBoundary>
        <Router>
          <div className="min-h-screen bg-gray-50">
            <Header user={user} onLogout={handleLogout} />

            <main className="max-w-full mx-auto py-6 sm:px-6 lg:px-8">
              {user?.must_change_password ? (
                // Forced password change: the only reachable route until it's done
                <Routes>
                  <Route
                    path="/change-password"
                    element={<ChangePasswordPage onSuccess={handlePasswordChanged} forced />}
                  />
                  <Route path="*" element={<Navigate to="/change-password" replace />} />
                </Routes>
              ) : (
                <Routes>
                  <Route path="/" element={<Navigate to="/upload" replace />} />
                  <Route path="/upload" element={<EnhancedFileUpload />} />
                  <Route path="/history" element={<HistoryPage />} />
                  <Route path="/processing/:sessionId" element={<ProcessingPage />} />
                  <Route path="/validation/:sessionId" element={<InteractiveValidation />} />
                  <Route path="/audit/:sessionId" element={<AuditDashboard />} />
                  <Route
                    path="/change-password"
                    element={<ChangePasswordPage onSuccess={handlePasswordChanged} />}
                  />
                  <Route
                    path="/admin/users"
                    element={user?.role === 'admin' ? <AdminUsersPage /> : <Navigate to="/upload" replace />}
                  />
                  <Route path="*" element={<Navigate to="/upload" replace />} />
                </Routes>
              )}
            </main>
          </div>
        </Router>
      </ErrorBoundary>
    );
  }

  return (
    <>
      {content}
      <AppToaster />
    </>
  );
}

export default App;
