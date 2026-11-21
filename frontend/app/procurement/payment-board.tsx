/** pt.568 — Payment board on the phone (Accounts — Bimal): approved payments to make with a one-tap 'Mark paid', paid ones still missing
 * the reference + slip, what waits for the Finance head's approval and issued POs nobody has asked to pay. Same data as the desk page. */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { DhText } from '../../components/Dirham';
import { openRequest, ddmmyyyy } from '../../components/procurement/shared';
import { PaymentApprovals, PayReq } from '../../components/procurement/PaymentApprovals';

const aed = (n: number, cur?: string) => `${cur || 'AED'} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
type Row = PayReq & { pr_id?: string; level?: string };
type Unasked = { po_id: string; pr_id?: string; number: string; supplier: string; branch: string; total_aed: number; issued_wd: number; requested_by?: { name?: string }; payment_due_date?: string; due_in_days?: number | null };
type Tot = { count: number; aed: number };
type Board = { to_pay: Row[]; to_approve: Row[]; proof_pending: Row[]; unasked: Unasked[]; can_pay: boolean; approver_names: string[]; payer_names: string[]; amber_wd: number; red_wd: number;
  totals: { to_pay: Tot; to_approve: Tot; proof_pending: Tot; unasked: Tot; oldest_wd: number } };

const tone = (wd: number, d: Board) => (wd >= d.red_wd ? '#B91C1C' : wd >= d.amber_wd ? '#B45309' : '#0F766E');

function Stat({ label, t, color, testID }: { label: string; t: Tot; color: string; testID: string }) {
  return (
    <View style={s.stat} testID={testID}>
      <Text style={[s.statN, { color }]}>{t.count}</Text><Text style={s.statL}>{label}</Text><DhText style={s.statA} text={aed(t.aed)} />
    </View>
  );
}

function Line({ title, sub, right, wd, d, onPress, testID }: { title: string; sub: string; right: string; wd?: number; d: Board; onPress?: () => void; testID: string }) {
  return (
    <TouchableOpacity style={s.line} onPress={onPress} disabled={!onPress} testID={testID}>
      <View style={{ flex: 1 }}><Text style={s.lineT}>{title}</Text><Text style={s.meta} numberOfLines={2}>{sub}</Text></View>
      <View style={{ alignItems: 'flex-end' }}>
        <DhText style={s.lineA} text={right} />
        {typeof wd === 'number' && <Text style={[s.pill, { color: tone(wd, d), borderColor: tone(wd, d) }]}>{wd} wd</Text>}
      </View>
    </TouchableOpacity>
  );
}

function Section({ title, children, testID }: { title: string; children: React.ReactNode; testID: string }) {
  return <View style={s.card} testID={testID}><Text style={s.cardT}>{title}</Text>{children}</View>;
}

export default function PaymentBoardScreen() {
  const [d, setD] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/payments/waiting', { timeout: 30000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the payment board'); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const approver = d?.approver_names?.join(', ') || 'the Finance head';
  const payer = d?.payer_names?.join(', ') || 'Accounts';
  return (
    <SafeAreaView style={s.container} testID="payment-board-screen">
      <View style={s.header}><BackButton testID="payment-board-back" /><View style={{ flex: 1 }}><Text style={s.title}>Payment board</Text><Text style={s.sub}>Supplier payments — to make, to approve and not asked yet</Text></View></View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRefreshing(false); }} tintColor={Colors.primary} />}>
        {err ? <Text style={s.err} testID="payment-board-error">{err}</Text> : !d ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : <>
          <View style={s.stats} testID="payment-board-stats">
            <Stat label="To pay" t={d.totals.to_pay} color="#0F766E" testID="payment-board-stat-to-pay" />
            <Stat label="To approve" t={d.totals.to_approve} color="#B45309" testID="payment-board-stat-to-approve" />
            <Stat label="Slip to add" t={d.totals.proof_pending} color="#92400E" testID="payment-board-stat-proof" />
            <Stat label="Not asked" t={d.totals.unasked} color={Colors.textSecondary} testID="payment-board-stat-unasked" />
          </View>
          {d.totals.oldest_wd >= d.red_wd && <Text style={s.late} testID="payment-board-late"><Ionicons name="alert-circle" size={13} color="#B91C1C" /> Oldest payment has waited {d.totals.oldest_wd} working days — Javeed gets the daily late list.</Text>}
          {d.can_pay
            ? <PaymentApprovals toApprove={[]} toPay={d.to_pay} toProof={d.proof_pending} onDone={load} />
            : d.to_pay.length > 0 && <Section title={`Approved — ${payer} to pay · ${d.to_pay.length}`} testID="payment-board-to-pay">
              {d.to_pay.map((r) => <Line key={r.req_id} d={d} title={`${r.number} · ${r.supplier_name}`} sub={`${r.po_number} · asked by ${r.requested_by?.name || '—'}`} right={aed(r.amount, r.currency)} wd={r.waiting_wd} onPress={r.pr_id ? () => openRequest(r.pr_id!) : undefined} testID={`payment-board-pay-${r.number}`} />)}
            </Section>}
          {d.can_pay && !d.to_pay.length && !d.proof_pending.length && <Text style={s.meta} testID="payment-board-nothing-to-pay">Nothing to pay right now — every approved payment is recorded.</Text>}
          <Section title={`Waiting for ${approver}'s approval · ${d.to_approve.length}`} testID="payment-board-to-approve">
            {!d.to_approve.length ? <Text style={s.meta}>Nothing waiting for approval.</Text>
              : d.to_approve.map((r) => <Line key={r.req_id} d={d} title={`${r.number} · ${r.supplier_name}`} sub={`${r.po_number} · asked by ${r.requested_by?.name || '—'}${r.requested_at ? ` · ${ddmmyyyy(r.requested_at)}` : ''}`} right={aed(r.amount, r.currency)} wd={r.waiting_wd} onPress={r.pr_id ? () => openRequest(r.pr_id!) : undefined} testID={`payment-board-approve-${r.number}`} />)}
          </Section>
          <Section title={`Issued — nobody has asked for payment · ${d.unasked.length}`} testID="payment-board-unasked">
            {!d.unasked.length ? <Text style={s.meta}>Every issued PO has a payment request.</Text>
              : d.unasked.map((p) => <Line key={p.po_id} d={d} title={`${p.number} · ${p.supplier}`} sub={`${p.requested_by?.name || '—'} · issued ${p.issued_wd} wd ago${p.payment_due_date ? ` · due ${ddmmyyyy(p.payment_due_date)}` : ' · no due date'}`} right={aed(p.total_aed)} onPress={p.pr_id ? () => openRequest(p.pr_id!) : undefined} testID={`payment-board-unasked-${p.number}`} />)}
          </Section>
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary },
  err: { color: '#B91C1C', fontWeight: '700', marginTop: 20 },
  stats: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  stat: { flexGrow: 1, flexBasis: '45%', backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10 },
  statN: { fontSize: 22, fontWeight: '800' },
  statL: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  statA: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 2 },
  late: { fontSize: 12, fontWeight: '700', color: '#B91C1C' },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  cardT: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary, marginBottom: 2 },
  line: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  lineT: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  lineA: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  pill: { fontSize: 10.5, fontWeight: '800', borderWidth: 1, borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, marginTop: 3 },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
});
