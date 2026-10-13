import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Aed } from '../Aed';
import DirhamSymbol from '../DirhamSymbol';

/* pt.361 — closed-month ledger for Finance / HR / 007 / SuperAdmin: Paid · Recalculated now · Difference */
export type LedgerRow = {
  employee_id: string; name: string; branch?: string;
  paid_direct_base: number; paid_topup: number; paid_direct: number; now_direct: number; diff_direct: number;
  paid_pool: number; now_pool: number; diff_pool: number;
  paid_total: number; now_total: number; difference: number; status: 'due' | 'overpaid' | 'settled';
};
export type LedgerTotals = { people: number; paid_total: number; now_total: number; difference: number; due: number; overpaid: number; due_count: number; overpaid_count: number };

const fmt2 = (n: number) => Math.abs(Number(n || 0)).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const sign = (n: number) => (n > 0 ? '+' : n < 0 ? '−' : '');
const tone = (n: number) => (n >= 0.5 ? '#B45309' : n <= -0.5 ? '#DC2626' : '#065F46');

const Signed: React.FC<{ v: number; size?: number; testID?: string }> = ({ v, size = 12, testID }) => (
  <Text style={{ fontSize: size, fontWeight: '800', color: tone(v) }} testID={testID}>
    {sign(v)}<DirhamSymbol size={size - 2} color={tone(v)} /> {fmt2(v)}
  </Text>
);

export const ClosedMonthLedger: React.FC<{ rows: LedgerRow[]; totals: LedgerTotals; monthLabel: string }> = ({ rows, totals, monthLabel }) => (
  <View style={s.wrap} testID="audit-ledger">
    <View style={s.head}>
      <Ionicons name="receipt-outline" size={16} color="#92400E" />
      <Text style={s.title}>Finance ledger — {monthLabel}</Text>
    </View>
    <Text style={s.hint}>
      Visible to Finance, HR, 007 and SuperAdmin only. <Text style={{ fontWeight: '700' }}>Paid</Text> = incentive as originally calculated + top-ups HR marked PAID ·{' '}
      <Text style={{ fontWeight: '700' }}>Now</Text> = today's recalculation · <Text style={{ fontWeight: '700', color: '#B45309' }}>+ still due</Text> / <Text style={{ fontWeight: '700', color: '#DC2626' }}>− overpaid</Text> roll into the next open month's Payout Sheet as "Adjustment (prior months)".
    </Text>
    <View style={s.totals}>
      <View style={s.tot}><Text style={s.totLbl}>Paid</Text><Aed amount={totals.paid_total} size={13} bold /></View>
      <View style={s.tot}><Text style={s.totLbl}>Recalculated</Text><Aed amount={totals.now_total} size={13} bold /></View>
      <View style={s.tot}><Text style={s.totLbl}>Still due ({totals.due_count})</Text><Signed v={totals.due} size={13} testID="audit-ledger-due" /></View>
      <View style={s.tot}><Text style={s.totLbl}>Overpaid ({totals.overpaid_count})</Text><Signed v={-totals.overpaid} size={13} testID="audit-ledger-overpaid" /></View>
      <View style={s.tot}><Text style={s.totLbl}>Net</Text><Signed v={totals.difference} size={13} testID="audit-ledger-net" /></View>
    </View>
    <View style={[s.row, s.rowHead]}>
      <Text style={[s.cName, s.th]}>Salesperson</Text>
      <Text style={[s.cNum, s.th]}>Paid</Text>
      <Text style={[s.cNum, s.th]}>Now</Text>
      <Text style={[s.cNum, s.th]}>Difference</Text>
    </View>
    {rows.map((r, i) => (
      <View key={r.employee_id || i} style={[s.row, i % 2 ? s.rowAlt : null]} testID={`audit-ledger-row-${i}`}>
        <View style={s.cName}>
          <Text style={s.name} numberOfLines={1}>{r.name}</Text>
          <Text style={s.sub} numberOfLines={1}>{r.employee_id}{r.branch ? ` · ${r.branch}` : ''}{r.paid_topup ? ` · top-up paid ${fmt2(r.paid_topup)}` : ''}{Math.abs(r.diff_pool) >= 0.5 ? ` · pool ${sign(r.diff_pool)}${fmt2(r.diff_pool)}` : ''}</Text>
        </View>
        <Text style={s.cNum}>{fmt2(r.paid_total)}</Text>
        <Text style={s.cNum}>{fmt2(r.now_total)}</Text>
        <View style={s.cNum}><Signed v={r.difference} /></View>
      </View>
    ))}
    {!rows.length ? <Text style={s.empty} testID="audit-ledger-empty">No salespeople with incentive this month.</Text> : null}
  </View>
);

const s = StyleSheet.create({
  wrap: { marginHorizontal: 16, marginTop: 10, borderRadius: 10, borderWidth: 1, borderColor: '#FCD34D', backgroundColor: '#FFFBEB', padding: 12, gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  hint: { fontSize: 11, color: '#78350F', lineHeight: 16 },
  totals: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tot: { backgroundColor: '#FFF', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6, minWidth: 96, gap: 2 },
  totLbl: { fontSize: 10, color: '#6B7280', fontWeight: '600', textTransform: 'uppercase', letterSpacing: 0.4 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, paddingHorizontal: 6, gap: 6, backgroundColor: '#FFF', borderRadius: 6 },
  rowHead: { backgroundColor: '#FEF3C7' },
  rowAlt: { backgroundColor: '#FFFDF5' },
  th: { fontSize: 10, fontWeight: '800', color: '#92400E', textTransform: 'uppercase' },
  cName: { flex: 1.8, minWidth: 0 },
  cNum: { flex: 1, textAlign: 'right', fontSize: 12, color: '#111827', alignItems: 'flex-end' },
  name: { fontSize: 12, fontWeight: '700', color: '#111827' },
  sub: { fontSize: 10, color: '#6B7280' },
  empty: { fontSize: 12, color: '#6B7280', textAlign: 'center', paddingVertical: 8 },
});

export default ClosedMonthLedger;
