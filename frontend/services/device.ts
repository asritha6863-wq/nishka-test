// Device identity + Trusted-Devices API for biometric quick-login (pt.66).
// A stable per-install device id is generated once and kept in the OS secure
// store (native) / AsyncStorage (web). Used to register a device when biometric
// is enabled, to enforce remote revoke on biometric sign-in, and to flag "this
// device" in the Trusted Devices screen.
import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import { api } from './api';

let SecureStore: any = null;
if (Platform.OS !== 'web') {
  try { SecureStore = require('expo-secure-store'); } catch {}
}

const DEVICE_ID_KEY = 'trusted_device_id';

function uuidv4(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export async function getDeviceId(): Promise<string> {
  const id = await _readDeviceId();
  try { const { setDeviceIdHeader } = require('./api'); setDeviceIdHeader(id); } catch {}
  return id;
}

async function _readDeviceId(): Promise<string> {
  try {
    if (Platform.OS !== 'web' && SecureStore) {
      let id = await SecureStore.getItemAsync(DEVICE_ID_KEY);
      if (!id) { id = uuidv4(); await SecureStore.setItemAsync(DEVICE_ID_KEY, id); }
      return id;
    }
  } catch {}
  // web + fallback
  try {
    let id = await AsyncStorage.getItem(DEVICE_ID_KEY);
    if (!id) { id = uuidv4(); await AsyncStorage.setItem(DEVICE_ID_KEY, id); }
    return id;
  } catch {
    return uuidv4();
  }
}

function deviceLabel(): string {
  if (Platform.OS === 'web') {
    const ua = (typeof navigator !== 'undefined' && navigator.userAgent) || '';
    let browser = 'Browser';
    if (/edg/i.test(ua)) browser = 'Edge';
    else if (/chrome/i.test(ua)) browser = 'Chrome';
    else if (/firefox/i.test(ua)) browser = 'Firefox';
    else if (/safari/i.test(ua)) browser = 'Safari';
    let plat = 'Web';
    if (/windows/i.test(ua)) plat = 'Windows';
    else if (/mac/i.test(ua)) plat = 'macOS';
    else if (/android/i.test(ua)) plat = 'Android';
    else if (/iphone|ipad|ios/i.test(ua)) plat = 'iOS';
    return `${browser} on ${plat}`;
  }
  const name = (Constants as any)?.deviceName;
  if (name) return String(name);
  return Platform.OS === 'ios' ? 'iPhone / iPad' : Platform.OS === 'android' ? 'Android device' : 'Device';
}

export async function getDeviceInfo() {
  const device_id = await getDeviceId();
  return {
    device_id,
    device_name: deviceLabel(),
    platform: Platform.OS,
    os_version: String((Platform as any).Version ?? ''),
  };
}

const DEVICE_SECRET_KEY = 'trusted_device_secret';

// pt.636 — 'No code on this device for 1 day': the server's secret for this install, kept per person until the end date.
const codeTrustKey = (employeeId: string) => `code_trust_${String(employeeId).replace(/[^A-Za-z0-9._-]/g, '_')}`;

export async function saveCodeTrust(employeeId: string, trust: { trust_secret?: string; trusted_until?: string }) {
  if (!trust?.trust_secret) return;
  const v = JSON.stringify({ s: trust.trust_secret, u: trust.trusted_until || '' });
  try {
    if (Platform.OS !== 'web' && SecureStore) await SecureStore.setItemAsync(codeTrustKey(employeeId), v);
    else await AsyncStorage.setItem(codeTrustKey(employeeId), v);
  } catch {}
}

export async function loadCodeTrust(employeeId: string): Promise<string> {
  try {
    const k = codeTrustKey(employeeId);
    const raw = Platform.OS !== 'web' && SecureStore ? await SecureStore.getItemAsync(k) : await AsyncStorage.getItem(k);
    if (!raw) return '';
    const t = JSON.parse(raw);
    if (t?.s && (!t.u || new Date(t.u).getTime() > Date.now())) return String(t.s);
    if (Platform.OS !== 'web' && SecureStore) await SecureStore.deleteItemAsync(k); else await AsyncStorage.removeItem(k);
  } catch {}
  return '';
}

async function saveDeviceSecret(secret: string) {
  try {
    if (Platform.OS !== 'web' && SecureStore) await SecureStore.setItemAsync(DEVICE_SECRET_KEY, secret);
    else await AsyncStorage.setItem(DEVICE_SECRET_KEY, secret);
  } catch {}
}

async function loadDeviceSecret(): Promise<string | null> {
  try {
    if (Platform.OS !== 'web' && SecureStore) return await SecureStore.getItemAsync(DEVICE_SECRET_KEY);
    return await AsyncStorage.getItem(DEVICE_SECRET_KEY);
  } catch { return null; }
}

// Enrol this device for quick sign-in (caller must be signed in). The server
// hands back a one-time device secret that /auth/device-login later verifies.
export async function registerTrustedDevice(employeeId: string): Promise<boolean> {
  try {
    const info = await getDeviceInfo();
    const res = await api.post('/trusted-devices/register', { employee_id: employeeId, ...info });
    if (res.data?.device_secret) await saveDeviceSecret(res.data.device_secret);
    return true;
  } catch { return false; }
}

// Biometric quick sign-in: exchange device id + secret for a real session token.
export async function deviceLogin(employeeId: string): Promise<{ ok: boolean; data?: any; code?: string; status?: number; message?: string }> {
  const secret = await loadDeviceSecret();
  if (!secret) return { ok: false, code: 'device_secret_invalid', message: 'Quick sign-in needs to be set up again. Please sign in with your password.' };
  try {
    const info = await getDeviceInfo();
    const res = await api.post('/auth/device-login', { employee_id: employeeId, device_id: info.device_id, device_secret: secret, supports_code: true });
    if (res.data?.access_token) {
      const { setToken } = require('./authToken');
      await setToken(res.data.access_token);
    }
    return { ok: true, data: res.data };
  } catch (e: any) {
    const d = e?.response?.data?.detail;
    const message = typeof d === 'object' ? d?.message : (d || 'Quick sign-in failed. Please use your password.');
    return { ok: false, status: e?.response?.status, code: typeof d === 'object' ? d?.code : undefined, message };
  }
}

// Returns false ONLY when the server says this device was revoked; fails OPEN on
// any network/error so a hiccup never locks a user out of their own quick-login.
export async function checkTrustedDevice(employeeId: string): Promise<boolean> {
  try {
    const info = await getDeviceInfo();
    const res = await api.post('/trusted-devices/check', { employee_id: employeeId, ...info });
    return res.data?.trusted !== false;
  } catch {
    return true;
  }
}

export async function listTrustedDevices(employeeId: string): Promise<any[]> {
  const res = await api.get('/trusted-devices/list', { params: { employee_id: employeeId } });
  return res.data?.devices || [];
}

export async function revokeTrustedDevice(employeeId: string, deviceId: string, requesterId?: string) {
  const res = await api.post('/trusted-devices/revoke', {
    employee_id: employeeId,
    device_id: deviceId,
    requester_id: requesterId || employeeId,
  });
  return res.data;
}
