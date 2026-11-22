/* pt.354 — Travel spend: month · department · cost center · project · destination, consolidated to AED, Excel for Finance */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Download } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Empty, Tabs, Stat, Field, Input, Select, useAsync } from '../ui';
import { fmtDate } from '../format';
import { Money, Cur } from '../components/Money';
import { TBadge, TravelSubnav, openTravelExport, useTravel } from './shared';

const BASIS = [{ value: 'spend_aed', label: 'Spend (bill, else booking)' }, { value: 'paid_aed', label: 'Paid bills only' }, { value: 'booked_aed', label: 'Booking actuals' }];
const GROUPS = [{ value: 'by_month', label: 'By month', field: 'month' }, { value: 'by_department', label: 'By department', field: 'department' }, { value: 'by_cost_center', label: 'By cost center', field: 'cost_center' }, { value: 'by_project', label: 'By project', field: 'project' }, { value: 'by_destination', label: 'By destination', field: 'destination' }];
const monthLabel = (m) => { const d = new Date(`${m}-01T00:00:00`); return isNaN(d.getTime()) ? m : d.toLocaleString('en-GB', { month: 'short', year: 'numeric' }); };
const shiftMonth = (m, by) => { const d = new Date(+m.slice(0, 4), +m.slice(5, 7) - 1 + by, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function TravelReports() {
  const nav = useNavigate();
  const now = new Date().toISOString().slice(0, 7);
  const [frm, setFrm] = useState(shiftMonth(now, -11));
  const [to, setTo] = useState(now);
  const [basis, setBasis] = useState('spend_aed');
  const [attr, setAttr] = useState('traveler');
  const [group, setGroup] = useState('by_month');
  const canDl = useTravel().me?.can_download !== false;   // pt.576
  const { data: d, loading } = useAsync(() => get(`/api/travel/reports/spend?frm=${frm}&to=${to}&attribution=${attr}`), [frm, to, attr]);
  const g = GROUPS.find((x) => x.value === group);
  const rows = (d?.[group] || []);
  const max = Math.max(1, ...rows.map((r) => r[basis] || 0));
  const t = d?.totals || {};
  const q = `frm=${frm}&to=${to}&attribution=${attr}`;
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Travel spend" sub="Every figure consolidated to UAE Dirham at the travel settings rates. Spend = the vendor bill when there is one, otherwise the booking's actual total."
        actions={canDl ? <button className="btn-ghost" onClick={() => openTravelExport(`/api/travel/reports/spend.xlsx?${q}`)} data-testid="spend-export"><Download size={14} /> Export Excel</button> : null} />
      <Card className="mb-5" testId="spend-filters">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Field label="From month"><Input type="month" value={frm} max={to} onChange={(e) => e.target.value && setFrm(e.target.value)} data-testid="spend-from" /></Field>
          <Field label="To month"><Input type="month" value={to} min={frm} onChange={(e) => e.target.value && setTo(e.target.value)} data-testid="spend-to" /></Field>
          <Field label="Figure"><Select value={basis} onChange={(e) => setBasis(e.target.value)} data-testid="spend-basis">{BASIS.map((b) => <option key={b.value} value={b.value}>{b.label}</option>)}</Select></Field>
          <Field label="Department attribution"><Select value={attr} onChange={(e) => setAttr(e.target.value)} data-testid="spend-attr"><option value="traveler">Each traveler's department (bill split / equal share)</option><option value="requester">Requester's department for the whole trip</option></Select></Field>
        </div>
      </Card>
      {loading && !d ? <Spinner /> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-5" data-testid="spend-totals">
            <Stat label={<>Spend · <Cur cur="AED" /></>} value={<Money v={t.spend_aed || 0} />} tone={basis === 'spend_aed' ? 'brand' : 'ink'} testId="spend-total-spend" />
            <Stat label={<>Booked · <Cur cur="AED" /></>} value={<Money v={t.booked_aed || 0} />} tone={basis === 'booked_aed' ? 'brand' : 'ink'} testId="spend-total-booked" />
            <Stat label={<>Billed · <Cur cur="AED" /></>} value={<Money v={t.billed_aed || 0} />} tone="sky" testId="spend-total-billed" />
            <Stat label={<>Paid · <Cur cur="AED" /></>} value={<Money v={t.paid_aed || 0} />} tone={basis === 'paid_aed' ? 'brand' : 'moss'} testId="spend-total-paid" />
            <Stat label="Trips · travelers" value={`${t.trips || 0} · ${t.travelers || 0}`} tone="amber" testId="spend-total-trips" />
          </div>
          <Tabs value={group} onChange={setGroup} testId="spend-groups" tabs={GROUPS} />
          <Card pad={false} className="mb-5" testId={`spend-${group}`}>
            <Table testId={`spend-table-${group}`} rows={rows} rowKey={(r) => r[g.field]} empty={<Empty title="No spend in this period" />}
              cols={[
                { h: g.label.replace('By ', '').replace(/^./, (c) => c.toUpperCase()), render: (r) => <span className="font-semibold">{g.field === 'month' ? monthLabel(r.month) : r[g.field]}</span> },
                { h: 'Share', render: (r) => <div className="w-40 h-2 bg-paper-2 rounded-full overflow-hidden"><div className="h-2 bg-brand rounded-full" style={{ width: `${Math.max(2, Math.round(((r[basis] || 0) / max) * 100))}%` }} /></div> },
                { h: 'Trips', right: true, render: (r) => r.trips },
                { h: 'Travelers', right: true, render: (r) => r.travelers },
                { h: 'Booked', right: true, render: (r) => <Money v={r.booked_aed} /> },
                { h: 'Billed', right: true, render: (r) => <Money v={r.billed_aed} /> },
                { h: 'Paid', right: true, render: (r) => <Money v={r.paid_aed} /> },
                { h: 'Spend', right: true, render: (r) => <span className="font-bold"><Money v={r.spend_aed} /></span> },
              ]} />
          </Card>
          <Card title={`Trips · ${d.trips.length}`} pad={false} testId="spend-trips">
            <Table testId="spend-trips-table" rows={d.trips} rowKey={(r) => r.trip_id} onRow={(r) => nav(`/travel/requests/${r.trip_id}`)} empty={<Empty title="No booked or billed trips in this period" />}
              cols={[
                { h: 'Trip', render: (r) => <><span className="num font-bold">{r.number}</span><div className="text-[11px] text-ink/45">{fmtDate(r.depart_date)}{r.return_date ? ` – ${fmtDate(r.return_date)}` : ''}</div></> },
                { h: 'Route', render: (r) => r.route || `${r.from_city} → ${r.to_city}` },
                { h: 'Travelers', render: (r) => <>{r.travelers.map((x) => x.name).join(', ')}<div className="text-[11px] text-ink/45">{r.departments.join(' · ')}</div></> },
                { h: 'Cost center · project', render: (r) => [r.cost_center, r.project].filter(Boolean).join(' · ') || '—' },
                { h: 'Status', render: (r) => <><TBadge status={r.status} />{r.bill_no && <div className="text-[11px] text-ink/45 mt-0.5">{r.bill_no} · {r.bill_status}</div>}</> },
                { h: 'Amount', right: true, render: (r) => <><Money v={r.amount_native} cur={r.currency} />{r.currency !== 'AED' && <div className="text-[11px] text-ink/45">≈ <Money v={r.spend_aed} /></div>}</> },
                { h: 'Booked', right: true, render: (r) => <Money v={r.booked_aed} /> },
                { h: 'Paid', right: true, render: (r) => <Money v={r.paid_aed} /> },
              ]} />
          </Card>
        </>
      )}
    </>
  );
}
