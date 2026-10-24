import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Shift, SHIFT_COLORS, shortName } from './CodePicker';

// pt.419 — per-day headcount bars (stacked by shift) so thin days stand out before the roster is submitted
export const THIN_SHARE = 0.6;
export type DayCoverage = { on_duty: number; off: number; leave: number; by_shift: Record<string, number>; thin: boolean; why: string };

export const computeCoverage = (days: string[], entries: Record<string, Record<string, string>>, staffIds: string[], minHeadcount = 0) => {
  const per: Record<string, DayCoverage> = {};
  for (const d of days) {
    const by: Record<string, number> = {}; let off = 0; let leave = 0;
    for (const sid of staffIds) {
      const c = (entries[sid] || {})[d];
      if (!c) continue;
      if (c === 'OFF') off++; else if (c === 'LEAVE') leave++; else by[c] = (by[c] || 0) + 1;
    }
    per[d] = { on_duty: Object.values(by).reduce((a, b) => a + b, 0), off, leave, by_shift: by, thin: false, why: '' };
  }
  const busiest = Math.max(0, ...Object.values(per).map((c) => c.on_duty));
  for (const c of Object.values(per)) {
    if (busiest && c.on_duty < busiest * THIN_SHARE) { c.thin = true; c.why = `under ${Math.round(THIN_SHARE * 100)}% of the busiest day (${busiest})`; }
    if (minHeadcount && c.on_duty < minHeadcount) { c.thin = true; c.why = (c.why ? c.why + ' and ' : '') + `below the store minimum of ${minHeadcount}`; }
  }
  return { days: per, busiest, minHeadcount };
};

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const dow = (iso: string) => DOW[new Date(iso + 'T00:00:00').getDay()];

export function CoverageBar({ days, coverage, shifts, staffCount, selected, onSelect }: { days: string[]; coverage: ReturnType<typeof computeCoverage>; shifts: Shift[]; staffCount: number; selected: string; onSelect: (d: string) => void }) {
  const thinDays = days.filter((d) => coverage.days[d]?.thin);
  const cur = coverage.days[selected];
  return (
    <View style={styles.card} testID="dr-coverage">
      <View style={styles.head}>
        <Text style={styles.title}>Coverage</Text>
        <Text style={[styles.sub, thinDays.length > 0 && { color: '#B45309' }]} testID="dr-coverage-summary">{thinDays.length > 0 ? `${thinDays.length} thin day${thinDays.length > 1 ? 's' : ''}: ${thinDays.map((d) => dow(d)).join(', ')}` : staffCount ? 'No thin days' : ''}</Text>
      </View>
      <View style={styles.bars}>
        {days.map((d) => {
          const c = coverage.days[d];
          const h = staffCount ? Math.max(c.on_duty ? 6 : 2, Math.round((c.on_duty / staffCount) * 56)) : 2;
          return (
            <TouchableOpacity key={d} onPress={() => onSelect(d)} style={styles.col} testID={`dr-cov-${d}`}>
              <Text style={[styles.count, c.thin && { color: '#B45309' }]}>{c.on_duty}</Text>
              <View style={[styles.bar, { height: h }, c.thin && styles.barThin, selected === d && styles.barOn]}>
                {shifts.map((s, i) => { const n = c.by_shift[s.shift_id] || 0; return n ? <View key={s.shift_id} style={{ flex: n, backgroundColor: SHIFT_COLORS[i % SHIFT_COLORS.length] }} /> : null; })}
                {!c.on_duty && <View style={{ flex: 1, backgroundColor: '#E2E8F0' }} />}
              </View>
              <Text style={[styles.dow, selected === d && { color: '#1E293B', fontWeight: '800' }, c.thin && { color: '#B45309' }]}>{dow(d)}</Text>
              {c.thin && <Text style={styles.thinTag} testID={`dr-cov-thin-${d}`}>thin</Text>}
            </TouchableOpacity>
          );
        })}
      </View>
      {!!cur && (
        <Text style={styles.legend} testID="dr-coverage-day">
          {dow(selected)}: {shifts.filter((s) => cur.by_shift[s.shift_id]).map((s) => `${shortName(s)} ${cur.by_shift[s.shift_id]}`).join(' · ') || 'nobody on duty yet'}{cur.off ? ` · ${cur.off} off` : ''}{cur.leave ? ` · ${cur.leave} leave` : ''}{cur.thin ? ` — ${cur.why}` : ''}
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 10 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  title: { fontSize: 12, fontWeight: '800', color: '#64748B', letterSpacing: 0.6, textTransform: 'uppercase' },
  sub: { fontSize: 11.5, color: '#047857', fontWeight: '700' },
  bars: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 4, height: 100 },
  col: { flex: 1, alignItems: 'center', justifyContent: 'flex-end' },
  count: { fontSize: 11, fontWeight: '800', color: '#334155', marginBottom: 2 },
  bar: { width: '100%', maxWidth: 34, borderRadius: 5, overflow: 'hidden', flexDirection: 'column-reverse', borderWidth: 1.5, borderColor: 'transparent' },
  barThin: { borderColor: '#F59E0B' },
  barOn: { borderColor: '#1E293B' },
  dow: { fontSize: 10.5, color: '#64748B', marginTop: 3, fontWeight: '600' },
  thinTag: { fontSize: 9, color: '#B45309', fontWeight: '800', textTransform: 'uppercase' },
  legend: { fontSize: 11.5, color: '#475569', marginTop: 8, lineHeight: 16 },
});
