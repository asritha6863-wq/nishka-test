/** pt.612 — Training tickets: the handler escalates to the Learning & Development planner (he takes the ticket over, or she keeps it and he
 *  adds the plan); the planner records the training date + a short plan; everyone in the loop sees it here. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { showAlert as notify, confirmDialog } from '../../utils/dialog';
import { DateInput } from '../DateInput';
import Colors from '../../constants/Colors';

type Mode = 'hand_over' | 'keep';
type Person = { employee_id: string; name: string; department?: string; role?: string };
type Plan = { date: string; note: string; by_name?: string; at?: string };
export type Training = { planner_id: string; planner_name: string; planner_department?: string; mode: Mode; note?: string; escalated_by_name?: string; loop?: Person[]; plan?: Plan | null };
export type TrainingState = { planner?: Person | null; can_escalate: boolean; can_hand_over: boolean; can_plan: boolean };
interface Props { ticketId: string; handlerName?: string; training?: Training | null; state?: TrainingState | null; onChanged: () => void }

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const short = (n?: string) => (n || '').split(' ').slice(0, 2).join(' ');
const first = (n?: string) => { const f = (n || '').split(' ')[0]; return f.charAt(0) + f.slice(1).toLowerCase(); };
export const trainingDay = (iso: string) => { const [y, m, d] = iso.split('-'); return `${DAYS[new Date(`${iso}T12:00:00Z`).getUTCDay()]} ${d}/${m}/${y}`; };
const when = (s?: string) => { const d = s ? new Date(s) : null; return d && !isNaN(d.getTime()) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }) : ''; };

export function TrainingPanel({ ticketId, handlerName, training: tr, state: st, onChanged }: Props) {
  const [ask, setAsk] = useState(false);
  const [mode, setMode] = useState<Mode>('hand_over');
  const [note, setNote] = useState('');
  const [edit, setEdit] = useState(false);
  const [day, setDay] = useState('');
  const [plan, setPlan] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const openAsk = () => { setMode(st?.can_hand_over ? 'hand_over' : 'keep'); setNote(''); setAsk(true); };
  if (!tr && !st?.can_escalate) return null;
  const who = tr ? { name: tr.planner_name, department: tr.planner_department } : st?.planner;
  const name = first(who?.name);

  const escalate = async (m: Mode, text: string) => {
    setBusy(true);
    try {
      await api.post(`/tickets/${ticketId}/training/escalate`, { mode: m, note: text.trim() });
      setAsk(false);
      notify('Escalated', m === 'hand_over' ? `${short(who?.name)} has the ticket now — you stay in the loop.` : `${short(who?.name)} was asked for the training date and plan — you keep the ticket.`);
      onChanged();
    } catch (e: any) { notify('Not done', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  const handOverLater = async () => {
    if (await confirmDialog(`Hand the ticket over to ${name}?`, `${short(who?.name)} becomes the handler and finishes the ticket. You stay in the loop.`, 'Hand over')) escalate('hand_over', '');
  };
  const openPlan = () => { setDay(tr?.plan?.date || ''); setPlan(tr?.plan?.note || ''); setErr(''); setEdit(true); };
  const savePlan = async () => {
    if (!day) return setErr('Enter the training date as DD/MM/YYYY');
    if (plan.trim().length < 5) return setErr('Write a short plan — what the training covers, where and for whom');
    setBusy(true); setErr('');
    try { await api.post(`/tickets/${ticketId}/training/plan`, { date: day, plan: plan.trim() }); setEdit(false); onChanged(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the plan'); } finally { setBusy(false); }
  };
  const Radio = ({ m, label, sub, disabled }: { m: Mode; label: string; sub: string; disabled?: boolean }) => (
    <TouchableOpacity disabled={disabled} onPress={() => setMode(m)} style={[s.mode, mode === m && s.modeOn, disabled && { opacity: 0.45 }]} testID={`training-mode-${m}`}>
      <Ionicons name={mode === m ? 'radio-button-on' : 'radio-button-off'} size={18} color={Colors.primary} />
      <View style={{ flex: 1 }}><Text style={s.modeLabel}>{label}</Text><Text style={s.sub}>{sub}</Text></View>
    </TouchableOpacity>
  );

  return (
    <>
      {!tr ? (
        <TouchableOpacity style={s.open} onPress={openAsk} testID="training-escalate-open">
          <Ionicons name="school-outline" size={18} color="#92400E" />
          <Text style={s.openTxt}>Escalate to {name} — training</Text>
          <Ionicons name="chevron-forward" size={16} color="#92400E" />
        </TouchableOpacity>
      ) : (
        <View style={s.card} testID="training-card">
          <View style={s.head}><Ionicons name="school" size={16} color="#92400E" /><Text style={s.title}>Training plan</Text></View>
          <Text style={s.line} testID="training-with">
            With <Text style={s.bold}>{short(tr.planner_name)}</Text>{tr.planner_department ? ` (${tr.planner_department})` : ''} — {tr.mode === 'hand_over' ? `${name} handles the ticket` : `${short(handlerName) || 'the handler'} keeps the ticket`}
          </Text>
          {!!tr.note && <Text style={s.note} testID="training-escalate-said">“{tr.note}” — {short(tr.escalated_by_name)}</Text>}
          {tr.plan ? (
            <View style={s.plan} testID="training-plan">
              <Text style={s.date} testID="training-plan-date">{trainingDay(tr.plan.date)}</Text>
              <Text style={s.planTxt} testID="training-plan-note">{tr.plan.note}</Text>
              <Text style={s.sub}>Updated {when(tr.plan.at)} by {short(tr.plan.by_name)}</Text>
            </View>
          ) : <Text style={s.waiting} testID="training-plan-waiting">Waiting for {name} to add the training date and plan</Text>}
          {!!tr.loop?.length && <Text style={s.loop} testID="training-loop">In the loop: {tr.loop.map((p) => `${short(p.name)} (${p.role})`).join(' · ')}</Text>}
          {st?.can_plan && !edit && (
            <TouchableOpacity style={s.btn} onPress={openPlan} testID="training-plan-open">
              <Ionicons name="calendar-outline" size={16} color="#fff" /><Text style={s.btnTxt}>{tr.plan ? 'Change the plan' : 'Add the training date and plan'}</Text>
            </TouchableOpacity>
          )}
          {st?.can_plan && edit && (
            <View style={s.form} testID="training-plan-form">
              <Text style={s.label}>Training date</Text>
              <DateInput value={day} onChangeISO={setDay} style={s.input} placeholderTextColor="#94A3B8" testID="training-plan-date-input" />
              <Text style={s.label}>Plan</Text>
              <TextInput value={plan} onChangeText={setPlan} multiline maxLength={600} style={[s.input, s.text]} placeholder="What the training covers, where, who should attend" placeholderTextColor="#94A3B8" testID="training-plan-text" />
              {!!err && <Text style={s.err} testID="training-plan-error">{err}</Text>}
              <View style={s.row}>
                <TouchableOpacity style={[s.btn, s.ghost, { flex: 0 }]} onPress={() => setEdit(false)} testID="training-plan-cancel"><Text style={[s.btnTxt, { color: '#475569' }]}>Cancel</Text></TouchableOpacity>
                <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={savePlan} testID="training-plan-save"><Text style={s.btnTxt}>{busy ? 'Saving…' : 'Save and tell everyone'}</Text></TouchableOpacity>
              </View>
            </View>
          )}
          {st?.can_hand_over && tr.mode === 'keep' && (
            <TouchableOpacity disabled={busy} onPress={handOverLater} style={s.later} testID="training-handover-later">
              <Ionicons name="swap-horizontal" size={15} color={Colors.primary} /><Text style={s.laterTxt}>Hand the ticket over to {name}</Text>
            </TouchableOpacity>
          )}
        </View>
      )}
      <Modal visible={ask} transparent animationType="slide" onRequestClose={() => setAsk(false)}>
        <View style={s.backdrop}><View style={s.sheet} testID="training-escalate-modal">
          <View style={s.sheetHead}>
            <Text style={s.sheetTitle}>Escalate to {short(who?.name)} — training</Text>
            <TouchableOpacity onPress={() => setAsk(false)} testID="training-escalate-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
          </View>
          <ScrollView contentContainerStyle={{ paddingBottom: 10 }} keyboardShouldPersistTaps="handled">
            {Radio({ m: 'hand_over', label: `${name} takes it over — you keep following`, sub: st?.can_hand_over ? `${name} becomes the handler, plans and finishes the ticket. You still see it and get every update.` : 'Not possible for this ticket', disabled: !st?.can_hand_over })}
            {Radio({ m: 'keep', label: `You keep the ticket — ${name} adds the plan`, sub: `${name} is asked for the training date and plan. You finish the ticket.` })}
            <TextInput value={note} onChangeText={setNote} maxLength={300} multiline style={[s.input, { marginTop: 10, minHeight: 56 }]} placeholder="What is needed? (optional) — e.g. product training for 3 new sales staff" placeholderTextColor="#94A3B8" testID="training-escalate-note" />
            <Text style={[s.sub, { marginTop: 8 }]}>The person who raised the ticket, their store head or manager and the second level are told now and at every update of the plan.</Text>
          </ScrollView>
          <TouchableOpacity disabled={busy} onPress={() => escalate(mode, note)} style={[s.send, busy && { opacity: 0.5 }]} testID="training-escalate-send">
            <Text style={s.sendTxt}>{busy ? 'Sending…' : `Escalate to ${name}`}</Text>
          </TouchableOpacity>
        </View></View>
      </Modal>
    </>
  );
}

const s = StyleSheet.create({
  open: { flexDirection: 'row', alignItems: 'center', gap: 8, borderWidth: 1, borderColor: '#FCD34D', backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, marginTop: 10 },
  openTxt: { flex: 1, fontSize: 13, fontWeight: '800', color: '#92400E' },
  card: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginTop: 10 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  title: { fontSize: 12, fontWeight: '800', color: '#92400E', textTransform: 'uppercase', letterSpacing: 0.4 },
  line: { fontSize: 13, color: '#451A03', lineHeight: 18 },
  bold: { fontWeight: '800' },
  note: { fontSize: 12.5, color: '#78350F', fontStyle: 'italic', marginTop: 4 },
  plan: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginTop: 8 },
  date: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  planTxt: { fontSize: 13.5, color: '#334155', lineHeight: 19, marginTop: 3 },
  waiting: { fontSize: 12.5, fontWeight: '700', color: '#B45309', marginTop: 8 },
  loop: { fontSize: 11.5, color: '#78350F', lineHeight: 16, marginTop: 8 },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2, lineHeight: 16 },
  btn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 14, marginTop: 10 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  form: { marginTop: 6 },
  row: { flexDirection: 'row', gap: 8 },
  label: { fontSize: 11, fontWeight: '800', color: '#78350F', letterSpacing: 0.4, marginTop: 8, marginBottom: 4, textTransform: 'uppercase' },
  input: { borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B' },
  text: { minHeight: 76, textAlignVertical: 'top' },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
  later: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 10 },
  laterTxt: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, maxHeight: '90%' },
  sheetHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10, gap: 8 },
  sheetTitle: { flex: 1, fontSize: 16, fontWeight: '800', color: '#1E293B' },
  mode: { flexDirection: 'row', gap: 10, alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 12, padding: 10, marginBottom: 6 },
  modeOn: { borderColor: Colors.primary, backgroundColor: '#F5F3FF' },
  modeLabel: { fontSize: 13, fontWeight: '800', color: '#1E293B' },
  send: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 8 },
  sendTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
});
