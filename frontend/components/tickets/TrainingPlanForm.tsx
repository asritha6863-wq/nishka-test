/** pt.612 / pt.613 — the planner's form: training date, a short plan and the staff who attend. Other trainings already planned for the
 *  chosen day are shown before he saves, so a clash is seen in time. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { DateInput } from '../DateInput';
import { StaffPicker, Staff } from './StaffPicker';

export type Plan = { date: string; note: string; staff?: Staff[]; by_name?: string; at?: string };
type CalItem = { ticket_id: string; title?: string; store?: string; requester?: string; state: string };
type CalDay = { date: string; items: CalItem[] };
interface Props { ticketId: string; plan?: Plan | null; onSaved: () => void; onCancel: () => void }

export function TrainingPlanForm({ ticketId, plan, onSaved, onCancel }: Props) {
  const [day, setDay] = useState(plan?.date || '');
  const [text, setText] = useState(plan?.note || '');
  const [staff, setStaff] = useState<Staff[]>(plan?.staff || []);
  const [days, setDays] = useState<CalDay[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get('/tickets/training/calendar').then((r) => setDays(r.data.days || [])).catch(() => {}); }, []);
  const others = (days.find((d) => d.date === day)?.items || []).filter((i) => i.ticket_id !== ticketId && i.state === 'planned');

  const save = async () => {
    if (!day) return setErr('Enter the training date as DD/MM/YYYY');
    if (text.trim().length < 5) return setErr('Write a short plan — what the training covers, where and for whom');
    setBusy(true); setErr('');
    try { await api.post(`/tickets/${ticketId}/training/plan`, { date: day, plan: text.trim(), staff: staff.map((p) => p.employee_id) }); onSaved(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the plan'); } finally { setBusy(false); }
  };

  return (
    <View style={s.form} testID="training-plan-form">
      <Text style={s.label}>Training date</Text>
      <DateInput value={day} onChangeISO={setDay} style={s.input} placeholderTextColor="#94A3B8" testID="training-plan-date-input" />
      {others.length > 0 && (
        <View style={s.clash} testID="training-plan-clash">
          <Ionicons name="warning-outline" size={16} color="#B45309" />
          <Text style={s.clashTxt}>
            {others.length === 1 ? 'Another training is' : `${others.length} other trainings are`} already planned for this day: {others.map((o) => `${o.title} (${o.store || o.requester})`).join(' · ')}
          </Text>
        </View>
      )}
      <Text style={s.label}>Plan</Text>
      <TextInput value={text} onChangeText={setText} multiline maxLength={600} style={[s.input, s.text]} placeholder="What the training covers, where, at what time" placeholderTextColor="#94A3B8" testID="training-plan-text" />
      <Text style={s.label}>Staff to attend{staff.length ? ` (${staff.length})` : ''}</Text>
      <StaffPicker value={staff} onChange={setStaff} testID="training-plan-staff" />
      <Text style={s.hint}>They get the plan now, a reminder the day before, and you tick who came after the training.</Text>
      {!!err && <Text style={s.err} testID="training-plan-error">{err}</Text>}
      <View style={s.row}>
        <TouchableOpacity style={[s.btn, s.ghost]} onPress={onCancel} testID="training-plan-cancel"><Text style={[s.btnTxt, { color: '#475569' }]}>Cancel</Text></TouchableOpacity>
        <TouchableOpacity style={[s.btn, { flex: 1 }, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="training-plan-save"><Text style={s.btnTxt}>{busy ? 'Saving…' : 'Save and tell everyone'}</Text></TouchableOpacity>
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
  clash: { flexDirection: 'row', gap: 6, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 10, padding: 8, marginTop: 6 },
  clashTxt: { flex: 1, fontSize: 12.5, fontWeight: '600', color: '#92400E', lineHeight: 17 },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
  row: { flexDirection: 'row', gap: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 16, marginTop: 10 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
