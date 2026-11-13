/* pt.513 — is the Microsoft app locked to the Nishka One mailbox? Status + the Exchange lines to paste when it is not. */
import React, { useState } from 'react';
import { Lock, Unlock, Copy } from 'lucide-react';
import { post } from '../../api';
import { useToast } from '../../ui';
import { fmtDateTime } from '../../format';

const TEXT = {
  locked: (l) => `Locked — the app can read only ${l.mailbox}`,
  open: (l) => `Not locked yet — the app can also open other company inboxes (tested ${l.other?.address})`,
  own_blocked: (l) => `The app can't open ${l.mailbox} right now — after a Microsoft change wait up to 2 hours, then check again`,
  unknown: () => 'Lock not confirmed — no other company inbox to test against',
  error: () => "Microsoft didn't answer properly — usually it is still applying a change (up to 2 hours). Check again later",
};

export function MailboxLock({ lock, onDone }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const check = async () => {
    setBusy(true);
    try { const r = await post('/api/travel/hotel-inbox/lock-check', {}); toast(TEXT[r.state](r), r.state === 'locked' ? 'success' : 'error'); onDone(); }
    catch (e) { toast(e.detail || 'Could not check the lock', 'error'); } finally { setBusy(false); }
  };
  const ok = lock?.state === 'locked';
  const copy = () => navigator.clipboard?.writeText(lock.commands.join('\n')).then(() => toast('Copied', 'success'));
  return (
    <div className="mt-3 pt-3 border-t border-ink/10" data-testid="mailbox-lock">
      <div className="flex items-center gap-2 flex-wrap">
        {ok ? <Lock size={14} className="text-moss" /> : <Unlock size={14} className="text-rust" />}
        <span className={`text-[12.5px] font-semibold ${ok ? 'text-moss' : lock ? 'text-rust' : 'text-ink/60'}`} data-testid="mailbox-lock-state">
          {lock ? TEXT[lock.state](lock) : 'Mailbox lock not checked yet'}
        </span>
        {lock?.checked_at && <span className="text-[11.5px] text-ink/45">· {fmtDateTime(lock.checked_at)}</span>}
        <button className="btn-ghost btn-sm ml-auto" onClick={check} disabled={busy} data-testid="mailbox-lock-check">{busy ? 'Checking…' : 'Check lock'}</button>
      </div>
      {lock && !ok && lock.state !== 'own_blocked' && (
        <div className="mt-2 text-[12px] text-ink/65" data-testid="mailbox-lock-steps">
          <div>1 · Paste these lines into Exchange Online PowerShell (sign in as the Microsoft admin):</div>
          <pre className="mt-1 p-2 rounded bg-ink/5 text-[11px] whitespace-pre-wrap break-all" data-testid="mailbox-lock-commands">{lock.commands.join('\n')}</pre>
          <button className="btn-ghost btn-sm mt-1" onClick={copy} data-testid="mailbox-lock-copy"><Copy size={12} /> Copy lines</button>
          <div className="mt-1">2 · In Microsoft Entra → the app → API permissions, revoke admin consent and remove every Mail.* permission{lock.entra_mail_roles?.length ? ` (still on: ${lock.entra_mail_roles.join(', ')})` : ''}, then press Check lock.</div>
        </div>
      )}
    </div>
  );
}
