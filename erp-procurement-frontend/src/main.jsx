import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import { AuthProvider } from './auth';
import { ToastProvider } from './ui';
import { EMBED } from './api';
import './index.css';

if (EMBED) {
  document.documentElement.classList.add('embed');
  // Keep the portal's inactivity clock ticking while the user works in here (same-origin storage).
  let last = 0;
  const mark = () => {
    const now = Date.now();
    if (now - last < 5000) return;
    last = now;
    try { localStorage.setItem('portal_last_activity', String(now)); } catch { /* ignore */ }
  };
  ['click', 'keydown', 'pointerdown', 'scroll', 'touchstart'].forEach((e) => window.addEventListener(e, mark, { passive: true, capture: true }));
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter basename="/api/procurement-portal">
      <AuthProvider>
        <ToastProvider>
          <App />
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
