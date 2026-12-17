/** What the focused screen tells the root layout about its frame on wide screens:
 *  band — height of its dark header (the root paints the same colour across the full width behind it, so the page never looks boxed);
 *  full — the screen lays itself out across the width (Home, module pages, ScreenShell, the HR frame), so the root does not narrow it.
 *  Uses expo-router's useFocusEffect (the router's own navigation), so it follows whichever screen is in front. */
import { useCallback } from 'react';
import { useFocusEffect } from 'expo-router';
import { create } from 'zustand';

type S = { band: number; full: boolean; setBand: (h: number) => void; setFull: (f: boolean) => void };
export const usePageFrame = create<S>((set) => ({
  band: 0, full: false,
  setBand: (band) => set({ band }),
  setFull: (full) => set({ full }),
}));

/** Call in a screen that lays itself out across the full width. */
export function useFullPage() {
  useFocusEffect(useCallback(() => {
    usePageFrame.getState().setFull(true);
    return () => usePageFrame.getState().setFull(false);
  }, []));
}

/** Used by the dark header: while its screen is in front, the root paints the band behind it. */
export function useHeaderBand(height: number, on: boolean) {
  useFocusEffect(useCallback(() => {
    if (!on || !height) return undefined;
    usePageFrame.getState().setBand(height);
    return () => usePageFrame.getState().setBand(0);
  }, [on, height]));
}
