import React, { useEffect, useState } from 'react';
import { CalendarClock, RotateCcw } from 'lucide-react';
import { put } from '../api';
import { Modal, Field, Textarea, Notice, useToast } from '../ui';
import { fmtDate, fmtDateTime } from '../format';
import { DateInput } from './DateInput';

/* pt.545 — back-dated PO date (supplier asks for an earlier PO, e.g. imports from India). Only the people under Settings →
   'Can set a back-dated PO date' (Vibin, 007, Tharique) or a SuperAdmin. pt.548 — also on 'Create PO' and after the PO is issued
   (the PO gets a new version and the PDF has to be re-sent to the supplier). */
export const uaeToday = () => new Date(Date.now() + 4 * 3600e3).toISOString().slice(0, 10);
export const daysBack = (n) => new Date(Date.parse(`${uaeToday()}T00:00:00Z`) - n * 864e5).toISOString().slice(0, 10);
const QUICK = [7, 10, 14];

export function PoDateNote({ po }) {
  if (!po.po_date) return null;
  return (
    <span className="block text-[11px] text-amber font-normal" data-testid="po-date-backdated">
      back-dated by {po.po_date_set_by?.name || '—'}{po.po_date_reason ? ` · ${po.po_date_reason}` : ''}
    </span>
  );
}

const Chip = ({ on, off, onClick, testId, children }) => (
  <button type="button" onClick={onClick} disabled={off} data-testid={testId} title={off ? 'Beyond the back-date limit' : undefined}
    className={`pill !py-1 !px-3 border transition-colors ${on ? 'bg-ink text-white border-ink' : off ? 'bg-white text-ink/25 border-ink/10 line-through cursor-not-allowed' : 'bg-white text-ink/65 border-ink/15 hover:border-brand hover:text-brand'}`}>{children}</button>
);

/** pt.549 — the date is earlier than the back-date limit allows */
export const tooEarly = (iso, limit) => !!iso && !!limit?.earliest && iso < limit.earliest;
/** too early for the limit or in the future → cannot be saved */
export const badPoDate = (iso, limit) => tooEarly(iso, limit) || (!!iso && iso > uaeToday());

/** Quick "7 / 10 / 14 days back" + a dd/mm/yyyy picker + the reason. value '' = the real date (allowReal). */
export function PoDateFields({ value, reason, onChange, testId = 'po-date', allowReal = false, limit }) {
  const set = (patch) => onChange({ po_date: value, reason, ...patch });
  const early = tooEarly(value, limit);
  return (
    <div className="space-y-3" data-testid={`${testId}-fields`}>
      <div className="flex flex-wrap gap-1.5">
        {allowReal && <Chip on={!value} onClick={() => set({ po_date: '' })} testId={`${testId}-quick-0`}>Today (real date)</Chip>}
        {QUICK.map((n) => <Chip key={n} on={value === daysBack(n)} off={tooEarly(daysBack(n), limit)} onClick={() => set({ po_date: daysBack(n) })} testId={`${testId}-quick-${n}`}>{n} days back</Chip>)}
      </div>
      {limit?.note && <div className={`text-[11.5px] font-semibold ${early ? 'text-rust' : 'text-ink/50'}`} data-testid={`${testId}-limit`}>
        {early ? `${fmtDate(value)} is too far back. ` : ''}{limit.note}. Only SuperAdmin or 007 can change this limit.
      </div>}
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="PO date" hint={value ? `Printed on the PO as ${fmtDate(value)}` : 'Today\u2019s date is printed on the PO'}>
          <DateInput emitOutOfRange min={limit?.earliest} max={uaeToday()} value={value} onChange={(e) => set({ po_date: e.target.value })} data-testid={`${testId}-input`} />
        </Field>
        {!!value && <Field label="Reason (required)" className="sm:col-span-2" hint="e.g. Supplier asked for a PO dated before shipment">
          <Textarea rows={2} value={reason} onChange={(e) => set({ reason: e.target.value })} data-testid={`${testId}-reason`} />
        </Field>}
      </div>
    </div>
  );
}

export function PoDateResend({ po }) {
  if (!po.po_date_resend) return null;
  return (
    <Notice tone="warn" testId="po-date-resend">
      The PO date was changed after the PO was issued — this is now <b>version {po.version}</b>. Re-send the new PDF to {po.supplier?.name || 'the supplier'} with <b>Send to supplier</b> or <b>E-mail again</b>.
    </Notice>
  );
}

export function PoDateModal({ po, open, onClose, onSaved }) {
  const toast = useToast();
  const [f, setF] = useState({ po_date: '', reason: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const issued = po.status !== 'draft';
  useEffect(() => { if (open) { setErr(''); setF({ po_date: (po.po_date || '').slice(0, 10), reason: po.po_date_reason || '' }); } }, [open, po.po_date, po.po_date_reason]);
  const send = async (body, ok) => {
    setBusy(true); setErr('');
    try { await put(`/api/procurement/purchase-orders/${po.po_id}/po-date`, body); toast(issued ? `${ok} — re-send the new PDF to the supplier` : ok, 'success'); onClose(); await onSaved?.(); }
    catch (e) { setErr(e.detail || 'Could not save the PO date'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={`PO date · ${po.number}`} testId="po-date-modal">
      {err && <div className="mb-3"><Notice tone="error" testId="po-date-error">{err}</Notice></div>}
      {issued && <div className="mb-3"><Notice tone="warn" testId="po-date-issued-note">This PO is already {po.status === 'issued' ? 'issued' : po.status.replace('_', ' ')}. Saving makes it <b>version {Number(po.version || 0) + 1}</b> — then re-send the new PDF to the supplier.</Notice></div>}
      <div className="text-[12.5px] text-ink/60 mb-3">Printed on the PO PDF instead of the real date. The real dates stay in the history — created {fmtDateTime(po.created_at)}{po.issued_at ? `, issued ${fmtDateTime(po.issued_at)}` : ''}.</div>
      <PoDateFields value={f.po_date} reason={f.reason} onChange={setF} limit={po.po_date_limit} />
      {!f.po_date && <div className="text-[11.5px] text-ink/45 mt-2" data-testid="po-date-pick-hint">Pick 7 / 10 / 14 days back or type a date (dd/mm/yyyy).</div>}
      <div className="flex flex-wrap justify-between gap-2 mt-5">
        {po.po_date ? <button className="btn-ghost" disabled={busy} onClick={() => send({ po_date: '' }, 'PO date back to the real date')} data-testid="po-date-clear"><RotateCcw size={14} /> Use the real date</button> : <span />}
        <div className="flex gap-2">
          <button className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary" disabled={busy || !f.po_date || !f.reason.trim() || badPoDate(f.po_date, po.po_date_limit) || (f.po_date === (po.po_date || '') && f.reason.trim() === (po.po_date_reason || ''))} onClick={() => send(f, `PO date set to ${fmtDate(f.po_date)}`)} data-testid="po-date-save"><CalendarClock size={14} /> Save PO date</button>
        </div>
      </div>
    </Modal>
  );
}
