import React, { useState } from 'react';
import { Coins, Check, X } from 'lucide-react';
import { post } from '../api';
import { Field, Input, Modal, Notice, Textarea, useToast } from '../ui';
import { money, fmtDateTime } from '../format';

const TONE = { pending_finance: 'bg-amber-soft text-amber', pending_md: 'bg-amber-soft text-amber', approved: 'bg-moss-soft text-moss', rejected: 'bg-rust/10 text-rust' };

function TopupRow({ t, onDecide }) {
  return (
    <li className="rounded-xl bg-white/70 border border-ink/5 px-3 py-2 text-[12.5px]" data-testid={`pr-topup-${t.topup_id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span><b>{t.number}</b> · +{money(t.amount)} · {t.scope === 'month' ? `${t.month} only` : 'every month from now on'} · asked by {t.requested_by?.name}, {fmtDateTime(t.created_at)}</span>
        <span className={`pill !py-0.5 ${TONE[t.status] || ''}`} data-testid={`pr-topup-status-${t.topup_id}`}>{t.status_label}</span>
      </div>
      <div className="text-ink/60 mt-0.5">“{t.reason}”{t.pending_finance_note ? ` · Finance: ${t.pending_finance_note}` : ''}{t.pending_md_note ? ` · MD: ${t.pending_md_note}` : ''}</div>
      {t.can_decide && <div className="flex gap-2 mt-2">
        <button className="btn-success btn-sm" onClick={() => onDecide(t, true)} data-testid={`pr-topup-approve-${t.topup_id}`}><Check size={13} /> Approve</button>
        <button className="btn-danger btn-sm" onClick={() => onDecide(t, false)} data-testid={`pr-topup-reject-${t.topup_id}`}><X size={13} /> Reject</button></div>}
    </li>
  );
}

/** pt.556 — budget top-up requests on an over-budget request: the department / category head asks, Finance (then the MD for a permanent rise) decides */
export function BudgetTopup({ pr, onDone }) {
  const toast = useToast();
  const worst = Math.max(0, ...((pr.budget?.lines || []).filter((l) => l.over).map((l) => l.over_by)));
  const [ask, setAsk] = useState(null);
  const [dec, setDec] = useState(null);
  const [busy, setBusy] = useState(false);
  const rows = pr.budget_topups || [];
  if (!rows.length && !pr.can_request_topup) return null;
  const run = async (path, body, ok) => { setBusy(true); try { await post(path, body); toast(ok, 'success'); setAsk(null); setDec(null); onDone(); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setBusy(false); } };
  return (
    <div className="mb-4 rounded-2xl bg-paper p-3" data-testid="pr-topups">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-[13px] inline-flex items-center gap-1.5"><Coins size={14} /> Budget top-up</b>
        {pr.can_request_topup && <button className="btn-primary btn-sm" onClick={() => setAsk({ amount: String(Math.ceil(worst / 100) * 100 || ''), scope: 'month', reason: '' })} data-testid="pr-topup-request-btn">Request budget top-up</button>}
      </div>
      {rows.length ? <ul className="mt-2 space-y-2">{rows.map((t) => <TopupRow key={t.topup_id} t={t} onDecide={(x, approve) => setDec({ t: x, approve, note: '' })} />)}</ul>
        : <div className="text-[12px] text-ink/55 mt-1" data-testid="pr-topup-hint">Over by {money(worst)} — as department / category head you can ask Finance for extra budget so this request fits.</div>}
      <Modal open={!!ask} onClose={() => setAsk(null)} width="max-w-md" title="Request a budget top-up" testId="pr-topup-modal">
        {ask && <div className="grid gap-3">
          <Field label="Extra budget (AED)" hint={`This request is over by ${worst.toLocaleString('en-AE', { minimumFractionDigits: 2 })} AED`}><Input type="number" min="0" step="any" value={ask.amount} onChange={(e) => setAsk({ ...ask, amount: e.target.value })} data-testid="pr-topup-amount" autoFocus /></Field>
          <div className="grid gap-2" data-testid="pr-topup-scope">
            {[['month', `${pr.budget?.month || 'This month'} only`, 'Finance head approves'], ['permanent', 'Every month from now on', 'Finance head, then the MD — the monthly budget itself goes up']].map(([k, l, h]) => (
              <label key={k} className={`rounded-xl border px-3 py-2 cursor-pointer text-[13px] ${ask.scope === k ? 'border-brand bg-brand/5' : 'border-ink/10'}`}>
                <input type="radio" name="topup-scope" className="mr-2" checked={ask.scope === k} onChange={() => setAsk({ ...ask, scope: k })} data-testid={`pr-topup-scope-${k}`} /><b>{l}</b><div className="text-[11.5px] text-ink/55 ml-5">{h}</div></label>))}
          </div>
          {Number(ask.amount) > 0 && Number(ask.amount) < worst && <Notice tone="warn" testId="pr-topup-short">That is less than the {money(worst)} over — the request would still be over budget.</Notice>}
          <Field label="Why is the extra budget needed?"><Textarea value={ask.reason} onChange={(e) => setAsk({ ...ask, reason: e.target.value })} placeholder="e.g. Agency fee billed in USD — the rupee/dollar rate pushed the month over" data-testid="pr-topup-reason" /></Field>
          <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => setAsk(null)}>Back</button>
            <button className="btn-primary" disabled={busy || !(Number(ask.amount) > 0) || ask.reason.trim().length < 3} data-testid="pr-topup-send"
              onClick={() => run(`/api/procurement/requisitions/${pr.pr_id}/budget-topup`, { amount: Number(ask.amount), scope: ask.scope, reason: ask.reason }, 'Top-up sent to the Finance head')}>Send for approval</button></div>
        </div>}
      </Modal>
      <Modal open={!!dec} onClose={() => setDec(null)} width="max-w-md" title={dec?.approve ? `Approve ${dec?.t.number}` : `Reject ${dec?.t.number}`} testId="pr-topup-decide-modal">
        {dec && <div className="grid gap-3">
          <div className="text-[13px]">+{money(dec.t.amount)} · {dec.t.scope === 'month' ? `${dec.t.month} only` : 'every month from now on'}{dec.approve && dec.t.scope === 'permanent' && dec.t.status === 'pending_finance' ? ' — goes to the MD next' : ''}</div>
          <Field label={dec.approve ? 'Note (optional)' : 'Why rejected? (required)'}><Textarea value={dec.note} onChange={(e) => setDec({ ...dec, note: e.target.value })} data-testid="pr-topup-decide-note" autoFocus /></Field>
          <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => setDec(null)}>Back</button>
            <button className={dec.approve ? 'btn-success' : 'btn-danger'} disabled={busy || (!dec.approve && dec.note.trim().length < 3)} data-testid="pr-topup-decide-confirm"
              onClick={() => run(`/api/procurement/budget-topups/${dec.t.topup_id}/decide`, { approve: dec.approve, note: dec.note }, dec.approve ? 'Top-up approved' : 'Top-up rejected')}>{dec.approve ? 'Approve' : 'Reject'}</button></div>
        </div>}
      </Modal>
    </div>
  );
}
