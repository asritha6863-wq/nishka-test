/* pt.374 — Quote Compare: received agency quotes · current options · what we paid last time, side by side, best price highlighted, one-tap Use */
import React, { useMemo, useState } from 'react';
import { Trophy, AlertTriangle, Plane, Hotel, Columns3, ListOrdered, Mail, PencilLine, History } from 'lucide-react';
import { Modal } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { Money } from '../../components/Money';
import { CABIN } from '../shared';
import { optionFlags } from './DeskAssist';

const n = (v) => (v === '' || v == null ? 0 : Number(v) || 0);
const short = (sender) => (sender || '').replace(/<.*>/, '').replace(/@.*/, '').trim() || 'agency';

/** rows for flights + hotels from every source; best = cheapest row without a hard (rust) flag, same currency as the trip */
export function buildCompare({ d, ctx, current }) {
  const pol = ctx?.policy, fm = ctx?.fare_memory;
  const pax = Math.max(1, (d.travelers || []).filter((t) => t.status !== 'removed').length);
  const nights = d.hotel?.nights || 1;
  const rooms = d.hotel?.sharing_ok ? 1 : pax;
  const sources = [];
  for (const e of ctx?.quote_inbox?.entries || []) sources.push({ key: `inbox-${e.inbox_id}`, kind: 'inbox', label: short(e.sender), sub: `${e.subject || 'e-mail'} · ${fmtDateTime(e.at)}${e.status !== 'new' ? ` · ${e.status}` : ''}`, currency: e.currency || d.currency, flight: e.flight || [], hotel: e.hotel || [], entry: e });
  if (current && (current.flight?.some((o) => o.airline) || current.hotel?.some((o) => o.name))) sources.push({ key: 'current', kind: 'current', label: 'Current options', sub: 'as entered in the editor', currency: d.currency, flight: (current.flight || []).filter((o) => o.airline), hotel: (current.hotel || []).filter((o) => o.name) });
  if (fm?.flights?.length || fm?.hotels?.length) sources.push({ key: 'memory', kind: 'memory', label: 'Paid last time', sub: 'previous bookings on this route / city', currency: d.currency, mixed: true,
    flight: (fm.flights || []).slice(0, 3).map((f) => ({ ...f, taxes: null, total: null, currency: f.currency, note: `${f.number} · ${fmtDate(f.depart_date)} · scaled to ${pax} pax` })),
    hotel: (fm.hotels || []).slice(0, 3).map((h) => ({ ...h, taxes: null, total: null, nights, rooms, currency: h.currency, note: `${h.number} · ${fmtDate(h.depart_date)} · scaled to ${nights} n × ${rooms} room${rooms > 1 ? 's' : ''}` })) });
  const flights = [], hotels = [];
  for (const s of sources) {
    s.flight.forEach((o, idx) => {
      const cur = o.currency || s.currency;
      const total = n(o.total) || n(o.fare_per_person) * pax + n(o.taxes);
      const base = fm?.watch?.by_cabin?.[o.cabin_class || 'economy'];
      flights.push({ id: `${s.key}-f${idx}`, source: s, idx, o, cur, same: cur === d.currency, airline: o.airline, flight_numbers: o.flight_numbers, cabin_class: o.cabin_class || 'economy', fare: n(o.fare_per_person), taxes: n(o.taxes), total, baggage: o.baggage, valid_until: o.valid_until, note: o.note,
        vs_last: s.kind !== 'memory' && base?.typical && cur === d.currency ? Math.round((n(o.fare_per_person) / base.typical - 1) * 100) : null, flags: s.kind === 'memory' ? [] : optionFlags('flight', o, pol, pax, fm) });
    });
    s.hotel.forEach((o, idx) => {
      const cur = o.currency || s.currency;
      const nt = n(o.nights) || nights, rm = n(o.rooms) || rooms;
      const total = n(o.total) || n(o.rate_per_night) * nt * rm + n(o.taxes);
      hotels.push({ id: `${s.key}-h${idx}`, source: s, idx, o, cur, same: cur === d.currency, name: o.name, room_type: o.room_type, rate: n(o.rate_per_night), nights: nt, rooms: rm, taxes: n(o.taxes), total, distance: o.distance, valid_until: o.valid_until, note: o.note,
        vs_typical: s.kind !== 'memory' && fm?.typical?.rate_per_night && cur === d.currency ? Math.round((n(o.rate_per_night) / fm.typical.rate_per_night - 1) * 100) : null, flags: s.kind === 'memory' ? [] : optionFlags('hotel', o, pol, pax, fm) });
    });
  }
  const pick = (rows) => rows.filter((r) => r.source.kind !== 'memory' && r.same && r.total > 0 && !r.flags.some((f) => f.tone === 'rust')).sort((a, b) => a.total - b.total)[0] || null;
  const bestF = pick(flights), bestH = pick(hotels);
  flights.sort((a, b) => (a.total || Infinity) - (b.total || Infinity));
  hotels.sort((a, b) => (a.total || Infinity) - (b.total || Infinity));
  return { sources, flights, hotels, bestF, bestH, pax, nights, rooms };
}

const SrcIcon = ({ kind }) => (kind === 'inbox' ? <Mail size={12} /> : kind === 'current' ? <PencilLine size={12} /> : <History size={12} />);

function FlightCell({ r, best, onUse, cur }) {
  return (
    <div className={`rounded-lg border p-2 text-[12px] ${best ? 'border-moss bg-moss-soft/40' : 'border-ink/10 bg-white'}`} data-testid={`cmp-${r.id}`}>
      <div className="flex items-center gap-1.5 flex-wrap"><Plane size={12} className="text-ink/50" /><b>{r.airline}</b>{r.flight_numbers && <span className="text-ink/55">{r.flight_numbers}</span>}<span className="pill bg-ink/5 text-ink/60">{CABIN[r.cabin_class]}</span>{best && <span className="pill bg-moss text-white" data-testid={`cmp-${r.id}-best`}><Trophy size={10} /> best price</span>}</div>
      <div className="mt-1"><b className="num"><Money v={r.fare} cur={r.cur} /></b>/person{r.taxes ? <> + <Money v={r.taxes} cur={r.cur} /> taxes</> : null} · party <b className="num"><Money v={r.total} cur={r.cur} /></b>{!r.same && <span className="text-amber"> · in {r.cur} (trip is {cur})</span>}</div>
      <div className="text-ink/55 mt-0.5">{[r.baggage, r.valid_until ? `valid till ${fmtDate(r.valid_until)}` : null, r.note].filter(Boolean).join(' · ')}</div>
      {r.vs_last != null && <div className={`mt-0.5 ${r.vs_last > 0 ? 'text-amber' : 'text-moss'}`}>{r.vs_last > 0 ? `+${r.vs_last}%` : `${r.vs_last}%`} vs last paid in {CABIN[r.cabin_class]}</div>}
      {r.flags.map((f, i) => <div key={i} className={`mt-0.5 flex items-start gap-1 ${f.tone === 'rust' ? 'text-rust' : 'text-amber'}`}><AlertTriangle size={11} className="mt-0.5 shrink-0" /> {f.text}</div>)}
      {onUse && r.source.kind !== 'current' && <button className="btn-ghost btn-sm mt-1" onClick={() => onUse(r)} data-testid={`cmp-${r.id}-use`}>Use this flight</button>}
    </div>
  );
}

function HotelCell({ r, best, onUse, cur, cap }) {
  return (
    <div className={`rounded-lg border p-2 text-[12px] ${best ? 'border-moss bg-moss-soft/40' : 'border-ink/10 bg-white'}`} data-testid={`cmp-${r.id}`}>
      <div className="flex items-center gap-1.5 flex-wrap"><Hotel size={12} className="text-ink/50" /><b>{r.name}</b>{r.room_type && <span className="text-ink/55">{r.room_type}</span>}{best && <span className="pill bg-moss text-white" data-testid={`cmp-${r.id}-best`}><Trophy size={10} /> best price</span>}</div>
      <div className="mt-1"><b className="num"><Money v={r.rate} cur={r.cur} /></b>/night × {r.nights} n × {r.rooms} room{r.rooms > 1 ? 's' : ''}{r.taxes ? <> + <Money v={r.taxes} cur={r.cur} /> taxes</> : null} · <b className="num"><Money v={r.total} cur={r.cur} /></b>{!r.same && <span className="text-amber"> · in {r.cur} (trip is {cur})</span>}</div>
      <div className="text-ink/55 mt-0.5">{[r.distance, r.valid_until ? `valid till ${fmtDate(r.valid_until)}` : null, r.note].filter(Boolean).join(' · ')}</div>
      {cap > 0 && r.same && <div className={`mt-0.5 ${r.rate > cap ? 'text-rust' : 'text-moss'}`}>{r.rate > cap ? `above the ${cur} ${cap.toLocaleString()} cap` : `within the ${cur} ${cap.toLocaleString()} cap`}{r.vs_typical != null ? ` · ${r.vs_typical > 0 ? '+' : ''}${r.vs_typical}% vs typical rate` : ''}</div>}
      {r.flags.map((f, i) => <div key={i} className={`mt-0.5 flex items-start gap-1 ${f.tone === 'rust' ? 'text-rust' : 'text-amber'}`}><AlertTriangle size={11} className="mt-0.5 shrink-0" /> {f.text}</div>)}
      {onUse && r.source.kind !== 'current' && <button className="btn-ghost btn-sm mt-1" onClick={() => onUse(r)} data-testid={`cmp-${r.id}-use`}>Use this hotel</button>}
    </div>
  );
}

export function QuoteCompareModal({ open, onClose, d, ctx, current, onUseFlight, onUseHotel, onUseAll }) {
  const [view, setView] = useState('agency');
  const cmp = useMemo(() => buildCompare({ d, ctx, current }), [d, ctx, current]);
  const cap = ctx?.policy?.hotel_cap_per_night || 0;
  const w = ctx?.fare_memory?.watch?.by_cabin || {};
  const lastEco = w.economy || Object.values(w)[0];
  const empty = !cmp.flights.length && !cmp.hotels.length;
  return (
    <Modal open={open} onClose={onClose} title={`Compare quotes · ${d.number}`} width="max-w-6xl" testId="quote-compare">
      <div className="flex flex-wrap items-center gap-2 rounded-xl bg-paper-2/70 px-3 py-2 text-[12.5px] mb-3" data-testid="cmp-summary">
        <Trophy size={14} className="text-moss" />
        {cmp.bestF ? <span data-testid="cmp-best-flight">Best flight <b>{cmp.bestF.airline}</b> <Money v={cmp.bestF.fare} cur={d.currency} />/person (<Money v={cmp.bestF.total} cur={d.currency} /> for {cmp.pax}) from <b>{cmp.bestF.source.label}</b></span> : <span className="text-ink/50">no flight quotes within policy yet</span>}
        {lastEco?.typical && <span className="text-ink/55">· last paid <Money v={lastEco.typical} cur={d.currency} />/person ({lastEco.cheapest?.airline})</span>}
        <span className="text-ink/30">|</span>
        {cmp.bestH ? <span data-testid="cmp-best-hotel">Best hotel <b>{cmp.bestH.name}</b> <Money v={cmp.bestH.rate} cur={d.currency} />/night from <b>{cmp.bestH.source.label}</b></span> : <span className="text-ink/50">no hotel quotes within policy yet</span>}
        {cap > 0 && <span className="text-ink/55">· cap <Money v={cap} cur={d.currency} />/night</span>}
        <span className="flex-1" />
        <div className="flex rounded-lg border border-ink/10 overflow-hidden">
          <button className={`px-2 py-1 text-[12px] inline-flex items-center gap-1 ${view === 'agency' ? 'bg-ink text-white' : 'bg-white'}`} onClick={() => setView('agency')} data-testid="cmp-view-agency"><Columns3 size={12} /> By agency</button>
          <button className={`px-2 py-1 text-[12px] inline-flex items-center gap-1 ${view === 'price' ? 'bg-ink text-white' : 'bg-white'}`} onClick={() => setView('price')} data-testid="cmp-view-price"><ListOrdered size={12} /> Cheapest first</button>
        </div>
      </div>
      {empty && <div className="text-[13px] text-ink/55 py-6 text-center" data-testid="cmp-empty">Nothing to compare yet — forward or drop an agency reply, or enter options.</div>}
      {!empty && view === 'agency' && (
        <div className="flex gap-3 overflow-x-auto pb-2" data-testid="cmp-columns">
          {cmp.sources.map((s) => (
            <div key={s.key} className="min-w-[280px] max-w-[340px] flex-1 rounded-xl border border-ink/10 p-2 bg-paper-2/40" data-testid={`cmp-col-${s.key}`}>
              <div className="flex items-start gap-2 mb-2"><span className="mt-0.5 text-ink/50"><SrcIcon kind={s.kind} /></span><div className="min-w-0 flex-1"><div className="font-bold text-[13px] truncate">{s.label}</div><div className="text-[11px] text-ink/50 truncate">{s.sub}</div></div>
                {onUseAll && s.kind === 'inbox' && <button className="btn-ghost btn-sm" onClick={() => onUseAll(s.entry)} data-testid={`cmp-col-${s.key}-use-all`}>Use all</button>}</div>
              <div className="grid gap-2">
                {cmp.flights.filter((r) => r.source.key === s.key).map((r) => <FlightCell key={r.id} r={r} best={cmp.bestF?.id === r.id} onUse={onUseFlight} cur={d.currency} />)}
                {cmp.hotels.filter((r) => r.source.key === s.key).map((r) => <HotelCell key={r.id} r={r} best={cmp.bestH?.id === r.id} onUse={onUseHotel} cur={d.currency} cap={cap} />)}
                {!s.flight.length && !s.hotel.length && <div className="text-[12px] text-ink/45">no options read</div>}
              </div>
            </div>
          ))}
        </div>
      )}
      {!empty && view === 'price' && (
        <div className="grid md:grid-cols-2 gap-3" data-testid="cmp-ranked">
          <div><div className="label mb-1">Flights · cheapest first ({cmp.pax} pax)</div><div className="grid gap-2">{cmp.flights.map((r) => <div key={r.id}><div className="text-[11px] text-ink/50 inline-flex items-center gap-1 mb-0.5"><SrcIcon kind={r.source.kind} /> {r.source.label}</div><FlightCell r={r} best={cmp.bestF?.id === r.id} onUse={onUseFlight} cur={d.currency} /></div>)}{!cmp.flights.length && <div className="text-[12px] text-ink/45">—</div>}</div></div>
          <div><div className="label mb-1">Hotels · cheapest first ({cmp.nights} night{cmp.nights > 1 ? 's' : ''})</div><div className="grid gap-2">{cmp.hotels.map((r) => <div key={r.id}><div className="text-[11px] text-ink/50 inline-flex items-center gap-1 mb-0.5"><SrcIcon kind={r.source.kind} /> {r.source.label}</div><HotelCell r={r} best={cmp.bestH?.id === r.id} onUse={onUseHotel} cur={d.currency} cap={cap} /></div>)}{!cmp.hotels.length && <div className="text-[12px] text-ink/45">—</div>}</div></div>
        </div>
      )}
      <div className="text-[11px] text-ink/45 mt-3">Best price = cheapest total for the party among agency quotes / current options in {d.currency} that break no hard policy rule. "Paid last time" rows are for reference and cannot be best.</div>
    </Modal>
  );
}
