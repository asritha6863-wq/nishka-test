import React from 'react';
import { useNavigate } from 'react-router-dom';
import { PackageCheck, Receipt, BadgeCheck, UserCheck } from 'lucide-react';
import { get } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Empty, Notice, useAsync } from '../ui';
import { money, fmtDate, fmtDateTime, PRIORITY, typeOf } from '../format';
import { ApproveAll } from '../components/ApproveAll';

// pt.544 — a USD / INR request shows its own currency (est_total is the AED value used for limits)
const prTotal = (r) => (r.currency && r.currency !== 'AED' ? money(r.est_total_fc ?? r.est_total, r.currency) : money(r.est_total));

const NEXT = { goods_received: { label: 'Confirm goods received', icon: PackageCheck, cls: 'bg-brand-soft text-brand-deep' }, invoice_submitted: { label: 'Submit supplier invoice', icon: Receipt, cls: 'bg-sky-soft text-sky' }, bill_cleared: { label: 'Clear the bill', icon: BadgeCheck, cls: 'bg-amber-soft text-amber' } };

export default function Approvals() {
  const nav = useNavigate();
  const { caps } = useAuth();
  const { data, loading, reload } = useAsync(() => get('/api/procurement/approvals/inbox'), []);
  const [bulkMsg, setBulkMsg] = React.useState('');
  const bulkDone = (m) => { setBulkMsg(m); return reload(); };
  if (loading) return <Spinner />;
  const d = data || {};
  const empty = !d.count;
  const agingN = (d.requisitions || []).filter((r) => r.is_aging).length;
  return (
    <>
      <PageHeader eyebrow="Inbox" title="Approvals & actions" sub={empty ? 'You are all caught up.' : `${d.count} item(s) need your decision${agingN ? ` · ${agingN} aging` : ''}`} />
      {agingN > 0 && <div className="mb-4"><Notice tone="warn" testId="inbox-aging-notice">{agingN} requisition{agingN === 1 ? ' has' : 's have'} been waiting more than the allowed working days — they are listed first.</Notice></div>}
      {bulkMsg && <div className="mb-4" onClick={() => setBulkMsg('')}><Notice tone="success" testId="inbox-bulk-msg">{bulkMsg}</Notice></div>}
      {empty && <Card><Empty title="Nothing waiting for you" hint="Only the steps that are yours show here — requisitions, PO / delivery / invoice / payment steps, invoices and POs that need your action." /></Card>}
      {d.pos_to_approve?.length > 0 && (
        <Card title={`Purchase orders awaiting your approval · ${d.pos_to_approve.length}`} pad={false} className="mb-4 rise" testId="inbox-po-approvals" right={<span className="inline-flex items-center gap-3"><span className="text-[11.5px] text-ink/45">open one to approve or reject — it goes to the supplier after the last box</span><ApproveAll kind="pos" rows={d.pos_to_approve} idKey="po_id" label={(r) => `${r.supplier?.name || ''} · ${r.branch} · ${money(r.total, r.currency)} · your box: ${r.my_label}`} onDone={bulkDone} testPrefix="bulk-pos" /></span>}>
          <Table testId="inbox-po-approve" rows={d.pos_to_approve} rowKey={(r) => r.po_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} cols={[
            { h: 'PO', render: (r) => <><span className="num font-bold" data-testid={`inbox-po-approve-${r.number}`}>{r.number}</span><div className="text-[11px] text-ink/45 num">{r.pr_number}</div></> },
            { h: 'Supplier', render: (r) => r.supplier?.name },
            { h: 'Store', key: 'branch' },
            { h: 'Your box', render: (r) => <span className="pill bg-amber-soft text-amber">{r.my_label}</span> },
            { h: 'Prepared by', render: (r) => r.prepared_by },
            { h: 'Asked', render: (r) => fmtDateTime(r.asked_at) },
            { h: 'Total incl. VAT', right: true, render: (r) => money(r.total, r.currency) },
          ]} />
        </Card>
      )}
      {[['payments_to_approve', 'Supplier payments awaiting your approval', 'inbox-pay-approve', 'open the PO to approve or reject — Accounts pays after you approve'],
        ['payments_to_pay', 'Approved supplier payments to make', 'inbox-pay-make', 'pay, then open the PO → Mark paid with the bank reference']].map(([k, title, tid, hint]) => d[k]?.length > 0 && (
        <Card key={k} title={`${title} · ${d[k].length}`} pad={false} className="mb-4 rise" testId={tid} right={<span className="inline-flex items-center gap-3"><span className="text-[11.5px] text-ink/45">{hint}</span>{k === 'payments_to_approve' && <ApproveAll kind="payments" rows={d[k]} idKey="req_id" label={(r) => `${r.supplier_name} · ${r.po_number} · ${money(r.amount, r.currency)} · asked by ${r.requested_by?.name || '—'}`} onDone={bulkDone} testPrefix="bulk-payments" />}</span>}>
          <Table testId={`${tid}-table`} rows={d[k]} rowKey={(r) => r.req_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} cols={[
            { h: 'Request', render: (r) => <><span className="num font-bold" data-testid={`${tid}-${r.number}`}>{r.number}</span><div className="text-[11px] text-ink/45 num">{r.po_number}</div></> },
            { h: 'Supplier', key: 'supplier_name' },
            { h: 'Store', key: 'branch' },
            { h: 'Type', render: (r) => <span className="pill bg-amber-soft text-amber">{{ advance: 'Advance', balance: 'Balance', full: 'Full payment' }[r.kind]}{r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''}</span> },
            { h: 'Asked by', render: (r) => <>{r.requested_by?.name}{r.approved_by ? <div className="text-[11px] text-ink/45">approved by {r.approved_by.name}</div> : null}</> },
            { h: 'Asked', render: (r) => fmtDateTime(r.requested_at) },
            { h: 'Amount', right: true, render: (r) => <b className="num">{money(r.amount, r.currency)}</b> },
          ]} />
        </Card>
      ))}
      {d.requisitions?.length > 0 && (
        <Card title={`Requisitions awaiting your approval · ${d.requisitions.length}`} pad={false} className="mb-4 rise" testId="inbox-requisitions" right={<ApproveAll kind="requisitions" rows={d.requisitions} idKey="pr_id" label={(r) => `${r.branch} · ${r.requested_by?.name || ''} · ${prTotal(r)}${r.my_steps?.length ? ` · ${r.my_steps.join(' + ')}` : ''}`} onDone={bulkDone} testPrefix="bulk-requisitions" />}>
          <Table testId="inbox-pr" rows={d.requisitions} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} cols={[
            { h: 'Number', render: (r) => <><span className="num font-bold">{r.number}</span><div className="mt-0.5"><span className={`pill !py-0 !px-2 text-[10.5px] ${typeOf(r.request_type || 'purchase').cls}`} data-testid={`inbox-type-${r.number}`}>{typeOf(r.request_type || 'purchase').short}</span></div></> },
            { h: 'Store', render: (r) => <>{r.branch}{r.for_department && <div className="text-[11px] text-ink/45">for {r.for_department}</div>}{r.category_name && <div className="text-[11px] text-ink/45">{r.category_name}</div>}</> },
            { h: 'Requested by', render: (r) => r.requested_by?.name },
            { h: 'Your step', render: (r) => <>{r.my_steps?.length > 1 ? <span className="pill bg-amber-soft text-amber" title="One approval from you clears all of these steps" data-testid={`my-steps-${r.number}`}>{r.my_steps.join(' + ')}</span> : <Badge status={r.status} />}{r.budget?.over && <span className="pill bg-rust-soft text-rust ml-1.5" title={r.budget.headline} data-testid={`over-budget-${r.number}`}>⚠ over budget</span>}{r.is_aging && <span className="pill bg-amber-soft text-amber ml-1.5" title={`Waiting ${r.aging_days} working days at this stage`} data-testid={`aging-${r.number}`}>⏳ {r.aging_days} d</span>}</> },
            { h: 'Priority', render: (r) => <span className={`capitalize ${PRIORITY[r.priority] || ''}`}>{r.priority}</span> },
            { h: 'Needed by', render: (r) => fmtDate(r.needed_by) },
            { h: 'Lines', render: (r) => r.lines?.length, right: true },
            { h: 'Total incl. VAT', right: true, render: (r) => prTotal(r) },
          ]} />
        </Card>
      )}
      {d.lifecycle?.length > 0 && (
        <Card title={`Your next step on approved requests · ${d.lifecycle.length}`} pad={false} className="mb-4 rise rise-1" testId="inbox-lifecycle">
          <Table testId="inbox-life" rows={d.lifecycle} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} cols={[
            { h: 'Number', render: (r) => <span className="num font-bold">{r.number}</span> },
            { h: 'Store', render: (r) => <>{r.branch}{r.category_name && <div className="text-[11px] text-ink/45">{r.category_name}</div>}</> },
            { h: 'Requested by', render: (r) => r.requested_by?.name },
            { h: 'Where it is', render: (r) => <><Badge status={r.status} /><div className="text-[11px] text-ink/45 mt-0.5">{r.po_number ? `PO ${r.po_number}` : ''}{r.supplier_invoice?.no ? ` · inv ${r.supplier_invoice.no}` : ''}</div></> },
            { h: 'Your step', render: (r) => { const n = NEXT[r.next_action]; const I = n?.icon; return n ? <span className={`pill ${n.cls}`} data-testid={`inbox-life-next-${r.number}`}>{I && <I size={12} />} {n.label}</span> : r.next_action; } },
            { h: 'Since', render: (r) => fmtDateTime(r.updated_at) },
            { h: 'Total incl. VAT', right: true, render: (r) => (r.external_po?.total || r.po?.total ? money(r.external_po?.total || r.po?.total, r.currency) : prTotal(r)) },
          ]} />
        </Card>
      )}
      {d.to_convert?.length > 0 && (
        <Card title={`Approved · ready for purchase order · ${d.to_convert.length}`} pad={false} className="mb-4 rise rise-1" testId="inbox-convert">
          <Table testId="inbox-convert" rows={d.to_convert} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} cols={[
            { h: 'Number', render: (r) => <span className="num font-bold">{r.number}</span> },
            { h: 'Store', key: 'branch' },
            { h: 'Supplier (selected quote)', render: (r) => r.selected_supplier_name || <span className="text-ink/40">choose on convert</span> },
            { h: 'Approved', render: (r) => fmtDate(r.approved_at) },
            { h: 'Total incl. VAT', right: true, render: (r) => prTotal(r) },
          ]} />
        </Card>
      )}
      {d.pos_to_issue?.length > 0 && (
        <Card title={`Draft purchase orders to issue · ${d.pos_to_issue.length}`} pad={false} className="mb-4 rise rise-2" testId="inbox-pos">
          <Table testId="inbox-po" rows={d.pos_to_issue} rowKey={(r) => r.po_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} cols={[
            { h: 'PO', render: (r) => <span className="num font-bold">{r.number}</span> },
            { h: 'Supplier', render: (r) => r.supplier?.name },
            { h: 'Store', key: 'branch' },
            { h: 'From', render: (r) => <span className="num">{r.pr_number}</span> },
            { h: 'Total incl. VAT', right: true, render: (r) => money(r.total, r.currency) },
          ]} />
        </Card>
      )}
      {d.invoices?.length > 0 && (
        <Card title={`Supplier invoices awaiting Finance · ${d.invoices.length}`} pad={false} className="mb-4 rise rise-3" testId="inbox-invoices">
          <Table testId="inbox-inv" rows={d.invoices} rowKey={(r) => r.inv_id} onRow={(r) => nav(`/invoices/${r.inv_id}`)} cols={[
            { h: 'Invoice', render: (r) => <><span className="num font-bold">{r.supplier_invoice_no}</span> <span className="text-ink/40 text-[11px] num">{r.number}</span></> },
            { h: 'Supplier', key: 'supplier_name' },
            { h: 'PO', render: (r) => <span className="num">{r.po_number}</span> },
            { h: 'Match', render: (r) => <Badge status={r.status}>{r.status === 'matched' ? '3-way matched' : `${r.match?.issues?.length || 0} issue(s)`}</Badge> },
            { h: 'Due', render: (r) => fmtDate(r.due_date) },
            { h: 'Total incl. VAT', right: true, render: (r) => money(r.total, r.currency) },
          ]} />
        </Card>
      )}
      {caps.admin && d.on_behalf?.length > 0 && (
        <Card title={`Waiting on someone else · ${d.on_behalf.length}`} pad={false} className="rise rise-4" testId="inbox-on-behalf" right={<span className="text-[11.5px] text-ink/45">not your step — open a request to approve on behalf</span>}>
          <Table testId="inbox-behalf" rows={d.on_behalf} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} cols={[
            { h: 'Number', render: (r) => <><span className="num font-bold">{r.number}</span><div className="mt-0.5"><span className={`pill !py-0 !px-2 text-[10.5px] ${typeOf(r.request_type || 'purchase').cls}`}>{typeOf(r.request_type || 'purchase').short}</span></div></> },
            { h: 'Store', render: (r) => <>{r.branch}{r.category_name && <div className="text-[11px] text-ink/45">{r.category_name}</div>}</> },
            { h: 'Requested by', render: (r) => r.requested_by?.name },
            { h: 'Stage', render: (r) => <><Badge status={r.status} />{r.is_aging && <span className="pill bg-amber-soft text-amber ml-1.5" data-testid={`behalf-aging-${r.number}`}>⏳ {r.aging_days} d</span>}</> },
            { h: 'Waiting on', render: (r) => <span data-testid={`behalf-waiting-${r.number}`}>{(r.waiting_on || []).map((w) => w.name?.split(' ').slice(0, 2).join(' ')).join(', ') || <span className="text-rust">nobody named</span>}</span> },
            { h: 'Since', render: (r) => fmtDateTime(r.stage_entered_at || r.submitted_at) },
            { h: '', render: (r) => <button className="btn-ghost btn-sm" onClick={(e) => { e.stopPropagation(); nav(`/requisitions/${r.pr_id}`); }} data-testid={`behalf-open-${r.number}`}><UserCheck size={13} /> Approve on behalf</button> },
            { h: 'Total incl. VAT', right: true, render: (r) => prTotal(r) },
          ]} />
        </Card>
      )}
    </>
  );
}
