/* pt.353 — traveler blocks: passport details (masked unless allowed), line status, confirm / edit, remove, line-manager decisions, e-tickets */
import React, { useState } from 'react';
import { ShieldCheck, ShieldAlert, FileText, UserMinus, Pencil, Check, X, Undo2 } from 'lucide-react';
import { post } from '../../api';
import { Modal, Field, Input, Select, useToast } from '../../ui';
import { fmtDate } from '../../format';
import { Money } from '../../components/Money';
import { openTravelFile, hoursText } from '../shared';
import { CommentModal, Row } from './common';

const LINE = { pending: 'bg-amber-soft text-amber', approved: 'bg-moss-soft text-moss', removed: 'bg-ink/5 text-ink/40', rejected: 'bg-rust-soft text-rust' };

export function TravelerEditModal({ open, onClose, trip, traveler, onSaved }) {
  const toast = useToast();
  const p = traveler?.profile || {};
  const [f, setF] = useState(() => ({ ...p }));
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));
  const save = async () => {
    setBusy(true);
    try { await post(`/api/travel/requests/${trip.trip_id}/lines/${traveler.employee_id}/confirm`, f); toast('Passport details saved', 'success'); onSaved(); onClose(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  const T = (label, k, type = 'text', ph = '') => <Field label={label}><Input type={type} value={f[k] || ''} onChange={set(k)} placeholder={ph} data-testid={`tv-${k}`} /></Field>;
  return (
    <Modal open={open} onClose={onClose} title={`${traveler?.name} · passport details`} width="max-w-3xl" testId="traveler-edit-modal">
      <p className="text-[12.5px] text-ink/55 mb-3">Exactly as printed on the passport — the ticket name must match. Saved to the traveler's profile for next time.</p>
      <div className="grid sm:grid-cols-3 gap-3">
        {T('First name (as per passport)', 'first_name')}{T('Middle name', 'middle_name')}{T('Last name / surname', 'last_name')}
        <Field label="Gender"><Select value={f.gender || ''} onChange={set('gender')} data-testid="tv-gender"><option value="">—</option><option>Male</option><option>Female</option></Select></Field>
        {T('Date of birth', 'dob', 'date')}{T('Nationality', 'nationality')}
        {T('Passport number', 'passport_number')}{T('Passport issue date', 'passport_issue', 'date')}{T('Passport expiry', 'passport_expiry', 'date')}
        {T('Place of issue', 'passport_place')}
        <Field label="Visa"><label className="flex items-center gap-2 text-[13px] mt-2"><input type="checkbox" checked={!!f.visa_required} onChange={set('visa_required')} data-testid="tv-visa_required" /> Visa required for this trip</label></Field>
        {T('Visa type', 'visa_type')}{T('Visa number', 'visa_number')}{T('Visa expiry', 'visa_expiry', 'date')}
        {T('Emirates ID', 'emirates_id')}{T('Aadhaar', 'aadhaar')}{T('PAN', 'pan')}
        {T('Mobile', 'mobile')}{T('E-mail', 'email')}{T('Frequent-flyer no.', 'ffn')}
        {T('Meal preference', 'meal_pref')}{T('Seat preference', 'seat_pref')}
        {T('Emergency contact', 'emergency_name')}{T('Relation', 'emergency_relation')}{T('Emergency phone', 'emergency_phone')}
      </div>
      <div className="flex justify-end gap-2 mt-5"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy} data-testid="tv-save">{busy ? 'Saving…' : 'Confirm & save'}</button></div>
    </Modal>
  );
}

function Passport({ t, trip }) {
  const p = t.profile || {};
  const masked = p.masked;
  return (
    <div className="mt-2 rounded-xl bg-paper-2/60 p-3" data-testid={`traveler-passport-${t.employee_id}`}>
      <div className="flex items-center justify-between mb-1">
        <span className="label !mb-0">Passport block {masked && <span className="text-ink/40 normal-case tracking-normal">· masked</span>}</span>
        {t.confirmed ? <span className="pill bg-moss-soft text-moss" data-testid={`traveler-confirmed-${t.employee_id}`}><ShieldCheck size={11} /> confirmed by traveler</span> : <span className="pill bg-amber-soft text-amber" data-testid={`traveler-unconfirmed-${t.employee_id}`}><ShieldAlert size={11} /> not yet confirmed</span>}
      </div>
      <Row k="Name as per passport" v={[p.first_name, p.middle_name, p.last_name].filter(Boolean).join(' ') || '—'} />
      <Row k="Gender · DOB · Nationality" v={`${p.gender || '—'} · ${masked ? '••/••/••••' : fmtDate(p.dob)} · ${p.nationality || '—'}`} />
      <Row k="Passport" v={<span className="num">{p.passport_number || <span className="text-rust">missing</span>}</span>} />
      <Row k="Issued · Expiry · Place" v={`${fmtDate(p.passport_issue)} · ${fmtDate(p.passport_expiry)} · ${p.passport_place || '—'}`} />
      {(p.visa_required || p.visa_number || p.visa_type) && <Row k="Visa" v={`${p.visa_required ? 'required · ' : ''}${p.visa_type || ''} ${p.visa_number || ''} ${p.visa_expiry ? `· exp ${fmtDate(p.visa_expiry)}` : ''}`} />}
      {(p.emirates_id || p.aadhaar || p.pan) && <Row k="IDs" v={[p.emirates_id && `EID ${p.emirates_id}`, p.aadhaar && `Aadhaar ${p.aadhaar}`, p.pan && `PAN ${p.pan}`].filter(Boolean).join(' · ')} />}
      <Row k="Contact" v={[p.mobile, p.email].filter(Boolean).join(' · ') || '—'} />
      {(p.ffn || p.meal_pref || p.seat_pref) && <Row k="Preferences" v={[p.ffn && `FF ${p.ffn}`, p.meal_pref && `meal ${p.meal_pref}`, p.seat_pref && `seat ${p.seat_pref}`].filter(Boolean).join(' · ')} />}
      {p.emergency_name && <Row k="Emergency" v={`${p.emergency_name} (${p.emergency_relation || '—'}) ${p.emergency_phone || ''}`} />}
      {t.passport_warning && <div className="mt-2 text-[12px] text-amber font-semibold" data-testid={`traveler-passport-warning-${t.employee_id}`}>⚠ {t.passport_warning}</div>}
      {t.missing?.length > 0 && <div className="mt-1 text-[12px] text-rust font-semibold" data-testid={`traveler-missing-${t.employee_id}`}>Missing: {t.missing.map((m) => m.replace(/_/g, ' ')).join(', ')}</div>}
      {trip.allowed_cabin && null}
    </div>
  );
}

export function TravelerCards({ d, reload }) {
  const toast = useToast();
  const [edit, setEdit] = useState(null);
  const [remove, setRemove] = useState(null);
  const [decide, setDecide] = useState(null); // {eid, action}
  const can = d.can || {};
  const lineDecide = async (eid, action, comment) => {
    await post(`/api/travel/requests/${d.trip_id}/lines/${eid}/decide`, { action, comment });
    toast(action === 'approve' ? 'Traveler approved' : action === 'send_back' ? 'Request sent back' : 'Traveler removed', 'success');
    reload();
  };
  return (
    <div className="space-y-3" data-testid="traveler-cards">
      {d.travelers.map((t) => (
        <div key={t.employee_id} className={`card p-4 ${t.status === 'removed' ? 'opacity-60' : ''}`} data-testid={`traveler-card-${t.employee_id}`}>
          <div className="flex flex-wrap items-start gap-2">
            <div className="flex-1 min-w-0">
              <div className="font-extrabold text-[15px]">{t.name} <span className="text-ink/40 font-semibold text-[12px]">· {t.line_id}</span>{t.is_me && <span className="pill bg-brand-soft text-brand-deep ml-1.5">you</span>}</div>
              <div className="text-[12px] text-ink/55">{[t.employee_id, t.department, t.designation, t.grade && `grade ${t.grade}`, t.country].filter(Boolean).join(' · ')}</div>
            </div>
            <span className={`pill ${LINE[t.status] || LINE.pending}`} data-testid={`traveler-status-${t.employee_id}`}>{t.status}{t.auto_approved ? ' · auto' : ''}</span>
          </div>
          {t.auto_approved && <div className="text-[11.5px] text-ink/50 mt-1">{t.auto_approved}</div>}
          {t.chain?.length > 0 && t.status !== 'removed' && (
            <div className="flex flex-wrap items-center gap-1 text-[11.5px] mt-1" data-testid={`traveler-chain-${t.employee_id}`}>
              {t.chain.map((c, i) => {
                const cur = c.status === 'pending' && t.approver_ids?.includes(c.employee_id);
                return (
                  <React.Fragment key={c.employee_id}>
                    {i > 0 && <span className="text-ink/30">›</span>}
                    <span className={c.status === 'approved' ? 'text-emerald-700 font-semibold' : c.status === 'skipped' ? 'text-ink/40' : cur ? 'text-amber-700 font-extrabold' : 'text-ink/60 font-semibold'}>
                      {c.status === 'approved' ? '✓ ' : c.status === 'skipped' ? '↷ ' : cur ? '⏳ ' : ''}{(c.name || c.employee_id).split(' ')[0]} <span className="font-normal">({c.label.toLowerCase()})</span>
                      {c.current && c.waiting_hours != null && <span className={`font-semibold ${c.waiting_hours > (d.sla?.limit_hours || 24) ? 'text-rust' : 'text-ink/50'}`} data-testid={`traveler-step-wait-${t.employee_id}`}> · {hoursText(c.waiting_hours)}{c.reminder_count ? ` · reminded ×${c.reminder_count}` : ''}{c.escalated_at ? ' · 🚨 escalated to the Ops Head' : ''}</span>}
                    </span>
                  </React.Fragment>
                );
              })}
              <span className="text-ink/30">›</span><span className="text-ink/60">{d.travel_mode === 'ground' ? 'Accounts (claim)' : 'Operations Head'}</span>
            </div>
          )}
          {(t.decisions?.length > 1 ? t.decisions : t.decision ? [t.decision] : []).map((dec, i) => <div key={i} className="text-[11.5px] text-ink/60 mt-1">{dec.action} by {dec.by?.name} · {fmtDate(dec.at)}{dec.comment ? ` — ${dec.comment}` : ''}</div>)}
          {t.status === 'pending' && t.approver_ids?.length > 0 && <div className="text-[11.5px] text-ink/50 mt-1">waiting for {(t.chain || []).find((c) => c.status === 'pending' && t.approver_ids.includes(c.employee_id))?.label?.toLowerCase() || 'line manager'} {d.approver_people?.filter((p) => t.approver_ids.includes(p.employee_id)).map((p) => p.name).join(', ') || t.approver_ids.join(', ')}</div>}
          {!['ground', 'hotel'].includes(d.travel_mode) && <Passport t={t} trip={d} />}
          <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2 text-[12.5px]">
            {t.exceptions?.return_date && <span>Returns <b>{fmtDate(t.exceptions.return_date)}</b> (exception)</span>}
            {t.exceptions?.hotel_note && <span>Hotel: <b>{t.exceptions.hotel_note}</b></span>}
            {t.advance?.amount > 0 && <span>Advance <b><Money v={t.advance.amount} cur={t.advance.currency} /></b></span>}
            {t.per_diem?.total > 0 && <span>Per diem <b>{t.per_diem.days} d × <Money v={t.per_diem.rate} cur={t.per_diem.currency} /> = <Money v={t.per_diem.total} cur={t.per_diem.currency} /></b></span>}
            {t.ticket?.pnr && <span data-testid={`traveler-ticket-${t.employee_id}`}>PNR <b className="num">{t.ticket.pnr}</b>{t.ticket.ticket_no ? <> · ticket <b className="num">{t.ticket.ticket_no}</b></> : null}{t.ticket.cost ? <> · <Money v={t.ticket.cost} cur={d.currency} /></> : null}</span>}
          </div>
          {t.documents?.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-2">
              {t.documents.map((f) => <button key={f.file_id} className="btn-ghost btn-sm" onClick={() => openTravelFile(f.file_id)} data-testid={`traveler-doc-${f.file_id}`}><FileText size={13} /> {f.label || f.kind} · {f.name}</button>)}
            </div>
          )}
          {t.status !== 'removed' && (
            <div className="flex flex-wrap gap-2 mt-3">
              {can.decide_lines?.includes(t.employee_id) && <>
                <button className="btn-success btn-sm" onClick={() => lineDecide(t.employee_id, 'approve', '')} data-testid={`line-approve-${t.employee_id}`}><Check size={13} /> Approve</button>
                <button className="btn-ghost btn-sm" onClick={() => setDecide({ eid: t.employee_id, action: 'send_back' })} data-testid={`line-sendback-${t.employee_id}`}><Undo2 size={13} /> Send back</button>
                <button className="btn-danger btn-sm" onClick={() => setDecide({ eid: t.employee_id, action: 'reject' })} data-testid={`line-reject-${t.employee_id}`}><X size={13} /> Reject this traveler</button>
              </>}
              {can.confirm_lines?.includes(t.employee_id) && <button className="btn-ghost btn-sm" onClick={() => setEdit(t)} data-testid={`traveler-edit-${t.employee_id}`}><Pencil size={13} /> {t.is_me ? 'Confirm my details' : 'Edit / confirm details'}</button>}
              {can.remove_traveler && !can.decide_lines?.includes(t.employee_id) && <button className="btn-ghost btn-sm text-rust" onClick={() => setRemove(t)} data-testid={`traveler-remove-${t.employee_id}`}><UserMinus size={13} /> Remove from trip</button>}
            </div>
          )}
        </div>
      ))}
      {edit && <TravelerEditModal open onClose={() => setEdit(null)} trip={d} traveler={edit} onSaved={reload} />}
      <CommentModal open={!!remove} onClose={() => setRemove(null)} title={`Remove ${remove?.name} from the trip`} need submitLabel="Remove traveler" tone="btn-danger" testId="remove-traveler-modal"
        onSubmit={async (c) => { await post(`/api/travel/requests/${d.trip_id}/remove-traveler`, { action: 'remove', traveler: remove.employee_id, comment: c }); toast('Traveler removed', 'success'); reload(); }} />
      <CommentModal open={!!decide} onClose={() => setDecide(null)} title={decide?.action === 'reject' ? 'Reject this traveler' : 'Send the request back'} need
        hint={decide?.action === 'reject' ? 'Only this traveler is removed — the rest of the trip continues.' : 'The whole request returns to the requester for changes.'}
        submitLabel={decide?.action === 'reject' ? 'Reject traveler' : 'Send back'} tone={decide?.action === 'reject' ? 'btn-danger' : 'btn-dark'} testId="line-decide-modal"
        onSubmit={(c) => lineDecide(decide.eid, decide.action, c)} />
    </div>
  );
}
