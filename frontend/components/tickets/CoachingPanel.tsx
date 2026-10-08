/** pt.332 — Cashier coaching note on a repeat-offender (payment-mode corrections) alert: the Store Head writes what was
 *  discussed with the cashier, Finance is told and marks it Reviewed. Used on the trigger ticket page and the PM register. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

export type NoteEntry = { by: string; by_name: string; at: string; at_ddmm: string; note: string } | null | undefined;
export type RepeatAlert = { alert_id: string | null; cashier?: string; store?: string; count?: number; window_days?: number; sent_ddmm?: string; told?: string[]; coaching: NoteEntry; review: NoteEntry; can_coach: boolean; can_review: boolean };

export function CoachingPanel({ alert, compact, onDone, idSuffix = '' }: { alert: RepeatAlert; compact?: boolean; onDone: () => void; idSuffix?: string }) {
  const [note, setNote] = useState('');
  const [reply, setReply] = useState('');
  const [busy, setBusy] = useState('');
  const [more, setMore] = useState(false);
  const sfx = idSuffix ? `-${idSuffix}` : '';
  if (!alert?.alert_id) return null;
  const post = async (kind: 'coaching' | 'review', text: string) => {
    setBusy(kind);
    try {
      await api.post(`/payment-corrections/repeat-offenders/${alert.alert_id}/${kind}`, { note: text.trim() });
      notify(kind === 'coaching' ? 'Coaching note saved' : 'Marked as reviewed', kind === 'coaching' ? 'Finance has been told.' : 'The Store Head has been told.');
      setNote(''); setReply(''); setMore(false); onDone();
    } catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };
  const c = alert.coaching, r = alert.review;
  return (
    <View style={[styles.wrap, compact && styles.wrapCompact]} testID={`coaching${sfx}`}>
      {!compact && (
        <View style={styles.head}>
          <Ionicons name="school-outline" size={16} color="#7F1D1D" />
          <Text style={styles.title} testID={`coaching-title${sfx}`}>Repeat corrections · {alert.cashier} · {alert.count} in {alert.window_days} days</Text>
        </View>
      )}
      {!compact && !!alert.told?.length && <Text style={styles.meta} testID={`coaching-told${sfx}`}>Alert sent {alert.sent_ddmm} to {alert.told.join(', ')}</Text>}
      {c ? <Text style={styles.done} testID={`coaching-done${sfx}`}>🗒 Coached by {c.by_name} · {c.at_ddmm} — “{c.note}”</Text>
        : !alert.can_coach ? <Text style={styles.pending} testID={`coaching-pending${sfx}`}>Coaching note pending — the Store Head records what was discussed with the cashier.</Text> : null}
      {alert.can_coach && (!c || more) && (
        <View style={styles.action} testID={`coaching-panel${sfx}`}>
          <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="What was discussed and agreed with the cashier" placeholderTextColor={Colors.textDisabled} multiline testID={`coaching-note${sfx}`} />
          <TouchableOpacity style={styles.btn} onPress={() => post('coaching', note)} disabled={busy === 'coaching'} testID={`coaching-btn${sfx}`}>
            {busy === 'coaching' ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="create-outline" size={15} color="#fff" /><Text style={styles.btnTxt}>Save coaching note</Text></>}
          </TouchableOpacity>
        </View>
      )}
      {alert.can_coach && c && !more && <TouchableOpacity onPress={() => setMore(true)} testID={`coaching-more${sfx}`}><Text style={styles.link}>Add another note</Text></TouchableOpacity>}
      {r ? <Text style={styles.review} testID={`review-done${sfx}`}>✅ Reviewed by Finance · {r.by_name} · {r.at_ddmm}{r.note ? ` — “${r.note}”` : ''}</Text>
        : alert.can_review ? (
          <View style={styles.action} testID={`review-panel${sfx}`}>
            <TextInput style={styles.input} value={reply} onChangeText={setReply} placeholder="Reply to the Store Head (optional)" placeholderTextColor={Colors.textDisabled} testID={`review-note${sfx}`} />
            <TouchableOpacity style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => post('review', reply)} disabled={busy === 'review'} testID={`review-btn${sfx}`}>
              {busy === 'review' ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark-done" size={15} color="#fff" /><Text style={styles.btnTxt}>Mark reviewed</Text></>}
            </TouchableOpacity>
          </View>
        ) : c ? <Text style={styles.pending} testID={`review-pending${sfx}`}>Awaiting Finance review.</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { borderWidth: 1, borderColor: '#FECACA', backgroundColor: '#FFF7F7', borderRadius: 12, padding: 12, marginBottom: 14 },
  wrapCompact: { borderWidth: 0, backgroundColor: 'transparent', padding: 0, marginBottom: 0, marginTop: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13.5, fontWeight: '800', color: '#7F1D1D', flex: 1 },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  done: { fontSize: 12.5, color: '#7F1D1D', fontWeight: '700', marginTop: 8, lineHeight: 18 },
  review: { fontSize: 12.5, color: '#047857', fontWeight: '700', marginTop: 8, lineHeight: 18 },
  pending: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 6 },
  link: { fontSize: 11.5, color: '#7F1D1D', fontWeight: '700', marginTop: 4, textDecorationLine: 'underline' },
  action: { marginTop: 8 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, marginBottom: 8, minHeight: 40 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#7F1D1D', borderRadius: 10, paddingVertical: 10 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
