import { Alert, Platform } from 'react-native';

/**
 * Cross-platform confirm dialog. react-native-web ships Alert.alert as a
 * NO-OP, so any two-button confirm silently never fires on the web build
 * (which is what the app is served as in browsers). This falls back to the
 * native window.confirm on web and uses Alert.alert on iOS/Android.
 */
export function confirmDialog(title: string, message: string, confirmLabel = 'OK'): Promise<boolean> {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined' && typeof window.confirm === 'function') {
      return Promise.resolve(window.confirm(`${title}\n\n${message}`));
    }
    return Promise.resolve(false);
  }
  return new Promise((resolve) => {
    Alert.alert(title, message, [
      { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
      { text: confirmLabel, onPress: () => resolve(true) },
    ]);
  });
}

/** Cross-platform alert toast (window.alert on web, Alert.alert on native). */
export function showAlert(title: string, message?: string) {
  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined' && typeof window.alert === 'function') {
      window.alert(message ? `${title}\n\n${message}` : title);
    }
    return;
  }
  Alert.alert(title, message);
}
