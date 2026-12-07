import { useEffect, useRef, useCallback } from 'react';
import { AppState, Platform, View, Text, StyleSheet } from 'react-native';
import { useRouter, usePathname } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useAuthStore } from '../store/authStore';
import { api, refreshDownloadToken } from '../services/api';
import { setPendingLogoutReason } from '../services/logoutReason';
import { onUnauthorized } from '../services/authEvents';

// Token-less session enforcement (v213.139):
//  1. Global forced re-login — server "session epoch" (force_logout_at). Any
//     session whose stored stamp != the current epoch (or has no stamp, i.e.
//     a pre-feature session) is logged out. This is how a global password
//     change forces everyone back to the login screen.
//  2. Idle auto-logout — logs out after `idle_timeout_minutes` (default 60)
//     of no user activity, surviving tab close/reopen via persisted activity.
const DEFAULT_IDLE_MIN = 60;
const POLL_MS = 60_000;

export function SessionGuard() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const recordActivity = useAuthStore((s) => s.recordActivity);
  const idleMinRef = useRef<number>(DEFAULT_IDLE_MIN);
  const checkingRef = useRef(false);
  const appVersionRef = useRef<string | null>(null);
  const updatingRef = useRef(false);
  const logoutReason = useAuthStore((s) => s.logoutReason);
  const pathname = usePathname();

  const forceOut = useCallback(async (reason: string) => {
    // Capture the reason in a module-level holder FIRST — it survives logout()'s
    // localStorage.clear(), navigation, and login remounts, so the login screen
    // shows the one-time banner. Store + URL param are belt-and-suspenders.
    setPendingLogoutReason(reason as 'forced' | 'inactivity' | 'updated' | 'expired');
    try { useAuthStore.getState().setLogoutReason(reason); } catch {}
    await logout();
    try { router.replace({ pathname: '/login', params: { reason } }); } catch {}
  }, [logout, router]);

  // Server rejected the session token (expired / revoked / account disabled).
  useEffect(() => {
    onUnauthorized((code) => {
      if (!useAuthStore.getState().user || checkingRef.current) return;
      checkingRef.current = true;
      forceOut(code === 'account_inactive' ? 'forced' : 'expired').finally(() => { checkingRef.current = false; });
    });
    return () => onUnauthorized(null);
  }, [forceOut]);

  const checkNow = useCallback(async () => {
    if (!useAuthStore.getState().user) return;
    if (useAuthStore.getState().viewAs?.token) return;   // pt.619 — a one-click view is not this device's sign-in: it ends by itself (60 minutes)
    if (checkingRef.current) return;
    checkingRef.current = true;
    try {
      // 0) Keep a fresh 5-minute download token ready for PDF/Excel links.
      refreshDownloadToken().catch(() => {});
      // 1) Idle timeout (uses persisted last-activity; falls back to storage).
      let la = useAuthStore.getState().lastActivityAt;
      if (la == null) {
        try { const s = await AsyncStorage.getItem('last_activity_at'); la = s ? parseInt(s, 10) : null; } catch {}
      }
      const idleMs = (idleMinRef.current || DEFAULT_IDLE_MIN) * 60_000;
      if (la != null && Date.now() - la >= idleMs) {
        await forceOut('inactivity');
        return;
      }
      // 2) Global forced re-login via session epoch.
      try {
        const res = await api.get('/auth/session-policy');
        const policy = res.data || {};
        if (policy.idle_timeout_minutes) idleMinRef.current = Number(policy.idle_timeout_minutes);
        // App-update detection → hard reload to fetch the fresh build (web) +
        // re-login. Capture the version once per page load; a change means a
        // new deploy is live. Frozen to "preview" server-side in the preview
        // pod, so this never fires during development.
        const ver = policy.app_version || null;
        if (ver) {
          if (appVersionRef.current == null) {
            appVersionRef.current = ver;
          } else if (ver !== appVersionRef.current && !updatingRef.current) {
            updatingRef.current = true;
            await forceOut('updated');
            if (Platform.OS === 'web' && typeof window !== 'undefined') {
              try {
                if (sessionStorage.getItem('app_update_reloaded') !== ver) {
                  sessionStorage.setItem('app_update_reloaded', ver);
                  window.location.reload();
                }
              } catch { try { window.location.reload(); } catch {} }
            }
            return;
          }
        }
        const epoch = policy.force_logout_at || null;
        let stamp = useAuthStore.getState().sessionPolicyStamp;
        if (stamp == null) {
          try { stamp = await AsyncStorage.getItem('session_policy_stamp'); } catch {}
        }
        if (epoch && (!stamp || stamp !== epoch)) {
          await forceOut('forced');
          return;
        }
      } catch {
        // offline / transient error — keep the session and re-check next cycle.
      }
    } finally {
      checkingRef.current = false;
    }
  }, [forceOut]);

  // Activity tracking (resets the idle timer).
  useEffect(() => {
    if (!user) return;
    const onActivity = () => recordActivity();

    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      const events = ['click', 'keydown', 'pointerdown', 'touchstart', 'scroll', 'mousemove'];
      events.forEach((e) => window.addEventListener(e, onActivity, true));
      const onFocus = () => { checkNow(); };
      window.addEventListener('focus', onFocus);
      if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onFocus);
      return () => {
        events.forEach((e) => window.removeEventListener(e, onActivity, true));
        window.removeEventListener('focus', onFocus);
        if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onFocus);
      };
    }

    const sub = AppState.addEventListener('change', (st) => {
      if (st === 'active') { onActivity(); checkNow(); }
    });
    return () => sub.remove();
  }, [user, recordActivity, checkNow]);

  // Initial check (catches reopen-after-idle + pre-feature sessions) + poll.
  useEffect(() => {
    // Web-only: expose the store so idle logout can be exercised in tests
    // (the in-memory lastActivityAt is fresh right after login). Harmless in
    // production — all of this state already lives client-side.
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      (window as any).__nishkaAuthStore = useAuthStore;
    }
    if (!user) return;
    checkNow();
    const id = setInterval(checkNow, POLL_MS);
    return () => clearInterval(id);
  }, [user, checkNow]);

  // Always-mounted banner: shown on the login screen after a forced/idle
  // logout. Rendered HERE (not in login.tsx) because this component never
  // unmounts, so the store subscription reliably reflects forceOut's update —
  // login.tsx's own mount lifecycle made its banner unreliable.
  const onLogin = (pathname || '').toLowerCase().includes('login');
  if (!user && logoutReason && onLogin) {
    const mins = idleMinRef.current || DEFAULT_IDLE_MIN;
    return (
      <View style={sgStyles.banner} pointerEvents="none">
        {/* RN-Web only forwards `testID` → DOM `data-testid`; keep both so the
            note is queryable in E2E tests regardless of RN-Web prop filtering. */}
        <Text style={sgStyles.text} testID="logout-note" data-testid="logout-note">
          {logoutReason === 'inactivity'
            ? `You were signed out after ${mins} minutes of inactivity. Please log in again.`
            : logoutReason === 'updated'
            ? 'Nishka One was just updated. Please log in again to load the latest version.'
            : logoutReason === 'expired'
            ? 'Your session has expired. Please log in again.'
            : 'Your session has ended. Please log in again with your password.'}
        </Text>
      </View>
    );
  }
  return null;
}

const sgStyles = StyleSheet.create({
  banner: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    backgroundColor: '#FEF3C7',
    borderBottomWidth: 1,
    borderBottomColor: '#FCD34D',
    paddingVertical: 12,
    paddingHorizontal: 16,
    zIndex: 9999,
    alignItems: 'center',
  },
  text: {
    color: '#92400E',
    fontSize: 13,
    textAlign: 'center',
    fontWeight: '600',
  },
});
