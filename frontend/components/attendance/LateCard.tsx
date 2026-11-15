// pt.527 — late time this pay period (26th → 25th): each active late rule, what it has cut, how far to the next cut.
import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

const dm = (iso: string) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : '');
export const halves = (n: number) => { const w = Math.floor(n / 2), h = n % 2; return !w ? '½ day' : `${w}${h ? '½' : ''} day${w > 1 || h ? 's' : ''}`; };
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;

function RuleLine({ rule }: { rule: any }) {
  const left = rule.kind === 'count' ? rule.to_next_lates : rule.to_next_min;
  const next = left != null && left > 0
    ? (rule.kind === 'count' ? `${plural(left, 'more late')}` : `${plural(left, 'more late minute')}`) + ` → ${rule.half_days_cut ? 'next' : 'first'} cut`
    : null;
  return (
    <View style={s.rule} testID={`my-month-late-rule-${rule.id}`}>
      <Text style={s.body}>• {rule.text.charAt(0).toUpperCase() + rule.text.slice(1)}.</Text>
      {rule.half_days_cut > 0 && <Text style={[s.small, { color: '#991B1B', fontWeight: '800' }]}>{halves(rule.half_days_cut)} cut so far by this rule.</Text>}
      {!!next && <Text style={s.small} testID={`my-month-late-left-${rule.id}`}>{next}.</Text>}
    </View>
  );
}

export function LateCard({ data }: { data: any }) {
  const r = data.late_rule || {};
  const used = r.used_min || 0, cut = r.half_days_cut || 0;
  const rules: any[] = r.rules || [];
  const close = rules.some((x) => (x.kind === 'count' ? x.to_next_lates === 1 : x.to_next_min != null && x.to_next_min <= 15));
  const warn = cut > 0 || close;
  return (
    <View style={[s.card, warn && s.warn]} testID="my-month-late-card">
      <View style={s.row}>
        <Ionicons name="alarm-outline" size={20} color={warn ? '#B91C1C' : '#B45309'} />
        <Text style={s.title} testID="my-month-late-count">{used} min late ({plural(r.late_days || 0, 'late')}) · pay period {dm(r.period_from)}–{dm(r.period_to)}</Text>
      </View>
      {rules.length ? rules.map((x) => <RuleLine key={x.id} rule={x} />)
        : <Text style={s.body} testID="my-month-late-rule">Late time does not cut salary right now.</Text>}
      {cut > 0 && <Text style={[s.body, { fontWeight: '800', color: '#991B1B' }]} testID="my-month-late-cut">{halves(cut)} cut so far for late time.</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: '#FDE68A', gap: 4 },
  warn: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  rule: { gap: 1 },
  title: { fontSize: 14, fontWeight: '800', color: '#78350F', flexShrink: 1 },
  body: { fontSize: 13, color: '#78350F', lineHeight: 19 },
  small: { fontSize: 11.5, color: '#92400E', paddingLeft: 10 },
});
