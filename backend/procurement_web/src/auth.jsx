import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, get, post, setUnauthorizedHandler, tokenStore, meCache, EMBED, postToPortal, goToPortalShell } from './api';

const AuthCtx = createContext(null);
const ME_TIMEOUT_MS = 20000;

const withTimeout = (p) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej({ detail: 'The server is taking longer than usual. Tap Retry.' }), ME_TIMEOUT_MS))]);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(tokenStore.getUser());
  // pt.502 — the last profile we saw for this person opens the screens at once (no "Signing you in…" wait); refreshed below
  const [me, setMe] = useState(() => (tokenStore.get() ? meCache.get(tokenStore.getUser()?.employee_id) : null));
  const [loading, setLoading] = useState(!!tokenStore.get() && !me);
  const [authError, setAuthError] = useState('');

  const logout = useCallback(async (silent = false) => {
    if (EMBED) {
      // The portal owns the session — tell it and let it sign the user out.
      postToPortal({ type: 'proc:unauthorized' });
      setUser(null); setMe(null); setLoading(false);
      return;
    }
    if (!silent) { try { await post('/api/logout'); } catch { /* ignore */ } }
    tokenStore.clear();
    setUser(null); setMe(null); setLoading(false);
  }, []);

  useEffect(() => { setUnauthorizedHandler(() => logout(true)); }, [logout]);

  const refreshMe = useCallback(async () => {
    const m = await get('/api/procurement/me');
    setMe(m);
    meCache.set(tokenStore.getUser()?.employee_id, m);
    return m;
  }, []);

  const boot = useCallback(() => {
    if (!tokenStore.get()) { setLoading(false); return; }
    const u = tokenStore.getUser();
    if (u) setUser(u);
    const cached = meCache.get(u?.employee_id);
    if (cached) setMe(cached);
    setLoading(!cached);
    setAuthError('');
    withTimeout(refreshMe())
      .catch((e) => {
        if (e?.status === 401) { logout(true); return; }
        if (!cached) setAuthError(e?.detail || 'The server did not respond. Please try again.');
      })
      .finally(() => setLoading(false));
  }, [refreshMe, logout]);

  useEffect(() => { boot(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(async (employee_id, password) => {
    const data = await api('/api/login', { method: 'POST', body: { employee_id: employee_id.trim(), password }, auth: false });
    tokenStore.set(data.access_token);
    tokenStore.setUser(data.user);
    if (goToPortalShell(data.user)) return data;
    setUser(data.user);
    await refreshMe();
    return data;
  }, [refreshMe]);

  const value = useMemo(() => ({ user, me, caps: me?.caps || {}, loading, authError, login, logout, refreshMe, retry: boot }),
    [user, me, loading, authError, login, logout, refreshMe, boot]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
