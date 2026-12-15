// pt.593 — reload a screen when the user comes back to it (back from a ticket, or back to the browser tab from JewelStep).
import { useCallback, useEffect, useRef } from 'react';
import { AppState, Platform } from 'react-native';
import { useFocusEffect } from 'expo-router';

/** pt.644 — reload when the person comes back to this browser tab (they changed something in the portal) or re-opens the phone app. */
export function useRefreshOnTabReturn(reload: () => void, enabled = true) {
  const fn = useRef(reload);
  fn.current = reload;
  useEffect(() => {
    if (!enabled) return;
    if (Platform.OS !== 'web') {
      const sub = AppState.addEventListener('change', (st) => { if (st === 'active') fn.current(); });
      return () => sub.remove();
    }
    if (typeof document === 'undefined') return;
    const onShow = () => { if (document.visibilityState === 'visible') fn.current(); };
    document.addEventListener('visibilitychange', onShow);
    return () => document.removeEventListener('visibilitychange', onShow);
  }, [enabled]);
}

export function useRefreshOnReturn(reload: () => void, enabled = true) {
  const fn = useRef(reload);
  fn.current = reload;
  const first = useRef(true);
  useFocusEffect(useCallback(() => {
    if (first.current) { first.current = false; return; }   // the screen's own first load already ran
    if (enabled) fn.current();
  }, [enabled]));
  useRefreshOnTabReturn(reload, enabled);
}
