/** The left menu on wide web screens: logo, Home, then one section per Home tile (constants/moduleGroups.ts) listing what this person
 *  may open inside it. Visibility comes from useHomeAccess, the same answer as the Home tiles, so the menu never offers more than Home.
 *  The server still checks access on every screen. Shown by the root layout (app/_layout.tsx) only when someone is signed in. */
import React, { useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, Image, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { usePathname, useRouter } from 'expo-router';
import { useHomeAccess } from '../../hooks/useHomeAccess';
import { useAuthStore } from '../../store/authStore';
import UI from '../../constants/ui';
import { useT } from '../../i18n';

export const SIDEBAR_WIDTH = 248;
export const SIDEBAR_MIN_WIDTH = 1100;

/** One rule for "the left menu is on screen", used by the root layout (to draw it) and by Home (to drop the header links it repeats). */
export function sidebarShown(width: number, signedIn: boolean, path: string): boolean {
  const publicPage = /^\/(login|careers|apply|candidate|activate|sign|change-password)(\/|$)/.test(path || '');
  return Platform.OS === 'web' && width >= SIDEBAR_MIN_WIDTH && signedIn && !publicPage;
}

export function AppSidebar() {
  const router = useRouter();
  const path = usePathname();
  const { t } = useT();
  const a = useHomeAccess();
  const user = useAuthStore((s) => s.user);
  const [q, setQ] = useState('');
  const [folded, setFolded] = useState<Record<string, boolean>>({});
  const needle = q.trim().toLowerCase();

  const sections = useMemo(() => a.groups.map((g) => ({
    key: g.group.key, title: t(g.group.title), icon: g.group.icon,
    // a group with one screen opens it; a bigger group also gets its module page at the top ("Overview")
    items: g.entries.length > 1 || g.group.cards?.length
      ? [{ key: `${g.group.key}-all`, label: t('Overview'), icon: 'apps-outline', route: `/m/${g.group.key}` }, ...g.entries.map((e) => ({ key: e.key, label: t(e.label), icon: e.icon, route: e.route }))]
      : g.entries.map((e) => ({ key: e.key, label: t(e.label), icon: e.icon, route: e.route })),
  })).map((s) => ({ ...s, items: needle ? s.items.filter((i) => `${i.label} ${s.title}`.toLowerCase().includes(needle)) : s.items }))
    .filter((s) => s.items.length), [a.groups, needle, t]);

  const clean = (r: string) => r.replace(/\/\(tabs\)/, '') || '/';
  const isOn = (route: string) => { const r = clean(route); return r === '/' ? path === '/' : path === r || path.startsWith(`${r}/`); };
  const homeOn = path === '/' || path === '/index';
  const go = (route: string) => { if (!isOn(route)) router.push(route as any); };
  const role = String(user?.role || '').replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase());

  return (
    <View style={s.side} testID="app-sidebar">
      <TouchableOpacity onPress={() => go('/(tabs)')} accessibilityLabel={t('Home')}>
        <Image source={require('../../assets/images/nishka_logo.png')} style={s.logo} resizeMode="contain" />
      </TouchableOpacity>
      <View style={s.searchBox}>
        <Ionicons name="search-outline" size={15} color={UI.muted} />
        <TextInput style={[s.search, Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : null]} value={q} onChangeText={setQ}
          placeholder={t('Search menu')} placeholderTextColor={UI.muted} testID="sidebar-search" />
      </View>
      <ScrollView style={{ flex: 1 }} showsVerticalScrollIndicator={false}>
        {!needle && (
          <TouchableOpacity style={[s.item, homeOn && s.itemOn]} onPress={() => go('/(tabs)')} testID="sidebar-home">
            <Ionicons name="grid-outline" size={18} color={homeOn ? '#fff' : UI.ink} />
            <Text style={[s.itemTxt, homeOn && s.itemTxtOn]}>{t('Home')}</Text>
          </TouchableOpacity>
        )}
        {sections.map((sec) => {
          const open = !!needle || !folded[sec.key] || sec.items.some((i) => isOn(i.route));
          return (
            <View key={sec.key}>
              <TouchableOpacity style={s.groupRow} onPress={() => setFolded((f) => ({ ...f, [sec.key]: !f[sec.key] }))} testID={`sidebar-group-${sec.key}`}>
                <Text style={s.group}>{sec.title}</Text>
                <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={13} color={UI.muted} />
              </TouchableOpacity>
              {open && sec.items.map((i) => {
                const on = isOn(i.route);
                return (
                  <TouchableOpacity key={i.key} style={[s.item, on && s.itemOn]} onPress={() => go(i.route)} testID={`sidebar-${sec.key}-${i.key}`}>
                    <Ionicons name={(i.icon || 'ellipse-outline') as any} size={18} color={on ? '#fff' : UI.ink} />
                    <Text style={[s.itemTxt, on && s.itemTxtOn]} numberOfLines={1}>{i.label}</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          );
        })}
        {needle && !sections.length && <Text style={s.none}>{t('Nothing matches your search.')}</Text>}
      </ScrollView>
      <TouchableOpacity style={s.me} onPress={() => go('/(tabs)/profile')} testID="sidebar-profile">
        <View style={s.avatar}><Text style={s.avatarTxt}>{String(user?.display_name || user?.name || '?').trim().split(/\s+/).slice(0, 2).map((w: string) => w[0]).join('').toUpperCase()}</Text></View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={s.meName} numberOfLines={1}>{user?.display_name || user?.name}</Text>
          <Text style={s.meRole} numberOfLines={1}>{role}</Text>
        </View>
      </TouchableOpacity>
    </View>
  );
}

const s = StyleSheet.create({
  side: { width: SIDEBAR_WIDTH, backgroundColor: '#FFFAFB', borderRightWidth: 1, borderRightColor: UI.tileBorder, paddingTop: 12, paddingBottom: 10, paddingHorizontal: 10 },
  logo: { width: 150, height: 60, marginLeft: 4, marginBottom: 8 },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#F4EEF0', borderRadius: 10, paddingHorizontal: 10, marginBottom: 8, marginHorizontal: 2 },
  search: { flex: 1, paddingVertical: 8, fontSize: 13.5, color: UI.ink },
  groupRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 10, marginTop: 14, marginBottom: 4 },
  group: { color: UI.muted, fontSize: 11, fontWeight: '700', letterSpacing: 0.7, textTransform: 'uppercase' },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 9, paddingHorizontal: 12, borderRadius: 10, marginBottom: 1 },
  itemOn: { backgroundColor: UI.accent },
  itemTxt: { color: UI.ink, fontSize: 14, flexShrink: 1 },
  itemTxtOn: { color: '#fff', fontWeight: '700' },
  none: { color: UI.muted, fontSize: 13, padding: 12 },
  me: { flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: UI.tileBorder, paddingTop: 10, marginTop: 6, paddingHorizontal: 6 },
  avatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: '#FBD3E1', alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: UI.accent, fontWeight: '800', fontSize: 12 },
  meName: { color: UI.ink, fontWeight: '700', fontSize: 13 },
  meRole: { color: UI.muted, fontSize: 11.5 },
});
