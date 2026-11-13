/* pt.511 — Hotels: every hotel the desk asked / booked (front desk + accounts e-mail, phone, address, map pin) with its scorecard
   (reply speed, reply rate, average rate, cheapest on the trip, picked / booked) and the hotel-inbox reader status. */
import React, { useEffect, useState } from 'react';
import { BedDouble, Plus, Mail, MapPin, Zap, Tag, RefreshCw, Pencil, Trash2, Star } from 'lucide-react';
import { get, post, put, del } from '../api';
import { Card, PageHeader, Spinner, Empty, Field, Input, Select, Textarea, Modal, Notice, useAsync, useToast } from '../ui';
import { fmtDate, fmtDateTime } from '../format';
import { Money } from '../components/Money';
import { TravelSubnav } from './shared';
import { MailboxLock } from './parts/MailboxLock';

export const hrs = (h) => (h == null ? '—' : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${Math.round(h)} h` : `${(h / 24).toFixed(1)} d`);
const BLANK = { name: '', email: '', city: '', accounts_email: '', phone: '', address: '', map_link: '', checkout_time: '', notes: '' };

function InboxCard() {
  const toast = useToast();
  const { data: d, reload } = useAsync(() => get('/api/travel/hotel-inbox'), []);
  const [busy, setBusy] = useState(false);
  if (!d) return null;
  const check = async () => {
    setBusy(true);
    try { const r = await post('/api/travel/hotel-inbox/check', {}); toast(r.error ? `Could not read the mailbox — ${r.error}` : `${r.checked} new mail(s) checked · ${r.matched} hotel / agency reply(ies) added`, r.error ? 'error' : 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not check the mailbox', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card className="mb-5" testId="hotel-inbox-card">
      <div className="flex items-start gap-3 flex-wrap">
        <Mail size={18} className={d.configured ? 'text-moss mt-0.5' : 'text-ink/40 mt-0.5'} />
        <div className="flex-1 min-w-[240px]">
          <div className="font-bold text-[14px]" data-testid="hotel-inbox-state">{d.configured ? `Reading hotel & agency replies from ${d.mailbox}` : `Hotel replies to ${d.mailbox || 'the Nishka One mailbox'} — not connected yet`}</div>
          <div className="text-[12.5px] text-ink/55 mt-0.5">
            {d.configured ? <>{d.auto ? `Checked every ${d.every_min} minutes` : 'Automatic checks run on the live app only'} · last check {d.last_run ? fmtDateTime(d.last_run) : 'not yet'}{d.last_result ? ` · ${d.last_result.matched} reply(ies) added last time` : ''}</>
              : 'Your IT team adds the 3 Microsoft codes (Mail.Read app). Until then, forward hotel e-mails to the inbound address as today.'}
          </div>
          {d.last_error && <div className="text-[12px] text-rust mt-1" data-testid="hotel-inbox-error">Last error: {d.last_error}</div>}
          {(d.recent || []).length > 0 && (
            <div className="mt-2 space-y-0.5" data-testid="hotel-inbox-recent">
              {d.recent.map((m, i) => <div key={i} className="text-[11.5px] text-ink/60">{fmtDateTime(m.at)} · {m.sender} · {m.subject?.slice(0, 70)} → <b>{m.result?.number || '—'}</b> {m.result?.status === 'matched' ? '✓' : m.result?.status}</div>)}
            </div>
          )}
        </div>
        {d.configured && <button className="btn-ghost btn-sm" onClick={check} disabled={busy} data-testid="hotel-inbox-check"><RefreshCw size={13} /> {busy ? 'Checking…' : 'Check now'}</button>}
      </div>
      {d.configured && <MailboxLock lock={d.lock} onDone={reload} />}
    </Card>
  );
}

function HotelModal({ hotel, onClose, onDone }) {
  const toast = useToast();
  const [f, setF] = useState({ ...BLANK, ...Object.fromEntries(Object.entries(hotel || {}).filter(([k]) => k in BLANK).map(([k, v]) => [k, v || ''])) });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    setBusy(true);
    try { hotel?.hotel_id ? await put(`/api/travel/hotels/${hotel.hotel_id}`, f) : await post('/api/travel/hotels', f); toast(`${f.name} saved`, 'success'); onDone(); onClose(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={hotel?.hotel_id ? `Edit ${hotel.name}` : 'Save a hotel'} width="max-w-xl" testId="hotel-edit-modal">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Hotel name *"><Input value={f.name} onChange={set('name')} data-testid="hotel-edit-name" /></Field>
        <Field label="City"><Input value={f.city} onChange={set('city')} placeholder="MUMBAI" data-testid="hotel-edit-city" /></Field>
        <Field label="Front desk / reservations e-mail *"><Input type="email" value={f.email} onChange={set('email')} data-testid="hotel-edit-email" /></Field>
        <Field label="Accounts e-mail"><Input type="email" value={f.accounts_email} onChange={set('accounts_email')} data-testid="hotel-edit-accounts-email" /></Field>
        <Field label="Phone"><Input value={f.phone} onChange={set('phone')} data-testid="hotel-edit-phone" /></Field>
        <Field label="Google Maps link" hint="Sent to the guest the day before check-in"><Input value={f.map_link} onChange={set('map_link')} placeholder="https://maps.app.goo.gl/…" data-testid="hotel-edit-map" /></Field>
        <Field label="Check-out time"><Input value={f.checkout_time} onChange={set('checkout_time')} placeholder="12:00" data-testid="hotel-edit-checkout-time" /></Field>
        <Field label="Address"><Input value={f.address} onChange={set('address')} data-testid="hotel-edit-address" /></Field>
        <Field label="Notes" className="sm:col-span-2"><Textarea value={f.notes} onChange={set('notes')} placeholder="corporate rate code, contact person…" data-testid="hotel-edit-notes" /></Field>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy} data-testid="hotel-edit-save">{busy ? 'Saving…' : 'Save hotel'}</button></div>
    </Modal>
  );
}

function HotelRow({ h, d, canEdit, onEdit, onRemove }) {
  const sc = h.score;
  const key = h.email;
  return (
    <div className="card p-4" data-testid={`hotel-row-${key}`}>
      <div className="flex items-start gap-3 flex-wrap">
        <BedDouble size={18} className="text-brand mt-0.5" />
        <div className="flex-1 min-w-[220px]">
          <div className="flex items-center gap-2 flex-wrap">
            <b className="text-[14.5px]" data-testid={`hotel-row-${key}-name`}>{h.name}</b>
            {h.city && <span className="pill bg-ink/5 text-ink/60">{h.city}</span>}
            {key === d.fastest && <span className="pill bg-sky-soft text-sky" data-testid={`hotel-row-${key}-fastest`}><Zap size={11} /> fastest reply</span>}
            {key === d.cheapest && <span className="pill bg-moss-soft text-moss" data-testid={`hotel-row-${key}-cheapest`}><Tag size={11} /> cheapest</span>}
            {key === d.best_rated && <span className="pill bg-amber-soft text-amber" data-testid={`hotel-row-${key}-best-rated`}><Star size={11} /> staff favourite</span>}
            {!h.hotel_id && <span className="pill bg-amber-soft text-amber">{h.source === 'settings' ? 'from Travel settings' : 'not saved yet'}</span>}
          </div>
          <div className="text-[12px] text-ink/60 mt-1">Front desk {h.email}{h.accounts_email ? ` · accounts ${h.accounts_email}` : ''}{h.phone ? ` · ${h.phone}` : ''}</div>
          {(h.address || h.map_link) && <div className="text-[12px] text-ink/60 flex items-center gap-1"><MapPin size={12} /> {h.address}{h.map_link && <a href={h.map_link} target="_blank" rel="noreferrer" className="text-brand-deep font-bold ml-1">map</a>}</div>}
          {h.notes && <div className="text-[11.5px] text-ink/50 italic">{h.notes}</div>}
          {(sc?.comments || []).map((c, i) => <div key={i} className="text-[11.5px] text-ink/60" data-testid={`hotel-row-${key}-comment-${i}`}>{'★'.repeat(c.stars)} “{c.comment}” — {c.name}</div>)}
        </div>
        {canEdit && (
          <div className="flex gap-1.5">
            <button className="btn-ghost btn-sm" onClick={onEdit} data-testid={`hotel-row-${key}-edit`}><Pencil size={12} /> {h.hotel_id ? 'Edit' : 'Save'}</button>
            {h.hotel_id && <button className="btn-ghost btn-sm" onClick={onRemove} data-testid={`hotel-row-${key}-remove`}><Trash2 size={12} /></button>}
          </div>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 mt-3 text-[12px]" data-testid={`hotel-row-${key}-score`}>
        <div><div className="label !mb-0">Guests rate it</div><b className="text-[14px]" data-testid={`hotel-row-${key}-stars`}>{sc?.stars_n ? `${sc.stars_avg} ★` : '—'}</b><div className="text-ink/45">{sc?.stars_n ? `${sc.stars_n} rating(s)` : 'not rated yet'}</div></div>
        <div><div className="label !mb-0">Asked</div><b className="text-[14px]">{sc?.asked || 0}</b><div className="text-ink/45">{sc?.last_asked ? `last ${fmtDate(sc.last_asked)}` : 'not in this window'}</div></div>
        <div><div className="label !mb-0">Replies in</div><b className="text-[14px]" data-testid={`hotel-row-${key}-reply`}>{hrs(sc?.reply_hours)}</b><div className="text-ink/45">{sc?.reply_rate != null ? `${sc.reply_rate}% answered` : '—'}</div></div>
        <div><div className="label !mb-0">Avg rate / night</div><b className="text-[14px]" data-testid={`hotel-row-${key}-rate`}>{sc?.avg_rate ? <Money v={sc.avg_rate} cur={sc.currency} /> : '—'}</b><div className="text-ink/45">{sc?.offered ? `${sc.offered} offer(s)` : 'no offer yet'}</div></div>
        <div><div className="label !mb-0">Cheapest on the trip</div><b className="text-[14px]">{sc?.win_pct != null ? `${sc.win_pct}%` : '—'}</b><div className="text-ink/45">{sc?.races ? `${sc.wins} of ${sc.races}` : 'no comparison yet'}</div></div>
        <div><div className="label !mb-0">Booked</div><b className="text-[14px]" data-testid={`hotel-row-${key}-booked`}>{sc?.booked || 0}</b><div className="text-ink/45">{sc?.picked ? `picked ${sc.picked}×${sc.confirm_hours != null ? ` · confirms in ${hrs(sc.confirm_hours)}` : ''}` : 'not picked yet'}</div></div>
      </div>
    </div>
  );
}

export default function TravelHotels() {
  const toast = useToast();
  const [months, setMonths] = useState('6');
  const [cityIn, setCityIn] = useState('');
  const [city, setCity] = useState('');
  useEffect(() => { const t = setTimeout(() => setCity(cityIn.trim()), 450); return () => clearTimeout(t); }, [cityIn]);
  const [q, setQ] = useState('');
  const [edit, setEdit] = useState(null);
  const { data: d, loading, reload } = useAsync(() => get(`/api/travel/hotels?months=${months}&city=${encodeURIComponent(city)}`), [months, city]);
  const rows = (d?.hotels || []).filter((h) => !q || `${h.name} ${h.email} ${h.city}`.toLowerCase().includes(q.toLowerCase()));
  const fastest = d?.hotels?.find((h) => h.email === d.fastest);
  const cheapest = d?.hotels?.find((h) => h.email === d.cheapest);
  const liked = d?.hotels?.find((h) => h.email === d.best_rated);
  const remove = async (h) => {
    if (!window.confirm(`Remove ${h.name} from the hotel list? Past trips keep their records.`)) return;
    try { await del(`/api/travel/hotels/${h.hotel_id}`); toast(`${h.name} removed`, 'success'); reload(); } catch (e) { toast(e.detail || 'Could not remove', 'error'); }
  };
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Hotels" sub="Every hotel the desk asked or booked — contacts saved automatically, with how fast each replies and how its rates compare."
        actions={d?.can_edit && <button className="btn-primary" onClick={() => setEdit({})} data-testid="hotel-add"><Plus size={14} /> Save a hotel</button>} />
      <InboxCard />
      <Card className="mb-5" testId="hotel-filters">
        <div className="grid sm:grid-cols-3 gap-3">
          <Field label="Scorecard window"><Select value={months} onChange={(e) => setMonths(e.target.value)} data-testid="hotel-months"><option value="3">Last 3 months</option><option value="6">Last 6 months</option><option value="12">Last 12 months</option></Select></Field>
          <Field label="City first"><Input value={cityIn} onChange={(e) => setCityIn(e.target.value)} placeholder="MUMBAI" data-testid="hotel-city" /></Field>
          <Field label="Search"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="name or e-mail" data-testid="hotel-search" /></Field>
        </div>
      </Card>
      {loading && !d ? <Spinner /> : (
        <>
          <div className="grid sm:grid-cols-3 gap-3 mb-5">
            <div className="card p-4 border-l-4 border-l-sky" data-testid="hotel-fastest"><div className="label">Fastest reply</div><b>{fastest ? fastest.name : 'Not enough data yet'}</b><div className="text-[12px] text-ink/55">{fastest ? `replies in ~${hrs(fastest.score.reply_hours)} (median of ${fastest.score.reply_n})` : 'Shows once hotels have replied'}</div></div>
            <div className="card p-4 border-l-4 border-l-amber" data-testid="hotel-best-rated"><div className="label">Staff favourite</div><b>{liked ? liked.name : 'No ratings yet'}</b><div className="text-[12px] text-ink/55">{liked ? `${liked.score.stars_avg} ★ from ${liked.score.stars_n} guest rating(s)` : 'Guests rate the hotel from the check-out WhatsApp'}</div></div>
            <div className="card p-4 border-l-4 border-l-moss" data-testid="hotel-cheapest"><div className="label">Cheapest</div><b>{cheapest ? cheapest.name : 'Not enough data yet'}</b><div className="text-[12px] text-ink/55">{cheapest ? `lowest total on ${cheapest.score.win_pct}% of the trips it was compared` : 'Shows once two hotels quote on the same trip'}</div></div>
          </div>
          <div className="text-[12px] text-ink/50 mb-2" data-testid="hotel-summary">{d.hotels.length} hotel(s) · {d.trips} trip(s) with hotel enquiries since {fmtDate(d.since)}</div>
          {rows.length === 0 ? <Empty title="No hotels yet" hint="Hotels are saved the moment the desk asks them for rates from a trip." /> : <div className="space-y-3">{rows.map((h) => <HotelRow key={h.email} h={h} d={d} canEdit={d.can_edit} onEdit={() => setEdit(h)} onRemove={() => remove(h)} />)}</div>}
          <Notice tone="info" testId="hotel-help"><span>Reply time = rate request → the hotel's answer. Cheapest = lowest total among the hotels asked for the same trip. Booked = picked by the requester and confirmed.</span></Notice>
        </>
      )}
      {edit && <HotelModal hotel={edit} onClose={() => setEdit(null)} onDone={reload} />}
    </>
  );
}
