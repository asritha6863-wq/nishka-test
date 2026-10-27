/* pt.372 — desk assistants used inside the Options editor and the Book modal:
   QuoteReader (paste / upload an agency quote → options), PolicyStrip (live limits + per-option flags),
   FareMemoryPicker (previous bookings on the route → Reuse), TicketReader (e-ticket / voucher → booking + name check), TicketPaste (bulk tickets). */
import React, { useRef, useState } from 'react';
import { Sparkles, Upload, ShieldAlert, History, FileSearch, ClipboardList, AlertTriangle, CheckCircle2, Mail, Inbox, FileText } from 'lucide-react';
import { post, uploadForm } from '../../api';
import { Notice, useToast } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { openTravelFile } from '../shared';
import { Money } from '../../components/Money';
import { CABIN } from '../shared';

const RANK = { economy: 0, premium_economy: 1, business: 2, first: 3 };
const n = (v) => (v === '' || v == null ? 0 : Number(v) || 0);

/** flags for one flight / hotel option against the policy context (same rules the server applies at selection) + fare watch vs past bookings */
export function optionFlags(kind, o, pol, travelers, fm) {
  if (!pol) return [];
  const out = [];
  if (kind === 'flight') {
    const w = fm?.watch, base = w?.by_cabin?.[o.cabin_class || 'economy'];
    if (w?.pct && base?.typical && n(o.fare_per_person) > base.typical * (1 + w.pct / 100)) {
      const over = Math.round((n(o.fare_per_person) / base.typical - 1) * 100);
      out.push({ tone: 'amber', kind: 'fare_watch', text: `${pol.currency} ${n(o.fare_per_person).toLocaleString()} is ${over}% above the ${pol.currency} ${base.typical.toLocaleString()} we paid last time in ${CABIN[o.cabin_class || 'economy']} on this route (${base.cheapest.airline} · ${base.cheapest.number})`, use: base.cheapest });
    }
    if (RANK[o.cabin_class || 'economy'] > RANK[pol.allowed_cabin || 'economy']) out.push({ tone: 'rust', text: `${CABIN[o.cabin_class]} is above the ${pol.allowed_cabin_label} allowed for this grade${pol.actions?.cabin_by_grade === 'block' ? ' · blocked at selection' : pol.actions?.cabin_by_grade === 'ops' ? ' · needs Ops Head' : ''}` });
    const total = n(o.total) || n(o.fare_per_person) * (travelers || 1) + n(o.taxes);
    if (pol.reapproval_limit && total > pol.reapproval_limit) out.push({ tone: 'amber', text: `flight alone ${pol.currency} ${total.toLocaleString()} is above the ${pol.currency} ${pol.reapproval_limit.toLocaleString()} re-approval limit` });
    if (pol.budget_estimate && pol.budget_overrun_pct != null && total > pol.budget_estimate * (1 + pol.budget_overrun_pct / 100)) out.push({ tone: 'amber', text: `more than ${pol.budget_overrun_pct}% above the ${pol.currency} ${pol.budget_estimate.toLocaleString()} estimate` });
  } else {
    if (pol.hotel_cap_per_night && n(o.rate_per_night) > pol.hotel_cap_per_night) out.push({ tone: 'rust', text: `${pol.currency} ${n(o.rate_per_night).toLocaleString()}/night is above the ${pol.currency} ${pol.hotel_cap_per_night.toLocaleString()} cap${pol.actions?.hotel_cap === 'block' ? ' · blocked at selection' : pol.actions?.hotel_cap === 'ops' ? ' · needs Ops Head' : ''}` });
  }
  if (o.valid_until && o.valid_until < new Date().toISOString().slice(0, 10)) out.push({ tone: 'amber', text: 'quote already expired' });
  return out;
}

export function Flags({ flags, testId, onUse }) {
  if (!flags?.length) return null;
  return (
    <div className="sm:col-span-4 flex flex-wrap items-center gap-1.5" data-testid={testId}>
      {flags.map((f, i) => <React.Fragment key={i}><span className={`pill ${f.tone === 'rust' ? 'bg-rust-soft text-rust' : 'bg-amber-soft text-amber'}`}><AlertTriangle size={11} /> {f.text}</span>
        {f.use && onUse && f.use.airline && <button className="btn-ghost btn-sm" onClick={() => onUse(f.use)} data-testid={`${testId}-use`}>Use {f.use.airline} ({f.use.fare_per_person?.toLocaleString()}/person last time)</button>}</React.Fragment>)}
    </div>
  );
}

export function PolicyStrip({ pol, travelers }) {
  if (!pol) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl bg-paper-2/70 px-3 py-2 text-[12px] mb-4" data-testid="policy-strip">
      <ShieldAlert size={13} className="text-ink/60" /><b>Policy for this trip</b>
      <span className="pill bg-white border border-ink/10" data-testid="policy-cabin">cabin ≤ {pol.allowed_cabin_label}</span>
      {pol.hotel_cap_per_night > 0 && <span className="pill bg-white border border-ink/10" data-testid="policy-hotel-cap">hotel ≤ <Money v={pol.hotel_cap_per_night} cur={pol.currency} />/night</span>}
      {pol.reapproval_limit > 0 && <span className="pill bg-white border border-ink/10" data-testid="policy-limit">re-approval above <Money v={pol.reapproval_limit} cur={pol.currency} /></span>}
      {pol.budget_estimate > 0 && <span className="pill bg-white border border-ink/10">estimate <Money v={pol.budget_estimate} cur={pol.currency} /></span>}
      <span className="text-ink/45">· {travelers} pax · options that cross a limit are flagged below as you type</span>
    </div>
  );
}

export function QuoteReader({ d, onParsed }) {
  const toast = useToast();
  const ref = useRef();
  const [text, setText] = useState('');
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);
  const [open, setOpen] = useState(false);
  const read = async () => {
    if (!text.trim() && !file) { toast('Paste the quote text or choose the quote file first', 'error'); return; }
    setBusy(true); setNote(null);
    try {
      const r = await uploadForm(`/api/travel/requests/${d.trip_id}/options/parse`, { text: text.trim() }, file);
      setNote({ tone: r.flight?.length || r.hotel?.length ? 'info' : 'warn', text: `${r.email ? `E-mail "${r.email.subject || '(no subject)'}" from ${r.email.sender || '?'}${r.email.attachments?.length ? ` · ${r.email.attachments.length} attachment(s)` : ''} · ` : ''}${r.note}${r.currency_differs ? ` · quote is in ${r.currency}, the trip is in ${d.currency} — convert before sending` : ''}` });
      if (r.flight?.length || r.hotel?.length) { onParsed(r); toast(`Filled ${r.flight.length} flight + ${r.hotel.length} hotel option(s) — check every figure`, 'success'); }
    } catch (e) { toast(e.detail || 'Could not read the quote', 'error'); } finally { setBusy(false); }
  };
  const [drag, setDrag] = useState(false);
  const onDrop = (e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer?.files?.[0]; if (f) { setFile(f); setOpen(true); } };
  return (
    <div className={`rounded-xl border p-3 mb-4 ${drag ? 'border-brand bg-brand-soft/50' : 'border-brand/30 bg-brand-soft/20'}`} data-testid="quote-reader"
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
      <div className="flex flex-wrap items-center gap-2">
        <Sparkles size={14} className="text-brand-deep" /><b className="text-[13px]">Paste a quote · drop the agency e-mail</b>
        <span className="text-[12px] text-ink/55 flex-1">Paste the quote text, or drop / upload the quote (PDF, screenshot) or the agency's reply e-mail itself (.eml / Outlook .msg, with its attachments) — the options below are filled for you to check.</span>
        <button className="btn-ghost btn-sm" onClick={() => setOpen((v) => !v)} data-testid="quote-reader-toggle">{open ? 'Hide' : 'Open'}</button>
      </div>
      {open && (
        <div className="mt-2 grid gap-2">
          <textarea className="input min-h-[96px] text-[12.5px]" value={text} onChange={(e) => setText(e.target.value)} placeholder={'Option 1: Emirates EK500 DXB-BOM 05 Dec 08:15 / 12:50, return EK501 10 Dec … Fare AED 1,250 per person + taxes AED 380 …\nHotel: Taj Santacruz, deluxe room, AED 520/night × 5 nights …'} data-testid="quote-text" />
          <div className="flex flex-wrap items-center gap-2">
            <input ref={ref} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.eml,.msg,message/rfc822,application/vnd.ms-outlook" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} data-testid="quote-file" />
            <button className="btn-ghost btn-sm" onClick={() => ref.current?.click()} data-testid="quote-file-btn">{file ? <><Mail size={13} /> {file.name}</> : <><Upload size={13} /> Upload quote or e-mail (PDF / image / .eml / .msg)</>}</button>
            {file && <button className="btn-ghost btn-sm text-rust" onClick={() => { setFile(null); if (ref.current) ref.current.value = ''; }}>clear</button>}
            <span className="flex-1" />
            <button className="btn-primary btn-sm" onClick={read} disabled={busy} data-testid="quote-read"><Sparkles size={13} /> {busy ? 'Reading…' : 'Read quote → fill options'}</button>
          </div>
          {note && <Notice tone={note.tone} testId="quote-note">{note.text}</Notice>}
          <div className="text-[11px] text-ink/45">Outlook: drag the e-mail to your desktop (saves a .msg), then drop it here. Counts on the Receipt OCR meter / monthly cap (Travel → Settings).</div>
        </div>
      )}
    </div>
  );
}

export function FareMemoryPicker({ fm, cur, onReuseFlight, onReuseHotel }) {
  const [open, setOpen] = useState(false);
  if (!fm || (!fm.flights?.length && !fm.hotels?.length)) return null;
  const t = fm.typical || {};
  return (
    <div className="rounded-xl border border-ink/10 p-3 mb-4" data-testid="fare-memory">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <History size={14} className="text-ink/60" /><b>Fare memory</b>
        <span className="text-ink/55">{t.flights ? <>{t.flights} past flight booking(s) on this route · typical <Money v={t.fare_per_person} cur={cur} />/person{t.fare_min != null && t.fare_min !== t.fare_max ? <> (<Money v={t.fare_min} cur={cur} /> – <Money v={t.fare_max} cur={cur} />)</> : null}</> : 'no past flights on this route'}{t.hotels ? <> · {t.hotels} hotel stay(s) in this city · typical <Money v={t.rate_per_night} cur={cur} />/night</> : ''}</span>
        <span className="flex-1" /><button className="btn-ghost btn-sm" onClick={() => setOpen((v) => !v)} data-testid="fare-memory-toggle">{open ? 'Hide' : 'Show & reuse'}</button>
      </div>
      {open && (
        <div className="grid md:grid-cols-2 gap-3 mt-2 text-[12px]">
          <div>
            <div className="label">Flights</div>
            {fm.flights.map((f) => <div key={f.trip_id} className="flex items-center gap-2 py-1 border-b border-ink/[0.05] last:border-0" data-testid={`fm-flight-${f.number}`}><span className="flex-1"><b>{f.airline}</b> {f.flight_numbers || ''} · {CABIN[f.cabin_class]} · <Money v={f.fare_per_person} cur={f.currency} />/person · {f.number} · {fmtDate(f.depart_date)}</span>{onReuseFlight && <button className="btn-ghost btn-sm" onClick={() => onReuseFlight(f)} data-testid={`fm-flight-${f.number}-reuse`}>Reuse</button>}</div>)}
            {!fm.flights.length && <div className="text-ink/45">—</div>}
          </div>
          <div>
            <div className="label">Hotels</div>
            {fm.hotels.map((h) => <div key={h.trip_id} className="flex items-center gap-2 py-1 border-b border-ink/[0.05] last:border-0" data-testid={`fm-hotel-${h.number}`}><span className="flex-1"><b>{h.name}</b>{h.room_type ? ` · ${h.room_type}` : ''} · <Money v={h.rate_per_night} cur={h.currency} />/night · {h.number} · {fmtDate(h.depart_date)}</span>{onReuseHotel && <button className="btn-ghost btn-sm" onClick={() => onReuseHotel(h)} data-testid={`fm-hotel-${h.number}-reuse`}>Reuse</button>}</div>)}
            {!fm.hotels.length && <div className="text-ink/45">—</div>}
          </div>
        </div>
      )}
    </div>
  );
}

const MATCH = { exact: { cls: 'bg-moss-soft text-moss', label: 'name matches passport' }, close: { cls: 'bg-amber-soft text-amber', label: 'name differs slightly' }, mismatch: { cls: 'bg-rust-soft text-rust', label: 'name does not match' }, missing: { cls: 'bg-rust-soft text-rust', label: 'not on this document' } };

export function TicketReader({ d, onParsed }) {
  const toast = useToast();
  const ref = useRef();
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const onFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const r = await uploadForm(`/api/travel/requests/${d.trip_id}/booking/parse`, {}, file);
      setRes({ ...r, file });
      onParsed(r, file);
      toast(r.kind === 'voucher' ? 'Hotel voucher read — check the confirmation number' : `E-ticket read — ${r.name_issues ? `${r.name_issues} name issue(s) to check` : 'passenger names match the passports'}`, r.name_issues ? 'error' : 'success');
    } catch (err) { toast(err.detail || 'Could not read the document', 'error'); } finally { setBusy(false); e.target.value = ''; }
  };
  return (
    <div className="rounded-xl border border-brand/30 bg-brand-soft/20 p-3" data-testid="ticket-reader">
      <div className="flex flex-wrap items-center gap-2">
        <FileSearch size={14} className="text-brand-deep" /><b className="text-[13px]">Read the e-ticket / voucher</b>
        <span className="text-[12px] text-ink/55 flex-1">Upload the airline e-ticket or hotel voucher — PNR, ticket numbers, costs and the confirmation number are filled in, and each passenger name is checked against the passport.</span>
        <input ref={ref} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" className="hidden" onChange={onFile} data-testid="ticket-file" />
        <button className="btn-primary btn-sm" onClick={() => ref.current?.click()} disabled={busy} data-testid="ticket-read"><Upload size={13} /> {busy ? 'Reading…' : 'Upload & read'}</button>
      </div>
      {res && (
        <div className="mt-2 text-[12px]" data-testid="ticket-result">
          <div className="text-ink/60">{res.kind} · {res.airline || res.hotel?.name || '—'}{res.pnr ? ` · PNR ${res.pnr}` : ''}{res.currency_differs ? ` · amounts in ${res.currency} (trip is ${d.currency})` : ''}{res.note ? ` · ${res.note}` : ''}</div>
          {(res.matches || []).map((m) => <div key={m.employee_id} className="flex flex-wrap items-center gap-2 py-0.5" data-testid={`ticket-match-${m.employee_id}`}><span className={`pill ${MATCH[m.match].cls}`}>{m.match === 'exact' ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />} {MATCH[m.match].label}</span><b>{m.name}</b>{m.ticket_name && <span className="text-ink/60">ticket: {m.ticket_name}</span>}{m.passport_name && m.match !== 'exact' && <span className="text-ink/60">passport: {m.passport_name}</span>}{m.ticket_no && <span className="num text-ink/60">{m.ticket_no}</span>}</div>)}
          {res.unmatched?.length > 0 && <div className="text-rust">Not a traveler on this trip: {res.unmatched.map((u) => u.ticket_name).join(', ')}</div>}
        </div>
      )}
    </div>
  );
}

/** group trips: paste "Name – ticket no – cost" lines or an airline PNR summary → per-traveler tickets */
export function parseTicketPaste(text, travelers) {
  const norm = (s) => String(s || '').toUpperCase().replace(/\b(MR|MRS|MS|MISS|DR|MSTR)\b/g, ' ').split(/[^A-Z]+/).filter((t) => t.length > 1);
  const rows = [];
  for (const raw of String(text || '').split(/\n+/)) {
    const line = raw.trim();
    if (!line) continue;
    const tm = line.match(/\b(\d{3})[- ]?(\d{10})\b/);
    if (!tm) continue;
    const ticket = `${tm[1]}-${tm[2]}`;
    const rest = line.replace(tm[0], ' ');
    const cm = rest.match(/(?:AED|INR|USD|Rs\.?|₹|\$)?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*$/);
    const cost = cm ? Number(cm[1].replace(/,/g, '')) : null;
    const nameTokens = new Set(norm(rest.replace(cm ? cm[0] : '', '')));
    let best = null, bestScore = 0;
    for (const t of travelers) {
      const tt = norm(t.name);
      const inter = tt.filter((x) => nameTokens.has(x)).length;
      const score = inter / Math.max(1, tt.length);
      if (inter && score > bestScore) { best = t; bestScore = score; }
    }
    rows.push({ line, ticket, cost, employee_id: best?.employee_id || null, name: best?.name || null, score: bestScore });
  }
  return rows;
}

export function TicketPaste({ travelers, onApply }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const rows = text.trim() ? parseTicketPaste(text, travelers) : [];
  return (
    <div className="rounded-xl border border-ink/10 p-3" data-testid="ticket-paste">
      <div className="flex items-center gap-2 text-[12.5px]"><ClipboardList size={14} className="text-ink/60" /><b>Paste tickets for the group</b><span className="text-ink/50 flex-1">one line per traveler: Name – ticket number – cost (or the airline's PNR summary)</span><button className="btn-ghost btn-sm" onClick={() => setOpen((v) => !v)} data-testid="ticket-paste-toggle">{open ? 'Hide' : 'Open'}</button></div>
      {open && (
        <div className="mt-2 grid gap-2">
          <textarea className="input min-h-[80px] text-[12.5px]" value={text} onChange={(e) => setText(e.target.value)} placeholder={'SURESH MULLUKANDY – 176-1234567890 – 1,630\nAMINA SHARAFUDEEN – 176-1234567891 – 1,630'} data-testid="ticket-paste-text" />
          {rows.length > 0 && <div className="text-[12px]">{rows.map((r, i) => <div key={i} data-testid={`ticket-paste-row-${i}`}><span className="num">{r.ticket}</span>{r.cost != null ? ` · ${r.cost}` : ''} → {r.name ? <b>{r.name}</b> : <span className="text-rust">no traveler matched</span>}</div>)}</div>}
          <div className="flex justify-end"><button className="btn-primary btn-sm" disabled={!rows.some((r) => r.employee_id)} onClick={() => onApply(rows.filter((r) => r.employee_id))} data-testid="ticket-paste-apply">Fill {rows.filter((r) => r.employee_id).length} ticket(s)</button></div>
        </div>
      )}
    </div>
  );
}

/** pt.373 — agency replies forwarded to the inbound address land here; the desk reviews and uses them */
export function QuoteInbox({ d, inbox, onUse, onChanged }) {
  const toast = useToast();
  const [showAll, setShowAll] = useState(false);
  if (!inbox?.entries?.length) return null;
  const entries = inbox.entries.filter((e) => showAll || e.status === 'new');
  const mark = async (e, status) => {
    try { await post(`/api/travel/requests/${d.trip_id}/quote-inbox/${e.inbox_id}`, { status }); onChanged?.(); } catch (err) { toast(err.detail || 'Could not update', 'error'); }
  };
  return (
    <div className="rounded-xl border border-moss/30 bg-moss-soft/20 p-3 mb-4" data-testid="quote-inbox">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <Inbox size={14} className="text-moss" /><b>Quotes received by e-mail</b>
        <span className="pill bg-moss text-white" data-testid="quote-inbox-count">{inbox.new} new</span>
        <span className="text-ink/50 flex-1">forwarded agency replies, read automatically</span>
        <button className="btn-ghost btn-sm" onClick={() => setShowAll((v) => !v)} data-testid="quote-inbox-toggle">{showAll ? 'New only' : `Show all (${inbox.total})`}</button>
      </div>
      {entries.map((e) => (
        <div key={e.inbox_id} className="mt-2 rounded-lg bg-white border border-ink/[0.06] p-2 text-[12px]" data-testid={`quote-inbox-${e.inbox_id}`}>
          <div className="flex flex-wrap items-center gap-2">
            <Mail size={12} className="text-ink/50" /><b>{e.subject || '(no subject)'}</b><span className="text-ink/50">{e.sender} · {fmtDateTime(e.at)}</span>
            <span className={`pill ${e.status === 'new' ? 'bg-moss-soft text-moss' : 'bg-ink/5 text-ink/50'}`}>{e.status}</span>
            <span className="flex-1" />
            {e.status === 'new' && <><button className="btn-primary btn-sm" onClick={() => { onUse(e); mark(e, 'applied'); }} data-testid={`quote-inbox-${e.inbox_id}-use`}>Use these options</button>
              <button className="btn-ghost btn-sm" onClick={() => mark(e, 'dismissed')} data-testid={`quote-inbox-${e.inbox_id}-dismiss`}>Dismiss</button></>}
          </div>
          <div className="text-ink/60 mt-1">{(e.flight || []).map((f) => `${f.airline} ${f.flight_numbers || ''} ${CABIN[f.cabin_class] || ''} ${e.currency} ${f.fare_per_person ?? '—'}/person`).join(' · ')}{e.flight?.length && e.hotel?.length ? ' · ' : ''}{(e.hotel || []).map((h) => `${h.name} ${e.currency} ${h.rate_per_night ?? '—'}/night`).join(' · ')}{e.currency_differs ? ` · in ${e.currency} (trip is ${d.currency})` : ''}</div>
          {e.files?.length > 0 && <div className="flex flex-wrap gap-2 mt-1">{e.files.map((f) => <button key={f.file_id} className="btn-ghost btn-sm" onClick={() => openTravelFile(f.file_id)} data-testid={`quote-inbox-file-${f.file_id}`}><FileText size={12} /> {f.name}</button>)}</div>}
        </div>
      ))}
      {!entries.length && <div className="text-[12px] text-ink/50 mt-1">No new quotes — {inbox.total} already used or dismissed.</div>}
    </div>
  );
}
