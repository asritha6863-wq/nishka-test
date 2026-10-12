/* pt.353 — Travel desk dashboard: queue sorted by travel date, SLA timers, urgent flag, group cards, passport warnings */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Users, AlertTriangle, Zap } from 'lucide-react';
import { get, post } from '../api';
import { Card, PageHeader, Spinner, Table, Empty, Stat, Notice, useAsync, useToast } from '../ui';
import { fmtDate } from '../format';
import { Money } from '../components/Money';
import { TBadge, PartPill, SlaPill, route, TravelSubnav, useTravel } from './shared';

export default function TravelDesk() {
  const nav = useNavigate();
  const toast = useToast();
  const { caps } = useTravel();
  const [country, setCountry] = useState('');
  const [closed, setClosed] = useState(false);
  const { data, loading, reload } = useAsync(() => get(`/api/travel/desk/queue?country=${country}&include_closed=${closed ? 1 : 0}`), [country, closed]);
  const [busy, setBusy] = useState(false);
  if (loading) return <Spinner />;
  const d = data || { queue: [], counts: {} };
  const c = d.counts || {};
  const runReminders = async () => {
    setBusy(true);
    try { const r = await post('/api/travel/reminders/run'); toast(`Reminders: ${r.approver_nudges || 0} approver · ${r.desk_nudges || 0} desk · ${r.quote_alerts || 0} quote · ${r.passport_alerts || 0} passport`, 'success'); reload(); }
    catch (e) { toast(e.detail || 'Could not run the reminders', 'error'); }
    finally { setBusy(false); }
  };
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
      {c.sla_breached > 0 && <div className="mb-4"><Notice tone="warn" testId="desk-sla-notice">{c.sla_breached} trip(s) have waited longer than the desk SLA — they show a red timer.</Notice></div>}
      <Card title={`Queue · by travel date`} pad={false} testId="desk-queue">
        <Table testId="desk-queue-table" rows={d.queue} rowKey={(r) => r.trip_id} onRow={(r) => nav(`/travel/requests/${r.trip_id}`)}
          empty={<Empty title="No approved trips waiting" hint="Approved requests land here automatically — flight and hotel are worked in parallel." />}
          cols={[
            { h: 'Trip', render: (r) => <><span className="num font-bold">{r.number}</span>{r.urgent && <span className="pill bg-rust-soft text-rust ml-1.5" data-testid={`desk-urgent-${r.number}`}><Zap size={11} /> urgent</span>}{r.request_type === 'group' && <div className="mt-0.5"><span className="pill bg-brand-soft text-brand-deep" data-testid={`desk-group-${r.number}`}><Users size={11} /> group · {r.traveler_count}</span></div>}</> },
            { h: 'Travelers', render: (r) => <>{r.travelers.filter((t) => t.status !== 'removed').map((t) => t.name).join(', ')}{r.unconfirmed?.length > 0 && <div className="text-[11px] text-amber mt-0.5">unconfirmed: {r.unconfirmed.join(', ')}</div>}{r.incomplete?.length > 0 && <div className="text-[11px] text-rust mt-0.5">passport incomplete: {r.incomplete.join(', ')}</div>}</> },
            { h: 'Route', render: (r) => <>{route(r)}<div className="text-[11px] text-ink/45">{fmtDate(r.depart_date)}{r.return_date ? ` – ${fmtDate(r.return_date)}` : ''} · {r.days_to_travel != null ? (r.days_to_travel < 0 ? 'travelled' : `in ${r.days_to_travel} d`) : ''}</div></> },
            { h: 'Status', render: (r) => <><TBadge status={r.status} /><div className="flex flex-wrap gap-1 mt-1"><PartPill status={r.flight?.status} label="Flight" /><PartPill status={r.hotel?.status} label="Hotel" /></div></> },
            { h: 'Flags', render: (r) => <>{r.passport_warnings?.length > 0 && <span className="pill bg-amber-soft text-amber" title={r.passport_warnings.join('\n')} data-testid={`desk-passport-${r.number}`}><AlertTriangle size={11} /> passport</span>}{r.possible_group?.length > 0 && <span className="pill bg-sky-soft text-sky ml-1" title={`Same destination & dates as ${r.possible_group.map((g) => g.number).join(', ')}`} data-testid={`desk-possible-group-${r.number}`}>possible group</span>}</> },
            { h: 'Waiting', render: (r) => <SlaPill sla={r.sla} /> },
            { h: 'Selected', right: true, render: (r) => (r.selection_total ? <Money v={r.selection_total} cur={r.currency} /> : <span className="text-ink/30">—</span>) },
          ]} />
      </Card>
    </>
  );
}
