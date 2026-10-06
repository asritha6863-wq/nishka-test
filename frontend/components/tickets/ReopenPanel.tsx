import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api, ticketAPI } from '../../services/api';

export type ReopenState = { allowed: boolean; window_open: boolean; until_ddmm?: string; days?: number; follow_up_allowed: boolean };
const notify = (msg: string) => { if (Platform.OS === 'web') window.alert(msg); else Alert.alert('Helpdesk', msg); };

/* pt.326 — resolved/closed ticket: reopen inside the window (trail kept, clocks restart, L1 + L2 pinged) or raise a linked follow-up after it. */
export function ReopenPanel({ ticketId, employeeId, state, onDone }: { ticketId: string; employeeId: string; state?: ReopenState | null; onDone: () => void }) {
  const router = useRouter();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  if (!state?.allowed) return null;
  const reopen = async () => {
    setBusy(true);
    try {
      const r = await ticketAPI.reopen(ticketId, employeeId, reason.trim() || 'Issue came back');
      notify(r.data?.message || 'Ticket reopened');
      setReason(''); onDone();
    } catch (e: any) { notify(e?.response?.data?.detail || 'Could not reopen the ticket'); } finally { setBusy(false); }
  };
  const followUp = async () => {
    if (reason.trim().length < 5) { notify('Please describe what came back (at least 5 characters)'); return; }
    setBusy(true);
    try {
      const r = await api.post(`/tickets/${ticketId}/follow-up`, { reason: reason.trim() });
      notify(r.data?.message || 'Follow-up ticket raised');
      const id = r.data?.ticket?.ticket_id;
      if (id) router.replace(`/tickets/${id}`); else onDone();
    } catch (e: any) { notify(e?.response?.data?.detail || 'Could not raise the follow-up'); } finally { setBusy(false); }
  };
  const open = state.window_open;
  return (
    <View style={[styles.card, open ? styles.cardOpen : styles.cardClosed]} testID="ticket-reopen-panel">
      <View style={styles.head}>
        <Ionicons name={open ? 'refresh-circle' : 'add-circle'} size={16} color={open ? '#B45309' : '#1D4ED8'} />
        <Text style={[styles.title, { color: open ? '#92400E' : '#1E40AF' }]}>{open ? 'Issue came back?' : 'Reopen window closed'}</Text>
      </View>
      <Text style={styles.hint} testID="ticket-reopen-hint">
        {open
          ? `You can reopen this ticket until ${state.until_ddmm}. It goes straight back to the same IT owner with the full history; Level 2 is informed.`
          : `The ${state.days}-day reopen window ended ${state.until_ddmm}. Raise a follow-up ticket — it is linked to this one so IT sees the history.`}
      </Text>
      <TextInput style={styles.input} value={reason} onChangeText={setReason} placeholder={open ? 'What came back? (optional)' : 'What came back? (required)'} placeholderTextColor="#9CA3AF" testID="ticket-reopen-reason" />
      <TouchableOpacity style={[styles.btn, { backgroundColor: open ? '#B45309' : '#1D4ED8' }]} onPress={open ? reopen : followUp} disabled={busy} testID={open ? 'ticket-reopen-btn' : 'ticket-follow-up-btn'}>
        {busy ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name={open ? 'refresh' : 'add'} size={16} color="#fff" />}
        <Text style={styles.btnTxt}>{open ? 'Reopen — issue came back' : 'Raise follow-up ticket'}</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderRadius: 12, padding: 12, marginBottom: 16, gap: 8 },
  cardOpen: { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' },
  cardClosed: { backgroundColor: '#EFF6FF', borderColor: '#BFDBFE' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13, fontWeight: '700' },
  hint: { fontSize: 12, color: '#374151', lineHeight: 17 },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: '#111827' },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 10, borderRadius: 10 },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
});
