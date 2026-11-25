import React, { useEffect, useState } from 'react';
import { AlertTriangle, Mail } from 'lucide-react';
import { put, post } from '../api';
import { Modal, Field, Input, Notice, useToast } from '../ui';
import { fmtDateTime } from '../format';

/** pt.598 — a PO is not issued without the supplier's e-mail, mobile and WhatsApp; a failed / bounced e-mail is fixed from the PO */
const digits = (v) => String(v || '').replace(/\D/g, '').length;
export const contactsSeed = (po) => ({ email: po.supplier_contacts?.email || '', phone: po.supplier_contacts?.phone || '', whatsapp: po.supplier_contacts?.whatsapp || '' });
export const contactsReady = (v) => /^[^@\s]+@[^@\s]+\.[^@\s]+/.test(v.email.trim()) && digits(v.phone) >= 9 && digits(v.whatsapp) >= 9;
export const contactsChanged = (po, v) => ['email', 'phone', 'whatsapp'].some((k) => (v[k] || '').trim() !== (po.supplier_contacts?.[k] || ''));

export function ContactFields({ value, onChange, testPrefix = 'po-contacts' }) {
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value });
  return (
    <div className="space-y-2" data-testid={`${testPrefix}-fields`}>
      <Field label="Supplier e-mail"><Input value={value.email} onChange={set('email')} placeholder="sales@supplier.com" data-testid={`${testPrefix}-email`} /></Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Mobile"><Input value={value.phone} onChange={set('phone')} placeholder="+971 50 123 4567" data-testid={`${testPrefix}-phone`} /></Field>
        <Field label="WhatsApp"><Input value={value.whatsapp} onChange={set('whatsapp')} placeholder="+971 50 123 4567" data-testid={`${testPrefix}-whatsapp`} /></Field>
      </div>
      {value.phone && !value.whatsapp && (
        <button type="button" className="text-[12px] font-semibold text-rose-700 hover:underline" onClick={() => onChange({ ...value, whatsapp: value.phone })} data-testid={`${testPrefix}-same`}>WhatsApp is the same as the mobile</button>
      )}
    </div>
  );
}

export function EmailProblemBanner({ po, onFix }) {
  const p = po.email_problem;
  if (!p) return null;
  return (
    <div className="mb-4" data-testid="po-email-problem">
      <Notice tone="error">
        <div className="flex flex-wrap items-center gap-3">
          <AlertTriangle size={16} className="shrink-0" />
          <span className="flex-1 min-w-[220px]"><b>The e-mail to {p.to || 'the supplier'} {p.kind === 'bounced' ? 'bounced back' : 'could not be sent'}</b> ({fmtDateTime(p.at)}) — {String(p.reason || '').replace(/[.\s]+$/, '')}. Fix the supplier's e-mail and send it again.</span>
          {onFix && <button className="btn-primary !py-1.5" onClick={onFix} data-testid="po-email-problem-fix"><Mail size={14} /> Fix e-mail & send again</button>}
        </div>
      </Notice>
    </div>
  );
}

export function FixContactsModal({ po, open, onClose, onDone, canEmail }) {
  const toast = useToast();
  const [v, setV] = useState(contactsSeed(po));
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) setV(contactsSeed(po)); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    setBusy(true);
    try {
      await put(`/api/procurement/purchase-orders/${po.po_id}/supplier-contacts`, v);
      if (canEmail) {
        const r = await post(`/api/procurement/purchase-orders/${po.po_id}/email-supplier`, {});
        toast(`${po.number} e-mailed again to ${r.to}`, 'success');
      } else toast('Supplier contacts saved', 'success');
      onDone();
    } catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} width="max-w-md" title={`Fix ${po.supplier?.name || 'supplier'} contacts`} testId="po-fix-contacts-modal">
      <Notice tone="info">Saved on the supplier card too, so the next PO goes to the right address.</Notice>
      <div className="mt-3"><ContactFields value={v} onChange={setV} testPrefix="po-fix-contacts" /></div>
      <div className="flex justify-end gap-2 mt-4">
        <button className="btn-ghost" onClick={onClose}>Back</button>
        <button className="btn-primary" disabled={busy || !contactsReady(v)} onClick={save} data-testid="po-fix-contacts-save"><Mail size={15} /> {canEmail ? 'Save & e-mail again' : 'Save'}</button>
      </div>
    </Modal>
  );
}
