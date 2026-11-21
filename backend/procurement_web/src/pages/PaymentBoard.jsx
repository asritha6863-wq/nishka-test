import React from 'react';
import { useNavigate } from 'react-router-dom';
import { get } from '../api';
import { Card, PageHeader, Spinner, Stat, Table, Empty, Notice, Badge, useAsync } from '../ui';
import { money, fmtDate, fmtDateTime } from '../format';
import { WaitPill } from '../components/WaitPill';

/** pt.567 — Accounts' payment board: every payment asked (waiting for the Finance head) or approved (waiting for Accounts to pay), oldest first,
 *  plus the issued POs where nobody has asked yet. */
const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };
const due = (r) => (r.payment_due_date ? <span className={r.due_in_days != null && r.due_in_days < 0 ? 'text-rust font-semibold' : ''}>{fmtDate(r.payment_due_date)}</span> : <span className="text-ink/35">—</span>);

function ReqTable({ rows, nav, d, testId, step }) {
  return (
    <Table testId={testId} rows={rows} rowKey={(r) => r.req_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} empty={<Empty title="Nothing here" hint={step === 'pay' ? 'No approved payment is waiting.' : 'No payment is waiting for approval.'} />} cols={[
      { h: 'Request', render: (r) => <><div className="num font-bold">{r.number}</div><div className="text-[11px] text-ink/45">asked {fmtDateTime(r.requested_at)}</div></> },
      { h: 'Supplier · PO', render: (r) => <><div className="font-semibold">{r.supplier_name}</div><div className="num text-[11px] text-ink/50">{r.po_number} · {r.branch}</div></> },
      { h: 'Type', render: (r) => <Badge status={step === 'pay' ? 'approved' : 'pending_finance'}>{KIND[r.kind]}{r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''}</Badge> },
      { h: 'Asked by', render: (r) => <>{r.requested_by?.name}{step === 'pay' && r.approved_by && <div className="text-[11px] text-moss">approved by {r.approved_by.name}</div>}</> },
      { h: step === 'pay' ? 'Waiting since approval' : 'Waiting for approval', render: (r) => <><WaitPill wd={r.waiting_wd} amber={d.amber_wd} red={d.red_wd} testId={`pb-wait-${r.number}`} />{r.asked_wd !== r.waiting_wd && <div className="text-[11px] text-ink/45 mt-0.5">{r.asked_wd} wd since asked</div>}</> },
      { h: 'Due', render: due },
      { h: 'Amount', right: true, render: (r) => <b className="num">{money(r.amount, r.currency)}</b> },
    ]} />
  );
}

export default function PaymentBoard() {
  const nav = useNavigate();
  const { data: d, loading, error } = useAsync(() => get('/api/procurement/payments/waiting'), []);
  if (loading) return <Spinner />;
  if (error) return <Notice tone="error" testId="pb-error">{error.detail || 'Could not load the payment board'}</Notice>;
  const t = d.totals;
  const approver = d.approver_names?.join(', ') || 'the Finance head';
  const payer = d.payer_names?.join(', ') || 'Accounts';
  return (
    <>
      <PageHeader eyebrow="Payables" title="Payment board" sub={`Every payment asked for — waiting for ${approver}'s approval or approved for ${payer} to pay — oldest first. Working days count Monday to Saturday; amber from ${d.amber_wd}, red from ${d.red_wd}.`} />
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4 rise" data-testid="pb-stats">
        <Stat label={`Approved · ${payer} to pay`} value={money(t.to_pay.aed)} sub={`${t.to_pay.count} payment${t.to_pay.count === 1 ? '' : 's'}`} tone="moss" testId="pb-stat-to-pay" />
        <Stat label={`Waiting for ${approver}`} value={money(t.to_approve.aed)} sub={`${t.to_approve.count} payment${t.to_approve.count === 1 ? '' : 's'}`} tone="amber" testId="pb-stat-to-approve" />
        <Stat label="Longest wait" value={`${t.oldest_wd} wd`} sub="working days at the current step" tone={t.oldest_wd >= d.red_wd ? 'rust' : t.oldest_wd >= d.amber_wd ? 'amber' : 'ink'} testId="pb-stat-oldest" />
        <Stat label="Issued · nobody asked yet" value={money(t.unasked.aed)} sub={`${t.unasked.count} PO${t.unasked.count === 1 ? '' : 's'}`} testId="pb-stat-unasked" />
      </div>
      <div className="space-y-4">
        <Card pad={false} title={`Approved — ${payer} to pay · ${t.to_pay.count}`} className="rise" testId="pb-to-pay"><ReqTable rows={d.to_pay} nav={nav} d={d} step="pay" testId="pb-to-pay-table" /></Card>
        <Card pad={false} title={`Waiting for ${approver}'s approval · ${t.to_approve.count}`} className="rise rise-2" testId="pb-to-approve"><ReqTable rows={d.to_approve} nav={nav} d={d} step="approve" testId="pb-to-approve-table" /></Card>
        {d.proof_pending?.length > 0 && <Card pad={false} title={`Paid — reference + slip still to add · ${d.proof_pending.length}`} className="rise rise-2" testId="pb-proof">
          <Table testId="pb-proof-table" rows={d.proof_pending} rowKey={(r) => r.req_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} cols={[
            { h: 'Request', render: (r) => <span className="num font-bold">{r.number}</span> },
            { h: 'Supplier · PO', render: (r) => <><div className="font-semibold">{r.supplier_name}</div><div className="num text-[11px] text-ink/50">{r.po_number}</div></> },
            { h: 'Paid', render: (r) => <>{fmtDateTime(r.paid_at)} · {r.paid_by?.name}</> },
            { h: 'Since', render: (r) => <WaitPill wd={r.waiting_wd} amber={d.amber_wd} red={d.red_wd} testId={`pb-proof-wait-${r.number}`} /> },
            { h: 'Amount', right: true, render: (r) => <b className="num">{money(r.amount, r.currency)}</b> },
          ]} />
        </Card>}
        <Card pad={false} title={`Issued — nobody has asked for payment yet · ${t.unasked.count}`} className="rise rise-3" testId="pb-unasked">
          <Table testId="pb-unasked-table" rows={d.unasked} rowKey={(r) => r.po_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)} empty={<Empty title="Nothing waiting" hint="Every issued PO has a payment request." />} cols={[
            { h: 'PO', render: (r) => <><div className="num font-bold">{r.number}{r.is_bill && <span className="pill !py-0 !px-1.5 text-[10px] ml-1.5 bg-paper-2">bill</span>}</div><div className="text-[11px] text-ink/45">{r.branch} · {r.status.replace(/_/g, ' ')}</div></> },
            { h: 'Supplier', render: (r) => <span className="font-semibold">{r.supplier}</span> },
            { h: 'Requester', render: (r) => r.requested_by?.name || '—' },
            { h: 'Issued', render: (r) => <><WaitPill wd={r.issued_wd} amber={d.amber_wd} red={d.red_wd} testId={`pb-issued-${r.number}`} /><div className="text-[11px] text-ink/45 mt-0.5">{fmtDate(r.issued_at)}</div></> },
            { h: 'Terms', render: (r) => <span className="text-[12px] text-ink/60">{r.payment_terms || '—'}</span> },
            { h: 'Due', render: due },
            { h: 'Total', right: true, render: (r) => <b className="num">{money(r.total, r.currency)}</b> },
          ]} />
        </Card>
      </div>
    </>
  );
}
