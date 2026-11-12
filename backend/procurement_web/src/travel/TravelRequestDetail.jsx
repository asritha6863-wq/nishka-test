/* pt.353 — one travel request: trip · travelers · approvals · options · booking · documents · bill · timeline */
import React, { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Check, X, Undo2, Users, Zap, Link2, FileDown, ShieldAlert } from 'lucide-react';
import { get, post } from '../api';
import { PageHeader, Spinner, Notice, useAsync, useToast } from '../ui';
import { fmtDate, fmtDateTime } from '../format';
import { Money, DhText, CurName } from '../components/Money';
import { TBadge, PartPill, SlaPill, CABIN, route, hoursText, useTravel, openTravelExport, GROUND_MODE } from './shared';
import { NudgePanel } from './parts/Nudges';
import { ClaimsPanel } from './parts/Claims';
import { TravelerCards } from './parts/Travelers';
import { OptionsPanel } from './parts/Options';
import { DeskToolsCard } from './parts/DeskTools';
import { BookingPanel, Documents } from './parts/Booking';
import { BillPanel } from './parts/Bill';
import { HotelProgress, HotelAskPanel, HotelBookingPanel, CheckinCard, StayCard } from './parts/Hotel';
import { CommentModal, Row, Who } from './parts/common';

const POL = { flag: { label: 'flag', cls: 'bg-amber-soft text-amber' }, ops: { label: 'needs Ops Head', cls: 'bg-brand-soft text-brand-deep' }, block: { label: 'blocked', cls: 'bg-rust-soft text-rust' } };
function PolicyCard({ d }) {
  const results = [...(d.policy?.results || []), ...((d.selection?.policy_flags || []).map((m) => ({ key: `sel-${m}`, label: 'Selection', action: 'flag', message: m })))];
  if (!results.length) return null;
  return (
    <div className="card p-4 border-l-4 border-l-amber" data-testid="policy-card">
      <h3 className="section-title mb-2 flex items-center gap-1.5"><ShieldAlert size={14} /> Travel policy check · {results.length}</h3>
      {results.map((r, i) => <div key={r.key || i} className="flex gap-2 items-start text-[12.5px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={`policy-${r.key}`}><span className={`pill ${(POL[r.action] || POL.flag).cls}`}>{(POL[r.action] || POL.flag).label}</span><span><b>{r.label}</b> — <DhText text={r.message} /></span></div>)}
      <div className="text-[11.5px] text-ink/45 mt-1">Rules are configured in Travel settings → Policy rules.</div>
    </div>
  );
}

function OpsBar({ d, reload }) {
  const toast = useToast();
  const [m, setM] = useState(null); // approve | reject | send_back | withdraw
  const can = d.can || {};
  if (!can.decide_ops && !can.withdraw) return null;
  const re = d.status === 'pending_reapproval';
  const go = async (action, comment) => {
    if (action === 'withdraw') { await post(`/api/travel/requests/${d.trip_id}/withdraw`, { comment }); toast('Request withdrawn', 'success'); }
    else { await post(`/api/travel/requests/${d.trip_id}/decide`, { action, comment }); toast(action === 'approve' ? (re ? 'Selection approved' : 'Approved — sent to the travel desk') : action === 'reject' ? (re ? 'Selection declined' : 'Rejected') : 'Sent back to the requester', 'success'); }
    reload();
  };
  return (
    <div className={`card p-4 border-l-4 ${can.decide_ops ? 'border-l-brand' : 'border-l-ink/20'}`} data-testid="ops-bar">
      {can.decide_ops && <>
        <div className="font-extrabold">{re ? 'Re-approval needed — the selected option is above the limit or policy' : 'Operations Head approval'}</div>
        {re && d.selection?.reapproval_reasons?.length > 0 && <div className="text-[12.5px] text-amber mt-1" data-testid="ops-reasons"><DhText text={d.selection.reapproval_reasons.join('; ')} /></div>}
        {!re && d.warnings?.length > 0 && <div className="text-[12.5px] text-amber mt-1">{d.warnings.join(' · ')}</div>}
        <div className="flex flex-wrap gap-2 mt-3">
          <button className="btn-success btn-sm" onClick={() => setM('approve')} data-testid="ops-approve"><Check size={13} /> {re ? 'Approve selection' : 'Approve'}</button>
          {!re && <button className="btn-ghost btn-sm" onClick={() => setM('send_back')} data-testid="ops-sendback"><Undo2 size={13} /> Send back</button>}
          <button className="btn-danger btn-sm" onClick={() => setM('reject')} data-testid="ops-reject"><X size={13} /> {re ? 'Decline selection' : 'Reject'}</button>
        </div>
      </>}
      {can.withdraw && <div className={can.decide_ops ? 'mt-3' : ''}><button className="btn-ghost btn-sm text-rust" onClick={() => setM('withdraw')} data-testid="withdraw-btn">Withdraw request</button></div>}
      <CommentModal open={!!m} onClose={() => setM(null)} title={{ approve: 'Approve', reject: re ? 'Decline the selection' : 'Reject the request', send_back: 'Send back to the requester', withdraw: 'Withdraw this request' }[m]}
        need={m === 'reject' || m === 'send_back'} submitLabel={{ approve: 'Approve', reject: re ? 'Decline' : 'Reject', send_back: 'Send back', withdraw: 'Withdraw' }[m]}
        tone={m === 'approve' ? 'btn-success' : m === 'reject' || m === 'withdraw' ? 'btn-danger' : 'btn-dark'} testId="ops-modal" onSubmit={(c) => go(m, c)} />
    </div>
  );
}

const ACTION = { created: 'Created', submitted: 'Submitted', edited: 'Edited', line_approved: 'Line manager approved', traveler_removed: 'Traveler removed', to_operations_head: 'To Operations Head', approved: 'Approved by Operations Head', ground_approved: 'Approved — local travel (line approvals complete)', rejected: 'Rejected', sent_back: 'Sent back', withdrawn: 'Withdrawn',
  options_sent: 'Options sent', option_selected: 'Option selected', option_selected_on_behalf: 'Option selected by the desk', reapproved: 'Selection re-approved', selection_declined: 'Selection declined', alternatives_requested: 'Alternatives requested', booked: 'Booking recorded',
  file_added: 'Document added', file_removed: 'Document removed', details_confirmed: 'Passport details confirmed', change_recorded: 'Change recorded', change_requested: 'Change requested', cancelled: 'Cancelled', bill_submitted: 'Bill submitted', bill_returned: 'Bill returned', bill_paid: 'Bill paid', closed: 'Closed',
  claim_submitted: 'Expense claim submitted', claim_approved: 'Expense claim approved', claim_returned: 'Expense claim returned', claim_rejected: 'Expense claim rejected', claim_settled: 'Expense claim paid', trip_pack: 'Trip pack downloaded', profile_synced: 'Passport details synced',
  escalated: 'Escalated to the Operations Head', chain_fix_requested: 'HR asked to fix the approval chain',
  hotel_rfq_sent: 'Hotels asked for rates', hotel_replied: 'Hotel replied', hotel_booking_requested: 'Booking request sent to the hotel', hotel_confirmed: 'Hotel confirmed', hotel_declined: 'Hotel could not confirm',
  hotel_paid: 'Accounts paid the hotel', hotel_email: 'Hotel e-mail received' };

export default function TravelRequestDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { me } = useTravel();
  const { data: d, loading, error, reload } = useAsync(() => get(`/api/travel/requests/${id}`), [id]);
  if (loading && !d) return <Spinner />;
  if (error || !d) return <Notice tone="error" testId="trip-error">{error?.detail || 'Travel request not found'}</Notice>;
  const dd = { ...d, me_id: me?.employee_id };
  const active = d.travelers.filter((t) => t.status !== 'removed');
  const ground = d.travel_mode === 'ground';
  return (
    <>
      <button className="btn-ghost btn-sm mb-3" onClick={() => nav(-1)} data-testid="trip-back"><ArrowLeft size={13} /> Back</button>
      <PageHeader eyebrow={`Travel · ${ground ? `local travel · ${GROUND_MODE[d.ground_mode] || ''}` : d.travel_mode === 'hotel' ? 'hotel booking' : d.request_type === 'group' ? 'group request' : 'individual request'}`} title={<span className="num">{d.number}</span>}
        sub={<span>{route(d)} · {fmtDate(d.depart_date)}{d.return_date ? ` – ${fmtDate(d.return_date)}` : ''} · {d.reason_label} · requested by {d.requested_by?.name}</span>}
        actions={<div className="flex flex-wrap items-center gap-2">{d.can?.trip_pack && <button className="btn-primary btn-sm" onClick={() => openTravelExport(`/api/travel/requests/${d.trip_id}/trip-pack.pdf`)} data-testid="trip-pack-btn"><FileDown size={13} /> Trip pack (PDF)</button>}<TBadge status={d.status} testId="trip-status" /><SlaPill sla={d.sla} />{d.urgent && <span className="pill bg-rust-soft text-rust" data-testid="trip-urgent"><Zap size={11} /> urgent</span>}{d.request_type === 'group' && <span className="pill bg-brand-soft text-brand-deep"><Users size={11} /> {active.length} travelers</span>}<span className="text-[12px] text-ink/50">next: <b>{d.next_by}</b></span></div>} />
      {d.warnings?.length > 0 && <div className="mb-4"><Notice tone="warn" testId="trip-warnings">{d.warnings.map((w, i) => <div key={i}>{w}</div>)}</Notice></div>}
      {d.possible_group?.length > 0 && <div className="mb-4"><Notice tone="info" testId="trip-possible-group"><Link2 size={13} className="inline mr-1" />Possible group — same destination and dates as {d.possible_group.map((g) => <button key={g.trip_id} className="underline font-bold mr-1" onClick={() => nav(`/travel/requests/${g.trip_id}`)}>{g.number}</button>)}</Notice></div>}
      {d.linked_trip_number && <div className="mb-4"><Notice tone="info">Linked to trip <b>{d.linked_trip_number}</b>{ground ? '' : ' (joined later)'}.</Notice></div>}
      {ground && d.status === 'approved' && <div className="mb-4"><Notice tone="info" testId="trip-ground-approved">Local travel approved — the traveler pays the {(GROUND_MODE[d.ground_mode] || 'taxi').toLowerCase()} and claims the fare with receipts; Accounts settles the claim below.</Notice></div>}
      <div className="grid lg:grid-cols-[1fr_340px] gap-4">
        <div className="space-y-4">
          <OpsBar d={dd} reload={reload} />
          <PolicyCard d={d} />
          <div className="card p-4" data-testid="trip-details">
            <h3 className="section-title mb-2">Trip</h3>
            <div className="grid md:grid-cols-2 gap-x-6">
              <div>
                <Row k="Reason" v={<span>{d.reason_label} — {d.reason}</span>} />
                {d.purchase && <Row k="Purchase" v={<span data-testid="trip-purchase"><b>{d.purchase.supplier}</b>{d.purchase.value > 0 && <> · expected <Money v={d.purchase.value} cur={d.purchase.currency || d.currency} /></>}</span>} />}
                <Row k="Cost center · project" v={[d.cost_center, d.project].filter(Boolean).join(' · ') || '—'} />
                <Row k="Route" v={route(d)} />
                <Row k="Dates" v={`${ground ? (d.within_city ? 'Within the city' : 'Local travel') : { one_way: 'One-way', return: 'Return', multi_city: 'Multi-city' }[d.trip_type]} · ${fmtDate(d.depart_date)}${d.return_date && d.return_date !== d.depart_date ? ` – ${fmtDate(d.return_date)}` : ''}${d.time_window ? ` · ${d.time_window}` : ''}`} />
                {d.multi_city?.length > 0 && <Row k="Legs" v={<div data-testid="trip-legs">{d.multi_city.map((m, i) => <div key={i}>{i + 1}. {m.from_city}{m.from_airport ? ` (${m.from_airport})` : ''} → {m.to_city}{m.to_airport ? ` (${m.to_airport})` : ''} · {fmtDate(m.date)}</div>)}</div>} />}
                <Row k="Currency" v={<span><CurName cur={d.currency} />{d.currency !== 'AED' ? <> · <DhText text={d.fx_text} /></> : null}</span>} testId="trip-currency" />
                {d.budget_estimate != null && <Row k={ground ? 'Estimated fare' : 'Estimated budget'} v={<Money v={d.budget_estimate} cur={d.currency} />} />}
                {ground && <Row k="How" v={`${GROUND_MODE[d.ground_mode] || d.ground_mode} · traveler pays and claims the fare with receipts`} />}
              </div>
              {!ground && <div>
                {d.travel_mode !== 'hotel' && <Row k="Flight" v={<span><PartPill status={d.flight?.status} label="Flight" /> {d.flight?.required ? <>{CABIN[d.flight.cabin_class]}{d.allowed_cabin && d.flight.cabin_class !== d.allowed_cabin ? <span className="text-amber"> (grade allows {CABIN[d.allowed_cabin]})</span> : ''}{d.flight.preferred_airline ? ` · ${d.flight.preferred_airline}` : ''}{d.flight.baggage ? ` · ${d.flight.baggage}` : ''}</> : null}</span>} />}
                <Row k="Hotel" v={<span><PartPill status={d.hotel?.status} label="Hotel" /> {d.hotel?.required ? <>{d.hotel.city} · {fmtDate(d.hotel.check_in)} → {fmtDate(d.hotel.check_out)} · {d.hotel.nights} night(s){d.hotel.room_type ? ` · ${d.hotel.room_type}` : ''}{d.hotel.sharing_ok ? ' · sharing OK' : ''}{d.hotel.area ? ` · near ${d.hotel.area}` : ''}{d.hotel.preferred_hotel ? ` · ${d.hotel.preferred_hotel}` : ''}{d.hotel.breakfast_needed ? ' · breakfast needed' : ''}{d.hotel.requests ? ` · “${d.hotel.requests}”` : ''}</> : null}</span>} />
                <Row k="Transport" v={d.other?.transfer_needed ? 'Airport transfer / local transport needed' : 'No transfer needed'} />
                {(d.advance_total > 0 || d.per_diem_total > 0) && <Row k="Advance · per diem" v={<span><Money v={d.advance_total} cur={d.currency} /> · <Money v={d.per_diem_total} cur={d.currency} /></span>} />}
                {d.other?.notes && <Row k="Notes" v={d.other.notes} />}
              </div>}
              {ground && d.other?.notes && <div><Row k="Notes" v={d.other.notes} /></div>}
            </div>
          </div>
          <div>
            <h3 className="section-title mb-2">Travelers · {active.length}</h3>
            <TravelerCards d={dd} reload={reload} />
          </div>
          <HotelProgress d={dd} />
          <DeskToolsCard d={dd} reload={reload} />
          <HotelAskPanel d={dd} reload={reload} />
          <OptionsPanel d={dd} reload={reload} />
          <HotelBookingPanel d={dd} reload={reload} />
          <StayCard d={dd} />
          <CheckinCard d={dd} />
          <BookingPanel d={dd} reload={reload} />
          <Documents d={dd} reload={reload} />
          <BillPanel d={dd} reload={reload} />
          <ClaimsPanel d={dd} reload={reload} />
          <NudgePanel d={dd} />
        </div>
        <aside className="space-y-4">
          <div className="card p-4" data-testid="trip-people">
            <h3 className="section-title mb-2">People</h3>
            <Row k="Requester" v={<Who p={d.requested_by} />} />
            <Row k="Line approvers" v={d.approver_people?.length ? d.approver_people.map((p) => p.name).join(', ') : '—'} />
            {!ground && <Row k="Operations Head" v={d.ops_people?.map((p) => p.name).join(', ')} />}
            {ground ? <Row k="Accounts" v="settles the fare claim after the store head / HOD approves it" /> : <Row k="Travel desk" v={d.desk_people?.map((p) => p.name).join(', ')} />}
            {d.desk_contact && <Row k="Desk contact" v={d.desk_contact} />}
          </div>
          <div className="card p-4" data-testid="trip-approvals">
            <h3 className="section-title mb-2">Approvals</h3>
            {!d.approvals?.length && <div className="text-[12.5px] text-ink/45">No decisions yet.</div>}
            {d.approvals?.map((a, i) => (
              <div key={i} className="text-[12.5px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={`approval-${i}`}>
                <span className={`pill ${a.action === 'approve' ? 'bg-moss-soft text-moss' : a.action === 'reject' ? 'bg-rust-soft text-rust' : 'bg-amber-soft text-amber'}`}>{a.action}</span> <b>{{ line_manager: 'Line manager', operations_head: 'Operations Head', reapproval: 'Re-approval' }[a.stage] || a.stage}</b>{a.traveler ? ` · ${d.travelers.find((t) => t.employee_id === a.traveler)?.name || a.traveler}` : ''}
                <div className="text-ink/55">{a.by?.name} · {fmtDateTime(a.at)}{a.comment ? ` — ${a.comment}` : ''}{a.auto ? ' (auto)' : ''}</div>
              </div>
            ))}
          </div>
          <div className="card p-4" data-testid="trip-timeline">
            <h3 className="section-title mb-2">Timeline</h3>
            <div className="text-[11.5px] text-ink/45 mb-2">Submitted {fmtDateTime(d.submitted_at)} · at this stage {hoursText(d.sla?.hours)}</div>
            {[...(d.history || [])].reverse().map((h, i) => (
              <div key={i} className="text-[12px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={`history-${i}`}>
                <b>{ACTION[h.action] || h.action.replace(/_/g, ' ')}</b> <span className="text-ink/45">· {h.by?.name} · {fmtDateTime(h.at)}</span>
                {h.note && <div className="text-ink/65"><DhText text={h.note} /></div>}
              </div>
            ))}
          </div>
        </aside>
      </div>
    </>
  );
}
