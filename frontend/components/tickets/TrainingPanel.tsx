/** pt.612 — Training tickets: the handler escalates to the Learning & Development planner (he takes the ticket over, or she keeps it and he
 *  adds the plan); the planner records the training date + a short plan; everyone in the loop sees it here.
 *  pt.613 — the staff who attend, the attendance record that finishes the ticket, and a link to the training calendar.
 *  pt.614 — time, place and trainer of the session · feedback from the staff who attended · rebooking the staff who missed. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput, ScrollView } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { showAlert as notify, confirmDialog } from '../../utils/dialog';
import Colors from '../../constants/Colors';
import { Staff } from './StaffPicker';
import { TrainingPlanForm, Plan } from './TrainingPlanForm';
import { TrainingAttendance } from './TrainingAttendance';
import { TrainingFeedback, Feedback } from './TrainingFeedback';
import { TrainingRebook } from './TrainingRebook';
import { time12 } from './TimeRange';

type Mode = 'hand_over' | 'keep';
type Person = { employee_id: string; name: string; department?: string; role?: string };
type Attendance = { attended: Staff[]; absent: Staff[]; invited?: number; by_name?: string; at?: string };
type Rebooked = { employee_id: string; name: string; to?: string | null };
export type Training = { planner_id: string; planner_name: string; planner_department?: string; mode: Mode; note?: string; escalated_by_name?: string; loop?: Person[]; plan?: Plan | null;
  attendance?: Attendance | null; rebooked?: Rebooked[]; rebook_staff?: Staff[]; follow_up_of?: string };
export type TrainingState = { planner?: Person | null; can_escalate: boolean; can_hand_over: boolean; can_plan: boolean; can_attend?: boolean; can_calendar?: boolean; can_rebook?: boolean; feedback?: Feedback | null };
interface Props { ticketId: string; handlerName?: string; training?: Training | null; state?: TrainingState | null; onChanged: () => void }

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const short = (n?: string) => (n || '').split(' ').slice(0, 2).join(' ');
const first = (n?: string) => { const f = (n || '').split(' ')[0]; return f.charAt(0) + f.slice(1).toLowerCase(); };
const list = (rows: Staff[]) => rows.map((p) => `${short(p.name)} #${p.employee_id}`).join(' · ');
export const trainingDay = (iso: string) => { const [y, m, d] = iso.split('-'); return `${DAYS[new Date(`${iso}T12:00:00Z`).getUTCDay()]} ${d}/${m}/${y}`; };
const when = (s?: string) => { const d = s ? new Date(s) : null; return d && !isNaN(d.getTime()) ? d.toLocaleString('en-GB', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' }) : ''; };

export function TrainingPanel({ ticketId, handlerName, training: tr, state: st, onChanged }: Props) {
  const router = useRouter();
  const [ask, setAsk] = useState(false);
  const [mode, setMode] = useState<Mode>('hand_over');
  const [note, setNote] = useState('');
  const [form, setForm] = useState<'' | 'plan' | 'attendance'>('');
  const [busy, setBusy] = useState(false);
  if (!tr && !st?.can_escalate) return null;
  const who = tr ? { name: tr.planner_name, department: tr.planner_department } : st?.planner;
  const name = first(who?.name);
  const openAsk = () => { setMode(st?.can_hand_over ? 'hand_over' : 'keep'); setNote(''); setAsk(true); };
  const done = () => { setForm(''); onChanged(); };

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
  const Radio = ({ m, label, sub, disabled }: { m: Mode; label: string; sub: string; disabled?: boolean }) => (
    <TouchableOpacity disabled={disabled} onPress={() => setMode(m)} style={[s.mode, mode === m && s.modeOn, disabled && { opacity: 0.45 }]} testID={`training-mode-${m}`}>
      <Ionicons name={mode === m ? 'radio-button-on' : 'radio-button-off'} size={18} color={Colors.primary} />
      <View style={{ flex: 1 }}><Text style={s.modeLabel}>{label}</Text><Text style={s.sub}>{sub}</Text></View>
    </TouchableOpacity>
  );
  const att = tr?.attendance;
  const staff = tr?.plan?.staff || [];
  const pl = tr?.plan;
  const slot = pl ? [pl.start && pl.end ? `${time12(pl.start)} – ${time12(pl.end)}` : '', pl.place, pl.trainer ? `Trainer: ${short(pl.trainer.name)}` : ''].filter(Boolean).join(' · ') : '';
  const toRebook = (att?.absent || []).filter((a) => !(tr?.rebooked || []).some((r) => r.employee_id === a.employee_id)).length;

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
          <View style={s.head}>
            <Ionicons name="school" size={16} color="#92400E" /><Text style={s.title}>Training plan</Text>
            {st?.can_calendar && (
              <TouchableOpacity onPress={() => router.push('/tickets/training-calendar' as any)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="training-calendar-link">
                <Text style={s.link}>All trainings</Text>
              </TouchableOpacity>
            )}
          </View>
          <Text style={s.line} testID="training-with">
            With <Text style={s.bold}>{short(tr.planner_name)}</Text>{tr.planner_department ? ` (${tr.planner_department})` : ''} — {tr.mode === 'hand_over' ? `${name} handles the ticket` : `${short(handlerName) || 'the handler'} keeps the ticket`}
          </Text>
          {!!tr.note && <Text style={s.note} testID="training-escalate-said">“{tr.note}” — {short(tr.escalated_by_name)}</Text>}
          {tr.plan ? (
            <View style={s.plan} testID="training-plan">
              <Text style={s.date} testID="training-plan-date">{trainingDay(tr.plan.date)}</Text>
              {!!slot && <Text style={s.slot} testID="training-plan-when">{slot}</Text>}
              <Text style={s.planTxt} testID="training-plan-note">{tr.plan.note}</Text>
              {staff.length > 0 && !att && <Text style={s.staff} testID="training-staff">Staff to attend ({staff.length}): {list(staff)}</Text>}
              <Text style={s.sub}>Updated {when(tr.plan.at)} by {short(tr.plan.by_name)}</Text>
            </View>
          ) : <Text style={s.waiting} testID="training-plan-waiting">Waiting for {name} to add the training date and plan</Text>}
          {!tr.plan && !!tr.rebook_staff?.length && <Text style={s.staff} testID="training-follow-up-staff">For the staff who missed {tr.follow_up_of}: {list(tr.rebook_staff)}</Text>}
          {att && (
            <View style={s.att} testID="training-attendance">
              <Text style={s.attHead} testID="training-attended">Attended ({att.attended.length}{att.invited ? ` of ${att.invited} invited` : ''}): <Text style={s.attTxt}>{list(att.attended)}</Text></Text>
              {att.absent.length > 0 && <Text style={s.absent} testID="training-absent">Did not attend: <Text style={s.attTxt}>{list(att.absent)}</Text></Text>}
              {!!tr.rebooked?.length && <Text style={s.rebooked} testID="training-rebooked">Rebooked: {tr.rebooked.map((r) => `${short(r.name)} → ${r.to || '…'}`).join(' · ')}</Text>}
              <Text style={s.sub}>Marked {when(att.at)} by {short(att.by_name)}</Text>
            </View>
          )}
          {att && st?.can_rebook && toRebook > 0 && <TrainingRebook ticketId={ticketId} count={toRebook} onDone={onChanged} />}
          {att && !!st?.feedback && <TrainingFeedback ticketId={ticketId} feedback={st.feedback} onSaved={onChanged} />}
          {!!tr.loop?.length && <Text style={s.loop} testID="training-loop">In the loop: {tr.loop.map((p) => `${short(p.name)} (${p.role})`).join(' · ')}</Text>}
          {form === '' && (st?.can_plan || st?.can_attend) && (
            <View style={s.actions}>
              {st?.can_attend && (
                <TouchableOpacity style={[s.btn, { backgroundColor: '#047857' }]} onPress={() => setForm('attendance')} testID="training-attendance-open">
                  <Ionicons name="checkbox-outline" size={16} color="#fff" /><Text style={s.btnTxt}>Mark attendance</Text>
                </TouchableOpacity>
              )}
              {st?.can_plan && (
                <TouchableOpacity style={[s.btn, st?.can_attend && s.ghost]} onPress={() => setForm('plan')} testID="training-plan-open">
                  <Ionicons name="calendar-outline" size={16} color={st?.can_attend ? '#92400E' : '#fff'} />
                  <Text style={[s.btnTxt, st?.can_attend && { color: '#92400E' }]}>{tr.plan ? 'Change the plan' : 'Add the training date and plan'}</Text>
                </TouchableOpacity>
              )}
            </View>
          )}
          {form === 'plan' && st?.can_plan && <TrainingPlanForm ticketId={ticketId} plan={tr.plan} invite={tr.rebook_staff} onSaved={done} onCancel={() => setForm('')} />}
          {form === 'attendance' && st?.can_attend && <TrainingAttendance ticketId={ticketId} invited={staff} onSaved={done} onCancel={() => setForm('')} />}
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
  title: { flex: 1, fontSize: 12, fontWeight: '800', color: '#92400E', textTransform: 'uppercase', letterSpacing: 0.4 },
  link: { fontSize: 12.5, fontWeight: '800', color: Colors.primary },
  line: { fontSize: 13, color: '#451A03', lineHeight: 18 },
  bold: { fontWeight: '800' },
  note: { fontSize: 12.5, color: '#78350F', fontStyle: 'italic', marginTop: 4 },
  plan: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginTop: 8 },
  date: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  slot: { fontSize: 13, fontWeight: '700', color: '#92400E', marginTop: 2, lineHeight: 18 },
  rebooked: { fontSize: 12.5, fontWeight: '600', color: '#334155', lineHeight: 18, marginTop: 4 },
  planTxt: { fontSize: 13.5, color: '#334155', lineHeight: 19, marginTop: 3 },
  staff: { fontSize: 12.5, color: '#334155', lineHeight: 18, marginTop: 6 },
  att: { backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0', borderRadius: 10, padding: 10, marginTop: 8 },
  attHead: { fontSize: 12.5, fontWeight: '800', color: '#065F46', lineHeight: 18 },
  absent: { fontSize: 12.5, fontWeight: '800', color: '#B45309', lineHeight: 18, marginTop: 4 },
  attTxt: { fontWeight: '500', color: '#1E293B' },
  waiting: { fontSize: 12.5, fontWeight: '700', color: '#B45309', marginTop: 8 },
  loop: { fontSize: 11.5, color: '#78350F', lineHeight: 16, marginTop: 8 },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2, lineHeight: 16 },
  actions: { gap: 8, marginTop: 10 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 14 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FCD34D' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  input: { borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B' },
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
