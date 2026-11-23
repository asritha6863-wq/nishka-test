import React, { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Search, ScanLine } from 'lucide-react';
import { get } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Tabs, Input, useAsync, Empty } from '../ui';
import { money, fmtDate } from '../format';
import { SignaturesBoard } from '../components/SignaturesBoard';
import { AckBoard } from '../components/AckBoard';

const poHit = (q) => { const s = q.toLowerCase(); return (x) => [x.number, x.supplier?.name, x.pr_number, x.branch, x.requested_by?.name].some((v) => (v || '').toLowerCase().includes(s)); };
const TABS = [
  { value: 'open', label: 'Open', statuses: ['draft', 'issued', 'partially_received'] },
  { value: 'received', label: 'Received', statuses: ['received'] },
  { value: 'bills', label: 'Bills', statuses: ['billed'] },  // pt.560 — approved bills recorded as POs (pt.563 — sent for acceptance)
  { value: 'closed', label: 'Closed / cancelled', statuses: ['closed', 'cancelled'] },
  { value: 'all', label: 'All', statuses: null },
  { value: 'signatures', label: 'Awaiting signatures', statuses: ['draft'] },
  { value: 'confirmation', label: 'Awaiting confirmation', statuses: ['issued', 'partially_received'] },  // pt.436
];

export default function PurchaseOrders() {
  const nav = useNavigate();
  const { caps } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') || (sp.get('status') ? 'all' : 'open');
  const preset = sp.get('status')?.split(',');
  const [q, setQ] = useState('');
  const { data, loading } = useAsync(() => get('/api/procurement/purchase-orders?limit=500'), []);
  const rows = useMemo(() => {
    const t = TABS.find((x) => x.value === tab);
    let r = data?.purchase_orders || [];
    if (preset && tab === 'all') r = r.filter((x) => preset.includes(x.status));
    else if (t?.statuses) r = r.filter((x) => t.statuses.includes(x.status));
    if (q) r = r.filter(poHit(q));
    return r;
  }, [data, tab, q, preset]);
  const elsewhere = q && tab !== 'all' ? (data?.purchase_orders || []).filter(poHit(q)).length - (['signatures', 'confirmation'].includes(tab) ? 0 : rows.length) : 0;   // pt.570
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader eyebrow="Ordering" title="Purchase orders" sub="Issued to suppliers from approved requisitions. Receive goods and record invoices from each PO."
        actions={caps.procurement ? <button className="btn-primary" onClick={() => nav('/quote-scan')} data-testid="po-scan-quote-btn"><ScanLine size={15} /> Scan quotation → PO</button> : null} />
      <div className="flex flex-wrap items-center gap-3">
        <Tabs tabs={TABS} value={tab} onChange={(v) => setSp({ tab: v })} testId="po-tabs" />
        <div className="relative mb-4 ml-auto w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="!pl-9" placeholder="Search PO, supplier, PR, store…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="po-search" /></div>
      </div>
      {elsewhere > 0 && <button className="text-[12.5px] font-bold text-brand mb-3 underline" onClick={() => setSp({ tab: 'all' })} data-testid="po-search-elsewhere">{elsewhere} more in other tabs — show all</button>}
      {tab === 'signatures' ? <SignaturesBoard testId="po-signatures-board" /> : tab === 'confirmation' ? <AckBoard testId="po-ack-board" /> : <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="po-table" rows={rows} rowKey={(r) => r.po_id} onRow={(r) => nav(r.external ? `/requisitions/${r.pr_id}` : `/purchase-orders/${r.po_id}`)} empty={<Empty title="No purchase orders in this view" hint="Approved requisitions are converted into POs by procurement." />} cols={[
            { h: 'PO', render: (r) => <><div className="num font-bold" data-testid={`po-row-number-${r.po_id}`}>{r.number}{r.external && <span className="pill bg-paper-2 text-ink/60 ml-2 !py-0" data-testid={`po-row-erp-${r.pr_id}`}>accounts system</span>}{r.po_date && <span className="pill bg-amber-soft text-amber ml-2 !py-0" title={r.po_date_reason || ''} data-testid={`po-row-backdated-${r.po_id}`}>dated {fmtDate(r.po_date)}</span>}</div><div className="text-[11px] text-ink/45 num">from {r.pr_number}</div></> },
            { h: 'Supplier', render: (r) => <span className="font-semibold">{r.supplier?.name}</span> },
            { h: 'Deliver to', key: 'branch' },
            { h: 'Expected', render: (r) => <span className={r.expected_delivery && r.expected_delivery < today && ['issued', 'partially_received'].includes(r.status) ? 'text-rust font-bold' : ''}>{fmtDate(r.expected_delivery)}</span> },
            { h: 'Received', render: (r) => <div className="w-28"><div className="flex justify-between text-[11px] text-ink/55"><span>{r.received_pct}%</span></div><div className="h-1.5 rounded-full bg-paper-2"><div className={`h-full rounded-full ${r.received_pct >= 100 ? 'bg-moss' : 'bg-amber'}`} style={{ width: `${Math.min(100, r.received_pct)}%` }} /></div></div> },
            { h: 'Status', render: (r) => <Badge status={r.status} /> },
            { h: 'Total', right: true, render: (r) => <b>{money(r.total, r.currency)}</b> },
          ]} />
        )}
      </Card>}
    </>
  );
}
