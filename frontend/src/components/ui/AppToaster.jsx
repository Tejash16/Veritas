import React from 'react';
import { Toaster } from 'react-hot-toast';

// The single app-wide <Toaster>. Mounted exactly once in App.jsx across all
// auth branches so login-screen toasts get the same theme as in-app ones.
const AppToaster = () => (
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
        iconTheme: { primary: '#4ade80', secondary: '#fff' },
      },
      error: {
        duration: 4000,
        iconTheme: { primary: '#ef4444', secondary: '#fff' },
      },
    }}
  />
);

export default AppToaster;
