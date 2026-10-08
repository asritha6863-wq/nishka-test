/** pt.341 — "Where is my request?": one collapsible strip combining ticket hops, every Procurement step (who / when),
 *  PO → goods received → ready for collection → received / closed. Current step is expanded; tap the header for the full trail. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

export type TimelineStep = { key: string; label: string; state: 'done' | 'current' | 'todo' | 'skipped' | 'failed'; at: string; by: string; detail: string };
export type Timeline = { steps: TimelineStep[]; now: number; done: number; total: number; headline: string; sentence: string } | null | undefined;

const ICON: Record<string, { name: any; color: string }> = {
  done: { name: 'checkmark-circle', color: '#059669' },
  current: { name: 'radio-button-on', color: '#1D4ED8' },
  todo: { name: 'ellipse-outline', color: '#9CA3AF' },
  skipped: { name: 'remove-circle-outline', color: '#9CA3AF' },
  failed: { name: 'close-circle', color: '#B91C1C' },
};

export function RequestTimeline({ timeline, testID = 'ticket-timeline' }: { timeline: Timeline; testID?: string }) {
  const [open, setOpen] = useState(false);
  if (!timeline || !timeline.steps?.length) return null;
  const { steps, now } = timeline;
  const finished = now < 0 && steps.every((s) => s.state !== 'failed');
  const failed = steps.some((s) => s.state === 'failed');
  const visible = open ? steps : steps.filter((s, i) => s.state === 'current' || i === now - 1 || i === now + 1 || (now < 0 && i >= steps.length - 2));
  const pct = Math.round((timeline.done / Math.max(1, timeline.total)) * 100);
  return (
    <View style={[styles.card, failed && styles.cardFail, finished && styles.cardDone]} testID={testID}>
      <TouchableOpacity style={styles.head} onPress={() => setOpen((o) => !o)} activeOpacity={0.7} testID={`${testID}-toggle`}>
        <Ionicons name="navigate-circle-outline" size={16} color={failed ? '#B91C1C' : finished ? '#059669' : '#1D4ED8'} />
        <View style={{ flex: 1, minWidth: 0 }}>
          <Text style={[styles.title, failed && { color: '#B91C1C' }, finished && { color: '#059669' }]}>Where is my request?</Text>
          <Text style={styles.sentence} numberOfLines={open ? 4 : 2} testID={`${testID}-sentence`}>{timeline.sentence}</Text>
        </View>
        <Text style={styles.count} testID={`${testID}-count`}>{timeline.done}/{timeline.total}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      <View style={styles.bar}><View style={[styles.fill, { width: `${pct}%` as any, backgroundColor: failed ? '#B91C1C' : finished ? '#059669' : '#1D4ED8' }]} /></View>
      <View style={styles.list}>
        {visible.map((s, i) => {
          const ic = ICON[s.state] || ICON.todo;
          const cur = s.state === 'current';
          const idx = steps.indexOf(s);
          const gap = !open && i > 0 && steps.indexOf(visible[i - 1]) < idx - 1;
          return (
            <View key={s.key + idx}>
              {gap && <Text style={styles.gap} testID={`${testID}-gap`}>· · · {idx - steps.indexOf(visible[i - 1]) - 1} earlier step{idx - steps.indexOf(visible[i - 1]) - 1 === 1 ? '' : 's'} — tap to see all</Text>}
              <View style={[styles.row, cur && styles.rowCur]} testID={`${testID}-step-${s.key}`}>
                <View style={styles.rail}>
                  <Ionicons name={ic.name} size={cur ? 18 : 15} color={ic.color} />
                  {idx < steps.length - 1 && <View style={[styles.line, s.state === 'done' && { backgroundColor: '#A7F3D0' }]} />}
                </View>
                <View style={{ flex: 1, minWidth: 0, paddingBottom: 8 }}>
                  <View style={styles.lblRow}>
                    <Text style={[styles.lbl, cur && styles.lblCur, s.state === 'skipped' && styles.lblSkip, s.state === 'todo' && { color: Colors.textSecondary }, s.state === 'failed' && { color: '#B91C1C' }]}>{s.label}</Text>
                    {!!s.at && <Text style={styles.at}>{s.at}</Text>}
                  </View>
                  {(!!s.by || !!s.detail) && (cur || open || s.state === 'done' || s.state === 'failed') && (
                    <Text style={[styles.detail, cur && { color: '#1E3A8A' }]} numberOfLines={cur || open ? 3 : 1}>{[s.by, s.detail].filter(Boolean).join(' — ')}</Text>
                  )}
                </View>
              </View>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { width: '100%', backgroundColor: '#fff', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 12, padding: 12, marginTop: 12 },
  cardFail: { borderColor: '#FECACA' },
  cardDone: { borderColor: '#A7F3D0' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: '#1D4ED8' },
  sentence: { fontSize: 12, color: Colors.textSecondary, lineHeight: 16, marginTop: 1 },
  count: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary },
  bar: { height: 4, backgroundColor: '#EFF6FF', borderRadius: 2, marginTop: 10, overflow: 'hidden' },
  fill: { height: 4, borderRadius: 2 },
  list: { marginTop: 10 },
  gap: { fontSize: 11, color: Colors.textSecondary, fontStyle: 'italic', marginLeft: 26, marginBottom: 4 },
  row: { flexDirection: 'row', gap: 8, alignItems: 'flex-start' },
  rowCur: { backgroundColor: '#EFF6FF', borderRadius: 8, marginLeft: -4, paddingLeft: 4, paddingTop: 4 },
  rail: { width: 18, alignItems: 'center' },
  line: { width: 2, flex: 1, minHeight: 10, backgroundColor: '#E5E7EB', marginTop: 2 },
  lblRow: { flexDirection: 'row', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' },
  lbl: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  lblCur: { fontSize: 13.5, fontWeight: '800', color: '#1D4ED8' },
  lblSkip: { color: Colors.textSecondary, textDecorationLine: 'line-through', fontWeight: '600' },
  at: { fontSize: 11, color: Colors.textSecondary, fontWeight: '600' },
  detail: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16, marginTop: 1 },
});
