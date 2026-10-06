/** pt.330 — One-tap store rating. Waiting-for-store tickets: tapping a star confirms AND rates (closes the ticket). Closed tickets:
 *  rate / change the stars while the window is open. `autoRate` comes from the WhatsApp link (?rate=N) and submits once. */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

type RatingState = { value: number | null; comment: string; at_ddmm: string; by_name: string; can_rate: boolean; prompt: 'confirm_and_rate' | 'rate' | 'change' | null; window: { days: number; until_ddmm: string; open: boolean }; low: boolean; low_alert?: { at: string; to: string[] } | null; labels: Record<string, string> };

const GOLD = '#EAB308';
const WORDS: Record<number, string> = { 1: 'Poor', 2: 'Below par', 3: 'OK', 4: 'Good', 5: 'Excellent' };

export function RatingStrip({ ticketId, state, autoRate, onDone }: { ticketId: string; state?: RatingState | null; autoRate?: string; onDone: () => void }) {
  const [hover, setHover] = useState(0);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState<number | null>(null);
  const [done, setDone] = useState('');
  const auto = useRef(false);
  const prompt = state?.prompt || null;

  const rate = async (n: number) => {
    if (busy) return;
    setBusy(n);
    try {
      const r = await api.post(`/tickets/${ticketId}/rate`, { rating: n, comment: comment.trim() });
      setDone(r.data?.message || `Rated ${n}/5`);
      setComment('');
      notify('Thank you', r.data?.message || `Rated ${n}/5`);
      onDone();
    } catch (e: any) { notify('Could not rate', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(null); }
  };

  useEffect(() => {
    const n = parseInt(autoRate || '', 10);
    if (!auto.current && prompt && n >= 1 && n <= 5) { auto.current = true; rate(n); }
  }, [autoRate, prompt]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!state) return null;
  const hasValue = !!state.value;
  if (!prompt && !hasValue) return null;

  const title = prompt === 'confirm_and_rate' ? 'Fixed? Tap a star to confirm & rate' : prompt === 'rate' ? 'How was the fix? Tap a star' : hasValue ? 'Store rating' : '';
  const hint = prompt === 'confirm_and_rate' ? 'One tap closes the ticket with your rating. Not fixed? Use “No, still broken” below.'
    : prompt === 'rate' ? `Open until ${state.window?.until_ddmm || '—'}.`
    : prompt === 'change' ? `Tap a different star to change it — open until ${state.window?.until_ddmm || '—'}.` : '';
  const shown = hover || state.value || 0;
  return (
    <View style={[styles.card, state.low && hasValue && styles.cardLow]} testID="rating-strip">
      <View style={styles.head}>
        <Ionicons name="star" size={16} color={GOLD} />
        <Text style={styles.title} testID="rating-title">{title}</Text>
        {hasValue && <Text style={styles.value} testID="rating-value">{state.value}/5 · {WORDS[state.value!]}</Text>}
      </View>
      <View style={styles.stars} testID="rating-stars">
        {[1, 2, 3, 4, 5].map((n) => (
          <TouchableOpacity key={n} disabled={!prompt || busy !== null} onPress={() => rate(n)} onPressIn={() => setHover(n)} onPressOut={() => setHover(0)} style={styles.starBtn} testID={`rate-star-${n}`} accessibilityLabel={`${n} star${n > 1 ? 's' : ''} — ${WORDS[n]}`}>
            {busy === n ? <ActivityIndicator size="small" color={GOLD} /> : <Ionicons name={n <= shown ? 'star' : 'star-outline'} size={34} color={prompt ? GOLD : '#D4D4D8'} />}
          </TouchableOpacity>
        ))}
      </View>
      {!!prompt && (
        <TextInput style={styles.input} value={comment} onChangeText={setComment} placeholder="Comment for IT (optional) — then tap a star" placeholderTextColor={Colors.textDisabled} testID="rate-comment" />
      )}
      {!!hint && <Text style={styles.hint} testID="rating-hint">{hint}</Text>}
      {hasValue && (
        <Text style={styles.meta} testID="rating-meta">
          Rated by {state.by_name || 'the store'}{state.at_ddmm ? ` · ${state.at_ddmm}` : ''}{state.comment ? ` · “${state.comment}”` : ''}
        </Text>
      )}
      {!!state.low_alert && hasValue && <Text style={styles.low} testID="rating-low-alert">Low rating — {state.low_alert.to?.join(', ') || 'IT'} informed.</Text>}
      {!!done && <Text style={styles.done} testID="rating-done">{done}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 14, marginBottom: 14 },
  cardLow: { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  title: { fontSize: 14, fontWeight: '800', color: '#92400E', flex: 1 },
  value: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  stars: { flexDirection: 'row', justifyContent: 'center', gap: 6, marginVertical: 8 },
  starBtn: { padding: 4, minWidth: 42, alignItems: 'center' },
  input: { borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary, marginBottom: 6 },
  hint: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16 },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 6, fontStyle: 'italic' },
  low: { fontSize: 11.5, color: '#B91C1C', marginTop: 4, fontWeight: '700' },
  done: { fontSize: 12, color: '#047857', marginTop: 6, fontWeight: '700' },
});
