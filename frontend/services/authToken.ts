// Session token store — the signed JWT the backend issues at login and expects
// as `Authorization: Bearer <token>` on every /api call. Native keeps it in the
// OS secure store (Keychain / Keystore); web falls back to AsyncStorage.
import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

let SecureStore: any = null;
if (Platform.OS !== 'web') {
  try { SecureStore = require('expo-secure-store'); } catch {}
}

const TOKEN_KEY = 'nishka_session_token';
let memToken: string | null | undefined; // undefined = not loaded yet

export async function getToken(): Promise<string | null> {
  if (memToken !== undefined) return memToken ?? null;
  try {
    if (SecureStore) memToken = (await SecureStore.getItemAsync(TOKEN_KEY)) || null;
    else memToken = (await AsyncStorage.getItem(TOKEN_KEY)) || null;
  } catch { memToken = null; }
  return memToken ?? null;
}

export function getTokenSync(): string | null {
  return memToken || null;
}

export async function setToken(token: string | null): Promise<void> {
  memToken = token || null;
  try {
    if (token) {
      if (SecureStore) await SecureStore.setItemAsync(TOKEN_KEY, token);
      else await AsyncStorage.setItem(TOKEN_KEY, token);
    } else {
      if (SecureStore) await SecureStore.deleteItemAsync(TOKEN_KEY);
      await AsyncStorage.removeItem(TOKEN_KEY);
    }
  } catch {}
}

export async function clearToken(): Promise<void> {
  await setToken(null);
}
