// pt.623 — one tap on a name in Target Reminder: type the person's GP target for the month and save (the Sales target is left as it is).
import React, { useEffect, useState } from 'react';
import { Modal, View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator } from 'react-native';
import { api } from '../../services/api';
import { GapPerson } from './MissingTargetList';
import { Receipt, receiptFromSave } from './TargetSaveReceipt';

type Props = { person: GapPerson | null; monthLabel: string; year: number; month: number; assignedBy: string; onClose: () => void; onDone: (r: Receipt) => void };

export const SetGpTargetBox: React.FC<Props> = ({ person, monthLabel, year, month, assignedBy, onClose, onDone }) => {
  const [raw, setRaw] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => { setRaw(''); setErr(''); }, [person?.employee_id]);
  if (!person) return null;

  const save = async () => {
    const amount = parseFloat(raw.replace(/,/g, ''));
    if (!(amount > 0)) { setErr('Type an amount above 0.'); return; }
    setBusy(true); setErr('');
    try {
      const res = await api.post(`/sales-dashboard/targets/employee/bulk?assigned_by=${encodeURIComponent(assignedBy)}`,
        [{ employee_name: person.sales_person, branch: person.branch, month, year, gp_target_amount: amount }], { timeout: 120000 });
      onDone(receiptFromSave(res.data, monthLabel));
    } catch (e: any) {
      onDone({ kind: 'error', title: 'Not saved', sub: 'Nothing was changed.', notes: [String(e?.response?.data?.detail || e?.message || 'Save failed')] });
    } finally { setBusy(false); }
  };

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <View style={s.backdrop}>
        <View style={s.card} testID="mt-set-box">
          <Text style={s.title} testID="mt-set-title">GP target — {person.name}</Text>
          <Text style={s.sub}>{person.branch} · {monthLabel} · the Sales target stays as it is</Text>
          <TextInput style={s.input} value={raw} onChangeText={(t) => { setRaw(t.replace(/[^0-9.,]/g, '')); setErr(''); }} keyboardType="numeric" placeholder="AED" placeholderTextColor="#9CA3AF"
            autoFocus onSubmitEditing={save} testID="mt-amount" />
          {err ? <Text style={s.err} testID="mt-error">{err}</Text> : null}
          <View style={s.btns}>
            <TouchableOpacity style={s.ghost} onPress={onClose} disabled={busy} testID="mt-cancel"><Text style={s.ghostText}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={s.save} onPress={save} disabled={busy} testID="mt-save">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.saveText}>Save target</Text>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(17,24,39,0.45)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  card: { width: '100%', maxWidth: 420, backgroundColor: '#fff', borderRadius: 16, padding: 18 },
  title: { fontSize: 16, fontWeight: '800', color: '#111827' },
  sub: { fontSize: 12, color: '#6B7280', marginTop: 3 },
  input: { borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 11, marginTop: 14, fontSize: 18, fontWeight: '700', color: '#111827' },
  err: { color: '#B91C1C', fontSize: 12, fontWeight: '600', marginTop: 6 },
  btns: { flexDirection: 'row', gap: 10, marginTop: 16 },
  ghost: { flex: 1, borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 999, paddingVertical: 11, alignItems: 'center' },
  ghostText: { color: '#374151', fontWeight: '700', fontSize: 14 },
  save: { flex: 1, backgroundColor: '#9F1239', borderRadius: 999, paddingVertical: 11, alignItems: 'center' },
  saveText: { color: '#fff', fontWeight: '800', fontSize: 14 },
});

export default SetGpTargetBox;
