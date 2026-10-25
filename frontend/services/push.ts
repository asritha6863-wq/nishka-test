/** pt.425 — phone alerts. Web: service worker + Push API (VAPID key from the backend). Native: Expo push token
 *  (only when an EAS project ID is configured in app.json — otherwise the installed app quietly skips registration). */
import { Platform } from 'react-native';
import Constants from 'expo-constants';
import { api } from './api';

export type PushState = 'unsupported' | 'default' | 'granted' | 'denied';

const b64ToU8 = (b64: string) => {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
};

export const webSupported = () => Platform.OS === 'web' && typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

export const pushState = (): PushState => {
  if (Platform.OS !== 'web') return 'default';
  if (!webSupported()) return 'unsupported';
  return Notification.permission as PushState;
};

async function webSubscribe(): Promise<boolean> {
  const reg = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    const { public_key } = (await api.get('/push/web/public-key')).data;
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToU8(public_key) });
  }
  await api.post('/push/web/subscribe', { subscription: sub.toJSON(), ua: navigator.userAgent });
  return true;
}

const projectId = (): string | null => {
  const id = (Constants.expoConfig?.extra as any)?.eas?.projectId;
  return id && !/your-project-id/i.test(String(id)) ? String(id) : null;
};

async function nativeRegister(employeeId: string): Promise<boolean> {
  const pid = projectId();
  if (!pid) return false;
  const Notifications = await import('expo-notifications');
  const perm = await Notifications.getPermissionsAsync();
  let status = perm.status;
  if (status !== 'granted') status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== 'granted') return false;
  const token = (await Notifications.getExpoPushTokenAsync({ projectId: pid })).data;
  await api.post('/notifications/push-tokens/register', { employee_id: employeeId, push_token: token, device_info: { platform: Platform.OS } });
  return true;
}

/** Silent: re-attach an existing permission after sign-in (never prompts). */
export async function syncPush(employeeId: string): Promise<void> {
  try {
    if (Platform.OS === 'web') { if (webSupported() && Notification.permission === 'granted') await webSubscribe(); }
    else await nativeRegister(employeeId);
  } catch { /* best effort */ }
}

/** From a button tap: asks for permission and subscribes. Returns the resulting state. */
export async function enablePush(employeeId: string): Promise<PushState> {
  if (Platform.OS === 'web') {
    if (!webSupported()) return 'unsupported';
    const perm = await Notification.requestPermission();
    if (perm !== 'granted') return perm as PushState;
    await webSubscribe();
    return 'granted';
  }
  return (await nativeRegister(employeeId)) ? 'granted' : projectId() ? 'denied' : 'unsupported';
}

export async function disableWebPush(): Promise<void> {
  if (!webSupported()) return;
  const reg = await navigator.serviceWorker.getRegistration('/sw.js');
  const sub = await reg?.pushManager.getSubscription();
  if (sub) { try { await api.post('/push/web/unsubscribe', { endpoint: sub.endpoint }); } catch {} await sub.unsubscribe(); }
}
