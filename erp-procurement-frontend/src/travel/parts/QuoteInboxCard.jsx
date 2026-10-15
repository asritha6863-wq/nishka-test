/* pt.373 — Settings card: how forwarded agency replies reach a trip (inbound-mail hook for IT) */
import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, Copy, CheckCircle2, AlertTriangle, BookOpen } from 'lucide-react';
import { Card, useToast } from '../../ui';

export function QuoteInboxCard({ info }) {
  const toast = useToast();
  const [show, setShow] = useState(false);
  if (!info) return null;
  const url = `${window.location.origin}${info.path}`;
  const copy = async (v, what) => { try { await navigator.clipboard.writeText(v); toast(`${what} copied`, 'success'); } catch { toast('Could not copy', 'error'); } };
  return (
    <Card title="Quote inbox — forwarded agency replies" testId="ts-quote-inbox">
      <div className="text-[12.5px] text-ink/70 space-y-2">
        <div className="flex items-start gap-2"><Mail size={14} className="mt-0.5 text-ink/50" /><span>The desk can already drop an agency reply (.eml / .msg) or paste it in the Options editor. To make <b>forwarding</b> work — the desk forwards the reply to e.g. <i>quotes@nishkajewellery.com</i> and the options land on the trip as "Quotes received" — IT connects that mailbox to this endpoint (Mailgun Routes, SendGrid Inbound Parse, or a Power Automate flow "when a new e-mail arrives → HTTP POST").</span></div>
        <div className="grid sm:grid-cols-[auto_1fr_auto] gap-x-3 gap-y-1 items-center rounded-xl bg-paper-2/70 p-3">
          <span className="label">Endpoint</span><code className="text-[12px] break-all" data-testid="ts-inbound-url">POST {url}</code><button className="btn-ghost btn-sm" onClick={() => copy(url, 'Endpoint')} data-testid="ts-inbound-url-copy"><Copy size={12} /></button>
          <span className="label">Header</span><code className="text-[12px]">{info.header}: &lt;secret&gt;</code><span />
          <span className="label">Secret</span>
          <code className="text-[12px] break-all" data-testid="ts-inbound-secret">{info.secret ? (show ? info.secret : '•'.repeat(24)) : info.configured ? 'configured (admins can reveal it)' : 'not set — add TRAVEL_INBOUND_SECRET on the server'}</code>
          <span className="flex gap-1">{info.secret && <button className="btn-ghost btn-sm" onClick={() => setShow((v) => !v)} data-testid="ts-inbound-secret-show">{show ? 'Hide' : 'Show'}</button>}{info.secret && <button className="btn-ghost btn-sm" onClick={() => copy(info.secret, 'Secret')} data-testid="ts-inbound-secret-copy"><Copy size={12} /></button>}</span>
        </div>
        <div className="flex items-center gap-2">{info.configured ? <><CheckCircle2 size={13} className="text-moss" /> Endpoint ready — accepts {info.accepts}.</> : <><AlertTriangle size={13} className="text-amber" /> Not configured on this server.</>}</div>
        <Link to="/travel/settings/inbound-guide" className="btn-primary btn-sm inline-flex" data-testid="ts-inbound-guide"><BookOpen size={13} /> Open the one-page IT setup guide (Power Automate · Mailgun · SendGrid)</Link>
        <div className="text-ink/55">Matching: {info.match}. Attachments (PDF quotes, screenshots) are read too and kept on the trip as "Agency quote" files; the desk handler gets a notification. Each e-mail counts once on the Receipt OCR meter.</div>
      </div>
    </Card>
  );
}
