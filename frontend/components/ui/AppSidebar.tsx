/** The left menu on wide web screens: a pink gradient panel headed "NAVIGATION", Home, then one row per Home tile
 *  (constants/moduleGroups.ts). Rows open like an accordion (one at a time) onto an inset panel listing what this person may open
 *  inside that module. The "<" button folds the panel to an icon rail. Visibility comes from useHomeAccess, the same answer as the
 *  Home tiles, so the menu never offers more than Home; the server still checks access on every screen.
 *  Shown by the root layout (app/_layout.tsx) only when someone is signed in. */
import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import { usePathname, useRouter } from 'expo-router';
import { create } from 'zustand';
import { useHomeAccess } from '../../hooks/useHomeAccess';
import { useT } from '../../i18n';

export const SIDEBAR_WIDTH = 264;
export const SIDEBAR_RAIL = 68;          // folded: icons only
export const SIDEBAR_MIN_WIDTH = 1000;   // a 1024 px laptop / browser window gets the menu

/** Folded or open, shared with the root layout so the page beside it gets the right width. */
export const useSidebar = create<{ folded: boolean; toggle: () => void }>((set) => ({
  folded: false,
  toggle: () => set((s) => ({ folded: !s.folded })),
}));

/** One rule for "the left menu is on screen", used by the root layout (to draw it) and by Home (to drop the header links it repeats). */
export function sidebarShown(width: number, signedIn: boolean, path: string): boolean {
  const publicPage = /^\/(login|careers|apply|candidate|activate|sign|change-password)(\/|$)/.test(path || '');
  return Platform.OS === 'web' && width >= SIDEBAR_MIN_WIDTH && signedIn && !publicPage;
}

type Item = { key: string; label: string; icon: string; route: string };

export function AppSidebar() {
  const router = useRouter();
  const path = usePathname();
  const { t } = useT();
  const a = useHomeAccess();
  const { folded, toggle } = useSidebar();

  const sections = useMemo(() => a.groups.map((g) => {
    const entries: Item[] = g.entries.map((e) => ({ key: e.key, label: t(e.label), icon: e.icon, route: e.route }));
    // a bigger group also gets its module page first ("Overview"); a group with one screen opens it straight away
    const items = entries.length > 1 || g.group.cards?.length
      ? [{ key: `${g.group.key}-all`, label: t('Overview'), icon: 'apps-outline', route: `/m/${g.group.key}` }, ...entries] : entries;
    return { key: g.group.key, title: t(g.group.title), icon: g.group.icon, items };
  }).filter((s) => s.items.length), [a.groups, t]);

  const clean = (r: string) => r.replace(/\/\(tabs\)/, '') || '/';
  const isOn = (route: string) => { const r = clean(route); return r === '/' ? path === '/' : path === r || path.startsWith(`${r}/`); };
  const homeOn = path === '/' || path === '/index';
  const current = sections.find((sec) => sec.items.some((i) => isOn(i.route)))?.key || null;
  const [open, setOpen] = useState<string | null>(current);
  useEffect(() => { if (current) setOpen(current); }, [current]);   // moving to another module opens its row
  const go = (route: string) => { if (!isOn(route)) router.push(route as any); };
  const tapSection = (sec: (typeof sections)[number]) => {
    if (sec.items.length === 1) { go(sec.items[0].route); return; }       // nothing to unfold: open the screen
    if (folded) { toggle(); setOpen(sec.key); return; }                    // rail: unfold the panel on that module
    setOpen(open === sec.key ? null : sec.key);
  };

  return (
    <LinearGradient colors={GRADIENT} start={{ x: 0, y: 0 }} end={{ x: 0.3, y: 1 }} style={[s.side, { width: folded ? SIDEBAR_RAIL : SIDEBAR_WIDTH }]} testID="app-sidebar">
      <View style={[s.head, folded && { justifyContent: 'center', paddingHorizontal: 0 }]}>
        {!folded && <Text style={s.headTxt}>{t('Navigation').toUpperCase()}</Text>}
        <TouchableOpacity onPress={toggle} style={s.headBtn} testID="sidebar-fold" accessibilityLabel={folded ? t('Show menu') : t('Hide menu')}>
          <Ionicons name={folded ? 'chevron-forward' : 'chevron-back'} size={18} color={WHITE} />
        </TouchableOpacity>
      </View>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 16 }} showsVerticalScrollIndicator={false}>
        <Row icon="grid-outline" label={t('Home')} on={homeOn} folded={folded} onPress={() => go('/(tabs)')} testID="sidebar-home" />
        {sections.map((sec) => {
          const isOpen = !folded && open === sec.key && sec.items.length > 1;
          const hasOn = sec.items.some((i) => isOn(i.route));
          return (
            <View key={sec.key} style={[s.block, isOpen && s.blockOpen]}>
              <Row icon={sec.icon} label={sec.title} on={isOpen || hasOn} folded={folded} onPress={() => tapSection(sec)}
                chevron={sec.items.length > 1 ? (isOpen ? 'chevron-up' : 'chevron-down') : undefined} testID={`sidebar-group-${sec.key}`} />
              {isOpen && (
                <View style={s.sub}>
                  {sec.items.map((i) => {
                    const on = isOn(i.route);
                    return (
                      <TouchableOpacity key={i.key} style={[s.subItem, on && s.subItemOn]} onPress={() => go(i.route)} testID={`sidebar-${sec.key}-${i.key}`}>
                        <Ionicons name={(i.icon || 'ellipse-outline') as any} size={14} color={on ? WHITE : SOFT} />
                        <Text style={[s.subTxt, on && s.subTxtOn]} numberOfLines={1}>{i.label.toUpperCase()}</Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              )}
              {!isOpen && !folded && <View style={s.line} />}
            </View>
          );
        })}
      </ScrollView>
    </LinearGradient>
  );
}

function Row({ icon, label, on, folded, onPress, chevron, testID }:
  { icon: string; label: string; on: boolean; folded: boolean; onPress: () => void; chevron?: string; testID?: string }) {
  return (
    <TouchableOpacity style={[s.row, on && s.rowOn, folded && s.rowRail]} onPress={onPress} testID={testID} accessibilityLabel={label}>
      <Ionicons name={(icon || 'apps-outline') as any} size={19} color={WHITE} />
      {!folded && <Text style={s.rowTxt} numberOfLines={1}>{label.toUpperCase()}</Text>}
      {!folded && !!chevron && <Ionicons name={chevron as any} size={16} color={WHITE} />}
    </TouchableOpacity>
  );
}

const GRADIENT = ['#C2185B', '#D6246E', '#E8458A'] as const;
const WHITE = '#FFFFFF', SOFT = 'rgba(255,255,255,0.82)';
const s = StyleSheet.create({
  side: { paddingTop: 14, paddingHorizontal: 10 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 8, marginBottom: 10, minHeight: 32 },
  headTxt: { color: 'rgba(255,255,255,0.9)', fontSize: 12, fontWeight: '800', letterSpacing: 1.1 },
  headBtn: { width: 30, height: 30, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  block: { borderRadius: 14, marginBottom: 2 },
  blockOpen: { backgroundColor: 'rgba(255,255,255,0.16)', paddingBottom: 8, marginVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 12, paddingHorizontal: 12, borderRadius: 12 },
  rowOn: { backgroundColor: 'rgba(255,255,255,0.16)' },
  rowRail: { justifyContent: 'center', paddingHorizontal: 0 },
  rowTxt: { flex: 1, color: WHITE, fontSize: 13.5, fontWeight: '800', letterSpacing: 0.4 },
  line: { height: 1, backgroundColor: 'rgba(255,255,255,0.16)', marginHorizontal: 6 },
  sub: { backgroundColor: 'rgba(120,0,50,0.22)', borderRadius: 12, marginHorizontal: 8, paddingVertical: 6 },
  subItem: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 9, paddingHorizontal: 12, borderRadius: 10, marginHorizontal: 4 },
  subItemOn: { backgroundColor: 'rgba(255,255,255,0.2)' },
  subTxt: { flex: 1, color: SOFT, fontSize: 11.5, fontWeight: '700', letterSpacing: 0.5 },
  subTxtOn: { color: WHITE, fontWeight: '800' },
});
