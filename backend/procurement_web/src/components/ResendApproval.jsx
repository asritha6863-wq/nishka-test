import React, { useState } from 'react';
import { BellRing } from 'lucide-react';
import { post } from '../api';
import { useToast } from '../ui';
import { fmtDateTime } from '../format';

/** pt.572 — "Resend approval link": the requester, Procurement or an admin sends the approver a fresh WhatsApp + e-mail link. */
export function ResendApproval({ path, name, last, onSent, testId }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try { const r = await post(path, {}); toast(r.message, 'success'); await onSent?.(); }
    catch (e) { toast(e.detail || 'Could not send the link', 'error'); } finally { setBusy(false); }
  };
  return (
    <span className="inline-flex flex-col gap-0.5" data-testid={`${testId}-wrap`}>
      <button className="btn-ghost btn-sm text-amber self-start" disabled={busy} onClick={send} data-testid={testId}><BellRing size={14} /> {busy ? 'Sending…' : `Resend approval link${name ? ` to ${name}` : ''}`}</button>
      <span className="text-[11px] text-ink/50" data-testid={`${testId}-last`}>{last?.at ? `Last re-sent ${fmtDateTime(last.at)}${last.by_name ? ` by ${last.by_name}` : ''}` : 'Link lost or expired? Send a fresh one.'}</span>
    </span>
  );
}
