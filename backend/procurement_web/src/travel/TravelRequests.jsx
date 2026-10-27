/* pt.353 — all travel requests (desk / ops / accounts see every trip; others see their own, their travelers', their approvals) */
import React, { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Empty, useAsync, Input } from '../ui';
import { fmtDate, fmtDateTime } from '../format';
import { Money } from '../components/Money';
import { TBadge, TSTATUS, SlaPill, route, TravelSubnav, useTravel } from './shared';

export default function TravelRequests() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const { caps } = useTravel();
  const status = sp.get('status') || '';
  const scope = sp.get('scope') || 'auto';
  const [q, setQ] = useState('');
  const { data, loading } = useAsync(() => get(`/api/travel/requests?status=${status}&scope=${scope}&q=${encodeURIComponent(q)}`), [status, scope, q]);
  const rows = data?.requests || [];
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Travel requests" sub={`${rows.length} request(s)`} actions={<>
        <Input placeholder="Search trip, city, traveler…" value={q} onChange={(e) => setQ(e.target.value)} className="!w-56" data-testid="travel-search" />
        <select className="input !w-auto" value={status} onChange={(e) => setSp({ status: e.target.value, scope })} data-testid="travel-status-filter">
          <option value="">All statuses</option>
          <option value="pending_line_manager,pending_operations_head,pending_reapproval">Awaiting approval</option>
          {Object.entries(TSTATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        {caps.view_all && <select className="input !w-auto" value={scope} onChange={(e) => setSp({ status, scope: e.target.value })} data-testid="travel-scope-filter"><option value="auto">Everyone</option><option value="mine">Only mine</option></select>}
      </>} />
      {loading && !data ? <Spinner /> : (
        <Card pad={false} testId="travel-requests">
          <Table testId="travel-requests-table" rows={rows} rowKey={(r) => r.trip_id} onRow={(r) => nav(`/travel/requests/${r.trip_id}`)}
            empty={<Empty title="No travel requests" hint="Requests are raised from the Nishka One app (Travel → New request)." />}
            cols={[
              { h: 'Trip', render: (r) => <><span className="num font-bold">{r.number}</span>{r.urgent && <span className="pill bg-rust-soft text-rust ml-1.5">urgent</span>}<div className="text-[11px] text-ink/45">{r.request_type === 'group' ? `group · ${r.traveler_count}` : 'individual'}</div></> },
              { h: 'Travelers', render: (r) => r.travelers.filter((t) => t.status !== 'removed').map((t) => t.name).join(', ') },
              { h: 'Route', render: (r) => <>{route(r)}<div className="text-[11px] text-ink/45">{fmtDate(r.depart_date)}{r.return_date ? ` – ${fmtDate(r.return_date)}` : ''}</div></> },
              { h: 'Reason', render: (r) => <>{r.reason_label}{r.purchase && <div className="text-[11px] text-ink/50" data-testid={`purchase-${r.number}`}>{r.purchase.supplier}{r.purchase.value > 0 && <> · <Money v={r.purchase.value} cur={r.purchase.currency || r.currency} /></>}</div>}</>},
              { h: 'Requested by', render: (r) => r.requested_by?.name },
              { h: 'Status', render: (r) => <><TBadge status={r.status} /> <SlaPill sla={r.sla} /><div className="text-[11px] text-ink/45 mt-0.5">next: {r.next_by}</div></> },
              { h: 'Updated', render: (r) => fmtDateTime(r.updated_at) },
              { h: 'Total', right: true, render: (r) => (r.bill_total != null ? <Money v={r.bill_total} cur={r.currency} /> : r.selection_total ? <Money v={r.selection_total} cur={r.currency} /> : <span className="text-ink/30">—</span>) },
            ]} />
        </Card>
      )}
    </>
  );
}
