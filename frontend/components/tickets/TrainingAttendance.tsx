/** pt.613 — after the training the planner ticks who came (and can add someone who was not on the list). Saving finishes the ticket. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';
import { StaffPicker, Staff } from './StaffPicker';

interface Props { ticketId: string; invited: Staff[]; onSaved: () => void; onCancel: () => void }

export function TrainingAttendance({ ticketId, invited, onSaved, onCancel }: Props) {
  const [people, setPeople] = useState<Staff[]>(invited);
  const [came, setCame] = useState<string[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const toggle = (id: string) => setCame((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));
  const add = (all: Staff[]) => {   // someone added here was there — ticked straight away
    const fresh = all.filter((p) => !people.some((x) => x.employee_id === p.employee_id)).map((p) => p.employee_id);
    setPeople(all); setCame((c) => [...c, ...fresh]);
  };
  const save = async () => {
    if (!came.length) return setErr('Tick at least one person — if the training did not take place, change the date instead');
    const missed = people.length - came.length;
    if (!(await confirmDialog('Save the attendance and finish the ticket?', `${came.length} attended${missed ? `, ${missed} did not` : ''}. The ticket goes to the requester to confirm.`, 'Save and finish'))) return;
    setBusy(true); setErr('');
    try { await api.post(`/tickets/${ticketId}/training/attendance`, { attended: came }); onSaved(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the attendance'); } finally { setBusy(false); }
  };

  return (
    <View style={s.form} testID="training-attendance-form">
      <View style={s.head}>
        <Text style={s.label}>Who attended? {came.length} of {people.length}</Text>
        {people.length > 1 && came.length < people.length && (
          <TouchableOpacity onPress={() => setCame(people.map((p) => p.employee_id))} testID="training-attendance-all"><Text style={s.all}>Tick all</Text></TouchableOpacity>
        )}
      </View>
      {people.map((p) => {
        const on = came.includes(p.employee_id);
        return (
          <TouchableOpacity key={p.employee_id} style={[s.person, on && s.personOn]} onPress={() => toggle(p.employee_id)} testID={`training-attend-${p.employee_id}`}>
            <Ionicons name={on ? 'checkbox' : 'square-outline'} size={20} color={on ? '#047857' : '#94A3B8'} />
            <Text style={s.name} numberOfLines={1}>{p.name} <Text style={s.id}>#{p.employee_id}</Text></Text>
          </TouchableOpacity>
        );
      })}
      {!people.length && <Text style={s.hint}>No staff were picked for this training — add the people who attended.</Text>}
      <View style={{ marginTop: 8 }}><StaffPicker value={people} onChange={add} chips={false} testID="training-attendance-staff" /></View>
      {!!err && <Text style={s.err} testID="training-attendance-error">{err}</Text>}
      <View style={s.row}>
        <TouchableOpacity style={[s.btn, s.ghost]} onPress={onCancel} testID="training-attendance-cancel"><Text style={[s.btnTxt, { color: '#475569' }]}>Cancel</Text></TouchableOpacity>
        <TouchableOpacity style={[s.btn, { flex: 1 }, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="training-attendance-save"><Text style={s.btnTxt}>{busy ? 'Saving…' : 'Save and finish the ticket'}</Text></TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  form: { marginTop: 10 },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 },
  label: { fontSize: 11, fontWeight: '800', color: '#78350F', letterSpacing: 0.4, textTransform: 'uppercase' },
  all: { fontSize: 12.5, fontWeight: '800', color: '#047857' },
  person: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, paddingVertical: 9, paddingHorizontal: 10, marginBottom: 5 },
  personOn: { borderColor: '#6EE7B7', backgroundColor: '#ECFDF5' },
  name: { flex: 1, fontSize: 13.5, fontWeight: '700', color: '#1E293B' },
  id: { fontWeight: '500', color: '#64748B' },
  hint: { fontSize: 12.5, color: '#64748B', lineHeight: 17 },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
  row: { flexDirection: 'row', gap: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', backgroundColor: '#047857', borderRadius: 999, paddingVertical: 10, paddingHorizontal: 16, marginTop: 10 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
