import React, { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { Card, INK, MUTED, ROSE } from './charts';
import { onboardingApi as api, errText } from '../../services/hrApi';
import { tr } from '../../i18n';

const OWNER: Record<string, string> = { hr: 'HR', employee: 'Employee', dept_head: 'Department Head' };
const IND: Record<string, string> = { pending: 'In progress', submitted: 'Waiting for HR', approved: 'Approved', returned: 'Returned by HR' };
const PROB: Record<string, string> = { running: 'Running', extended: 'Extended', confirmed: 'Confirmed', ended: 'Ended' };

/** One employee's onboarding file. The server decides who may do what; buttons are only shown when the server flags allow them. */
export function OnboardingFile({ rec, reload }: { rec: any; reload: (r?: any) => void }) {
  const code = rec.employee_code;
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [task, setTask] = useState(''); const [course, setCourse] = useState(''); const [pass, setPass] = useState('50');
  const [note, setNote] = useState(''); const [months, setMonths] = useState('1'); const [marks, setMarks] = useState<Record<string, string>>({});
  const run = async (fn: () => Promise<any>, after?: () => void) => {
    setBusy(true); setErr('');
    try { const r = await fn(); after?.(); reload(r); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const hr = rec.can_hr, ind = rec.induction, p = rec.probation;
  const editable = ind.status === 'pending' || ind.status === 'returned';
  const Btn = ({ t, onPress, red, id }: any) => (
    <TouchableOpacity style={[s.btn, red && { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={onPress} testID={id}><Text style={s.btnTxt}>{t}</Text></TouchableOpacity>);
  return (
    <View>
      <Text style={s.h1}>{rec.name} <Text style={s.sub}>({code})</Text></Text>
      <Text style={s.sub}>{rec.department} · joined {rec.joining_date} · {rec.status === 'completed' ? 'Onboarding complete' : 'Onboarding in progress'}</Text>
      {!!err && <Text style={s.err} testID="ob-error">{err}</Text>}

      <Card style={s.card}>
        <Text style={s.h2}>{tr("Checklist (")}{rec.checklist.filter((c: any) => c.done).length}/{rec.checklist.length})</Text>
        {rec.checklist.map((c: any) => (
          <TouchableOpacity key={c.id} style={s.line} disabled={busy || rec.status === 'completed'} testID={`ob-task-${c.id}`} onPress={() => run(() => api.tick(code, c.id, !c.done))}>
            <Text style={[s.box, c.done && { color: '#2E7D32' }]}>{c.done ? '☑' : '☐'}</Text>
            <View style={{ flex: 1 }}><Text style={[s.txt, c.done && { textDecorationLine: 'line-through', color: MUTED }]}>{c.title}</Text><Text style={s.note}>{OWNER[c.owner]}</Text></View>
          </TouchableOpacity>))}
        {hr && rec.status !== 'completed' && (
          <View style={s.row}><TextInput style={[s.in, { flex: 1 }]} placeholder={tr("New task (done by HR)")} value={task} onChangeText={setTask} testID="ob-new-task" />
            <Btn t={tr("Add")} id="ob-add-task" onPress={() => run(() => api.addTask(code, task, 'hr'), () => setTask(''))} /></View>)}
      </Card>

      <Card style={s.card}>
        <Text style={s.h2}>{tr("Induction ·")} {IND[ind.status]}</Text>
        {ind.status === 'returned' && !!ind.note && <Text style={s.err}>{tr("HR note:")} {ind.note}</Text>}
        {ind.items.map((i: any) => (
          <TouchableOpacity key={i.id} style={s.line} disabled={busy || !rec.can_verify || !editable} testID={`ob-topic-${i.id}`} onPress={() => run(() => api.verify(code, i.id, !i.verified))}>
            <Text style={[s.box, i.verified && { color: '#2E7D32' }]}>{i.verified ? '☑' : '☐'}</Text><Text style={[s.txt, { flex: 1 }]}>{i.title}</Text>
          </TouchableOpacity>))}
        {rec.can_verify && editable && <Btn t={tr("Submit to HR")} id="ob-submit" onPress={() => run(() => api.submit(code))} />}
        {!rec.can_verify && editable && <Text style={s.note}>{tr("The Department Head verifies each topic.")}</Text>}
        {hr && ind.status === 'submitted' && (
          <View style={{ marginTop: 8 }}>
            <TextInput style={s.in} placeholder={tr("Note (required to return)")} value={note} onChangeText={setNote} testID="ob-ind-note" />
            <View style={s.row}><Btn t={tr("Approve")} id="ob-ind-approve" onPress={() => run(() => api.decideInduction(code, true, note), () => setNote(''))} />
              <Btn t={tr("Return")} red id="ob-ind-return" onPress={() => run(() => api.decideInduction(code, false, note), () => setNote(''))} /></View></View>)}
      </Card>

      <Card style={s.card}>
        <Text style={s.h2}>{tr("Learning & development")}</Text>
        {rec.lnd.length === 0 && <Text style={s.note}>{tr("No courses assigned.")}</Text>}
        {rec.lnd.map((l: any) => (
          <View key={l.id} style={{ marginBottom: 8 }}>
            <Text style={s.txt}>{l.topic} <Text style={s.note}>(pass mark {l.pass_mark}{l.due_date ? `, due ${l.due_date}` : ''})</Text></Text>
            {l.marks != null ? <Text style={{ color: l.passed ? '#2E7D32' : '#C62828', fontWeight: '800' }}>{l.marks}/100 · {l.passed ? 'Passed' : 'Not passed'}</Text>
              : <Text style={s.note}>{tr("Marks not recorded yet.")}</Text>}
            {hr && (<View style={s.row}><TextInput style={[s.in, { width: 90 }]} keyboardType="numeric" placeholder={tr("Marks")} value={marks[l.id] || ''} onChangeText={t => setMarks({ ...marks, [l.id]: t })} testID={`ob-marks-${l.id}`} />
              <Btn t={l.marks != null ? 'Change marks' : 'Record marks'} id={`ob-marks-save-${l.id}`} onPress={() => run(() => api.marks(code, l.id, Number(marks[l.id])))} /></View>)}
          </View>))}
        {hr && (<View style={s.row}><TextInput style={[s.in, { flex: 1 }]} placeholder={tr("Refer to course")} value={course} onChangeText={setCourse} testID="ob-course" />
          <TextInput style={[s.in, { width: 70 }]} keyboardType="numeric" value={pass} onChangeText={setPass} testID="ob-pass" />
          <Btn t={tr("Refer")} id="ob-refer" onPress={() => run(() => api.refer(code, course, Number(pass)), () => setCourse(''))} /></View>)}
      </Card>

      {!!rec.assets?.length && (<Card style={s.card}>
        <Text style={s.h2}>{tr("Company assets")}</Text>
        {rec.assets.map((a: any) => <Text key={a.tag} style={s.txt}>{a.name} <Text style={s.note}>({a.tag}){a.acknowledged_at ? ' · received' : ' · not confirmed yet'}</Text></Text>)}
      </Card>)}

      <Card style={s.card}>
        <Text style={s.h2}>{tr("Probation")}</Text>
        {!p ? <Text style={s.note}>{tr("No probation for this category (only permanent and part-time staff serve one).")}</Text> : (<>
          <Text style={s.txt}>{PROB[p.status]} · {p.months} months · ends {p.end}</Text>
          {p.decisions.map((d: any, i: number) => <Text key={i} style={s.note}>{d.outcome} · {d.note}</Text>)}
          {hr && ['running', 'extended'].includes(p.status) && (<View style={{ marginTop: 8 }}>
            <TextInput style={s.in} placeholder={tr("Reason (required to extend or end)")} value={note} onChangeText={setNote} testID="ob-prob-note" />
            <View style={s.row}><TextInput style={[s.in, { width: 70 }]} keyboardType="numeric" value={months} onChangeText={setMonths} testID="ob-prob-months" />
              <Btn t={tr("Extend")} id="ob-prob-extend" onPress={() => run(() => api.probation(code, 'extend', Number(months), note), () => setNote(''))} /></View>
            <View style={s.row}><Btn t={tr("Confirm")} id="ob-prob-confirm" onPress={() => run(() => api.probation(code, 'confirm', undefined, note), () => setNote(''))} />
              <Btn t={tr("End probation")} red id="ob-prob-end" onPress={() => run(() => api.probation(code, 'end', undefined, note), () => setNote(''))} /></View></View>)}
        </>)}
      </Card>
    </View>
  );
}
const s = StyleSheet.create({
  h1: { fontSize: 24, fontWeight: '800', color: INK }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 }, sub: { color: MUTED, fontSize: 13, fontWeight: '400', marginBottom: 12 },
  card: { marginBottom: 12 }, line: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 7 }, box: { fontSize: 20, color: MUTED }, txt: { color: INK, fontSize: 14 },
  note: { fontSize: 12, color: MUTED, marginTop: 2 }, row: { flexDirection: 'row', gap: 10, marginTop: 8, alignItems: 'center' }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 16, alignItems: 'center', marginTop: 4 }, btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
