/** pt.424 — shared pieces of the in-app Procurement module (home card, Requests tab, Approvals tab, request detail). */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Modal, TextInput, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { DhText } from '../Dirham';

export interface Step { key: string; label: string; state: 'done' | 'current' | 'todo' | 'failed' }
export interface Row {
  pr_id: string; number: string; branch: string; status: string; status_label: string; est_total: number;
  priority?: string; needed_by?: string | null; updated_at?: string; requested_by?: string | { name?: string; employee_id?: string }; is_mine: boolean; last_note?: string; steps: Step[];
  request_type?: string; type_label?: string; category_name?: string; attachments_count?: number; over_budget?: boolean;
  is_aging?: boolean; aging_days?: number; lines_brief?: string; justification?: string; can_act?: boolean; stage_label?: string;
  setup_tickets?: { ticket_id: string; ticket_number: string; kind_label?: string }[];
  supplier_name?: string | null; supplier_quotes?: number;   // pt.583 — who gets paid
}
export interface InboxRow extends Row { lines_brief: string; justification: string; requested_by_id?: string; stage_label: string; ticket_number?: string | null; ticket_id?: string | null }

export const STEP_COLOR: Record<Step['state'], string> = { done: '#16A34A', current: '#C04365', todo: '#D1D5DB', failed: '#DC2626' };
export const money = (n: number, cur = 'AED') => `${cur} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
/** pt.544 — a USD (import) request shows its own currency (est_total is the AED value used for limits + budgets) */
export const prMoney = (r: { est_total?: number; est_total_fc?: number; currency?: string }) => (r.currency && r.currency !== 'AED' ? money(r.est_total_fc ?? r.est_total ?? 0, r.currency) : money(r.est_total || 0));
export const ddmmyyyy = (iso?: string | null) => {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const p = (n: number) => (n < 10 ? '0' : '') + n;
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
};
export const byName = (r: { requested_by?: string | { name?: string } }) => (typeof r.requested_by === 'string' ? r.requested_by : r.requested_by?.name || '');
export const forName = (x: any) => (!x ? '' : typeof x === 'string' ? x : x.name || '');
export const DONE_STATES = ['approved', 'po_created', 'goods_received', 'invoice_submitted', 'bill_cleared', 'closed', 'invoice_created', 'issued'];
export const openRequest = (prId: string) => router.push(`/procurement/${prId}` as any);

export function Chain({ steps, id }: { steps: Step[]; id: string }) {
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

export type Action = 'approve' | 'return' | 'reject' | 'hand-back';
export const ACTION_META: Record<Action, { label: string; color: string; icon: any; needsNote: boolean; title: string }> = {
  approve: { label: 'Approve', color: '#16A34A', icon: 'checkmark-circle', needsNote: false, title: 'Approve requisition' },
  return: { label: 'Return', color: '#B45309', icon: 'arrow-undo', needsNote: true, title: 'Return for changes' },
  reject: { label: 'Reject', color: '#DC2626', icon: 'close-circle', needsNote: true, title: 'Reject requisition' },
  // pt.307 — only for requests raised from a Helpdesk ticket: back to IT (repair / reuse instead of purchase)
  'hand-back': { label: 'Hand back to IT', color: '#0F766E', icon: 'return-down-back', needsNote: true, title: 'Hand back to IT' },
};

/** Approve / Return / Reject (+ hand back) with the note dialog — one hook shared by the home card, the Approvals tab and the detail page. */
export function useRequisitionAction(onDone: () => Promise<void> | void) {
  const [busy, setBusy] = useState<string | null>(null);
  const [pending, setPending] = useState<{ row: InboxRow; action: Action } | null>(null);
  const [note, setNote] = useState('');
  const [actErr, setActErr] = useState('');
  const startAction = useCallback((row: InboxRow, action: Action) => { setNote(''); setActErr(''); setPending({ row, action }); }, []);
  const confirmAction = useCallback(async () => {
    if (!pending) return;
    const { row, action } = pending;
    const overrideNeeded = action === 'approve' && !!row.over_budget && row.status === 'pending_finance';
    const techNote = action === 'approve' && row.status === 'pending_tech_validation';
    if (techNote && note.trim().length < 5) { setActErr('Record your technical recommendation (specs / stock check) — at least a few words.'); return; }
    if ((ACTION_META[action].needsNote || overrideNeeded) && !note.trim()) { setActErr(overrideNeeded ? 'This request is over budget — Finance must add an override note to approve.' : action === 'reject' ? 'A reason is required to reject.' : action === 'hand-back' ? 'Tell IT why this goes back (e.g. repair instead of purchase).' : 'Tell the requester what to change.'); return; }
    setBusy(row.pr_id); setActErr('');
    try {
      const r = await api.post(`/procurement/requisitions/${row.pr_id}/${action}?brief=1`, { note: note.trim() }, { timeout: 30000 });   // pt.573 — short reply
      setPending(null);
      const st = r.data?.status_label || r.data?.stage_label || r.data?.status || '';
      const fin: Record<string, string> = { approved: 'fully approved, Procurement will raise the PO', invoice_created: `bill approved — ${r.data?.inv_number || 'invoice'} is ready for payment`, issued: 'issued to the store' };
      const msg = action === 'approve' ? `${row.number} ${r.data?.status === 'issued' ? 'issued' : 'approved'}${st && !/^approved$/i.test(st) ? ` — now ${fin[r.data?.status] || 'waiting for ' + r.data?.stage_label}` : ''}.`
        : action === 'return' ? `${row.number} returned to ${byName(row)}.`
        : action === 'hand-back' ? `${row.number} handed back to IT — ${row.ticket_number || 'the ticket'} is with the IT team again.`
        : `${row.number} rejected.`;
      setBusy(null);
      Promise.resolve(onDone()).catch(() => {});   // pt.573 — the list refreshes behind the message, the button is free at once
      if (Platform.OS === 'web') window.alert(msg); else Alert.alert(ACTION_META[action].title, msg);
    } catch (e: any) {
      setActErr(e?.response?.data?.detail || 'Action failed. Please try again.');
    } finally { setBusy(null); }
  }, [pending, note, onDone]);
  return { busy, pending, note, setNote, actErr, startAction, confirmAction, cancel: () => setPending(null) };
}

export function ActionModal({ a, testPrefix = 'my-pr' }: { a: ReturnType<typeof useRequisitionAction>; testPrefix?: string }) {
  const { pending, note, setNote, actErr, busy, confirmAction, cancel } = a;
  return (
    <Modal visible={!!pending} transparent animationType="fade" onRequestClose={cancel}>
      <View style={styles.modalBg}>
        <View style={styles.modalCard} testID={`${testPrefix}-action-modal`}>
          {pending && (
            <>
              <Text style={styles.modalTitle}>{ACTION_META[pending.action].title}</Text>
              <DhText style={styles.modalSub} text={`${pending.row.number} · ${pending.row.branch} · ${prMoney(pending.row as any)} · by ${byName(pending.row)}`} />
              <Text style={styles.modalLines} numberOfLines={3}>{pending.row.lines_brief}</Text>
              {pending.action === 'approve' && !!pending.row.over_budget && <Text style={styles.overWarn} testID={`${testPrefix}-over-budget-warn`}>⚠ Over budget this month{pending.row.status === 'pending_finance' ? ' — an override note is required to approve.' : ' — Finance will need an override note at the final step.'}</Text>}
              <Text style={styles.modalLabel}>{pending.action === 'approve' && pending.row.status === 'pending_tech_validation' ? 'Technical recommendation (required)' : ACTION_META[pending.action].needsNote || (pending.action === 'approve' && !!pending.row.over_budget && pending.row.status === 'pending_finance') ? (pending.action === 'reject' ? 'Reason (required)' : pending.action === 'approve' ? 'Override note (required)' : pending.action === 'hand-back' ? 'Why does this go back to IT? (required)' : 'What should change? (required)') : 'Note (optional)'}</Text>
              <TextInput style={styles.modalInput} multiline value={note} onChangeText={setNote} placeholder={pending.action === 'approve' ? (pending.row.status === 'pending_tech_validation' ? 'e.g. Specs OK — no spare unit in stock, recommend purchase' : 'e.g. Approved within budget') : pending.action === 'return' ? 'e.g. Reduce quantity to 50' : pending.action === 'hand-back' ? 'e.g. Existing laptop can be repaired / spare unit available' : 'e.g. Not needed this quarter'} placeholderTextColor="#9CA3AF" testID={`${testPrefix}-action-note`} />
              {!!actErr && <Text style={styles.modalErr} testID={`${testPrefix}-action-error`}>{actErr}</Text>}
              <View style={styles.modalBtns}>
                <TouchableOpacity style={styles.modalCancel} onPress={cancel} testID={`${testPrefix}-action-cancel`}><Text style={styles.modalCancelTxt}>Back</Text></TouchableOpacity>
                <TouchableOpacity style={[styles.modalConfirm, { backgroundColor: ACTION_META[pending.action].color }, !!busy && { opacity: 0.6 }]} disabled={!!busy} onPress={confirmAction} testID={`${testPrefix}-action-confirm`}>
                  {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.modalConfirmTxt}>{ACTION_META[pending.action].label}</Text>}
                </TouchableOpacity>
              </View>
            </>
          )}
        </View>
      </View>
    </Modal>
  );
}

/** pt.583 — the supplier on an approval row (bill / PO / chosen quote, else the quotes on the request). */
export function SupplierLine({ r, testID }: { r: Row; testID?: string }) {
  return (
    <View style={styles.supRow} testID={testID}>
      <Ionicons name="storefront-outline" size={12} color={r.supplier_name ? '#0F172A' : '#94A3B8'} />
      <Text style={[styles.supTxt, !r.supplier_name && styles.supNone]} numberOfLines={1}>{r.supplier_name || 'No supplier yet'}{(r.supplier_quotes || 0) > 1 ? `  ·  ${r.supplier_quotes} quotes` : ''}</Text>
    </View>
  );
}

/** One requisition waiting on ME, with Approve / Return / Reject quick actions (pt.277) — tap the body to open the request. */
export function InboxItem({ row, busy, onAct, testPrefix = 'my-pr' }: { row: InboxRow; busy: boolean; onAct: (a: Action) => void; testPrefix?: string }) {
  const actions = (Object.keys(ACTION_META) as Action[]).filter((a) => a !== 'hand-back' || !!row.ticket_id);
  return (
    <View style={styles.inboxItem} testID={`${testPrefix}-inbox-row-${row.number}`}>
      <TouchableOpacity onPress={() => openRequest(row.pr_id)} activeOpacity={0.7} testID={`${testPrefix}-inbox-open-${row.number}`}>
        <View style={styles.rowTop}>
          <Text style={styles.num}>{row.number}</Text>
          {!!row.ticket_number && <Text style={[styles.typeTag, { backgroundColor: '#0F766E15', color: '#0F766E' }]} testID={`${testPrefix}-ticket-${row.number}`}>{row.ticket_number}</Text>}
          {!!row.request_type && row.request_type !== 'purchase' && <Text style={[styles.typeTag, row.request_type === 'bill' && styles.typeTagBill]} testID={`${testPrefix}-type-${row.number}`}>{row.request_type === 'bill' ? 'Bill' : 'Issue'}</Text>}
          {!!row.over_budget && <Text style={styles.overTag} testID={`${testPrefix}-over-budget-${row.number}`}>⚠ over budget</Text>}
          <Text style={styles.branch}>{row.branch}</Text>
          <Text style={styles.by} numberOfLines={1}>by {byName(row)}{forName((row as any).for_employee) ? ` · for ${forName((row as any).for_employee)}` : ''}</Text>
          <DhText style={styles.amt} text={prMoney(row as any)} />
        </View>
        <SupplierLine r={row} testID={`${testPrefix}-inbox-supplier-${row.number}`} />
        <Text style={styles.inboxLines} numberOfLines={2} testID={`${testPrefix}-inbox-lines-${row.number}`}>{row.lines_brief}</Text>
        {!!row.justification && <Text style={styles.note} numberOfLines={2}>“{row.justification}”</Text>}
        <View style={styles.rowMid}>
          <View style={styles.statusPill}><Text style={styles.statusTxt}>Your step: {row.stage_label.replace(' approval', '')}</Text></View>
          {!!row.is_aging && <View style={styles.agingPill}><Ionicons name="hourglass-outline" size={10} color="#92400E" /><Text style={styles.agingTxt}>{row.aging_days} working days</Text></View>}
          {!!row.priority && row.priority !== 'normal' && <Text style={[styles.meta, row.priority === 'urgent' && { color: '#DC2626', fontWeight: '800' }]}>{row.priority}</Text>}
          <Ionicons name="chevron-forward" size={14} color={Colors.textSecondary} style={{ marginLeft: 'auto' }} />
        </View>
      </TouchableOpacity>
      <View style={styles.actions}>
        {actions.map((a) => (
          <TouchableOpacity key={a} style={[styles.actBtn, { borderColor: ACTION_META[a].color }, a === 'approve' && { backgroundColor: ACTION_META[a].color }, busy && { opacity: 0.5 }]} disabled={busy} onPress={() => onAct(a)} testID={`${testPrefix}-${a}-${row.number}`}>
            {busy && a === 'approve' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name={ACTION_META[a].icon} size={13} color={a === 'approve' ? '#fff' : ACTION_META[a].color} />}
            <Text style={[styles.actTxt, { color: a === 'approve' ? '#fff' : ACTION_META[a].color }]}>{a === 'approve' && row.status === 'pending_issue' ? 'Mark issued' : ACTION_META[a].label}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
}

/** A requisition row for lists (home card + Requests tab): number, tags, status pill, chain. Tap → detail. */
export function RequisitionRow({ r, testPrefix = 'my-pr', showBy = true, showSupplier = false }: { r: Row; testPrefix?: string; showBy?: boolean; showSupplier?: boolean }) {
  return (
    <TouchableOpacity style={styles.row} onPress={() => openRequest(r.pr_id)} testID={`${testPrefix}-row-${r.number}`}>
      <View style={styles.rowTop}>
        <Text style={styles.num}>{r.number}</Text>
        {!!r.request_type && r.request_type !== 'purchase' && <Text style={[styles.typeTag, r.request_type === 'bill' && styles.typeTagBill]} testID={`${testPrefix}-type-${r.number}`}>{r.request_type === 'bill' ? 'Bill' : 'Issue'}</Text>}
        {!!r.over_budget && <Text style={styles.overTag} testID={`${testPrefix}-over-budget-${r.number}`}>⚠ over budget</Text>}
        <Text style={styles.branch}>{r.branch}</Text>
        {showBy && !r.is_mine && !!byName(r) && <Text style={styles.by} numberOfLines={1}>by {byName(r)}</Text>}
        <DhText style={styles.amt} text={prMoney(r as any)} />
      </View>
      {(showSupplier || !!r.supplier_name) && <SupplierLine r={r} testID={`${testPrefix}-supplier-${r.number}`} />}
      {!!r.lines_brief && <Text style={styles.inboxLines} numberOfLines={1}>{r.lines_brief}</Text>}
      <View style={styles.rowMid}>
        <View style={[styles.statusPill, r.status === 'draft' && styles.pillGrey, DONE_STATES.includes(r.status) && styles.pillGreen, r.status === 'rejected' && styles.pillRed]}>
          <Text style={[styles.statusTxt, r.status === 'draft' && { color: '#475569' }, DONE_STATES.includes(r.status) && { color: '#065F46' }, r.status === 'rejected' && { color: '#B91C1C' }]} testID={`${testPrefix}-status-${r.number}`}>{r.status_label}</Text>
        </View>
        {!!r.is_aging && <View style={styles.agingPill} testID={`${testPrefix}-aging-${r.number}`}><Ionicons name="hourglass-outline" size={10} color="#92400E" /><Text style={styles.agingTxt}>{r.aging_days} working days</Text></View>}
        {!!r.needed_by && <Text style={styles.meta}>needed by {ddmmyyyy(r.needed_by)}</Text>}
      </View>
      {!!r.setup_tickets?.length && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 }} testID={`${testPrefix}-setup-${r.number}`}>
          {r.setup_tickets.map((t) => (
            <TouchableOpacity key={t.ticket_id} onPress={() => router.push(`/tickets/${t.ticket_id}` as any)} style={{ backgroundColor: '#0F766E15', borderRadius: 999, paddingHorizontal: 7, paddingVertical: 2, flexDirection: 'row', alignItems: 'center', gap: 4 }} testID={`${testPrefix}-setup-ticket-${t.ticket_number}`}>
              <Ionicons name="construct-outline" size={10} color="#0F766E" />
              <Text style={{ fontSize: 10, fontWeight: '800', color: '#0F766E' }}>IT setup · {t.ticket_number}</Text>
            </TouchableOpacity>
          ))}
        </View>
      )}
      {!!r.steps?.length && <Chain steps={r.steps} id={r.number} />}
      {!!r.last_note && <Text style={styles.note} numberOfLines={2}>“{r.last_note}”</Text>}
    </TouchableOpacity>
  );
}

export const styles = StyleSheet.create({
  typeTag: { fontSize: 9.5, fontWeight: '800', color: '#0F6E9E', backgroundColor: '#E0F2FE', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, textTransform: 'uppercase' },
  typeTagBill: { color: '#92400E', backgroundColor: '#FEF3C7' },
  overTag: { fontSize: 9.5, fontWeight: '800', color: '#B42318', backgroundColor: '#FEE4E2', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1 },
  overWarn: { fontSize: 12, fontWeight: '700', color: '#B42318', backgroundColor: '#FEE4E2', borderRadius: 8, padding: 8, marginTop: 8 },
  inboxItem: { backgroundColor: '#fff', borderRadius: 8, padding: 9, marginTop: 8, borderWidth: 1, borderColor: '#FDE68A' },
  inboxLines: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 4 },
  supRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 5 },
  supTxt: { flex: 1, fontSize: 12.5, fontWeight: '800', color: '#0F172A' },
  supNone: { fontWeight: '600', color: '#94A3B8' },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 8, flexWrap: 'wrap' },
  actBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 },
  actTxt: { fontSize: 11.5, fontWeight: '800' },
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
  pillRed: { backgroundColor: '#FEF2F2' },
  statusTxt: { fontSize: 11, fontWeight: '700', color: '#C04365' },
  meta: { fontSize: 10.5, color: Colors.textSecondary },
  agingPill: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  agingTxt: { fontSize: 10, fontWeight: '700', color: '#92400E' },
  chain: { flexDirection: 'row', marginTop: 8 },
  chainStep: { flex: 1, alignItems: 'center' },
  chainNode: { width: '100%', alignItems: 'center', justifyContent: 'center', height: 16 },
  chainLine: { position: 'absolute', left: 0, right: '50%', top: 7, height: 2 },
  dot: { width: 14, height: 14, borderRadius: 7, alignItems: 'center', justifyContent: 'center' },
  dotCurrent: { borderWidth: 3, borderColor: '#F8E8EC' },
  chainLbl: { fontSize: 8.5, color: Colors.textSecondary, marginTop: 3, textAlign: 'center' },
  note: { fontSize: 11, color: '#92400E', marginTop: 6, fontStyle: 'italic' },
});
