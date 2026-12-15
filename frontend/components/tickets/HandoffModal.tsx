import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, TouchableOpacity, TextInput, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { showAlert as notify } from '../../utils/dialog';
import Colors from '../../constants/Colors';

// pt.538 — loop in another department (the handler keeps the ticket) or hand it over (they become the owner)
// Transfer — a colleague of the SAME department becomes the handler (never for payment-mode corrections: fixed owner)
type Person = { employee_id: string; name: string; level: number; looped_in?: boolean; is_owner?: boolean };
type Dept = { category: string; name: string; people: Person[] };
type Colleague = { employee_id: string; name: string; designation?: string };
type Opts = { departments: Dept[]; can_loop_in: boolean; can_hand_over: boolean; hand_over_blocked: string; dept?: string; can_transfer?: boolean; transfer_blocked?: string; colleagues?: Colleague[] };
type ModeKey = 'transfer' | 'loop-in' | 'hand-over';
export type Looped = { employee_id: string; name: string; department: string; category?: string; by_name?: string; at?: string; note?: string; done_at?: string; done_note?: string };

export function HandoffModal({ visible, ticketId, onClose, onDone }: { visible: boolean; ticketId: string; onClose: () => void; onDone: () => void }) {
  const [opts, setOpts] = useState<Opts | null>(null);
  const [mode, setMode] = useState<ModeKey>('loop-in');
  const [pick, setPick] = useState<{ category: string; employee_id: string; name: string } | null>(null);
  const [note, setNote] = useState('');
  const [find, setFind] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!visible) return;
    setOpts(null); setPick(null); setNote(''); setFind(''); setMode('loop-in');
    api.get(`/tickets/${ticketId}/handoff-options`).then((r) => { setOpts(r.data); if (r.data?.can_transfer && (r.data.colleagues || []).length) setMode('transfer'); })
      .catch((e) => { notify('Not available', e?.response?.data?.detail || 'Could not load departments'); onClose(); });
  }, [visible, ticketId]);
  const send = async () => {
    if (!pick) return;
    setBusy(true);
    try {
      if (mode === 'transfer') await api.post(`/tickets/${ticketId}/transfer`, { to: pick.employee_id, note: note.trim() });
      else await api.post(`/tickets/${ticketId}/${mode}`, { target_id: pick.employee_id, category: pick.category, note: note.trim() });
      notify(mode === 'transfer' ? 'Transferred' : mode === 'loop-in' ? 'Looped in' : 'Handed over',
        mode === 'transfer' ? `${pick.name} now handles the ticket and has been told.` : mode === 'loop-in' ? `${pick.name} was asked to help — you still handle the ticket.` : `The ticket is now with ${pick.name}.`);
      onDone();
    } catch (e: any) { notify('Not done', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  const Mode = ({ m, label, sub, disabled }: { m: ModeKey; label: string; sub: string; disabled?: boolean }) => (
    <TouchableOpacity key={m} disabled={disabled} onPress={() => { setMode(m); setPick(null); }} style={[styles.mode, mode === m && styles.modeOn, disabled && { opacity: 0.45 }]} testID={`handoff-mode-${m}`}>
      <Ionicons name={mode === m ? 'radio-button-on' : 'radio-button-off'} size={18} color={Colors.primary} />
      <View style={{ flex: 1 }}><Text style={styles.modeLabel}>{label}</Text><Text style={styles.sub}>{sub}</Text></View>
    </TouchableOpacity>
  );
  const dept = opts?.dept || 'the department';
  const colleagues = (opts?.colleagues || []).filter((c) => !find.trim() || `${c.name} ${c.employee_id} ${c.designation || ''}`.toLowerCase().includes(find.trim().toLowerCase()));
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}><View style={styles.sheet} testID="handoff-modal">
        <View style={styles.head}><Text style={styles.title}>Transfer or involve others</Text><TouchableOpacity onPress={onClose} testID="handoff-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity></View>
        {!opts ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 30 }} /> : (
          <ScrollView contentContainerStyle={{ paddingBottom: 10 }} keyboardShouldPersistTaps="handled">
            {Mode({ m: 'transfer', label: `Transfer — a colleague in ${dept} takes it`, sub: opts.can_transfer ? `They become the handler; ${dept} keeps the ticket and the person who raised it is told` : opts.transfer_blocked || 'Not possible for this ticket', disabled: !opts.can_transfer })}
            {Mode({ m: 'loop-in', label: 'Loop in — you keep it', sub: 'They are told on WhatsApp + app, see it in My Tickets and can reply on it' })}
            {Mode({ m: 'hand-over', label: 'Hand over — another department takes it', sub: opts.can_hand_over ? 'That department becomes the owner; the store is told who has it now' : opts.hand_over_blocked || 'Not possible for this ticket', disabled: !opts.can_hand_over })}
            <Text style={styles.label}>Who?</Text>
            {mode === 'transfer' ? (
              <View testID="handoff-colleagues">
                {(opts.colleagues || []).length > 8 && <TextInput value={find} onChangeText={setFind} placeholder={`Search ${dept}`} style={[styles.input, { marginTop: 0, minHeight: 0, marginBottom: 8 }]} testID="handoff-colleague-search" />}
                {!colleagues.length && <Text style={styles.sub} testID="handoff-colleagues-empty">{(opts.colleagues || []).length ? 'Nobody matches' : `Nobody else in ${dept} to transfer to`}</Text>}
                <View style={styles.chips}>
                  {colleagues.map((c) => {
                    const on = pick?.employee_id === c.employee_id;
                    return (
                      <TouchableOpacity key={c.employee_id} onPress={() => setPick({ category: '', employee_id: c.employee_id, name: c.name })} style={[styles.chip, on && styles.chipOn]} testID={`handoff-colleague-${c.employee_id}`}>
                        <Text style={[styles.chipText, on && { color: '#fff' }]}>{c.name.split(' ').slice(0, 2).join(' ')}</Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              </View>
            ) : opts.departments.map((d) => (
              <View key={d.category} style={styles.dept} testID={`handoff-dept-${d.category}`}>
                <Text style={styles.deptName}>{d.name}</Text>
                <View style={styles.chips}>
                  {d.people.map((p) => {
                    const on = pick?.employee_id === p.employee_id && pick?.category === d.category;
                    const off = p.is_owner || (mode === 'loop-in' && p.looped_in);
                    return (
                      <TouchableOpacity key={p.employee_id} disabled={off} onPress={() => setPick({ category: d.category, employee_id: p.employee_id, name: p.name })} style={[styles.chip, on && styles.chipOn, off && { opacity: 0.4 }]} testID={`handoff-person-${d.category}-${p.employee_id}`}>
                        <Text style={[styles.chipText, on && { color: '#fff' }]}>{p.name.split(' ').slice(0, 2).join(' ')}{p.level === 2 ? ' · L2' : ''}{p.is_owner ? ' · has it' : p.looped_in ? ' · looped in' : ''}</Text>
                      </TouchableOpacity>
                    );
                  })}
                </View>
              </View>
            ))}
            <TextInput value={note} onChangeText={setNote} placeholder={mode === 'transfer' ? 'Why are you transferring it? (optional)' : 'What do you need from them? (optional)'} style={styles.input} multiline testID="handoff-note" />
          </ScrollView>
        )}
        <TouchableOpacity disabled={!pick || busy} onPress={send} style={[styles.send, (!pick || busy) && { opacity: 0.5 }]} testID="handoff-send">
          <Text style={styles.sendText}>{busy ? 'Sending…' : mode === 'transfer' ? `Transfer${pick ? ' to ' + pick.name.split(' ')[0] : ''}` : mode === 'loop-in' ? `Loop in${pick ? ' ' + pick.name.split(' ')[0] : ''}` : `Hand over${pick ? ' to ' + pick.name.split(' ')[0] : ''}`}</Text>
        </TouchableOpacity>
      </View></View>
    </Modal>
  );
}

// pt.539 — who was looped in, who has answered; the looped-in person taps "My part done" with a short answer (required)
export function LoopedInList({ people, me, ticketId, onChanged }: { people?: Looped[]; me?: string; ticketId?: string; onChanged?: () => void }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  if (!people?.length) return null;
  const mine = people.find((p) => p.employee_id === me && !p.done_at && p.category !== 'training');   // pt.612 — a training planner answers with the date + plan below
  const send = async () => {
    setBusy(true);
    try { await api.post(`/tickets/${ticketId}/loop-in/done`, { note: note.trim() }); setOpen(false); setNote(''); notify('Thank you', 'The handler has been told you finished your part.'); onChanged?.(); }
    catch (e: any) { notify('Not sent', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  return (
    <View style={styles.looped} testID="looped-in-list">
      <View style={styles.loopedHead}><Ionicons name="people-outline" size={15} color="#0F766E" /><Text style={styles.loopedTitle}>Looped in</Text></View>
      {people.map((p) => (
        <View key={p.employee_id} style={styles.loopedRow} testID={`looped-in-${p.employee_id}`}>
          <Ionicons name={p.done_at ? 'checkmark-circle' : 'time-outline'} size={15} color={p.done_at ? '#047857' : '#B45309'} />
          <Text style={styles.loopedText}>
            <Text style={{ fontWeight: '800' }}>{p.name.split(' ').slice(0, 2).join(' ')}</Text> ({p.department}) — {p.done_at ? `answered: ${p.done_note}` : 'waiting for their answer'}
          </Text>
        </View>
      ))}
      {!!mine && !open && <TouchableOpacity style={styles.doneBtn} onPress={() => setOpen(true)} testID="loop-in-done-open"><Ionicons name="checkmark-done" size={16} color="#fff" /><Text style={styles.doneText}>My part done</Text></TouchableOpacity>}
      {!!mine && open && (
        <View style={{ marginTop: 8 }}>
          <TextInput value={note} onChangeText={setNote} placeholder="Your answer for the handler (required) — e.g. settlement checked, no difference" style={styles.input} multiline testID="loop-in-done-note" />
          <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
            <TouchableOpacity style={[styles.doneBtn, { backgroundColor: '#fff', borderWidth: 1, borderColor: '#CBD5E1', marginTop: 0 }]} onPress={() => setOpen(false)} testID="loop-in-done-cancel"><Text style={[styles.doneText, { color: '#475569' }]}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity disabled={note.trim().length < 3 || busy} style={[styles.doneBtn, { marginTop: 0 }, (note.trim().length < 3 || busy) && { opacity: 0.5 }]} onPress={send} testID="loop-in-done-send"><Text style={styles.doneText}>{busy ? 'Sending…' : 'Send answer'}</Text></TouchableOpacity>
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 16, maxHeight: '90%' },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 },
  title: { fontSize: 16, fontWeight: '800', color: '#1E293B' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2, lineHeight: 16 },
  label: { fontSize: 11, fontWeight: '800', color: '#64748B', letterSpacing: 0.5, marginTop: 12, marginBottom: 6, textTransform: 'uppercase' },
  mode: { flexDirection: 'row', gap: 10, alignItems: 'center', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 12, padding: 10, marginBottom: 6 },
  modeOn: { borderColor: Colors.primary, backgroundColor: '#F5F3FF' },
  modeLabel: { fontSize: 13, fontWeight: '800', color: '#1E293B' },
  dept: { paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  deptName: { fontSize: 12.5, fontWeight: '800', color: '#334155', marginBottom: 6 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: '#F1F5F9' },
  chipOn: { backgroundColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: '#334155' },
  input: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 10, fontSize: 14, color: '#1E293B', marginTop: 12, minHeight: 50 },
  send: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 13, alignItems: 'center', marginTop: 8 },
  sendText: { color: '#fff', fontWeight: '800', fontSize: 14 },
  looped: { backgroundColor: '#F0FDFA', borderRadius: 10, padding: 10, marginTop: 10 },
  loopedHead: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  loopedTitle: { fontSize: 12, fontWeight: '800', color: '#0F766E', textTransform: 'uppercase', letterSpacing: 0.4 },
  loopedRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, marginTop: 4 },
  loopedText: { flex: 1, fontSize: 12.5, color: '#134E4A', lineHeight: 17 },
  doneBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', backgroundColor: '#047857', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 8, marginTop: 8 },
  doneText: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
