import React, { useState } from 'react';
import { Coins } from 'lucide-react';
import { post } from '../api';
import { Field, Modal, Notice, Select, Textarea, useToast } from '../ui';
import { fmtDateTime } from '../format';

/** pt.630 — the budget a request is paid from: its approvers and the Procurement team move it to another category's budget */
export function BudgetMove({ pr, onDone }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [cid, setCid] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const moved = pr.budget_category_id ? pr.budget_moved : null;
  if (!pr.can_move_budget && !moved) return null;
  const save = async () => {
    setBusy(true);
    try { await post(`/api/procurement/requisitions/${pr.pr_id}/budget`, { category_id: cid, note }); toast('Budget changed', 'success'); setOpen(false); setCid(''); setNote(''); onDone(); }
    catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="mb-4 rounded-2xl bg-paper p-3" data-testid="pr-budget-move">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[13px]" data-testid="pr-budget-paid-from">
          <b className="inline-flex items-center gap-1.5"><Coins size={14} /> Paid from the {pr.budget_name} budget</b>
          {moved && <span className="text-ink/60"> · item category {pr.category_name} · moved by {moved.by?.name}, {fmtDateTime(moved.at)}{moved.note ? ` — “${moved.note}”` : ''}</span>}
        </span>
        {pr.can_move_budget && <button className="btn-ghost btn-sm" onClick={() => setOpen(true)} data-testid="pr-budget-move-btn">Change budget</button>}
      </div>
      <Modal open={open} onClose={() => setOpen(false)} width="max-w-md" title={`Pay ${pr.number} from another budget`} testId="pr-budget-move-modal">
        <div className="grid gap-3">
          <Notice tone="info">The item stays under <b>{pr.category_name || 'its category'}</b> — only the budget that pays changes. While the request waits for approval, the Budget Controller step follows the new budget.</Notice>
          <Field label="Pay it from"><Select value={cid} onChange={(e) => setCid(e.target.value)} data-testid="pr-budget-move-select">
            <option value="">Select a budget…</option>
            {(pr.budget_choices || []).map((c) => <option key={c.category_id} value={c.category_id}>{c.name}</option>)}
          </Select></Field>
          <Field label="Why? (optional)"><Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Bought for the Diwali promotion" data-testid="pr-budget-move-note" /></Field>
          <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => setOpen(false)}>Back</button>
            <button className="btn-primary" disabled={busy || !cid} onClick={save} data-testid="pr-budget-move-save">Use this budget</button></div>
        </div>
      </Modal>
    </div>
  );
}
