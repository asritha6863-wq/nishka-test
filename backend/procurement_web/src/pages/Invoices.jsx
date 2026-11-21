import React, { useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Wallet } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Badge, Tabs, useAsync, Empty } from '../ui';
import { money, fmtDate, fmtDateTime } from '../format';
import { Statements } from '../Statements';
import { WaitPill } from '../components/WaitPill';

const TABS = [
  { value: 'payments', label: 'Payments to make', statuses: null },  // pt.443 — requests from procurement (advance / balance / full)
  { value: 'review', label: 'To approve', statuses: ['matched', 'mismatch'] },
  { value: 'approved', label: 'Approved · unpaid', statuses: ['approved'] },
  { value: 'paid', label: 'Paid', statuses: ['paid'] },
  { value: 'rejected', label: 'Rejected', statuses: ['rejected'] },
  { value: 'all', label: 'All', statuses: null },
  { value: 'statements', label: 'Statements', statuses: null },
];
const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };

function PaymentRequests({ nav }) {
  const { data, loading } = useAsync(() => get('/api/procurement/payment-requests?status=open'), []);
  if (loading) return <Spinner />;
  const rows = data?.rows || [];
  const approver = data?.approver_names?.join(', ') || 'the Finance head';
  const payer = data?.payer_names?.join(', ') || 'Accounts';
  return (
    <Card pad={false} className="rise" testId="payreq-card">
      <div className="px-4 py-3 border-b border-line text-[12.5px] text-ink/60 flex items-center gap-2"><Wallet size={14} /> The buyer asks (advance, or the balance once the invoice is approved) → {approver} approves → {payer} pays and presses <b>Mark paid</b> on the PO with the bank reference{rows.length ? <> — <b className="num text-ink" data-testid="payreq-open-total">{money(data.open_total)}</b> open</> : ''}. <button className="underline ml-auto shrink-0" onClick={() => nav('/payment-board')} data-testid="payreq-board-link">Payment board →</button></div>
      <Table testId="payreq-table" rows={rows} rowKey={(r) => r.req_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} empty={<Empty title="Nothing waiting for payment" hint="The buyer raises a request from the purchase order page (“Ask for payment”)." />} cols={[
        { h: 'Request', render: (r) => <><div className="num font-bold">{r.number}</div><div className="text-[11px] text-ink/45">{fmtDateTime(r.requested_at)}</div></> },
        { h: 'Supplier', render: (r) => <span className="font-semibold">{r.supplier_name}</span> },
        { h: 'PO', render: (r) => <span className="num">{r.po_number}</span> },
        { h: 'Store', key: 'branch' },
        { h: 'Type', render: (r) => <Badge status="pending_finance">{KIND[r.kind]}{r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''}</Badge> },
        { h: 'Status', render: (r) => <span data-testid={`payreq-status-${r.number}`}>{r.status === 'approved' ? <Badge status="approved">approved — to pay</Badge> : <Badge status="pending_finance">waiting for {approver}</Badge>}</span> },
        { h: 'Waiting', render: (r) => <WaitPill wd={r.waiting_wd} testId={`payreq-wait-${r.number}`} /> },   // pt.567 — working days at this step, oldest first
        { h: 'Asked by', render: (r) => <>{r.requested_by?.name}{r.note ? <div className="text-[11px] text-ink/50 max-w-[260px] truncate" title={r.note}>{r.note}</div> : null}</> },
        { h: 'Amount', right: true, render: (r) => <b className="num">{money(r.amount, r.currency)}</b> },
      ]} />
    </Card>
  );
}

export default function Invoices() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') || (sp.get('status') === 'approved' ? 'approved' : 'review');
  const { data, loading } = useAsync(() => get('/api/procurement/invoices?limit=500'), []);
  const { data: pr } = useAsync(() => get('/api/procurement/payment-requests?status=open').catch(() => null), []);
  const rows = useMemo(() => { const t = TABS.find((x) => x.value === tab); const r = data?.invoices || []; return t?.statuses ? r.filter((x) => t.statuses.includes(x.status)) : r; }, [data, tab]);
  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.value, t.value === 'payments' ? (pr?.rows || []).length : (data?.invoices || []).filter((x) => !t.statuses || t.statuses.includes(x.status)).length])), [data, pr]);
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader eyebrow="Payables" title="Supplier invoices" sub="Every invoice is matched against its PO and goods receipts before Finance approves payment." />
      <Tabs tabs={TABS.map((t) => ({ ...t, count: t.value === 'statements' ? undefined : counts[t.value] }))} value={tab} onChange={(v) => setSp({ tab: v })} testId="inv-tabs" />
      {tab === 'payments' ? <PaymentRequests nav={nav} /> : tab === 'statements' ? <Statements /> : <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="inv-table" rows={rows} rowKey={(i) => i.inv_id} onRow={(i) => nav(`/invoices/${i.inv_id}`)} empty={<Empty title="No invoices in this view" hint="Record invoices from a purchase order page." />} cols={[
            { h: 'Invoice', render: (i) => <><div className="num font-bold">{i.supplier_invoice_no}</div><div className="text-[11px] text-ink/45 num">{i.number}</div></> },
            { h: 'Supplier', render: (i) => <span className="font-semibold">{i.supplier_name}</span> },
            { h: 'PO / source', render: (i) => i.po_number ? <span className="num">{i.po_number}</span> : <span className="pill bg-amber-soft text-amber !py-0" data-testid={`inv-source-${i.number}`}>Bill · {i.pr_number}</span> },
            { h: 'Store', key: 'branch' },
            { h: 'Invoice date', render: (i) => fmtDate(i.invoice_date) },
            { h: 'Due', render: (i) => <span className={i.due_date && i.due_date < today && ['matched', 'mismatch', 'approved'].includes(i.status) ? 'text-rust font-bold' : ''}>{fmtDate(i.due_date)}</span> },
            { h: 'Status', render: (i) => <Badge status={i.status}>{i.status === 'mismatch' ? `Mismatch · ${i.match?.issues?.length}` : undefined}</Badge> },
            { h: 'Total', right: true, render: (i) => <b>{money(i.total, i.currency)}</b> },
          ]} />
        )}
      </Card>}
    </>
  );
}
