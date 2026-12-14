/**
 * pt.306 — Procurement module home. pt.424 — a real in-app module (no portal links): Overview (my requisitions + spend),
 * Requests (every request I can see, filters + search) and Approvals (everything waiting on me).
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter, useFocusEffect } from 'expo-router';
import { useRefreshOnTabReturn } from '../../hooks/useRefreshOnReturn';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { MyRequisitionsCard } from '../../components/MyRequisitionsCard';
import { SpendCard } from '../../components/SpendCard';
import { AckChaseCard } from '../../components/AckChaseCard';
import { api } from '../../services/api';
import { Row, InboxRow, InboxItem, RequisitionRow, ActionModal, useRequisitionAction, openRequest, DONE_STATES, money, byName } from '../../components/procurement/shared';
import { DhText } from '../../components/Dirham';
import { PoApprovals, PoToApprove } from '../../components/procurement/PoApprovals';
import { PaymentApprovals, PayReq } from '../../components/procurement/PaymentApprovals';
import { DraftPoDates } from '../../components/procurement/DraftPoDates';
import { ApproveAllBar } from '../../components/procurement/ApproveAllBar';
import { SubscriptionsCard } from '../../components/procurement/SubscriptionsCard';

type Tab = 'overview' | 'requests' | 'approvals';
const FILTERS: [string, string][] = [['open', 'Open'], ['pending', 'Awaiting approval'], ['done', 'Approved & ordered'], ['draft', 'Drafts'], ['closed', 'Rejected / closed'], ['mine', 'Mine'], ['all', 'All']];
const PENDING = (s: string) => s.startsWith('pending_');
const matches = (r: Row, f: string) => f === 'open' ? !['rejected', 'cancelled', 'closed'].includes(r.status) : f === 'pending' ? PENDING(r.status) : f === 'done' ? DONE_STATES.includes(r.status) : f === 'draft' ? r.status === 'draft' : f === 'closed' ? ['rejected', 'cancelled', 'closed'].includes(r.status) : f === 'mine' ? r.is_mine : true;

type Inbox = { requisitions: InboxRow[]; invoices: any[]; pos_to_issue: any[]; to_convert: Row[]; lifecycle: (Row & { next_action: string; status_label: string; supply_kind?: string | null })[]; on_behalf: (Row & { waiting_on?: { name: string }[] })[]; pos_to_approve?: PoToApprove[]; payments_to_approve?: PayReq[]; payments_to_pay?: PayReq[]; payments_to_proof?: PayReq[]; count: number };
// pt.583 — Approvals tab: search + sort (supplier A–Z, amount, store) over every list
const SORTS: [string, string][] = [['oldest', 'Oldest first'], ['supplier', 'Supplier A–Z'], ['amount', 'Amount high → low'], ['store', 'Store']];
const supOf = (r: any): string => r.supplier_name || r.supplier?.name || r.selected_supplier_name || '';
const amtOf = (r: any) => Number(r.est_total ?? r.total ?? r.amount) || 0;
const textSort = (get: (r: any) => string) => (a: any, b: any) => { const x = get(a), y = get(b); return !x || !y ? (!x === !y ? 0 : !x ? 1 : -1) : x.localeCompare(y, 'en', { sensitivity: 'base' }); };
const arrange = <T,>(rows: T[] | undefined, q: string, by: string): T[] => {
  const n = q.trim().toLowerCase();
  const out = (rows || []).filter((r: any) => !n || [r.number, r.pr_number, r.po_number, supOf(r), r.branch, r.category_name, byName(r), r.prepared_by].filter(Boolean).join(' ').toLowerCase().includes(n));
  if (by === 'supplier') out.sort(textSort(supOf));
  else if (by === 'amount') out.sort((a, b) => amtOf(b) - amtOf(a));
  else if (by === 'store') out.sort(textSort((r: any) => String(r.branch || '')));
  return out;
};
const NEXT_LABEL: Record<string, string> = { goods_received: 'Confirm goods received', invoice_submitted: 'Record the supplier invoice', bill_cleared: 'Clear the bill' };

export default function ProcurementHome() {
  const { tab: tabParam } = useLocalSearchParams<{ tab?: string }>();
  const router = useRouter();
  const [tab, setTab] = useState<Tab>((['overview', 'requests', 'approvals'].includes(String(tabParam)) ? tabParam : 'overview') as Tab);
  useEffect(() => { if (tabParam && ['overview', 'requests', 'approvals'].includes(String(tabParam))) setTab(tabParam as Tab); }, [tabParam]);
  const [summary, setSummary] = useState<{ can_raise?: boolean; can_scan_quote?: boolean; inbox_count?: number; can_payments_board?: boolean; can_payment_board?: boolean; can_back_date_report?: boolean } | null>(null);
  const loadSummary = useCallback(async () => { try { setSummary((await api.get('/procurement/my-summary', { timeout: 20000 })).data); } catch { setSummary(null); } }, []);
  useFocusEffect(useCallback(() => { loadSummary(); }, [loadSummary]));

  return (
    <SafeAreaView style={styles.container} testID="procurement-screen">
      <View style={styles.header}>
        <BackButton testID="procurement-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Procurement</Text>
          <Text style={styles.headerSub}>Requests → approvals → purchase orders · budgets checked live</Text>
        </View>
        {summary?.can_scan_quote && (
          <TouchableOpacity style={[styles.newBtn, { backgroundColor: '#1F2937' }]} onPress={() => router.push('/procurement/quote-scan')} testID="procurement-scan-quote">
            <Ionicons name="scan-outline" size={15} color="#fff" /><Text style={styles.newTxt}>Scan quote</Text>
          </TouchableOpacity>
        )}
        {summary?.can_raise && (
          <TouchableOpacity style={styles.newBtn} onPress={() => router.push('/procurement/new-requisition')} testID="procurement-new">
            <Ionicons name="add" size={15} color="#fff" /><Text style={styles.newTxt}>New</Text>
          </TouchableOpacity>
        )}
      </View>
      <View style={styles.tabs}>
        {([['overview', 'Overview'], ['requests', 'Requests'], ['approvals', 'Approvals']] as [Tab, string][]).map(([k, lbl]) => (
          <TouchableOpacity key={k} onPress={() => setTab(k)} style={[styles.tab, tab === k && styles.tabOn]} testID={`procurement-tab-${k}`}>
            <Text style={[styles.tabTxt, tab === k && styles.tabTxtOn]}>{lbl}</Text>
            {k === 'approvals' && !!summary?.inbox_count && <View style={styles.badge} testID="procurement-approvals-badge"><Text style={styles.badgeTxt}>{summary.inbox_count}</Text></View>}
          </TouchableOpacity>
        ))}
      </View>
      {tab === 'overview' && (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
          <MyRequisitionsCard />
          <SubscriptionsCard />
          {summary?.can_payment_board && (
            <TouchableOpacity style={[styles.card, { borderColor: '#A7F3D0', backgroundColor: '#ECFDF5' }]} onPress={() => router.push('/procurement/payment-board')} testID="procurement-payment-board">
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                <Ionicons name="cash-outline" size={20} color="#0F766E" />
                <View style={{ flex: 1 }}><Text style={styles.cardTitle}>Payment board</Text><Text style={styles.note}>Payments to make (one-tap Mark paid), to approve and not asked yet</Text></View>
                <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
              </View>
            </TouchableOpacity>
          )}
          {summary?.can_payments_board && (
            <TouchableOpacity style={styles.card} onPress={() => router.push('/procurement/payments-board')} testID="procurement-payments-board">
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                <Ionicons name="wallet-outline" size={20} color={Colors.primary} />
                <View style={{ flex: 1 }}><Text style={styles.cardTitle}>Paid vs unpaid</Text><Text style={styles.note}>Advances paid, balances due and invoices waiting — by supplier</Text></View>
                <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
              </View>
            </TouchableOpacity>
          )}
          {summary?.can_back_date_report && (
            <TouchableOpacity style={styles.card} onPress={() => router.push('/procurement/back-dated')} testID="procurement-back-dated">
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                <Ionicons name="calendar-outline" size={20} color="#B45309" />
                <View style={{ flex: 1 }}><Text style={styles.cardTitle}>Back-dated POs</Text><Text style={styles.note}>Monthly list — who changed the PO date, how many days back and why</Text></View>
                <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
              </View>
            </TouchableOpacity>
          )}
          <AckChaseCard />
          <SpendCard />
          <TouchableOpacity style={styles.card} onPress={() => router.push('/procurement/followers')} testID="procurement-followers">
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <Ionicons name="eye-outline" size={20} color="#0F766E" />
              <View style={{ flex: 1 }}><Text style={styles.cardTitle}>Category followers</Text><Text style={styles.note}>Who sees every IT, Product and other request</Text></View>
              <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
            </View>
          </TouchableOpacity>
          <Text style={styles.note} testID="procurement-note">
            Staff hardware & software needs come through Helpdesk — IT hands them over to Procurement as a Purchase Request, and the requester's Line Manager approves the need first.
          </Text>
        </ScrollView>
      )}
      {tab === 'requests' && <RequestsTab />}
      {tab === 'approvals' && <ApprovalsTab onChanged={loadSummary} />}
    </SafeAreaView>
  );
}

function RequestsTab() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [err, setErr] = useState('');
  const [filter, setFilter] = useState('open');
  const [q, setQ] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setRows((await api.get('/procurement/requisitions', { params: { limit: 300 }, timeout: 25000 })).data.requisitions || []); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load requests'); setRows([]); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  useRefreshOnTabReturn(load);   // pt.644 — back to this tab after a change in the portal
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const hits = useMemo(() => {   // pt.570 — request + PO number, supplier, store, person, item, category, step
    const needle = q.trim().toLowerCase();
    return (rows || []).filter((r: any) => !needle || `${r.number} ${r.po_number || ''} ${r.po_supplier || ''} ${r.selected_supplier_name || ''} ${r.branch} ${byName(r)} ${r.lines_brief || ''} ${r.category_name || ''} ${r.status_label}`.toLowerCase().includes(needle));
  }, [rows, q]);
  const shown = useMemo(() => hits.filter((r) => matches(r, filter)), [hits, filter]);
  const elsewhere = q.trim() ? hits.length - shown.length : 0;
  const counts = useMemo(() => Object.fromEntries(FILTERS.map(([k]) => [k, (rows || []).filter((r) => matches(r, k)).length])), [rows]);
  const total = useMemo(() => shown.reduce((a, r) => a + (Number(r.est_total) || 0), 0), [shown]);
  return (
    <View style={{ flex: 1 }} testID="procurement-requests">
      <View style={styles.search}>
        <Ionicons name="search-outline" size={16} color={Colors.textSecondary} />
        <TextInput value={q} onChangeText={setQ} placeholder="Search request / PO number, supplier, store, person, item…" placeholderTextColor="#9CA3AF" style={styles.searchInput} testID="procurement-search" />
        {!!q && <TouchableOpacity onPress={() => setQ('')} testID="procurement-search-clear"><Ionicons name="close-circle" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips} style={{ flexGrow: 0 }}>
        {FILTERS.map(([k, lbl]) => (
          <TouchableOpacity key={k} onPress={() => setFilter(k)} style={[styles.chip, filter === k && styles.chipOn]} testID={`procurement-filter-${k}`}>
            <Text style={[styles.chipTxt, filter === k && { color: '#fff' }]}>{lbl}{rows ? ` · ${counts[k]}` : ''}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
      <ScrollView contentContainerStyle={{ padding: 14, paddingTop: 4, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        {!rows ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : err ? <Text style={styles.err} testID="procurement-requests-error">{err}</Text> : (
          <View style={styles.card}>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 2 }}>
              <Text style={styles.cardTitle} testID="procurement-requests-count">{shown.length} request{shown.length === 1 ? '' : 's'}</Text>
              <DhText style={styles.cardTotal} text={money(total)} />
            </View>
            {shown.length === 0 && <Text style={styles.empty} testID="procurement-requests-empty">{q ? 'Nothing matches your search in this tab.' : 'Nothing here.'}</Text>}
            {elsewhere > 0 && <TouchableOpacity onPress={() => setFilter('all')} testID="procurement-search-elsewhere"><Text style={styles.elsewhere}>{elsewhere} more in other tabs — show all</Text></TouchableOpacity>}
            {shown.map((r) => <RequisitionRow key={r.pr_id} r={r} testPrefix="pr-list" />)}
          </View>
        )}
      </ScrollView>
    </View>
  );
}

function ApprovalsTab({ onChanged }: { onChanged: () => void }) {
  const [d, setD] = useState<Inbox | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [bulkMsg, setBulkMsg] = useState('');   // pt.569 — Approve all result, kept above the lists while they reload
  const [q, setQ] = useState('');
  const [sortBy, setSortBy] = useState('oldest');
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/approvals/inbox', { timeout: 25000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load your approvals'); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  useRefreshOnTabReturn(load);   // pt.644 — back to this tab after a change in the portal
  const act = useRequisitionAction(async () => { await load(); onChanged(); });
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const v = useMemo(() => (d ? { ...d, requisitions: arrange(d.requisitions, q, sortBy), pos_to_approve: arrange(d.pos_to_approve, q, sortBy), payments_to_approve: arrange(d.payments_to_approve, q, sortBy),
    payments_to_pay: arrange(d.payments_to_pay, q, sortBy), payments_to_proof: arrange(d.payments_to_proof, q, sortBy), to_convert: arrange(d.to_convert, q, sortBy), lifecycle: arrange(d.lifecycle, q, sortBy), on_behalf: arrange(d.on_behalf, q, sortBy) } : null), [d, q, sortBy]);
  if (!d && !err) return <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} />;
  const desk = (d?.pos_to_issue.length || 0) + (d?.invoices.length || 0);
  const bulk = async (m: string) => { setBulkMsg(m); await load(); onChanged(); };
  return (
    <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />} testID="procurement-approvals">
      {!!err && <Text style={styles.err}>{err}</Text>}
      {d && v && (
        <>
          {d.count > 0 && (
            <View testID="procurement-approvals-tools">
              <View style={[styles.search, { margin: 0, marginBottom: 8 }]}>
                <Ionicons name="search-outline" size={16} color={Colors.textSecondary} />
                <TextInput value={q} onChangeText={setQ} placeholder="Search supplier, number, store, person…" placeholderTextColor="#9CA3AF" style={styles.searchInput} testID="approvals-search" />
                {!!q && <TouchableOpacity onPress={() => setQ('')} testID="approvals-search-clear"><Ionicons name="close-circle" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
              </View>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={[styles.chips, { paddingHorizontal: 0, paddingBottom: 0 }]} style={{ flexGrow: 0 }}>
                {SORTS.map(([k, lbl]) => (
                  <TouchableOpacity key={k} onPress={() => setSortBy(k)} style={[styles.chip, sortBy === k && styles.chipOn]} testID={`approvals-sort-${k}`}>
                    <Text style={[styles.chipTxt, sortBy === k && { color: '#fff' }]}>{lbl}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
            </View>
          )}
          {!!bulkMsg && (
            <TouchableOpacity style={styles.bulkMsg} onPress={() => setBulkMsg('')} testID="procurement-bulk-msg">
              <Ionicons name="checkmark-circle" size={16} color="#047857" /><Text style={styles.bulkMsgTxt}>{bulkMsg}</Text>
            </TouchableOpacity>
          )}
          <DraftPoDates refresh={d} />
          <PoApprovals rows={v.pos_to_approve || []} canPoDocs={!!(d as any).can_po_docs} onDone={async () => { await load(); onChanged(); }} onBulk={bulk} />
          <PaymentApprovals toApprove={v.payments_to_approve || []} toPay={v.payments_to_pay || []} toProof={v.payments_to_proof || []} onDone={async () => { await load(); onChanged(); }} onBulk={bulk} />
          <View style={[styles.card, { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' }]} testID="procurement-inbox">
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <Ionicons name="alert-circle" size={16} color="#92400E" />
              <Text style={[styles.cardTitle, { color: '#92400E', flex: 1 }]} testID="procurement-inbox-count">{v.requisitions.length ? `${v.requisitions.length} request${v.requisitions.length === 1 ? '' : 's'} waiting for your decision` : q.trim() && d.requisitions.length ? `No request matches “${q.trim()}”` : 'Nothing waiting for your decision'}</Text>
            </View>
            <ApproveAllBar kind="requisitions" items={v.requisitions.map((r) => ({ id: r.pr_id, number: r.number, sub: `${r.supplier_name ? r.supplier_name + ' · ' : ''}${r.branch} · ${byName(r)}` }))} onDone={bulk} />
            {v.requisitions.map((r) => <InboxItem key={r.pr_id} row={r} busy={act.busy === r.pr_id} onAct={(a) => act.startAction(r, a)} testPrefix="pr-inbox" />)}
          </View>
          {v.to_convert.length > 0 && (
            <View style={styles.card} testID="procurement-to-convert">
              <Text style={styles.cardTitle}>{v.to_convert.length} approved — ready for a purchase order</Text>
              <Text style={styles.sub}>You raise the PO for these categories. Open the request to see the approved lines and the supplier quotes.</Text>
              {v.to_convert.map((r) => <RequisitionRow key={r.pr_id} r={{ ...r, status_label: r.status_label || 'Approved — ready for PO', is_mine: !!r.is_mine, steps: r.steps || [] }} testPrefix="pr-convert" showSupplier />)}
            </View>
          )}
          {v.lifecycle.length > 0 && (
            <View style={styles.card} testID="procurement-lifecycle">
              <Text style={styles.cardTitle}>{v.lifecycle.length} after approval — your next step</Text>
              {v.lifecycle.map((r) => (
                <TouchableOpacity key={r.pr_id} style={styles.lifeRow} onPress={() => openRequest(r.pr_id)} testID={`pr-life-${r.number}`}>
                  <View style={{ flex: 1 }}><Text style={styles.lifeNum}>{r.number} <Text style={styles.sub}>· {r.branch}{r.supplier_name ? ` · ${r.supplier_name}` : ''}</Text></Text><Text style={styles.sub}>{r.status_label} → <Text style={{ fontWeight: '800', color: '#0F766E' }}>{r.next_action === 'goods_received' && r.supply_kind === 'service' ? 'Confirm service received' : NEXT_LABEL[r.next_action] || r.next_action}</Text></Text></View>
                  <Ionicons name="chevron-forward" size={14} color={Colors.textSecondary} />
                </TouchableOpacity>
              ))}
            </View>
          )}
          {v.on_behalf.length > 0 && (
            <View style={styles.card} testID="procurement-on-behalf">
              <Text style={styles.cardTitle}>{v.on_behalf.length} waiting on someone else</Text>
              <Text style={styles.sub}>As an admin you can approve on their behalf from inside the request.</Text>
              {v.on_behalf.map((r) => <RequisitionRow key={r.pr_id} r={{ ...r, status_label: r.waiting_on?.length ? `Waiting on ${r.waiting_on.map((w) => w.name).join(', ')}` : r.status_label || r.stage_label || '', is_mine: !!r.is_mine, steps: r.steps || [] }} testPrefix="pr-behalf" showSupplier />)}
            </View>
          )}
          {desk > 0 && (
            <Text style={styles.note} testID="procurement-desk-note">{d.pos_to_issue.length ? `${d.pos_to_issue.length} purchase order${d.pos_to_issue.length === 1 ? '' : 's'} to issue` : ''}{d.pos_to_issue.length && d.invoices.length ? ' · ' : ''}{d.invoices.length ? `${d.invoices.length} supplier invoice${d.invoices.length === 1 ? '' : 's'} to approve` : ''} — handled from the Procurement desk.</Text>
          )}
        </>
      )}
      <ActionModal a={act} testPrefix="pr-inbox" />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  bulkMsg: { flexDirection: 'row', alignItems: 'center', gap: 6, padding: 10, borderRadius: 10, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0' },
  bulkMsgTxt: { flex: 1, fontSize: 12.5, fontWeight: '700', color: '#047857' },
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: Colors.primary, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  newTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  tabs: { flexDirection: 'row', backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  tab: { flex: 1, flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 6, paddingVertical: 11, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabOn: { borderBottomColor: '#0F766E' },
  tabTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  tabTxtOn: { color: '#0F766E' },
  badge: { backgroundColor: '#DC2626', borderRadius: 999, minWidth: 18, height: 18, paddingHorizontal: 5, alignItems: 'center', justifyContent: 'center' },
  badgeTxt: { color: '#fff', fontSize: 10.5, fontWeight: '800' },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, margin: 14, marginBottom: 8, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 12, paddingVertical: 8 },
  searchInput: { flex: 1, fontSize: 13.5, color: Colors.textPrimary, padding: 0 },
  elsewhere: { fontSize: 12.5, fontWeight: '800', color: Colors.primary, paddingVertical: 8 },
  chips: { paddingHorizontal: 14, gap: 6, paddingBottom: 8 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#0F766E', borderColor: '#0F766E' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  cardTitle: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  cardTotal: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, paddingVertical: 14, textAlign: 'center' },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600', padding: 14 },
  note: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, paddingHorizontal: 4 },
  lifeRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  lifeNum: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
});
