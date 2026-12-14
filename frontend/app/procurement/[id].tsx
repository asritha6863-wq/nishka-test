/** pt.424 — Request detail inside the app: status, lines, budget, approval chain & history, attachments, PO / invoice summary, and
 *  Approve / Return / Reject (+ hand back to IT) for the person whose step it is. Replaces the "open in the portal" link. */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Platform, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, router } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { DhText } from '../../components/Dirham';
import { CommentsCard } from '../../components/procurement/CommentsCard';
import { GrnList } from '../../components/procurement/GrnList';
import { PoDateSheet } from '../../components/procurement/PoDateSheet';
import { ResendApprovalCard } from '../../components/procurement/ResendApprovalCard';
import { BudgetMoveCard, BudgetChoice, BudgetMoved } from '../../components/procurement/BudgetMoveCard';  // pt.630
import { ApproverTold } from '../../components/tickets/ApproverTold';  // pt.626 — what the approvers of this step were sent
import { QuoteToPoCard } from '../../components/procurement/QuoteToPoCard';
import { Chain, ACTION_META, Action, InboxRow, ActionModal, useRequisitionAction, money, ddmmyyyy, DONE_STATES, Step, forName } from '../../components/procurement/shared';

type Line = { line_id: string; description: string; qty: number; unit?: string; est_unit_price?: number; est_total?: number; item_id?: string | null; price_is_total?: boolean; gross_weight?: number | null; net_weight?: number | null; brand?: string; model?: string; ornament_text?: string; list_price?: number | null; discount?: number | null };
type Approval = { stage: string; stage_label: string; action: string; by: { name: string; employee_id?: string }; at: string; note?: string; on_behalf?: boolean };
type PR = {
  pr_id: string; number: string; branch: string; department?: string; for_department?: string; status: string; status_label: string; stage_label: string; type_label: string; request_type?: string;
  requested_by: { name: string; employee_id: string }; for_employee?: string | { name?: string; employee_id?: string } | null; needed_by?: string | null; priority?: string; justification?: string; lines: Line[]; est_total: number;
  approvals: Approval[]; steps: Step[]; can_act: boolean; acting_on_behalf?: boolean; is_owner: boolean; waiting_on: { name: string }[]; head_step?: { label: string; text: string[] } | null; category_name?: string; category_owners?: { name: string }[];
  budget?: { headline?: string; over?: boolean } | null; attachments?: { file_id: string; name: string; size?: number }[]; quotations?: { quote_id: string; supplier_name?: string; total?: number; currency?: string; quote_ref?: string; selected?: boolean; is_selected?: boolean; vs_approved?: { state: string; text: string } | null }[];
  can_scan_quote?: boolean; po_ready?: boolean; approved_est_total?: number | null;
  po?: { po_id?: string; number?: string; status?: string; total?: number; supplier?: { name?: string }; expected_delivery?: string; can_receive?: boolean; can_set_po_date?: boolean; po_date?: string | null; po_date_reason?: string; created_at?: string; version?: number; po_date_resend?: boolean; po_date_limit?: { days?: number; from?: string; earliest?: string; note?: string }; approval_wait?: { name: string; label: string; can_resend: boolean; resent?: { at?: string; by_name?: string } | null } | null; approval_resent?: { at?: string; by_name?: string } | null } | null; external_po?: { po_number?: string; supplier_name?: string; total?: number; expected_delivery?: string } | null;
  invoice?: { inv_number?: string; status?: string; total?: number } | null; ticket_number?: string | null; ticket_id?: string | null; setup_tickets?: { ticket_id: string; ticket_number: string; kind_label?: string }[];
  is_aging?: boolean; aging_days?: number; over_budget?: boolean; submitted_at?: string; created_at?: string; po_issuers?: { name: string }[]; post_approval?: Record<string, boolean>;
  supply_kind?: string | null; po_pay?: { locked?: string | null } | null; currency?: string; fx_text?: string; est_total_fc?: number; vat_applies?: boolean; est_subtotal?: number; est_subtotal_fc?: number; est_vat?: number; est_vat_fc?: number; est_vat_pct?: number; payment_condition?: string; with_weights?: boolean;  // pt.544
  company_seal?: boolean; po_date_preset?: { po_date: string; reason?: string } | null;  // pt.552
  can_resend_approval?: boolean; approval_resent?: { at?: string; by_name?: string; stage?: string } | null;  // pt.572
  budget_name?: string; can_move_budget?: boolean; budget_choices?: BudgetChoice[]; budget_moved?: BudgetMoved; budget_category_id?: string | null;  // pt.630
};
const grams = (v?: number | null) => (v == null ? '—' : `${Number(v).toLocaleString('en-AE', { maximumFractionDigits: 3 })} g`);
const ACTION_WORD: Record<string, string> = { approved: 'approved', rejected: 'rejected', returned: 'returned for changes', submitted: 'submitted', 'handed-back': 'handed back to IT', issued: 'issued' };
const dt = (iso?: string) => { if (!iso) return ''; const d = new Date(iso); const p = (n: number) => (n < 10 ? '0' : '') + n; return isNaN(d.getTime()) ? '' : `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`; };

export default function RequisitionDetail() {
  const { id, act: actParam } = useLocalSearchParams<{ id: string; act?: string }>();
  const { user, isLoading } = useAuthStore();
  const [pr, setPr] = useState<PR | null>(null);
  const [poDateOpen, setPoDateOpen] = useState(false);   // pt.546
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setPr((await api.get(`/procurement/requisitions/${id}`, { timeout: 25000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.status === 403 ? 'This request is not in your scope.' : e?.response?.data?.detail || 'Could not load the request'); }
  }, [id]);
  // pt.425 — alert links land here: signed out → login first, then straight back to this request
  useEffect(() => {
    if (isLoading) return;
    if (!user?.employee_id) { AsyncStorage.setItem('post_login_route', `/procurement/${id}${actParam ? `?act=${actParam}` : ''}`).finally(() => router.replace('/login' as any)); return; }
    load();
  }, [isLoading, user?.employee_id, load, id, actParam]);
  const act = useRequisitionAction(load);
  const autoOpened = useRef(false);
  useEffect(() => {  // ?act=approve|return|reject pre-opens the dialog when it is this person's step
    if (autoOpened.current || !pr || !pr.can_act || !actParam || !(actParam in ACTION_META)) return;
    autoOpened.current = true;
    act.startAction(asRow(pr), actParam as Action);
  }, [pr, actParam]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [submitting, setSubmitting] = useState(false);
  const [submitErr, setSubmitErr] = useState('');
  const submitDraft = useCallback(async () => {
    if (!pr) return;
    const ok = Platform.OS === 'web' ? window.confirm(`Send ${pr.number} for approval?`) : await new Promise<boolean>((res) => Alert.alert('Submit for approval', `Send ${pr.number} for approval?`, [{ text: 'Cancel', style: 'cancel', onPress: () => res(false) }, { text: 'Submit', onPress: () => res(true) }]));
    if (!ok) return;
    setSubmitting(true); setSubmitErr('');
    try { await api.post(`/procurement/requisitions/${pr.pr_id}/submit`, {}, { timeout: 30000 }); await load(); }
    catch (e: any) { setSubmitErr(e?.response?.data?.detail || 'Could not submit. Please try again.'); }
    finally { setSubmitting(false); }
  }, [pr, load]);
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const cur = pr?.currency || 'AED';   // pt.544
  const asRow = (p: PR): InboxRow => ({ ...p, requested_by: p.requested_by?.name, is_mine: p.is_owner, lines_brief: p.lines.map((l) => `${l.description}${l.qty && Number(l.qty) !== 1 ? ` ×${Number(l.qty)}` : ''}`).join(' · '), justification: p.justification || '', stage_label: p.stage_label, steps: p.steps } as any);

  return (
    <SafeAreaView style={styles.container} testID="pr-detail">
      <View style={styles.header}>
        <BackButton testID="pr-detail-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>{pr?.number || 'Request'}</Text>
          {!!pr && <Text style={styles.headerSub} testID="pr-detail-type-line">{pr.type_label}{pr.supply_kind ? ` · ${pr.supply_kind === 'service' ? 'Service' : 'Goods'}` : ''} · {pr.branch}{pr.category_name ? ` · ${pr.category_name}` : ''}</Text>}
        </View>
        <TouchableOpacity onPress={load} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="pr-detail-refresh"><Ionicons name="refresh" size={18} color={Colors.textSecondary} /></TouchableOpacity>
      </View>
      {err ? <View style={styles.center} testID="pr-detail-error"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.errTxt}>{err}</Text></View> : !pr ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
          <View style={styles.card}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <View style={[styles.pill, pr.status === 'draft' && styles.pillGrey, DONE_STATES.includes(pr.status) && styles.pillGreen, pr.status === 'rejected' && styles.pillRed]}>
                <Text style={[styles.pillTxt, pr.status === 'draft' && { color: '#475569' }, DONE_STATES.includes(pr.status) && { color: '#065F46' }, pr.status === 'rejected' && { color: '#B91C1C' }]} testID="pr-detail-status">{pr.status_label}</Text>
              </View>
              {!!pr.is_aging && <View style={styles.agingPill} testID="pr-detail-aging"><Ionicons name="hourglass-outline" size={11} color="#92400E" /><Text style={styles.agingTxt}>{pr.aging_days} working days at this step</Text></View>}
              {!!pr.over_budget && <Text style={styles.overTag} testID="pr-detail-over-budget">⚠ over budget</Text>}
              {!!pr.priority && pr.priority !== 'normal' && <Text style={[styles.meta, pr.priority === 'urgent' && { color: '#DC2626', fontWeight: '800' }]}>{pr.priority}</Text>}
            </View>
            <Chain steps={pr.steps} id={pr.number} />
            {pr.waiting_on.length > 0 && <Text style={styles.sub} testID="pr-detail-waiting">Waiting on {pr.waiting_on.map((w) => w.name).join(', ')}</Text>}
            {!!pr.head_step && <Text style={[styles.sub, { marginTop: 4 }]} testID="pr-detail-head-step">Who is “{pr.head_step.label}”? {(pr.head_step.text || []).join(' ')}</Text>}
            {!!pr.can_resend_approval && !(pr.can_act && !pr.acting_on_behalf) && (
              <ResendApprovalCard title={`Waiting for ${pr.waiting_on.map((w) => w.name).slice(0, 3).join(', ')}`} path={`/procurement/requisitions/${pr.pr_id}/resend-approval`}
                last={pr.approval_resent?.stage === pr.status ? pr.approval_resent : null} onSent={load} testID="pr-resend-approval" />
            )}
            <ApproverTold told={(pr as any).approver_told} flat />
            <View style={styles.kv}><Text style={styles.k}>Requested by</Text><Text style={styles.v}>{pr.requested_by?.name}{forName(pr.for_employee) ? ` · for ${forName(pr.for_employee)}` : ''}</Text></View>
            {!!(pr.for_department || pr.department) && <View style={styles.kv}><Text style={styles.k}>Department</Text><Text style={styles.v}>{pr.for_department || pr.department}</Text></View>}
            {!!pr.needed_by && <View style={styles.kv}><Text style={styles.k}>Needed by</Text><Text style={styles.v}>{ddmmyyyy(pr.needed_by)}</Text></View>}
            <View style={styles.kv}><Text style={styles.k}>Raised</Text><Text style={styles.v}>{dt(pr.submitted_at || pr.created_at)}</Text></View>
            {(pr.request_type || 'purchase') === 'purchase' && (
              <>
                <View style={styles.kv}><Text style={styles.k}>Currency</Text><DhText style={styles.v} testID="pr-detail-currency" text={cur === 'AED' ? 'UAE Dirham' : `${cur === 'USD' ? 'US Dollar' : 'Indian Rupee'}${pr.fx_text ? ` · ${pr.fx_text}` : ''}`} /></View>
                <View style={styles.kv}><Text style={styles.k}>VAT</Text><Text style={styles.v} testID="pr-detail-vat">{pr.vat_applies === false ? 'No VAT' : 'VAT added'}</Text></View>
                {!!pr.payment_condition && <View style={styles.kv}><Text style={styles.k}>Payment</Text><Text style={[styles.v, { flex: 1, textAlign: 'right' }]} testID="pr-detail-paycond">{pr.payment_condition}</Text></View>}
                <View style={styles.kv}><Text style={styles.k}>Company seal</Text><Text style={styles.v} testID="pr-detail-seal">{pr.company_seal === false ? 'No' : 'Yes'}</Text></View>
                {!!pr.po_date_preset?.po_date && <View style={styles.kv}><Text style={styles.k}>PO date</Text><Text style={[styles.v, { flex: 1, textAlign: 'right' }]} testID="pr-detail-po-date-preset">{ddmmyyyy(pr.po_date_preset.po_date)} · fixed in advance</Text></View>}
              </>
            )}
            {!!pr.ticket_number && <TouchableOpacity style={styles.kv} onPress={() => pr.ticket_id && router.push(`/tickets/${pr.ticket_id}` as any)} testID="pr-detail-ticket"><Text style={styles.k}>Helpdesk</Text><Text style={[styles.v, { color: '#0F766E', fontWeight: '800' }]}>{pr.ticket_number} ›</Text></TouchableOpacity>}
            {!!pr.justification && <Text style={styles.just} testID="pr-detail-justification">“{pr.justification}”</Text>}
          </View>

          <View style={styles.card} testID="pr-detail-lines">
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}><Text style={styles.cardTitle}>Items</Text><DhText style={styles.total} testID="pr-detail-total" text={money(cur === 'AED' ? pr.est_total : (pr.est_total_fc ?? pr.est_total), cur)} /></View>
            {Number(pr.est_vat) > 0 ? <DhText style={[styles.sub, { textAlign: 'right' }]} testID="pr-detail-vat-split" text={`incl. VAT ${Number(pr.est_vat_pct || 0)}% · ${money(Number(cur === 'AED' ? pr.est_subtotal : pr.est_subtotal_fc), cur)} + VAT ${money(Number(cur === 'AED' ? pr.est_vat : pr.est_vat_fc), cur)}`} />
              : (pr.request_type || 'purchase') === 'purchase' ? <Text style={[styles.sub, { textAlign: 'right' }]} testID="pr-detail-vat-split">No VAT</Text> : null}
            {cur !== 'AED' && <View style={{ flexDirection: 'row', flexWrap: 'wrap' }} testID="pr-detail-total-aed"><Text style={styles.sub}>Dirham value </Text><DhText style={styles.sub} text={`${money(pr.est_total)} · ${pr.fx_text || ''}`} /></View>}
            {pr.lines.map((l, i) => (
              <View key={l.line_id || i} style={styles.line} testID={`pr-detail-line-${i}`}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.lineDesc}>{l.description}</Text>
                  {!!l.ornament_text && <Text style={[styles.sub, { color: '#8A6A12', fontWeight: '700' }]} testID={`pr-detail-ornament-${i}`}>{l.ornament_text}</Text>}
                  {!!(l.brand || l.model) && <Text style={styles.sub}>{[l.brand && `Brand: ${l.brand}`, l.model && `Model: ${l.model}`].filter(Boolean).join(' · ')}</Text>}
                  <DhText style={styles.sub} text={`${Number(l.qty)} ${pr.with_weights ? 'pcs' : l.unit || 'pcs'}${Number(l.discount) > 0 && l.list_price != null ? ` × ${money(l.list_price, cur)}` : l.price_is_total ? ' · priced for the line' : l.est_unit_price ? ` × ${money(l.est_unit_price, cur)}` : ''}`} />
                  {Number(l.discount) > 0 && <DhText style={[styles.sub, { color: '#047857', fontWeight: '700' }]} testID={`pr-detail-discount-${i}`} text={`less discount ${money(Number(l.discount), cur)}`} />}
                  {!!pr.with_weights && <Text style={styles.sub} testID={`pr-detail-weights-${i}`}>Gross {grams(l.gross_weight)} · Net {grams(l.net_weight)}</Text>}
                </View>
                <DhText style={styles.lineAmt} text={money(l.est_total || (Number(l.qty) || 0) * (l.est_unit_price || 0), cur)} />
              </View>
            ))}
            {!!pr.budget?.headline && <Text style={[styles.budget, pr.budget.over && { color: '#B42318', backgroundColor: '#FEE4E2' }]} testID="pr-detail-budget">{pr.budget.headline}</Text>}
            <BudgetMoveCard prId={pr.pr_id} name={pr.budget_name || pr.category_name || 'category'} itemCategory={pr.category_name} moved={pr.budget_category_id ? pr.budget_moved : null}
              canMove={!!pr.can_move_budget} choices={pr.budget_choices || []} onDone={load} />
            {!!pr.quotations?.length && <DhText style={styles.sub} testID="pr-detail-quotes" text={`${pr.quotations.length} supplier quote${pr.quotations.length === 1 ? '' : 's'}${pr.quotations.some((q) => q.selected) ? ` · selected: ${pr.quotations.filter((q) => q.selected).map((q) => `${q.supplier_name || 'supplier'} ${money(q.total || 0, cur)}`).join(', ')}` : ''}`} />}
            {!!pr.attachments?.length && <Text style={styles.sub} testID="pr-detail-attachments">{pr.attachments.length} attachment{pr.attachments.length === 1 ? '' : 's'}: {pr.attachments.map((a) => a.name).join(', ')}</Text>}
          </View>

          {!!pr.can_scan_quote && <QuoteToPoCard pr={pr} cur={cur} onDone={load} />}

          {(pr.po || pr.external_po || pr.invoice) && (
            <View style={styles.card} testID="pr-detail-po">
              <Text style={styles.cardTitle}>Order & billing</Text>
              {!!(pr.po || pr.external_po) && <DhText style={styles.v} testID="pr-detail-po-line" text={`PO ${pr.po?.number || pr.external_po?.po_number || ''} · ${pr.po?.supplier?.name || pr.external_po?.supplier_name || 'supplier'} · ${money(pr.po?.total || pr.external_po?.total || 0, cur)}${(pr.po?.expected_delivery || pr.external_po?.expected_delivery) ? ` · expected ${ddmmyyyy(pr.po?.expected_delivery || pr.external_po?.expected_delivery)}` : ''}`} />}
              {!!pr.po?.po_date && <Text style={[styles.sub, { color: '#B45309', fontWeight: '800' }]} testID="pr-detail-po-date">PO dated {ddmmyyyy(pr.po.po_date)}{pr.po.po_date_reason ? ` · ${pr.po.po_date_reason}` : ''}</Text>}
              {!!pr.po?.po_date_resend && <Text style={[styles.sub, { color: '#B45309', fontWeight: '800' }]} testID="pr-detail-po-date-resend">PO date changed after issue — version {pr.po.version}. Re-send the new PDF to the supplier.</Text>}
              {!!pr.po?.can_set_po_date && (
                <TouchableOpacity style={styles.poDateBtn} onPress={() => setPoDateOpen(true)} testID="pr-detail-po-date-btn">
                  <Ionicons name="calendar-outline" size={15} color={Colors.primary} />
                  <Text style={styles.poDateTxt}>{pr.po.po_date ? 'Change the PO date' : 'Set a back-dated PO date'}</Text>
                </TouchableOpacity>
              )}
              {!!pr.invoice && <DhText style={styles.v} testID="pr-detail-invoice-line" text={`Invoice ${pr.invoice.inv_number || ''} · ${pr.invoice.status} · ${money(pr.invoice.total || 0, cur)}`} />}
              {!!pr.po_pay?.locked && <Text style={styles.v} testID="pr-detail-pay-locked">🔒 {pr.po_pay.locked}</Text>}
              {!!pr.po?.can_receive && !!pr.po.po_id && (
                <TouchableOpacity style={styles.receiveBtn} onPress={() => router.push(`/procurement/receive?po_id=${pr.po!.po_id}` as any)} testID="pr-detail-receive">
                  <Ionicons name="camera-outline" size={15} color="#fff" /><Text style={styles.receiveTxt}>{pr.supply_kind === 'service' ? 'Confirm service received / done' : 'Receive goods · photograph the delivery note'}</Text>
                </TouchableOpacity>
              )}
              {!!pr.po?.approval_wait?.can_resend && !!pr.po.po_id && (
                <ResendApprovalCard title={`PO waiting for ${pr.po.approval_wait.name} (${pr.po.approval_wait.label})`} path={`/procurement/purchase-orders/${pr.po.po_id}/approval/remind`}
                  last={pr.po.approval_wait.resent} onSent={load} testID="po-resend-approval" />
              )}
              {!!pr.po?.po_id && <GrnList poId={pr.po.po_id} canSign={!!pr.po.can_receive} />}
              {!!pr.po_issuers?.length && !pr.po && !pr.external_po && <Text style={styles.sub}>PO raised by {pr.po_issuers.map((p) => p.name).join(', ')}</Text>}
            </View>
          )}

          {!!pr.setup_tickets?.length && (
            <View style={styles.card} testID="pr-detail-setup">
              <Text style={styles.cardTitle}>IT setup</Text>
              {pr.setup_tickets.map((t) => <TouchableOpacity key={t.ticket_id} onPress={() => router.push(`/tickets/${t.ticket_id}` as any)} style={styles.kv} testID={`pr-detail-setup-${t.ticket_number}`}><Text style={styles.k}>{t.kind_label || 'Setup'}</Text><Text style={[styles.v, { color: '#0F766E', fontWeight: '800' }]}>{t.ticket_number} ›</Text></TouchableOpacity>)}
            </View>
          )}

          <View style={styles.card} testID="pr-detail-history">
            <Text style={styles.cardTitle}>Approval history</Text>
            {pr.approvals.length === 0 && <Text style={styles.sub}>No decisions yet.</Text>}
            {[...pr.approvals].reverse().map((a, i) => (
              <View key={i} style={styles.hist} testID={`pr-detail-hist-${i}`}>
                <Ionicons name={a.action === 'approved' || a.action === 'issued' ? 'checkmark-circle' : a.action === 'rejected' ? 'close-circle' : 'arrow-undo-circle'} size={16} color={a.action === 'approved' || a.action === 'issued' ? '#16A34A' : a.action === 'rejected' ? '#DC2626' : '#B45309'} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.v}><Text style={{ fontWeight: '800' }}>{a.by?.name}</Text> {ACTION_WORD[a.action] || a.action}{a.on_behalf ? ' (on behalf)' : ''} · {a.stage_label}</Text>
                  <Text style={styles.sub}>{dt(a.at)}{a.note ? ` — “${a.note}”` : ''}</Text>
                </View>
              </View>
            ))}
          </View>
          <CommentsCard prId={pr.pr_id} />
          {poDateOpen && pr.po?.po_id && <PoDateSheet po={{ po_id: pr.po.po_id, number: pr.po.number || '', po_date: pr.po.po_date, po_date_reason: pr.po.po_date_reason, created_at: pr.po.created_at, status: pr.po.status, version: pr.po.version, po_date_limit: pr.po.po_date_limit }} onClose={() => setPoDateOpen(false)} onSaved={load} />}
        </ScrollView>
      )}
      {!!pr && pr.status === 'draft' && !!pr.is_owner && (
        <View style={styles.actionBar} testID="pr-detail-draft-actions">
          <Text style={styles.behalf}>{pr.approvals.some((a) => a.action === 'returned') ? 'Returned for changes — resubmit once updated.' : 'This draft has not been sent for approval yet.'}</Text>
          <TouchableOpacity style={[styles.actBtn, { backgroundColor: Colors.primary, borderColor: Colors.primary }, submitting && { opacity: 0.5 }]} disabled={submitting} onPress={submitDraft} testID="pr-detail-submit">
            {submitting ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="paper-plane-outline" size={15} color="#fff" />}
            <Text style={[styles.actTxt, { color: '#fff' }]}>Submit for approval</Text>
          </TouchableOpacity>
          {!!submitErr && <Text style={[styles.behalf, { color: '#B91C1C', marginTop: 8, marginBottom: 0 }]} testID="pr-detail-submit-error">{submitErr}</Text>}
        </View>
      )}
      {!!pr?.can_act && (
        <View style={styles.actionBar} testID="pr-detail-actions">
          {!!pr.acting_on_behalf && <Text style={styles.behalf} testID="pr-detail-on-behalf">Admin override — you are deciding on behalf of {pr.waiting_on.map((w) => w.name).join(', ') || 'the approver'}</Text>}
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            {(Object.keys(ACTION_META) as Action[]).filter((a) => a !== 'hand-back' || !!pr.ticket_id).map((a) => (
              <TouchableOpacity key={a} style={[styles.actBtn, { borderColor: ACTION_META[a].color }, a === 'approve' && { backgroundColor: ACTION_META[a].color, flex: 1 }, !!act.busy && { opacity: 0.5 }]} disabled={!!act.busy} onPress={() => act.startAction(asRow(pr), a)} testID={`pr-detail-${a}`}>
                <Ionicons name={ACTION_META[a].icon} size={15} color={a === 'approve' ? '#fff' : ACTION_META[a].color} />
                <Text style={[styles.actTxt, { color: a === 'approve' ? '#fff' : ACTION_META[a].color }]}>{a === 'approve' && pr.status === 'pending_issue' ? 'Mark issued' : ACTION_META[a].label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
      )}
      <ActionModal a={act} testPrefix="pr-detail" />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  poDateBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 9, borderWidth: 1, borderColor: Colors.primary, marginTop: 6 },
  poDateTxt: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  errTxt: { fontSize: 14, color: '#475569', textAlign: 'center', marginTop: 10 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  receiveBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#0F766E', borderRadius: 10, paddingVertical: 10, marginTop: 10 },
  receiveTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },

  cardTitle: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary, marginBottom: 4 },
  pill: { backgroundColor: '#FDF2F5', borderRadius: 8, paddingHorizontal: 9, paddingVertical: 4 },
  pillGrey: { backgroundColor: '#F1F5F9' }, pillGreen: { backgroundColor: '#ECFDF5' }, pillRed: { backgroundColor: '#FEF2F2' },
  pillTxt: { fontSize: 12.5, fontWeight: '800', color: '#C04365' },
  agingPill: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 3 },
  agingTxt: { fontSize: 10.5, fontWeight: '700', color: '#92400E' },
  overTag: { fontSize: 10.5, fontWeight: '800', color: '#B42318', backgroundColor: '#FEE4E2', borderRadius: 999, paddingHorizontal: 7, paddingVertical: 2 },
  meta: { fontSize: 11, color: Colors.textSecondary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3, lineHeight: 16 },
  kv: { flexDirection: 'row', gap: 8, marginTop: 6 },
  k: { width: 96, fontSize: 11.5, color: Colors.textSecondary },
  v: { flex: 1, fontSize: 12.5, color: Colors.textPrimary, lineHeight: 17 },
  just: { fontSize: 12.5, color: '#92400E', marginTop: 10, fontStyle: 'italic', backgroundColor: '#FFFBEB', borderRadius: 8, padding: 8, lineHeight: 17 },
  total: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  line: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  lineDesc: { fontSize: 12.5, fontWeight: '600', color: Colors.textPrimary },
  lineAmt: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  budget: { fontSize: 11.5, fontWeight: '700', color: '#065F46', backgroundColor: '#ECFDF5', borderRadius: 8, padding: 8, marginTop: 8 },
  hist: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  actionBar: { position: 'absolute', left: 0, right: 0, bottom: 0, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border, padding: 12, paddingBottom: 18 },
  behalf: { fontSize: 11, color: '#92400E', fontWeight: '700', marginBottom: 8 },
  actBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, borderWidth: 1, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10 },
  actTxt: { fontSize: 13, fontWeight: '800' },
});
