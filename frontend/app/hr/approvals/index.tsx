import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { peopleApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const COL: Record<string, string> = { pending: '#F57C00', active: '#2E7D32', rejected: '#C62828', ended: '#78909C' };
const LBL: Record<string, string> = { pending: 'Waiting', active: 'Approved', rejected: 'Rejected', ended: 'Ended' };
const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');

/** HR approvals: the manager of a post decides who may sit in it. HR sees everything and can withdraw a request. */
export default function Approvals() {
  const [items, setItems] = useState<any[] | null>(null);
  const [tab, setTab] = useState('pending');
  const [note, setNote] = useState<Record<string, string>>({});
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); setItems((await peopleApi.assignments()).items); } catch (e) { setErr(errText(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>) => { setBusy(true); setErr(''); try { await fn(); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const list = (items || []).filter(a => tab === 'all' || a.status === tab);
  const waiting = (items || []).filter(a => a.can_decide).length;

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("HR approvals")}</Text><Text style={s.sub}>{tr("People proposed for a post wait for the manager of that post.")}</Text>
        <View style={s.tabs}>{[['pending', `Waiting${items ? ` (${(items || []).filter(a => a.status === 'pending').length})` : ''}`], ['active', 'Approved'], ['rejected', 'Rejected'], ['ended', 'Ended'], ['all', 'All']].map(([k, l]) => (
          <TouchableOpacity key={k} style={[s.tab, tab === k && s.tabOn]} onPress={() => setTab(k)} testID={`ap-tab-${k}`}><Text style={[s.tabTxt, tab === k && { color: '#fff' }]}>{tr(l)}</Text></TouchableOpacity>))}</View>
        {waiting > 0 && <Text style={tr(s.hint)}>{waiting} for you to decide.</Text>}
        {!!err && <Text style={s.err} testID="ap-error">{err}</Text>}
        {!items && !err && <ActivityIndicator color={ROSE} />}
        {items && list.length === 0 && <Text style={tr(s.empty)}>{tr("Nothing here.")}</Text>}
        {list.map(a => (
          <Card key={a.assignment_id} style={{ marginBottom: 10 }}>
            <View style={s.top}><View style={{ flex: 1 }}><Text style={s.name}>{a.employee_name} <Text style={s.note}>({a.employee_code})</Text></Text><Text style={s.note}>→ {a.post_title}</Text></View>
              <Text style={[s.pill, { color: COL[a.status], backgroundColor: COL[a.status] + '22' }]}>{LBL[a.status]}</Text></View>
            <Text style={s.note}>{tr("Proposed by")} {a.requested_by_name} · {fmt(a.requested_at)}{a.note ? ` · “${a.note}”` : ''}</Text>
            {a.status === 'pending' && <Text style={s.note}>{tr("Approver:")} {a.approver_via === 'md' || a.approver_via === 'chairman' || a.approver_via === 'superadmin' ? `${a.approver_via.toUpperCase()} (nobody above)` : `the person in “${a.approver_via}”`}</Text>}
            {a.decision_note ? <Text style={s.note}>{LBL[a.status]} by {a.decided_by_name}: {a.decision_note}</Text> : null}
            {a.can_decide && (<View style={{ marginTop: 10 }}>
              <TextInput style={s.in} placeholder={tr("Note (required to reject)")} value={note[a.assignment_id] || ''} onChangeText={t => setNote({ ...note, [a.assignment_id]: t })} testID="ap-note" />
              <View style={s.row}>
                <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="ap-approve" onPress={() => run(() => peopleApi.approve(a.assignment_id, note[a.assignment_id]))}><Text style={s.btnTxt}>{tr("Approve")}</Text></TouchableOpacity>
                <TouchableOpacity style={[s.btn, { backgroundColor: '#C62828' }, busy && s.dim]} disabled={busy} testID="ap-reject" onPress={() => run(() => peopleApi.reject(a.assignment_id, note[a.assignment_id] || ''))}><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity>
              </View></View>)}
            {['pending', 'active'].includes(a.status) && !a.can_decide && a.requested_by && (
              <TouchableOpacity onPress={() => run(() => peopleApi.endAssignment(a.assignment_id, 'Withdrawn by HR'))}><Text style={s.link}>{a.status === 'pending' ? 'Withdraw this request' : 'End this placement'}</Text></TouchableOpacity>)}
          </Card>))}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 },
  tabs: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 }, tab: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, tabOn: { backgroundColor: ROSE, borderColor: ROSE }, tabTxt: { color: INK, fontSize: 13 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 10 }, name: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3, lineHeight: 17 },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' },
  row: { flexDirection: 'row', gap: 10, marginTop: 10 }, btn: { flex: 1, backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '800' }, dim: { opacity: 0.6 },
  link: { paddingVertical: 8, color: ROSE, fontWeight: '700', marginTop: 10, fontSize: 12 }, hint: { color: '#F57C00', fontWeight: '700', marginBottom: 8 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, empty: { color: MUTED, textAlign: 'center', marginTop: 30 },
});
