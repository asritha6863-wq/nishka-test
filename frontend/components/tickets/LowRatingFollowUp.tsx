/** pt.331 — Low-rating follow-up: "Called the store" one tap (IT Level 2 / owner / IT head / admins) logged on the ticket;
 *  the requester is told in-app. `autoCall` comes from the WhatsApp link (?followup=called) and submits once. */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

export type FollowUp = { by: string; by_name: string; at: string; at_ddmm: string; note: string } | null | undefined;
export type LowAlert = { at: string; rating: number; to: string[]; follow_up?: FollowUp } | null | undefined;

export async function logFollowUp(ticketId: string, note: string) {
  const r = await api.post(`/tickets/${ticketId}/low-rating/follow-up`, { note: note.trim() });
  return r.data as { success: boolean; already: boolean; follow_up: FollowUp };
}

export function LowRatingFollowUp({ ticketId, alert, canFollowUp, autoCall, onDone }: { ticketId: string; alert: LowAlert; canFollowUp: boolean; autoCall?: string; onDone: () => void }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const auto = useRef(false);
  const submit = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const r = await logFollowUp(ticketId, note);
      notify(r.already ? 'Already logged' : 'Logged', r.already ? `${r.follow_up?.by_name} already called the store on ${r.follow_up?.at_ddmm}.` : 'Follow-up recorded — the store has been told.');
      setNote('');
      onDone();
    } catch (e: any) { notify('Could not log the follow-up', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(false); }
  };
  useEffect(() => {
    if (!auto.current && autoCall === 'called' && canFollowUp && alert && !alert.follow_up) { auto.current = true; submit(); }
  }, [autoCall, canFollowUp, alert]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!alert) return null;
  const fu = alert.follow_up;
  return (
    <View style={styles.card} testID="low-followup">
      <View style={styles.head}>
        <Ionicons name="call-outline" size={16} color="#B91C1C" />
        <Text style={styles.title} testID="low-followup-title">Low rating {alert.rating}/5 · follow-up</Text>
      </View>
      <Text style={styles.told} testID="low-followup-told">Told: {(alert.to || []).join(', ') || 'IT'}</Text>
      {fu ? (
        <Text style={styles.done} testID="low-followup-done">📞 {fu.by_name} called the store · {fu.at_ddmm}{fu.note ? ` — “${fu.note}”` : ''}</Text>
      ) : canFollowUp ? (
        <View style={styles.action} testID="low-followup-panel">
          <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="What was agreed with the store (optional)" placeholderTextColor={Colors.textDisabled} testID="low-followup-note" />
          <TouchableOpacity style={styles.btn} onPress={submit} disabled={busy} testID="low-followup-btn">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="call" size={16} color="#fff" /><Text style={styles.btnTxt}>Called the store</Text></>}
          </TouchableOpacity>
        </View>
      ) : (
        <Text style={styles.pending} testID="low-followup-pending">Follow-up call pending — IT Level 2 or the ticket owner logs it with one tap.</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#FCA5A5', backgroundColor: '#FFF1F2', borderRadius: 12, padding: 14, marginBottom: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 14, fontWeight: '800', color: '#B91C1C', flex: 1 },
  told: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  done: { fontSize: 12.5, color: '#047857', fontWeight: '700', marginTop: 8, lineHeight: 18 },
  pending: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 8 },
  action: { marginTop: 10 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary, marginBottom: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#B91C1C', borderRadius: 10, paddingVertical: 12 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
