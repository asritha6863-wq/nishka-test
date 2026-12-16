import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { complaintsApi, hrApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const COL: Record<string, string> = { open: '#F57C00', in_review: '#1565C0', resolved: '#2E7D32', closed: '#78909C' };
const LBL: Record<string, string> = { open: 'Open', in_review: 'In review', resolved: 'Resolved', closed: 'Closed' };
const CATS = ['workplace', 'harassment', 'pay', 'safety', 'manager', 'colleague', 'other'];
const day = (iso?: string) => (iso ? new Date(iso).toLocaleDateString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', year: 'numeric' }) : '');

/** Anybody can raise a complaint and follow their own. HR sees all of them. */
export default function Complaints() {
  const router = useRouter();
  const [isHr, setIsHr] = useState(false);
  const [mine, setMine] = useState<any[] | null>(null);
  const [all, setAll] = useState<any[]>([]);
  const [f, setF] = useState({ category: 'workplace', subject: '', details: '', against_id: '' });
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setErr('');
      const a = await hrApi.me(); const hr = !!(a.is_admin || a.is_hr_manager); setIsHr(hr);
      setMine(await complaintsApi.mine()); setAll(hr ? await complaintsApi.all() : []);
    } catch (e) { setErr(errText(e)); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const send = async () => {
    setBusy(true); setErr('');
    try { const c = await complaintsApi.raise({ ...f, against_id: f.against_id.trim() || null }); setF({ ...f, subject: '', details: '', against_id: '' }); router.push(`/hr/complaints/${c.code}` as any); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const Row = ({ c }: any) => (
    <TouchableOpacity onPress={() => router.push(`/hr/complaints/${c.code}` as any)} testID={`cp-row-${c.code}`}>
      <Card style={{ marginBottom: 10 }}><View style={s.row}><View style={{ flex: 1 }}><Text style={s.name}>{c.subject}</Text>
        <Text style={s.note}>{c.code} · {c.category} · {day(c.created_at)}{c.raised_by_name && isHr ? ` · ${c.raised_by_name}` : ''}</Text></View>
        <Text style={[s.pill, { color: COL[c.status], backgroundColor: COL[c.status] + '22' }]}>{LBL[c.status]}</Text></View></Card>
    </TouchableOpacity>);
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Complaints")}</Text>
        <Text style={s.sub}>{tr("Only you, the HR Manager and the Admin can read a complaint.")}</Text>
        {!!err && <Text style={s.err} testID="cp-error">{err}</Text>}
        {!mine && !err && <ActivityIndicator color={ROSE} />}
        <Card style={{ marginBottom: 14 }}>
          <Text style={s.h2}>{tr("Raise a complaint")}</Text>
          <View style={s.wrap}>{CATS.map(k => (<TouchableOpacity key={k} style={[s.chip, f.category === k && s.chipOn]} onPress={() => setF({ ...f, category: k })}><Text style={[s.chipTxt, f.category === k && { color: '#fff' }]}>{k}</Text></TouchableOpacity>))}</View>
          <TextInput style={s.in} placeholder={tr("Subject")} value={f.subject} onChangeText={t => setF({ ...f, subject: t })} testID="cp-subject" />
          <TextInput style={[s.in, { height: 110, textAlignVertical: 'top', marginTop: 8 }]} multiline placeholder={tr("What happened?")} value={f.details} onChangeText={t => setF({ ...f, details: t })} testID="cp-details" />
          <TextInput style={[s.in, { marginTop: 8 }]} placeholder={tr("Employee ID of the person it is about (optional)")} value={f.against_id} onChangeText={t => setF({ ...f, against_id: t })} testID="cp-against" />
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID="cp-send"><Text style={s.btnTxt}>{tr("Send to HR")}</Text></TouchableOpacity>
        </Card>
        <Text style={s.h2}>{tr("My complaints")}</Text>
        {mine && mine.length === 0 && <Text style={s.note}>{tr("You have not raised any complaint.")}</Text>}
        {(mine || []).map(c => <Row key={c.code} c={c} />)}
        {isHr && (<><Text style={[s.h2, { marginTop: 14 }]}>{tr("All complaints (")}{all.length})</Text>
          {all.length === 0 && <Text style={s.note}>{tr("None.")}</Text>}{all.map(c => <Row key={c.code} c={c} />)}</>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 },
  h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 }, row: { flexDirection: 'row', gap: 10, alignItems: 'center' }, wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' }, name: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, alignItems: 'center', marginTop: 10 }, btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
});
