import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { exitsApi, hrApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const COL: Record<string, string> = { requested: '#F57C00', approved: '#1565C0', completed: '#2E7D32', rejected: '#C62828', withdrawn: '#78909C' };
const TYPES = ['resignation', 'termination', 'contract_end', 'internship_end', 'other'];
const plus = (n: number) => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);

/** An employee raises a resignation. HR raises the other types and follows every exit. */
export default function Exits() {
  const router = useRouter();
  const [isHr, setIsHr] = useState(false);
  const [rows, setRows] = useState<any[] | null>(null);
  const [f, setF] = useState({ type: 'resignation', last_day: plus(30), reason: '', employee_code: '' });
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); const a = await hrApi.me(); setIsHr(!!(a.is_admin || a.is_hr_manager)); setRows(await exitsApi.list()); } catch (e) { setErr(errText(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const send = async () => {
    setBusy(true); setErr('');
    try { const x = await exitsApi.raise({ ...f, employee_code: isHr ? f.employee_code.trim() || null : null }); setF({ ...f, reason: '', employee_code: '' }); router.push(`/hr/exits/${x.exit_id}` as any); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Exits")}</Text>
        <Text style={s.sub}>{tr("Resignation and clearance. Assets must be returned before an exit is completed.")}</Text>
        {!!err && <Text style={s.err} testID="ex-error">{err}</Text>}
        {!rows && !err && <ActivityIndicator color={ROSE} />}
        <Card style={{ marginBottom: 14 }}>
          <Text style={s.h2}>{isHr ? 'Raise an exit' : 'Resign'}</Text>
          {isHr && <View style={s.wrap}>{TYPES.map(k => (<TouchableOpacity key={k} style={[s.chip, f.type === k && s.chipOn]} onPress={() => setF({ ...f, type: k })}><Text style={[s.chipTxt, f.type === k && { color: '#fff' }]}>{k.replace('_', ' ')}</Text></TouchableOpacity>))}</View>}
          {isHr && <TextInput style={[s.in, { marginBottom: 8 }]} placeholder={tr("Employee code, e.g. EMP-0001 (empty = yourself)")} autoCapitalize="characters" value={f.employee_code} onChangeText={t => setF({ ...f, employee_code: t })} testID="ex-code" />}
          <TextInput style={s.in} placeholder={tr("Last working day (YYYY-MM-DD)")} value={f.last_day} onChangeText={t => setF({ ...f, last_day: t })} testID="ex-day" />
          <TextInput style={[s.in, { marginTop: 8, height: 80, textAlignVertical: 'top' }]} multiline placeholder={tr("Reason")} value={f.reason} onChangeText={t => setF({ ...f, reason: t })} testID="ex-reason" />
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID="ex-send"><Text style={s.btnTxt}>{isHr ? 'Raise' : 'Submit resignation'}</Text></TouchableOpacity>
        </Card>
        {rows && rows.length === 0 && <Text style={s.note}>{tr("No exits.")}</Text>}
        {(rows || []).map(x => (
          <TouchableOpacity key={x.exit_id} onPress={() => router.push(`/hr/exits/${x.exit_id}` as any)} testID={`ex-row-${x.exit_id}`}>
            <Card style={{ marginBottom: 10 }}><View style={s.row}><View style={{ flex: 1 }}><Text style={s.name}>{x.name} <Text style={s.note}>({x.employee_code})</Text></Text>
              <Text style={s.note}>{x.exit_id} · {x.type.replace('_', ' ')} · last day {x.last_day}</Text></View>
              <Text style={[s.pill, { color: COL[x.status], backgroundColor: COL[x.status] + '22' }]}>{x.status}</Text></View></Card></TouchableOpacity>))}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 },
  row: { flexDirection: 'row', gap: 10, alignItems: 'center' }, wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' },
  name: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, alignItems: 'center', marginTop: 10 }, btnTxt: { color: '#fff', fontWeight: '800' },
  err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
});
