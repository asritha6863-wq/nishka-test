import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, useWindowDimensions, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../components/hr/charts';
import { icApi, icErr } from '../../services/icApi';
import { tr } from '../../i18n';

const nice = (v: string | number) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const monthLabel = (m: string) => { const [y, mo] = m.split('-').map(Number); return `${MONTHS[(mo || 1) - 1]} ${y}`; };
const shiftMonth = (m: string, d: number) => { const [y, mo] = m.split('-').map(Number); const t = new Date(y, mo - 1 + d, 1); return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}`; };
const initials = (n: string) => String(n || '?').split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase();

const LINKS: { label: string; hint: string; route: string; icon: keyof typeof Ionicons.glyphMap }[] = [
  { label: 'Purchase requests', hint: 'Requests, POs, GRN, invoices, payments', route: '/procurement', icon: 'cart-outline' },
  { label: 'Payments board', hint: 'What is due and what is paid', route: '/procurement/payments-board', icon: 'card-outline' },
  { label: 'Spend report', hint: 'Spend by store, category, supplier', route: '/procurement/spend', icon: 'bar-chart-outline' },
  { label: 'Tasks', hint: 'Open and finished tasks', route: '/task', icon: 'checkbox-outline' },
];

/** Control and audit, read only: choose a unit, then an employee, to see their purchase requests for a month. */
export default function Audit() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const wide = width >= 1100;
  const [units, setUnits] = useState<any>(null);
  const [unit, setUnit] = useState('');
  const [people, setPeople] = useState<any[] | null>(null);
  const [q, setQ] = useState('');
  const [person, setPerson] = useState<any>(null);
  const [act, setAct] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const [err, setErr] = useState('');
  const thisMonth = new Date().toISOString().slice(0, 7);

  const load = useCallback(async () => { try { setErr(''); setUnits(await icApi.unitsMe()); } catch (e) { setErr(icErr(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const pickUnit = async (u: string) => {
    setUnit(u); setPerson(null); setAct(null); setPeople(null); setQ('');
    try { setErr(''); setPeople(await icApi.unitEmployees(u)); } catch (e) { setErr(icErr(e)); setPeople([]); }
  };
  useEffect(() => {
    if (!person) return;
    let live = true;
    setBusy(true);
    icApi.activity(person.employee_id, month).then(a => { if (live) { setErr(''); setAct(a); } }).catch(e => live && setErr(icErr(e))).finally(() => live && setBusy(false));
    return () => { live = false; };
  }, [person, month]);
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return (people || []).filter(p => !t || `${p.name} ${p.employee_id} ${p.designation || ''}`.toLowerCase().includes(t));
  }, [people, q]);

  const left = (
    <View style={wide ? { flex: 1, minWidth: 0 } : undefined}>
      <Card style={s.card}>
        <Text style={s.h2}>{tr("1. Choose a unit")}</Text>
        {units?.note ? <Text style={s.note}>{units.note}</Text> : null}
        {!units && !err && <ActivityIndicator color={ROSE} />}
        <View style={s.wrap}>{(units?.units || []).map((u: string) => (
          <TouchableOpacity key={u} style={[s.chip, unit === u && s.chipOn]} onPress={() => pickUnit(u)} testID={`au-unit-${u}`}>
            <Text style={[s.chipTxt, unit === u && { color: '#fff', fontWeight: '700' }]}>{u}</Text></TouchableOpacity>))}</View>
        {units && !(units.units || []).length && <Text style={s.note}>{tr("No unit is assigned to you yet. The Admin assigns them.")}</Text>}
      </Card>
      {!!unit && (
        <Card style={s.card}>
          <Text style={s.h2}>{tr("2. Choose an employee")}</Text>
          <View style={s.searchWrap}>
            <Ionicons name="search-outline" size={16} color={MUTED} />
            <TextInput style={[s.search, Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : null]} value={q} onChangeText={setQ} placeholder={tr("Search by name or ID")} placeholderTextColor="#a8999e" testID="au-search" />
          </View>
          {!people && <ActivityIndicator color={ROSE} style={{ marginTop: 10 }} />}
          {people && !shown.length && <Text style={s.note}>{people.length ? 'Nobody matches the search.' : `Nobody is in ${unit}.`}</Text>}
          {shown.map(p => {
            const on = person?.employee_id === p.employee_id;
            return (
              <TouchableOpacity key={p.employee_id} style={[s.person, on && s.personOn]} onPress={() => setPerson(p)} testID={`au-emp-${p.employee_id}`}>
                <View style={[s.avatar, on && { backgroundColor: ROSE }]}><Text style={[s.avatarTxt, on && { color: '#fff' }]}>{initials(p.name)}</Text></View>
                <View style={{ flex: 1 }}>
                  <Text style={s.pName} numberOfLines={1}>{p.name}</Text>
                  <Text style={s.note} numberOfLines={1}>{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}</Text>
                </View>
                <Ionicons name="chevron-forward" size={16} color={on ? ROSE : '#c9b8be'} />
              </TouchableOpacity>
            );
          })}
        </Card>
      )}
    </View>
  );

  const right = (
    <View style={wide ? { flex: 1.2, minWidth: 0 } : undefined}>
      <Card style={s.card}>
        {!person ? (
          <View style={tr(s.empty)} testID="au-empty">
            <Ionicons name="person-circle-outline" size={44} color="#d8c6cc" />
            <Text style={s.emptyTxt}>{tr("Choose a unit and an employee to see their purchase requests.")}</Text>
          </View>
        ) : (
          <>
            <View style={s.resHead}>
              <View style={[s.avatar, s.avatarBig]}><Text style={[s.avatarTxt, { fontSize: 16 }]}>{initials(person.name)}</Text></View>
              <View style={{ flex: 1 }}>
                <Text style={s.resName} testID="au-title">{person.name}</Text>
                <Text style={s.note}>{person.employee_id}{person.designation ? ` · ${person.designation}` : ''} · {unit}</Text>
              </View>
            </View>
            <View style={s.monthRow}>
              <TouchableOpacity style={s.mBtn} onPress={() => setMonth(m => shiftMonth(m, -1))} testID="au-month-prev" accessibilityLabel="Previous month"><Ionicons name="chevron-back" size={18} color={INK} /></TouchableOpacity>
              <Text style={s.mTxt} testID="au-month">{monthLabel(month)}</Text>
              <TouchableOpacity style={[s.mBtn, month >= thisMonth && { opacity: 0.35 }]} disabled={month >= thisMonth} onPress={() => setMonth(m => shiftMonth(m, 1))} testID="au-month-next" accessibilityLabel="Next month"><Ionicons name="chevron-forward" size={18} color={INK} /></TouchableOpacity>
              {busy && <ActivityIndicator color={ROSE} size="small" />}
            </View>
            {act && (
              <>
                <Text style={s.sec}>{tr("Purchase requests")}</Text>
                <View style={s.stats}>
                  <Stat label={tr("Requests")} value={String(act.purchase_requests.count)} testID="au-pr-count" />
                  <Stat label={tr("Value (AED)")} value={nice(act.purchase_requests.total)} testID="au-pr-total" />
                  <Stat label={tr("Rejected")} value={String(act.purchase_requests.rejected)} warn={act.purchase_requests.rejected > 0} testID="au-pr-rejected" />
                </View>
              </>
            )}
          </>
        )}
      </Card>
    </View>
  );

  return (
    <HrShell>
      <ScrollView contentContainerStyle={[s.page, wide && { maxWidth: 1200 }]} keyboardShouldPersistTaps="handled">
        <View style={s.titleRow}>
          <View style={{ flex: 1 }}>
            <Text style={s.h1}>{tr("Control & audit")}</Text>
            <Text style={s.sub}>{tr("Check what an employee requested and spent in a month.")}</Text>
          </View>
          <View style={s.badge}><Ionicons name="eye-outline" size={14} color="#1F5F5B" /><Text style={s.badgeTxt}>{tr("Read only")}</Text></View>
        </View>
        {!!err && <Text style={s.err} testID="au-error">{err}</Text>}
        <View style={wide ? s.cols : undefined}>{left}{right}</View>
        <Text style={[s.h2, { marginTop: 8 }]}>{tr("Related screens")}</Text>
        <View style={s.linkGrid}>
          {LINKS.map(l => (
            <TouchableOpacity key={l.route} style={s.linkCard} onPress={() => router.push(l.route as any)} testID={`au-link-${l.route.split('/').pop()}`}>
              <View style={s.linkIcon}><Ionicons name={l.icon} size={20} color={ROSE} /></View>
              <View style={{ flex: 1 }}><Text style={s.linkLbl}>{tr(l.label)}</Text><Text style={s.note}>{tr(l.hint)}</Text></View>
              <Ionicons name="arrow-forward" size={16} color={ROSE} />
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </HrShell>
  );
}

function Stat({ label, value, warn, testID }: { label: string; value: string; warn?: boolean; testID?: string }) {
  return (
    <View style={[s.stat, warn && { borderColor: '#F5C2C2', backgroundColor: '#FFF5F5' }]}>
      <Text style={[s.statVal, warn && { color: '#C62828' }]} testID={testID}>{value}</Text>
      <Text style={s.statLbl}>{tr(label)}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' },
  titleRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, marginBottom: 14 },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3 },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#E3F1EF', borderRadius: 14, paddingHorizontal: 10, paddingVertical: 5 }, badgeTxt: { color: '#1F5F5B', fontWeight: '700', fontSize: 12 },
  cols: { flexDirection: 'row', gap: 16, alignItems: 'flex-start' },
  card: { marginBottom: 14 },
  h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 10 },
  sec: { fontSize: 13, fontWeight: '800', color: MUTED, marginTop: 14, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 0.5 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  searchWrap: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 10, paddingHorizontal: 12, marginBottom: 8 },
  search: { flex: 1, paddingVertical: 9, fontSize: 14, color: INK },
  person: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 9, paddingHorizontal: 8, borderRadius: 10 },
  personOn: { backgroundColor: '#FDF2F5' },
  avatar: { width: 36, height: 36, borderRadius: 18, backgroundColor: '#F3E3E8', alignItems: 'center', justifyContent: 'center' }, avatarBig: { width: 48, height: 48, borderRadius: 24 },
  avatarTxt: { color: ROSE, fontWeight: '800', fontSize: 13 },
  pName: { color: INK, fontWeight: '700', fontSize: 14 },
  empty: { alignItems: 'center', paddingVertical: 36, paddingHorizontal: 20, gap: 10 }, emptyTxt: { color: MUTED, textAlign: 'center', maxWidth: 320 },
  resHead: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  resName: { fontSize: 18, fontWeight: '800', color: INK },
  monthRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 14 },
  mBtn: { width: 34, height: 34, borderRadius: 17, borderWidth: 1, borderColor: '#e6dcdf', alignItems: 'center', justifyContent: 'center', backgroundColor: '#fff' },
  mTxt: { fontSize: 15, fontWeight: '800', color: INK, minWidth: 130, textAlign: 'center' },
  stats: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  stat: { flexGrow: 1, flexBasis: 120, borderWidth: 1, borderColor: '#f0dde3', borderRadius: 12, padding: 12, backgroundColor: '#fff' },
  statVal: { fontSize: 20, fontWeight: '800', color: INK }, statLbl: { color: MUTED, fontSize: 12, marginTop: 2 },
  linkGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  linkCard: { flexGrow: 1, flexBasis: 260, flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#f0dde3', padding: 14 },
  linkIcon: { width: 38, height: 38, borderRadius: 10, backgroundColor: '#FDF2F5', alignItems: 'center', justifyContent: 'center' },
  linkLbl: { color: INK, fontWeight: '800', fontSize: 14 },
  note: { fontSize: 12, color: MUTED, marginTop: 2 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
