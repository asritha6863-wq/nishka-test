import React, { useEffect, useState } from 'react';
import { Send } from 'lucide-react';
import { put } from '../api';
import { Modal, Field, Notice, useToast } from '../ui';
import { DateInput } from './DateInput';
import { fmtDate, todayISO } from '../format';
import { ContactFields, contactsSeed, contactsReady, contactsChanged } from './SupplierContacts';

/** pt.568 — payment due date asked when a PO is issued: pre-filled from the terms; skipping needs a deliberate tick */
export function DueFields({ value, skip, onChange, onSkip, terms, testPrefix = 'issue-due' }) {
  return (
    <div data-testid={`${testPrefix}-fields`}>
      <Field label="Payment due date" hint={terms ? `Terms: ${terms}` : 'When the supplier must be paid'}>
        <DateInput value={skip ? '' : value} disabled={skip} onChange={(e) => onChange(e.target.value)} data-testid={`${testPrefix}-input`} />
      </Field>
      <label className="flex items-center gap-2 mt-2 text-[12.5px] text-ink/70 cursor-pointer" data-testid={`${testPrefix}-skip-label`}>
        <input type="checkbox" checked={skip} onChange={(e) => onSkip(e.target.checked)} data-testid={`${testPrefix}-skip`} /> No due date — skip it for this PO
      </label>
    </div>
  );
}

export const dueBody = (value, skip) => (skip ? { no_due_date: true } : { payment_due_date: value || undefined });
export const dueReady = (value, skip) => skip || !!value;

const reminderWhen = (value, skip) => {   // pt.598 — only the reminders that can still happen
  const days = value && !skip ? Math.round((new Date(value) - new Date(todayISO())) / 864e5) : 99;
  if (days >= 7) return 'reminded to ask Accounts 1 week before, 3 working days before and on the due date';
  if (days >= 3) return 'reminded to ask Accounts 3 working days before and on the due date';
  return days > 0 ? 'reminded to ask Accounts on the due date' : 'reminded today to ask Accounts — the payment is due now';
};

export function IssueModal({ po, open, onClose, onIssue, busy, value, skip, setValue, setSkip }) {
  const toast = useToast();
  const [c, setC] = useState(contactsSeed(po));
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (open) setC(contactsSeed(po)); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const missing = po.supplier_contacts?.missing || [];
  const issue = async () => {
    if (contactsChanged(po, c)) {
      setSaving(true);
      try { await put(`/api/procurement/purchase-orders/${po.po_id}/supplier-contacts`, c); }
      catch (e) { toast(e.detail || 'Could not save the supplier contacts', 'error'); setSaving(false); return; }
      setSaving(false);
    }
    onIssue();
  };
  return (
    <Modal open={open} onClose={onClose} width="max-w-md" title={`Issue ${po.number} to ${po.supplier?.name || 'the supplier'}`} testId="po-issue-modal">
      <Notice tone="info" testId="po-issue-due-note">{po.requested_by?.name ? `${String(po.requested_by.name).split(' ')[0]} is` : 'The requester is'} {reminderWhen(value, skip)}.{po.due_suggestion ? ` Suggested from the terms: ${fmtDate(po.due_suggestion)}.` : ''}</Notice>
      <div className="mt-3"><DueFields value={value} skip={skip} onChange={setValue} onSkip={setSkip} terms={po.payment_terms} testPrefix="po-issue-due" /></div>
      <div className="mt-4 pt-3 border-t border-ink/10" data-testid="po-issue-contacts">
        <div className="text-[12.5px] font-semibold text-ink/70 mb-2">The PO goes to the supplier by e-mail and WhatsApp</div>
        {missing.length > 0 && <div className="mb-2"><Notice tone="warn" testId="po-issue-contacts-missing">Add the supplier's {missing.join(' and ')} — the PO cannot be issued without them.</Notice></div>}
        <ContactFields value={c} onChange={setC} testPrefix="po-issue-contacts" />
      </div>
      <div className="flex justify-end gap-2 mt-4">
        <button className="btn-ghost" onClick={onClose}>Back</button>
        <button className="btn-primary" disabled={busy || saving || !dueReady(value, skip) || !contactsReady(c)} onClick={issue} data-testid="po-issue-confirm"><Send size={15} /> Issue to supplier</button>
      </div>
    </Modal>
  );
}
