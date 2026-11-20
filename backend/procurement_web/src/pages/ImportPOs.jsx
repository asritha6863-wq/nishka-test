import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, Clock, RefreshCw, FileSignature } from 'lucide-react';
import { get } from '../api';
import { Badge, Card, PageHeader, Spinner, Stat, Table, Empty, Notice, Tabs, useAsync } from '../ui';
import { money, fmtDate } from '../format';

/* pt.556 — Import PO dashboard: every PO to a supplier outside the UAE — dispatch, gold rate, weights, value, acceptance, payments. */
const DISPATCH = { overdue: 'text-rust font-bold', soon: 'text-amber font-bold', later: 'text-ink/70', done: 'text-moss' };
const ACK = { link: 'via e-mail link', email: 'by e-mail reply', signed_copy: 'signed copy' };
const g = (v) => (v == null ? '—' : Number(v).toLocaleString('en-AE', { maximumFractionDigits: 3 }));

function DispatchCell({ r }) {
  if (!r.dispatch_by) return <span className="text-ink/40">—</span>;
  const d = r.dispatch_days;
  const sub = r.dispatch_state === 'done' ? 'received' : d < 0 ? `${-d} day${d === -1 ? '' : 's'} late` : d === 0 ? 'today' : `in ${d} day${d === 1 ? '' : 's'}`;
  return <div className={DISPATCH[r.dispatch_state] || ''} data-testid={`imp-dispatch-${r.number}`}><span className="num">{fmtDate(r.dispatch_by)}</span><div className="text-[11px] font-normal">{sub}</div></div>;
}

function AcceptCell({ r }) {
  if (r.status === 'draft') return <span className="text-ink/40">not sent</span>;
  return (
    <div className="text-[12px]" data-testid={`imp-accept-${r.number}`}>
      {r.accepted ? <span className="text-moss font-semibold inline-flex items-center gap-1"><CheckCircle2 size={12} /> Accepted</span> : <span className="text-amber font-semibold inline-flex items-center gap-1"><Clock size={12} /> Awaiting</span>}
      <div className="text-ink/45">{r.accepted ? ACK[r.ack_source] || '' : ''}{r.signed_copies ? <span className="inline-flex items-center gap-0.5 ml-1"><FileSignature size={11} /> {r.signed_copies}</span> : null}</div>
      {r.resend && <div className="text-rust font-semibold" data-testid={`imp-resend-${r.number}`}><RefreshCw size={11} className="inline -mt-0.5" /> re-send v{r.version}</div>}
    </div>
  );
}

export default function ImportPOs() {
  const nav = useNavigate();
  const [show, setShow] = useState('open');
  const { data, loading, error } = useAsync(() => get(`/api/procurement/import-pos?show=${show}`), [show]);
  const s = data?.summary;
  return (
    <>
      <PageHeader eyebrow="Purchase orders" title="Import POs" sub="Every PO to a supplier outside the UAE — dispatch dates, gold rate, weights, value, supplier acceptance and payments in one place." />
      <Tabs value={show} onChange={setShow} testId="imp-tabs" tabs={[{ value: 'open', label: 'Open' }, { value: 'all', label: 'All' }]} />
      {error && <Notice tone="error" testId="imp-error">{error.detail || 'Could not load the import POs'}</Notice>}
      {loading ? <Spinner /> : data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 my-4 rise">
            <Stat label="Open import POs" value={s.open} sub={Object.entries(s.value).map(([c, v]) => <span key={c} className="mr-2">{money(v, c)}</span>)} tone="brand" testId="imp-stat-open" />
            <Stat label="Open value (AED)" value={money(s.value_aed)} sub="at each PO's own rate" tone="sky" testId="imp-stat-aed" />
            <Stat label="Awaiting acceptance" value={s.awaiting_acceptance} sub={s.resend ? `${s.resend} need${s.resend === 1 ? 's' : ''} a re-send` : 'sent POs not yet accepted'} tone="amber" testId="imp-stat-accept" />
            <Stat label="Dispatch" value={s.dispatch_overdue} sub={`overdue · ${s.dispatch_soon} due within ${data.soon_days} days`} tone="rust" testId="imp-stat-dispatch" />
            <Stat label="Unpaid (AED)" value={money(s.unpaid_aed)} sub="issued POs, balance due" tone="ink" testId="imp-stat-unpaid" />
          </div>
          <Card pad={false} className="rise">
            <Table testId="imp-table" rows={data.rows} rowKey={(r) => r.po_id} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)}
              empty={<Empty title="No import POs" hint="POs to suppliers in India or elsewhere outside the UAE show here." />} cols={[
                { h: 'PO', render: (r) => <><div className="num font-bold" data-testid={`imp-row-${r.number}`}>{r.number}</div><div className="text-[11px] text-ink/45">{r.supplier} · {r.country}</div></> },
                { h: 'Status', render: (r) => <><Badge status={r.status} /><div className="text-[11px] text-ink/45 num mt-0.5">{fmtDate(r.po_date)} · v{r.version}</div></> },
                { h: 'Dispatch by', render: (r) => <DispatchCell r={r} /> },
                { h: 'Pieces', right: true, render: (r) => <span className="num">{r.pieces || '—'}</span> },
                { h: 'Net / pure wt (g)', right: true, render: (r) => <span className="num">{g(r.net)}<div className="text-[11px] text-ink/45">{r.pure != null ? `pure ${g(r.pure)}` : ''}</div></span> },
                { h: 'Gold rate', right: true, render: (r) => (r.gold_rate ? <span className="num">{money(r.gold_rate, r.currency)}<div className="text-[11px] text-ink/45">per ounce</div></span> : <span className="text-ink/40">—</span>) },
                { h: 'Value', right: true, render: (r) => <span className="num font-bold">{money(r.total, r.currency)}<div className="text-[11px] text-ink/45 font-normal">{r.currency !== 'AED' ? money(r.total_aed) : ''}</div></span> },
                { h: 'Supplier', render: (r) => <AcceptCell r={r} /> },
                { h: 'Paid / due', right: true, render: (r) => (r.status === 'draft' ? <span className="text-ink/40">—</span> : <span className="num">{money(r.paid, r.currency)}<div className={`text-[11px] ${r.balance_due > 0 ? 'text-rust' : 'text-moss'}`}>{r.balance_due > 0 ? <>due {money(r.balance_due, r.currency)}</> : 'paid'}</div></span>) },
              ]} />
          </Card>
        </>
      )}
    </>
  );
}
