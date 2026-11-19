/* pt.510 — hotel booking on the portal (same loop as the phone app): ask 2–3 hotels · each answers on its secure link (or the desk records it)
   · send the options · requester picks · booking request to the front desk with the hotel's accounts copied · who pays (Accounts before arrival /
   hotel bills after the stay / employee pays at check-in) · hotel confirms · Accounts pay · voucher */
import React, { useEffect, useState } from 'react';
import { BedDouble, Mail, Link2, Send, CreditCard, Paperclip, MessageCircle, MapPin, Share2, Star } from 'lucide-react';
import { get, post, uploadForm } from '../../api';
import { Modal, Field, Input, Select, Textarea, useToast } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { Money, Cur } from '../../components/Money';
import { openTravelFile, DOC_ACCEPT, fileProblem, first } from '../shared';
import { hrs } from '../TravelHotels';
import { DateInput } from '../../components/DateInput';

export const PAY_MODES = { prepaid: 'Accounts pay before arrival', bill_after: 'Hotel bills us after the stay', pay_at_checkin: 'Employee pays at check-in' };
const PAY_HINT = { prepaid: 'The hotel replies with the amount and bank details → Accounts pay → the hotel sends the voucher.', bill_after: 'The hotel confirms now; after check-out it e-mails the bill straight to Accounts.', pay_at_checkin: 'The hotel confirms now; the employee pays at the hotel and claims it back.' };
const payMode = (d) => (PAY_MODES[d.hotel_booking?.payment_mode] ? d.hotel_booking.payment_mode : 'prepaid');
const BASE = ['Hotels asked', 'Options to requester', 'Hotel picked', 'Booking request'];
const stepsFor = (pm) => (pm === 'prepaid' ? [...BASE, 'Hotel confirmed', 'Accounts paid', 'Confirmation in'] : [...BASE, 'Hotel confirmed · booked']);
const STEP_OF = { payment_sent: 5, hotel_confirmed: 4, hotel_requested: 3, option_selected: 2, pending_reapproval: 2, options_sent: 1, with_travel_desk: 0 };
export const prefsText = (d) => {
  const p = d.selection?.hotel_prefs || {};
  const bf = p.breakfast ?? (d.hotel?.breakfast_needed ? true : null);
  return [bf === true ? 'breakfast wanted' : bf === false ? 'room only' : '', p.requests || d.hotel?.requests].filter(Boolean).join(' · ');
};

async function copyLink(d, stage, rfqId, toast) {
  let r;
  try { r = await post(`/api/travel/requests/${d.trip_id}/hotel/link`, { stage, rfq_id: rfqId }); }
  catch (e) { toast(e.detail || 'Could not create the link', 'error'); return; }
  try {
    await navigator.clipboard.writeText(r.text);
    toast(`Link copied — paste it into WhatsApp for ${r.hotel}. The e-mailed link for this step stops working.`, 'success');
  } catch { window.prompt(`Copy this link for ${r.hotel} (the e-mailed link for this step stops working):`, r.text); }
}

function FileField({ file, setFile, label, testId }) {
  const toast = useToast();
  const pick = (e) => { const f = e.target.files?.[0] || null; const bad = f && fileProblem(f); if (bad) { toast(bad, 'error'); e.target.value = ''; return; } setFile(f); };
  return <Field label={label}><input type="file" accept={DOC_ACCEPT} onChange={pick} className="input" data-testid={testId} />{file && <div className="text-[11.5px] text-ink/50 mt-1">{file.name}</div>}</Field>;
}

export function HotelProgress({ d }) {
  const pm = payMode(d);
  const steps = stepsFor(d.hotel_booking?.payment_mode);
  const last = steps.length - 1;
  const i = ['booked', 'paid', 'bill_submitted'].includes(d.status) && d.booking?.hotel ? last : STEP_OF[d.status] ?? -1;
  if (d.travel_mode !== 'hotel' || i < 0) return null;
  const hb = d.hotel_booking || {};
  const prefs = prefsText(d);
  return (
    <div className="card p-4 border-l-4" style={{ borderLeftColor: '#C04365' }} data-testid="hotel-progress">
      <h3 className="section-title mb-2 flex items-center gap-1.5"><BedDouble size={14} /> Hotel booking</h3>
      <div className="flex flex-wrap gap-1.5">
        {steps.map((l, k) => <span key={l} className={`pill ${k < i || (k === i && k === last) ? 'bg-moss-soft text-moss' : k === i ? 'bg-sky-soft text-sky' : 'bg-ink/5 text-ink/40'}`} data-testid={`hotel-step-${k}`}>{k < i || (k === i && k === last) ? '✓' : k === i ? '●' : '○'} {l}</span>)}
      </div>
      {hb.hotel?.name && <div className="text-[13px] mt-2" data-testid="hotel-progress-hotel"><b>{hb.hotel.name}</b> · {PAY_MODES[pm].toLowerCase()}{hb.confirm?.amount ? <> · {pm === 'prepaid' ? 'to pay' : 'total'} <Money v={hb.confirm.amount} cur={d.currency} /></> : null}</div>}
      {prefs && <div className="text-[12px] text-ink/55 mt-1" data-testid="hotel-progress-prefs">Guest: {prefs}</div>}
      {hb.final?.confirmation_no && <div className="text-[13px] font-bold text-moss mt-1" data-testid="hotel-progress-conf">Confirmation {hb.final.confirmation_no}</div>}
      {pm === 'pay_at_checkin' && ['booked', 'paid'].includes(d.status) && <div className="text-[12px] text-amber mt-1" data-testid="hotel-progress-pay-at-hotel">The employee pays the hotel at check-in / check-out and claims it back after the stay.</div>}
      {pm === 'bill_after' && d.status === 'booked' && <div className="text-[12px] text-ink/55 mt-1" data-testid="hotel-progress-bill-after">The hotel sends its bill to Accounts after check-out — submit it under Bill once it arrives.</div>}
      {hb.declined && d.status === 'with_travel_desk' && <div className="text-[12px] text-amber mt-1">{hb.hotel?.name} could not confirm — {hb.declined.note}. Send other options.</div>}
    </div>
  );
}

const RECORD_TITLE = { rates: "Record the hotel's rate", booking: "Record the hotel's confirmation", final: 'Record the booking confirmation' };

function RecordModal({ d, stage, rfqId, hotel, onClose, onDone }) {
  const toast = useToast();
  const pm = payMode(d);
  const sel = (d.options?.hotel || []).find((o) => o.option_id === d.selection?.hotel_option_id);
  const n = d.travelers.filter((t) => t.status !== 'removed').length || 1;
  const [f, setF] = useState({ available: 'yes', decision: 'confirm', rooms: String(d.hotel?.sharing_ok ? 1 : n), amount: sel?.total ? String(sel.total) : '' });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const save = async () => {
    const fields = { stage, rfq_id: rfqId, note: f.note, contact: f.contact };
    if (stage === 'rates') Object.assign(fields, { available: f.available, room_type: f.room_type, rate_per_night: f.rate_per_night, rooms: f.rooms, taxes: f.taxes, total: f.total, breakfast: f.breakfast ? 'yes' : '', cancellation: f.cancellation, valid_until: f.valid_until, address: f.address, accounts_email: (f.accounts_email || '').trim(), map_link: (f.map_link || '').trim(), checkout_time: f.checkout_time });
    if (stage === 'booking') Object.assign(fields, { decision: f.decision, amount: f.amount, confirmation_no: f.confirmation_no, pay_by: f.pay_by, payment_details: f.payment_details });
    if (stage === 'final') fields.confirmation_no = f.confirmation_no;
    setBusy(true);
    try { await uploadForm(`/api/travel/requests/${d.trip_id}/hotel/record`, fields, file); toast(`${hotel}'s reply is on the request`, 'success'); onDone(); onClose(); }
    catch (e) { toast(e.detail || 'Could not record', 'error'); } finally { setBusy(false); }
  };
  const cur = <Cur cur={d.currency} />;
  return (
    <Modal open onClose={onClose} title={`${RECORD_TITLE[stage]} · ${hotel}`} width="max-w-xl" testId="hotel-record-modal">
      <p className="text-[12.5px] text-ink/55 mb-3">When the hotel answered by phone, WhatsApp or e-mail.</p>
      <div className="grid sm:grid-cols-2 gap-3">
        {stage === 'rates' && <>
          <Field label="Rooms available?" className="sm:col-span-2"><Select value={f.available} onChange={set('available')} data-testid="hotel-rec-available"><option value="yes">Yes — rooms available</option><option value="no">No / sold out</option></Select></Field>
          {f.available === 'yes' && <>
            <Field label="Room type"><Input value={f.room_type || ''} onChange={set('room_type')} placeholder="Deluxe king, twin…" data-testid="hotel-rec-room-type" /></Field>
            <Field label={<>Rate per room / night * ({cur})</>}><Input type="number" step="0.01" value={f.rate_per_night || ''} onChange={set('rate_per_night')} data-testid="hotel-rec-rate" /></Field>
            <Field label="Rooms"><Input type="number" value={f.rooms} onChange={set('rooms')} data-testid="hotel-rec-rooms" /></Field>
            <Field label={<>Taxes & fees ({cur})</>}><Input type="number" step="0.01" value={f.taxes || ''} onChange={set('taxes')} data-testid="hotel-rec-taxes" /></Field>
            <Field label={<>Total ({cur})</>} hint="blank = calculated"><Input type="number" step="0.01" value={f.total || ''} onChange={set('total')} data-testid="hotel-rec-total" /></Field>
            <Field label="Rate valid until"><DateInput value={f.valid_until || ''} onChange={set('valid_until')} data-testid="hotel-rec-valid" /></Field>
            <Field label="Cancellation policy" className="sm:col-span-2"><Input value={f.cancellation || ''} onChange={set('cancellation')} data-testid="hotel-rec-cancellation" /></Field>
            <Field label="Hotel accounts e-mail (optional)" hint="Copied on the booking if this hotel is picked"><Input type="email" value={f.accounts_email || ''} onChange={set('accounts_email')} placeholder="accounts@hotel.com" data-testid="hotel-rec-accounts-email" /></Field>
            <Field label="Address"><Input value={f.address || ''} onChange={set('address')} data-testid="hotel-rec-address" /></Field>
            <Field label="Google Maps link" hint="Sent to the guest the day before check-in"><Input value={f.map_link || ''} onChange={set('map_link')} placeholder="https://maps.app.goo.gl/…" data-testid="hotel-rec-map" /></Field>
            <Field label="Check-out time"><Input value={f.checkout_time || ''} onChange={set('checkout_time')} placeholder="12:00" data-testid="hotel-rec-checkout-time" /></Field>
            <label className="flex items-center gap-2 text-[13px] font-semibold mt-6"><input type="checkbox" checked={!!f.breakfast} onChange={set('breakfast')} data-testid="hotel-rec-breakfast" /> Breakfast included</label>
          </>}
        </>}
        {stage === 'booking' && <>
          <Field label="Hotel's answer" className="sm:col-span-2"><Select value={f.decision} onChange={set('decision')} data-testid="hotel-rec-decision"><option value="confirm">Hotel confirmed</option><option value="decline">Hotel cannot confirm</option></Select></Field>
          {f.decision === 'confirm' && pm === 'prepaid' && <>
            <Field label={<>Amount to pay * ({cur})</>}><Input type="number" step="0.01" value={f.amount} onChange={set('amount')} data-testid="hotel-rec-amount" /></Field>
            <Field label="Pay by"><DateInput value={f.pay_by || ''} onChange={set('pay_by')} data-testid="hotel-rec-pay-by" /></Field>
            <Field label="Reservation / confirmation no."><Input value={f.confirmation_no || ''} onChange={set('confirmation_no')} data-testid="hotel-rec-conf" /></Field>
            <Field label="Payment details (bank / IBAN / payment link)" className="sm:col-span-2"><Textarea value={f.payment_details || ''} onChange={set('payment_details')} data-testid="hotel-rec-payment-details" /></Field>
          </>}
          {f.decision === 'confirm' && pm !== 'prepaid' && <>
            <Field label="Booking confirmation no. *"><Input value={f.confirmation_no || ''} onChange={set('confirmation_no')} data-testid="hotel-rec-conf" /></Field>
            <Field label={<>Total for the stay ({cur})</>} hint={pm === 'bill_after' ? 'The hotel invoices Accounts after check-out' : 'The employee pays this at the hotel'}><Input type="number" step="0.01" value={f.amount} onChange={set('amount')} data-testid="hotel-rec-amount" /></Field>
          </>}
        </>}
        {stage === 'final' && <Field label="Booking confirmation no. *"><Input value={f.confirmation_no || ''} onChange={set('confirmation_no')} data-testid="hotel-rec-conf" /></Field>}
        <Field label={stage === 'booking' && f.decision === 'decline' ? 'Why (required)' : 'Notes'} className="sm:col-span-2"><Textarea value={f.note || ''} onChange={set('note')} data-testid="hotel-rec-note" /></Field>
        <div className="sm:col-span-2"><FileField file={file} setFile={setFile} label={stage === 'final' || (stage === 'booking' && pm !== 'prepaid') ? 'Voucher / confirmation (recommended)' : "The hotel's mail or quote (optional)"} testId="hotel-rec-file" /></div>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy} data-testid="hotel-rec-save">{busy ? 'Saving…' : 'Save'}</button></div>
    </Modal>
  );
}

function PayModal({ d, onClose, onDone }) {
  const toast = useToast();
  const c = d.hotel_booking?.confirm || {};
  const [f, setF] = useState({ amount: c.amount ? String(c.amount) : '', payment_ref: '', paid_on: '', note: '' });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const pay = async () => {
    if (!f.payment_ref.trim()) { toast('Payment reference is required', 'error'); return; }
    setBusy(true);
    try { await uploadForm(`/api/travel/requests/${d.trip_id}/hotel/pay`, f, file); toast('Paid — the hotel was e-mailed and asked for the booking confirmation', 'success'); onDone(); onClose(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={`Pay ${d.hotel_booking?.hotel?.name || 'the hotel'}`} width="max-w-lg" testId="hotel-pay-modal">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label={<>Amount paid * (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={f.amount} onChange={set('amount')} data-testid="hotel-pay-amount" /></Field>
        <Field label="Paid on"><DateInput value={f.paid_on} onChange={set('paid_on')} data-testid="hotel-pay-date" /></Field>
        <Field label="Payment reference *" className="sm:col-span-2"><Input value={f.payment_ref} onChange={set('payment_ref')} placeholder="TRF-2026-…" data-testid="hotel-pay-ref" /></Field>
        <Field label="Note" className="sm:col-span-2"><Textarea value={f.note} onChange={set('note')} data-testid="hotel-pay-note" /></Field>
        <div className="sm:col-span-2"><FileField file={file} setFile={setFile} label="Payment proof (sent to the hotel)" testId="hotel-pay-file" /></div>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-success" onClick={pay} disabled={busy} data-testid="hotel-pay-save"><CreditCard size={13} /> {busy ? 'Saving…' : 'Mark paid & tell the hotel'}</button></div>
    </Modal>
  );
}

function ReplyRow({ d, h, onRecord }) {
  const toast = useToast();
  const r = h.reply || {};
  const pill = h.status === 'replied' ? 'bg-moss-soft text-moss' : h.status === 'declined' ? 'bg-rust-soft text-rust' : 'bg-amber-soft text-amber';
  return (
    <div className="rounded-xl border border-ink/10 p-3" data-testid={`hotel-rfq-${h.rfq_id}`}>
      <div className="flex items-center gap-2"><BedDouble size={14} className="text-brand" /><b className="flex-1 text-[13.5px]">{h.name}</b><span className={`pill ${pill}`} data-testid={`hotel-rfq-${h.rfq_id}-status`}>{h.status === 'replied' ? 'rooms offered' : h.status === 'declined' ? 'no rooms' : 'waiting'}</span></div>
      <div className="text-[11.5px] text-ink/50 mt-0.5">{h.email} · asked {fmtDateTime(h.asked_at)} · e-mail {h.email_status}</div>
      {r.accounts_email && <div className="text-[11.5px] text-ink/50" data-testid={`hotel-rfq-${h.rfq_id}-accounts`}>Accounts: {r.accounts_email}</div>}
      {h.status === 'replied' && (
        <div className="text-[12.5px] mt-1">
          {r.room_type || 'Room'} · <Money v={r.rate_per_night} cur={d.currency} />/night · total <b data-testid={`hotel-rfq-${h.rfq_id}-total`}><Money v={r.total} cur={d.currency} /></b>
          <div className="text-[11.5px] text-ink/50">{[r.breakfast ? 'breakfast included' : 'room only', r.cancellation, r.valid_until && `valid till ${fmtDate(r.valid_until)}`, h.via === 'email' ? 'read from their e-mail — check' : h.via === 'desk' ? 'recorded by the desk' : 'via the reply link'].filter(Boolean).join(' · ')}</div>
          {r.note && <div className="text-[11.5px] text-ink/60">“{r.note}”</div>}
        </div>
      )}
      {h.status === 'declined' && r.note && <div className="text-[11.5px] text-ink/60">“{r.note}”</div>}
      {(h.file_ids || []).map((fid) => <button key={fid} className="text-[12px] font-bold text-brand-deep hover:underline mt-1 flex items-center gap-1" onClick={() => openTravelFile(fid)} data-testid={`hotel-rfq-file-${fid}`}><Paperclip size={12} /> Open the hotel's attachment</button>)}
      {h.status === 'asked' && (
        <div className="flex gap-2 mt-2">
          <button className="btn-ghost btn-sm" onClick={onRecord} data-testid={`hotel-rfq-${h.rfq_id}-record`}>Record reply</button>
          <button className="btn-ghost btn-sm" onClick={() => copyLink(d, 'rates', h.rfq_id, toast)} data-testid={`hotel-rfq-${h.rfq_id}-link`}><Link2 size={12} /> Copy reply link</button>
        </div>
      )}
    </div>
  );
}

function AskForm({ d, reload }) {
  const toast = useToast();
  const [saved, setSaved] = useState([]);
  const [picked, setPicked] = useState([]);
  const [rows, setRows] = useState([{ name: '', email: '' }]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const count = d.hotel_rfq?.hotels?.length || 0;
  useEffect(() => {   // pt.511 — the hotel list (same city first) with each hotel's reply speed / rate / bookings
    const asked = new Set((d.hotel_rfq?.hotels || []).map((h) => h.email));
    get(`/api/travel/hotels?city=${encodeURIComponent(d.hotel?.city || d.to_city || '')}`).then((r) => setSaved((r?.hotels || []).filter((v) => v.email && !asked.has(v.email)).slice(0, 12))).catch(() => setSaved([]));
  }, [count]);
  const toggle = (n) => setPicked((p) => (p.includes(n) ? p.filter((x) => x !== n) : p.length >= 3 ? p : [...p, n]));
  const setRow = (i, k, v) => setRows((x) => x.map((y, j) => (j === i ? { ...y, [k]: v } : y)));
  const send = async () => {
    const hotels = [...saved.filter((v) => picked.includes(v.name)).map((v) => ({ name: v.name, email: v.email })), ...rows.filter((r) => r.name.trim() || r.email.trim())];  // pt.511 — saved list
    if (!hotels.length) { toast('Pick a saved hotel or type a hotel name and its front desk e-mail', 'error'); return; }
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/hotel/ask`, { hotels, note }); setPicked([]); setRows([{ name: '', email: '' }]); setNote(''); toast(`Enquiry e-mailed from Nishka One to ${hotels.length} hotel(s)`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-2 mt-2" data-testid="hotel-ask-form">
      {saved.length > 0 && <>
        <div className="label">Saved hotels · same city first (Travel → Hotels)</div>
        <div className="flex flex-wrap gap-1.5">{saved.map((v) => (
          <button key={v.email} onClick={() => toggle(v.name)} className={`rounded-xl px-3 py-1.5 text-left text-[12px] cursor-pointer border ${picked.includes(v.name) ? 'bg-brand text-white border-brand' : 'bg-white text-ink/80 border-ink/10'}`} data-testid={`hotel-saved-${v.name}`}>
            <b>{v.name}</b>{v.city ? <span className="opacity-60"> · {v.city}</span> : null}
            {v.score && <div className={`text-[10.5px] ${picked.includes(v.name) ? 'text-white/80' : 'text-ink/50'}`} data-testid={`hotel-saved-${v.name}-score`}>{[v.score.reply_hours != null && `replies ~${hrs(v.score.reply_hours)}`, v.score.avg_rate && `avg ${v.score.currency} ${Math.round(v.score.avg_rate)}/night`, v.score.booked && `booked ${v.score.booked}×`].filter(Boolean).join(' · ') || `asked ${v.score.asked}×`}</div>}
          </button>
        ))}</div>
      </>}
      <div className="label">Other hotels</div>
      {rows.map((r, i) => (
        <div key={i} className="grid sm:grid-cols-2 gap-2">
          <Input value={r.name} onChange={(e) => setRow(i, 'name', e.target.value)} placeholder="Hotel name" data-testid={`hotel-ask-name-${i}`} />
          <Input type="email" value={r.email} onChange={(e) => setRow(i, 'email', e.target.value.trim())} placeholder="frontdesk@hotel.com" data-testid={`hotel-ask-email-${i}`} />
        </div>
      ))}
      {rows.length < 3 && <button className="text-[12.5px] font-bold text-brand-deep" onClick={() => setRows((x) => [...x, { name: '', email: '' }])} data-testid="hotel-ask-add-row">+ Add another hotel</button>}
      <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for the hotels (optional) — e.g. late check-in, near the client site" data-testid="hotel-ask-note" />
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <span className="text-[11.5px] text-ink/50">Each hotel gets the guest names, dates, breakfast / requests and a secure reply link. Once every hotel answers, the options go to the requester automatically.</span>
        <button className="btn-primary btn-sm" onClick={send} disabled={busy} data-testid="hotel-ask-send"><Mail size={13} /> {busy ? 'Sending…' : 'E-mail the hotels'}</button>
      </div>
    </div>
  );
}

export function HotelAskPanel({ d, reload }) {
  const toast = useToast();
  const can = d.can || {};
  const hs = d.hotel_rfq?.hotels || [];
  const [rec, setRec] = useState(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!can.hotel_ask && !(hs.length && can.desk)) return null;
  const replied = hs.filter((h) => h.status === 'replied');
  const sendOpts = async () => {
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/hotel/send-options`, { rfq_ids: replied.map((h) => h.rfq_id) }); toast(`${Math.min(3, replied.length)} hotel option(s) sent to ${d.requested_by?.name}`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="card p-4 border-l-4" style={{ borderLeftColor: '#C04365' }} data-testid="hotel-ask-card">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="section-title">Ask hotels · {hs.length ? `${replied.length}/${hs.length} answered` : 'rooms & rates'}</h3>
        {can.hotel_ask && hs.length > 0 && <button className="btn-ghost btn-sm" onClick={() => setOpen((o) => !o)} data-testid="hotel-ask-more">{open ? 'Close' : '+ Ask more hotels'}</button>}
      </div>
      <div className="grid md:grid-cols-2 gap-2">{hs.map((h) => <ReplyRow key={h.rfq_id} d={d} h={h} onRecord={() => setRec(h)} />)}</div>
      {can.hotel_ask && (!hs.length || open) && <AskForm d={d} reload={() => { setOpen(false); reload(); }} />}
      {can.hotel_send_options && <div className="flex justify-end mt-3"><button className="btn-primary btn-sm" onClick={sendOpts} disabled={busy} data-testid="hotel-send-options"><Send size={13} /> {busy ? 'Sending…' : `Send ${Math.min(3, replied.length)} option(s) to ${first(d.requested_by?.name) || 'the requester'}`}</button></div>}
      {rec && <RecordModal d={d} stage="rates" rfqId={rec.rfq_id} hotel={rec.name} onClose={() => setRec(null)} onDone={reload} />}
    </div>
  );
}

function BookingRequest({ d, reload }) {
  const toast = useToast();
  const sel = (d.options?.hotel || []).find((o) => o.option_id === d.selection?.hotel_option_id) || {};
  const rfq = (d.hotel_rfq?.hotels || []).find((h) => h.rfq_id === sel.rfq_id);
  const hb = d.hotel_booking || {};
  const [f, setF] = useState({ email: hb.hotel?.email || sel.email || rfq?.email || '', accounts_email: hb.hotel?.accounts_email || sel.accounts_email || rfq?.reply?.accounts_email || '', payment_mode: hb.payment_mode || 'prepaid', note: '' });
  const [busy, setBusy] = useState(false);
  const again = d.status === 'hotel_requested';
  const prefs = prefsText(d);
  const set = (k) => (e) => setF({ ...f, [k]: k.endsWith('email') ? e.target.value.trim() : e.target.value });
  const send = async () => {
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/hotel/booking-request`, f); toast(`Booking request e-mailed to ${sel.name}${f.accounts_email ? ' (hotel accounts copied)' : ''}`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-ink/10 p-3 mt-2" data-testid="hotel-booking-request">
      <div className="text-[13px]">{again ? 'Resend the booking request to' : `${first(d.requested_by?.name) || 'The requester'} picked`} <b>{sel.name}</b>{sel.total ? <> · <Money v={sel.total} cur={d.currency} /></> : null}</div>
      {prefs && <div className="text-[12px] text-ink/55 mt-0.5" data-testid="hotel-booking-prefs">Guest wants: {prefs}</div>}
      <div className="grid sm:grid-cols-2 gap-3 mt-2">
        <Field label="Front desk / reservations e-mail *"><Input type="email" value={f.email} onChange={set('email')} placeholder="reservations@hotel.com" data-testid="hotel-booking-email" /></Field>
        <Field label="Hotel accounts e-mail (copied, if you have it)"><Input type="email" value={f.accounts_email} onChange={set('accounts_email')} placeholder="accounts@hotel.com" data-testid="hotel-booking-accounts-email" /></Field>
        <Field label="Who pays the hotel" hint={PAY_HINT[f.payment_mode]} className="sm:col-span-2"><Select value={f.payment_mode} onChange={set('payment_mode')} data-testid="hotel-booking-paymode">{Object.entries(PAY_MODES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
        <Field label="Note for the hotel (optional)" className="sm:col-span-2"><Textarea value={f.note} onChange={set('note')} data-testid="hotel-booking-note" /></Field>
      </div>
      <div className="flex justify-end mt-2"><button className={again ? 'btn-ghost btn-sm' : 'btn-primary btn-sm'} onClick={send} disabled={busy} data-testid="hotel-booking-send"><Mail size={13} /> {busy ? 'Sending…' : again ? 'Resend booking request' : 'Send booking request to the hotel'}</button></div>
    </div>
  );
}

export function HotelBookingPanel({ d, reload }) {
  const toast = useToast();
  const can = d.can || {};
  const hb = d.hotel_booking || {};
  const [rec, setRec] = useState(null);
  const [pay, setPay] = useState(false);
  if (!(d.travel_mode === 'hotel' && (can.hotel_send || can.hotel_reply || can.hotel_pay || (can.desk && hb.hotel)))) return null;
  const pm = payMode(d);
  const c = hb.confirm;
  const name = hb.hotel?.name || 'the hotel';
  const stage = d.status === 'hotel_requested' ? 'booking' : 'final';
  return (
    <div className="card p-4 border-l-4" style={{ borderLeftColor: '#7C3AED' }} data-testid="hotel-booking-card">
      <h3 className="section-title mb-2">{can.hotel_pay && !can.hotel_send ? 'Accounts · pay the hotel' : 'Hotel booking'}</h3>
      {d.status === 'hotel_requested' && <div className="text-[12.5px] text-ink/60" data-testid="hotel-booking-waiting">Waiting for {name} to confirm · {PAY_MODES[pm].toLowerCase()} · requested {fmtDateTime(hb.requested_at)} · e-mail {hb.email_status}{hb.hotel?.accounts_email ? ` · accounts ${hb.hotel.accounts_email} copied` : ''}</div>}
      {c && (
        <div className="text-[13px] mt-1" data-testid="hotel-confirm-details">
          <b>{name} confirmed</b>{c.amount ? <> · {pm === 'prepaid' ? 'to pay' : 'total'} <b data-testid="hotel-confirm-amount"><Money v={c.amount} cur={d.currency} /></b></> : null}
          <div className="text-[11.5px] text-ink/50">{[c.confirmation_no && `ref ${c.confirmation_no}`, c.pay_by && `pay by ${fmtDate(c.pay_by)}`, c.via === 'desk' ? 'recorded by the desk' : 'via the hotel’s link', fmtDateTime(c.at)].filter(Boolean).join(' · ')}</div>
          {c.payment_details && <div className="rounded-lg bg-sky-soft/50 text-[12.5px] p-2 mt-1 whitespace-pre-wrap" data-testid="hotel-payment-details">{c.payment_details}</div>}
          {(c.file_ids || []).map((fid) => <button key={fid} className="text-[12px] font-bold text-brand-deep hover:underline flex items-center gap-1 mt-1" onClick={() => openTravelFile(fid)}><Paperclip size={12} /> Open the hotel's proforma / confirmation</button>)}
        </div>
      )}
      {hb.payment && <div className="text-[13px] mt-1" data-testid="hotel-payment-done"><b>Paid</b> <Money v={hb.payment.amount} cur={d.currency} /> <span className="text-ink/50">· ref {hb.payment.payment_ref} · {fmtDate(hb.payment.paid_on)} · by {hb.payment.by?.name}</span></div>}
      {(hb.inbox || []).map((m, i) => (
        <div key={i} className="rounded-lg bg-sky-soft/40 p-2 mt-2 text-[12px]" data-testid={`hotel-inbox-${i}`}>
          <b>📨 {m.sender}</b> · {fmtDateTime(m.at)}<div>{m.subject}</div><div className="text-ink/60 whitespace-pre-wrap">{String(m.text || '').slice(0, 400)}</div>
          {(m.files || []).map((f) => <button key={f.file_id} className="font-bold text-brand-deep hover:underline mr-2" onClick={() => openTravelFile(f.file_id)}>{f.name}</button>)}
        </div>
      ))}
      {can.hotel_send && <BookingRequest d={d} reload={reload} />}
      {can.hotel_reply && (
        <div className="flex flex-wrap gap-2 mt-3">
          <button className="btn-primary btn-sm" onClick={() => setRec(stage)} data-testid="hotel-record-btn">{stage === 'booking' ? "Record hotel's confirmation" : 'Record booking confirmation'}</button>
          <button className="btn-ghost btn-sm" onClick={() => copyLink(d, stage, '', toast)} data-testid="hotel-booking-link"><Link2 size={12} /> Copy hotel link</button>
        </div>
      )}
      {can.hotel_pay && <div className="mt-3"><button className="btn-success btn-sm" onClick={() => setPay(true)} data-testid="hotel-pay-btn"><CreditCard size={13} /> Pay hotel</button></div>}
      {d.status === 'payment_sent' && <div className="text-[12px] text-ink/55 mt-2">Waiting for {name}'s booking confirmation — the hotel got the payment details and a link to send it.</div>}
      {rec && <RecordModal d={d} stage={rec} hotel={name} onClose={() => setRec(null)} onDone={reload} />}
      {pay && <PayModal d={d} onClose={() => setPay(false)} onDone={reload} />}
    </div>
  );
}

/* pt.511 — check-in WhatsApp the day before (10:00 UAE): when it goes, what it says, send it now */
export function CheckinCard({ d }) {
  const toast = useToast();
  const [c, setC] = useState(null);
  const [busy, setBusy] = useState(false);
  const booked = !!d.booking?.hotel && ['booked', 'bill_submitted', 'paid'].includes(d.status);
  const load = () => get(`/api/travel/requests/${d.trip_id}/checkin-reminder`).then(setC).catch(() => setC(null));
  useEffect(() => { if (booked) load(); }, [booked, d.status]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!booked || !c?.eligible) return null;
  const send = async () => {
    setBusy(true);
    try { const r = await post(`/api/travel/requests/${d.trip_id}/checkin-reminder`, {}); toast(`Check-in WhatsApp sent to ${r.sent.map((x) => x.name).join(', ') || 'nobody'}`, 'success'); load(); }
    catch (e) { toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="card p-4 border-l-4 border-l-moss" data-testid="checkin-card">
      <h3 className="section-title mb-1 flex items-center gap-1.5"><MessageCircle size={14} /> Check-in WhatsApp</h3>
      <div className="text-[12.5px] text-ink/60" data-testid="checkin-when">
        {c.sent ? `Sent ${fmtDateTime(c.sent.at)} to ${(c.sent.to || []).map((t) => `${t.name} (${t.whatsapp || '—'})`).join(', ')}` : !c.enabled ? 'Switched off in Travel settings' : `Goes at ${String(c.hour).padStart(2, '0')}:00 UAE on ${fmtDate(c.due_on)} to ${(c.to || []).map((t) => t.name).join(', ') || 'the guests'}`}
      </div>
      {c.text && <pre className="mt-2 rounded-lg bg-moss-soft/40 p-3 text-[12px] whitespace-pre-wrap font-sans" data-testid="checkin-text">{c.text}</pre>}
      {c.can_send && <div className="flex justify-end mt-2"><button className="btn-ghost btn-sm" onClick={send} disabled={busy} data-testid="checkin-send"><MessageCircle size={13} /> {busy ? 'Sending…' : c.sent ? 'Send again now' : 'Send now'}</button></div>}
    </div>
  );
}

/* pt.512 — the booked stay: share card (hotel, address, map, dates) · 1–5 star rating from check-out day · desk: check-out WhatsApp + ratings */
function Stars({ value, onPick, size = 22, testId }) {
  return <div className="flex gap-0.5" data-testid={testId}>{[1, 2, 3, 4, 5].map((n) => <button key={n} type="button" onClick={onPick ? () => onPick(n) : undefined} className={onPick ? 'cursor-pointer' : 'cursor-default'} data-testid={testId ? `${testId}-${n}` : undefined}><Star size={size} className={n <= value ? 'text-amber fill-current' : 'text-ink/20'} /></button>)}</div>;
}

function RateBox({ d, mine, onDone }) {
  const toast = useToast();
  const [stars, setStars] = useState(mine?.stars || 0);
  const [comment, setComment] = useState(mine?.comment || '');
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!stars) { toast('Tap 1 to 5 stars first', 'error'); return; }
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/rating`, { stars, comment }); toast('Thanks — your rating is saved', 'success'); onDone(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-ink/10 p-3 mt-3" data-testid="stay-rate">
      <div className="text-[13px] font-bold mb-1">{mine ? 'Your rating' : 'How was the hotel?'}</div>
      <Stars value={stars} onPick={setStars} testId="stay-rate-stars" />
      <Textarea className="mt-2" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Anything the desk should know? (optional)" data-testid="stay-rate-comment" />
      <div className="flex justify-end mt-2"><button className="btn-primary btn-sm" onClick={save} disabled={busy} data-testid="stay-rate-save">{busy ? 'Saving…' : mine ? 'Update rating' : 'Send rating'}</button></div>
    </div>
  );
}

export function StayCard({ d }) {
  const toast = useToast();
  const [c, setC] = useState(null);
  const [busy, setBusy] = useState(false);
  const booked = !!d.booking?.hotel && ['booked', 'bill_submitted', 'paid'].includes(d.status);
  const load = () => get(`/api/travel/requests/${d.trip_id}/stay`).then(setC).catch(() => setC(null));
  useEffect(() => { if (booked) load(); }, [booked, d.status]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!booked || !c?.eligible) return null;
  const share = async () => {
    try { if (navigator.share) { await navigator.share({ title: c.hotel.name, text: c.share_text }); return; } } catch { return; }
    try { await navigator.clipboard.writeText(c.share_text); toast('Hotel details copied — paste them anywhere', 'success'); } catch { window.prompt('Copy the hotel details:', c.share_text); }
  };
  const sendOut = async () => {
    setBusy(true);
    try { const r = await post(`/api/travel/requests/${d.trip_id}/checkout-reminder`, {}); toast(`Check-out WhatsApp sent to ${r.sent.map((x) => x.name).join(', ') || 'nobody'}`, 'success'); load(); }
    catch (e) { toast(e.detail || 'Could not send', 'error'); } finally { setBusy(false); }
  };
  const co = c.checkout;
  return (
    <div className="card p-4 border-l-4 border-l-sky" data-testid="stay-card">
      <h3 className="section-title mb-1 flex items-center gap-1.5"><BedDouble size={14} /> {c.is_guest ? 'Your stay' : 'Stay'} · {c.hotel.name}</h3>
      {c.hotel.address && <div className="text-[12.5px] text-ink/65 flex items-center gap-1"><MapPin size={12} /> {c.hotel.address}</div>}
      <div className="text-[12.5px] text-ink/60" data-testid="stay-dates">Check-in {fmtDate(c.hotel.check_in)} · check-out {fmtDate(c.hotel.check_out)} by {c.checkout_time}</div>
      <div className="flex flex-wrap gap-2 mt-2">
        <a className="btn-ghost btn-sm" href={c.hotel.map_link} target="_blank" rel="noreferrer" data-testid="stay-map"><MapPin size={12} /> Open map</a>
        <button className="btn-ghost btn-sm" onClick={share} data-testid="stay-share"><Share2 size={12} /> Share hotel details</button>
        <a className="btn-ghost btn-sm" href={`https://wa.me/?text=${encodeURIComponent(c.share_text)}`} target="_blank" rel="noreferrer" data-testid="stay-share-whatsapp"><MessageCircle size={12} /> WhatsApp</a>
      </div>
      <div className="text-[11px] text-ink/45 mt-1">Shares the hotel, address, map pin and dates only — fine to forward to family or a driver.</div>
      {c.can_rate && <RateBox d={d} mine={c.my_rating} onDone={load} />}
      {!c.can_rate && c.my_rating && <div className="mt-2 flex items-center gap-2 text-[12.5px]" data-testid="stay-my-rating">Your rating <Stars value={c.my_rating.stars} size={14} /></div>}
      {(c.ratings || []).length > 0 && (
        <div className="mt-3 space-y-1" data-testid="stay-ratings">
          <div className="label">Guests' ratings</div>
          {c.ratings.map((r) => <div key={r.employee_id} className="text-[12.5px] flex items-center gap-2 flex-wrap"><Stars value={r.stars} size={13} /> <b>{r.name}</b>{r.comment && <span className="text-ink/60">“{r.comment}”</span>}</div>)}
        </div>
      )}
      {co && (
        <div className="mt-3 pt-3 border-t border-ink/10" data-testid="checkout-card">
          <div className="text-[13px] font-bold flex items-center gap-1.5"><MessageCircle size={13} /> Check-out WhatsApp + rating link</div>
          <div className="text-[12.5px] text-ink/60" data-testid="checkout-when">{co.sent ? `Sent ${fmtDateTime(co.sent.at)} to ${(co.sent.to || []).map((t) => `${t.name} (${t.whatsapp || '—'})`).join(', ')}` : !co.enabled ? 'Switched off in Travel settings' : `Goes at ${String(co.hour).padStart(2, '0')}:00 UAE on ${fmtDate(co.due_on)} to ${(co.to || []).map((t) => t.name).join(', ') || 'the guests'}`}</div>
          {co.text && <pre className="mt-2 rounded-lg bg-sky-soft/40 p-3 text-[12px] whitespace-pre-wrap font-sans" data-testid="checkout-text">{co.text}</pre>}
          <div className="flex justify-end mt-2"><button className="btn-ghost btn-sm" onClick={sendOut} disabled={busy} data-testid="checkout-send"><MessageCircle size={13} /> {busy ? 'Sending…' : co.sent ? 'Send again now' : 'Send now'}</button></div>
        </div>
      )}
    </div>
  );
}
