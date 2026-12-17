import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, useWindowDimensions, ScrollView, SafeAreaView, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { usePathname, useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { hrApi, HrAccess } from '../../services/hrApi';
import { tr, useT } from '../../i18n';
import { LanguageSwitch } from '../LanguageSwitch';
import { Pill } from '../ui/TopBar';
import { useFullPage } from '../ui/pageFrame';

/** The HR module's frame: dark sidebar (wide screens) or slide-out menu (phones), search bar on top, grey page behind white cards. */
export const PLUM = '#2A0E15';
export const ROSE = '#C04365';
export const PAGE = '#F6F1F0';   // same page colour as the tile look
const WIDE = 900;

type Item = { route: string; label: string; icon: keyof typeof Ionicons.glyphMap; show: (a: HrAccess) => boolean; exact?: boolean };
const HR = (a: HrAccess) => a.is_admin || a.is_hr_manager || a.is_recruiter;
const BOOKS = (a: HrAccess) => a.is_admin || a.is_internal_controller || !!a.is_accountant || a.is_chairman || a.is_md || a.hr_roles.includes('senior_internal_auditor') || a.hr_roles.includes('finance_director');
export const NAV: Item[] = [
  { route: '/hr/module', label: 'Dashboard', icon: 'speedometer-outline', show: () => true, exact: true },
  { route: '/hr/vacancies', label: 'Vacancy requests', icon: 'document-text-outline', show: a => a.departments_headed.length > 0 || a.is_admin || a.is_internal_controller || a.is_chairman || a.is_hr_manager || a.is_recruiter },
  { route: '/hr/interviews', label: 'My interviews', icon: 'chatbubbles-outline', show: a => a.departments_headed.length > 0 || a.is_md || a.is_chairman || a.is_admin || a.is_hr_manager || a.is_recruiter },
  { route: '/hr/jobs', label: 'Jobs', icon: 'briefcase-outline', show: HR },
  { route: '/hr/candidates', label: 'Candidates', icon: 'people-outline', show: HR },
  { route: '/hr/talent-pool', label: 'Talent pool', icon: 'albums-outline', show: HR },
  { route: '/hr/employees', label: 'Employees', icon: 'id-card-outline', show: a => a.is_admin || a.is_hr_manager },
  { route: '/hr/org', label: 'Company structure', icon: 'git-network-outline', show: () => true },
  { route: '/hr/onboarding', label: 'Onboarding', icon: 'clipboard-outline', show: () => true },
  { route: '/hr/assets', label: 'Assets', icon: 'laptop-outline', show: () => true },
  { route: '/hr/complaints', label: 'Complaints', icon: 'chatbox-ellipses-outline', show: () => true },
  { route: '/hr/exits', label: 'Exits', icon: 'log-out-outline', show: () => true },
  { route: '/ic', label: 'Internal Control', icon: 'shield-checkmark-outline', show: a => a.is_admin || a.is_internal_controller || a.hr_roles.includes('senior_internal_auditor'), exact: true },
  { route: '/ic/purchases', label: 'Purchase approvals', icon: 'cart-outline', show: a => a.is_admin || a.is_internal_controller || a.hr_roles.includes('senior_internal_auditor') },
  { route: '/ic/audit', label: 'Control & audit', icon: 'eye-outline', show: a => a.is_admin || a.is_internal_controller || a.hr_roles.includes('senior_internal_auditor') },
  { route: '/ic/budget', label: 'Financial year & budget', icon: 'cash-outline', show: a => a.is_admin || a.is_internal_controller || a.is_chairman || a.is_md || a.departments_headed.length > 0 },
  // books from the accounting software (Internal Control): import + reports
  { route: '/ic/books', label: 'Books import', icon: 'cloud-upload-outline', show: BOOKS, exact: true },
  { route: '/ic/books/journal', label: 'Journal entry', icon: 'create-outline', show: a => a.is_admin || a.is_internal_controller || !!a.is_accountant },
  { route: '/ic/books/trial-balance', label: 'Trial balance', icon: 'scale-outline', show: BOOKS },
  { route: '/ic/books/ledger', label: 'Ledger', icon: 'book-outline', show: BOOKS },
  { route: '/ic/books/profit-loss', label: 'Profit & loss', icon: 'trending-up-outline', show: BOOKS },
  { route: '/ic/books/balance-sheet', label: 'Balance sheet', icon: 'document-text-outline', show: BOOKS },
  { route: '/ic/books/budget-vs-actual', label: 'Budget vs actual', icon: 'stats-chart-outline', show: BOOKS },
  { route: '/hr/approvals', label: 'HR approvals', icon: 'checkmark-circle-outline', show: a => a.is_admin || a.is_hr_manager || a.is_post_approver },
  { route: '/hr/position-master', label: 'Position master', icon: 'list-outline', show: a => HR(a) || a.departments_headed.length > 0 },
  { route: '/hr/module-access', label: 'HR roles', icon: 'shield-checkmark-outline', show: a => a.is_admin },
];


/** Sidebar sections, in the same spirit as the Home: what you do first, then people, then control. */
const GROUPS = ['', 'Hiring', 'People', 'Internal control', 'Accounts & reports'];
export const groupOf = (route: string) => (route === '/hr/module' ? '' : route.startsWith('/ic/books') ? 'Accounts & reports' : route.startsWith('/ic') ? 'Internal control' : /^\/hr\/(vacancies|interviews|jobs|candidates|talent-pool|position-master)/.test(route) ? 'Hiring' : 'People');
let cached: { at: number; me: HrAccess } | null = null;
export function useHrAccess() {
  const [me, setMe] = useState<HrAccess | null>(cached && Date.now() - cached.at < 60000 ? cached.me : null);
  useEffect(() => {
    if (me) return;
    hrApi.me().then(m => { cached = { at: Date.now(), me: m }; setMe(m); }).catch(() => {});
  }, []);
  return me;
}

export function HrShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;
  const user = useAuthStore((s: any) => s.user);
  const me = useHrAccess();
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [q, setQ] = useState('');
  const { lang } = useT();   // the page below is drawn again when the language changes
  const [folded, setFolded] = useState<Record<string, boolean>>({});   // sidebar groups folded by the user
  const icMode = path.startsWith('/ic');   // Internal Control pages show only Internal Control items, no HR items
  const items = NAV.filter(i => (!icMode || i.route.startsWith('/ic')) && (me ? i.show(me) : i.exact)).sort((a, b) => GROUPS.indexOf(groupOf(a.route)) - GROUPS.indexOf(groupOf(b.route)));
  const initials = String(user?.name || user?.employee_id || '?').split(' ').map((w: string) => w[0]).slice(0, 2).join('').toUpperCase();
  // sidebar = switching sections: REPLACE the page, so Back leaves the module (to where you came from) instead of
  // walking back through every section you clicked. Links inside a page (open a ledger, a candidate ...) still push.
  const go = (r: string) => { setDrawer(false); if (r !== path) router.replace(r as any); };
  const search = () => {
    const t = q.trim();
    if (!t) return;
    const hrSide = !!me && HR(me);
    router.push({ pathname: hrSide ? '/hr/candidates' : '/hr/vacancies', params: { q: t } } as any);
  };
  useFullPage();   // the HR frame lays out its own sidebar and page
  const narrow = width < 600;
  const isActive = (i: Item) => (i.exact ? path === i.route : path.startsWith(i.route));

  const Menu = ({ compact }: { compact: boolean }) => (
    <View style={[s.side, compact && s.sideCompact]}>
      <View style={s.brandRow}>
        <View style={s.logo}><Text style={s.logoTxt}>N</Text></View>
        {!compact && <Text style={s.brand}>nishka<Text style={{ color: '#D98CA0' }}>{icMode ? '.ic' : '.hr'}</Text></Text>}
        {wide && !compact && <TouchableOpacity onPress={() => setCollapsed(true)} style={{ marginLeft: 'auto' }} testID="side-collapse"><Ionicons name="chevron-back" size={18} color="#D98CA0" /></TouchableOpacity>}
      </View>
      {compact && wide && <TouchableOpacity onPress={() => setCollapsed(false)} style={s.expand} testID="side-expand"><Ionicons name="chevron-forward" size={18} color="#D98CA0" /></TouchableOpacity>}
      {!compact && <Text style={s.sideHint}>{tr(icMode ? 'Internal Control' : 'HR module')}{'\n'}{tr(icMode ? 'Budgets, purchases, audit and the books.' : 'Hiring, people and company assets in one place.')}</Text>}
      <ScrollView style={{ flex: 1 }}>
        {items.map((i, idx) => (
          <React.Fragment key={i.route}>
          {!compact && groupOf(i.route) !== (idx ? groupOf(items[idx - 1].route) : '') && groupOf(i.route) !== '' && (
            <TouchableOpacity onPress={() => setFolded(f => ({ ...f, [groupOf(i.route)]: !f[groupOf(i.route)] }))} style={s.groupRow} testID={`nav-group-${groupOf(i.route).replace(/\W+/g, '-')}`}
              accessibilityLabel={`${folded[groupOf(i.route)] ? 'Show' : 'Hide'} ${groupOf(i.route)}`}>
              <Text style={s.group}>{tr(groupOf(i.route))}</Text>
              <Ionicons name={folded[groupOf(i.route)] && !items.some(x => groupOf(x.route) === groupOf(i.route) && isActive(x)) ? 'chevron-down' : 'chevron-up'} size={14} color="#C99AA8" />
            </TouchableOpacity>)}
          {(compact || !folded[groupOf(i.route)] || isActive(i)) && <TouchableOpacity key={i.route} style={[s.item, isActive(i) && s.itemOn, compact && { justifyContent: 'center', paddingHorizontal: 0 }]} onPress={() => go(i.route)} testID={`nav-${i.route.split('/').pop()}`}>
            <Ionicons name={i.icon} size={19} color={isActive(i) ? '#fff' : '#E7C5CF'} />
            {!compact && <Text style={[s.itemTxt, isActive(i) && { color: '#fff', fontWeight: '700' }]}>{tr(i.label)}</Text>}
          </TouchableOpacity>}
          </React.Fragment>
        ))}
      </ScrollView>
      <TouchableOpacity style={[s.item, compact && { justifyContent: 'center', paddingHorizontal: 0 }]} onPress={() => go('/(tabs)')} testID="nav-back-to-app">
        <Ionicons name="home-outline" size={19} color="#E7C5CF" />{!compact && <Text style={s.itemTxt}>{tr('Home')}</Text>}
      </TouchableOpacity>
      <View style={[s.me, compact && { justifyContent: 'center' }]}><View style={s.avatar}><Text style={s.avatarTxt}>{initials}</Text></View>
        {!compact && <View style={{ flex: 1 }}><Text style={s.meName} numberOfLines={1}>{user?.name || user?.employee_id}</Text><Text style={s.meRole} numberOfLines={1}>{me?.is_admin ? 'Admin' : me?.is_hr_manager ? 'HR Manager' : me?.is_chairman ? 'Chairman' : me?.is_internal_controller ? 'Internal Controller' : me?.is_recruiter ? 'Recruiter' : (user?.role || '')}</Text></View>}</View>
    </View>
  );

  return (
    <SafeAreaView style={s.root}>
      <View style={s.row}>
        {wide && <Menu compact={collapsed} />}
        <View style={s.main}>
          <View style={s.top}>
            {!wide && <TouchableOpacity onPress={() => setDrawer(true)} style={s.iconBtn} testID="menu-open"><Ionicons name="menu" size={22} color="#fff" /></TouchableOpacity>}
            <Pill label={tr('Back')} onPress={() => (router.canGoBack() ? router.back() : router.replace('/(tabs)' as any))} testID="shell-back" />
            <View style={s.searchWrap}>
              <Ionicons name="search-outline" size={17} color="#9b8b90" />
              <TextInput style={[s.search, Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : null]} placeholder={tr("Search for anything…")} placeholderTextColor="#9b8b90" value={q} onChangeText={setQ}
                onSubmitEditing={search} returnKeyType="search" testID="shell-search" />
            </View>
            <LanguageSwitch />
            <TouchableOpacity style={s.iconBtn} onPress={() => router.push('/notifications' as any)} testID="shell-bell"><Ionicons name="notifications-outline" size={21} color="#fff" /></TouchableOpacity>
            {!narrow && <Pill label={tr('Home')} onPress={() => { try { router.dismissTo('/(tabs)' as any); } catch { router.replace('/(tabs)' as any); } }} testID="shell-home" />}
          </View>
          <View style={{ flex: 1 }} key={lang}>{children}</View>
        </View>
      </View>
      {!wide && drawer && (
        <View style={s.overlay}>
          <TouchableOpacity style={StyleSheet.absoluteFill} onPress={() => setDrawer(false)} activeOpacity={1} testID="menu-close" />
          <View style={s.drawer}><Menu compact={false} /></View>
        </View>
      )}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  group: { color: '#C99AA8', fontSize: 11.5, fontWeight: '700', letterSpacing: 0.4, textTransform: 'uppercase' },
  groupRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 12, paddingVertical: 8, paddingHorizontal: 16, minHeight: 36 },
  root: { flex: 1, backgroundColor: PAGE },
  row: { flex: 1, flexDirection: 'row' },
  main: { flex: 1, minWidth: 0 },
  side: { width: 232, backgroundColor: PLUM, paddingTop: 16, paddingBottom: 12, paddingHorizontal: 10 },
  sideCompact: { width: 66 },
  brandRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 6, marginBottom: 6 },
  logo: { width: 34, height: 34, borderRadius: 9, backgroundColor: ROSE, alignItems: 'center', justifyContent: 'center' }, logoTxt: { color: '#fff', fontWeight: '800', fontSize: 18 },
  brand: { color: '#fff', fontSize: 20, fontWeight: '800', letterSpacing: 0.5 },
  expand: { alignSelf: 'center', marginVertical: 6 },
  sideHint: { color: '#BFA0AA', fontSize: 11.5, lineHeight: 15, paddingHorizontal: 8, marginVertical: 12 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, minHeight: 42, paddingHorizontal: 12, borderRadius: 10, marginBottom: 1 },
  itemOn: { backgroundColor: ROSE }, itemTxt: { color: '#E7C5CF', fontSize: 14 },
  me: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingTop: 12, marginTop: 6, borderTopWidth: 1, borderTopColor: '#4a2430', paddingHorizontal: 6 },
  avatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: '#D98CA0', alignItems: 'center', justifyContent: 'center' }, avatarTxt: { color: PLUM, fontWeight: '800', fontSize: 13 },
  meName: { color: '#fff', fontSize: 13, fontWeight: '600' }, meRole: { color: '#BFA0AA', fontSize: 11.5 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#4A1226', paddingHorizontal: 16, paddingTop: 26, paddingBottom: 14 },
  searchWrap: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 0, borderRadius: 999, paddingHorizontal: 14, backgroundColor: '#fff', maxWidth: 760, minHeight: 40 },
  search: { flex: 1, paddingVertical: 9, fontSize: 14, color: PLUM },
  iconBtn: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center' },
  avatarTop: { width: 34, height: 34, borderRadius: 17, backgroundColor: '#F3C3D0', alignItems: 'center', justifyContent: 'center' },
  overlay: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, backgroundColor: 'rgba(30,8,14,0.55)', zIndex: 50 },
  drawer: { position: 'absolute', left: 0, top: 0, bottom: 0, width: 262 },
});
