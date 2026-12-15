import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export type PlanStep = { key: string; label: string; who?: string; ddmm?: string; on?: string; days?: number; done?: boolean; skipped?: boolean };
export type EscalationPlan = { emergency?: boolean; steps: PlanStep[]; sentence: string; cover?: string } | null | undefined;

/* pt.325 — "what happens next" strip: who resolves by when, and the dates Level 2 / 3 are informed if the ticket is still open.
   pt.638 — step 'backup': when the issue type's backup gets the ticket if its first person has not started it.
   pt.639 — `cover`: the person this ticket would have gone to is on approved leave. */
export function EscalationPlanStrip({ plan, testID = 'ticket-escalation-plan' }: { plan: EscalationPlan; testID?: string }) {
  if (!plan || !plan.sentence) return null;
  const em = !!plan.emergency;
  return (
    <View style={[styles.card, em && styles.cardEm]} testID={testID}>
      <View style={styles.head}>
        <Ionicons name={em ? 'alarm' : 'time-outline'} size={15} color={em ? '#B91C1C' : '#1D4ED8'} />
        <Text style={[styles.title, em && { color: '#B91C1C' }]}>{em ? 'Emergency timeline' : 'What happens next'}</Text>
      </View>
      {!!plan.cover && <Text style={styles.cover} testID={`${testID}-cover`}>{plan.cover}</Text>}
      {plan.steps.length === 0 ? (
        <Text style={styles.sentence} testID={`${testID}-sentence`}>{plan.sentence}</Text>
      ) : (
        plan.steps.map((s) => (
          <View key={s.key} style={styles.row} testID={`${testID}-${s.key}`}>
            <Ionicons name={s.done ? 'checkmark-circle' : s.skipped ? 'remove-circle-outline' : 'ellipse-outline'} size={14} color={s.done ? '#059669' : s.skipped ? '#9CA3AF' : em ? '#B91C1C' : '#1D4ED8'} />
            <Text style={[styles.rowTxt, s.skipped && { color: '#9CA3AF', textDecorationLine: 'line-through' }]}>
              <Text style={styles.rowStrong}>{s.key === 'resolve' ? s.ddmm || '—' : s.on}</Text>
              {'  '}{s.label}{s.who ? ` · ${s.who}` : ''}{s.key !== 'resolve' && !s.done && !s.skipped ? (s.key === 'backup' ? ' (if not started by then)' : ' (if still open)') : ''}
            </Text>
          </View>
        ))
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { width: '100%', backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 12, padding: 12, marginTop: 14, gap: 6 },
  cardEm: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 2 },
  title: { fontSize: 13, fontWeight: '700', color: '#1D4ED8' },
  sentence: { fontSize: 12.5, color: '#374151', lineHeight: 18 },
  cover: { fontSize: 12.5, color: '#92400E', lineHeight: 18, fontWeight: '600' },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  rowTxt: { flex: 1, fontSize: 12.5, color: '#374151', lineHeight: 18 },
  rowStrong: { fontWeight: '800', color: '#111827' },
});
