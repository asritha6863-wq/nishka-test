import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { peopleApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';
import { EMPLOYEE_KINDS, isEmployeeKind, kindLabel } from '../../../components/hr/employeeKinds';

export default function Employees() {
  const router = useRouter();
  const params = useLocalSearchParams<{ kind?: string }>();   // /hr/employees?kind=intern — the Onboarding tile "Interns"
  const [q, setQ] = useState('');
  const [kind, setKind] = useState(isEmployeeKind(params.kind) ? String(params.kind) : '');
  const [status, setStatus] = useState('active');
  const [d, setD] = useState<any>({ items: [], total: 0, counts: {} });
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const load = useCallback(async (p = 1, k = kind, st = status, query = q) => {
    try {
      setErr('');
      const params: any = { page: p, page_size: 20 };
      if (k) params.kind = k;
      if (st) params.status = st;
      if (query.trim()) params.q = query.trim();
      setD(await peopleApi.list(params)); setPage(p);
    } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
  }, [kind, status, q]);
  useFocusEffect(useCallback(() => { load(1); }, [load]));
  const pages = Math.max(1, Math.ceil((d.total || 0) / 20));
  const c = d.counts || {};
  const n = (s: string, k: string) => c[`${s}:${k}`] || 0;
  const activeByKind = EMPLOYEE_KINDS.filter(x => n('active', x.key) > 0).map(x => `${n('active', x.key)} ${x.plural.toLowerCase()}`);
  const leftTotal = EMPLOYEE_KINDS.reduce((sum, x) => sum + n('left', x.key), 0);
  const Chip = ({ label, on, onPress, id }: any) => <TouchableOpacity style={[s.chip, on && s.chipOn]} onPress={onPress} testID={id}><Text style={[s.chipTxt, on && { color: '#fff' }]}>{tr(label)}</Text></TouchableOpacity>;

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.head}><View style={{ flex: 1 }}><Text style={s.h1}>{tr("Employees")}</Text><Text style={s.sub}>{[...(activeByKind.length ? activeByKind : ['0 active']), `${leftTotal} left`].join(' · ')}</Text></View>
          <TouchableOpacity style={s.btn} onPress={() => router.push('/hr/employees/new' as any)} testID="emp-new"><Text style={s.btnTxt}>{tr("+ Add")}</Text></TouchableOpacity></View>
        <TextInput style={s.search} placeholder={tr("Search name, code, email, passport or login ID")} placeholderTextColor="#9b8b90" value={q} onChangeText={setQ} onSubmitEditing={() => load(1)} returnKeyType="search" testID="emp-search" />
        <View style={s.row}>
          <Chip label={tr("Active")} on={status === 'active'} onPress={() => { setStatus('active'); load(1, kind, 'active'); }} id="emp-st-active" />
          <Chip label={tr("Left")} on={status === 'left'} onPress={() => { setStatus('left'); load(1, kind, 'left'); }} id="emp-st-left" />
          <Chip label={tr("All")} on={status === ''} onPress={() => { setStatus(''); load(1, kind, ''); }} />
          {EMPLOYEE_KINDS.map(x => (
            <Chip key={x.key} label={x.plural} on={kind === x.key} id={`emp-kind-${x.key}`} onPress={() => { const k = kind === x.key ? '' : x.key; setKind(k); load(1, k); }} />
          ))}
        </View>
        {loading && <ActivityIndicator color={ROSE} style={{ marginTop: 20 }} />}
        {!!err && <Text style={s.err}>{err}</Text>}
        {!loading && d.items.length === 0 && <Text style={tr(s.empty)}>{tr("No one found.")}</Text>}
        {d.items.map((e: any) => (
          <TouchableOpacity key={e.employee_code} onPress={() => router.push(`/hr/employees/${e.employee_code}` as any)} testID={`emp-${e.employee_code}`}>
            <Card style={s.card}>
              <View style={{ flex: 1 }}><Text style={s.name}>{e.full_name}</Text><Text style={s.note}>{e.employee_code} · {e.designation || '-'} · {e.department}</Text>
                <Text style={s.note}>{e.user_id ? `Login ${e.user_id}` : 'No login yet'}{e.post_id ? ' · in a post' : ''}</Text></View>
              <Text style={[s.pill, e.status === 'left' && { color: '#C62828', backgroundColor: '#FDECEA' }]}>{e.status === 'left' ? 'Left' : (e.kind || 'employee') === 'employee' ? 'Active' : kindLabel(e.kind)}</Text>
            </Card>
          </TouchableOpacity>
        ))}
        {pages > 1 && <View style={s.pager}>
          <TouchableOpacity disabled={page <= 1} onPress={() => load(page - 1)}><Text style={[s.pg, page <= 1 && { opacity: 0.3 }]}>{tr("‹ Previous")}</Text></TouchableOpacity>
          <Text style={s.note}>{tr("Page")} {page} of {pages}</Text>
          <TouchableOpacity disabled={page >= pages} onPress={() => load(page + 1)}><Text style={[s.pg, page >= pages && { opacity: 0.3 }]}>{tr("Next ›")}</Text></TouchableOpacity></View>}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 80, maxWidth: 860, width: '100%', alignSelf: 'center' }, head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3 }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingHorizontal: 16, paddingVertical: 10 }, btnTxt: { color: '#fff', fontWeight: '800' },
  search: { backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: '#e6dcdf', padding: 11, color: INK }, row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 12 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 8, padding: 14 }, name: { fontSize: 15, fontWeight: '700', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3 },
  pill: { fontSize: 11.5, fontWeight: '800', color: '#2E7D32', backgroundColor: '#E8F5E9', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  pager: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }, pg: { color: ROSE, fontWeight: '700' }, err: { color: '#C62828', fontWeight: '600' }, empty: { color: MUTED, textAlign: 'center', marginTop: 30 },
});
