/** pt.612 / pt.613 / pt.614 — the planner's form: training date, start and end time, place, trainer, a short plan and the staff who attend.
 *  Sessions that truly overlap this one (same time AND the same trainer or place) are shown before he saves. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { DateInput } from '../DateInput';
import { StaffPicker, Staff } from './StaffPicker';
import { TimeRange } from './TimeRange';

export type Plan = { date: string; note: string; staff?: Staff[]; start?: string; end?: string; place?: string; trainer?: Staff | null; by_name?: string; at?: string };
type Clash = { ticket_id: string; title?: string; time: string; place?: string; trainer_name: string; why: string };
// pt.628 — `start`: the planner starts a training himself from the Training module (a title, and at least one member of staff)
interface Props { ticketId: string; plan?: Plan | null; invite?: Staff[]; start?: boolean; onSaved: (message?: string) => void; onCancel: () => void }

export function TrainingPlanForm({ ticketId, plan, invite, start: fresh, onSaved, onCancel }: Props) {
  const [title, setTitle] = useState('');
  const [day, setDay] = useState(plan?.date || '');
  const [start, setStart] = useState(plan?.start || '');
  const [end, setEnd] = useState(plan?.end || '');
  const [place, setPlace] = useState(plan?.place || '');
  const [trainer, setTrainer] = useState<Staff | null>(plan?.trainer || null);
  const [text, setText] = useState(plan?.note || '');
  const [staff, setStaff] = useState<Staff[]>(plan?.staff || invite || []);
  const [places, setPlaces] = useState<string[]>([]);
  const [seen, setSeen] = useState<{ clashes: Clash[]; others: number } | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get('/tickets/training/places').then((r) => setPlaces(r.data.places || [])).catch(() => {}); }, []);
  useEffect(() => {
    if (!day) return;
    let live = true;
    const t = setTimeout(() => api.get('/tickets/training/clashes', { params: { ticket_id: ticketId, date: day, start, end, place: place.trim(), trainer: trainer?.employee_id || '' } })
      .then((r) => live && setSeen(r.data)).catch(() => live && setSeen(null)), 350);
    return () => { live = false; clearTimeout(t); };
  }, [ticketId, day, start, end, place, trainer]);
  const found = day ? seen : null;
  const typed = place.trim().toLowerCase();
  const offer = places.filter((p) => p.toLowerCase() !== typed && p.toLowerCase().includes(typed)).slice(0, 6);

  const save = async () => {
    if (fresh && title.trim().length < 3) return setErr('Give the training a title');
    if (!day) return setErr('Enter the training date as DD/MM/YYYY');
    if (!start || !end) return setErr('Pick the start and the end time');
    if (end <= start) return setErr('The training has to end after it starts');
    if (place.trim().length < 2) return setErr('Enter the place of the training');
    if (text.trim().length < 5) return setErr('Write a short plan — what the training covers and for whom');
    if (fresh && !staff.length) return setErr('Add the staff who attend — at least one person');
    setBusy(true); setErr('');
    try {
      const body = { date: day, start, end, place: place.trim(), trainer: trainer?.employee_id || '', plan: text.trim(), staff: staff.map((p) => p.employee_id) };
      const r = fresh ? await api.post('/tickets/training/own/start', { ...body, title: title.trim() }) : await api.post(`/tickets/${ticketId}/training/plan`, body);
      onSaved(r.data?.message);
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the plan'); } finally { setBusy(false); }
  };

  return (
    <View style={s.form} testID="training-plan-form">
      {fresh && (
        <>
          <Text style={s.label}>Training title</Text>
          <TextInput value={title} onChangeText={setTitle} maxLength={120} style={s.input} placeholder="e.g. Diamond grading basics" placeholderTextColor="#94A3B8" testID="training-start-title" />
        </>
      )}
      <Text style={s.label}>Training date</Text>
      <DateInput value={day} onChangeISO={setDay} style={s.input} placeholderTextColor="#94A3B8" testID="training-plan-date-input" />
      <Text style={s.label}>Time</Text>
      <TimeRange start={start} end={end} onStart={setStart} onEnd={setEnd} testID="training-plan-time" />
      <Text style={s.label}>Place</Text>
      <TextInput value={place} onChangeText={setPlace} maxLength={80} style={s.input} placeholder="Store or room — e.g. AL QUOZ, HO training room" placeholderTextColor="#94A3B8" testID="training-plan-place" />
      {offer.length > 0 && (
        <View style={s.chips}>
          {offer.map((p, i) => <TouchableOpacity key={p} style={s.chip} onPress={() => setPlace(p)} testID={`training-plan-place-opt-${i}`}><Text style={s.chipTxt}>{p}</Text></TouchableOpacity>)}
        </View>
      )}
      <Text style={s.label}>Trainer</Text>
      {!trainer && <Text style={[s.hint, { marginTop: 0, marginBottom: 4 }]}>You hold the session yourself — or pick another trainer:</Text>}
      <StaffPicker value={trainer ? [trainer] : []} onChange={(v) => setTrainer(v[v.length - 1] || null)} placeholder="Another trainer — type a name or employee ID" testID="training-plan-trainer" />
      {!!found?.clashes.length && (
        <View style={s.clash} testID="training-plan-clash">
          <Ionicons name="warning-outline" size={16} color="#B45309" />
          <Text style={s.clashTxt}>Overlaps with {found.clashes.map((c) => `${c.title} (${c.time}${c.place ? ` at ${c.place}` : ''} · ${c.trainer_name}) — same ${c.why}`).join(' · ')}</Text>
        </View>
      )}
      {!!found && !found.clashes.length && found.others > 0 && (
        <Text style={s.hint} testID="training-plan-others">{found.others} other training{found.others > 1 ? 's' : ''} that day — no overlap with this time, trainer and place.</Text>
      )}
      <Text style={s.label}>Plan</Text>
      <TextInput value={text} onChangeText={setText} multiline maxLength={600} style={[s.input, s.text]} placeholder="What the training covers and for whom" placeholderTextColor="#94A3B8" testID="training-plan-text" />
      <Text style={s.label}>Staff to attend{staff.length ? ` (${staff.length})` : ''}</Text>
      <StaffPicker value={staff} onChange={(v) => { setStaff(v); setErr(''); }} testID="training-plan-staff" />
      <Text style={s.hint}>They get the plan now and a reminder the day before — in the app and by WhatsApp — and you tick who came after the training.</Text>
      {!!err && <Text style={s.err} testID="training-plan-error">{err}</Text>}
      <View style={s.row}>
        <TouchableOpacity style={[s.btn, s.ghost]} onPress={onCancel} testID="training-plan-cancel"><Text style={[s.btnTxt, { color: '#475569' }]}>Cancel</Text></TouchableOpacity>
        <TouchableOpacity style={[s.btn, { flex: 1 }, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="training-plan-save"><Text style={s.btnTxt}>{busy ? 'Saving…' : fresh ? 'Start and tell the staff' : 'Save and tell everyone'}</Text></TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  form: { marginTop: 6 },
  label: { fontSize: 11, fontWeight: '800', color: '#78350F', letterSpacing: 0.4, marginTop: 8, marginBottom: 4, textTransform: 'uppercase' },
  input: { borderWidth: 1, borderColor: '#E2E8F0', backgroundColor: '#fff', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B' },
  text: { minHeight: 76, textAlignVertical: 'top' },
  hint: { fontSize: 11.5, color: '#64748B', marginTop: 6, lineHeight: 16 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 },
  chip: { borderWidth: 1, borderColor: '#FCD34D', backgroundColor: '#fff', borderRadius: 999, paddingVertical: 5, paddingHorizontal: 10 },
  chipTxt: { fontSize: 12, fontWeight: '700', color: '#92400E' },
  clash: { flexDirection: 'row', gap: 6, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 10, padding: 8, marginTop: 8 },
  clashTxt: { flex: 1, fontSize: 12.5, fontWeight: '600', color: '#92400E', lineHeight: 17 },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
  row: { flexDirection: 'row', gap: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 16, marginTop: 10 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
