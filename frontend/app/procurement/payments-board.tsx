/** pt.518 — Paid vs unpaid by supplier (Accounts / Finance head / procurement / admin): advances paid · balance due · waiting · invoices waiting. */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { DhText } from '../../components/Dirham';
import { openRequest } from '../../components/procurement/shared';
import { PaymentsCalendar } from '../../components/procurement/PaymentsCalendar';

const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
type Po = { po_id: string; number: string; branch?: string; pr_id?: string; total: number; advances_paid: number; paid: number; balance_due: number; awaiting_approval: number; to_pay: number; invoices_waiting: number };
type Grp = { supplier: string; po_count: number; po_value: number; advances_paid: number; other_paid: number; paid: number; balance_due: number; awaiting_approval: number; to_pay: number; invoices_waiting: number; invoices_waiting_amount: number; pos: Po[] };
type Board = { rows: Grp[]; totals: Record<string, number> };

function Line({ label, v, tone }: { label: string; v: number; tone?: string }) {
  return <View style={s.line}><Text style={s.lineLbl}>{label}</Text><DhText style={[s.lineVal, tone ? { color: tone } : null]} text={money(v)} /></View>;
}

function Supplier({ g, i }: { g: Grp; i: number }) {
  const [open, setOpen] = useState(false);
  return (
    <View style={s.card} testID={`board-supplier-${i}`}>
      <TouchableOpacity onPress={() => setOpen(!open)} style={s.top} testID={`board-toggle-${i}`}>
        <View style={{ flex: 1 }}><Text style={s.name}>{g.supplier}</Text><Text style={s.meta}>{g.po_count} PO{g.po_count === 1 ? '' : 's'} · value {money(g.po_value)}</Text></View>
        <View style={{ alignItems: 'flex-end' }}><Text style={s.small}>Balance due</Text><DhText style={[s.big, g.balance_due > 0 && { color: '#B91C1C' }]} text={money(g.balance_due)} /></View>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      <Line label="Advances paid" v={g.advances_paid} tone="#0F766E" />
      {g.other_paid > 0 && <Line label="Other payments" v={g.other_paid} tone="#0F766E" />}
      {(g.awaiting_approval > 0 || g.to_pay > 0) && <Line label="Waiting approval / to pay" v={g.awaiting_approval + g.to_pay} tone="#B45309" />}
      {g.invoices_waiting > 0 && <Line label={`Invoices waiting (${g.invoices_waiting})`} v={g.invoices_waiting_amount} />}
      {open && g.pos.map((p) => (
        <TouchableOpacity key={p.po_id} style={s.po} onPress={() => p.pr_id && openRequest(p.pr_id)} testID={`board-po-${p.number}`}>
          <View style={{ flex: 1 }}><Text style={s.poNum}>{p.number}{p.branch ? ` · ${p.branch}` : ''}</Text><Text style={s.meta}>paid {money(p.paid)} of {money(p.total)}{p.to_pay ? ` · ${money(p.to_pay)} to pay` : ''}{p.awaiting_approval ? ` · ${money(p.awaiting_approval)} waiting approval` : ''}</Text></View>
          <DhText style={[s.poBal, p.balance_due > 0 && { color: '#B91C1C' }]} text={money(p.balance_due)} />
        </TouchableOpacity>
      ))}
    </View>
  );
}

export default function PaymentsBoardScreen() {
  const [d, setD] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [view, setView] = useState<'supplier' | 'calendar'>('supplier');
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/payments/board', { timeout: 30000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the board'); setD({ rows: [], totals: {} }); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const t = d?.totals || {};
  return (
    <SafeAreaView style={s.container} testID="payments-board-screen">
      <View style={s.header}><BackButton testID="payments-board-back" /><View style={{ flex: 1 }}><Text style={s.title}>{view === 'calendar' ? 'Payment calendar' : 'Paid vs unpaid'}</Text><Text style={s.sub}>{view === 'calendar' ? 'Balances due week by week · delivery + credit days' : 'Issued POs by supplier · advances, balances, invoices'}</Text></View></View>
      <View style={s.tabs} testID="payments-board-tabs">{([['supplier', 'By supplier'], ['calendar', 'Calendar']] as const).map(([k, l]) => (
        <TouchableOpacity key={k} style={[s.tab, view === k && s.tabOn]} onPress={() => setView(k)} testID={`payments-board-tab-${k}`}><Text style={[s.tabTxt, view === k && s.tabTxtOn]}>{l}</Text></TouchableOpacity>))}</View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 10 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} tintColor={Colors.primary} />}>
        {view === 'calendar' ? <PaymentsCalendar key={refreshing ? 'r' : 'c'} /> : !d ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : err ? <Text style={s.err} testID="payments-board-error">{err}</Text> : <>
          <View style={s.totals} testID="payments-board-totals">
            <Line label="Advances paid" v={t.advances_paid} tone="#0F766E" />
            <Line label="Paid in total" v={t.paid} tone="#0F766E" />
            <Line label="Balance due" v={t.balance_due} tone="#B91C1C" />
            <Line label="Waiting approval / to pay" v={(t.awaiting_approval || 0) + (t.to_pay || 0)} tone="#B45309" />
            <Line label={`Invoices waiting (${t.invoices_waiting || 0})`} v={t.invoices_waiting_amount} />
          </View>
          {!d.rows.length ? <Text style={s.meta} testID="payments-board-empty">Nothing open — every issued PO is fully paid and no invoice is waiting.</Text> : d.rows.map((g, i) => <Supplier key={g.supplier + i} g={g} i={i} />)}
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary },
  err: { color: '#B91C1C', fontWeight: '700', marginTop: 20 },
  tabs: { flexDirection: 'row', gap: 6, paddingHorizontal: 14, paddingTop: 10 },
  tab: { paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  tabOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  tabTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  tabTxtOn: { color: '#fff' },
  totals: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 2 },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  name: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  small: { fontSize: 10.5, color: Colors.textSecondary },
  big: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  line: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 3 },
  lineLbl: { fontSize: 12.5, color: Colors.textSecondary },
  lineVal: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  po: { flexDirection: 'row', alignItems: 'center', gap: 8, borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8, marginTop: 8 },
  poNum: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  poBal: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
});
