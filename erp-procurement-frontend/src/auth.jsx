import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, get, post, setUnauthorizedHandler, tokenStore, EMBED, postToPortal } from './api';

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(tokenStore.getUser());
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(!!tokenStore.get());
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
    return m;
  }, []);

  const boot = useCallback(() => {
    if (!tokenStore.get()) { setLoading(false); return; }
    setLoading(true);
    if (EMBED && !user) setUser(tokenStore.getUser());
    refreshMe()
      .then(() => setAuthError(''))
      .catch((e) => {
        if (!EMBED || e?.status === 401) logout(true);
        else setAuthError(e?.detail || 'The server did not respond. Please try again.');
      })
      .finally(() => setLoading(false));
  }, [refreshMe, logout, user]);

  useEffect(() => { boot(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(async (employee_id, password) => {
    const data = await api('/api/login', { method: 'POST', body: { employee_id: employee_id.trim(), password }, auth: false });
    tokenStore.set(data.access_token);
    tokenStore.setUser(data.user);
    setUser(data.user);
    await refreshMe();
    return data;
  }, [refreshMe]);

  const value = useMemo(() => ({ user, me, caps: me?.caps || {}, loading, authError, login, logout, refreshMe, retry: boot }),
    [user, me, loading, authError, login, logout, refreshMe, boot]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
