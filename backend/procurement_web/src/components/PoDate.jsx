import React, { useEffect, useState } from 'react';
import { CalendarClock, RotateCcw } from 'lucide-react';
import { put } from '../api';
import { Modal, Field, Input, Textarea, Notice, useToast } from '../ui';
import { fmtDate, fmtDateTime, todayISO } from '../format';

/* pt.545 — back-dated PO date (supplier asks for an earlier PO, e.g. imports from India). Only on a DRAFT PO, only the people
   under Settings → 'Can set a back-dated PO date' (Vibin, 007, Tharique) or a SuperAdmin. The buyer then issues the PO as usual. */
export function PoDateNote({ po }) {
  if (!po.po_date) return null;
  return (
    <span className="block text-[11px] text-amber font-normal" data-testid="po-date-backdated">
      back-dated by {po.po_date_set_by?.name || '—'}{po.po_date_reason ? ` · ${po.po_date_reason}` : ''}
    </span>
  );
}

export function PoDateModal({ po, open, onClose, onSaved }) {
  const toast = useToast();
  const [f, setF] = useState({ po_date: '', reason: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => { if (open) { setErr(''); setF({ po_date: (po.po_date || todayISO()).slice(0, 10), reason: po.po_date_reason || '' }); } }, [open, po.po_date, po.po_date_reason]);
  const send = async (body, ok) => {
    setBusy(true); setErr('');
    try { await put(`/api/procurement/purchase-orders/${po.po_id}/po-date`, body); toast(ok, 'success'); onClose(); await onSaved?.(); }
    catch (e) { setErr(e.detail || 'Could not save the PO date'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={`PO date · ${po.number}`} testId="po-date-modal">
      {err && <div className="mb-3"><Notice tone="error" testId="po-date-error">{err}</Notice></div>}
      <div className="text-[12.5px] text-ink/60 mb-3">Printed on the PO PDF instead of today's date. The real dates stay in the history — created {fmtDateTime(po.created_at)}.</div>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="PO date"><Input type="date" max={todayISO()} value={f.po_date} onChange={(e) => setF({ ...f, po_date: e.target.value })} data-testid="po-date-input" /></Field>
        <Field label="Reason" className="sm:col-span-2" hint="e.g. Supplier asked for a PO dated before shipment"><Textarea rows={2} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} data-testid="po-date-reason" /></Field>
      </div>
      <div className="flex flex-wrap justify-between gap-2 mt-5">
        {po.po_date ? <button className="btn-ghost" disabled={busy} onClick={() => send({ po_date: '' }, 'PO date back to the real date')} data-testid="po-date-clear"><RotateCcw size={14} /> Use the real date</button> : <span />}
        <div className="flex gap-2">
          <button className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary" disabled={busy || !f.po_date || !f.reason.trim()} onClick={() => send(f, `PO date set to ${fmtDate(f.po_date)}`)} data-testid="po-date-save"><CalendarClock size={14} /> Save PO date</button>
        </div>
      </div>
    </Modal>
  );
}
