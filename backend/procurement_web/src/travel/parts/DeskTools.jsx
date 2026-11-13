/* pt.372 — "Desk tools" card on a travel request (desk / Ops Head / Accounts / admins):
   quick search links · pre-booking checklist with "Ready to book" · passenger details to clipboard · RFQ to preferred vendors · fare memory */
import React, { useState } from 'react';
import { ExternalLink, ClipboardCopy, Send, CheckCircle2, AlertTriangle, XCircle, Info, ListChecks, Plane, Hotel, Link2, Inbox, Scale } from 'lucide-react';
import { get, post } from '../../api';
import { Modal, Field, Notice, useAsync, useToast } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { Money } from '../../components/Money';
import { FareMemoryPicker } from './DeskAssist';
import { QuoteCompareModal, sendPicked } from './QuoteCompare';
import { BestPickCard } from './BestPick';

const ST = { ok: { Icon: CheckCircle2, cls: 'text-moss' }, warn: { Icon: AlertTriangle, cls: 'text-amber' }, fail: { Icon: XCircle, cls: 'text-rust' }, info: { Icon: Info, cls: 'text-ink/40' } };

function Checklist({ d, chk, canEdit, onChanged }) {
  const toast = useToast();
  const [open, setOpen] = useState(chk.fails > 0);
  const [busy, setBusy] = useState(false);
  const groups = {};
  for (const it of chk.items) (groups[it.traveler || 'Trip'] ||= []).push(it);
  const toggle = async () => {
    if (!chk.ready && chk.fails > 0 && !window.confirm(`${chk.fails} item(s) still fail. Mark as ready to book anyway?`)) return;
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/checklist/ready`, { ready: !chk.ready }); toast(chk.ready ? 'Ready flag cleared' : 'Marked ready to book', 'success'); onChanged(); }
    catch (e) { toast(e.detail || 'Could not update', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-ink/10 p-3" data-testid="desk-checklist">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <ListChecks size={14} className="text-ink/60" /><b>Pre-booking checklist</b>
        <span className={`pill ${chk.fails ? 'bg-rust-soft text-rust' : chk.warns ? 'bg-amber-soft text-amber' : 'bg-moss-soft text-moss'}`} data-testid="desk-checklist-summary">{chk.fails ? `${chk.fails} fail` : ''}{chk.fails && chk.warns ? ' · ' : ''}{chk.warns ? `${chk.warns} to check` : ''}{!chk.fails && !chk.warns ? 'all clear' : ''}</span>
        {chk.ready && <span className="pill bg-moss text-white" data-testid="desk-ready-pill"><CheckCircle2 size={11} /> ready to book · {chk.ready.by?.name} · {fmtDateTime(chk.ready.at)}</span>}
        <span className="flex-1" />
        {canEdit && <button className={chk.ready ? 'btn-ghost btn-sm' : 'btn-success btn-sm'} onClick={toggle} disabled={busy} data-testid="desk-ready-toggle">{chk.ready ? 'Clear ready flag' : 'Ready to book'}</button>}
        <button className="btn-ghost btn-sm" onClick={() => setOpen((v) => !v)} data-testid="desk-checklist-toggle">{open ? 'Hide' : 'Show'}</button>
      </div>
      {open && (
        <div className="grid md:grid-cols-2 gap-x-6 mt-2 text-[12px]">
          {Object.entries(groups).map(([who, items]) => (
            <div key={who}>
              <div className="label">{who}</div>
              {items.map((it) => { const S = ST[it.status] || ST.info; return <div key={it.key} className="flex items-start gap-1.5 py-0.5" data-testid={`chk-${it.key}`}><S.Icon size={13} className={`${S.cls} mt-0.5 shrink-0`} /><span><b>{it.label}</b>{it.detail ? <span className="text-ink/55"> — {it.detail}</span> : null}</span></div>; })}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Passengers({ d, ctx }) {
  const toast = useToast();
  const [pax, setPax] = useState(null);
  const [show, setShow] = useState(false);
  const [rfq, setRfq] = useState(false);
  const [pick, setPick] = useState([]);
  const [extra, setExtra] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const load = async () => { if (pax) return pax; const r = await get(`/api/travel/requests/${d.trip_id}/passenger-details`); setPax(r); setText(r.rfq_text); setPick(r.vendors.filter((v) => v.email || v.phone).map((v) => v.name)); return r; };
  const copy = async () => {
    try { const r = await load(); await navigator.clipboard.writeText(r.clipboard_text); toast(`Passenger details for ${r.travelers.length} traveler(s) copied`, 'success'); }
    catch (e) { toast(e.detail || 'Could not copy', 'error'); }
  };
  const openRfq = async () => { try { await load(); setResult(null); setRfq(true); } catch (e) { toast(e.detail || 'Could not load', 'error'); } };
  const send = async () => {
    setBusy(true);
    try { const r = await post(`/api/travel/requests/${d.trip_id}/rfq`, { vendors: pick, text, extra_emails: extra.split(/[,\s]+/).filter(Boolean) }); setResult(r.sent); toast(`RFQ sent to ${r.sent.length} vendor(s)`, 'success'); }
    catch (e) { toast(e.detail || 'Could not send the RFQ', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-ink/10 p-3" data-testid="desk-passengers">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <ClipboardCopy size={14} className="text-ink/60" /><b>Passenger details</b><span className="text-ink/50 flex-1">name as per passport · DOB · passport no. & expiry · nationality · FFN · meal / seat</span>
        <button className="btn-ghost btn-sm" onClick={copy} data-testid="pax-copy"><ClipboardCopy size={13} /> Copy for the agency</button>
        <button className="btn-ghost btn-sm" onClick={async () => { try { await load(); setShow((v) => !v); } catch (e) { toast(e.detail || 'Could not load', 'error'); } }} data-testid="pax-show">{show ? 'Hide' : 'View'}</button>
        {ctx.can_edit && <button className="btn-primary btn-sm" onClick={openRfq} data-testid="rfq-open"><Send size={13} /> Send quote request</button>}
      </div>
      {show && pax && <pre className="mt-2 text-[12px] whitespace-pre-wrap font-sans bg-paper-2/70 rounded-xl p-3" data-testid="pax-text">{pax.clipboard_text}</pre>}
      {pax?.rfq_sent?.length > 0 && <div className="mt-2 text-[11.5px] text-ink/50" data-testid="rfq-history">RFQ sent {pax.rfq_sent.map((r) => `${fmtDateTime(r.at)} to ${r.vendors.join(', ')} (${r.by?.name})`).join(' · ')}</div>}
      <Modal open={rfq} onClose={() => setRfq(false)} title={`Quote request · ${d.number}`} width="max-w-3xl" testId="rfq-modal">
        {pax && (
          <div className="grid gap-3">
            <Field label="Preferred vendors (Travel → Settings → Vendors)">
              {pax.vendors.length ? <div className="flex flex-wrap gap-2">{pax.vendors.map((v) => <label key={v.name} className={`pill cursor-pointer border ${pick.includes(v.name) ? 'bg-brand-soft text-brand-deep border-brand/40' : 'bg-white border-ink/10'} ${!v.email && !v.phone ? 'opacity-50' : ''}`}><input type="checkbox" className="mr-1" disabled={!v.email && !v.phone} checked={pick.includes(v.name)} onChange={(e) => setPick((p) => (e.target.checked ? [...p, v.name] : p.filter((x) => x !== v.name)))} data-testid={`rfq-vendor-${v.name}`} />{v.name}{v.type ? ` · ${v.type}` : ''}{v.email ? ` · ✉ ${v.email}` : ''}{v.phone ? ` · WhatsApp ${v.phone}` : ''}{!v.email && !v.phone ? ' · no e-mail / number in contact' : ''}</label>)}</div>
                : <Notice tone="warn">No vendors in Settings yet — add the agencies with an e-mail or WhatsApp number in the contact field, or type e-mails below.</Notice>}
            </Field>
            <Field label="Extra e-mail addresses (comma separated)"><input className="input" value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="quotes@agency.com" data-testid="rfq-extra" /></Field>
            <Field label="Message (edit freely)"><textarea className="input min-h-[220px] text-[12.5px]" value={text} onChange={(e) => setText(e.target.value)} data-testid="rfq-text" /></Field>
            {result && <div className="text-[12px]" data-testid="rfq-result">{result.map((r) => <div key={r.vendor}><b>{r.vendor}</b>{r.email ? ` · e-mail ${r.email_status}` : ''}{r.phone ? ` · WhatsApp ${r.whatsapp_status}` : ''}</div>)}</div>}
            <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={() => setRfq(false)}>Close</button><button className="btn-primary" onClick={send} disabled={busy || (!pick.length && !extra.trim())} data-testid="rfq-send"><Send size={13} /> {busy ? 'Sending…' : 'Send RFQ'}</button></div>
          </div>
        )}
      </Modal>
    </div>
  );
}

export function DeskToolsCard({ d, reload }) {
  const toast = useToast();
  const show = d.can?.desk || d.can?.upload_docs || d.can?.nudge_log;
  const { data: ctx, loading, reload: reloadCtx } = useAsync(() => (show ? get(`/api/travel/requests/${d.trip_id}/desk-context`) : Promise.resolve(null)), [d.trip_id, d.updated_at]);
  const [cmp, setCmp] = useState(false);
  if (!show || (loading && !ctx)) return null;
  if (!ctx) return null;
  const canCompare = (ctx.quote_inbox?.total || 0) > 0 || (d.options?.flight?.length || 0) + (d.options?.hotel?.length || 0) > 0;
  const flightLinks = ctx.links.filter((l) => l.kind === 'flight');
  const hotelLinks = ctx.links.filter((l) => l.kind === 'hotel');
  const otherLinks = ctx.links.filter((l) => l.kind === 'other');
  return (
    <div className="card p-4 border-l-4 border-l-brand/60" data-testid="desk-tools">
      <h3 className="section-title mb-3">Desk tools</h3>
      <div className="space-y-3">
        <BestPickCard ctx={ctx} />
        {ctx.links.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-[12.5px]" data-testid="desk-links">
            <Link2 size={14} className="text-ink/60" /><b>Search</b>
            {flightLinks.length > 0 && <span className="inline-flex items-center gap-1 text-ink/50"><Plane size={12} /></span>}
            {flightLinks.map((l) => <a key={l.key} href={l.url} target="_blank" rel="noreferrer" className="btn-ghost btn-sm" data-testid={`desk-link-${l.key}`}>{l.name} <ExternalLink size={11} /></a>)}
            {hotelLinks.length > 0 && <span className="inline-flex items-center gap-1 text-ink/50 ml-2"><Hotel size={12} /></span>}
            {hotelLinks.map((l) => <a key={l.key} href={l.url} target="_blank" rel="noreferrer" className="btn-ghost btn-sm" data-testid={`desk-link-${l.key}`}>{l.name} <ExternalLink size={11} /></a>)}
            {otherLinks.map((l) => <a key={l.key} href={l.url} target="_blank" rel="noreferrer" className="btn-ghost btn-sm" data-testid={`desk-link-${l.key}`}>{l.name} <ExternalLink size={11} /></a>)}
            <span className="text-[11px] text-ink/40">pre-filled with route, dates, {ctx.policy.travelers} pax · add your agency portals in Settings → Desk quick links</span>
          </div>
        )}
        {ctx.quote_inbox?.new > 0 && <div className="flex flex-wrap items-center gap-2 rounded-xl bg-moss-soft/40 px-3 py-2 text-[12.5px]" data-testid="desk-quote-inbox"><Inbox size={14} className="text-moss" /><b>{ctx.quote_inbox.new} quote{ctx.quote_inbox.new > 1 ? 's' : ''} received by e-mail</b><span className="text-ink/55">— open the Options editor → "Quotes received" → Use these options</span></div>}
        {canCompare && <div className="flex flex-wrap items-center gap-2 text-[12.5px]"><Scale size={14} className="text-ink/60" /><b>Compare quotes</b><span className="text-ink/50 flex-1">agency replies · current options · what we paid last time, side by side</span><button className="btn-ghost btn-sm" onClick={() => setCmp(true)} data-testid="desk-compare-open">Open comparison</button>
          <QuoteCompareModal open={cmp} onClose={() => setCmp(false)} d={d} ctx={ctx} current={d.options} canPick={!!d.can?.desk} onSend={d.can?.desk ? async (p) => { await sendPicked(d, p); toast('Recommended options sent — requester notified', 'success'); setCmp(false); reloadCtx(); reload(); } : undefined} /></div>}
        <Checklist d={d} chk={ctx.checklist} canEdit={ctx.can_edit} onChanged={() => { reloadCtx(); reload(); }} />
        {d.can?.reveal_pii && <Passengers d={d} ctx={ctx} />}
        <FareMemoryPicker fm={ctx.fare_memory} cur={d.currency} />
        {ctx.policy && <div className="text-[11.5px] text-ink/45">Policy: cabin ≤ {ctx.policy.allowed_cabin_label}{ctx.policy.hotel_cap_per_night ? <> · hotel ≤ <Money v={ctx.policy.hotel_cap_per_night} cur={d.currency} />/night</> : null}{ctx.policy.reapproval_limit ? <> · re-approval above <Money v={ctx.policy.reapproval_limit} cur={d.currency} /></> : null} — the Options editor flags anything that crosses these.</div>}
      </div>
    </div>
  );
}
