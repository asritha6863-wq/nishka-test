// pt.595 — My mistakes: free warnings used, fines this month, how much the incentive covers and what carries to next month.
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Entry = { ticket_id: string; ref?: string; type: string; date: string; month: string; kind: string; n: number | null; amount: number };
type Bal = { fines: number; carried_in: number; due: number; incentive: number | null; deducted: number; carried_out: number; net: number | null };
type Data = { policy: string; free_warnings: number; mistakes: number; warnings_used: number; warnings_left: number; next_fine: number; month: string; balance: Bal; entries: Entry[] };
const KIND: Record<string, [string, string, string]> = {
  warning: ['Warning', '#92400E', '#FEF3C7'], fine: ['Fine', '#B91C1C', '#FEE2E2'], before_fines: ['Before fines started', '#475569', '#F1F5F9'],
  waived: ['Waived', '#047857', '#D1FAE5'], not_counted: ['Not counted', '#64748B', '#F1F5F9'], no_confirm: ['Not confirmed', '#B91C1C', '#FEE2E2'],
};
const aed = (v: number | null | undefined) => (v == null ? '—' : `AED ${Number(v).toLocaleString('en-AE', { maximumFractionDigits: 2 })}`);

export function MyFinesCard({ year, month }: { year: number; month: number }) {
  const router = useRouter();
  const [d, setD] = useState<Data | null>(null);
  useEffect(() => { api.get('/mistake-fines/me', { params: { year, month } }).then((r) => setD(r.data)).catch(() => setD(null)); }, [year, month]);
  if (!d || (!d.mistakes && !d.balance?.due && !d.entries?.length)) return null;
  const b = d.balance;
  const mine = d.entries.filter((e) => e.month === d.month).slice(0, 8);
  const now = new Date();
  const isNow = d.month === `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
  const line = !isNow ? `${d.warnings_used} of ${d.free_warnings} free warnings used so far` : d.warnings_left > 0 ? `${d.warnings_used} of ${d.free_warnings} warnings used — the next mistake is a warning` : `No warnings left — the next mistake costs ${aed(d.next_fine)}`;
  const row = (label: string, v: string, id: string, strong = false) => (
    <View style={st.row} key={id}><Text style={st.rowL}>{label}</Text><Text style={[st.rowV, strong && st.strong]} testID={id}>{v}</Text></View>
  );
  return (
    <View style={st.card} testID="my-fines-card">
      <Text style={st.title}>Mistakes & fines</Text>
      <View style={st.dots}>
        {Array.from({ length: d.free_warnings }).map((_, i) => <View key={i} style={[st.dot, i < d.warnings_used && st.dotOn]} testID={`my-fines-dot-${i}`} />)}
        <Text style={[st.warnTxt, d.warnings_left === 0 && { color: '#B91C1C' }]} testID="my-fines-warnings">{line}</Text>
      </View>
      {b?.due > 0 && (
        <View style={st.box}>
          {row('Fines this month', aed(b.fines), 'my-fines-month')}
          {b.carried_in > 0 && row('Carried from last month', aed(b.carried_in), 'my-fines-carried-in')}
          {row('Taken from this month\'s incentive', aed(b.deducted), 'my-fines-deducted')}
          {row('Carries to next month', aed(b.carried_out), 'my-fines-carried-out', b.carried_out > 0)}
          {b.net != null && row('Incentive after fines', aed(b.net), 'my-fines-net', true)}
        </View>
      )}
      {mine.map((e) => {
        const [l, c, bg] = KIND[e.kind] || KIND.not_counted;
        return (
          <TouchableOpacity key={e.ref || e.ticket_id} style={st.entry} onPress={() => router.push(`/tickets/${e.ticket_id}` as any)} testID={`my-fines-entry-${e.ref || e.ticket_id}`}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={st.eTop} numberOfLines={1}>{e.date} · {e.type}</Text>
              <Text style={st.eId}>{e.ticket_id}{e.n ? ` · mistake #${e.n}` : ''}</Text>
            </View>
            <Text style={[st.chip, { color: c, backgroundColor: bg }]}>{e.kind === 'fine' || e.kind === 'no_confirm' ? aed(e.amount) : l}</Text>
          </TouchableOpacity>
        );
      })}
      <Text style={st.policy}>{d.policy}</Text>
    </View>
  );
}

const st = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, marginHorizontal: 16, marginBottom: 14, borderWidth: 1, borderColor: '#FDE2E7' },
  title: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary, marginBottom: 8 },
  dots: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  dot: { width: 14, height: 14, borderRadius: 7, borderWidth: 2, borderColor: '#F59E0B' },
  dotOn: { backgroundColor: '#F59E0B' },
  warnTxt: { fontSize: 12.5, color: '#92400E', fontWeight: '600', marginLeft: 4, flexShrink: 1 },
  box: { backgroundColor: '#FFF7F8', borderRadius: 12, padding: 10, marginTop: 10 },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 3 },
  rowL: { fontSize: 12.5, color: Colors.textSecondary },
  rowV: { fontSize: 13, color: Colors.textPrimary, fontWeight: '600' },
  strong: { fontWeight: '800', color: '#B91C1C' },
  entry: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  eTop: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  eId: { fontSize: 11.5, color: Colors.textSecondary },
  chip: { fontSize: 11, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, overflow: 'hidden' },
  policy: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 10, lineHeight: 16 },
});
