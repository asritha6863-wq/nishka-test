/**
 * pt.646 — Subscriptions in the app: the list, the one-tap bill, and what each one cost month by month.
 * pt.647 — add / edit on the phone too (subscription-form.tsx); pausing and ending stay in the Procurement portal.
 */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { DhText } from '../../components/Dirham';
import { api } from '../../services/api';
import { openRequest } from '../../components/procurement/shared';
import { SubscriptionSpend } from '../../components/procurement/SubscriptionSpend';

interface Bill { pr_id: string; number: string; status: string }
interface Sub {
  sub_id: string; number: string; name: string; supplier_name?: string; amount_incl_vat: number; currency: string; branch?: string; bill_day: number; mode: string; mode_label: string;
  frequency: string; frequency_label: string; per: string; state: string; month_label: string; period_label: string; bill?: Bill | null; due_date: string; next_date: string;
  first_month_label: string; ended_at?: string | null; owner?: { name?: string }; invoices_waiting?: number; can_raise: boolean; can_edit?: boolean;
}
interface Data { month_label: string; subscriptions: Sub[]; can_manage_all: boolean; invoice_mailbox?: string; totals: { running: number; monthly_aed: number; yearly_aed: number; due: number; seller_missing: number } }

const amt = (n: number, cur = 'AED') => `${cur} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const dmy = (iso?: string | null) => (iso && iso.length >= 10 ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');
const words = (st?: string) => (st || '').replace(/_/g, ' ');
const what = (s: Sub) => (s.frequency === 'monthly' ? `${s.month_label.split(' ')[0]} bill` : `Bill for ${s.period_label}`);

function stateLine(s: Sub): { text: string; color: string } {
  switch (s.state) {
    case 'ended': return { text: `Ended ${dmy(s.ended_at)}`, color: '#64748B' };
    case 'seller_missing': return { text: 'No bill is raised until the seller is added — tap Edit and add the company it is paid to', color: '#B45309' };
    case 'paused': return { text: 'Paused — no bill is raised', color: '#64748B' };
    case 'raised': return { text: `${what(s)} raised · next bill ${dmy(s.next_date)}`, color: '#047857' };
    case 'retry': return { text: `${what(s)} was ${words(s.bill?.status)} — raise it again if it is still to be paid`, color: '#B91C1C' };
    case 'starts_later': return { text: `Starts ${s.first_month_label} · first bill ${dmy(s.next_date)}`, color: '#64748B' };
    case 'due': return { text: `${what(s)} due since ${dmy(s.due_date)}${s.mode === 'auto' ? ' — raises by itself at the next hourly check' : ''}`, color: '#B91C1C' };
    default: return { text: `Next bill ${dmy(s.next_date)}`, color: '#475569' };
  }
}

function SubCard({ s, busy, onRaise, onEdit }: { s: Sub; busy: boolean; onRaise: (s: Sub) => void; onEdit: (s: Sub) => void }) {
  const line = stateLine(s);
  const urgent = s.state === 'due' || s.state === 'retry';
  return (
    <View style={[styles.card, (s.state === 'ended' || s.state === 'paused') && { opacity: 0.7 }]} testID={`sub-card-${s.sub_id}`}>
      <View style={styles.rowTop}>
        <View style={{ flex: 1 }}>
          <Text style={styles.name} testID={`sub-name-${s.sub_id}`}>{s.name} <Text style={styles.num}>{s.number}</Text></Text>
          {s.supplier_name ? <Text style={styles.sub}>paid to <Text style={{ fontWeight: '800', color: Colors.textPrimary }}>{s.supplier_name}</Text></Text>
            : <Text style={[styles.sub, { color: '#B45309', fontWeight: '800' }]}>Seller not added yet</Text>}
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <DhText style={styles.amount} testID={`sub-amount-${s.sub_id}`} text={amt(s.amount_incl_vat, s.currency)} />
          <Text style={styles.sub}>{s.per}</Text>
        </View>
      </View>
      <View style={styles.pills}>
        <View style={styles.pill}><Text style={styles.pillTxt}>{s.frequency_label}</Text></View>
        <View style={styles.pill}><Text style={styles.pillTxt}>Bill day {s.bill_day}</Text></View>
        <View style={[styles.pill, s.mode === 'auto' && { backgroundColor: '#E0F2FE' }]}><Text style={[styles.pillTxt, s.mode === 'auto' && { color: '#0F6E9E' }]}>{s.mode_label}</Text></View>
        {!!s.branch && <View style={styles.pill}><Text style={styles.pillTxt}>{s.branch}</Text></View>}
        {!!s.owner?.name && <View style={styles.pill}><Text style={styles.pillTxt}>{s.owner.name}</Text></View>}
      </View>
      <Text style={[styles.state, { color: line.color }]} testID={`sub-state-${s.sub_id}`}>{line.text}</Text>
      {!!s.invoices_waiting && <Text style={styles.waiting} testID={`sub-waiting-${s.sub_id}`}>{s.invoices_waiting} forwarded invoice{s.invoices_waiting === 1 ? '' : 's'} kept — attached by itself when the bill is raised</Text>}
      <View style={styles.actions}>
        {!!s.can_edit && !s.ended_at && (
          <TouchableOpacity style={styles.billBtn} onPress={() => onEdit(s)} testID={`sub-edit-${s.sub_id}`}>
            <Ionicons name="create-outline" size={14} color="#475569" /><Text style={[styles.billTxt, { color: '#475569' }]}>Edit</Text>
          </TouchableOpacity>
        )}
        {!!s.bill && (
          <TouchableOpacity style={styles.billBtn} onPress={() => openRequest(s.bill!.pr_id)} testID={`sub-bill-${s.sub_id}`}>
            <Ionicons name="document-text-outline" size={14} color={Colors.primary} /><Text style={styles.billTxt}>{s.bill.number} · {words(s.bill.status)}</Text>
          </TouchableOpacity>
        )}
        {s.can_raise && (
          <TouchableOpacity style={[styles.raiseBtn, !urgent && styles.raiseGhost]} disabled={busy} onPress={() => onRaise(s)} testID={`sub-raise-${s.sub_id}`}>
            {busy ? <ActivityIndicator size="small" color={urgent ? '#fff' : '#0F766E'} /> : (
              <><Ionicons name="flash" size={13} color={urgent ? '#fff' : '#0F766E'} /><Text style={[styles.raiseTxt, !urgent && { color: '#0F766E' }]}>{s.state === 'retry' ? 'Raise again' : urgent ? `Raise ${s.month_label.split(' ')[0]} bill` : 'Raise now'}</Text></>
            )}
          </TouchableOpacity>
        )}
      </View>
    </View>
  );
}

export default function SubscriptionsScreen() {
  const router = useRouter();
  const [tab, setTab] = useState<'list' | 'spend'>('list');
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string; pr_id?: string } | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [raisedN, setRaisedN] = useState(0);
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/subscriptions', { timeout: 25000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the subscriptions'); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const raise = async (s: Sub) => {
    setBusy(s.sub_id); setMsg(null);
    try {
      const r = (await api.post(`/procurement/subscriptions/${s.sub_id}/raise`, {}, { timeout: 60000 })).data;
      setMsg({ ok: true, text: `${r.number} raised — the bill for ${s.name} is with the approvers. Tap to open it.`, pr_id: r.pr_id });
      setRaisedN((n) => n + 1);
    } catch (e: any) { setMsg({ ok: false, text: e?.response?.data?.detail || 'Could not raise the bill' }); }
    await load(); setBusy(null);
  };
  const t = d?.totals;
  return (
    <SafeAreaView style={styles.container} testID="subscriptions-screen">
      <View style={styles.header}>
        <BackButton testID="subscriptions-back" />
        <View style={{ flex: 1 }}><Text style={styles.headerTitle}>Subscriptions</Text><Text style={styles.headerSub}>Apps and services paid regularly · raise the bill with one tap</Text></View>
        <TouchableOpacity style={styles.addBtn} onPress={() => router.push('/procurement/subscription-form' as any)} testID="subscriptions-add">
          <Ionicons name="add" size={16} color="#fff" /><Text style={styles.addTxt}>Add</Text>
        </TouchableOpacity>
      </View>
      <View style={styles.tabs}>
        {([['list', 'Subscriptions'], ['spend', 'Spend by month']] as ['list' | 'spend', string][]).map(([k, lbl]) => (
          <TouchableOpacity key={k} style={[styles.tab, tab === k && styles.tabOn]} onPress={() => setTab(k)} testID={`subscriptions-tab-${k}`}><Text style={[styles.tabTxt, tab === k && styles.tabTxtOn]}>{lbl}</Text></TouchableOpacity>
        ))}
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(); setRaisedN((n) => n + 1); setRefreshing(false); }} tintColor={Colors.primary} />}>
        {!!err && <Text style={styles.err} testID="subscriptions-error">{err}</Text>}
        {!d && !err && <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />}
        {tab === 'spend' && !!d && <SubscriptionSpend refreshKey={raisedN} />}
        {tab === 'list' && !!d && !!t && (
          <>
            <View style={styles.totals} testID="subscriptions-totals">
              <View style={{ flex: 1 }}>
                <Text style={styles.eyebrow}>{t.running} RUNNING{d.can_manage_all ? ' · COMPANY' : ' · IN YOUR NAME'}</Text>
                <DhText style={styles.total} testID="subscriptions-monthly" text={amt(t.monthly_aed)} />
                <DhText style={styles.sub} text={`a month · ${amt(t.yearly_aed)} a year`} />
              </View>
              <View style={[styles.dueBox, t.due ? { backgroundColor: '#FEF2F2', borderColor: '#FCA5A5' } : null]}>
                <Text style={[styles.dueN, t.due ? { color: '#B91C1C' } : null]} testID="subscriptions-due">{t.due}</Text>
                <Text style={styles.dueLbl}>{t.due === 1 ? 'bill' : 'bills'} to raise</Text>
              </View>
            </View>
            {!!msg && (
              <TouchableOpacity style={[styles.msg, !msg.ok && { backgroundColor: '#FEF2F2', borderColor: '#FCA5A5' }]} disabled={!msg.pr_id} onPress={() => msg.pr_id && openRequest(msg.pr_id)} testID="subscriptions-msg">
                <Ionicons name={msg.ok ? 'checkmark-circle' : 'alert-circle'} size={16} color={msg.ok ? '#047857' : '#B91C1C'} /><Text style={[styles.msgTxt, !msg.ok && { color: '#B91C1C' }]}>{msg.text}</Text>
              </TouchableOpacity>
            )}
            {!d.subscriptions.length && <Text style={styles.empty} testID="subscriptions-empty">No subscriptions yet. Tap Add and list each app or service once — Canva, ChatGPT, Zoom, a domain.</Text>}
            {d.subscriptions.map((s) => <SubCard key={s.sub_id} s={s} busy={busy === s.sub_id} onRaise={raise} onEdit={(x) => router.push(`/procurement/subscription-form?id=${x.sub_id}` as any)} />)}
            {!!d.invoice_mailbox && !!d.subscriptions.length && (
              <View style={styles.hint} testID="subscriptions-invoice-hint">
                <Ionicons name="mail-outline" size={16} color="#0F6E9E" />
                <Text style={styles.hintTxt}>Got the seller's invoice by e-mail? Forward it to <Text style={{ fontWeight: '800' }}>{d.invoice_mailbox}</Text> with the subscription's number in the subject — it attaches itself to the bill.</Text>
              </View>
            )}
            <Text style={styles.note}>To pause or end a subscription, use the Procurement portal → Subscriptions.</Text>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  addBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#0F766E', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  addTxt: { color: '#fff', fontSize: 12.5, fontWeight: '800' },
  tabs: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  tab: { flex: 1, alignItems: 'center', paddingVertical: 11, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabOn: { borderBottomColor: '#0F766E' },
  tabTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  tabTxtOn: { color: '#0F766E' },
  totals: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: Colors.cardBackground, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14 },
  eyebrow: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 0.8, marginBottom: 4 },
  total: { fontSize: 22, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  dueBox: { alignItems: 'center', borderRadius: 12, borderWidth: 1, borderColor: '#A7F3D0', backgroundColor: '#ECFDF5', paddingHorizontal: 14, paddingVertical: 8 },
  dueN: { fontSize: 20, fontWeight: '900', color: '#047857' },
  dueLbl: { fontSize: 10.5, fontWeight: '700', color: Colors.textSecondary },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  rowTop: { flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  name: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  num: { fontSize: 10.5, fontWeight: '600', color: '#94A3B8' },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  amount: { fontSize: 14, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  pills: { flexDirection: 'row', flexWrap: 'wrap', gap: 5, marginTop: 8 },
  pill: { backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  pillTxt: { fontSize: 10.5, fontWeight: '700', color: '#475569' },
  state: { fontSize: 12, fontWeight: '700', marginTop: 9, lineHeight: 17 },
  waiting: { fontSize: 11.5, color: '#0F6E9E', fontWeight: '700', marginTop: 4 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginTop: 10 },
  billBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 6 },
  billTxt: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  raiseBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, backgroundColor: '#0F766E', borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9, minWidth: 110, marginLeft: 'auto' },
  raiseGhost: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#99F6E4' },
  raiseTxt: { color: '#fff', fontSize: 12.5, fontWeight: '800' },
  msg: { flexDirection: 'row', alignItems: 'center', gap: 6, padding: 10, borderRadius: 10, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0' },
  msgTxt: { flex: 1, fontSize: 12.5, fontWeight: '700', color: '#047857' },
  hint: { flexDirection: 'row', gap: 8, padding: 12, borderRadius: 12, backgroundColor: '#F0F9FF', borderWidth: 1, borderColor: '#BAE6FD' },
  hintTxt: { flex: 1, fontSize: 12, color: '#0C4A6E', lineHeight: 17 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, paddingVertical: 20, textAlign: 'center' },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600' },
  note: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16, paddingHorizontal: 4 },
});
