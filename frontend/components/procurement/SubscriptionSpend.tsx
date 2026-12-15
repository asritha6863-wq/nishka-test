/** pt.646 — what each subscription cost, month by month, with the total for the year. Tap a month for its breakdown. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DhText } from '../Dirham';

interface SpendRow { sub_id: string; number: string; name: string; supplier_name: string; frequency_label: string; ended: boolean; months: number[]; total: number }
interface SpendData { year: number; years: number[]; months: string[]; rows: SpendRow[]; month_totals: number[]; total: number; note: string }
export const SUB_COLORS = ['#0F6E9E', '#C04365', '#0F766E', '#B45309', '#6D28D9', '#475569', '#BE123C', '#15803D'];
const aed = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const BAR = 120;

export function SubscriptionSpend({ refreshKey = 0 }: { refreshKey?: number }) {
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const [d, setD] = useState<SpendData | null>(null);
  const [err, setErr] = useState('');
  const [sel, setSel] = useState<number | null>(null);
  useEffect(() => {
    setErr('');
    api.get('/procurement/subscriptions/spend', { params: { year }, timeout: 25000 }).then((r) => setD(r.data)).catch((e) => setErr(e?.response?.data?.detail || 'Could not load the spend'));
  }, [year, refreshKey]);
  if (err) return <Text style={s.err} testID="sub-spend-error">{err}</Text>;
  if (!d) return <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />;
  const max = Math.max(...d.month_totals, 1);
  const firstYear = Math.min(...d.years, thisYear);
  const color = (i: number) => SUB_COLORS[i % SUB_COLORS.length];
  return (
    <View style={{ gap: 12 }} testID="sub-spend">
      <View style={s.card}>
        <View style={s.yearNav}>
          <TouchableOpacity style={[s.navBtn, year <= firstYear && { opacity: 0.3 }]} disabled={year <= firstYear} onPress={() => { setSel(null); setYear(year - 1); }} testID="sub-spend-prev"><Ionicons name="chevron-back" size={16} color={Colors.primary} /></TouchableOpacity>
          <Text style={s.year} testID="sub-spend-year">{d.year}</Text>
          <TouchableOpacity style={[s.navBtn, year >= thisYear && { opacity: 0.3 }]} disabled={year >= thisYear} onPress={() => { setSel(null); setYear(year + 1); }} testID="sub-spend-next"><Ionicons name="chevron-forward" size={16} color={Colors.primary} /></TouchableOpacity>
        </View>
        <Text style={s.eyebrow}>SUBSCRIPTIONS · TOTAL FOR {d.year}</Text>
        <DhText style={s.total} testID="sub-spend-total" text={aed(d.total)} />
        <View style={s.chart} testID="sub-spend-chart">
          {d.months.map((m, i) => (
            <TouchableOpacity key={m} style={s.col} activeOpacity={0.7} onPress={() => setSel(sel === i ? null : i)} testID={`sub-spend-month-${i + 1}`}>
              <View style={[s.stack, sel === i && { opacity: 1 }, sel !== null && sel !== i && { opacity: 0.45 }]}>
                {d.rows.map((r, ri) => r.months[i] > 0 && <View key={r.sub_id} style={{ height: Math.max(2, (r.months[i] / max) * BAR), backgroundColor: color(ri) }} />)}
              </View>
              <Text style={[s.mLbl, sel === i && { color: Colors.textPrimary, fontWeight: '900' }]}>{m}</Text>
            </TouchableOpacity>
          ))}
        </View>
        {sel !== null && (
          <View style={s.selBox} testID="sub-spend-month-detail">
            <View style={s.rowTop}><Text style={s.selTitle}>{d.months[sel]} {d.year}</Text><DhText style={s.val} text={aed(d.month_totals[sel])} /></View>
            {d.rows.filter((r) => r.months[sel] > 0).map((r) => <View key={r.sub_id} style={s.rowTop}><Text style={s.selName} numberOfLines={1}>{r.name}</Text><DhText style={s.selVal} text={aed(r.months[sel])} /></View>)}
            {!d.month_totals[sel] && <Text style={s.muted}>No subscription bill in this month.</Text>}
          </View>
        )}
      </View>
      <View style={s.card}>
        <Text style={s.eyebrow}>BY SUBSCRIPTION · {d.year}</Text>
        {!d.rows.length && <Text style={s.muted} testID="sub-spend-empty">No subscription bill was raised in {d.year}.</Text>}
        {d.rows.map((r, ri) => (
          <View key={r.sub_id} style={s.subRow} testID={`sub-spend-row-${r.sub_id}`}>
            <View style={[s.dot, { backgroundColor: color(ri) }]} />
            <View style={{ flex: 1 }}>
              <Text style={s.name} numberOfLines={1}>{r.name}</Text>
              <Text style={s.muted} numberOfLines={1}>{[r.supplier_name, r.frequency_label, r.ended && 'ended'].filter(Boolean).join(' · ')}</Text>
            </View>
            <DhText style={s.val} text={aed(r.total)} />
          </View>
        ))}
        <Text style={[s.muted, { marginTop: 10, fontSize: 10.5 }]}>{d.note}</Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 14 },
  yearNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 14, marginBottom: 10 },
  navBtn: { padding: 6, borderRadius: 999, backgroundColor: '#FDF2F5' },
  year: { fontSize: 15, fontWeight: '900', color: Colors.textPrimary, minWidth: 60, textAlign: 'center' },
  eyebrow: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 0.8, marginBottom: 4 },
  total: { fontSize: 24, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  chart: { flexDirection: 'row', alignItems: 'flex-end', gap: 4, marginTop: 14 },
  col: { flex: 1, alignItems: 'center' },
  stack: { width: '100%', height: BAR, justifyContent: 'flex-end', borderRadius: 4, overflow: 'hidden', backgroundColor: '#F8FAFC' },
  mLbl: { fontSize: 9.5, color: Colors.textSecondary, marginTop: 4, fontWeight: '700' },
  selBox: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9', gap: 4 },
  selTitle: { fontSize: 13, fontWeight: '900', color: Colors.textPrimary },
  selName: { flex: 1, fontSize: 12, color: Colors.textPrimary },
  selVal: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  rowTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  subRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  dot: { width: 9, height: 9, borderRadius: 5 },
  name: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  val: { fontSize: 13, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  muted: { fontSize: 11.5, color: Colors.textSecondary },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600', padding: 14 },
});
