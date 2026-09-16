import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, get, post, setUnauthorizedHandler, tokenStore } from './api';

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(tokenStore.getUser());
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(!!tokenStore.get());

  const logout = useCallback(async (silent = false) => {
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

  useEffect(() => {
    if (!tokenStore.get()) { setLoading(false); return; }
    refreshMe().catch(() => logout(true)).finally(() => setLoading(false));
  }, [refreshMe, logout]);

  const login = useCallback(async (employee_id, password) => {
    const data = await api('/api/login', { method: 'POST', body: { employee_id: employee_id.trim(), password }, auth: false });
    tokenStore.set(data.access_token);
    tokenStore.setUser(data.user);
    setUser(data.user);
    await refreshMe();
    return data;
  }, [refreshMe]);

  const value = useMemo(() => ({ user, me, caps: me?.caps || {}, loading, login, logout, refreshMe }), [user, me, loading, login, logout, refreshMe]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
