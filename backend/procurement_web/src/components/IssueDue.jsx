import React from 'react';
import { Send } from 'lucide-react';
import { Modal, Field, Notice } from '../ui';
import { DateInput } from './DateInput';
import { fmtDate } from '../format';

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

export function IssueModal({ po, open, onClose, onIssue, busy, value, skip, setValue, setSkip }) {
  return (
    <Modal open={open} onClose={onClose} width="max-w-sm" title={`Issue ${po.number} to ${po.supplier?.name || 'the supplier'}`} testId="po-issue-modal">
      <Notice tone="info" testId="po-issue-due-note">{po.requested_by?.name ? `${String(po.requested_by.name).split(' ')[0]} is` : 'The requester is'} reminded to ask Accounts 1 week before, 3 working days before and on the due date.{po.due_suggestion ? ` Suggested from the terms: ${fmtDate(po.due_suggestion)}.` : ''}</Notice>
      <div className="mt-3"><DueFields value={value} skip={skip} onChange={setValue} onSkip={setSkip} terms={po.payment_terms} testPrefix="po-issue-due" /></div>
      <div className="flex justify-end gap-2 mt-4">
        <button className="btn-ghost" onClick={onClose}>Back</button>
        <button className="btn-primary" disabled={busy || !dueReady(value, skip)} onClick={onIssue} data-testid="po-issue-confirm"><Send size={15} /> Issue to supplier</button>
      </div>
    </Modal>
  );
}
