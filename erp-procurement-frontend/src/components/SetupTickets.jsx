import React, { useState } from 'react';
import { Wrench, Plus, ExternalLink, UserCog, MonitorSmartphone } from 'lucide-react';
import { post } from '../api';
import { Card, Modal, Field, Textarea, Input, Notice, useToast } from '../ui';
import { fmtDateTime } from '../format';

/* pt.316 — IT setup tickets: an approved IT & Electronics purchase opens a Helpdesk ticket for IT
   (user IDs / software access, device setup & hand-over); more can be raised from here. */
const KINDS = [
  { key: 'software', label: 'User ID / software access', icon: UserCog, hint: 'Licences, logins, e-mail, ERP / CRM users…' },
  { key: 'hardware', label: 'Device setup & hand-over', icon: MonitorSmartphone, hint: 'Laptop, desktop, printer, POS, phone…' },
  { key: 'mixed', label: 'Both', icon: Wrench, hint: 'Device plus the user IDs / software on it' },
];
const TICKET_CLS = { assigned: 'bg-sky-soft text-sky', in_progress: 'bg-amber-soft text-amber', open: 'bg-ink/5 text-ink/60', resolved: 'bg-moss-soft text-moss', closed: 'bg-ink text-white', pending_confirmation: 'bg-amber-soft text-amber', waiting_user: 'bg-amber-soft text-amber', escalated: 'bg-rust-soft text-rust' };

export function SetupTickets({ pr, onDone }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ kind: pr.setup?.kind || 'software', details: '', title: '' });
  const [busy, setBusy] = useState(false);
  const tickets = pr.setup_tickets || [];
  const canRaise = !!pr.setup?.can_raise;
  if (!pr.setup?.eligible || (!tickets.length && !canRaise)) return null;
  const submit = async () => {
    setBusy(true);
    try { const r = await post(`/api/procurement/requisitions/${pr.pr_id}/setup-ticket`, { kind: form.kind, details: form.details, title: form.title || null }); toast(`${r.raised?.ticket_number || 'Ticket'} raised for IT`, 'success'); await onDone?.(); setOpen(false); setForm({ kind: pr.setup?.kind || 'software', details: '', title: '' }); }
    catch (e) { toast(e.detail || 'Could not raise the ticket', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card title={`IT setup tickets · ${tickets.length}`} className="rise rise-1" testId="pr-setup-tickets" right={canRaise ? <button className="btn-primary btn-sm" onClick={() => setOpen(true)} data-testid="pr-setup-ticket-btn"><Plus size={13} /> Raise setup ticket</button> : null}>
      {!tickets.length ? (
        <div className="text-[13px] text-ink/50" data-testid="pr-setup-empty">{pr.status === 'approved' || ['po_created', 'goods_received', 'invoice_submitted', 'bill_cleared', 'closed'].includes(pr.status) ? 'No setup ticket yet — raise one so IT creates the user IDs / sets up the device as soon as the purchase lands.' : 'Once this IT purchase is approved, a Helpdesk ticket is opened automatically for IT to set it up (user IDs, software access, device hand-over).'}</div>
      ) : (
        <ul className="space-y-2.5">{tickets.map((t) => {
          const K = KINDS.find((k) => k.key === t.kind) || KINDS[2];
          const Icon = K.icon;
          return (
            <li key={t.ticket_id} className="flex items-start gap-3 text-[13px]" data-testid={`pr-setup-ticket-${t.ticket_number}`}>
              <span className="w-7 h-7 rounded-full bg-[#0F766E]/10 text-[#0F766E] flex items-center justify-center shrink-0"><Icon size={14} /></span>
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <a className="num font-extrabold text-ink underline decoration-dotted inline-flex items-center gap-1" href={t.url} target="_blank" rel="noreferrer" data-testid={`pr-setup-open-${t.ticket_number}`}>{t.ticket_number}<ExternalLink size={11} className="opacity-50" /></a>
                  <span className={`pill ${TICKET_CLS[t.status] || 'bg-ink/5 text-ink/60'}`} data-testid={`pr-setup-status-${t.ticket_number}`}>{t.status_label || t.status}</span>
                  <span className="pill bg-paper-2 text-ink/70">{t.kind_label || K.label}</span>
                  {t.auto && <span className="pill bg-amber-soft text-amber" data-testid={`pr-setup-auto-${t.ticket_number}`}>auto on approval</span>}
                </div>
                <div className="text-ink/80 mt-0.5 truncate" title={t.title}>{t.title}</div>
                {t.checklist?.total > 0 && (
                  <div className="flex items-center gap-2 mt-1" data-testid={`pr-setup-checklist-${t.ticket_number}`}>
                    <div className="h-1.5 w-28 rounded-full bg-ink/10 overflow-hidden"><div className={`h-full ${t.checklist.done === t.checklist.total ? 'bg-moss' : 'bg-[#0F766E]'}`} style={{ width: `${Math.round((t.checklist.done / t.checklist.total) * 100)}%` }} /></div>
                    <span className="text-[11.5px] text-ink/60 num">{t.checklist.done}/{t.checklist.total} setup steps</span>
                    {t.handover && <span className={`pill ${t.handover.received_at ? 'bg-moss-soft text-moss' : 'bg-amber-soft text-amber'}`} data-testid={`pr-setup-handover-${t.ticket_number}`}>{t.handover.received_at ? 'hand-over received' : t.handover.sealed ? `logins sealed · awaiting receipt` : 'handed over · awaiting receipt'}</span>}
                  </div>
                )}
                <div className="text-[11.5px] text-ink/50">{t.assigned_to_name ? <>with <b className="text-ink/70">{t.assigned_to_name}</b> · </> : null}raised {fmtDateTime(t.at)}{t.by?.name && !t.auto ? ` by ${t.by.name}` : ''}{t.resolved_at ? ` · done ${fmtDateTime(t.resolved_at)}` : ''}</div>
                {t.resolution_notes && <div className="text-[12px] text-ink/65 mt-0.5">“{t.resolution_notes}”</div>}
              </div>
            </li>);
        })}</ul>
      )}

      <Modal open={open} onClose={() => setOpen(false)} width="max-w-lg" title={`Raise an IT setup ticket for ${pr.number}`} testId="pr-setup-modal">
        <Notice tone="info">Goes straight to the IT team as a Helpdesk ticket linked to this purchase — no extra approval. IT resolves it once the user IDs are created / the device is handed over.</Notice>
        <div className="grid sm:grid-cols-3 gap-2 mt-3">{KINDS.map((k) => { const Icon = k.icon; const on = form.kind === k.key; return (
          <button key={k.key} type="button" className={`text-left rounded-xl border p-3 transition-colors ${on ? 'border-brand bg-brand-soft' : 'border-ink/10 hover:border-ink/30'}`} onClick={() => setForm({ ...form, kind: k.key })} data-testid={`pr-setup-kind-${k.key}`}>
            <div className={`flex items-center gap-1.5 text-[12.5px] font-bold ${on ? 'text-brand-deep' : ''}`}><Icon size={14} /> {k.label}</div>
            <div className="text-[11px] text-ink/50 mt-0.5">{k.hint}</div>
          </button>); })}</div>
        <Field label="What should IT set up? (required)" className="mt-3"><Textarea value={form.details} onChange={(e) => setForm({ ...form, details: e.target.value })} data-testid="pr-setup-details" autoFocus placeholder={form.kind === 'software' ? 'e.g. Create Zoho Books user IDs for Rahul (Accounts) and Priya (Finance); admin rights for Tharique' : 'e.g. Set up the laptop for Bimal with Office 365, Tally and the printer at HO; hand over on arrival'} /></Field>
        <Field label="Ticket title (optional)" className="mt-3"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="pr-setup-title" placeholder="Leave blank to use the standard title" /></Field>
        <div className="flex justify-end gap-2 mt-4">
          <button className="btn-ghost" onClick={() => setOpen(false)}>Back</button>
          <button className="btn-primary" disabled={busy || form.details.trim().length < 5} onClick={submit} data-testid="pr-setup-confirm"><Wrench size={14} /> {busy ? 'Raising…' : 'Raise ticket'}</button>
        </div>
      </Modal>
    </Card>
  );
}
