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
import './App.css';

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState(null);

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
      const { token, user: userData } = await authService.login(credentials);
      localStorage.setItem('veritas_token', token);
      setUser(userData);
      setIsAuthenticated(true);
      toast.success(`Welcome back, ${userData.username}!`);
    } catch (error) {
      toast.error('Login failed: ' + error.message);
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
      <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
        <div className="sm:mx-auto sm:w-full sm:max-w-md">
          <div className="text-center">
            <h1 className="text-4xl font-extrabold text-gray-900">Veritas - Document Auditor</h1>
            <p className="text-lg text-blue-600 font-semibold">Powered by Orbicle Labs </p>
          </div>
          <h2 className="mt-6 text-center text-2xl font-bold text-gray-900">
            Sign in to your account
          </h2>
          <p className="mt-2 text-center text-sm text-gray-600">
            Created with ❤️ by <a href="https://docrack.ai" className="font-medium text-blue-600 hover:text-blue-500">Orbicle Labs</a>
          </p>
        </div>

        <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
          <div className="bg-white py-8 px-4 shadow-xl sm:rounded-lg sm:px-10">
            <LoginForm onLogin={handleLogin} loading={loading} />
          </div>
        </div>
        <Toaster position="top-right" />
      </div>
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