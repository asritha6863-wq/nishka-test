/* pt.353 — flight & hotel options: desk enters up to 3 (or a single quote); requester compares and selects; desk can pick the cheapest on their behalf */
import React, { useState } from 'react';
import { Plane, Hotel, Plus, Trash2, Star, CheckCircle2, Zap } from 'lucide-react';
import { get, post, put } from '../../api';
import { Modal, Field, Input, Select, Textarea, Notice, useAsync, useToast } from '../../ui';
import { QuoteReader, PolicyStrip, FareMemoryPicker, QuoteInbox, optionFlags, Flags } from './DeskAssist';
import { QuoteCompareModal, sendPicked } from './QuoteCompare';
import { Scale } from 'lucide-react';
import { fmtDate, fmtDateTime } from '../../format';
import { Money } from '../../components/Money';
import { CABIN } from '../shared';
import { CommentModal } from './common';
import { DateInput } from '../../components/DateInput';

const blankFlight = () => ({ airline: '', flight_numbers: '', itinerary: '', depart_at: '', arrive_at: '', return_depart_at: '', return_arrive_at: '', cabin_class: 'economy', fare_per_person: '', taxes: '', baggage: '', rules: '', total: '', valid_until: '', note: '', recommended: false });
const blankHotel = () => ({ name: '', address: '', distance: '', room_type: '', rate_per_night: '', nights: '', rooms: '', taxes: '', total: '', valid_until: '', note: '', recommended: false });

export function OptionsEditorModal({ open, onClose, d, onSaved }) {
  const toast = useToast();
  const [mode, setMode] = useState(d.option_mode || 'three');
  const [fl, setFl] = useState(() => (d.options?.flight?.length ? d.options.flight.map((o) => ({ ...o })) : d.flight?.required ? [blankFlight()] : []));
  const [ho, setHo] = useState(() => (d.options?.hotel?.length ? d.options.hotel.map((o) => ({ ...o })) : d.hotel?.required ? [blankHotel()] : []));
  const [msg, setMsg] = useState(d.options?.message || '');
  const [busy, setBusy] = useState(false);
  const max = mode === 'single' ? 1 : 3;
  const upd = (set) => (i, k, v) => set((rows) => rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const uf = upd(setFl); const uh = upd(setHo);
  const n = d.travelers.filter((t) => t.status !== 'removed').length;
  const { data: ctx, reload: reloadCtx } = useAsync(() => (open ? get(`/api/travel/requests/${d.trip_id}/desk-context`).catch(() => null) : Promise.resolve(null)), [d.trip_id, open]);
  const pol = ctx?.policy;
  const fm = ctx?.fare_memory;
  const useAirline = (i) => (c) => setFl((rows) => rows.map((r, j) => (j === i ? { ...r, airline: c.airline, flight_numbers: c.flight_numbers || r.flight_numbers, baggage: c.baggage || r.baggage, note: r.note || `as booked on ${c.number} at ${d.currency} ${c.fare_per_person}/person` } : r)));
  const [cmp, setCmp] = useState(false);
  const canCompare = (ctx?.quote_inbox?.total || 0) > 0 || (ctx?.fare_memory?.typical?.flights || 0) > 0 || (ctx?.fare_memory?.typical?.hotels || 0) > 0;
  const useCmpFlight = (r) => { const o = r.source.kind === 'memory' ? { airline: r.o.airline, flight_numbers: r.o.flight_numbers, cabin_class: r.o.cabin_class, fare_per_person: r.same ? r.o.fare_per_person : '', baggage: r.o.baggage, rules: r.o.rules, note: `as booked on ${r.o.number}` } : { ...r.o, fare_per_person: r.same ? r.o.fare_per_person : '', taxes: r.same ? r.o.taxes : '', total: r.same ? r.o.total : '' }; setFl((rows) => merge(rows, [o], blankFlight)); setMode('three'); };
  const useCmpHotel = (r) => { const o = r.source.kind === 'memory' ? { name: r.o.name, address: r.o.address, distance: r.o.distance, room_type: r.o.room_type, rate_per_night: r.same ? r.o.rate_per_night : '', nights: d.hotel?.nights || r.o.nights, note: `as booked on ${r.o.number}` } : { ...r.o, rate_per_night: r.same ? r.o.rate_per_night : '', taxes: r.same ? r.o.taxes : '', total: r.same ? r.o.total : '' }; setHo((rows) => merge(rows, [o], blankHotel)); setMode('three'); };
  const merge = (rows, incoming, blank) => {
    const out = rows.filter((r) => Object.entries(r).some(([k, v]) => !['cabin_class', 'recommended'].includes(k) && v !== '' && v != null && v !== false));
    for (const o of incoming) { if (out.length >= max) break; out.push({ ...blank(), ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v == null ? '' : v])) }); }
    return out;
  };
  const onParsed = (r) => { if (r.flight?.length) setFl((rows) => merge(rows, r.flight, blankFlight)); if (r.hotel?.length) setHo((rows) => merge(rows, r.hotel, blankHotel)); if (r.flight?.length || r.hotel?.length) setMode((m) => (r.flight.length > 1 || r.hotel.length > 1 ? 'three' : m)); };
  const reuseFlight = (f) => setFl((rows) => merge(rows, [{ airline: f.airline, flight_numbers: f.flight_numbers, cabin_class: f.cabin_class, fare_per_person: f.currency === d.currency ? f.fare_per_person : '', baggage: f.baggage, rules: f.rules, note: `as booked on ${f.number}` }], blankFlight));
  const reuseHotel = (h) => setHo((rows) => merge(rows, [{ name: h.name, address: h.address, distance: h.distance, room_type: h.room_type, rate_per_night: h.currency === d.currency ? h.rate_per_night : '', nights: d.hotel?.nights || h.nights, note: `as booked on ${h.number}` }], blankHotel));
  const save = async () => {
    setBusy(true);
    try {
      const clean = (rows) => rows.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, v === '' ? null : v])));
      await put(`/api/travel/requests/${d.trip_id}/options`, { mode, flight: clean(fl.slice(0, max)), hotel: clean(ho.slice(0, max)), message: msg });
      toast('Options sent to the requester', 'success'); onSaved(); onClose();
    } catch (e) { toast(e.detail || 'Could not send the options', 'error'); } finally { setBusy(false); }
  };
  const Num = (v, on, ph, tid) => <Input type="number" step="0.01" value={v ?? ''} onChange={(e) => on(e.target.value)} placeholder={ph} data-testid={tid} />;
  return (
    <Modal open={open} onClose={onClose} title={`Options for ${d.number}`} width="max-w-5xl" testId="options-editor">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <Field label="Mode"><Select value={mode} onChange={(e) => setMode(e.target.value)} data-testid="opt-mode"><option value="three">3-option · requester compares</option><option value="single">Single quote · requester confirms</option></Select></Field>
        <div className="text-[12.5px] text-ink/55 mt-4">{n} traveler(s) · {d.currency} · flight total = fare × {n} + taxes · hotel total = rate × nights × rooms + taxes (or type the total)</div>
      </div>
      {canCompare && <div className="flex justify-end -mt-2 mb-2"><button className="btn-ghost btn-sm" onClick={() => setCmp(true)} data-testid="compare-open"><Scale size={13} /> Compare quotes side by side</button></div>}
      <QuoteCompareModal open={cmp} onClose={() => setCmp(false)} d={d} ctx={ctx} current={{ flight: fl, hotel: ho }} onUseFlight={(r) => { useCmpFlight(r); setCmp(false); }} onUseHotel={(r) => { useCmpHotel(r); setCmp(false); }} onUseAll={(e) => { onParsed(e); post(`/api/travel/requests/${d.trip_id}/quote-inbox/${e.inbox_id}`, { status: 'applied' }).then(reloadCtx).catch(() => {}); setCmp(false); }}
        canPick onLoad={(p) => { setMode('single'); if (p.flight.length) setFl(p.flight.map((o) => ({ ...blankFlight(), ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v == null ? '' : v])) }))); if (p.hotel.length) setHo(p.hotel.map((o) => ({ ...blankHotel(), ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v == null ? '' : v])) }))); if (p.message) setMsg(p.message); setCmp(false); }}
        onSend={async (p) => { await sendPicked(d, p); toast('Recommended options sent — requester notified', 'success'); setCmp(false); onSaved(); onClose(); }} />
      <QuoteInbox d={d} inbox={ctx?.quote_inbox} onUse={onParsed} onChanged={reloadCtx} />
      <QuoteReader d={d} onParsed={onParsed} />
      <PolicyStrip pol={pol} travelers={n} />
      <FareMemoryPicker fm={ctx?.fare_memory} cur={d.currency} onReuseFlight={reuseFlight} onReuseHotel={reuseHotel} />
      <div className="section-title mb-2 flex items-center gap-2"><Plane size={13} /> Flight options {fl.length}/{max}</div>
      <div className="space-y-3 mb-5">
        {fl.slice(0, max).map((o, i) => (
          <div key={i} className="rounded-xl border border-ink/10 p-3 grid sm:grid-cols-4 gap-2" data-testid={`opt-flight-${i}`}>
            <Field label="Airline *"><Input value={o.airline} onChange={(e) => uf(i, 'airline', e.target.value)} data-testid={`opt-flight-${i}-airline`} /></Field>
            <Field label="Flight numbers"><Input value={o.flight_numbers || ''} onChange={(e) => uf(i, 'flight_numbers', e.target.value)} placeholder="EK500 / EK501" data-testid={`opt-flight-${i}-numbers`} /></Field>
            <Field label="Depart"><Input value={o.depart_at || ''} onChange={(e) => uf(i, 'depart_at', e.target.value)} placeholder="10/12 08:00" /></Field>
            <Field label="Arrive"><Input value={o.arrive_at || ''} onChange={(e) => uf(i, 'arrive_at', e.target.value)} placeholder="10/12 12:30" /></Field>
            {d.trip_type === 'return' && <><Field label="Return depart"><Input value={o.return_depart_at || ''} onChange={(e) => uf(i, 'return_depart_at', e.target.value)} /></Field><Field label="Return arrive"><Input value={o.return_arrive_at || ''} onChange={(e) => uf(i, 'return_arrive_at', e.target.value)} /></Field></>}
            <Field label="Cabin"><Select value={o.cabin_class || 'economy'} onChange={(e) => uf(i, 'cabin_class', e.target.value)} data-testid={`opt-flight-${i}-cabin`}>{Object.entries(CABIN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
            <Field label="Fare / person">{Num(o.fare_per_person, (v) => uf(i, 'fare_per_person', v), '', `opt-flight-${i}-fare`)}</Field>
            <Field label="Taxes (all)">{Num(o.taxes, (v) => uf(i, 'taxes', v), '', `opt-flight-${i}-taxes`)}</Field>
            <Field label="Total (optional)">{Num(o.total, (v) => uf(i, 'total', v), 'auto', `opt-flight-${i}-total`)}</Field>
            <Field label="Baggage"><Input value={o.baggage || ''} onChange={(e) => uf(i, 'baggage', e.target.value)} placeholder="30 kg + 7 kg" /></Field>
            <Field label="Refund / change rules"><Input value={o.rules || ''} onChange={(e) => uf(i, 'rules', e.target.value)} /></Field>
            {d.trip_type === 'multi_city' && <div className="sm:col-span-4"><Field label="Itinerary per leg"><textarea className="input min-h-[64px]" value={o.itinerary || ''} onChange={(e) => uf(i, 'itinerary', e.target.value)} placeholder={"DXB → BOM EK500 20/11 08:15\nBOM → HYD 6E201 23/11 …"} data-testid={`opt-flight-${i}-itinerary`} /></Field></div>}
            <Field label="Quote valid until"><DateInput value={o.valid_until || ''} onChange={(e) => uf(i, 'valid_until', e.target.value)} data-testid={`opt-flight-${i}-valid`} /></Field>
            <Field label="Note to requester"><Input value={o.note || ''} onChange={(e) => uf(i, 'note', e.target.value)} placeholder="e.g. as booked on TR-…, agency Al Rais" data-testid={`opt-flight-${i}-note`} /></Field>
            <Field label="Recommended"><label className="flex items-center gap-2 text-[13px] mt-2"><input type="checkbox" checked={!!o.recommended} onChange={(e) => uf(i, 'recommended', e.target.checked)} /> mark as recommended</label></Field>
            <Flags flags={optionFlags('flight', o, pol, n, fm)} testId={`opt-flight-${i}-flags`} onUse={useAirline(i)} />
            <div className="sm:col-span-4 flex justify-end"><button className="btn-ghost btn-sm text-rust" onClick={() => setFl((r) => r.filter((_, j) => j !== i))} data-testid={`opt-flight-${i}-remove`}><Trash2 size={13} /> remove</button></div>
          </div>
        ))}
        {fl.length < max && <button className="btn-ghost btn-sm" onClick={() => setFl((r) => [...r, blankFlight()])} data-testid="opt-add-flight"><Plus size={13} /> Add flight option</button>}
      </div>
      <div className="section-title mb-2 flex items-center gap-2"><Hotel size={13} /> Hotel options {ho.length}/{max}</div>
      <div className="space-y-3 mb-5">
        {ho.slice(0, max).map((o, i) => (
          <div key={i} className="rounded-xl border border-ink/10 p-3 grid sm:grid-cols-4 gap-2" data-testid={`opt-hotel-${i}`}>
            <Field label="Hotel *"><Input value={o.name} onChange={(e) => uh(i, 'name', e.target.value)} data-testid={`opt-hotel-${i}-name`} /></Field>
            <Field label="Address"><Input value={o.address || ''} onChange={(e) => uh(i, 'address', e.target.value)} /></Field>
            <Field label="Distance to work location"><Input value={o.distance || ''} onChange={(e) => uh(i, 'distance', e.target.value)} placeholder="2.5 km" /></Field>
            <Field label="Room type"><Input value={o.room_type || ''} onChange={(e) => uh(i, 'room_type', e.target.value)} /></Field>
            <Field label="Rate / night">{Num(o.rate_per_night, (v) => uh(i, 'rate_per_night', v), '', `opt-hotel-${i}-rate`)}</Field>
            <Field label="Nights"><Input type="number" value={o.nights ?? ''} onChange={(e) => uh(i, 'nights', e.target.value)} placeholder={String(d.hotel?.nights || '')} data-testid={`opt-hotel-${i}-nights`} /></Field>
            <Field label="Rooms"><Input type="number" value={o.rooms ?? ''} onChange={(e) => uh(i, 'rooms', e.target.value)} placeholder={d.hotel?.sharing_ok ? '1' : String(n)} /></Field>
            <Field label="Taxes">{Num(o.taxes, (v) => uh(i, 'taxes', v), '', `opt-hotel-${i}-taxes`)}</Field>
            <Field label="Total (optional)">{Num(o.total, (v) => uh(i, 'total', v), 'auto', `opt-hotel-${i}-total`)}</Field>
            <Field label="Quote valid until"><DateInput value={o.valid_until || ''} onChange={(e) => uh(i, 'valid_until', e.target.value)} /></Field>
            <Field label="Note to requester"><Input value={o.note || ''} onChange={(e) => uh(i, 'note', e.target.value)} placeholder="e.g. breakfast included, agency Musafir" data-testid={`opt-hotel-${i}-note`} /></Field>
            <Field label="Note"><Input value={o.note || ''} onChange={(e) => uh(i, 'note', e.target.value)} /></Field>
            <Field label="Recommended"><label className="flex items-center gap-2 text-[13px] mt-2"><input type="checkbox" checked={!!o.recommended} onChange={(e) => uh(i, 'recommended', e.target.checked)} /> mark as recommended</label></Field>
            <Flags flags={optionFlags('hotel', o, pol, n)} testId={`opt-hotel-${i}-flags`} />
            <div className="sm:col-span-4 flex justify-end"><button className="btn-ghost btn-sm text-rust" onClick={() => setHo((r) => r.filter((_, j) => j !== i))}><Trash2 size={13} /> remove</button></div>
          </div>
        ))}
        {ho.length < max && <button className="btn-ghost btn-sm" onClick={() => setHo((r) => [...r, blankHotel()])} data-testid="opt-add-hotel"><Plus size={13} /> Add hotel option</button>}
      </div>
      <Field label="Message to the requester"><Textarea value={msg} onChange={(e) => setMsg(e.target.value)} data-testid="opt-message" /></Field>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy} data-testid="opt-send">{busy ? 'Sending…' : 'Send options to requester'}</button></div>
    </Modal>
  );
}

function OptionCard({ o, kind, cur, selected, picked, onPick, canPick, testId }) {
  const expired = o.valid_until && o.valid_until < new Date().toISOString().slice(0, 10);
  return (
    <button disabled={!canPick || expired} onClick={onPick} data-testid={testId}
      className={`text-left rounded-2xl border p-3 transition-colors w-full ${selected ? 'border-moss bg-moss-soft/50' : picked ? 'border-brand bg-brand-soft/40' : 'border-ink/10 bg-white hover:border-brand/40'} ${expired ? 'opacity-50' : ''}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="font-extrabold">{kind === 'flight' ? o.airline : o.name}{o.recommended && <span className="pill bg-amber-soft text-amber ml-1.5"><Star size={10} /> recommended</span>}</div>
        <div className="text-right"><div className="font-extrabold num"><Money v={o.total} cur={cur} /></div><div className="text-[10.5px] text-ink/45">total</div></div>
      </div>
      {kind === 'flight' ? (
        <div className="text-[12px] text-ink/65 mt-1 space-y-0.5">
          <div>{o.flight_numbers} · {CABIN[o.cabin_class] || o.cabin_class}</div>
          {o.itinerary && <div className="whitespace-pre-line text-ink/80" data-testid="opt-itinerary">{o.itinerary}</div>}
          <div>dep {o.depart_at || '—'} · arr {o.arrive_at || '—'}{o.return_depart_at ? ` · back ${o.return_depart_at} → ${o.return_arrive_at || '—'}` : ''}</div>
          <div>fare <Money v={o.fare_per_person} cur={cur} />/person · taxes <Money v={o.taxes} cur={cur} />{o.baggage ? ` · ${o.baggage}` : ''}</div>
          {o.rules && <div>{o.rules}</div>}
        </div>
      ) : (
        <div className="text-[12px] text-ink/65 mt-1 space-y-0.5">
          <div>{o.address}{o.distance ? ` · ${o.distance}` : ''}</div>
          <div>{o.room_type || 'room'} · <Money v={o.rate_per_night} cur={cur} />/night × {o.nights} night(s) × {o.rooms} room(s) · taxes <Money v={o.taxes} cur={cur} /></div>
        </div>
      )}
      <div className="flex items-center justify-between mt-2 text-[11px] text-ink/45">
        <span>{expired ? 'quote expired' : `valid until ${fmtDate(o.valid_until)}`}{o.note ? ` · ${o.note}` : ''}</span>
        {selected && <span className="pill bg-moss text-white"><CheckCircle2 size={11} /> selected</span>}
      </div>
    </button>
  );
}

export function OptionsPanel({ d, reload }) {
  const toast = useToast();
  const [editor, setEditor] = useState(false);
  const [alt, setAlt] = useState(false);
  const [pick, setPick] = useState({ flight: null, hotel: null });
  const [bf, setBf] = useState(!!d.hotel?.breakfast_needed);
  const [req, setReq] = useState(d.hotel?.requests || '');
  const [busy, setBusy] = useState(false);
  const can = d.can || {};
  const opts = d.options || { flight: [], hotel: [] };
  const sel = d.selection;
  const has = (opts.flight?.length || 0) + (opts.hotel?.length || 0) > 0;
  const needF = opts.flight?.length > 0 && d.flight?.status !== 'booked';
  const needH = opts.hotel?.length > 0 && d.hotel?.status !== 'booked';
  const total = (opts.flight?.find((o) => o.option_id === pick.flight)?.total || 0) + (opts.hotel?.find((o) => o.option_id === pick.hotel)?.total || 0);
  const select = async (body) => {
    setBusy(true);
    try { const r = await post(`/api/travel/requests/${d.trip_id}/select`, body); toast(r.status === 'pending_reapproval' ? 'Selected — above the limit, so the Operations Head must re-approve' : 'Option selected', 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not select', 'error'); } finally { setBusy(false); }
  };
  if (!has && !can.options) return null;
  return (
    <div className="card p-4" data-testid="options-panel">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h3 className="section-title">Options {opts.sent_at ? <span className="text-ink/40 normal-case tracking-normal font-semibold">· sent {fmtDateTime(opts.sent_at)} by {opts.sent_by?.name} · {d.option_mode === 'single' ? 'single quote' : '3-option'}</span> : null}</h3>
        <div className="flex gap-2">
          {can.options && <button className="btn-ghost btn-sm" onClick={() => setEditor(true)} data-testid="options-enter-btn">{has ? 'Edit / resend options' : 'Enter options'}</button>}
          {can.select_on_behalf && has && <button className="btn-dark btn-sm" disabled={busy} onClick={() => select({ cheapest: true, on_behalf: true })} data-testid="options-cheapest-btn">Select cheapest on their behalf</button>}
          {can.request_alternatives && <button className="btn-ghost btn-sm" onClick={() => setAlt(true)} data-testid="options-alternatives-btn">Ask for alternatives</button>}
        </div>
      </div>
      {opts.message && <Notice tone="info" testId="options-message">{opts.message}</Notice>}
      {d.quick_confirm && d.status === 'options_sent' && (
        <div className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-moss-soft/60 text-moss px-3 py-1 text-[12px] font-semibold" data-testid="options-quick-confirm">
          <Zap size={12} /> One-tap confirm link sent on WhatsApp / e-mail · valid till {fmtDateTime(d.quick_confirm.expires_at)}
        </div>
      )}
      {sel && (
        <div className="mt-3 rounded-xl bg-paper-2/70 p-3 text-[13px]" data-testid="selection-summary">
          <b>Selected</b> <Money v={sel.total} cur={sel.currency} /> {sel.currency !== 'AED' && <span className="text-ink/50">(≈ <Money v={d.selection_total_aed} /> · {d.fx_text})</span>} by {sel.by?.name}{sel.on_behalf ? ' (travel desk, on behalf)' : ''}{sel.via === 'quick_confirm' ? <span data-testid="selection-via-link"> · confirmed from the WhatsApp / e-mail link</span> : ''} · {fmtDateTime(sel.at)}
          {sel.hotel_prefs && <div className="text-ink/60 mt-1" data-testid="selection-hotel-prefs">Hotel: {[sel.hotel_prefs.breakfast === true ? 'breakfast wanted' : sel.hotel_prefs.breakfast === false ? 'room only' : '', sel.hotel_prefs.requests].filter(Boolean).join(' · ')}</div>}
          {sel.reapproval_reasons?.length > 0 && <div className="text-amber mt-1" data-testid="selection-reapproval-reasons">⚠ Needs the Operations Head: {sel.reapproval_reasons.join('; ')}</div>}
          {sel.reapproved && <div className="text-moss mt-1">✓ re-approved by {sel.reapproved.by?.name}{sel.reapproved.comment ? ` — ${sel.reapproved.comment}` : ''}</div>}
        </div>
      )}
      {d.selection_rejected && !sel && <div className="mt-3"><Notice tone="warn" testId="selection-declined">The Operations Head declined the earlier selection — {d.selection_rejected.comment}. Choose another option.</Notice></div>}
      {d.alternatives_requested && d.status === 'with_travel_desk' && <div className="mt-3"><Notice tone="warn" testId="alternatives-requested">Requester asked for alternatives: {d.alternatives_requested.comment}</Notice></div>}
      {opts.flight?.length > 0 && <>
        <div className="label mt-4">Flight</div>
        <div className="grid md:grid-cols-3 gap-3">{opts.flight.map((o) => <OptionCard key={o.option_id} o={o} kind="flight" cur={d.currency} selected={sel?.flight_option_id === o.option_id} picked={pick.flight === o.option_id} canPick={can.select} onPick={() => setPick((p) => ({ ...p, flight: o.option_id }))} testId={`flight-option-${o.option_id}`} />)}</div>
      </>}
      {opts.hotel?.length > 0 && <>
        <div className="label mt-4">Hotel</div>
        <div className="grid md:grid-cols-3 gap-3">{opts.hotel.map((o) => <OptionCard key={o.option_id} o={o} kind="hotel" cur={d.currency} selected={sel?.hotel_option_id === o.option_id} picked={pick.hotel === o.option_id} canPick={can.select} onPick={() => setPick((p) => ({ ...p, hotel: o.option_id }))} testId={`hotel-option-${o.option_id}`} />)}</div>
      </>}
      {can.select && has && (
        <div className="flex flex-wrap items-center justify-end gap-3 mt-4">
          {total > 0 && <span className="text-[13px]">Your pick: <b><Money v={total} cur={d.currency} /></b></span>}
          {needH && <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={bf} onChange={(e) => setBf(e.target.checked)} data-testid="options-hotel-breakfast" /> Add breakfast</label>}
          {needH && <Input className="!w-72" value={req} onChange={(e) => setReq(e.target.value)} placeholder="Requests for the hotel (early check-in…)" data-testid="options-hotel-requests" />}
          <button className="btn-primary" disabled={busy || (needF && !pick.flight) || (needH && !pick.hotel)} onClick={() => select({ flight_option_id: pick.flight, hotel_option_id: pick.hotel, ...(needH ? { hotel_breakfast: bf, hotel_requests: req } : {}) })} data-testid="options-select-btn">Select these options</button>
        </div>
      )}
      {editor && <OptionsEditorModal open onClose={() => setEditor(false)} d={d} onSaved={reload} />}
      <CommentModal open={alt} onClose={() => setAlt(false)} title="Ask the travel desk for alternatives" need submitLabel="Send to desk" tone="btn-dark" testId="alternatives-modal"
        onSubmit={async (c) => { await post(`/api/travel/requests/${d.trip_id}/request-alternatives`, { comment: c }); toast('Sent to the travel desk', 'success'); reload(); }} />
    </div>
  );
}
