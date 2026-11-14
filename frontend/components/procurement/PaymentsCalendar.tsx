/** pt.519 — supplier payment calendar: balances falling due week by week (due = delivery date + credit days). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DhText } from '../Dirham';
import { ddmmyyyy, openRequest } from './shared';

const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
type Item = { po_id: string; number: string; pr_id?: string; supplier: string; branch?: string; balance_due: number; to_pay: number; awaiting_approval: number; delivery_date?: string | null; delivery_basis?: string | null; credit_days: number; due_date?: string | null };
type Bucket = { key: string; start?: string; end?: string; total: number; count: number; items: Item[] };
type Cal = { weeks: Bucket[]; overdue: Bucket; later: Bucket; undated: Bucket; totals: Record<string, number> };

function Week({ title, b, tone }: { title: string; b: Bucket; tone?: string }) {
  return (
    <View style={s.card} testID={`cal-${b.key}`}>
      <View style={s.top}><Text style={s.name}>{title}</Text><Text style={s.meta}>{b.count} PO{b.count === 1 ? '' : 's'}</Text><DhText style={[s.big, tone ? { color: tone } : null]} text={money(b.total)} /></View>
      {b.items.map((x) => (
        <TouchableOpacity key={x.po_id} style={s.row} onPress={() => x.pr_id && openRequest(x.pr_id)} testID={`cal-po-${x.number}`}>
          <View style={{ flex: 1 }}>
            <Text style={s.poNum}>{x.due_date ? ddmmyyyy(x.due_date) : '—'} · {x.supplier}</Text>
            <Text style={s.meta}>{x.number}{x.branch ? ` · ${x.branch}` : ''} · {x.delivery_date ? `${x.delivery_basis === 'expected' ? 'expected delivery' : 'delivered'} ${ddmmyyyy(x.delivery_date)} + ${x.credit_days}d` : 'no delivery date yet'}{x.to_pay ? ` · ${money(x.to_pay)} to pay` : ''}</Text>
          </View>
          <DhText style={s.poBal} text={money(x.balance_due)} />
        </TouchableOpacity>
      ))}
    </View>
  );
}

export function PaymentsCalendar() {
  const [d, setD] = useState<Cal | null>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/payments/calendar', { params: { weeks: 12 }, timeout: 30000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the calendar'); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (err) return <Text style={s.err} testID="cal-error">{err}</Text>;
  if (!d) return <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />;
  const t = d.totals;
  return (
    <View style={{ gap: 10 }} testID="payments-calendar">
      <View style={s.card} testID="cal-totals">
        <View style={s.line}><Text style={s.lbl}>Balance due ({t.pos || 0} POs)</Text><DhText style={[s.val, { color: '#B91C1C' }]} text={money(t.balance_due)} /></View>
        <View style={s.line}><Text style={s.lbl}>Overdue</Text><DhText style={[s.val, { color: '#B91C1C' }]} text={money(t.overdue)} /></View>
        <View style={s.line}><Text style={s.lbl}>Due in the next 4 weeks</Text><DhText style={[s.val, { color: '#B45309' }]} text={money(t.next_4_weeks)} /></View>
        <Text style={s.hint}>Due date = delivery date + credit days. Before the goods arrive the PO's expected delivery date is used.</Text>
      </View>
      {!t.pos && <Text style={s.meta} testID="cal-empty">Nothing due — every issued PO is fully paid.</Text>}
      {d.overdue.count > 0 && <Week title="Overdue" b={d.overdue} tone="#B91C1C" />}
      {d.weeks.map((b, i) => (b.count ? <Week key={b.key} title={i === 0 ? 'This week' : i === 1 ? 'Next week' : `Week of ${ddmmyyyy(b.start || '')}`} b={b} /> : null))}
      {d.later.count > 0 && <Week title="Later" b={d.later} />}
      {d.undated.count > 0 && <Week title="No delivery date yet" b={d.undated} />}
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 4 },
  name: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, flexShrink: 1 },
  big: { marginLeft: 'auto', fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8, marginTop: 8 },
  poNum: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  poBal: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  line: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 3 },
  lbl: { fontSize: 12.5, color: Colors.textSecondary },
  val: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  hint: { fontSize: 11, color: Colors.textSecondary, marginTop: 6 },
  err: { color: '#B91C1C', fontWeight: '700', marginTop: 20 },
});
