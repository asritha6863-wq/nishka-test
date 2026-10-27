/* pt.353 — Travel desk dashboard: queue sorted by travel date, SLA timers, urgent flag, group cards, passport warnings
   pt.368 — desk workload: who is handling how many trips, take / hand over a trip, filter the queue by handler */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Users, AlertTriangle, Zap, Hand, Scale } from 'lucide-react';
import { get, post } from '../api';
import { Card, PageHeader, Spinner, Table, Empty, Stat, Notice, useAsync, useToast } from '../ui';
import { fmtDate } from '../format';
import { Money } from '../components/Money';
import { TBadge, PartPill, SlaPill, route, TravelSubnav, useTravel } from './shared';

function Workload({ w, pick, onPick }) {
  const members = w?.members || [];
  if (!members.length) return <Notice tone="warn" testId="desk-workload-empty">No travel-desk members yet — add them in Travel → Settings → Travel desk.</Notice>;
  const max = Math.max(1, ...members.map((m) => m.active), w.unassigned || 0);
  const card = (key, name, n, sub, tone, isMe) => (
    <button key={key} type="button" onClick={() => onPick(pick === key ? '' : key)} data-testid={`desk-workload-${key}`}
      className={`text-left rounded-xl border px-3 py-2.5 transition ${pick === key ? 'border-brand bg-brand-soft/40' : 'border-ink/10 bg-white hover:border-ink/25'}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12.5px] font-bold truncate">{name}{isMe && <span className="ml-1 text-[10px] text-brand-deep">(you)</span>}</span>
        <span className={`num text-[18px] font-extrabold ${tone}`}>{n}</span>
      </div>
      <div className="mt-1.5 h-1.5 rounded-full bg-ink/[0.06] overflow-hidden"><div className="h-full rounded-full bg-brand" style={{ width: `${Math.round((n / max) * 100)}%` }} /></div>
      <div className="text-[10.5px] text-ink/45 mt-1 truncate">{sub}</div>
    </button>
  );
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-2.5" data-testid="desk-workload">
      {members.map((m) => card(m.employee_id, m.name, m.active,
        [m.by_status?.with_travel_desk ? `${m.by_status.with_travel_desk} to source` : '', m.by_status?.option_selected ? `${m.by_status.option_selected} to book` : '', m.urgent ? `${m.urgent} urgent` : '', m.sla_breached ? `${m.sla_breached} over SLA` : ''].filter(Boolean).join(' · ') || 'nothing in hand',
        m.active === 0 ? 'text-ink/35' : 'text-ink', m.employee_id === w.me))}
      {card('unassigned', 'Unassigned', w.unassigned || 0, w.unassigned ? 'tap a trip → Take' : 'every trip has a handler', w.unassigned ? 'text-rust' : 'text-moss', false)}
    </div>
  );
}

export default function TravelDesk() {
  const nav = useNavigate();
  const toast = useToast();
  const { caps } = useTravel();
  const [country, setCountry] = useState('');
  const [closed, setClosed] = useState(false);
  const [pick, setPick] = useState('');
  const { data, loading, reload } = useAsync(() => get(`/api/travel/desk/queue?country=${country}&include_closed=${closed ? 1 : 0}`), [country, closed]);
  const [busy, setBusy] = useState(false);
  const [plan, setPlan] = useState(null);
  if (loading) return <Spinner />;
  const d = data || { queue: [], counts: {} };
  const c = d.counts || {};
  const w = d.workload || { members: [], unassigned: 0 };
  const deskIds = new Set((w.members || []).map((m) => m.employee_id));
  const rows = !pick ? d.queue : d.queue.filter((r) => (pick === 'unassigned' ? !deskIds.has(r.desk_handler?.employee_id) : r.desk_handler?.employee_id === pick));
  const runReminders = async () => {
    setBusy(true);
    try { const r = await post('/api/travel/reminders/run'); toast(`Reminders: ${r.approver_nudges || 0} approver · ${r.desk_nudges || 0} desk · ${r.quote_alerts || 0} quote · ${r.passport_alerts || 0} passport`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not run the reminders', 'error'); }
    finally { setBusy(false); }
  };
  const assign = async (r, eid) => {
    setBusy(true);
    try { await post(`/api/travel/requests/${r.trip_id}/desk-assign`, { employee_id: eid || null }); toast(eid ? (eid === w.me ? `${r.number} is yours` : `${r.number} handed over`) : `${r.number} released`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not assign', 'error'); }
    finally { setBusy(false); }
  };
  // pt.371 — one tap: unassigned trips → lightest member, then not-yet-worked trips move from the heaviest to the lightest
  const rebalance = async () => {
    setBusy(true);
    try { const r = await post('/api/travel/desk/rebalance'); setPlan(r); toast(r.note, r.moves?.length ? 'success' : 'info'); reload(); }
    catch (e) { toast(e.detail || 'Could not rebalance the desk', 'error'); }
    finally { setBusy(false); }
  };
  const first = (n) => (n || '').split(' ')[0];
  const stop = (e) => e.stopPropagation();
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Travel desk" sub={`${d.queue.length} trip(s) in hand · ${d.option_mode === 'single' ? 'single-quote' : '3-option'} mode · desk SLA ${d.sla_desk_hours} h`}
        actions={<>
          <select className="input !w-auto" value={country} onChange={(e) => setCountry(e.target.value)} data-testid="desk-country"><option value="">Both countries</option><option value="UAE">UAE</option><option value="India">India</option></select>
          <label className="btn-ghost cursor-pointer"><input type="checkbox" checked={closed} onChange={(e) => setClosed(e.target.checked)} data-testid="desk-include-closed" /> include billed / closed</label>
          {caps.manage && <button className="btn-ghost" onClick={runReminders} disabled={busy} data-testid="desk-run-reminders">Run reminders now</button>}
        </>} />
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 mb-5">
        <Stat label="Awaiting approval" value={c.pending_approval || 0} tone="sky" testId="desk-stat-approval" onClick={() => nav('/travel/requests?status=pending_line_manager,pending_operations_head,pending_reapproval')} />
        <Stat label="To source" value={c.with_travel_desk || 0} tone="brand" testId="desk-stat-source" />
        <Stat label="Options sent" value={c.options_sent || 0} tone="amber" testId="desk-stat-options" />
        <Stat label="To book" value={c.option_selected || 0} tone="moss" testId="desk-stat-book" />
        <Stat label="Booked · bill due" value={c.booked || 0} tone="ink" testId="desk-stat-booked" />
        <Stat label="SLA breached" value={c.sla_breached || 0} tone="rust" testId="desk-stat-sla" />
      </div>
      {w.alert && <div className="mb-4"><Notice tone="warn" testId="desk-load-alert"><b>Load alert:</b> {w.alert.note}</Notice></div>}
      <Card title="Desk workload · active trips per handler" testId="desk-workload-card"
        right={<div className="flex items-center gap-3">
          <span className="text-[11.5px] text-ink/45 hidden md:inline">Tap a person to see only their trips · a trip becomes yours when you send options or book it, or tap Take</span>
          {w.can_rebalance && <button className={w.alert ? 'btn-primary btn-sm' : 'btn-ghost btn-sm'} onClick={rebalance} disabled={busy} title="Unassigned trips go to the lightest member; trips still waiting for options move from the heaviest member to the lightest" data-testid="desk-rebalance"><Scale size={13} /> {busy ? 'Spreading…' : 'Spread the load'}</button>}
        </div>}>
        <Workload w={w} pick={pick} onPick={setPick} />
        {plan && (
          <div className="mt-3 rounded-xl bg-paper-2 p-3 text-[12.5px]" data-testid="desk-rebalance-result">
            <div className="font-bold">{plan.note}</div>
            {plan.moves?.length > 0 && <ul className="mt-1 grid sm:grid-cols-2 gap-x-4">{plan.moves.map((m) => <li key={m.trip_id} data-testid={`desk-rebalance-move-${m.number}`}><span className="num font-semibold">{m.number}</span> · {m.from ? `${first(m.from.name)} → ` : 'unassigned → '}<b>{first(m.to?.name)}</b>{m.urgent ? ' · urgent' : ''}</li>)}</ul>}
            <div className="text-ink/50 mt-1">Before: {(plan.before || []).map((a) => `${first(a.name)} ${a.active}`).join(' · ')} → after: {(plan.after || []).map((a) => `${first(a.name)} ${a.active}`).join(' · ')}</div>
          </div>
        )}
      </Card>
      {c.sla_breached > 0 && <div className="my-4"><Notice tone="warn" testId="desk-sla-notice">{c.sla_breached} trip(s) have waited longer than the desk SLA — they show a red timer.</Notice></div>}
      <Card title={pick ? `Queue · ${pick === 'unassigned' ? 'unassigned' : (w.members.find((m) => m.employee_id === pick)?.name || pick)}` : 'Queue · by travel date'} pad={false} testId="desk-queue"
        right={pick ? <button className="btn-ghost" onClick={() => setPick('')} data-testid="desk-clear-pick">Show all</button> : null}>
        <Table testId="desk-queue-table" rows={rows} rowKey={(r) => r.trip_id} onRow={(r) => nav(`/travel/requests/${r.trip_id}`)}
          empty={<Empty title={pick ? 'Nothing here' : 'No approved trips waiting'} hint={pick ? 'No active trips for this pick.' : 'Approved requests land here automatically — flight and hotel are worked in parallel.'} />}
          cols={[
            { h: 'Trip', render: (r) => <><span className="num font-bold">{r.number}</span>{r.urgent && <span className="pill bg-rust-soft text-rust ml-1.5" data-testid={`desk-urgent-${r.number}`}><Zap size={11} /> urgent</span>}{r.request_type === 'group' && <div className="mt-0.5"><span className="pill bg-brand-soft text-brand-deep" data-testid={`desk-group-${r.number}`}><Users size={11} /> group · {r.traveler_count}</span></div>}</> },
            { h: 'Travelers', render: (r) => <>{r.travelers.filter((t) => t.status !== 'removed').map((t) => t.name).join(', ')}{r.unconfirmed?.length > 0 && <div className="text-[11px] text-amber mt-0.5">unconfirmed: {r.unconfirmed.join(', ')}</div>}{r.incomplete?.length > 0 && <div className="text-[11px] text-rust mt-0.5">passport incomplete: {r.incomplete.join(', ')}</div>}</> },
            { h: 'Route', render: (r) => <>{route(r)}<div className="text-[11px] text-ink/45">{fmtDate(r.depart_date)}{r.return_date ? ` – ${fmtDate(r.return_date)}` : ''} · {r.days_to_travel != null ? (r.days_to_travel < 0 ? 'travelled' : `in ${r.days_to_travel} d`) : ''}</div></> },
            { h: 'Status', render: (r) => <><TBadge status={r.status} /><div className="flex flex-wrap gap-1 mt-1"><PartPill status={r.flight?.status} label="Flight" /><PartPill status={r.hotel?.status} label="Hotel" /></div></> },
            { h: 'Desk', render: (r) => {
              const h = r.desk_handler; const active = !['bill_submitted', 'paid', 'cancelled'].includes(r.status);
              return (
                <div onClick={stop} className="flex flex-col gap-1 min-w-[150px]" data-testid={`desk-handler-${r.number}`}>
                  {h ? <span className={`pill ${h.employee_id === w.me ? 'bg-brand-soft text-brand-deep' : 'bg-ink/[0.06] text-ink/70'}`}><Hand size={11} /> {h.name}{h.employee_id === w.me ? ' (you)' : ''}</span> : <span className="text-[11.5px] text-rust font-semibold">unassigned</span>}
                  {active && w.can_assign && (
                    <div className="flex items-center gap-1">
                      {!h && deskIds.has(w.me) && <button className="btn-ghost !py-0.5 !px-2 !text-[11px]" disabled={busy} onClick={() => assign(r, w.me)} data-testid={`desk-take-${r.number}`}>Take</button>}
                      <select className="input !w-auto !py-0.5 !px-1.5 !text-[11px]" value="" disabled={busy} onChange={(e) => e.target.value && assign(r, e.target.value === '__release' ? null : e.target.value)} data-testid={`desk-assign-${r.number}`}>
                        <option value="">{h ? 'Hand to…' : 'Assign to…'}</option>
                        {w.members.filter((m) => m.employee_id !== h?.employee_id).map((m) => <option key={m.employee_id} value={m.employee_id}>{m.name} ({m.active})</option>)}
                        {h && <option value="__release">Release</option>}
                      </select>
                    </div>
                  )}
                </div>
              );
            } },
            { h: 'Flags', render: (r) => <>{r.passport_warnings?.length > 0 && <span className="pill bg-amber-soft text-amber" title={r.passport_warnings.join('\n')} data-testid={`desk-passport-${r.number}`}><AlertTriangle size={11} /> passport</span>}{r.possible_group?.length > 0 && <span className="pill bg-sky-soft text-sky ml-1" title={`Same destination & dates as ${r.possible_group.map((g) => g.number).join(', ')}`} data-testid={`desk-possible-group-${r.number}`}>possible group</span>}</> },
            { h: 'Waiting', render: (r) => <SlaPill sla={r.sla} /> },
            { h: 'Selected', right: true, render: (r) => (r.selection_total ? <Money v={r.selection_total} cur={r.currency} /> : <span className="text-ink/30">—</span>) },
          ]} />
      </Card>
    </>
  );
}
