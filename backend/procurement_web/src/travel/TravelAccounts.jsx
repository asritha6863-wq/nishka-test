/* pt.353 — Accounts: travel bills queue (unpaid / returned / paid), ageing, totals per currency + AED, Excel export */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Download } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Empty, Tabs, Stat, useAsync } from '../ui';
import { fmtDate, fmtDateTime } from '../format';
import { Money, Cur, DhText } from '../components/Money';
import { TBadge, route, TravelSubnav, openTravelExport, useTravel } from './shared';
import { ClaimsQueue } from './parts/Claims';

export default function TravelAccounts() {
  const nav = useNavigate();
  const [tab, setTab] = useState('unpaid');
  const canDl = useTravel().me?.can_download !== false;   // pt.576
  const { data, loading } = useAsync(() => (tab === 'claims' ? Promise.resolve(null) : get(`/api/travel/accounts/queue?status=${tab}`)), [tab]);
  const d = data || { bills: [], unpaid_totals: {} };
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Bills & Accounts" sub="Every bill arrives tied to who travelled, where, why and who approved — verify against the booking, then clear or return it. Approved expense claims land in the Expense claims tab."
        actions={<div className="flex items-center gap-2"><Tabs value={tab === 'claims' ? 'claims' : 'bills'} onChange={(v) => setTab(v === 'claims' ? 'claims' : 'unpaid')} testId="accounts-mode" tabs={[{ value: 'bills', label: 'Vendor bills' }, { value: 'claims', label: 'Expense claims' }]} />{tab !== 'claims' && canDl && <button className="btn-ghost" onClick={() => openTravelExport(`/api/travel/accounts/export.xlsx?status=${tab}`)} data-testid="bills-export"><Download size={14} /> Export Excel</button>}</div>} />
      {tab === 'claims' ? <ClaimsQueue /> : <>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <Stat label="Unpaid bills" value={d.unpaid_count || 0} tone="amber" testId="bills-unpaid-count" />
        <Stat label={<>Unpaid · <Cur cur="AED" /></>} value={<Money v={d.unpaid_totals?.AED || 0} />} tone="ink" testId="bills-unpaid-aed" />
        <Stat label={<>Unpaid · <Cur cur="INR" /></>} value={<Money v={d.unpaid_totals?.INR || 0} cur="INR" />} tone="ink" sub={<DhText text={d.fx_text?.INR} />} testId="bills-unpaid-inr" />
        <Stat label={<>Unpaid consolidated (<Cur cur="AED" />)</>} value={<Money v={d.unpaid_total_aed || 0} />} tone="brand" sub={<DhText text={d.fx_text?.USD} />} testId="bills-unpaid-total-aed" />
      </div>
      <Tabs value={tab} onChange={setTab} testId="bills-tabs" tabs={[{ value: 'unpaid', label: 'Unpaid' }, { value: 'returned', label: 'Returned' }, { value: 'paid', label: 'Paid' }, { value: 'all', label: 'All' }]} />
      {loading && !data ? <Spinner /> : (
        <Card pad={false} testId="bills-table-card">
          <Table testId="bills-table" rows={d.bills} rowKey={(r) => r.trip_id} onRow={(r) => nav(`/travel/requests/${r.trip_id}`)} empty={<Empty title="No bills here" />}
            cols={[
              { h: 'Bill', render: (r) => <><span className="num font-bold">{r.bill?.bill_no}</span><div className="text-[11px] text-ink/45">{r.number}</div></> },
              { h: 'Travelers', render: (r) => r.travelers.filter((t) => t.status !== 'removed').map((t) => t.name).join(', ') },
              { h: 'Route · dates', render: (r) => <>{route(r)}<div className="text-[11px] text-ink/45">{fmtDate(r.depart_date)}{r.return_date ? ` – ${fmtDate(r.return_date)}` : ''}</div></> },
              { h: 'Vendor', render: (r) => <>{r.bill?.vendor_name}<div className="text-[11px] text-ink/45">{r.bill?.vendor_invoice_no}</div></> },
              { h: 'Approvals', render: (r) => <span className="text-[12px]">{r.approvals?.map((a) => `${a.by?.name?.split(' ')[0]} ${fmtDate(a.at)}`).join(' · ') || '—'}</span> },
              { h: 'Status', render: (r) => <><TBadge status={r.status} />{r.age_days != null && <div className="text-[11px] text-ink/45 mt-0.5">{r.age_days} d in queue</div>}{Math.abs(r.bill?.variance || 0) > 0.5 && r.status !== 'paid' && <div className="text-[11px] text-amber">variance vs booked</div>}</> },
              { h: 'Submitted', render: (r) => fmtDateTime(r.bill?.submitted_at) },
              { h: 'Total', right: true, render: (r) => <><Money v={r.bill?.total} cur={r.bill?.currency} />{r.bill?.currency !== 'AED' && <div className="text-[11px] text-ink/45">≈ <Money v={r.bill?.total_aed} /></div>}</> },
            ]} />
        </Card>
      )}
      </>}
    </>
  );
}
