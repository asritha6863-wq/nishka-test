/** pt.650 — an item was handed over (charger, device, SIM …): IT records who received it — when finishing the ticket, or later on a
 *  ticket that still waits for confirmation. The ticket closes only when that person confirms 'Received'. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate, uaeTime } from './ticks';
import { PendingImages, uploadPending, usePendingImages } from './CommentImages';
import { Staff, StaffPicker } from './StaffPicker';

type Mode = 'requester' | 'receiver';
export type HandoverState = {
  recorded?: { to_id: string; to_name: string; mode: Mode; note?: string; by_name: string; at: string; photo?: { attachment_id: string } | null } | null;
  can_record?: boolean; when?: string; modes?: Mode[]; requester?: { employee_id: string; name: string };
} | null | undefined;
const BLUE = '#1D4ED8';
const first = (n?: string) => String(n || '').split(' ')[0];
const LABEL: Record<Mode, (n: string) => string> = {
  requester: (n) => `${n || 'The requester'} received it — they confirm “Received” on the ticket`,
  receiver: () => 'Someone else received it — the ticket closes when that person confirms',
};

export function ItemHandoverCard({ ticketId, employeeId, state, onDone }: { ticketId: string; employeeId: string; state: HandoverState; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const modes = state?.modes || [];
  const [mode, setMode] = useState<Mode | ''>('');
  const [to, setTo] = useState<Staff[]>([]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const pics = usePendingImages(open);
  if (!state) return null;
  const r = state.recorded;
  const picked: Mode = (mode || modes[0] || 'receiver') as Mode;
  const finishing = state.when === 'finish';
  const save = async () => {
    const person = picked === 'requester' ? state.requester : to[0];
    if (finishing && note.trim().length < 3) return notify('What was handed over?', 'Say what was handed over — e.g. Type-C charger');
    if (!person?.employee_id) return notify('Who received it?', 'Pick the person who received it');
    if (picked !== 'requester' && !pics.items.length) return notify('Photo needed', 'Add a photo of the hand-over — it is the proof that the item was given');
    setBusy(true);
    try {
      const [pic] = pics.items.length ? await uploadPending(ticketId, employeeId, [{ ...pics.items[0], name: `HANDOVER-${pics.items[0].name}` }]) : [];
      const res = await api.post(`/item-handover/${ticketId}`, { to_id: person.employee_id, mode: picked, photo: pic?.attachment_id || '', note: note.trim() });
      notify('Hand-over recorded', res.data?.message || 'Recorded');
      setOpen(false); setNote(''); setTo([]); pics.clear();
      onDone();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || e?.message || 'Could not record the hand-over'); }
    finally { setBusy(false); }
  };
  return (
    <View style={styles.card} testID="item-handover-card">
      <View style={styles.head}><Ionicons name="cube-outline" size={17} color={BLUE} /><Text style={styles.title}>{r ? 'Item handed over' : 'Was an item handed over?'}</Text></View>
      {!!r && (
        <Text style={styles.txt} testID="item-handover-recorded">
          Handed to {r.to_name}{r.note ? ` — ${r.note}` : ''} · recorded by {first(r.by_name)} on {uaeDate(r.at)}, {uaeTime(r.at)}{r.photo ? ' · photo attached' : ''} · asked to confirm “Received”
        </Text>
      )}
      {!!state.can_record && !open && (
        <TouchableOpacity style={styles.ghost} onPress={() => setOpen(true)} testID="item-handover-open">
          <Ionicons name="create-outline" size={15} color={BLUE} />
          <Text style={styles.ghostTxt}>{r ? 'Record it again' : finishing ? 'Record the hand-over — this finishes the ticket' : 'Record who received it'}</Text>
        </TouchableOpacity>
      )}
      {!!state.can_record && open && (
        <View style={styles.form} testID="item-handover-form">
          <Text style={styles.lbl}>What was handed over{finishing ? ' *' : ''}</Text>
          <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="e.g. Type-C charger for the work phone" placeholderTextColor={Colors.textDisabled} testID="item-handover-note" />
          {modes.length > 1 && <Text style={styles.lbl}>Who received it — they confirm *</Text>}
          {modes.length > 1 && modes.map((m) => (
            <TouchableOpacity key={m} style={[styles.opt, picked === m && styles.optOn]} onPress={() => setMode(m)} testID={`item-handover-mode-${m}`}>
              <Ionicons name={picked === m ? 'radio-button-on' : 'radio-button-off'} size={17} color={picked === m ? BLUE : '#94A3B8'} />
              <Text style={[styles.optTxt, picked === m && { color: BLUE }]}>{LABEL[m](first(state.requester?.name))}</Text>
            </TouchableOpacity>
          ))}
          {picked !== 'requester' && (
            <>
              <Text style={styles.lbl}>{modes.length > 1 ? 'Name of the person *' : 'Who received it — they are asked to confirm *'}</Text>
              <StaffPicker value={to} onChange={(v) => setTo(v.slice(-1))} testID="item-handover-to" endpoint="/item-handover/people" placeholder="Type a name or employee ID" />
            </>
          )}
          <Text style={styles.lbl}>Photo of the hand-over{picked !== 'requester' ? ' *' : ' (optional)'}</Text>
          <PendingImages items={pics.items.slice(0, 1)} onPick={pics.pick} onRemove={pics.remove} />
          <View style={styles.row}>
            <TouchableOpacity style={styles.cancel} onPress={() => setOpen(false)} disabled={busy} testID="item-handover-cancel"><Text style={styles.cancelTxt}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={styles.btn} onPress={save} disabled={busy} testID="item-handover-save">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Record & ask to confirm</Text>}
            </TouchableOpacity>
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#BFDBFE', backgroundColor: '#EFF6FF', borderRadius: 12, padding: 14, marginBottom: 14, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 14, fontWeight: '800', color: BLUE, flex: 1 },
  txt: { fontSize: 13, color: '#1E3A8A', lineHeight: 18, fontWeight: '600' },
  form: { backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: '#BFDBFE', padding: 12, marginTop: 4 },
  lbl: { fontSize: 12, fontWeight: '800', color: Colors.textPrimary, marginTop: 8, marginBottom: 5 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, paddingHorizontal: 10, borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB', marginBottom: 6 },
  optOn: { borderColor: '#93C5FD', backgroundColor: '#EFF6FF' },
  optTxt: { flex: 1, fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, lineHeight: 17 },
  row: { flexDirection: 'row', gap: 10, marginTop: 10 },
  cancel: { paddingVertical: 12, paddingHorizontal: 16, borderRadius: 10, borderWidth: 1, borderColor: '#E5E7EB' },
  cancelTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  btn: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: BLUE, borderRadius: 10, paddingVertical: 12 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, borderWidth: 1, borderColor: '#BFDBFE', backgroundColor: '#fff', borderRadius: 10, paddingVertical: 10, marginTop: 4 },
  ghostTxt: { color: BLUE, fontWeight: '800', fontSize: 13 },
});
