import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Wallet, CheckCircle2, Paperclip, Undo2, ThumbsUp, XCircle, FileText, Send, BellRing, CalendarClock } from 'lucide-react';
import { post, put, upload, openFile, openPdf } from '../api';
import { DateInput } from './DateInput';
import { Card, Modal, Field, Input, Textarea, Select, Notice, Badge, useToast } from '../ui';
import { money, fmtDate, fmtDateTime } from '../format';

const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };
const pct = (r) => (r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : '');
const first = (n) => String(n || '').split(' ')[0];
const STATE = {
  requested: ['pending_finance', (p) => `waiting for ${p.approver_names?.join(', ') || 'Finance head'}'s approval`],
  approved: ['approved', (p) => `approved — ${p.payer_names?.join(', ') || 'Accounts'} to pay`],
  paid: ['paid', () => 'paid'], rejected: ['rejected', () => 'rejected'], cancelled: ['cancelled', () => 'withdrawn'],
};

function FilePick({ file, onFile, busy, label, testId }) {
  const ref = useRef(null);
  return (
    <div className="mt-3 flex items-center gap-2 text-[12.5px]">
      <input ref={ref} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => { onFile(e.target.files?.[0]); if (ref.current) ref.current.value = ''; }} data-testid={`${testId}-input`} />
      <button className="btn-ghost !py-1.5 !px-3 text-[12px]" disabled={busy} onClick={() => ref.current?.click()} data-testid={`${testId}-btn`}><Paperclip size={13} /> {file ? 'Replace document' : label}</button>
      {file && <span className="text-ink/60" data-testid={`${testId}-name`}>{file.name}</span>}
    </div>
  );
}

function PayRow({ r, p, busy, canApprove, canPay, canRequest, onApprove, onReject, onPay, onWithdraw }) {
  const [badge, text] = STATE[r.status] || ['cancelled', () => r.status];
  const sn = r.supplier_notice;
  return (
    <li className="rounded-lg border border-line px-3 py-2 text-[12.5px]" data-testid={`po-pay-row-${r.number}`}>
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div><span className="num font-bold">{r.number}</span> · {KIND[r.kind]}{pct(r)} · <b className="num">{money(r.amount, r.currency)}</b> <Badge status={badge}><span data-testid={`po-pay-status-${r.number}`}>{text(p)}</span></Badge></div>
        <div className="flex gap-1 flex-wrap">
          {r.status === 'requested' && canApprove && <>
            <button className="btn-success !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={() => onApprove(r)} data-testid={`po-pay-approve-${r.number}`}><ThumbsUp size={13} /> Approve</button>
            <button className="btn-danger !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={() => onReject(r)} data-testid={`po-pay-reject-${r.number}`}><XCircle size={13} /> Reject</button>
          </>}
          {r.status === 'approved' && canPay && <button className="btn-success !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={() => onPay(r)} data-testid={`po-pay-mark-${r.number}`}><CheckCircle2 size={13} /> Mark paid</button>}
          {r.status === 'paid' && r.proof_pending && canPay && <button className="btn-dark !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={() => onPay(r)} data-testid={`po-pay-proof-${r.number}`}><Paperclip size={13} /> Add reference + slip</button>}
          {['requested', 'approved'].includes(r.status) && (canRequest || canPay) && <button className="btn-ghost !py-1 !px-2 text-[12px]" disabled={busy} onClick={() => onWithdraw(r)} data-testid={`po-pay-withdraw-${r.number}`}><Undo2 size={13} /> Withdraw</button>}
        </div>
      </div>
      <div className="text-ink/55 mt-1">
        Asked by {r.requested_by?.name} · {fmtDateTime(r.requested_at)}{r.note ? ` · ${r.note}` : ''}
        {r.file ? <> · <button className="underline" onClick={() => openFile(r.file.file_id)} data-testid={`po-pay-file-${r.number}`}><Paperclip size={11} className="inline" /> {r.file.name}</button></> : ''}
        {r.approved_by && <span className="text-moss"> · approved by {r.approved_by.name} {fmtDateTime(r.approved_at)}</span>}
        {r.status === 'rejected' && <span className="text-rust" data-testid={`po-pay-reason-${r.number}`}> · rejected by {r.rejected_by?.name}: {r.decision_note}</span>}
        {r.status === 'paid' && <span className="text-green"> · paid {fmtDateTime(r.paid_at)} by {r.paid_by?.name}{r.proof_pending ? '' : <> · ref <span className="num">{r.payment_ref}</span></>}</span>}
        {r.status === 'paid' && r.proof_pending && <span className="text-amber font-semibold" data-testid={`po-pay-proof-pending-${r.number}`}> · reference + slip still to add — the payment advice goes once they are in</span>}
        {r.slip && <> · <button className="underline" onClick={() => openFile(r.slip.file_id)} data-testid={`po-pay-slip-${r.number}`}><Paperclip size={11} className="inline" /> slip</button></>}
        {sn && <span data-testid={`po-pay-supplier-${r.number}`}> · supplier told (WhatsApp {sn.whatsapp} · e-mail {sn.email})</span>}
        {r.accounts_told?.length > 0 && <span data-testid={`po-pay-accounts-told-${r.number}`}> · Accounts told: {r.accounts_told.map((x) => first(x.name)).join(', ')}</span>}
      </div>
    </li>
  );
}

const STAGE_TXT = { week: '1 week before', wd3: '3 working days before', due: 'on the day' };
const inDays = (n) => (n === 0 ? 'today' : n > 0 ? `in ${n} day${n === 1 ? '' : 's'}` : `${-n} day${n === -1 ? '' : 's'} overdue`);

/** pt.567 — when the supplier must be paid; the requester is reminded to ask Accounts 1 week / 3 working days before and on the day */
function DueRow({ po, onEdit }) {
  const d = po.payment_due;
  if (!d && !po.can_set_pay_due) return null;
  return (
    <div className="mb-3 rounded-lg border border-line px-3 py-2 text-[12.5px] flex items-center justify-between gap-2 flex-wrap" data-testid="po-pay-due">
      <div>{d ? <><b data-testid="po-pay-due-date">Payment due {fmtDate(d.date)}</b> <span className={d.in_days < 0 ? 'text-rust font-semibold' : 'text-ink/55'} data-testid="po-pay-due-in">· {inDays(d.in_days)}</span>
        <div className="text-[11.5px] text-ink/50 mt-0.5" data-testid="po-pay-due-stages">Reminders to the requester: {d.stages.map((x) => <span key={x.key} className={x.sent_at && !x.skipped ? 'text-moss' : ''} data-testid={`po-pay-due-stage-${x.key}`}>{STAGE_TXT[x.key]} ({fmtDate(x.on)}){x.sent_at ? (x.skipped ? ' — skipped' : ' ✓ sent') : ''}</span>).reduce((a, x, i) => (i ? [...a, ' · ', x] : [x]), [])}</div></>
        : <span className="text-ink/55" data-testid="po-pay-due-none">No payment due date yet — set one and the requester is reminded 1 week before, 3 working days before and on the day to ask Accounts.</span>}</div>
      {po.can_set_pay_due && <button className="btn-ghost !py-1 !px-2.5 text-[12px]" onClick={onEdit} data-testid="po-pay-due-edit"><CalendarClock size={13} /> {d ? 'Change' : 'Set due date'}</button>}
    </div>
  );
}

/** pt.443 / pt.517 — payments on a purchase order: buyer asks (advance / balance after the invoice is approved) → Finance head approves → Accounts pays → supplier + buyer told. */
export function PaymentsCard({ po, canRequest, canApprove, canPay, canStatement, canPdf = true, onChange }) {
  const m = (v) => money(v, po.currency || 'AED');   // pt.544 — payments are in the PO currency
  const toast = useToast();
  const p = po.payments || { rows: [], total: po.total, requested: 0, paid: 0, remaining: po.total };
  const [modal, setModal] = useState(null); // 'request' | {pay: row} | {reject: row}
  const [form, setForm] = useState({ kind: 'advance', pct: '50', amount: '', note: '', file: null });
  const [pay, setPay] = useState({ payment_ref: '', note: '', file: null });
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const approver = p.approver_names?.join(', ') || 'the Finance head';
  const payer = p.payer_names?.join(', ') || 'Accounts';
  const balanceNow = p.balance_ready && p.remaining > 0;
  const accounts = p.accounts_names?.length ? p.accounts_names.join(', ') : payer;
  const [sp, setSp] = useSearchParams();

  const run = async (fn, okMsg) => { setBusy(true); setErr(''); try { const r = await fn(); toast(r?.message || okMsg, 'success'); setModal(null); await onChange?.(); } catch (e) { setErr(e.detail || 'Something went wrong'); toast(e.detail || 'Something went wrong', 'error'); } finally { setBusy(false); } };
  const pick = async (f, set) => { if (!f) return; setBusy(true); setErr(''); try { const r = await upload('/api/procurement/attachments', f); set(r); } catch (e) { setErr(e.detail || e.message || 'Upload failed'); } finally { setBusy(false); } };
  const openRequest = (kind) => { setErr(''); setForm({ kind, pct: '50', amount: '', note: '', file: null }); setModal('request'); };
  const firstKind = po.is_bill ? (p.requested || p.paid ? 'balance' : 'full') : balanceNow ? 'balance' : 'advance';
  useEffect(() => {   // pt.566 — '?ask=pay' (request page / reminder link) opens the form straight away
    if (sp.get('ask') !== 'pay') return;
    if (canRequest && p.remaining > 0) openRequest(firstKind);
    sp.delete('ask'); setSp(sp, { replace: true });
  }, [canRequest]); // eslint-disable-line react-hooks/exhaustive-deps
  const nudge = po.pay_nudge;
  const [dueVal, setDueVal] = useState('');
  const openDue = () => { setErr(''); setDueVal(po.payment_due?.date || ''); setModal('due'); };
  const saveDue = (v) => run(() => put(`/api/procurement/purchase-orders/${po.po_id}/payment-due`, { due_date: v || null }), v ? 'Payment due date saved' : 'Payment due date removed');
  const preview = form.kind === 'advance' ? (form.pct ? Number(p.total) * Number(form.pct) / 100 : Number(form.amount || 0)) : form.kind === 'balance' ? (form.amount ? Number(form.amount) : p.remaining) : p.total;
  const submit = () => run(() => post(`/api/procurement/purchase-orders/${po.po_id}/payment-requests`, { kind: form.kind, pct: form.kind === 'advance' && form.pct ? Number(form.pct) : undefined, amount: form.amount ? Number(form.amount) : undefined, note: form.note || undefined, file_id: form.file?.file_id || undefined }));
  const approve = (r) => run(() => post(`/api/procurement/payment-requests/${r.req_id}/approve`, {}));
  const reject = () => run(() => post(`/api/procurement/payment-requests/${modal.reject.req_id}/reject`, { note: reason }));
  const proofMode = modal?.pay?.status === 'paid';   // pt.568 — after a one-tap 'Paid'
  const markPaid = () => run(() => post(`/api/procurement/payment-requests/${modal.pay.req_id}/${proofMode ? 'proof' : 'paid'}`, { payment_ref: pay.payment_ref, note: pay.note, file_id: pay.file?.file_id || undefined }));
  const paidLater = () => run(() => post(`/api/procurement/payment-requests/${modal.pay.req_id}/paid`, { later: true, note: pay.note || undefined }));
  const sendStatement = () => { if (window.confirm(`E-mail the payment statement for ${po.number} to ${po.supplier?.name} (PDF attached) and send a WhatsApp note?`)) run(() => post(`/api/procurement/purchase-orders/${po.po_id}/payment-statement/send`, {})); };
  const lastSt = (po.payment_statements || []).slice(-1)[0];
  const lock = po.payment_lock || {};   // pt.590 — no payment before the supplier accepts (or the goods / service are received)
  const [relReason, setRelReason] = useState('');
  const release = () => run(() => post(`/api/procurement/purchase-orders/${po.po_id}/payment-release`, { reason: relReason }));
  const withdraw = (r) => { if (window.confirm(`Withdraw ${r.number}?`)) run(() => post(`/api/procurement/payment-requests/${r.req_id}/cancel`, {}), `${r.number} withdrawn`); };

  return (
    <>
      <Card title={`Payments · ${p.rows.length}`} className="rise rise-2" testId="po-payments"
        right={canRequest && !lock.locked && p.remaining > 0 && (po.is_bill   // pt.560 — bill PO: one 'Ask for payment' for the bill amount (balance once something was asked)
          ? <button className="btn-dark !py-1.5 !px-3 text-[12px]" onClick={() => openRequest(firstKind)} disabled={busy} data-testid="po-pay-request-btn"><Wallet size={14} /> Ask for payment</button>
          : balanceNow
          ? <button className="btn-dark !py-1.5 !px-3 text-[12px]" onClick={() => openRequest('balance')} disabled={busy} data-testid="po-pay-balance-btn"><Wallet size={14} /> Ask for balance</button>
          : <button className="btn-dark !py-1.5 !px-3 text-[12px]" onClick={() => openRequest('advance')} disabled={busy} data-testid="po-pay-request-btn"><Wallet size={14} /> Ask for payment</button>)}>
        <div className="grid grid-cols-3 gap-2 text-[12px] mb-3" data-testid="po-pay-summary">
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Paid</div><div className="num font-bold text-green" data-testid="po-pay-paid">{m(p.paid)}</div></div>
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Requested</div><div className="num font-bold text-amber" data-testid="po-pay-requested">{m(p.requested)}</div></div>
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Still unpaid</div><div className="num font-bold" data-testid="po-pay-remaining">{m(p.remaining)}</div></div>
        </div>
        {lock.locked && <div className="mb-3"><Notice tone="warn" testId="po-pay-locked"><div className="flex items-start justify-between gap-3 flex-wrap"><span>🔒 <b>Payment locked.</b> {lock.text} Only {(lock.release_names || []).join(', ')} can open it earlier.</span>
          {lock.can_release && <button className="btn-dark !py-1 !px-2.5 text-[12px] shrink-0" onClick={() => { setErr(''); setRelReason(''); setModal('release'); }} data-testid="po-pay-release-btn">Open payment now</button>}</div></Notice></div>}
        {lock.released && <div className="mb-2 text-[11.5px] text-ink/55" data-testid="po-pay-released">Payment opened before the supplier accepted — {lock.released.by?.name} · {fmtDateTime(lock.released.at)} · “{lock.released.reason}”</div>}
        <DueRow po={po} onEdit={openDue} />
        {canRequest && !lock.locked && p.rows.length === 0 && !po.is_bill && p.remaining > 0 && <div className="mb-3"><Notice tone="info" testId="po-pay-hint"><b>This PO is issued.</b> When the payment is due, press <b>Ask for payment</b> here — {accounts} (Accounts) are told at once, {approver} approves, then {payer} pays.</Notice></div>}
        <div className="text-[11.5px] text-ink/50 mb-2" data-testid="po-pay-flow">Ask → Accounts ({accounts}) told at once → {approver} approves → {payer} pays, records the bank reference and attaches the payment slip → the supplier and the buyer are told (slip attached).{po.is_bill ? '' : " The balance can be asked once the supplier's invoice is approved."}</div>
        {p.rows.length === 0 ? <div className="text-[12.5px] text-ink/50" data-testid="po-pay-empty">{canRequest ? (po.is_bill ? 'Nothing asked yet — use “Ask for payment” for the bill amount.' : 'Nothing asked yet — use “Ask for payment” for the advance (e.g. 50%).') : 'No payment requested yet.'}</div> : (
          <ul className="space-y-2">
            {p.rows.map((r) => <PayRow key={r.req_id} r={r} p={p} busy={busy} canApprove={canApprove} canPay={canPay} canRequest={canRequest} onApprove={approve}
              onReject={(x) => { setErr(''); setReason(''); setModal({ reject: x }); }} onPay={(x) => { setErr(''); setPay({ payment_ref: '', note: '', file: null }); setModal({ pay: x }); }} onWithdraw={withdraw} />)}
          </ul>
        )}
        {nudge?.status === 'sent' && <div className="mt-2 text-[11.5px] text-ink/50 flex items-center gap-1" data-testid="po-pay-nudge"><BellRing size={12} /> {first(nudge.name)} was reminded to ask for the payment{nudge.backfill ? ' (one-time reminder)' : ''} · {fmtDateTime(nudge.at)} · WhatsApp {nudge.whatsapp || '—'} · e-mail {nudge.email || '—'}</div>}
        {p.paid > 0 && (
          <div className="mt-3 pt-3 border-t border-line flex items-center gap-2 flex-wrap text-[12px]" data-testid="po-statement">
            <span className="font-semibold">Payment statement</span>
            {canPdf && <button className="btn-ghost !py-1 !px-2.5 text-[12px]" onClick={() => openPdf(`/api/procurement/purchase-orders/${po.po_id}/payment-statement.pdf`)} data-testid="po-statement-pdf"><FileText size={13} /> PDF</button>}
            {canStatement && <button className="btn-dark !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={sendStatement} data-testid="po-statement-send"><Send size={13} /> Send to supplier</button>}
            {lastSt && <span className="text-ink/55" data-testid="po-statement-last">last sent {fmtDateTime(lastSt.at)} to {lastSt.to} · e-mail {lastSt.email} · WhatsApp {lastSt.whatsapp}</span>}
          </div>
        )}
      </Card>

      <Modal open={modal === 'release'} onClose={() => setModal(null)} width="max-w-md" title={`Open the payment · ${po.number}`} testId="po-pay-release-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-pay-release-error">{err}</Notice></div>}
        <Notice tone="warn">{po.supplier?.name} has not accepted this PO and nothing is received yet. Opening the payment is recorded on the PO with your name and reason.</Notice>
        <Field label="Why open it now?" className="mt-3"><Textarea rows={3} value={relReason} onChange={(e) => setRelReason(e.target.value)} placeholder="e.g. Supplier confirmed by phone — advance needed before production" data-testid="po-pay-release-reason" /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)} data-testid="po-pay-release-cancel">Cancel</button>
          <button className="btn-dark" disabled={busy || relReason.trim().length < 5} onClick={release} data-testid="po-pay-release-confirm">{busy ? 'Opening…' : 'Open payment'}</button></div>
      </Modal>

      <Modal open={modal === 'request'} onClose={() => setModal(null)} width="max-w-md" title={`Ask for a payment · ${po.number}`} testId="po-pay-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-pay-error">{err}</Notice></div>}
        <Notice tone="info" testId="po-pay-modal-info">{accounts} (Accounts) are told at once; {approver} approves it first (WhatsApp + e-mail with the PO PDF), then {payer} pays. PO total <b className="num">{m(p.total)}</b>, still unpaid <b className="num">{m(p.remaining)}</b>{po.payment_terms ? <> · terms: {po.payment_terms}</> : null}.</Notice>
        <div className="grid grid-cols-2 gap-3 mt-3">
          <Field label="What to pay"><Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value, amount: '' })} data-testid="po-pay-kind">
            <option value="advance">Advance (part of the PO)</option>{p.balance_ready && <option value="balance">Balance (what is left)</option>}{!(p.requested || p.paid) && <option value="full">Full PO amount</option>}
          </Select></Field>
          {form.kind === 'advance' && <Field label="Advance %"><Input type="number" min="1" max="100" value={form.pct} onChange={(e) => setForm({ ...form, pct: e.target.value, amount: '' })} data-testid="po-pay-pct" /></Field>}
          {form.kind !== 'full' && <Field label={form.kind === 'advance' ? `or exact amount (${po.currency || 'AED'})` : `Amount (${po.currency || 'AED'}, blank = all that is left)`}><Input type="number" min="0" step="0.01" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value, pct: form.kind === 'advance' && e.target.value ? '' : form.pct })} data-testid="po-pay-amount" /></Field>}
        </div>
        {!p.balance_ready && <div className="text-[11.5px] text-ink/50 mt-2" data-testid="po-pay-balance-hint">“Balance” appears once the supplier's invoice for this PO is approved.</div>}
        <div className="text-[13px] mt-2">{approver} will be asked to approve <b className="num" data-testid="po-pay-preview">{m(preview)}</b> to {po.supplier?.name}.</div>
        <Field label="Note (optional)" className="mt-3"><Textarea value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="e.g. 50% advance as per proforma PI-1042, bank details on the proforma" data-testid="po-pay-note" /></Field>
        <FilePick file={form.file} onFile={(f) => pick(f, (r) => setForm((x) => ({ ...x, file: r })))} busy={busy} label="Attach proforma / bank details" testId="po-pay-attach" />
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || !(preview > 0)} onClick={submit} data-testid="po-pay-send"><Wallet size={15} /> Send for approval</button></div>
      </Modal>

      <Modal open={modal === 'due'} onClose={() => setModal(null)} width="max-w-sm" title={`Payment due date · ${po.number}`} testId="po-pay-due-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-pay-due-error">{err}</Notice></div>}
        <Field label="The supplier must be paid by"><DateInput value={dueVal} onChange={(e) => setDueVal(e.target.value)} data-testid="po-pay-due-input" /></Field>
        <div className="text-[11.5px] text-ink/55 mt-2">{first(po.requested_by?.name) || 'The requester'} is reminded on WhatsApp + e-mail 1 week before, 3 working days before and on the day — as long as the payment is not asked for yet.{po.payment_terms ? ` Terms: ${po.payment_terms}.` : ''}</div>
        <div className="flex justify-end gap-2 mt-4">
          {po.payment_due && <button className="btn-ghost text-rust mr-auto" disabled={busy} onClick={() => saveDue('')} data-testid="po-pay-due-clear">Remove</button>}
          <button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || !dueVal} onClick={() => saveDue(dueVal)} data-testid="po-pay-due-save"><CalendarClock size={15} /> Save</button></div>
      </Modal>

      <Modal open={!!modal?.reject} onClose={() => setModal(null)} width="max-w-md" title={modal?.reject ? `Reject ${modal.reject.number}` : ''} testId="po-pay-reject-modal">
        {err && <div className="mb-3"><Notice tone="error">{err}</Notice></div>}
        {modal?.reject && <Notice tone="info">{KIND[modal.reject.kind]}{pct(modal.reject)} <b className="num">{m(modal.reject.amount)}</b> to {po.supplier?.name} goes back to {first(modal.reject.requested_by?.name)} with your reason.</Notice>}
        <Field label="Reason" className="mt-3"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} data-testid="po-pay-reject-note" autoFocus /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)} data-testid="po-pay-reject-cancel">Back</button>
          <button className="btn-danger" disabled={busy || reason.trim().length < 3} onClick={reject} data-testid="po-pay-reject-confirm"><XCircle size={15} /> Reject</button></div>
      </Modal>

      <Modal open={!!modal?.pay} onClose={() => setModal(null)} width="max-w-md" title={modal?.pay ? (proofMode ? `Reference + slip · ${modal.pay.number}` : `Mark ${modal.pay.number} as paid`) : ''} testId="po-paid-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-paid-error">{err}</Notice></div>}
        {modal?.pay && <Notice tone="info">{KIND[modal.pay.kind]}{pct(modal.pay)} <b className="num">{m(modal.pay.amount)}</b> to {po.supplier?.name}. Once you confirm, {first(modal.pay.requested_by?.name)} and the supplier are told on WhatsApp and e-mail, with the payment slip attached.</Notice>}
        <Field label="Bank / transfer reference" className="mt-3"><Input value={pay.payment_ref} onChange={(e) => setPay({ ...pay, payment_ref: e.target.value })} placeholder="e.g. TT 2026-11-14 ENBD 48213" data-testid="po-paid-ref" autoFocus /></Field>
        <Field label="Note (optional)" className="mt-3"><Input value={pay.note} onChange={(e) => setPay({ ...pay, note: e.target.value })} data-testid="po-paid-note" /></Field>
        <FilePick file={pay.file} onFile={(f) => pick(f, (r) => setPay((x) => ({ ...x, file: r })))} busy={busy} label="Attach payment slip (required)" testId="po-paid-slip" />
        {!pay.file && <div className="text-[11.5px] text-rust mt-1" data-testid="po-paid-slip-required">The payment slip (PDF or photo) is required before you can confirm.</div>}
        <div className="flex justify-end gap-2 mt-4 flex-wrap"><button className="btn-ghost mr-auto" onClick={() => setModal(null)}>Back</button>
          {!proofMode && <button className="btn-ghost" disabled={busy} onClick={paidLater} title="Records the payment now; add the reference + slip later — the buyer and the supplier are told once they are in" data-testid="po-paid-later">Paid — slip later</button>}
          <button className="btn-success" disabled={busy || !pay.payment_ref.trim() || !pay.file} onClick={markPaid} data-testid="po-paid-confirm"><CheckCircle2 size={15} /> {proofMode ? 'Save & send advice' : 'Confirm paid'}</button></div>
      </Modal>
    </>
  );
}
