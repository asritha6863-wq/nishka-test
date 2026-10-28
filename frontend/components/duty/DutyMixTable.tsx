import React from 'react';
import { View, Text, StyleSheet, ScrollView } from 'react-native';
import { Shift, SHIFT_COLORS, shortName } from './CodePicker';
import type { computeCoverage } from './CoverageBar';

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const dow = (iso: string) => DOW[new Date(iso + 'T00:00:00').getDay()];

/** pt.448 — "how many of each duty": one row per shift (+ OFF, Leave), one column per day, week total at the end. */
export function DutyMixTable({ days, coverage, shifts, staffCount }: { days: string[]; coverage: ReturnType<typeof computeCoverage>; shifts: Shift[]; staffCount: number }) {
  const rows: { key: string; label: string; bg: string; get: (d: string) => number }[] = [
    ...shifts.map((s, i) => ({ key: s.shift_id, label: shortName(s), bg: SHIFT_COLORS[i % SHIFT_COLORS.length], get: (d: string) => coverage.days[d]?.by_shift[s.shift_id] || 0 })),
    { key: 'OFF', label: 'Weekly off', bg: '#F1F5F9', get: (d: string) => coverage.days[d]?.off || 0 },
    { key: 'LEAVE', label: 'Leave', bg: '#FEE2E2', get: (d: string) => coverage.days[d]?.leave || 0 },
  ].filter((r) => days.some((d) => r.get(d) > 0));
  const unplanned = (d: string) => Math.max(0, staffCount - (coverage.days[d]?.on_duty || 0) - (coverage.days[d]?.off || 0) - (coverage.days[d]?.leave || 0));
  if (days.some((d) => unplanned(d) > 0)) rows.push({ key: 'BLANK', label: 'Not planned', bg: '#FFF7ED', get: unplanned });
  return (
    <View style={styles.card} testID="dr-duty-mix">
      <Text style={styles.title}>How many on each duty</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View>
          <View style={styles.tr}>
            <Text style={[styles.th, styles.first]}>Duty</Text>
            {days.map((d) => <Text key={d} style={styles.th}>{dow(d)}{'\n'}<Text style={styles.thNum}>{d.slice(8)}</Text></Text>)}
            <Text style={[styles.th, styles.total]}>Week</Text>
          </View>
          {rows.map((r) => {
            const total = days.reduce((a, d) => a + r.get(d), 0);
            return (
              <View key={r.key} style={[styles.tr, { backgroundColor: r.bg }]} testID={`dr-duty-mix-${r.key}`}>
                <Text style={[styles.td, styles.first, { fontWeight: '700' }]} numberOfLines={1}>{r.label}</Text>
                {days.map((d) => { const n = r.get(d); return <Text key={d} style={[styles.td, !n && { color: '#CBD5E1' }]} testID={`dr-duty-mix-${r.key}-${d}`}>{n || '–'}</Text>; })}
                <Text style={[styles.td, styles.total, { fontWeight: '800' }]}>{total}</Text>
              </View>
            );
          })}
          <View style={[styles.tr, { borderTopWidth: 1, borderTopColor: '#CBD5E1' }]}>
            <Text style={[styles.td, styles.first, { fontWeight: '800' }]}>On duty</Text>
            {days.map((d) => <Text key={d} style={[styles.td, { fontWeight: '800', color: coverage.days[d]?.thin ? '#B45309' : '#047857' }]} testID={`dr-duty-mix-onduty-${d}`}>{coverage.days[d]?.on_duty || 0}</Text>)}
            <Text style={[styles.td, styles.total, { fontWeight: '800' }]}>{days.reduce((a, d) => a + (coverage.days[d]?.on_duty || 0), 0)}</Text>
          </View>
        </View>
      </ScrollView>
      <Text style={styles.foot}>{staffCount} staff on this roster · numbers follow unsaved edits</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 10 },
  title: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.6, textTransform: 'uppercase', marginBottom: 6 },
  tr: { flexDirection: 'row', alignItems: 'center', borderRadius: 6 },
  th: { width: 40, fontSize: 10.5, fontWeight: '700', color: '#64748B', textAlign: 'center', paddingVertical: 4 },
  thNum: { fontSize: 10, color: '#94A3B8', fontWeight: '600' },
  td: { width: 40, fontSize: 12.5, color: '#1E293B', textAlign: 'center', paddingVertical: 6 },
  first: { width: 96, textAlign: 'left', paddingLeft: 6 },
  total: { width: 48, backgroundColor: '#F8FAFC' },
  foot: { fontSize: 10.5, color: '#94A3B8', marginTop: 6 },
});
