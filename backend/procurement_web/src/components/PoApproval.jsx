import React, { useState } from 'react';
import { BadgeCheck, Send, XCircle, Hourglass, CheckCircle2 } from 'lucide-react';
import { post } from '../api';
import { Card, Modal, Field, Textarea, Notice, useToast } from '../ui';
import { fmtDateTime } from '../format';
import { ResendApproval } from './ResendApproval.jsx';

/** pt.516 — PO approval boxes (Checked and Verified by → Approved by), one after another; Issue waits for all of them. */
const HEAD = { not_requested: 'Not sent for approval yet', pending: 'Waiting for approval', approved: 'Fully approved — ready to issue', rejected: 'Rejected — back with the preparer' };
const TONE = { approved: 'text-moss', rejected: 'text-rust', pending: 'text-amber', not_requested: 'text-ink/60' };

function StepRow({ s, i, current, pending }) {
  const turn = pending && current === i;
  const Icon = s.state === 'approved' ? CheckCircle2 : s.state === 'rejected' ? XCircle : Hourglass;
  const cls = s.state === 'approved' ? 'text-moss' : s.state === 'rejected' ? 'text-rust' : turn ? 'text-amber' : 'text-ink/35';
  return (
    <li className="flex gap-2.5 py-2 border-t border-ink/[0.06] first:border-t-0" data-testid={`po-approval-step-${i}`}>
      <Icon size={16} className={`mt-0.5 shrink-0 ${cls}`} />
      <div className="text-[12.5px] min-w-0">
        <div><b>{s.label}</b> · {s.name || <span className="text-rust">not mapped — set the signer in Settings → Categories</span>}</div>
        <div className={`text-[11.5px] ${cls}`} data-testid={`po-approval-step-state-${i}`}>
          {s.state === 'approved' ? `Approved ${fmtDateTime(s.at)}${s.by?.name ? ` · ${s.by.name}` : ''}${s.via && s.via !== 'app' ? ` · via ${s.via}` : ''}`
            : s.state === 'rejected' ? `Rejected ${fmtDateTime(s.at)}${s.by?.name ? ` · ${s.by.name}` : ''}`
              : turn ? `Their turn${s.asked_at ? ` · asked ${fmtDateTime(s.asked_at)}` : ''}` : pending ? 'Waiting for the box before' : 'Not asked yet'}
        </div>
        {s.note && <div className="text-ink/60 text-[11.5px]">“{s.note}”</div>}
      </div>
    </li>
  );
}

export function PoApprovalCard({ po, onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [rejectNote, setRejectNote] = useState(null);
  const a = po.approval_state;
  if (!a || a.status === 'not_needed' || po.status !== 'draft') return null;
  const run = async (path, body) => {
    setBusy(true);
    try { const r = await post(`/api/procurement/purchase-orders/${po.po_id}/approval/${path}`, body || {}); toast(r.message, 'success'); setRejectNote(null); await onChanged(); }
    catch (e) { toast(e.detail || 'Action failed', 'error'); } finally { setBusy(false); }
  };
  const cur = a.waiting_on;
  const pending = a.status === 'pending';
  const rejected = (a.steps || []).find((s) => s.state === 'rejected');
  return (
    <Card title="Approvals" className="rise" testId="po-approval-card" right={<span className={`text-[12px] font-bold ${TONE[a.status] || ''}`} data-testid="po-approval-status">{HEAD[a.status] || a.status}{a.round > 1 ? ` · round ${a.round}` : ''}</span>}>
      <p className="text-[12px] text-ink/55 mb-2">Each signature box approves in turn. The PO can be issued and sent to the supplier only after every box has approved.</p>
      {a.status === 'rejected' && rejected && <div className="mb-2"><Notice tone="error" testId="po-approval-rejected">{rejected.by?.name || rejected.name} rejected it: “{rejected.note}”. Fix the PO, then send it for approval again — every box approves again.</Notice></div>}
      {a.blocked && <div className="mb-2"><Notice tone="warn" testId="po-approval-blocked">The {cur?.label} box has no person mapped — set the signer in Settings → Categories.</Notice></div>}
      <ul data-testid="po-approval-steps">{(a.steps || []).map((s, i) => <StepRow key={`${s.label}-${i}`} s={s} i={i} current={a.current} pending={pending} />)}</ul>
      <div className="flex flex-wrap gap-2 mt-3">
        {a.can_approve && <button className="btn-success btn-sm" disabled={busy} onClick={() => run('approve')} data-testid="po-approval-approve"><BadgeCheck size={14} /> {a.on_behalf ? `Approve on behalf of ${(cur?.name || '').split(' ')[0]}` : 'Approve'}</button>}
        {a.can_approve && <button className="btn-ghost btn-sm text-rust" disabled={busy} onClick={() => setRejectNote('')} data-testid="po-approval-reject"><XCircle size={14} /> Reject</button>}
        {a.can_request && <button className="btn-primary btn-sm" disabled={busy} onClick={() => run('request')} data-testid="po-approval-request"><Send size={14} /> {a.status === 'rejected' ? 'Send for approval again' : 'Send for approval'}</button>}
        {a.can_remind && <ResendApproval path={`/api/procurement/purchase-orders/${po.po_id}/approval/remind`} name={(cur?.name || '').split(' ')[0]} onSent={onChanged} testId="po-approval-remind"
          last={po.approval_resent && po.approval_resent.round === a.round && po.approval_resent.step === a.current ? po.approval_resent : null} />}
      </div>
      <Modal open={rejectNote !== null} onClose={() => setRejectNote(null)} width="max-w-md" title={`Reject ${po.number}`} testId="po-approval-reject-modal">
        <Notice tone="warn">The PO goes back to {po.requested_by?.name || 'the preparer'} with your reason. After fixing it, every box approves again.</Notice>
        <Field label="Reason" className="mt-3"><Textarea value={rejectNote || ''} onChange={(e) => setRejectNote(e.target.value)} placeholder="e.g. Price is higher than the quotation — please correct line 2" data-testid="po-approval-reject-note" autoFocus /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setRejectNote(null)}>Back</button>
          <button className="btn-danger" disabled={busy || (rejectNote || '').trim().length < 3} onClick={() => run('reject', { note: rejectNote.trim() })} data-testid="po-approval-reject-confirm">Reject</button></div>
      </Modal>
    </Card>
  );
}
