import React, { useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Badge, Tabs, useAsync, Empty } from '../ui';
import { money, fmtDate } from '../format';
import { Statements } from '../Statements';

const TABS = [
  { value: 'review', label: 'To approve', statuses: ['matched', 'mismatch'] },
  { value: 'approved', label: 'Approved · unpaid', statuses: ['approved'] },
  { value: 'paid', label: 'Paid', statuses: ['paid'] },
  { value: 'rejected', label: 'Rejected', statuses: ['rejected'] },
  { value: 'all', label: 'All', statuses: null },
  { value: 'statements', label: 'Statements', statuses: null },
];

export default function Invoices() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') || (sp.get('status') === 'approved' ? 'approved' : 'review');
  const { data, loading } = useAsync(() => get('/api/procurement/invoices?limit=500'), []);
  const rows = useMemo(() => { const t = TABS.find((x) => x.value === tab); const r = data?.invoices || []; return t?.statuses ? r.filter((x) => t.statuses.includes(x.status)) : r; }, [data, tab]);
  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.value, (data?.invoices || []).filter((x) => !t.statuses || t.statuses.includes(x.status)).length])), [data]);
  const today = new Date().toISOString().slice(0, 10);
  return (
    <>
      <PageHeader eyebrow="Payables" title="Supplier invoices" sub="Every invoice is matched against its PO and goods receipts before Finance approves payment." />
      <Tabs tabs={TABS.map((t) => ({ ...t, count: t.value === 'statements' ? undefined : counts[t.value] }))} value={tab} onChange={(v) => setSp({ tab: v })} testId="inv-tabs" />
      {tab === 'statements' ? <Statements /> : <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="inv-table" rows={rows} rowKey={(i) => i.inv_id} onRow={(i) => nav(`/invoices/${i.inv_id}`)} empty={<Empty title="No invoices in this view" hint="Record invoices from a purchase order page." />} cols={[
            { h: 'Invoice', render: (i) => <><div className="num font-bold">{i.supplier_invoice_no}</div><div className="text-[11px] text-ink/45 num">{i.number}</div></> },
            { h: 'Supplier', render: (i) => <span className="font-semibold">{i.supplier_name}</span> },
            { h: 'PO / source', render: (i) => i.po_number ? <span className="num">{i.po_number}</span> : <span className="pill bg-amber-soft text-amber !py-0" data-testid={`inv-source-${i.number}`}>Bill · {i.pr_number}</span> },
            { h: 'Store', key: 'branch' },
            { h: 'Invoice date', render: (i) => fmtDate(i.invoice_date) },
            { h: 'Due', render: (i) => <span className={i.due_date && i.due_date < today && ['matched', 'mismatch', 'approved'].includes(i.status) ? 'text-rust font-bold' : ''}>{fmtDate(i.due_date)}</span> },
            { h: 'Status', render: (i) => <Badge status={i.status}>{i.status === 'mismatch' ? `Mismatch · ${i.match?.issues?.length}` : undefined}</Badge> },
            { h: 'Total', right: true, render: (i) => <b>{money(i.total)}</b> },
          ]} />
        )}
      </Card>}
    </>
  );
}
