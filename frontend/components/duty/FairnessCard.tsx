import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { api } from '../../services/api';

// pt.421 — My Duty fairness card: my morning / afternoon / full-day share this month vs the store average
type Row = { shift_id: string; name: string; count: number; share: number; store_share: number; diff: number };
type Fair = { month: string; duty_days: number; off: number; leave: number; weekly_off?: string | null; worked_on_weekly_off: number; by_shift: Row[]; has_data: boolean };

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthOf = (offset: number) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() + offset); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
const niceMonth = (m: string) => `${MON[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const FILL = ['#2563EB', '#16A34A', '#7C3AED', '#DB2777', '#0284C7', '#CA8A04'];
const pct = (x: number) => `${Math.round(x * 100)}%`;
const short = (n: string) => n.replace(/ SHIFT/i, '').replace(/^MORNING SPLIT$/i, 'Morning split').replace(/^DIRECT FULL DAY$/i, 'Full day').replace(/^AFTERNOON$/i, 'Afternoon');

export function FairnessCard({ employeeId }: { employeeId: string }) {
  const [month, setMonth] = useState(monthOf(0));
  const [data, setData] = useState<Fair | null>(null);
  useEffect(() => {
    if (!employeeId) return;
    api.get('/duty-roster/my-fairness', { params: { employee_id: employeeId, month } }).then((r) => setData(r.data)).catch(() => setData(null));
  }, [employeeId, month]);
  if (!data) return null;
  return (
    <View style={styles.card} testID="duty-fairness">
      <View style={styles.head}>
        <Text style={styles.title}>My shift share</Text>
        <View style={{ flexDirection: 'row', gap: 6 }}>
          {[monthOf(-1), monthOf(0)].map((m) => <TouchableOpacity key={m} onPress={() => setMonth(m)} style={[styles.chip, month === m && styles.chipOn]} testID={`duty-fair-month-${m}`}><Text style={[styles.chipText, month === m && { color: '#fff' }]}>{niceMonth(m)}</Text></TouchableOpacity>)}
        </View>
      </View>
      {!data.has_data ? <Text style={styles.sub} testID="duty-fairness-empty">No published duties for you in {niceMonth(data.month)} yet.</Text> : (
        <>
          <Text style={styles.sub} testID="duty-fairness-summary">{data.duty_days} duty day{data.duty_days === 1 ? '' : 's'} · {data.off} off{data.leave ? ` · ${data.leave} leave` : ''}{data.worked_on_weekly_off ? ` · worked ${data.worked_on_weekly_off}× on your weekly off` : ''}</Text>
          {data.by_shift.map((row, i) => {
            const up = row.diff > 0.05, down = row.diff < -0.05;
            return (
              <View key={row.shift_id} style={styles.row} testID={`duty-fair-${row.shift_id}`}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                  <Text style={styles.name}>{short(row.name)} <Text style={styles.count}>· {row.count}</Text></Text>
                  <Text style={[styles.diff, up && { color: '#B45309' }, down && { color: '#0E7490' }]}>{pct(row.share)} you · {pct(row.store_share)} store{Math.abs(row.diff) > 0.05 ? ` (${row.diff > 0 ? '+' : ''}${Math.round(row.diff * 100)})` : ''}</Text>
                </View>
                <View style={styles.track}>
                  <View style={[styles.fill, { width: `${Math.round(row.share * 100)}%`, backgroundColor: FILL[i % FILL.length] }]} />
                  <View style={[styles.marker, { left: `${Math.round(row.store_share * 100)}%` }]} />
                </View>
              </View>
            );
          })}
          <Text style={styles.legend}>Bar = your share of duties · line = the store average. Big gaps even out over the coming weeks.</Text>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 14 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  title: { fontSize: 13, fontWeight: '800', color: '#334155' },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  chipOn: { backgroundColor: '#1E293B', borderColor: '#1E293B' },
  chipText: { fontSize: 10.5, fontWeight: '700', color: '#475569' },
  sub: { fontSize: 12, color: '#64748B', marginBottom: 6 },
  row: { marginTop: 8 },
  name: { fontSize: 12.5, fontWeight: '700', color: '#1E293B' },
  count: { color: '#64748B', fontWeight: '600' },
  diff: { fontSize: 11, color: '#64748B', fontWeight: '700' },
  track: { height: 8, borderRadius: 4, backgroundColor: '#F1F5F9', marginTop: 4, overflow: 'visible' },
  fill: { height: 8, borderRadius: 4 },
  marker: { position: 'absolute', top: -3, width: 2, height: 14, backgroundColor: '#1E293B', borderRadius: 1 },
  legend: { fontSize: 10.5, color: '#94A3B8', marginTop: 10, lineHeight: 14 },
});
