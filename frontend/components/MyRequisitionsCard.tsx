import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Linking, Platform, Modal, TextInput, ActivityIndicator, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useFocusEffect } from 'expo-router';
import { api } from '../services/api';
import Colors from '../constants/Colors';
import { DhText } from './Dirham';

interface Step { key: string; label: string; state: 'done' | 'current' | 'todo' | 'failed' }
interface Row {
  pr_id: string; number: string; branch: string; status: string; status_label: string; est_total: number;
  priority?: string; needed_by?: string | null; updated_at?: string; requested_by?: string; is_mine: boolean; last_note?: string; steps: Step[];
  request_type?: string; type_label?: string; category_name?: string; attachments_count?: number; over_budget?: boolean;
  is_aging?: boolean; aging_days?: number;
  setup_tickets?: { ticket_id: string; ticket_number: string; kind_label?: string }[];
}
interface InboxRow extends Row { lines_brief: string; justification: string; requested_by_id?: string; stage_label: string; ticket_number?: string | null; ticket_id?: string | null }
interface Summary {
  has_data: boolean; can_raise?: boolean; open: Row[]; recent: Row[]; inbox_count: number; inbox?: InboxRow[]; can_approve: boolean; scope: 'stores' | 'mine';
  counts: { draft: number; pending: number; approved: number; po_created: number; rejected: number; total_open: number };
  portal_route: string;
}

const STEP_COLOR: Record<Step['state'], string> = { done: '#16A34A', current: '#C04365', todo: '#D1D5DB', failed: '#DC2626' };
const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
const ddmmyyyy = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const p = (n: number) => (n < 10 ? '0' : '') + n;
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
};
const portalUrl = (route: string) => `${String(api.defaults.baseURL || '').replace(/\/api\/?$/, '')}${route}`;
const openPortal = (route: string) => {
  const url = portalUrl(route);
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url).catch(() => {});
};

function Chain({ steps, id }: { steps: Step[]; id: string }) {
  return (
    <View style={styles.chain} testID={`my-pr-chain-${id}`}>
      {steps.map((s, i) => (
        <View key={s.key} style={styles.chainStep}>
          <View style={styles.chainNode}>
            {i > 0 && <View style={[styles.chainLine, { backgroundColor: STEP_COLOR[steps[i - 1].state === 'done' ? 'done' : 'todo'] }]} />}
            <View style={[styles.dot, { backgroundColor: STEP_COLOR[s.state] }, s.state === 'current' && styles.dotCurrent]}>
              {s.state === 'done' && <Ionicons name="checkmark" size={9} color="#fff" />}
              {s.state === 'failed' && <Ionicons name="close" size={9} color="#fff" />}
            </View>
          </View>
          <Text style={[styles.chainLbl, s.state === 'current' && { color: '#C04365', fontWeight: '800' }, s.state === 'failed' && { color: '#DC2626' }]} numberOfLines={1}>{s.label}</Text>
        </View>
      ))}
    </View>
  );
}

type Action = 'approve' | 'return' | 'reject' | 'hand-back';
const ACTION_META: Record<Action, { label: string; color: string; icon: any; needsNote: boolean; title: string }> = {
  approve: { label: 'Approve', color: '#16A34A', icon: 'checkmark-circle', needsNote: false, title: 'Approve requisition' },
  return: { label: 'Return', color: '#B45309', icon: 'arrow-undo', needsNote: true, title: 'Return for changes' },
  reject: { label: 'Reject', color: '#DC2626', icon: 'close-circle', needsNote: true, title: 'Reject requisition' },
  // pt.307 — only for requests raised from a Helpdesk ticket: back to IT (repair / reuse instead of purchase)
  'hand-back': { label: 'Hand back to IT', color: '#0F766E', icon: 'return-down-back', needsNote: true, title: 'Hand back to IT' },
};

/** pt.277 — one requisition waiting on ME, with Approve / Return / Reject quick actions */
function InboxItem({ row, busy, onAct }: { row: InboxRow; busy: boolean; onAct: (a: Action) => void }) {
  const actions = (Object.keys(ACTION_META) as Action[]).filter((a) => a !== 'hand-back' || !!row.ticket_id);
  return (
    <View style={styles.inboxItem} testID={`my-pr-inbox-row-${row.number}`}>
      <View style={styles.rowTop}>
        <Text style={styles.num}>{row.number}</Text>
        {!!row.ticket_number && <Text style={[styles.typeTag, { backgroundColor: '#0F766E15', color: '#0F766E' }]} testID={`my-pr-ticket-${row.number}`}>{row.ticket_number}</Text>}
        {!!row.request_type && row.request_type !== 'purchase' && <Text style={[styles.typeTag, row.request_type === 'bill' && styles.typeTagBill]} testID={`my-pr-type-${row.number}`}>{row.request_type === 'bill' ? 'Bill' : 'Issue'}</Text>}
        {!!row.over_budget && <Text style={styles.overTag} testID={`my-pr-over-budget-${row.number}`}>⚠ over budget</Text>}
        <Text style={styles.branch}>{row.branch}</Text>
        <Text style={styles.by} numberOfLines={1}>by {row.requested_by}{(row as any).for_employee ? ` · for ${(row as any).for_employee}` : ''}</Text>
        <DhText style={styles.amt} text={money(row.est_total)} />
      </View>
      <Text style={styles.inboxLines} numberOfLines={2} testID={`my-pr-inbox-lines-${row.number}`}>{row.lines_brief}</Text>
      {!!row.justification && <Text style={styles.note} numberOfLines={2}>“{row.justification}”</Text>}
      <View style={styles.rowMid}>
        <View style={styles.statusPill}><Text style={styles.statusTxt}>Your step: {row.stage_label.replace(' approval', '')}</Text></View>
        {!!row.is_aging && <View style={styles.agingPill}><Ionicons name="hourglass-outline" size={10} color="#92400E" /><Text style={styles.agingTxt}>{row.aging_days} working days</Text></View>}
        {!!row.priority && row.priority !== 'normal' && <Text style={[styles.meta, row.priority === 'urgent' && { color: '#DC2626', fontWeight: '800' }]}>{row.priority}</Text>}
      </View>
      <View style={styles.actions}>
        {actions.map((a) => (
          <TouchableOpacity key={a} style={[styles.actBtn, { borderColor: ACTION_META[a].color }, a === 'approve' && { backgroundColor: ACTION_META[a].color }, busy && { opacity: 0.5 }]} disabled={busy} onPress={() => onAct(a)} testID={`my-pr-${a}-${row.number}`}>
            {busy && a === 'approve' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name={ACTION_META[a].icon} size={13} color={a === 'approve' ? '#fff' : ACTION_META[a].color} />}
            <Text style={[styles.actTxt, { color: a === 'approve' ? '#fff' : ACTION_META[a].color }]}>{a === 'approve' && row.status === 'pending_issue' ? 'Mark issued' : ACTION_META[a].label}</Text>
          </TouchableOpacity>
        ))}
        <TouchableOpacity style={styles.openLink} onPress={() => openPortal(`/api/portal?page=procurement&route=/requisitions/${row.pr_id}`)} testID={`my-pr-inbox-open-${row.number}`}>
          <Ionicons name="open-outline" size={13} color={Colors.textSecondary} />
        </TouchableOpacity>
      </View>
    </View>
  );
}

/** pt.275 — "My Requisitions": store managers (and any requester) see their open
 *  purchase requisitions with the approval chain; approvers also see how many
 *  are waiting on them. Hides itself when the person has nothing in Procurement. */
export function MyRequisitionsCard() {
  const router = useRouter();
  const [d, setD] = useState<Summary | null>(null);
  const [showAll, setShowAll] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get('/procurement/my-summary', { timeout: 20000 }); setD(r.data); } catch { setD(null); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // pt.276 — refresh when coming back from the New Requisition screen
  useFocusEffect(useCallback(() => { load(); }, [load]));

  // pt.277 — approver quick actions
  const [busy, setBusy] = useState<string | null>(null);
  const [pending, setPending] = useState<{ row: InboxRow; action: Action } | null>(null);
  const [note, setNote] = useState('');
  const [actErr, setActErr] = useState('');
  const startAction = (row: InboxRow, action: Action) => { setNote(''); setActErr(''); setPending({ row, action }); };
  const confirmAction = async () => {
    if (!pending) return;
    const { row, action } = pending;
    const overrideNeeded = action === 'approve' && !!row.over_budget && row.status === 'pending_finance';
    const techNote = action === 'approve' && row.status === 'pending_tech_validation';
    if (techNote && note.trim().length < 5) { setActErr('Record your technical recommendation (specs / stock check) — at least a few words.'); return; }
    if ((ACTION_META[action].needsNote || overrideNeeded) && !note.trim()) { setActErr(overrideNeeded ? 'This request is over budget — Finance must add an override note to approve.' : action === 'reject' ? 'A reason is required to reject.' : action === 'hand-back' ? 'Tell IT why this goes back (e.g. repair instead of purchase).' : 'Tell the requester what to change.'); return; }
    setBusy(row.pr_id); setActErr('');
    try {
      const r = await api.post(`/procurement/requisitions/${row.pr_id}/${action}`, { note: note.trim() }, { timeout: 30000 });
      setPending(null);
      const st = r.data?.status_label || r.data?.stage_label || r.data?.status || '';
      const fin: Record<string, string> = { approved: 'fully approved, Procurement will raise the PO', invoice_created: `bill approved — ${r.data?.inv_number || 'invoice'} is ready for payment`, issued: 'issued to the store' };
      const msg = action === 'approve' ? `${row.number} ${r.data?.status === 'issued' ? 'issued' : 'approved'}${st && !/^approved$/i.test(st) ? ` — now ${fin[r.data?.status] || 'waiting for ' + r.data?.stage_label}` : ''}.`
        : action === 'return' ? `${row.number} returned to ${row.requested_by}.`
        : action === 'hand-back' ? `${row.number} handed back to IT — ${row.ticket_number || 'the ticket'} is with the IT team again.`
        : `${row.number} rejected.`;
      if (Platform.OS === 'web') window.alert(msg); else Alert.alert(ACTION_META[action].title, msg);
      await load();
    } catch (e: any) {
      setActErr(e?.response?.data?.detail || 'Action failed. Please try again.');
    } finally { setBusy(null); }
  };

  if (!d || (!d.has_data && !d.can_raise)) return null;
  const rows = showAll ? d.open : d.open.slice(0, 3);
  const c = d.counts;

  return (
    <View style={styles.card} testID="my-requisitions-card">
      <View style={styles.head}>
        <View style={styles.iconWrap}><Ionicons name="cart-outline" size={16} color="#fff" /></View>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>{d.scope === 'stores' ? 'My store requisitions' : 'My requisitions'}</Text>
          <Text style={styles.sub} testID="my-pr-counts">{c.total_open} open · {c.pending} awaiting approval · {c.approved} approved · {c.po_created} ordered</Text>
        </View>
        {d.can_raise && (
          <TouchableOpacity style={styles.newBtn} onPress={() => router.push('/procurement/new-requisition')} testID="my-pr-new">
            <Ionicons name="add" size={14} color="#fff" />
            <Text style={styles.newBtnTxt}>New</Text>
          </TouchableOpacity>
        )}
        <TouchableOpacity onPress={load} testID="my-pr-refresh" hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}>
          <Ionicons name="refresh" size={15} color={Colors.textSecondary} />
        </TouchableOpacity>
      </View>

      {d.inbox_count > 0 && (
        <View style={styles.inboxWrap} testID="my-pr-inbox">
          <View style={styles.inboxHead}>
            <Ionicons name="alert-circle" size={15} color="#92400E" />
            <Text style={styles.inboxTxt}>{d.inbox_count} requisition{d.inbox_count === 1 ? '' : 's'} waiting for your approval</Text>
            <TouchableOpacity onPress={() => openPortal('/api/portal?page=procurement&route=/approvals')} testID="my-pr-inbox-portal" hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }}>
              <Ionicons name="open-outline" size={14} color="#92400E" />
            </TouchableOpacity>
          </View>
          {(d.inbox || []).map((r) => (
            <InboxItem key={r.pr_id} row={r} busy={busy === r.pr_id} onAct={(action) => startAction(r, action)} />
          ))}
        </View>
      )}

      {rows.length === 0 && <Text style={styles.empty} testID="my-pr-empty">{d.can_raise ? 'Nothing open right now — tap New to raise a requisition for your store.' : 'Nothing open right now.'}</Text>}
      {rows.map((r) => (
        <TouchableOpacity key={r.pr_id} style={styles.row} onPress={() => openPortal(`/api/portal?page=procurement&route=/requisitions/${r.pr_id}`)} testID={`my-pr-row-${r.number}`}>
          <View style={styles.rowTop}>
            <Text style={styles.num}>{r.number}</Text>
            {!!r.request_type && r.request_type !== 'purchase' && <Text style={[styles.typeTag, r.request_type === 'bill' && styles.typeTagBill]} testID={`my-pr-type-${r.number}`}>{r.request_type === 'bill' ? 'Bill' : 'Issue'}</Text>}
            {!!r.over_budget && <Text style={styles.overTag} testID={`my-pr-over-budget-${r.number}`}>⚠ over budget</Text>}
            <Text style={styles.branch}>{r.branch}</Text>
            {!r.is_mine && !!r.requested_by && <Text style={styles.by} numberOfLines={1}>by {r.requested_by}</Text>}
            <DhText style={styles.amt} text={money(r.est_total)} />
          </View>
          <View style={styles.rowMid}>
            <View style={[styles.statusPill, r.status === 'draft' && styles.pillGrey, ['approved', 'po_created', 'goods_received', 'invoice_submitted', 'bill_cleared', 'closed', 'invoice_created', 'issued'].includes(r.status) && styles.pillGreen]}>
              <Text style={[styles.statusTxt, r.status === 'draft' && { color: '#475569' }, ['approved', 'po_created', 'goods_received', 'invoice_submitted', 'bill_cleared', 'closed', 'invoice_created', 'issued'].includes(r.status) && { color: '#065F46' }]} testID={`my-pr-status-${r.number}`}>{r.status_label}</Text>
            </View>
            {!!r.is_aging && <View style={styles.agingPill} testID={`my-pr-aging-${r.number}`}><Ionicons name="hourglass-outline" size={10} color="#92400E" /><Text style={styles.agingTxt}>{r.aging_days} working days</Text></View>}
            {!!r.needed_by && <Text style={styles.meta}>needed by {ddmmyyyy(r.needed_by)}</Text>}
          </View>
          {!!r.setup_tickets?.length && (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }} testID={`my-pr-setup-${r.number}`}>
              {r.setup_tickets.map((t) => (
                <TouchableOpacity key={t.ticket_id} onPress={() => router.push(`/tickets/${t.ticket_id}` as any)} style={{ backgroundColor: '#0F766E15', borderRadius: 999, paddingHorizontal: 7, paddingVertical: 2, flexDirection: 'row', alignItems: 'center', gap: 4 }} testID={`my-pr-setup-ticket-${t.ticket_number}`}>
                  <Ionicons name="construct-outline" size={10} color="#0F766E" />
                  <Text style={{ fontSize: 10, fontWeight: '800', color: '#0F766E' }}>IT setup · {t.ticket_number}</Text>
                </TouchableOpacity>
              ))}
            </View>
          )}
          <Chain steps={r.steps} id={r.number} />
          {!!r.last_note && <Text style={styles.note} numberOfLines={2}>“{r.last_note}”</Text>}
        </TouchableOpacity>
      ))}
      {d.open.length > 3 && (
        <TouchableOpacity onPress={() => setShowAll((v) => !v)} testID="my-pr-toggle" style={{ paddingVertical: 6 }}>
          <Text style={styles.link}>{showAll ? 'Show fewer' : `Show all ${d.open.length} open`}</Text>
        </TouchableOpacity>
      )}

      {d.recent.length > 0 && (
        <View style={styles.recent} testID="my-pr-recent">
          <Text style={styles.recentTitle}>Recently closed</Text>
          {d.recent.slice(0, 3).map((r) => (
            <Text key={r.pr_id} style={styles.recentRow} numberOfLines={1}>
              <Text style={{ fontWeight: '700' }}>{r.number}</Text> · {r.branch} · <Text style={{ color: r.status === 'rejected' ? '#DC2626' : Colors.textSecondary }}>{r.status_label}</Text>{r.last_note ? ` — ${r.last_note}` : ''}
            </Text>
          ))}
        </View>
      )}

      <TouchableOpacity style={styles.footer} onPress={() => openPortal(d.portal_route)} testID="my-pr-open-portal">
        <Ionicons name="open-outline" size={13} color={Colors.primary} />
        <Text style={styles.link}>Open Procurement in the portal</Text>
      </TouchableOpacity>

      <Modal visible={!!pending} transparent animationType="fade" onRequestClose={() => setPending(null)}>
        <View style={styles.modalBg}>
          <View style={styles.modalCard} testID="my-pr-action-modal">
            {pending && (
              <>
                <Text style={styles.modalTitle}>{ACTION_META[pending.action].title}</Text>
                <DhText style={styles.modalSub} text={`${pending.row.number} · ${pending.row.branch} · ${money(pending.row.est_total)} · by ${pending.row.requested_by}`} />
                <Text style={styles.modalLines} numberOfLines={3}>{pending.row.lines_brief}</Text>
                {pending.action === 'approve' && !!pending.row.over_budget && <Text style={styles.overWarn} testID="my-pr-over-budget-warn">⚠ Over budget this month{pending.row.status === 'pending_finance' ? ' — an override note is required to approve.' : ' — Finance will need an override note at the final step.'}</Text>}
                <Text style={styles.modalLabel}>{pending.action === 'approve' && pending.row.status === 'pending_tech_validation' ? 'Technical recommendation (required)' : ACTION_META[pending.action].needsNote || (pending.action === 'approve' && !!pending.row.over_budget && pending.row.status === 'pending_finance') ? (pending.action === 'reject' ? 'Reason (required)' : pending.action === 'approve' ? 'Override note (required)' : pending.action === 'hand-back' ? 'Why does this go back to IT? (required)' : 'What should change? (required)') : 'Note (optional)'}</Text>
                <TextInput style={styles.modalInput} multiline value={note} onChangeText={setNote} placeholder={pending.action === 'approve' ? (pending.row.status === 'pending_tech_validation' ? 'e.g. Specs OK — no spare unit in stock, recommend purchase' : 'e.g. Approved within budget') : pending.action === 'return' ? 'e.g. Reduce quantity to 50' : pending.action === 'hand-back' ? 'e.g. Existing laptop can be repaired / spare unit available' : 'e.g. Not needed this quarter'} placeholderTextColor="#9CA3AF" testID="my-pr-action-note" />
                {!!actErr && <Text style={styles.modalErr} testID="my-pr-action-error">{actErr}</Text>}
                <View style={styles.modalBtns}>
                  <TouchableOpacity style={styles.modalCancel} onPress={() => setPending(null)} testID="my-pr-action-cancel"><Text style={styles.modalCancelTxt}>Back</Text></TouchableOpacity>
                  <TouchableOpacity style={[styles.modalConfirm, { backgroundColor: ACTION_META[pending.action].color }, busy && { opacity: 0.6 }]} disabled={!!busy} onPress={confirmAction} testID="my-pr-action-confirm">
                    {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.modalConfirmTxt}>{ACTION_META[pending.action].label}</Text>}
                  </TouchableOpacity>
                </View>
              </>
            )}
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  typeTag: { fontSize: 9.5, fontWeight: '800', color: '#0F6E9E', backgroundColor: '#E0F2FE', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, textTransform: 'uppercase' },
  typeTagBill: { color: '#92400E', backgroundColor: '#FEF3C7' },
  overTag: { fontSize: 9.5, fontWeight: '800', color: '#B42318', backgroundColor: '#FEE4E2', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1 },
  overWarn: { fontSize: 12, fontWeight: '700', color: '#B42318', backgroundColor: '#FEE4E2', borderRadius: 8, padding: 8, marginTop: 8 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 },
  iconWrap: { width: 26, height: 26, borderRadius: 8, backgroundColor: '#0F6E9E', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, letterSpacing: 0.2 },
  sub: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 1 },
  inbox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FFFBEB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7, marginBottom: 8 },
  inboxWrap: { backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, marginBottom: 8, borderWidth: 1, borderColor: '#FDE68A' },
  inboxHead: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  inboxItem: { backgroundColor: '#fff', borderRadius: 8, padding: 9, marginTop: 8, borderWidth: 1, borderColor: '#FDE68A' },
  inboxLines: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 4 },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 8 },
  actBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 },
  actTxt: { fontSize: 11.5, fontWeight: '800' },
  openLink: { marginLeft: 'auto', padding: 6 },
  modalBg: { flex: 1, backgroundColor: 'rgba(17,24,39,0.55)', justifyContent: 'center', padding: 18 },
  modalCard: { backgroundColor: '#fff', borderRadius: 14, padding: 16, maxWidth: 520, width: '100%', alignSelf: 'center' },
  modalTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  modalSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  modalLines: { fontSize: 12, color: Colors.textPrimary, marginTop: 6, backgroundColor: '#F8FAFC', borderRadius: 8, padding: 8 },
  modalLabel: { fontSize: 10.5, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 12, marginBottom: 5 },
  modalInput: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 64, fontSize: 13, color: Colors.textPrimary, textAlignVertical: 'top' },
  modalErr: { fontSize: 12, color: '#B91C1C', fontWeight: '600', marginTop: 8 },
  modalBtns: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8, marginTop: 14 },
  modalCancel: { paddingHorizontal: 14, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: Colors.border },
  modalCancelTxt: { fontSize: 13, fontWeight: '700', color: Colors.textSecondary },
  modalConfirm: { paddingHorizontal: 16, paddingVertical: 9, borderRadius: 10, minWidth: 96, alignItems: 'center' },
  modalConfirmTxt: { fontSize: 13, fontWeight: '800', color: '#fff' },
  inboxTxt: { flex: 1, fontSize: 12, fontWeight: '700', color: '#92400E' },
  empty: { fontSize: 12, color: Colors.textSecondary, paddingVertical: 6 },
  row: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingVertical: 9 },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  branch: { fontSize: 10.5, fontWeight: '700', color: '#0F6E9E', backgroundColor: '#E4F1F8', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 1 },
  by: { flex: 1, fontSize: 10.5, color: Colors.textSecondary },
  amt: { marginLeft: 'auto', fontSize: 12, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  rowMid: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  statusPill: { backgroundColor: '#FDF2F5', borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  pillGrey: { backgroundColor: '#F1F5F9' },
  pillGreen: { backgroundColor: '#ECFDF5' },
  statusTxt: { fontSize: 11, fontWeight: '700', color: '#C04365' },
  meta: { fontSize: 10.5, color: Colors.textSecondary },
  agingPill: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  agingTxt: { fontSize: 10, fontWeight: '700', color: '#92400E' },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 9, paddingVertical: 5, marginRight: 6 },
  newBtnTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
  chain: { flexDirection: 'row', marginTop: 8 },
  chainStep: { flex: 1, alignItems: 'center' },
  chainNode: { width: '100%', alignItems: 'center', justifyContent: 'center', height: 16 },
  chainLine: { position: 'absolute', left: 0, right: '50%', top: 7, height: 2 },
  dot: { width: 14, height: 14, borderRadius: 7, alignItems: 'center', justifyContent: 'center' },
  dotCurrent: { borderWidth: 3, borderColor: '#F8E8EC' },
  chainLbl: { fontSize: 8.5, color: Colors.textSecondary, marginTop: 3, textAlign: 'center' },
  note: { fontSize: 11, color: '#92400E', marginTop: 6, fontStyle: 'italic' },
  link: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  recent: { borderTopWidth: 1, borderTopColor: '#F1F5F9', paddingTop: 8, marginTop: 4 },
  recentTitle: { fontSize: 9.5, color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 3 },
  recentRow: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 2 },
  footer: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 10, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
});
