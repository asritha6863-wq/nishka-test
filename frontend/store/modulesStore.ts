import { create } from 'zustand';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from '../services/api';
import { useAuthStore } from './authStore';

type Mods = Record<string, boolean>;

interface ModulesState {
  employeeId: string | null;
  modules: Mods;
  loaded: boolean;      // something to render (fresh or cached)
  fromCache: boolean;   // currently showing the cached copy
  error: boolean;       // last refresh failed (cached copy, if any, is kept)
  attempt: number;      // current retry attempt while nothing is loaded yet
  lastSyncAt: number | null;
  load: (employeeId: string) => Promise<void>;
}

// pt.263 — single source of module visibility for Home tiles, tabs and the
// Sales guard. Dedupes concurrent /my-modules calls, hydrates instantly from
// the last-known copy on this device and NEVER wipes a loaded list when a
// background refresh fails (slow / waking server) — only surfaces an error
// when there is nothing at all to show.
const KEY = (eid: string) => `modules_cache_v1_${eid}`;
const TIMEOUT_MS = 45000;
let inflight: Promise<void> | null = null;

const noRetry = (e: any) => [401, 403, 404].includes(Number(e?.response?.status));

export const useModulesStore = create<ModulesState>((set, get) => ({
  employeeId: null,
  modules: {},
  loaded: false,
  fromCache: false,
  error: false,
  attempt: 0,
  lastSyncAt: null,
  load: async (employeeId) => {
    if (!employeeId) return;
    if (inflight && get().employeeId === employeeId) return inflight;
    const switched = get().employeeId !== employeeId;
    if (switched) set({ employeeId, modules: {}, loaded: false, fromCache: false, error: false, attempt: 0, lastSyncAt: null });
    inflight = (async () => {
      if (switched) {
        try {
          const raw = await AsyncStorage.getItem(KEY(employeeId));
          const c = raw ? JSON.parse(raw) : null;
          if (c && c.modules && typeof c.modules === 'object') set({ modules: c.modules, loaded: true, fromCache: true, lastSyncAt: c.at || null });
        } catch { /* no cache */ }
      }
      const attempts = get().loaded ? 1 : 3;
      for (let i = 0; i < attempts; i++) {
        set({ attempt: i + 1 });
        try {
          const r = await api.get(`/my-modules/${employeeId}`, { timeout: TIMEOUT_MS });
          const mods: Mods = r.data?.modules || {};
          set({ modules: mods, loaded: true, fromCache: false, error: false, attempt: 0, lastSyncAt: Date.now() });
          AsyncStorage.setItem(KEY(employeeId), JSON.stringify({ modules: mods, at: Date.now() })).catch(() => {});
          // pt.403 — refresh the action-level ticks (View / Export …) too, so an admin's Permission Center change
          // (e.g. Sales Dashboard → Export) reaches the app on the next Home load instead of the next login.
          api.get(`/user-rbac/${employeeId}`, { timeout: TIMEOUT_MS }).then((pr) => {
            if (pr.data?.effective_permissions) useAuthStore.getState().setPermissions(pr.data.effective_permissions, pr.data.can_download);
          }).catch(() => {});
          return;
        } catch (e: any) {
          if (noRetry(e)) break;
          if (i < attempts - 1) await new Promise((res) => setTimeout(res, 2000 * (i + 1)));
        }
      }
      set({ error: true, attempt: 0 });
    })().finally(() => { inflight = null; });
    return inflight;
  },
}));
