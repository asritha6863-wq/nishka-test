/* pt.353 — booking (PNR / tickets / hotel confirmation), documents (e-tickets · voucher · vendor invoice · attachments), changes & cancellation, itinerary */
import React, { useRef, useState } from 'react';
import { Ticket, Upload, FileText, Copy, Trash2, Ban, PenLine } from 'lucide-react';
import { post, del, uploadForm } from '../../api';
import { Modal, Field, Input, Select, Textarea, useToast } from '../../ui';
import { fmtDateTime } from '../../format';
import { Money, Cur } from '../../components/Money';
import { openTravelFile, DOC_ACCEPT, fileProblem } from '../shared';
import { Row } from './common';
import { TicketReader, TicketPaste } from './DeskAssist';

const KINDS = { attachment: 'Attachment (invitation, agenda…)', eticket: 'E-ticket (one traveler)', voucher: 'Hotel voucher (shared)', vendor_invoice: 'Vendor invoice', hotel_reply: 'Hotel reply / quote', other: 'Other' };

export function BookModal({ open, onClose, d, onSaved }) {
  const toast = useToast();
  const sel = d.selection || {};
  const fo = d.options?.flight?.find((o) => o.option_id === sel.flight_option_id);
  const ho = d.options?.hotel?.find((o) => o.option_id === sel.hotel_option_id);
  const active = d.travelers.filter((t) => t.status !== 'removed');
  const [doF, setDoF] = useState(d.flight?.required && d.flight?.status !== 'booked');
  const [doH, setDoH] = useState(d.hotel?.required && d.hotel?.status !== 'booked');
  const [f, setF] = useState({ pnr: '', airline: fo?.airline || '', cost: fo?.total ?? '' });
  const [tk, setTk] = useState(() => active.map((t) => ({ employee_id: t.employee_id, name: t.name, ticket_no: '', cost: fo ? fo.fare_per_person : '' })));
  const [h, setH] = useState({ confirmation_no: '', name: ho?.name || '', cost: ho?.total ?? '' });
  const [other, setOther] = useState({ cost: '', note: '' });
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [readDoc, setReadDoc] = useState(null);
  const [flags, setFlags] = useState({});
  const onTicket = (r, file) => {
    if (r.kind === 'voucher' || (r.hotel?.confirmation_no && !r.pnr)) {
      if (d.hotel?.required && d.hotel?.status !== 'booked') { setDoH(true); setH((x) => ({ confirmation_no: r.hotel?.confirmation_no || x.confirmation_no, name: r.hotel?.name || x.name, cost: !r.currency_differs && r.hotel?.cost != null ? r.hotel.cost : x.cost })); }
      setReadDoc({ file, kind: 'voucher' });
      return;
    }
    if (d.flight?.required && d.flight?.status !== 'booked') {
      setDoF(true);
      setF((x) => ({ pnr: r.pnr || x.pnr, airline: r.airline || x.airline, cost: !r.currency_differs && r.flight_cost != null ? r.flight_cost : x.cost }));
      const byId = Object.fromEntries((r.matches || []).map((m) => [m.employee_id, m]));
      setTk((rows) => rows.map((t) => { const m = byId[t.employee_id]; return m && m.ticket_no ? { ...t, ticket_no: m.ticket_no, cost: !r.currency_differs && m.cost != null ? m.cost : t.cost } : t; }));
      setFlags(Object.fromEntries((r.matches || []).filter((m) => m.match !== 'exact').map((m) => [m.employee_id, m.warning])));
    }
    if (r.hotel?.confirmation_no && d.hotel?.required && d.hotel?.status !== 'booked') { setDoH(true); setH((x) => ({ confirmation_no: r.hotel.confirmation_no, name: r.hotel.name || x.name, cost: !r.currency_differs && r.hotel.cost != null ? r.hotel.cost : x.cost })); }
    const one = (r.matches || []).filter((m) => m.ticket_no);
    setReadDoc({ file, kind: 'eticket', traveler: one.length === 1 ? one[0].employee_id : null });
  };
  const applyPaste = (rows) => setTk((cur) => cur.map((t) => { const r = rows.find((x) => x.employee_id === t.employee_id); return r ? { ...t, ticket_no: r.ticket, cost: r.cost != null ? r.cost : t.cost } : t; }));
  const save = async () => {
    setBusy(true);
    try {
      const body = { note, other_cost: other.cost === '' ? null : Number(other.cost), other_note: other.note };
      if (doF) body.flight = { pnr: f.pnr, airline: f.airline, cost: f.cost === '' ? null : Number(f.cost), tickets: tk.map((t) => ({ employee_id: t.employee_id, ticket_no: t.ticket_no, cost: t.cost === '' ? 0 : Number(t.cost) })) };
      if (doH) body.hotel = { confirmation_no: h.confirmation_no, name: h.name, cost: h.cost === '' ? null : Number(h.cost) };
      const r = await post(`/api/travel/requests/${d.trip_id}/book`, body);
      if (readDoc?.file && (readDoc.kind === 'voucher' || readDoc.traveler)) {
        try { await uploadForm(`/api/travel/requests/${d.trip_id}/files?kind=${readDoc.kind}${readDoc.traveler ? `&traveler=${readDoc.traveler}` : ''}`, {}, readDoc.file); } catch { toast('Booking saved, but the document could not be attached — upload it under Documents', 'error'); }
      }
      toast(r.status === 'booked' ? 'Booked — travelers notified' : 'Booking recorded', 'success'); onSaved(); onClose();
    } catch (e) { toast(e.detail || 'Could not record the booking', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={`Record booking · ${d.number}`} width="max-w-3xl" testId="book-modal">
      <div className="space-y-4">
        {(d.flight?.status !== 'booked' || d.hotel?.status !== 'booked') && <TicketReader d={d} onParsed={onTicket} />}
        {d.flight?.required && (
          <div className="rounded-xl border border-ink/10 p-3">
            <label className="flex items-center gap-2 font-bold text-[13px]"><input type="checkbox" checked={doF} onChange={(e) => setDoF(e.target.checked)} disabled={d.flight?.status === 'booked'} data-testid="book-flight-toggle" /> Flight {d.flight?.status === 'booked' ? '(already booked)' : ''}</label>
            {doF && <>
              <div className="grid sm:grid-cols-3 gap-2 mt-2">
                <Field label="PNR *"><Input value={f.pnr} onChange={(e) => setF({ ...f, pnr: e.target.value.toUpperCase() })} data-testid="book-pnr" /></Field>
                <Field label="Airline"><Input value={f.airline} onChange={(e) => setF({ ...f, airline: e.target.value })} data-testid="book-airline" /></Field>
                <Field label={<>Flight cost (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={f.cost} onChange={(e) => setF({ ...f, cost: e.target.value })} data-testid="book-flight-cost" /></Field>
              </div>
              <div className="label mt-2">Ticket per traveler</div>
              {tk.length > 1 && <div className="mb-2"><TicketPaste travelers={active} onApply={applyPaste} /></div>}
              {tk.map((t, i) => (
                <div key={t.employee_id} className="grid sm:grid-cols-3 gap-2 items-center mb-1">
                  <div className="text-[13px] font-semibold">{t.name}{flags[t.employee_id] && <div className="text-[11px] text-rust font-normal" data-testid={`book-name-flag-${t.employee_id}`}>{flags[t.employee_id]}</div>}</div>
                  <Input placeholder="Ticket number" value={t.ticket_no} onChange={(e) => setTk((r) => r.map((x, j) => (j === i ? { ...x, ticket_no: e.target.value } : x)))} data-testid={`book-ticket-${t.employee_id}`} />
                  <Input type="number" step="0.01" placeholder="Cost" value={t.cost} onChange={(e) => setTk((r) => r.map((x, j) => (j === i ? { ...x, cost: e.target.value } : x)))} data-testid={`book-ticket-cost-${t.employee_id}`} />
                </div>
              ))}
            </>}
          </div>
        )}
        {d.hotel?.required && (
          <div className="rounded-xl border border-ink/10 p-3">
            <label className="flex items-center gap-2 font-bold text-[13px]"><input type="checkbox" checked={doH} onChange={(e) => setDoH(e.target.checked)} disabled={d.hotel?.status === 'booked'} data-testid="book-hotel-toggle" /> Hotel {d.hotel?.status === 'booked' ? '(already booked)' : ''}</label>
            {doH && <div className="grid sm:grid-cols-3 gap-2 mt-2">
              <Field label="Confirmation no. *"><Input value={h.confirmation_no} onChange={(e) => setH({ ...h, confirmation_no: e.target.value })} data-testid="book-hotel-conf" /></Field>
              <Field label="Hotel"><Input value={h.name} onChange={(e) => setH({ ...h, name: e.target.value })} /></Field>
              <Field label={<>Hotel cost (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={h.cost} onChange={(e) => setH({ ...h, cost: e.target.value })} data-testid="book-hotel-cost" /></Field>
            </div>}
          </div>
        )}
        <div className="grid sm:grid-cols-3 gap-2">
          <Field label={<>Other charges (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={other.cost} onChange={(e) => setOther({ ...other, cost: e.target.value })} placeholder="transfers, visa fee…" data-testid="book-other-cost" /></Field>
          <Field label="Other charges note" className="sm:col-span-2"><Input value={other.note} onChange={(e) => setOther({ ...other, note: e.target.value })} /></Field>
        </div>
        <Field label="Note to travelers"><Textarea value={note} onChange={(e) => setNote(e.target.value)} data-testid="book-note" /></Field>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy || (!doF && !doH && other.cost === '')} data-testid="book-save">{busy ? 'Saving…' : 'Save booking'}</button></div>
    </Modal>
  );
}

export function ChangeModal({ open, onClose, d, onSaved, cancel = false }) {
  const toast = useToast();
  const [f, setF] = useState({ type: cancel ? 'cancellation' : 'date_change', note: '', penalty: '', refund: '', employee_id: '' });
  const [busy, setBusy] = useState(false);
  const desk = d.can?.changes || d.can?.cancel;
  const save = async () => {
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/changes`, { ...f, penalty: Number(f.penalty || 0), refund: Number(f.refund || 0), traveler: f.employee_id || null, employee_id: undefined }); toast(f.type === 'cancellation' && desk ? 'Trip cancelled' : 'Change recorded', 'success'); onSaved(); onClose(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={cancel ? `Cancel trip ${d.number}` : 'Record a change'} width="max-w-lg" testId="change-modal">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Type"><Select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} data-testid="change-type"><option value="date_change">Date change</option><option value="name_correction">Name correction</option><option value="cancellation">Cancellation</option><option value="other">Other</option></Select></Field>
        <Field label="Traveler (optional)"><Select value={f.employee_id} onChange={(e) => setF({ ...f, employee_id: e.target.value })}><option value="">Whole trip</option>{d.travelers.filter((t) => t.status !== 'removed').map((t) => <option key={t.employee_id} value={t.employee_id}>{t.name}</option>)}</Select></Field>
        {desk && <><Field label={<>Penalty (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={f.penalty} onChange={(e) => setF({ ...f, penalty: e.target.value })} data-testid="change-penalty" /></Field>
          <Field label={<>Refund (<Cur cur={d.currency} />)</>}><Input type="number" step="0.01" value={f.refund} onChange={(e) => setF({ ...f, refund: e.target.value })} data-testid="change-refund" /></Field></>}
        <Field label="Details *" className="sm:col-span-2"><Textarea value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="change-note" /></Field>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Back</button><button className={f.type === 'cancellation' && desk ? 'btn-danger' : 'btn-primary'} onClick={save} disabled={busy} data-testid="change-save">{busy ? 'Saving…' : f.type === 'cancellation' && desk ? 'Cancel the trip' : 'Save'}</button></div>
    </Modal>
  );
}

export function Documents({ d, reload }) {
  const toast = useToast();
  const ref = useRef();
  const can = d.can || {};
  const stay = d.travel_mode === 'hotel';   // pt.510 — hotel-only: no e-tickets, the voucher is the usual upload
  const [kind, setKind] = useState(can.upload_docs ? (stay ? 'voucher' : 'eticket') : 'attachment');
  const [who, setWho] = useState(d.travelers.find((t) => t.status !== 'removed')?.employee_id || '');
  const [busy, setBusy] = useState(false);
  const allowed = Object.keys(KINDS).filter((k) => (k === 'attachment' ? can.attach : can.upload_docs) && !(stay && k === 'eticket'));
  const onFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const bad = fileProblem(file);
    if (bad) { toast(bad, 'error'); e.target.value = ''; return; }
    setBusy(true);
    try {
      await uploadForm(`/api/travel/requests/${d.trip_id}/files?kind=${kind}${kind === 'eticket' ? `&traveler=${who}` : ''}`, {}, file);
      toast('Uploaded', 'success'); reload();
    } catch (err) { toast(`Upload failed — ${err.detail || err.message || 'please try again'}`, 'error'); } finally { setBusy(false); e.target.value = ''; }
  };
  const remove = async (f) => { if (!window.confirm(`Remove ${f.name}?`)) return; try { await del(`/api/travel/files/${f.file_id}`); reload(); } catch (err) { toast(err.detail || 'Could not remove', 'error'); } };
  const files = d.files || [];
  return (
    <div className="card p-4" data-testid="documents-panel">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h3 className="section-title">Documents</h3>
        {allowed.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <Select value={kind} onChange={(e) => setKind(e.target.value)} className="!w-auto" data-testid="doc-kind">{allowed.map((k) => <option key={k} value={k}>{KINDS[k]}</option>)}</Select>
            {kind === 'eticket' && <Select value={who} onChange={(e) => setWho(e.target.value)} className="!w-auto" data-testid="doc-traveler">{d.travelers.filter((t) => t.status !== 'removed').map((t) => <option key={t.employee_id} value={t.employee_id}>{t.name}</option>)}</Select>}
            <input ref={ref} type="file" accept={DOC_ACCEPT} className="hidden" onChange={onFile} data-testid="doc-file-input" />
            <button className="btn-primary btn-sm" onClick={() => ref.current?.click()} disabled={busy} data-testid="doc-upload-btn"><Upload size={13} /> {busy ? 'Uploading…' : 'Upload'}</button>
          </div>
        )}
      </div>
      {!files.length && <div className="text-[12.5px] text-ink/45">No shared documents yet — e-tickets sit on each traveler's card.</div>}
      <div className="space-y-1">
        {files.map((f) => (
          <div key={f.file_id} className="flex items-center gap-2 text-[13px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={`doc-${f.file_id}`}>
            <FileText size={14} className="text-ink/40 shrink-0" />
            <button className="font-semibold hover:underline text-left" onClick={() => openTravelFile(f.file_id)} data-testid={`doc-open-${f.file_id}`}>{f.name}</button>
            <span className="pill bg-ink/5 text-ink/60">{f.label || f.kind}</span>
            <span className="text-[11px] text-ink/45 flex-1">{f.uploaded_by?.name} · {fmtDateTime(f.at)}</span>
            {(can.upload_docs || f.uploaded_by?.employee_id === d.me_id) && <button className="p-1 rounded hover:bg-rust-soft text-rust" onClick={() => remove(f)} data-testid={`doc-remove-${f.file_id}`}><Trash2 size={13} /></button>}
          </div>
        ))}
      </div>
    </div>
  );
}

export function BookingPanel({ d, reload }) {
  const toast = useToast();
  const [book, setBook] = useState(false);
  const [change, setChange] = useState(null); // 'change' | 'cancel'
  const can = d.can || {};
  const bk = d.booking;
  const copy = () => { navigator.clipboard?.writeText(d.itinerary || ''); toast('Itinerary copied', 'success'); };
  if (!bk && !can.book && !can.changes && !can.cancel && !can.raise_change) return null;
  return (
    <div className="card p-4" data-testid="booking-panel">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h3 className="section-title">Booking</h3>
        <div className="flex flex-wrap gap-2">
          {can.book && <button className="btn-primary btn-sm" onClick={() => setBook(true)} data-testid="book-btn"><Ticket size={13} /> {bk ? 'Update booking' : 'Record booking'}</button>}
          {(can.changes || can.raise_change) && <button className="btn-ghost btn-sm" onClick={() => setChange('change')} data-testid="change-btn"><PenLine size={13} /> {can.changes ? 'Record change' : 'Raise a change'}</button>}
          {can.cancel && <button className="btn-danger btn-sm" onClick={() => setChange('cancel')} data-testid="cancel-trip-btn"><Ban size={13} /> Cancel trip</button>}
        </div>
      </div>
      {bk ? (
        <>
          {bk.flight && <Row k="Flight" v={<span>PNR <b className="num">{bk.flight.pnr}</b> · {bk.flight.airline} · <Money v={bk.flight.cost} cur={d.currency} /></span>} testId="booking-flight" />}
          {bk.hotel && <Row k="Hotel" v={<span>{bk.hotel.name} · confirmation <b className="num">{bk.hotel.confirmation_no}</b> · <Money v={bk.hotel.cost} cur={d.currency} /></span>} testId="booking-hotel" />}
          {bk.other && <Row k="Other charges" v={<span><Money v={bk.other.cost} cur={d.currency} /> {bk.other.note}</span>} />}
          <Row k="Actual total" v={<span className="num"><Money v={bk.actual_total} cur={d.currency} />{d.currency !== 'AED' && <span className="text-ink/50 font-normal"> ≈ <Money v={bk.actual_total_aed} /></span>}</span>} testId="booking-total" />
          {d.selection?.total != null && <Row k="vs selected" v={<span className={Math.abs(bk.actual_total - d.selection.total) > 0.5 ? 'text-amber' : 'text-moss'}><Money v={bk.actual_total - d.selection.total} cur={d.currency} /> difference</span>} />}
          {bk.note && <Row k="Note" v={bk.note} />}
          {d.itinerary && (
            <div className="mt-3 rounded-xl bg-paper-2/70 p-3" data-testid="itinerary">
              <div className="flex items-center justify-between mb-1"><span className="label !mb-0">Itinerary summary</span><button className="btn-ghost btn-sm" onClick={copy} data-testid="itinerary-copy"><Copy size={12} /> copy</button></div>
              <pre className="text-[12px] whitespace-pre-wrap font-sans">{d.itinerary}</pre>
            </div>
          )}
        </>
      ) : <div className="text-[12.5px] text-ink/45">Not booked yet.</div>}
      {d.changes?.length > 0 && (
        <div className="mt-3">
          <div className="label">Changes & cancellations</div>
          {d.changes.map((c) => (
            <div key={c.change_id} className="text-[12.5px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={`change-${c.change_id}`}>
              <b>{c.label}</b> · {c.note} · {c.by?.name} · {fmtDateTime(c.at)}{c.penalty > 0 && <span className="text-rust"> · penalty <Money v={c.penalty} cur={c.currency} /></span>}{c.refund > 0 && <span className="text-moss"> · refund <Money v={c.refund} cur={c.currency} /></span>}{c.status === 'requested' && <span className="pill bg-amber-soft text-amber ml-1">requested</span>}
            </div>
          ))}
        </div>
      )}
      {book && <BookModal open onClose={() => setBook(false)} d={d} onSaved={reload} />}
      {change && <ChangeModal open onClose={() => setChange(null)} d={d} onSaved={reload} cancel={change === 'cancel'} />}
    </div>
  );
}
