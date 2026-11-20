import React, { useState } from 'react';
import { ShieldAlert, ShieldCheck, PhoneCall } from 'lucide-react';
import { post } from '../api';
import { Field, Modal, Notice, Textarea, useToast } from '../ui';
import { fmtDateTime } from '../format';

const LABEL = { bank_name: 'Bank', bank_account: 'Account no.', bank_ifsc: 'IFSC', bank_iban: 'IBAN', bank_swift: 'SWIFT', bank_branch: 'Branch', bank_beneficiary: 'Beneficiary' };
export const BANK_KEYS = Object.keys(LABEL);
/** the bank keys of a scan's supplier_details → bill.bank */
export const bankFromScan = (d) => Object.fromEntries(BANK_KEYS.filter((k) => d?.[k]).map((k) => [k, String(d[k])]));
export const bankText = (b) => BANK_KEYS.filter((k) => b?.[k]).map((k) => `${LABEL[k]} ${b[k]}`).join(' · ');

function DiffList({ diff }) {
  return (
    <ul className="mt-1 text-[12.5px] space-y-0.5" data-testid="bank-diff-list">{diff.map((x) => (
      <li key={x.field}><b>{x.label}:</b> card <span className="num">{x.card}</span> → this bill <span className="num font-bold">{x.bill}</span></li>))}</ul>
  );
}

/** pt.556 — on the request page: the bank printed on the bill vs the supplier card */
export function BankCheckNotice({ check }) {
  if (!check?.diff?.length) return null;
  return (
    <div className="mb-4"><Notice tone="error" testId="pr-bank-mismatch">
      <div className="font-bold inline-flex items-center gap-1.5"><ShieldAlert size={15} /> Bank details on this bill differ from {check.supplier || 'the supplier'}'s card</div>
      <DiffList diff={check.diff} />
      <div className="text-[12px] mt-1">The payer must confirm the new details with the supplier by phone before paying — an alert went to the bank-check e-mail when the bill reached Invoices.</div>
    </Notice></div>
  );
}

/** pt.556 — on the invoice page: warning + 'Confirmed with the supplier by phone' (unlocks Mark paid, updates the card) */
export function InvoiceBankCheck({ inv, onDone }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState('');
  const [updateCard, setUpdateCard] = useState(true);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const c = inv.bank_check;
  if (c?.verified) return (
    <Notice tone="success" testId="inv-bank-verified"><span className="inline-flex items-center gap-1.5"><ShieldCheck size={15} /> <b>New bank details confirmed by phone</b></span> — {c.verified.by?.name}, {fmtDateTime(c.verified.at)}: “{c.verified.note}”{c.verified.card_updated ? ' · supplier card updated' : ''}</Notice>
  );
  if (!c?.diff?.length) return null;
  const save = async () => {
    setBusy(true);
    try { await post(`/api/procurement/invoices/${inv.inv_id}/bank-verify`, { note, update_card: updateCard }); toast('Bank details confirmed — you can mark the bill paid', 'success'); setOpen(false); onDone(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <>
      <Notice tone="error" testId="inv-bank-mismatch">
        <div className="font-bold inline-flex items-center gap-1.5"><ShieldAlert size={15} /> Bank details on this bill differ from the supplier's card — do not pay yet</div>
        <DiffList diff={c.diff} />
        <div className="text-[12px] mt-1">Call the supplier on a number you already know (not one printed on this bill) and confirm the new account. Mark paid stays locked until then.</div>
        {inv.can_pay && <button className="btn-dark btn-sm mt-2" onClick={() => setOpen(true)} data-testid="inv-bank-verify-btn"><PhoneCall size={13} /> Confirmed with the supplier by phone</button>}
      </Notice>
      <Modal open={open} onClose={() => setOpen(false)} width="max-w-md" title="Confirm the new bank details" testId="inv-bank-verify-modal">
        <DiffList diff={c.diff} />
        <Field label="Who confirmed it, on which number?" className="mt-3"><Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Mani (accounts), called +91 98450 00000 from our supplier file, 20/11" data-testid="inv-bank-verify-note" autoFocus /></Field>
        <label className="flex items-center gap-2 text-[13px] font-semibold mt-2 cursor-pointer"><input type="checkbox" checked={updateCard} onChange={(e) => setUpdateCard(e.target.checked)} data-testid="inv-bank-update-card" /> Update the supplier card with these details (old ones are kept in its history)</label>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setOpen(false)}>Back</button>
          <button className="btn-primary" disabled={busy || note.trim().length < 3} onClick={save} data-testid="inv-bank-verify-save"><ShieldCheck size={14} /> Confirm</button></div>
      </Modal>
    </>
  );
}
