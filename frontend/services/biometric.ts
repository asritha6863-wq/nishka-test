// Biometric (Face ID / Fingerprint) quick-login for the NATIVE app.
// Web-safe: every function no-ops / returns false on web so the login screen
// simply hides the biometric UI there. The device stores only the employee_id
// (in the OS secure enclave via expo-secure-store); there is no password kept.
import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

let LocalAuthentication: any = null;
let SecureStore: any = null;
if (Platform.OS !== 'web') {
  try { LocalAuthentication = require('expo-local-authentication'); } catch {}
  try { SecureStore = require('expo-secure-store'); } catch {}
}

const BIO_FLAG = 'bio_enabled';
const BIO_EMP = 'bio_employee_id';

export async function isBiometricSupported(): Promise<boolean> {
  if (Platform.OS === 'web' || !LocalAuthentication) return false;
  try {
    const hasHw = await LocalAuthentication.hasHardwareAsync();
    const enrolled = await LocalAuthentication.isEnrolledAsync();
    return !!(hasHw && enrolled);
  } catch { return false; }
}

export async function getBiometryLabel(): Promise<string> {
  if (Platform.OS === 'web' || !LocalAuthentication) return 'Biometrics';
  try {
    const types = await LocalAuthentication.supportedAuthenticationTypesAsync();
    const FACE = LocalAuthentication.AuthenticationType?.FACIAL_RECOGNITION;
    const FINGER = LocalAuthentication.AuthenticationType?.FINGERPRINT;
    if (FACE != null && types.includes(FACE)) return 'Face ID';
    if (FINGER != null && types.includes(FINGER)) return 'Fingerprint';
    return 'Biometrics';
  } catch { return 'Biometrics'; }
}

export async function isBiometricEnabled(): Promise<boolean> {
  if (Platform.OS === 'web') return false;
  try { return (await AsyncStorage.getItem(BIO_FLAG)) === 'true'; } catch { return false; }
}

export async function getEnabledEmployeeId(): Promise<string | null> {
  if (Platform.OS === 'web' || !SecureStore) return null;
  try { return await SecureStore.getItemAsync(BIO_EMP); } catch { return null; }
}

// Offer to enable biometric quick-login (native only) — after a sign-in and after setting a new password (pt.502).
export async function offerEnableBiometric(employeeId: string, after: 'login' | 'password' = 'login'): Promise<void> {
  if (Platform.OS === 'web') return;
  try {
    const { Alert } = require('react-native');
    const { registerTrustedDevice } = require('./device');
    const supported = await isBiometricSupported();
    const already = await isBiometricEnabled();
    if (already) { try { await registerTrustedDevice(employeeId); } catch {} return; }
    if (!supported) return;
    const label = await getBiometryLabel();
    await new Promise<void>((resolve) => {
      Alert.alert(
        `Enable ${label} login?`,
        after === 'password' ? `Your new password is saved. Use ${label} to sign in next time instead of typing it.` : `Sign in faster next time using ${label} on this device.`,
        [
          { text: 'Not now', style: 'cancel', onPress: () => resolve() },
          { text: 'Enable', onPress: async () => { try { const ok = await enableBiometric(employeeId); if (ok) await registerTrustedDevice(employeeId); } catch {} resolve(); } },
        ],
        { cancelable: true, onDismiss: () => resolve() }
      );
    });
  } catch {}
}

// Prompt biometrics, then persist the employee_id securely on success.
export async function enableBiometric(employeeId: string): Promise<boolean> {
  if (!(await isBiometricSupported()) || !SecureStore) return false;
  try {
    const res = await LocalAuthentication.authenticateAsync({
      promptMessage: 'Confirm to enable quick sign-in',
      fallbackLabel: 'Cancel',
    });
    if (!res.success) return false;
    await SecureStore.setItemAsync(BIO_EMP, String(employeeId));
    await AsyncStorage.setItem(BIO_FLAG, 'true');
    return true;
  } catch { return false; }
}

export async function disableBiometric(): Promise<void> {
  try { await AsyncStorage.removeItem(BIO_FLAG); } catch {}
  if (SecureStore) { try { await SecureStore.deleteItemAsync(BIO_EMP); } catch {} }
}

// Prompt biometrics to unlock the stored employee_id for a quick login.
export async function authenticateBiometric(): Promise<{ success: boolean; employeeId?: string }> {
  if (!(await isBiometricSupported())) return { success: false };
  try {
    const label = await getBiometryLabel();
    const res = await LocalAuthentication.authenticateAsync({
      promptMessage: `Sign in with ${label}`,
      fallbackLabel: 'Use password',
      disableDeviceFallback: false,
    });
    if (!res.success) return { success: false };
    const eid = await getEnabledEmployeeId();
    if (!eid) return { success: false };
    return { success: true, employeeId: eid };
  } catch { return { success: false }; }
}
