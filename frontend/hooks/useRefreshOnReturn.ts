// pt.593 — reload a screen when the user comes back to it (back from a ticket, or back to the browser tab from JewelStep).
import { useCallback, useEffect, useRef } from 'react';
import { Platform } from 'react-native';
import { useFocusEffect } from 'expo-router';

export function useRefreshOnReturn(reload: () => void, enabled = true) {
  const fn = useRef(reload);
  fn.current = reload;
  const first = useRef(true);
  useFocusEffect(useCallback(() => {
    if (first.current) { first.current = false; return; }   // the screen's own first load already ran
    if (enabled) fn.current();
  }, [enabled]));
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined' || !enabled) return;
    const onShow = () => { if (document.visibilityState === 'visible') fn.current(); };
    document.addEventListener('visibilitychange', onShow);
    return () => document.removeEventListener('visibilitychange', onShow);
  }, [enabled]);
}
