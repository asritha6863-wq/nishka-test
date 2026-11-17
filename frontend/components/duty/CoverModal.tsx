import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { showAlert } from '../../utils/dialog';
import Colors from '../../constants/Colors';
import { Shift, codeStyle } from './CodePicker';
import { REASON_COLORS } from './ReasonTypeModal';

// pt.535 — emergency on an approved week: who is absent, why, and how the cover is found
type Staff = { employee_id: string; name: string };
type Cand = { employee_id: string; name: string; code: string; weekly_off_day?: boolean };
const REASONS = [{ type: 'medical', label: 'Medical' }, { type: 'family_emergency', label: 'Family emergency' }, { type: 'approved_leave', label: 'Approved leave' }];
const MODES = [
  { mode: 'volunteers', label: 'I pick from volunteers', sub: 'Free colleagues say "I can cover", you choose one' },
  { mode: 'first', label: 'First to accept gets it', sub: 'The shift goes to whoever accepts first' },
  { mode: 'pick', label: 'Ask one colleague', sub: 'You name the colleague, they accept' },
];

export function CoverModal({ visible, day, dayLabel, staff, entries, shifts, employeeId, onClose, onDone }: { visible: boolean; day: string; dayLabel: string; staff: Staff[]; entries: Record<string, Record<string, string>>; shifts: Shift[]; employeeId: string; onClose: () => void; onDone: () => void }) {
  const [absent, setAbsent] = useState('');
  const [reason, setReason] = useState('');
  const [mode, setMode] = useState('volunteers');
  const [coverId, setCoverId] = useState('');
  const [note, setNote] = useState('');
  const [cands, setCands] = useState<Cand[] | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (visible) { setAbsent(''); setReason(''); setMode('volunteers'); setCoverId(''); setNote(''); setCands(null); } }, [visible, day]);
  useEffect(() => {
    if (!absent) return;
    setCands(null); setCoverId('');
    api.get('/duty-roster/covers/candidates', { params: { employee_id: employeeId, absent_id: absent, date: day } })
      .then((r) => setCands(r.data.candidates || [])).catch((e) => { setCands([]); showAlert('Cover', e?.response?.data?.detail || 'Could not load colleagues'); });
  }, [absent, day, employeeId]);
  const onDuty = staff.filter((s) => { const c = (entries[s.employee_id] || {})[day]; return !!c && c !== 'OFF'; });
  const ready = !!absent && !!reason && (mode !== 'pick' || !!coverId) && !!cands?.length;
  const send = async () => {
    setBusy(true);
    try {
      await api.post('/duty-roster/covers', { employee_id: employeeId, absent_id: absent, date: day, reason_type: reason, note: note.trim(), mode, cover_id: mode === 'pick' ? coverId : null });
      showAlert('Cover requested', mode === 'pick' ? 'The colleague was asked — the roster updates when they accept.' : `${cands?.length} free colleague(s) were asked on WhatsApp and in the app.`);
      onDone();
    } catch (e: any) { showAlert('Not sent', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  const Chip = ({ on, label, onPress, testID, colors }: { on: boolean; label: string; onPress: () => void; testID: string; colors?: [string, string] }) => (
    <TouchableOpacity onPress={onPress} style={[styles.chip, colors ? { backgroundColor: on ? colors[1] : colors[0] } : on && styles.chipOn]} testID={testID}><Text style={[styles.chipText, colors && { color: on ? '#fff' : colors[1] }, !colors && on && { color: '#fff' }]}>{label}</Text></TouchableOpacity>
  );
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}><View style={styles.sheet} testID="cover-modal">
        <View style={styles.head}><View style={{ flex: 1 }}><Text style={styles.title}>Emergency cover · {dayLabel}</Text><Text style={styles.sub}>The absence applies at once; the roster updates when someone covers.</Text></View><TouchableOpacity onPress={onClose} testID="cover-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity></View>
        <ScrollView contentContainerStyle={{ paddingBottom: 12 }}>
          <Text style={styles.label}>Who cannot come?</Text>
          <View style={styles.chips}>{onDuty.length ? onDuty.map((s) => <Chip key={s.employee_id} on={absent === s.employee_id} label={`${s.name.split(' ')[0]} · ${codeStyle((entries[s.employee_id] || {})[day], shifts).label}`} onPress={() => setAbsent(s.employee_id)} testID={`cover-absent-${s.employee_id}`} />) : <Text style={styles.sub}>Nobody is on duty this day.</Text>}</View>
          <Text style={styles.label}>Reason type</Text>
          <View style={styles.chips}>{REASONS.map((x) => <Chip key={x.type} on={reason === x.type} label={x.label} colors={REASON_COLORS[x.type]} onPress={() => setReason(x.type)} testID={`cover-reason-${x.type}`} />)}</View>
          {reason === 'medical' && <Text style={styles.hint} testID="cover-sick-hint">A sick-note photo is asked for — due within 48 h, otherwise the day is unpaid.</Text>}
          <Text style={styles.label}>How to find cover</Text>
          {MODES.map((m) => (
            <TouchableOpacity key={m.mode} onPress={() => setMode(m.mode)} style={[styles.mode, mode === m.mode && styles.modeOn]} testID={`cover-mode-${m.mode}`}>
              <Ionicons name={mode === m.mode ? 'radio-button-on' : 'radio-button-off'} size={18} color={Colors.primary} />
              <View style={{ flex: 1 }}><Text style={styles.modeLabel}>{m.label}</Text><Text style={styles.sub}>{m.sub}</Text></View>
            </TouchableOpacity>
          ))}
          {!!absent && (cands === null ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 10 }} /> : (
            <View testID="cover-candidates">
              <Text style={styles.label}>{cands.length ? `Free that day · ${cands.length}` : 'Nobody is free that day — use a shift swap instead'}</Text>
              {mode === 'pick' ? <View style={styles.chips}>{cands.map((c) => <Chip key={c.employee_id} on={coverId === c.employee_id} label={`${c.name}${c.code === 'OFF' ? ' · off' : ''}`} onPress={() => setCoverId(c.employee_id)} testID={`cover-cand-${c.employee_id}`} />)}</View>
                : <Text style={styles.sub}>{cands.map((c) => c.name.split(' ')[0]).join(', ')}</Text>}
            </View>
          ))}
          <TextInput value={note} onChangeText={setNote} placeholder="Note (optional)" style={styles.input} testID="cover-note" />
        </ScrollView>
        <TouchableOpacity disabled={!ready || busy} onPress={send} style={[styles.send, (!ready || busy) && { opacity: 0.5 }]} testID="cover-send"><Text style={styles.sendText}>{busy ? 'Sending…' : mode === 'pick' ? 'Ask this colleague' : 'Ask free colleagues'}</Text></TouchableOpacity>
      </View></View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, maxHeight: '90%' },
  head: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, marginBottom: 6 },
  title: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2, lineHeight: 16 },
  label: { fontSize: 11, fontWeight: '800', color: '#64748B', letterSpacing: 0.5, marginTop: 14, marginBottom: 6, textTransform: 'uppercase' },
  hint: { fontSize: 11.5, color: '#B91C1C', fontWeight: '700', marginTop: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: '#F1F5F9' },
  chipOn: { backgroundColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: '#334155' },
  mode: { flexDirection: 'row', gap: 10, alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 12, padding: 10, marginBottom: 6 },
  modeOn: { borderColor: Colors.primary, backgroundColor: '#F5F3FF' },
  modeLabel: { fontSize: 13, fontWeight: '800', color: '#1E293B' },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 14 },
  send: { backgroundColor: '#B45309', borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 6 },
  sendText: { color: '#fff', fontWeight: '800', fontSize: 14 },
});
