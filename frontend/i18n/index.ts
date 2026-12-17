/** English / Arabic (phase 1: Home cards, Tasks, the purchase request form, the Chairman's report).
 *  The English text is the key: t('Tasks') -> 'المهام' in Arabic, the English itself otherwise. A text without an Arabic entry stays English.
 *  Arabic also turns the page right-to-left on the web. The choice is kept on the device.
 *  ARABIC TEXTS: written by the developer, to be checked by an Arabic reader (see ar.ts). */
import { useEffect } from 'react';
import { I18nManager, Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { create } from 'zustand';
import { AR as AR1 } from './ar';
import { AR2 } from './ar2';
import { AR3 } from './ar3';
import { AR4 } from './ar4';

const AR: Record<string, string> = { ...AR4, ...AR3, ...AR2, ...AR1 };

export type Lang = 'en' | 'ar';
const KEY = 'nishka_lang';

/** Web: switch at once. Phone app: React Native fixes the direction when the app starts, so it is set now and used from the next start. */
function applyDir(lang: Lang): boolean {
  if (Platform.OS === 'web') {
    if (typeof document !== 'undefined') { document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'; document.documentElement.lang = lang; }
    return false;
  }
  const rtl = lang === 'ar';
  if (I18nManager.isRTL === rtl) return false;
  try { I18nManager.allowRTL(rtl); I18nManager.forceRTL(rtl); } catch { return false; }
  return true;   // the layout flips after the app is opened again
}

type S = { lang: Lang; loaded: boolean; needsRestart: boolean; setLang: (l: Lang) => void; load: () => Promise<void> };
export const useLangStore = create<S>((set) => ({
  lang: 'en', loaded: false, needsRestart: false,
  setLang: (lang) => { const restart = applyDir(lang); set({ lang, needsRestart: restart }); AsyncStorage.setItem(KEY, lang).catch(() => {}); },
  load: async () => {
    try { const v = await AsyncStorage.getItem(KEY); const lang: Lang = v === 'ar' ? 'ar' : 'en'; set({ lang, loaded: true }); applyDir(lang); }
    catch { set({ loaded: true }); }
  },
}));

/** t('Text') or t('{n} overdue', { n: 3 }) */
export function translate(lang: Lang, en: string, vars?: Record<string, string | number>): string {
  if (typeof en !== 'string') return en as any;   // data that is not text (a number, nothing): shown as it is
  let s = lang === 'ar' ? AR[en] ?? AR[en.trim()] ?? en : en;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

/** Without a hook (for screens inside HrShell, which re-draws its page when the language changes). */
export function tr(en: any, vars?: Record<string, string | number>): any {
  return translate(useLangStore.getState().lang, en, vars);
}

export function useT() {
  const lang = useLangStore((s) => s.lang);
  const loaded = useLangStore((s) => s.loaded);
  const load = useLangStore((s) => s.load);
  useEffect(() => { if (!loaded) load(); }, [loaded, load]);
  return { lang, isAr: lang === 'ar', t: (en: string, vars?: Record<string, string | number>) => translate(lang, en, vars) };
}
