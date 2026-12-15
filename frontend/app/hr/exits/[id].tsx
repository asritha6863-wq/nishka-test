import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { exitsApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

export default function ExitDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [x, setX] = useState<any>(null);
  const [note, setNote] = useState(''); const [day, setDay] = useState('');
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); const r = await exitsApi.get(String(id)); setX(r); setDay(r.last_day); } catch (e) { setErr(errText(e)); } }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, after?: () => void) => { setBusy(true); setErr(''); try { setX(await fn()); after?.(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const Btn = ({ t, onPress, red, id: tid }: any) => (<TouchableOpacity style={[s.btn, red && { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={onPress} testID={tid}><Text style={s.btnTxt}>{t}</Text></TouchableOpacity>);
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        {!!err && <Text style={s.err} testID="ex-error">{err}</Text>}
        {!x && !err && <ActivityIndicator color={ROSE} />}
        {x && (<>
          <Text style={s.h1}>{x.name} <Text style={s.sub}>({x.employee_code})</Text></Text>
          <Text style={s.sub}>{x.exit_id} · {x.type.replace('_', ' ')} · {x.status} · last working day {x.last_day}{x.last_day !== x.requested_last_day ? ` (asked ${x.requested_last_day})` : ''}</Text>
          <Card style={{ marginBottom: 12 }}><Text style={s.txt}>{x.reason}</Text>{!!x.decision_note && <Text style={s.note}>{tr("HR note:")} {x.decision_note}</Text>}</Card>

          {x.status === 'requested' && x.is_hr && !x.is_self && (<Card style={{ marginBottom: 12 }}><Text style={s.h2}>{tr("Decision")}</Text>
            <TextInput style={s.in} value={day} onChangeText={setDay} placeholder={tr("Last working day")} testID="ex-last-day" />
            <TextInput style={[s.in, { marginTop: 8 }]} value={note} onChangeText={setNote} placeholder={tr("Note (required to reject, or to accept a short notice)")} testID="ex-note" />
            <View style={s.row}><Btn t={tr("Approve")} id="ex-approve" onPress={() => run(() => exitsApi.decide(x.exit_id, true, day, note), () => setNote(''))} />
              <Btn t={tr("Reject")} red id="ex-reject" onPress={() => run(() => exitsApi.decide(x.exit_id, false, undefined, note), () => setNote(''))} /></View></Card>)}

          <Card style={{ marginBottom: 12 }}><Text style={s.h2}>{tr("Clearance")}</Text>
            <View style={s.line}><Text style={[s.box, !x.assets_held.length && { color: '#2E7D32' }]}>{x.assets_held.length ? '☐' : '☑'}</Text>
              <View style={{ flex: 1 }}><Text style={s.txt}>{tr("Company assets returned")}</Text><Text style={s.note}>{x.assets_held.length ? `Still held: ${x.assets_held.map((a: any) => a.tag).join(', ')}` : 'Nothing held'}</Text></View></View>
            {Object.entries(x.clearance).map(([k, v]: any) => (
              <TouchableOpacity key={k} style={s.line} disabled={busy || !x.can_sign[k] || x.status !== 'approved'} testID={`ex-clear-${k}`} onPress={() => run(() => exitsApi.sign(x.exit_id, k, !v.done))}>
                <Text style={[s.box, v.done && { color: '#2E7D32' }]}>{v.done ? '☑' : '☐'}</Text>
                <View style={{ flex: 1 }}><Text style={s.txt}>{tr(v.label)}</Text><Text style={s.note}>{v.done ? `Signed by ${v.by_name}` : x.can_sign[k] && x.status === 'approved' ? 'Tap to sign' : 'Waiting'}</Text></View></TouchableOpacity>))}
          </Card>
          {x.status === 'approved' && x.is_hr && !x.is_self && <Btn t={tr("Complete the exit")} id="ex-complete" onPress={() => run(() => exitsApi.complete(x.exit_id))} />}
          {['requested', 'approved'].includes(x.status) && (x.is_self || x.is_hr) && <Btn t={tr("Withdraw")} red id="ex-withdraw" onPress={() => run(() => exitsApi.withdraw(x.exit_id))} />}
        </>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 22, fontWeight: '800', color: INK }, sub: { color: MUTED, fontSize: 13, fontWeight: '400', marginBottom: 12 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 },
  txt: { color: INK, fontSize: 14 }, note: { fontSize: 12, color: MUTED, marginTop: 2 }, row: { flexDirection: 'row', gap: 10, marginTop: 8 }, line: { flexDirection: 'row', gap: 10, paddingVertical: 8, alignItems: 'flex-start' }, box: { fontSize: 20, color: MUTED },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, paddingHorizontal: 18, alignItems: 'center', marginTop: 8 },
  btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
