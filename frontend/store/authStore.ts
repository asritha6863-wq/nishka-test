import { create } from 'zustand';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';
import { api, clearDownloadToken } from '../services/api';
import { getToken, clearToken } from '../services/authToken';

// Throttle persistence of activity writes; in-memory updates stay instant.
let _lastActivityPersist = 0;

// Owner allowlist — hard-locked SuperAdmin-EQUIVALENT access regardless of role
// or backend permission state. Mirrors backend helpers/permissions.py
// SUPERADMIN_EQUIVALENT_IDS so the owner (007 / JAVEED) can never lose access.
const OWNER_FULL_ACCESS_IDS = ['007'];

interface User {
  id: string;
  employee_id: string;
  is_admin?: boolean;
  name: string;
  display_name?: string;
  email: string;
  personal_email?: string;
  work_email?: string;
  role: string;
  department?: string;
  manager_id?: string;
  branch_id?: string;
  profile_picture?: string;
  designation?: string;
  can_download?: boolean;   // pt.576 — false for managers / employees: download buttons stay hidden
}

interface AuthState {
  user: User | null;
  permissions: Record<string, string[]>;
  isLoading: boolean;
  isLoggedOut: boolean;
  setUser: (user: User | null) => Promise<void>;
  setPermissions: (perms: Record<string, string[]>, canDownload?: boolean) => void;
  hasPermission: (module: string, action: string) => boolean;
  logout: () => Promise<void>;
  loadUser: () => Promise<void>;
  resetLogoutFlag: () => void;
  // Session policy (v213.139): token-less forced re-login + idle auto-logout
  sessionPolicyStamp: string | null;
  lastActivityAt: number | null;
  logoutReason: string | null;
  setSessionStamp: (stamp: string | null) => Promise<void>;
  recordActivity: () => void;
  setLogoutReason: (r: string | null) => void;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  permissions: {},
  isLoading: true,
  isLoggedOut: false,
  sessionPolicyStamp: null,
  lastActivityAt: null,
  logoutReason: null,
  
  setPermissions: (perms, canDownload) => {
    set({ permissions: perms });
    const u = get().user;
    if (u && typeof canDownload === 'boolean' && u.can_download !== canDownload) {
      const next = { ...u, can_download: canDownload };
      set({ user: next });
      AsyncStorage.setItem('user', JSON.stringify(next)).catch(() => {});
    }
  },

  hasPermission: (module: string, action: string) => {
    const { user, permissions } = get();
    if (!user) return false;
    if (user.role === 'superadmin' || OWNER_FULL_ACCESS_IDS.includes(user.employee_id)) return true;
    const modulePerms = permissions[module] || [];
    return modulePerms.includes(action);
  },
  
  setUser: async (user) => {
    set({ user, isLoggedOut: false });
    if (user) {
      try {
        await AsyncStorage.setItem('user', JSON.stringify(user));
      } catch (error) {
        console.error('Error saving user:', error);
      }
    } else {
      try {
        await AsyncStorage.removeItem('user');
      } catch (error) {
        console.error('Error removing user:', error);
      }
    }
  },
  
  logout: async () => {
    console.log('Logout: Starting logout process...');
    try {
      // Revoke the server session token (best effort) then drop it locally.
      try { await api.post('/auth/logout', {}, { timeout: 5000 }); } catch {}
      await clearToken();
      clearDownloadToken();
      // Clear AsyncStorage
      await AsyncStorage.multiRemove(['user', 'session_policy_stamp', 'last_activity_at']);
      console.log('Logout: AsyncStorage cleared');
      
      // Clear all AsyncStorage keys (belt and suspenders approach)
      if (Platform.OS === 'web') {
        // On web, also clear localStorage and sessionStorage
        try {
          localStorage.clear();
          sessionStorage.clear();
          console.log('Logout: Web storage cleared');
        } catch (e) {
          console.log('Logout: Could not clear web storage', e);
        }
      }
      
      // Update state - set user to null and flag as logged out
      set({ user: null, isLoggedOut: true, isLoading: false, sessionPolicyStamp: null, lastActivityAt: null });
      console.log('Logout: State cleared, isLoggedOut set to true');
      
    } catch (error) {
      console.error('Logout: Error during logout:', error);
      // Even if there's an error, force the state to be cleared
      set({ user: null, isLoggedOut: true, isLoading: false, sessionPolicyStamp: null, lastActivityAt: null });
    }
  },
  
  loadUser: async () => {
    // If already logged out, don't try to load user
    if (get().isLoggedOut) {
      set({ isLoading: false });
      return;
    }
    
    try {
      const userStr = await AsyncStorage.getItem('user');
      const token = await getToken();
      
      if (userStr && token) {
        const cachedUser = JSON.parse(userStr);
        // Show cached data immediately for fast startup
        set({ user: cachedUser, isLoading: false });
        // Hydrate session-policy stamp + last activity (v213.139)
        try {
          const stamp = await AsyncStorage.getItem('session_policy_stamp');
          const la = await AsyncStorage.getItem('last_activity_at');
          set({ sessionPolicyStamp: stamp, lastActivityAt: la ? parseInt(la, 10) : null });
        } catch {}
        
        // Then refresh from backend to pick up role/permission changes by admin
        try {
          const res = await api.get(`/users/${cachedUser.employee_id}`);
          if (res.data) {
            const fresh = {
              ...cachedUser,
              name: res.data.name || cachedUser.name,
              email: res.data.work_email || res.data.email || res.data.personal_email || cachedUser.email,
              personal_email: res.data.personal_email || cachedUser.personal_email,
              work_email: res.data.work_email || cachedUser.work_email,
              role: res.data.role || cachedUser.role,
              designation: res.data.designation || cachedUser.designation,
              is_admin: res.data.is_admin ?? cachedUser.is_admin,
              department: res.data.department || cachedUser.department,
              branch_id: res.data.branch_id || cachedUser.branch_id,
              profile_picture: res.data.profile_picture || cachedUser.profile_picture,
            };
            set({ user: fresh });
            await AsyncStorage.setItem('user', JSON.stringify(fresh));
          }
        } catch (refreshErr) {
          // Silently fail — cached data is still available
        }
        // Also refresh RBAC permissions on every app load
        try {
          const rbacRes = await api.get(`/user-rbac/${cachedUser.employee_id}`);
          if (rbacRes.data?.effective_permissions) {
            get().setPermissions(rbacRes.data.effective_permissions, rbacRes.data.can_download);
          }
        } catch (rbacErr) {
          // Silently fail — cached permissions still available
        }
      } else {
        // No token (pre-upgrade session) → require a fresh sign-in.
        if (userStr) { try { await AsyncStorage.removeItem('user'); } catch {} }
        set({ user: null, isLoading: false });
      }
    } catch (error) {
      set({ user: null, isLoading: false });
    }
  },
  
  resetLogoutFlag: () => {
    set({ isLoggedOut: false });
  },

  setSessionStamp: async (stamp) => {
    const now = Date.now();
    set({ sessionPolicyStamp: stamp, lastActivityAt: now });
    try {
      if (stamp) await AsyncStorage.setItem('session_policy_stamp', stamp);
      else await AsyncStorage.removeItem('session_policy_stamp');
      await AsyncStorage.setItem('last_activity_at', String(now));
    } catch {}
  },

  recordActivity: () => {
    const now = Date.now();
    set({ lastActivityAt: now });
    if (now - _lastActivityPersist > 15000) {
      _lastActivityPersist = now;
      AsyncStorage.setItem('last_activity_at', String(now)).catch(() => {});
    }
  },

  // In-memory logout reason (survives navigation + logout()'s storage clear).
  setLogoutReason: (r) => {
    set({ logoutReason: r });
  },
}));
// pt.576 — managers / employees never download PDF / Excel / CSV (own payslip, own trip pack and the Procurement team's POs excepted).
export const useCanDownload = () => useAuthStore((s) => s.user?.can_download !== false);
