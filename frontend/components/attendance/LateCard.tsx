// pt.526 — lates this month and how close the next half-day cut is (every Nth counted late = ½ day).
import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

export function LateCard({ data }: { data: any }) {
  const t = data.totals || {}, rule = data.late_rule || {};
  const counted = t.late_counted || 0, cut = t.late_hd || 0;
  const warn = !!rule.every && rule.until_next_half_day === 1;
  return (
    <View style={[s.card, warn && s.warn]} testID="my-month-late-card">
      <View style={s.row}>
        <Ionicons name="alarm-outline" size={20} color={warn ? '#B91C1C' : '#B45309'} />
        <Text style={s.title} testID="my-month-late-count">{t.late_days || 0} late arrival{t.late_days === 1 ? '' : 's'} this month</Text>
      </View>
      {!!rule.every && (
        <Text style={s.body} testID="my-month-late-rule">
          Every {rule.every} lates = ½ day salary cut.{' '}
          {cut ? `${cut} half day${cut === 1 ? '' : 's'} cut so far. ` : ''}
          {month_open(data) ? `${rule.until_next_half_day} more late${rule.until_next_half_day === 1 ? '' : 's'} → next half-day cut.` : ''}
        </Text>
      )}
      {!!rule.allowance_min && <Text style={s.small}>The first {rule.allowance_min} late minutes each month are not counted.</Text>}
      {counted !== (t.late_days || 0) && <Text style={s.small}>{counted} of them counted.</Text>}
    </View>
  );
}

const month_open = (data: any) => !data.locked;

const s = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: '#FDE68A', gap: 4 },
  warn: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 14, fontWeight: '800', color: '#78350F' },
  body: { fontSize: 13, color: '#78350F', lineHeight: 19 },
  small: { fontSize: 11.5, color: '#92400E' },
});
