import React, { useRef, useState } from 'react';
import { Wallet, CheckCircle2, Paperclip, Undo2 } from 'lucide-react';
import { post, upload } from '../api';
import { Card, Modal, Field, Input, Textarea, Select, Notice, Badge, useToast } from '../ui';
import { money, fmtDateTime } from '../format';

const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };

/** pt.443 — "Ask Accounts to pay" on a purchase order + the list of requests (requested / paid / withdrawn). */
export function PaymentsCard({ po, canRequest, canPay, onChange }) {
  const toast = useToast();
  const p = po.payments || { rows: [], total: po.total, requested: 0, paid: 0, remaining: po.total };
  const [modal, setModal] = useState(null); // 'request' | {pay: row}
  const [form, setForm] = useState({ kind: 'advance', pct: '50', amount: '', note: '', file: null });
  const [pay, setPay] = useState({ payment_ref: '', note: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const fileRef = useRef(null);

  const openRequest = () => { setErr(''); setForm({ kind: p.requested || p.paid ? 'balance' : 'advance', pct: '50', amount: '', note: '', file: null }); setModal('request'); };
  const preview = form.kind === 'advance' ? (form.pct ? Number(p.total) * Number(form.pct) / 100 : Number(form.amount || 0)) : form.kind === 'balance' ? (form.amount ? Number(form.amount) : p.remaining) : p.total;
  const attach = async (files) => {
    const f = files?.[0]; if (fileRef.current) fileRef.current.value = ''; if (!f) return;
    setBusy(true); setErr('');
    try { const r = await upload('/api/procurement/attachments', f); setForm((x) => ({ ...x, file: r })); }
    catch (e) { setErr(e.detail || e.message || 'Upload failed'); } finally { setBusy(false); }
  };
  const submit = async () => {
    setBusy(true); setErr('');
    try {
      const r = await post(`/api/procurement/purchase-orders/${po.po_id}/payment-requests`, { kind: form.kind, pct: form.kind === 'advance' && form.pct ? Number(form.pct) : undefined, amount: form.amount ? Number(form.amount) : undefined, note: form.note || undefined, file_id: form.file?.file_id || undefined });
      toast(r.message, 'success'); setModal(null); await onChange?.();
    } catch (e) { setErr(e.detail || 'Could not send the request'); } finally { setBusy(false); }
  };
  const markPaid = async () => {
    setBusy(true); setErr('');
    try { const r = await post(`/api/procurement/payment-requests/${modal.pay.req_id}/paid`, pay); toast(r.message, 'success'); setModal(null); setPay({ payment_ref: '', note: '' }); await onChange?.(); }
    catch (e) { setErr(e.detail || 'Could not mark as paid'); } finally { setBusy(false); }
  };
  const withdraw = async (row) => {
    if (!window.confirm(`Withdraw ${row.number}? Accounts will no longer see it.`)) return;
    setBusy(true);
    try { await post(`/api/procurement/payment-requests/${row.req_id}/cancel`, {}); toast(`${row.number} withdrawn`, 'success'); await onChange?.(); }
    catch (e) { toast(e.detail || 'Could not withdraw', 'error'); } finally { setBusy(false); }
  };

  return (
    <>
      <Card title={`Payments · ${p.rows.length}`} className="rise rise-2" testId="po-payments"
        right={canRequest && <button className="btn-dark !py-1.5 !px-3 text-[12px]" onClick={openRequest} disabled={busy} data-testid="po-pay-request-btn"><Wallet size={14} /> Ask Accounts to pay</button>}>
        <div className="grid grid-cols-3 gap-2 text-[12px] mb-3" data-testid="po-pay-summary">
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Paid</div><div className="num font-bold text-green" data-testid="po-pay-paid">{money(p.paid)}</div></div>
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Requested</div><div className="num font-bold text-amber" data-testid="po-pay-requested">{money(p.requested)}</div></div>
          <div className="rounded-lg bg-paper px-3 py-2"><div className="text-ink/50">Still unpaid</div><div className="num font-bold" data-testid="po-pay-remaining">{money(p.remaining)}</div></div>
        </div>
        {p.rows.length === 0 ? <div className="text-[12.5px] text-ink/50" data-testid="po-pay-empty">{canRequest ? 'Nothing asked from Accounts yet — use “Ask Accounts to pay” for an advance or the full amount.' : 'No payment requested yet.'}</div> : (
          <ul className="space-y-2">
            {p.rows.map((r) => (
              <li key={r.req_id} className="rounded-lg border border-line px-3 py-2 text-[12.5px]" data-testid={`po-pay-row-${r.number}`}>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div><span className="num font-bold">{r.number}</span> · {KIND[r.kind]}{r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''} · <b className="num">{money(r.amount)}</b> <Badge status={r.status === 'requested' ? 'pending_finance' : r.status === 'paid' ? 'paid' : 'cancelled'}>{r.status === 'requested' ? 'waiting for Accounts' : r.status === 'cancelled' ? 'withdrawn' : 'paid'}</Badge></div>
                  <div className="flex gap-1">
                    {r.status === 'requested' && canPay && <button className="btn-success !py-1 !px-2.5 text-[12px]" disabled={busy} onClick={() => { setErr(''); setPay({ payment_ref: '', note: '' }); setModal({ pay: r }); }} data-testid={`po-pay-mark-${r.number}`}><CheckCircle2 size={13} /> Mark paid</button>}
                    {r.status === 'requested' && (canRequest || canPay) && <button className="btn-ghost !py-1 !px-2 text-[12px]" disabled={busy} onClick={() => withdraw(r)} data-testid={`po-pay-withdraw-${r.number}`}><Undo2 size={13} /> Withdraw</button>}
                  </div>
                </div>
                <div className="text-ink/55 mt-1">
                  Asked by {r.requested_by?.name} · {fmtDateTime(r.requested_at)}{r.note ? ` · ${r.note}` : ''}{r.file ? <> · <Paperclip size={11} className="inline" /> {r.file.name}</> : ''}
                  {r.status === 'paid' && <span className="text-green"> · paid {fmtDateTime(r.paid_at)} by {r.paid_by?.name} · ref <span className="num">{r.payment_ref}</span></span>}
                  {r.notified?.length ? <span data-testid={`po-pay-notified-${r.number}`}> · told {r.notified.map((n) => `${n.name?.split(' ')[0]} (WA ${n.whatsapp || '—'} · mail ${n.email || '—'})`).join(', ')}</span> : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Modal open={modal === 'request'} onClose={() => setModal(null)} width="max-w-md" title={`Ask Accounts to pay · ${po.number}`} testId="po-pay-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-pay-error">{err}</Notice></div>}
        <Notice tone="info">Accounts (the Finance team in Settings) gets a WhatsApp and an e-mail with the PO PDF{form.file ? ' and the attached document' : ''}. PO total <b className="num">{money(p.total)}</b>, still unpaid <b className="num">{money(p.remaining)}</b>.</Notice>
        <div className="grid grid-cols-2 gap-3 mt-3">
          <Field label="What to pay"><Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value, amount: '' })} data-testid="po-pay-kind">
            <option value="advance">Advance (part of the PO)</option><option value="balance">Balance (what is left)</option>{!(p.requested || p.paid) && <option value="full">Full PO amount</option>}
          </Select></Field>
          {form.kind === 'advance' && <Field label="Advance %"><Input type="number" min="1" max="100" value={form.pct} onChange={(e) => setForm({ ...form, pct: e.target.value, amount: '' })} data-testid="po-pay-pct" /></Field>}
          {form.kind !== 'full' && <Field label={form.kind === 'advance' ? 'or exact amount (AED)' : 'Amount (AED, blank = all that is left)'}><Input type="number" min="0" step="0.01" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value, pct: form.kind === 'advance' && e.target.value ? '' : form.pct })} data-testid="po-pay-amount" /></Field>}
        </div>
        <div className="text-[13px] mt-2">Accounts will be asked to pay <b className="num" data-testid="po-pay-preview">{money(preview)}</b> to {po.supplier?.name}.</div>
        <Field label="Note for Accounts (optional)" className="mt-3"><Textarea value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="e.g. 50% advance as per proforma PI-1042, bank details on the proforma" data-testid="po-pay-note" /></Field>
        <div className="mt-3 flex items-center gap-2 text-[12.5px]">
          <input ref={fileRef} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => attach(e.target.files)} data-testid="po-pay-file-input" />
          <button className="btn-ghost !py-1.5 !px-3 text-[12px]" disabled={busy} onClick={() => fileRef.current?.click()} data-testid="po-pay-attach-btn"><Paperclip size={13} /> {form.file ? 'Replace document' : 'Attach proforma / bank details'}</button>
          {form.file && <span className="text-ink/60" data-testid="po-pay-file-name">{form.file.name}</span>}
        </div>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || !(preview > 0)} onClick={submit} data-testid="po-pay-send"><Wallet size={15} /> Send to Accounts</button></div>
      </Modal>

      <Modal open={!!modal?.pay} onClose={() => setModal(null)} width="max-w-md" title={modal?.pay ? `Mark ${modal.pay.number} as paid` : ''} testId="po-paid-modal">
        {err && <div className="mb-3"><Notice tone="error" testId="po-paid-error">{err}</Notice></div>}
        {modal?.pay && <Notice tone="info">{KIND[modal.pay.kind]} <b className="num">{money(modal.pay.amount)}</b> to {po.supplier?.name}. The buyer and {modal.pay.requested_by?.name?.split(' ')[0]} are told on WhatsApp once you confirm.</Notice>}
        <Field label="Bank / transfer reference" className="mt-3"><Input value={pay.payment_ref} onChange={(e) => setPay({ ...pay, payment_ref: e.target.value })} placeholder="e.g. TT 2026-10-28 ENBD 48213" data-testid="po-paid-ref" autoFocus /></Field>
        <Field label="Note (optional)" className="mt-3"><Input value={pay.note} onChange={(e) => setPay({ ...pay, note: e.target.value })} data-testid="po-paid-note" /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-success" disabled={busy || !pay.payment_ref.trim()} onClick={markPaid} data-testid="po-paid-confirm"><CheckCircle2 size={15} /> Confirm paid</button></div>
      </Modal>
    </>
  );
}
