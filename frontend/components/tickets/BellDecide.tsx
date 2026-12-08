/** pt.626 — Approve / Reject a ticket straight from the notification list. Approve asks "Approve this ticket?" first;
 *  Reject always needs the reason. Problems are shown here, on the note itself. */
import React, { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { ticketAPI } from '../../services/api';

type Props = { noteId: string; ticketId: string; userId: string; onDone: (label: string) => void };

export function BellDecide({ noteId, ticketId, userId, onDone }: Props) {
  const [mode, setMode] = useState<'' | 'approve' | 'reject'>('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const pick = (m: '' | 'approve' | 'reject') => { setMode(m); setErr(''); };
  const run = async () => {
    if (mode === 'reject' && !reason.trim()) { setErr('Please type the reason for rejecting'); return; }
    setBusy(true); setErr('');
    try {
      if (mode === 'approve') { const r = await ticketAPI.approve(ticketId, userId); onDone(r?.data?.message || 'Approved by you'); }
      else { await ticketAPI.reject(ticketId, userId, reason.trim()); onDone('Rejected by you'); }
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Could not save — open the ticket and try there');
    } finally { setBusy(false); }
  };

  if (!mode) {
    return (
      <View style={s.row} testID={`notif-decide-${noteId}`}>
        <TouchableOpacity style={[s.btn, s.ok]} onPress={() => pick('approve')} testID={`notif-approve-${noteId}`}>
          <Ionicons name="checkmark-circle" size={15} color="#fff" /><Text style={s.btnTxt}>Approve</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[s.btn, s.no]} onPress={() => pick('reject')} testID={`notif-reject-${noteId}`}>
          <Ionicons name="close-circle" size={15} color="#fff" /><Text style={s.btnTxt}>Reject</Text>
        </TouchableOpacity>
      </View>
    );
  }
  return (
    <View style={s.box} testID={`notif-decide-${noteId}`}>
      <Text style={s.ask} testID={`notif-decide-ask-${noteId}`}>{mode === 'approve' ? 'Approve this ticket?' : 'Reject this ticket — why?'}</Text>
      {mode === 'reject' && (
        <TextInput style={s.input} value={reason} onChangeText={setReason} placeholder="Reason (the requester will see it)" placeholderTextColor="#9CA3AF"
          multiline editable={!busy} testID={`notif-reject-reason-${noteId}`} />
      )}
      {!!err && <Text style={s.err} testID={`notif-decide-error-${noteId}`}>{err}</Text>}
      <View style={s.row}>
        <TouchableOpacity style={[s.btn, mode === 'approve' ? s.ok : s.no, busy && { opacity: 0.6 }]} onPress={run} disabled={busy}
          testID={mode === 'approve' ? `notif-approve-yes-${noteId}` : `notif-reject-send-${noteId}`}>
          <Text style={s.btnTxt}>{busy ? 'Saving…' : mode === 'approve' ? 'Yes, approve' : 'Reject ticket'}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[s.btn, s.cancel]} onPress={() => pick('')} disabled={busy} testID={`notif-decide-cancel-${noteId}`}>
          <Text style={[s.btnTxt, { color: '#374151' }]}>Cancel</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 },
  box: { marginTop: 8, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#FAFAFA' },
  ask: { fontSize: 13, fontWeight: '800', color: '#111827' },
  input: { marginTop: 8, minHeight: 56, borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 8, padding: 8, fontSize: 13, color: '#111827', backgroundColor: '#fff', textAlignVertical: 'top' },
  err: { marginTop: 6, fontSize: 12, fontWeight: '700', color: '#B91C1C' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999 },
  ok: { backgroundColor: '#047857' },
  no: { backgroundColor: '#B91C1C' },
  cancel: { backgroundColor: '#E5E7EB' },
  btnTxt: { color: '#fff', fontSize: 12.5, fontWeight: '800' },
});
