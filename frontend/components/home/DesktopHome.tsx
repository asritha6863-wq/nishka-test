import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet } from 'react-native';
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
  return (
    <View style={s.root}>
      <View style={s.side}>
        <Text style={s.brand}>Nishka One</Text>
        <ScrollView>
          <TouchableOpacity style={s.item} onPress={() => router.push('/(tabs)' as any)} testID="dh-home"><Text style={[s.itemTxt, { fontWeight: '700' }]}>Home</Text></TouchableOpacity>
          {byKey['task-management'] && <TouchableOpacity style={s.item} onPress={() => router.push('/task' as any)} testID="dh-side-tasks"><Text style={[s.itemTxt, { fontWeight: '700' }]}>Tasks</Text></TouchableOpacity>}
          <TouchableOpacity style={s.item} onPress={() => router.push('/chat' as any)} testID="dh-side-chat"><Text style={s.itemTxt}>Chat</Text></TouchableOpacity>
          {/* every module the server granted, grouped; short labels from SIDE where one exists, else the module title */}
          {sideGroups.map(g => (<View key={g.title}><Text style={s.sideGroup}>{g.title}</Text>
            {g.items.map(m => (<TouchableOpacity key={m.key} style={s.item} onPress={() => go(m)} testID={`dh-side-${m.key}`}><Text style={s.itemTxt}>{sideLabel[m.key] || m.title}</Text></TouchableOpacity>))}</View>))}
          {portalGroups.length > 0 && (<View testID="dh-side-portal"><Text style={s.sideGroup}>Admin portal</Text>
            {portalGroups.map(g => (<View key={g.title}>
              <TouchableOpacity style={s.item} onPress={() => setOpenGroup(openGroup === g.title ? null : g.title)} testID={`dh-side-pg-${g.title}`}>
                <Text style={s.itemTxt}>{openGroup === g.title ? '▾' : '▸'} {g.title} <Text style={s.count}>{g.items.length}</Text></Text></TouchableOpacity>
              {openGroup === g.title && g.items.map(p => (<TouchableOpacity key={p.key} style={[s.item, s.subItem]} onPress={() => openPortal(p.key)} testID={`dh-side-portal-${p.key}`}><Text style={s.subTxt}>{p.label}</Text></TouchableOpacity>))}
            </View>))}</View>)}
        </ScrollView>
        <TouchableOpacity style={s.me} onPress={() => router.push('/(tabs)/profile' as any)} testID="dh-profile"><Text style={s.meName} numberOfLines={1}>{user?.display_name || user?.name}</Text><Text style={s.meRole}>{role}</Text></TouchableOpacity>
      </View>

      <ScrollView style={s.main} contentContainerStyle={s.mainIn}>
        <View style={s.top}>
          <View style={{ flex: 1 }}>
            <Text style={s.hello} testID="dh-hello">{hello}, {first}</Text>
            <Text style={s.sub}>{role}{place ? `, ${place}` : ''}</Text>
          </View>
          <TextInput style={s.search} placeholder="Search tools, people, SOPs, requests" value={q} onChangeText={setQ} testID="dh-search" />
          {byKey['ai-search'] && <TouchableOpacity style={s.ghost} onPress={() => go(byKey['ai-search'])} testID="dh-ai"><Text style={s.ghostTxt}>Ask Nishka AI</Text></TouchableOpacity>}
          <TouchableOpacity style={s.ghost} onPress={() => router.push('/notifications' as any)} testID="dh-alerts"><Text style={s.ghostTxt}>Alerts{unread > 0 ? ` · ${unread > 99 ? '99+' : unread}` : ''}</Text></TouchableOpacity>
        </View>

        <View style={s.cards}>
          <View style={s.card}><MyWorkCard flat /></View>
          {byKey['task-management'] && <View style={s.card}><TasksTodayCard flat /></View>}
          <DeptBudgetCard />
          <View style={s.card}><PunchCard /></View>
          <View style={s.card}><MyRequisitionsCard /></View>
          <View style={[s.card, { padding: 18 }]}>
            {isHrView && hrDashboard ? (<>
              <Text style={s.cardTitle}>Team at a glance</Text>
              <View style={s.stats}>
                <View><Text style={s.stat}>{hrDashboard.employee_stats?.total || 0}</Text><Text style={s.statL}>Employees</Text></View>
                <View><Text style={s.stat}>{hrDashboard.organization?.branches || 0}</Text><Text style={s.statL}>Branch</Text></View>
                <View><Text style={s.stat}>{hrDashboard.assessment_stats?.published_forms || 0}</Text><Text style={s.statL}>Active forms</Text></View>
              </View></>) : (<>
              <Text style={s.cardTitle}>Quick links</Text>
              {[['attendance', 'Apply for leave'], ['my-duty', 'My shifts'], ['tickets', 'Raise a helpdesk ticket']].filter(([k]) => byKey[k]).map(([k, l]) => (
                <TouchableOpacity key={k} onPress={() => go(byKey[k])}><Text style={s.link}>{l} →</Text></TouchableOpacity>))}</>)}
          </View>
        </View>

        <View style={s.dir} testID="dh-directory">
          {grouped.filter(g => g.items.length).map(g => (
            <View key={g.title} style={s.col}>
              <Text style={s.colTitle}>{g.title}</Text>
              {g.items.map(m => (
                <TouchableOpacity key={m.key} style={s.entry} onPress={() => go(m)} testID={`dh-mod-${m.key}`}>
                  <Text style={s.entryTitle}>{m.title}{m.comingSoon ? ' (soon)' : ''}</Text><Text style={s.entryDesc}>{m.description}</Text>
                </TouchableOpacity>))}
            </View>))}
          {grouped.every(g => !g.items.length) && !portalShown.length && <Text style={s.sub}>Nothing matches your search.</Text>}
        </View>
        {portalShown.length > 0 && (<View style={[s.dir, { flexDirection: 'column', gap: 0 }]} testID="dh-portal">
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
    </View>
  );
}
const MAROON = '#3A0F1E', CRIMSON = '#A62B4C', INK = '#2B0F18', MUTED = '#7A6A70';
const s = StyleSheet.create({
  root: { flex: 1, flexDirection: 'row', backgroundColor: '#F7F3F2', minHeight: '100%' as any },
  side: { width: 210, backgroundColor: MAROON, paddingTop: 22, paddingBottom: 14, paddingHorizontal: 14 }, brand: { color: '#fff', fontSize: 20, fontWeight: '800', marginBottom: 18, marginLeft: 6 },
  sideGroup: { color: '#C99AA8', fontSize: 11, marginTop: 16, marginBottom: 4, marginLeft: 6 }, item: { paddingVertical: 8, paddingHorizontal: 6, borderRadius: 6 }, itemTxt: { color: '#fff', fontSize: 14 },
  me: { borderTopWidth: 1, borderTopColor: '#5B2434', paddingTop: 10, marginTop: 8 }, meName: { color: '#fff', fontWeight: '700', fontSize: 13 }, meRole: { color: '#C99AA8', fontSize: 11 },
  main: { flex: 1 }, mainIn: { padding: 28, paddingBottom: 80, maxWidth: 1180, width: '100%' as any },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' }, hello: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 2 },
  search: { width: 270, borderWidth: 1, borderColor: '#E8DDE0', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 9, backgroundColor: '#fff', color: INK },
  ghost: { borderWidth: 1, borderColor: CRIMSON, borderRadius: 8, paddingHorizontal: 14, paddingVertical: 9, backgroundColor: '#fff' }, ghostTxt: { color: CRIMSON, fontWeight: '600' },
  cards: { flexDirection: 'row', gap: 16, marginTop: 18, flexWrap: 'wrap' }, card: { flexGrow: 1, flexBasis: 300, backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#EEE3E6', overflow: 'hidden' },
  cardTitle: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 10 }, stats: { flexDirection: 'row', gap: 30 }, stat: { fontSize: 30, fontWeight: '800', color: INK }, statL: { color: MUTED, fontSize: 12 },
  link: { color: CRIMSON, fontWeight: '700', marginTop: 10 },
  dir: { flexDirection: 'row', flexWrap: 'wrap', gap: 28, marginTop: 18, backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#EEE3E6', padding: 24 },
  col: { flexGrow: 1, flexBasis: 200, minWidth: 190 }, colTitle: { color: CRIMSON, fontWeight: '800', fontSize: 15, paddingBottom: 6, marginBottom: 6, borderBottomWidth: 1, borderBottomColor: '#EADDE1' },
  entry: { paddingVertical: 9 }, entryTitle: { color: INK, fontWeight: '700', fontSize: 14 }, entryDesc: { color: MUTED, fontSize: 12, marginTop: 2 },
  alerts: { marginTop: 14 },
  count: { color: '#C99AA8', fontSize: 11 }, subItem: { paddingLeft: 20, paddingVertical: 6 }, subTxt: { color: '#F3E3E8', fontSize: 13 },
  portalHead: { fontSize: 18, fontWeight: '800', color: INK }, pEntry: { paddingVertical: 6 }, pTitle: { color: INK, fontWeight: '600', fontSize: 14 },
});
