import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import { AuthProvider } from './auth';
import { ToastProvider } from './ui';
import { EMBED, tokenStore, goToPortalShell } from './api';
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
  // Same screenshot guard as the portal (PrintScreen / print / right-click) — the
  // parent's watermark + focus overlay already cover this frame, the guard skips those when framed.
  window.API = `${window.location.origin}/api`;
  window.currentUser = tokenStore.getUser();
  const guard = document.createElement('script');
  guard.src = '/api/portal-assets/screenshot-guard.js';
  document.head.appendChild(guard);
}

// A render error must never leave the frame blank — show it so it can be reported.
class ErrorBoundary extends React.Component {
  state = { error: null };
  static getDerivedStateFromError(error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="p-8 max-w-xl mx-auto text-center" data-testid="app-crash">
        <div className="text-lg font-bold text-ink mb-2">Something went wrong on this page</div>
        <div className="text-sm text-ink/60 mb-4 num break-words">{String(this.state.error?.message || this.state.error)}</div>
        <button className="btn btn-primary" data-testid="app-crash-reload" onClick={() => window.location.reload()}>Reload</button>
      </div>
    );
  }
}

function start() {
ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter basename="/api/procurement-portal">
        <AuthProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);
}

if (!goToPortalShell()) start();
