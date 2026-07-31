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

export async function registerTrustedDevice(employeeId: string): Promise<boolean> {
  try {
    const info = await getDeviceInfo();
    await api.post('/trusted-devices/register', { employee_id: employeeId, ...info });
    return true;
  } catch { return false; }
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
