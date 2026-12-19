import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, Image, useWindowDimensions } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { PunchCard } from '../PunchCard';
import { MyRequisitionsCard } from '../MyRequisitionsCard';
import { PushAlertsCard } from '../PushAlertsCard';
import { DeptBudgetCard } from './DeptBudgetCard';
import { MyWorkCard } from './MyWorkCard';
import { TasksTodayCard } from '../tasks/TasksTodayCard';
import { icApi } from '../../services/icApi';
import { PortalAccess, PortalSection, loadPortalAccess, portalUrl, visiblePortalGroups } from './portalSections';

// web admin portal pages open in one shared browser tab; the portal keeps its own sign-in
const openPortal = (key: string) => { if (typeof window !== 'undefined') window.open(portalUrl(key), 'nishka-portal'); };

/** The wide-screen Home: grouped sidebar, greeting bar, three summary cards and one directory of every tool the person may use.
 *  What shows is decided by the same server answer as the phone Home (`modules`), so an Admin sees more than an employee. */
export type HomeModule = { key: string; title: string; description: string; route?: string; comingSoon?: boolean };

const GROUPS: { title: string; keys: string[] }[] = [
  { title: 'My work', keys: ['attendance', 'my-duty', 'training', 'task-management', 'my-assets'] },
  { title: 'People', keys: ['hrms', 'hr-module', 'duty-roster', 'form-scores', 'my-team', 'unassigned-staff', 'performance-review', 'salaries'] },
  { title: 'Business', keys: ['chairman-report', 'sales-turnover', 'incentives', 'procurement', 'internal-control', 'branch-performance', 'branch-compare', 'top-salespeople', 'sales-targets', 'scheme-payouts', 'scheme-customers', 'scheme-followup', 'stock-turn', 'crm', 'walk-ins', 'travel', 'reports'] },
  { title: 'Support', keys: ['sop', 'tickets', 'ai-search', 'assets', 'incidents', 'workflow-hub'] },
  { title: 'Control', keys: ['whatsapp-delivery', 'message-log', 'security-log', 'incentive-audit', 'profit-warnings', 'leadership-reports', 'target-audit'] },
];
// the short list in the sidebar (the directory below shows everything)
const SIDE: { title: string; items: [string, string][] }[] = [
  { title: 'My work', items: [['attendance', 'Attendance & payslips'], ['my-duty', 'My duty'], ['training', 'Training']] },
  { title: 'People', items: [['hrms', 'Team records'], ['hr-module', 'Hiring'], ['duty-roster', 'Duty roster'], ['form-scores', 'Form scores']] },
  { title: 'Business', items: [['sales-turnover', 'Sales & turnover'], ['incentives', 'Incentives'], ['procurement', 'Procurement'], ['internal-control', 'Internal control']] },
  { title: 'Support', items: [['sop', 'SOPs'], ['tickets', 'Helpdesk']] },
];
const sideLabel: Record<string, string> = Object.fromEntries(SIDE.flatMap(g => g.items));
const ROLE: Record<string, string> = { hr: 'HR Manager', hod: 'Department Head', md: 'Managing Director', coo: 'Executive Director', chairman: 'Chairman', superadmin: 'Admin', employee: 'Employee', manager: 'Manager', director: 'Director', zonal_director: 'Zonal Director' };
const INTERNAL: HomeModule = { key: 'internal-control', title: 'Internal Control', description: 'Budgets, purchase checks, projects and audit', route: '/ic' };

export function DesktopHome({ user, modules, hrDashboard, unread }: { user: any; modules: HomeModule[]; hrDashboard: any; unread: number }) {
  const router = useRouter();
  const { width: winW } = useWindowDimensions();
  const [cat, setCat] = useState('');
  const [q, setQ] = useState('');
  const [ic, setIc] = useState(false);
  useEffect(() => { icApi.me().then(m => setIc(!!(m.is_ic || m.is_viewer))).catch(() => {}); }, []);
  const [portal, setPortal] = useState<PortalAccess | null>(null);
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const eid = String(user?.employee_id || '');
  useEffect(() => { loadPortalAccess(eid).then(setPortal).catch(() => setPortal(null)); }, [eid]);
  const portalGroups = useMemo(() => visiblePortalGroups(portal, eid), [portal, eid]);
  const hour = new Date().getHours();
  const hello = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const first = String(user?.display_name || user?.name || user?.employee_id || '').split(' ')[0];
  // people who run the Internal Control module are not always granted its tile, so the IC capability opens it too
  const all = useMemo(() => (ic && !modules.some(m => m.key === 'internal-control') ? [...modules, INTERNAL] : modules), [modules, ic]);
  const byKey = useMemo(() => Object.fromEntries(all.map(m => [m.key, m])), [all]);
  const go = (m?: HomeModule) => { if (m?.route && !m.comingSoon) router.push(m.route as any); };
  const needle = q.trim().toLowerCase();
  const match = (m: HomeModule) => !needle || `${m.title} ${m.description}`.toLowerCase().includes(needle);
  const grouped = GROUPS.map(g => ({ title: g.title, items: g.keys.map(k => byKey[k]).filter(Boolean).filter(match) }));
  const known = new Set(GROUPS.flatMap(g => g.keys));
  const more = all.filter(m => !known.has(m.key)).filter(match);
  if (more.length) grouped.push({ title: 'More', items: more });
  const pMatch = (p: PortalSection, group: string) => !needle || `${p.label} ${group} admin portal`.toLowerCase().includes(needle);
  const portalShown = portalGroups.map(g => ({ title: g.title, items: g.items.filter(p => pMatch(p, g.title)) })).filter(g => g.items.length);
  const sideGroups = [...GROUPS.map(g => ({ title: g.title, items: g.keys.map(k => byKey[k]).filter(Boolean) })), { title: 'More', items: all.filter(m => !known.has(m.key)) }].filter(g => g.items.length);
  const isHrView = ['hr', 'superadmin'].includes(user?.role || '');
  const role = ROLE[String(user?.role || 'employee')] || String(user?.role || 'employee').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
  const place = String(user?.branch_id || '').toUpperCase() === 'HO' || String(user?.branch_id || '').toUpperCase() === 'HEAD_OFFICE' ? 'head office' : String(user?.branch_id || '').replace(/_/g, ' ').toLowerCase();
  const wide3 = winW >= 1280;
  const initials = String(user?.display_name || user?.name || 'N').trim().split(/\s+/).slice(0, 2).map(w => w.charAt(0)).join('').toUpperCase();
  const tiles = sideGroups.map(g => ({ title: g.title, count: g.items.length, icon: TILE_ICON[g.title] || 'apps-outline' }));
  const activeCat = tiles.find(x => x.title === cat) || tiles[0];
  const shown = needle ? grouped.flatMap(g => g.items) : (grouped.find(g => g.title === activeCat?.title)?.items || []);
  const rightPanel = (
    <View style={wide3 ? s.right : s.rightInline} testID="dh-right">
      <View style={s.panel}><PunchCard /></View>
      <View style={[s.panel, { padding: 18 }]}>
        {isHrView && hrDashboard ? (<>
          <Text style={s.cardTitle}>Team at a glance</Text>
          <View style={s.stats}>
            <View><Text style={s.stat}>{hrDashboard.employee_stats?.total || 0}</Text><Text style={s.statL}>Employees</Text></View>
            <View><Text style={s.stat}>{hrDashboard.organization?.branches || 0}</Text><Text style={s.statL}>Branch</Text></View>
            <View><Text style={s.stat}>{hrDashboard.assessment_stats?.published_forms || 0}</Text><Text style={s.statL}>Active forms</Text></View>
          </View></>) : (<>
          <Text style={s.cardTitle}>Quick links</Text>
          {[['attendance', 'Apply for leave', '#F6D5E0'], ['my-duty', 'My shifts', '#EBDDF7'], ['tickets', 'Raise a helpdesk ticket', '#FBE3D6']].filter(([k]) => byKey[k]).map(([k, l, bg]) => (
            <TouchableOpacity key={k} style={[s.quick, { backgroundColor: bg }]} onPress={() => go(byKey[k])}><Text style={s.quickTxt}>{l}</Text></TouchableOpacity>))}</>)}
      </View>
      <View style={s.panel}><MyWorkCard flat /></View>
    </View>
  );
  return (
    <View style={s.root}>
      <View style={s.side}>
        <Image source={require('../../assets/images/nishka_logo.png')} style={s.logo} resizeMode="contain" />
        <ScrollView showsVerticalScrollIndicator={false}>
          <TouchableOpacity style={[s.item, s.itemOn]} onPress={() => router.push('/(tabs)' as any)} testID="dh-home"><Ionicons name="grid-outline" size={18} color="#fff" /><Text style={[s.itemTxt, s.itemTxtOn]}>Home</Text></TouchableOpacity>
          {byKey['task-management'] && <TouchableOpacity style={s.item} onPress={() => router.push('/task' as any)} testID="dh-side-tasks"><Ionicons name="checkbox-outline" size={18} color={INK} /><Text style={s.itemTxt}>Tasks</Text></TouchableOpacity>}
          <TouchableOpacity style={s.item} onPress={() => router.push('/chat' as any)} testID="dh-side-chat"><Ionicons name="chatbubble-outline" size={18} color={INK} /><Text style={s.itemTxt}>Chat</Text></TouchableOpacity>
          {/* every module the server granted, grouped; short labels from SIDE where one exists, else the module title */}
          {sideGroups.map(g => (<View key={g.title}><Text style={s.sideGroup}>{g.title.toUpperCase()}</Text>
            {g.items.map(m => (<TouchableOpacity key={m.key} style={s.item} onPress={() => go(m)} testID={`dh-side-${m.key}`}><Ionicons name={(KEY_ICON[m.key] || 'ellipse-outline') as any} size={18} color={INK} /><Text style={s.itemTxt} numberOfLines={1}>{sideLabel[m.key] || m.title}</Text></TouchableOpacity>))}</View>))}
          {portalGroups.length > 0 && (<View testID="dh-side-portal"><Text style={s.sideGroup}>ADMIN PORTAL</Text>
            {portalGroups.map(g => (<View key={g.title}>
              <TouchableOpacity style={s.item} onPress={() => setOpenGroup(openGroup === g.title ? null : g.title)} testID={`dh-side-pg-${g.title}`}>
                <Ionicons name={openGroup === g.title ? 'chevron-down' : 'chevron-forward'} size={16} color={INK} /><Text style={s.itemTxt}>{g.title} <Text style={s.count}>{g.items.length}</Text></Text></TouchableOpacity>
              {openGroup === g.title && g.items.map(p => (<TouchableOpacity key={p.key} style={[s.item, s.subItem]} onPress={() => openPortal(p.key)} testID={`dh-side-portal-${p.key}`}><Text style={s.subTxt}>{p.label}</Text></TouchableOpacity>))}
            </View>))}</View>)}
        </ScrollView>
        <TouchableOpacity style={s.me} onPress={() => router.push('/(tabs)/profile' as any)} testID="dh-profile"><Ionicons name="settings-outline" size={18} color={INK} /><View style={{ flex: 1 }}><Text style={s.meName} numberOfLines={1}>{user?.display_name || user?.name}</Text><Text style={s.meRole}>{role}</Text></View></TouchableOpacity>
      </View>
      <ScrollView style={s.main} contentContainerStyle={s.mainIn}>
        <View style={s.top}>
          <Text style={s.pageTitle}>Home</Text><Ionicons name="home-outline" size={16} color={ACCENT} />
          <View style={{ flex: 1 }} />
          {byKey['ai-search'] && <TouchableOpacity style={s.ghost} onPress={() => go(byKey['ai-search'])} testID="dh-ai"><Text style={s.ghostTxt}>Ask Nishka AI</Text></TouchableOpacity>}
          <View style={s.searchBox}>
            <Ionicons name="search-outline" size={16} color={MUTED} />
            <TextInput style={s.search} placeholder="Search menu" placeholderTextColor={MUTED} value={q} onChangeText={setQ} testID="dh-search" />
          </View>
          <TouchableOpacity style={s.bell} onPress={() => router.push('/notifications' as any)} testID="dh-alerts" accessibilityLabel="Alerts">
            <Ionicons name="notifications-outline" size={20} color={INK} />
            {unread > 0 && <View style={s.badge}><Text style={s.badgeTxt}>{unread > 99 ? '99+' : unread}</Text></View>}
          </TouchableOpacity>
          <TouchableOpacity style={s.miniAvatar} onPress={() => router.push('/(tabs)/profile' as any)}><Text style={s.miniAvatarTxt}>{initials}</Text></TouchableOpacity>
        </View>
        <LinearGradient colors={['#F0407F', '#F76FA0']} start={{ x: 0, y: 0.4 }} end={{ x: 1, y: 0.6 }} style={s.hero}>
          <View style={s.heroAvatar}><Text style={s.heroAvatarTxt}>{initials}</Text></View>
          <View style={{ flex: 1 }}>
            <Text style={s.heroHello} testID="dh-hello">{hello.toUpperCase()}</Text>
            <Text style={s.heroName}>{user?.display_name || user?.name || first}</Text>
            <Text style={s.heroRole}>{role}{place ? `, ${place}` : ''}</Text>
          </View>
        </LinearGradient>
        <View style={s.tiles}>
          {tiles.map(x => (
            <TouchableOpacity key={x.title} style={[s.tile, !needle && activeCat?.title === x.title && s.tileOn]} onPress={() => { setQ(''); setCat(x.title); }} testID={`dh-cat-${x.title}`}>
              <View style={s.tileIcon}><Ionicons name={x.icon as any} size={26} color={ACCENT_DARK} /></View>
              <Text style={s.tileTitle}>{x.title}</Text><Text style={s.tileSub} numberOfLines={2}>{TILE_SUB[x.title] || `${x.count} tools`}</Text>
            </TouchableOpacity>))}
        </View>        <Text style={s.section}>{needle ? 'Search results' : `Tools · ${activeCat?.title || ''}`}</Text>
        <View style={s.tools} testID="dh-directory">
          {shown.map(m => (
            <TouchableOpacity key={m.key} style={s.tool} onPress={() => go(m)} testID={`dh-mod-${m.key}`}>
              <Text style={s.entryTitle}>{m.title}{m.comingSoon ? ' (soon)' : ''}</Text><Text style={s.entryDesc} numberOfLines={2}>{m.description}</Text>
            </TouchableOpacity>))}
          {!shown.length && !portalShown.length && <Text style={s.sub}>Nothing matches your search.</Text>}
        </View>
        <Text style={s.section}>Today</Text>
        <View style={s.cards}>
          {byKey['task-management'] && <View style={s.card}><TasksTodayCard flat /></View>}
          <DeptBudgetCard />
          <View style={s.card}><MyRequisitionsCard /></View>
        </View>
        {!wide3 && rightPanel}
        {portalShown.length > 0 && (<View style={s.portalBox} testID="dh-portal">
          <Text style={s.portalHead}>Admin portal</Text>
          <Text style={[s.sub, { marginBottom: 14 }]}>Settings and admin pages. Each opens in the portal tab; sign in there once if asked.</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 28 }}>
            {portalShown.map(g => (<View key={g.title} style={s.col}>
              <Text style={s.colTitle}>{g.title}</Text>
              {g.items.map(p => (<TouchableOpacity key={p.key} style={s.pEntry} onPress={() => openPortal(p.key)} testID={`dh-portal-${p.key}`}>
                <Text style={s.pTitle}>{p.label} ↗</Text></TouchableOpacity>))}
            </View>))}
          </View>
        </View>)}
        <View style={s.alerts}><PushAlertsCard /></View>
      </ScrollView>
      {wide3 && <ScrollView style={s.rightScroll} contentContainerStyle={{ padding: 18 }}>{rightPanel}</ScrollView>}
    </View>
  );
}
const ROSE = '#C04365', DEEP = '#8E2A48', INK = '#3B2A30', MUTED = '#9A8A90', PAGE = '#FDF3F6', LINE = '#F6DDE5';
const ACCENT = '#EF3E7E', ACCENT_DARK = '#C9703F', TILE_BG = '#FDE6EE';
const TILE_ICON: Record<string, string> = { 'My work': 'briefcase-outline', People: 'people-outline', Business: 'stats-chart-outline', Support: 'help-buoy-outline', Control: 'shield-checkmark-outline', More: 'apps-outline' };
const TILE_SUB: Record<string, string> = { 'My work': 'Attendance, duty, training, tasks', People: 'Team records, hiring, roster, scores', Business: 'Sales, incentives, procurement, control', Support: 'SOPs, helpdesk, assets, workflows', Control: 'Messages, security, audits, alerts', More: 'Other tools you can open' };
const KEY_ICON: Record<string, string> = {
  attendance: 'time-outline', 'my-duty': 'calendar-outline', training: 'school-outline', 'task-management': 'checkbox-outline', 'my-assets': 'laptop-outline',
  hrms: 'people-outline', 'hr-module': 'briefcase-outline', 'duty-roster': 'calendar-outline', 'form-scores': 'document-text-outline', 'my-team': 'people-circle-outline',
  'unassigned-staff': 'person-add-outline', 'performance-review': 'ribbon-outline', salaries: 'wallet-outline',
  'chairman-report': 'newspaper-outline', 'sales-turnover': 'stats-chart-outline', incentives: 'gift-outline', procurement: 'cart-outline', 'internal-control': 'shield-checkmark-outline',
  'branch-performance': 'business-outline', 'branch-compare': 'git-compare-outline', 'top-salespeople': 'trophy-outline', 'sales-targets': 'flag-outline', 'scheme-payouts': 'cash-outline',
  'scheme-customers': 'person-outline', 'scheme-followup': 'call-outline', 'stock-turn': 'sync-outline', crm: 'heart-outline', 'walk-ins': 'walk-outline', travel: 'airplane-outline', reports: 'bar-chart-outline',
  sop: 'book-outline', tickets: 'chatbubbles-outline', 'ai-search': 'sparkles-outline', assets: 'cube-outline', incidents: 'warning-outline', 'workflow-hub': 'git-network-outline',
  'whatsapp-delivery': 'logo-whatsapp', 'message-log': 'mail-outline', 'security-log': 'lock-closed-outline', 'incentive-audit': 'search-outline', 'profit-warnings': 'alert-circle-outline',
  'leadership-reports': 'podium-outline', 'target-audit': 'checkmark-done-outline',
};
const s = StyleSheet.create({
  root: { flex: 1, flexDirection: 'row', backgroundColor: PAGE, minHeight: '100%' as any },
  side: { width: 240, backgroundColor: '#FFFAFB', borderRightWidth: 1, borderRightColor: LINE, paddingTop: 14, paddingBottom: 12, paddingHorizontal: 12 },
  logo: { width: 150, height: 64, alignSelf: 'flex-start', marginLeft: 4, marginBottom: 14 },
  sideGroup: { color: MUTED, fontSize: 11, letterSpacing: 0.6, marginTop: 18, marginBottom: 4, marginLeft: 8 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 10, marginBottom: 2 },
  itemOn: { backgroundColor: ACCENT }, itemTxt: { color: INK, fontSize: 14, flexShrink: 1 }, itemTxtOn: { color: '#fff', fontWeight: '700' },
  me: { flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: LINE, paddingTop: 10, marginTop: 8, paddingHorizontal: 6 },
  meName: { color: INK, fontWeight: '700', fontSize: 13 }, meRole: { color: MUTED, fontSize: 11 },
  main: { flex: 1 }, mainIn: { padding: 24, paddingBottom: 80, maxWidth: 1100, width: '100%' as any },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 18 },
  pageTitle: { fontSize: 18, fontWeight: '700', color: INK, marginRight: 4 },
  searchBox: { width: 240, flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#F4EEF0', borderRadius: 10, paddingHorizontal: 12 },
  search: { flex: 1, paddingVertical: 9, color: INK, outlineStyle: 'none' as any },
  bell: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center' },
  badge: { position: 'absolute', top: 0, right: 0, minWidth: 16, height: 16, borderRadius: 8, backgroundColor: ACCENT, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 3 },
  badgeTxt: { color: '#fff', fontSize: 10, fontWeight: '700' },
  miniAvatar: { width: 34, height: 34, borderRadius: 17, backgroundColor: '#FBD3E1', alignItems: 'center', justifyContent: 'center' }, miniAvatarTxt: { color: ACCENT, fontWeight: '800', fontSize: 12 },
  hero: { flexDirection: 'row', alignItems: 'center', gap: 22, borderRadius: 24, paddingVertical: 26, paddingHorizontal: 26, marginBottom: 18, overflow: 'hidden' },
  heroAvatar: { width: 84, height: 84, borderRadius: 42, backgroundColor: '#FBD3E1', borderWidth: 4, borderColor: '#FFFFFFCC', alignItems: 'center', justifyContent: 'center' },
  heroAvatarTxt: { color: ACCENT, fontSize: 30, fontWeight: '800' },
  heroHello: { color: '#FFE3EC', fontSize: 12, letterSpacing: 1.2, fontWeight: '600' }, heroName: { color: '#fff', fontSize: 28, fontWeight: '800', marginTop: 2 }, heroRole: { color: '#FFE3EC', fontSize: 13, marginTop: 2 },
  sub: { color: MUTED, marginTop: 2 },
  ghost: { borderWidth: 1, borderColor: ACCENT, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 8, backgroundColor: '#fff' }, ghostTxt: { color: ACCENT, fontWeight: '600' },
  section: { fontSize: 17, fontWeight: '800', color: INK, marginTop: 24, marginBottom: 10 },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 14 },
  tile: { width: 190, backgroundColor: '#fff', borderRadius: 16, paddingVertical: 20, paddingHorizontal: 14, alignItems: 'center', borderWidth: 1.5, borderColor: 'transparent', shadowColor: '#C04365', shadowOpacity: 0.08, shadowRadius: 10, shadowOffset: { width: 0, height: 3 } },
  tileOn: { borderColor: ACCENT },
  tileIcon: { width: 56, height: 56, borderRadius: 16, backgroundColor: TILE_BG, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  tileTitle: { color: INK, fontWeight: '700', fontSize: 15 }, tileSub: { color: MUTED, fontSize: 11.5, marginTop: 4, textAlign: 'center' },
  tools: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  tool: { width: 210, backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: LINE, padding: 14 },
  entryTitle: { color: INK, fontWeight: '700', fontSize: 14 }, entryDesc: { color: MUTED, fontSize: 12, marginTop: 4 },
  cards: { flexDirection: 'row', gap: 16, flexWrap: 'wrap' }, card: { flexGrow: 1, flexBasis: 300, backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: LINE, overflow: 'hidden' },
  right: { gap: 16 }, rightInline: { gap: 16, marginTop: 24 }, rightScroll: { width: 340, backgroundColor: '#FFF8FA', borderLeftWidth: 1, borderLeftColor: LINE },
  panel: { backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: LINE, overflow: 'hidden' },
  cardTitle: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 10 }, stats: { flexDirection: 'row', gap: 30 }, stat: { fontSize: 30, fontWeight: '800', color: INK }, statL: { color: MUTED, fontSize: 12 },
  quick: { borderRadius: 10, paddingVertical: 12, paddingHorizontal: 14, marginTop: 8 }, quickTxt: { color: INK, fontWeight: '600' },
  col: { flexGrow: 1, flexBasis: 200, minWidth: 190 }, colTitle: { color: ROSE, fontWeight: '800', fontSize: 15, paddingBottom: 6, marginBottom: 6, borderBottomWidth: 1, borderBottomColor: LINE },
  portalBox: { marginTop: 24, backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: LINE, padding: 24 },
  alerts: { marginTop: 14 },
  count: { color: MUTED, fontSize: 11 }, subItem: { paddingLeft: 42, paddingVertical: 6 }, subTxt: { color: INK, fontSize: 13 },
  portalHead: { fontSize: 18, fontWeight: '800', color: INK }, pEntry: { paddingVertical: 6 }, pTitle: { color: INK, fontWeight: '600', fontSize: 14 },
});