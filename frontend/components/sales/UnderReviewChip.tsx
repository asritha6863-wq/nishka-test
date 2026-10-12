import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Aed } from '../Aed';

type Bill = { invoice_no?: string; date_ddmm?: string; branch?: string; product?: string; gp_pct?: number; excluded_profit?: number };
export type UnderReview = { count: number; excluded_gp: number; bills: Bill[] };

/* pt.358 — amber "bills under review" flag on the Staff Card. A capped bill (GP above the
   plausibility cap) is NOT counted in GP / incentive until a GP manager reviews it. */
export function UnderReviewChip({ data }: { data?: UnderReview | null }) {
  const [open, setOpen] = useState(false);
  if (!data || !(data.count > 0)) return null;
  const n = data.count;
  return (
    <View style={s.wrap} testID="under-review-block">
      <TouchableOpacity onPress={() => setOpen(o => !o)} style={s.chip} activeOpacity={0.8} testID="under-review-chip">
        <Ionicons name="alert-circle" size={13} color="#92400E" />
        <Text style={s.chipText}>{n} {n === 1 ? 'bill' : 'bills'} under review</Text>
        <Text style={s.chipSep}>·</Text>
        <Aed amount={data.excluded_gp} size={10} bold color="#92400E" format={v => Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })} />
        <Text style={s.chipText}> GP pending</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={12} color="#92400E" style={{ marginLeft: 2 }} />
      </TouchableOpacity>
      {open && (
        <View style={s.panel} testID="under-review-panel">
          <Text style={s.hint}>
            {n === 1 ? 'This bill has a profit above the plausibility cap, so it is' : 'These bills have a profit above the plausibility cap, so they are'} not counted in your GP or
            incentive until your director reviews {n === 1 ? 'it' : 'them'} in Sales Analysis → Profit warnings. Your figures update automatically once reviewed.
          </Text>
          {data.bills.map((b, i) => (
            <View key={`${b.invoice_no}-${i}`} style={s.row} testID={`under-review-bill-${b.invoice_no}`}>
              <View style={{ flex: 1 }}>
                <Text style={s.inv} numberOfLines={1}>{b.invoice_no} <Text style={s.meta}>· {b.date_ddmm}{b.branch ? ` · ${b.branch}` : ''}</Text></Text>
                {!!b.product && <Text style={s.meta} numberOfLines={1}>{b.product}</Text>}
              </View>
              <View style={{ alignItems: 'flex-end' }}>
                <Aed amount={b.excluded_profit || 0} size={11} bold color="#92400E" />
                <Text style={s.meta}>GP {Number(b.gp_pct || 0).toFixed(1)}%</Text>
              </View>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { marginTop: 10 },
  chip: {
    flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 4,
    backgroundColor: '#FFFBEB', borderColor: '#FCD34D', borderWidth: 1, borderRadius: 999,
    paddingHorizontal: 10, paddingVertical: 5,
  },
  chipText: { fontSize: 11, fontWeight: '800', color: '#92400E' },
  chipSep: { fontSize: 11, color: '#B45309', marginHorizontal: 2 },
  panel: { marginTop: 8, backgroundColor: '#FFFBEB', borderColor: '#FDE68A', borderWidth: 1, borderRadius: 10, padding: 10, gap: 8 },
  hint: { fontSize: 11, color: '#78350F', lineHeight: 16 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: '#FDE68A', paddingTop: 8 },
  inv: { fontSize: 12, fontWeight: '700', color: '#1F2937' },
  meta: { fontSize: 10, color: '#6B7280', fontWeight: '500' },
});

export default UnderReviewChip;
