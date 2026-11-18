import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Stat, Empty, Notice, Tabs, useAsync } from '../ui';
import { PaymentsCalendar } from '../components/PaymentsCalendar';
import { money, moneyText } from '../format';

/** pt.518 — Paid vs unpaid, grouped by supplier: advances paid · other payments · balance due · waiting for approval / payment · invoices waiting. */
const COLS = [
  ['po_value', 'PO value'], ['advances_paid', 'Advances paid'], ['other_paid', 'Other paid'], ['balance_due', 'Balance due'],
  ['awaiting_approval', 'Waiting approval'], ['to_pay', 'Approved · to pay'], ['invoices_waiting_amount', 'Invoices waiting'],
];
const cell = (k, v, n, cur) => (k === 'invoices_waiting_amount' ? <>{money(v, cur)}{n ? <span className="text-ink/45"> · {n}</span> : null}</> : money(v, cur));

function SupplierRow({ g, i, nav }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr className="border-t border-line hover:bg-paper/60 cursor-pointer" onClick={() => setOpen(!open)} data-testid={`board-row-${i}`}>
        <td className="px-3 py-2.5 font-semibold"><span className="inline-flex items-center gap-1.5">{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}<span data-testid={`board-supplier-${i}`}>{g.supplier}</span></span><div className="text-[11px] text-ink/45 pl-5">{g.po_count} PO{g.po_count === 1 ? '' : 's'}</div></td>
        {COLS.map(([k]) => <td key={k} className={`px-3 py-2.5 text-right num ${k === 'balance_due' && g[k] > 0 ? 'font-bold text-rust' : ''}`} data-testid={`board-${k}-${i}`}>{cell(k, g[k], g.invoices_waiting, g.currency)}</td>)}
      </tr>
      {open && g.pos.map((p) => (
        <tr key={p.po_id} className="bg-paper/50 text-[12px] hover:bg-paper cursor-pointer" onClick={() => nav(`/purchase-orders/${p.po_id}`)} data-testid={`board-po-${p.number}`}>
          <td className="pl-9 pr-3 py-1.5"><span className="num font-semibold">{p.number}</span> <span className="text-ink/45">· {p.branch} · {p.status.replace(/_/g, ' ')}</span></td>
          {COLS.map(([k]) => <td key={k} className="px-3 py-1.5 text-right num">{k === 'po_value' ? money(p.total, p.currency) : cell(k, p[k], p.invoices_waiting, p.currency)}</td>)}
        </tr>
      ))}
    </>
  );
}

export default function PaymentsBoard() {
  const nav = useNavigate();
  const view = useLocation().pathname.startsWith('/payments-calendar') ? 'calendar' : 'supplier';
  const pickView = (v) => nav(v === 'calendar' ? '/payments-calendar' : '/payments-board');
  return (
    <>
      <Tabs tabs={[{ value: 'supplier', label: 'By supplier' }, { value: 'calendar', label: 'Payment calendar' }]} value={view} onChange={pickView} testId="board-view" />
      {view === 'calendar' ? <><PageHeader eyebrow="Payables" title="Supplier payment calendar" sub="Balances falling due week by week — delivery date + credit days — for cash-flow planning." /><PaymentsCalendar /></> : <BySupplier />}
    </>
  );
}

function BySupplier() {
  const nav = useNavigate();
  const [show, setShow] = useState('open');
  const { data, loading, error } = useAsync(() => get(`/api/procurement/payments/board?show=${show}`), [show]);
  const t = data?.totals || {};
  return (
    <>
      <PageHeader eyebrow="Payables" title="Paid vs unpaid" sub={`Every issued PO by supplier — the buyer asks, ${data?.approver_names?.join(', ') || 'the Finance head'} approves, ${data?.payer_names?.join(', ') || 'Accounts'} pays.`}
        actions={<div className="flex gap-1" data-testid="board-show">{[['open', 'With money open'], ['all', 'All suppliers']].map(([k, l]) => <button key={k} className={show === k ? 'btn-dark btn-sm' : 'btn-ghost btn-sm'} onClick={() => setShow(k)} data-testid={`board-show-${k}`}>{l}</button>)}</div>} />
      {loading ? <Spinner /> : error ? <Notice tone="error" testId="board-error">{error.detail || 'Could not load the board'}</Notice> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4 rise">
            <Stat label="Advances paid" value={money(t.advances_paid)} testId="board-total-advances" />
            <Stat label="Paid in total" value={money(t.paid)} tone="moss" testId="board-total-paid" />
            <Stat label="Balance due" value={money(t.balance_due)} tone="rust" testId="board-total-balance" />
            <Stat label="Waiting approval / to pay" value={money((t.awaiting_approval || 0) + (t.to_pay || 0))} sub={`${moneyText(t.awaiting_approval)} approval · ${moneyText(t.to_pay)} to pay`} tone="amber" testId="board-total-waiting" />
            <Stat label="Invoices waiting" value={money(t.invoices_waiting_amount)} sub={`${t.invoices_waiting || 0} invoice${t.invoices_waiting === 1 ? '' : 's'}`} testId="board-total-invoices" />
          </div>
          <Card pad={false} className="rise rise-2" testId="board-card">
            {!data.rows.length ? <Empty title="Nothing open" hint="Every issued PO is fully paid and no invoice is waiting." /> : (
              <div className="overflow-x-auto">
                <table className="w-full text-[12.5px]" data-testid="board-table">
                  <thead><tr className="text-[11px] uppercase tracking-wider text-ink/45"><th className="px-3 py-2 text-left">Supplier</th>{COLS.map(([k, l]) => <th key={k} className="px-3 py-2 text-right">{l}</th>)}</tr></thead>
                  <tbody>{data.rows.map((g, i) => <SupplierRow key={g.supplier + i} g={g} i={i} nav={nav} />)}</tbody>
                  <tfoot><tr className="border-t-2 border-ink/20 font-bold" data-testid="board-totals"><td className="px-3 py-2.5">{t.suppliers} supplier{t.suppliers === 1 ? '' : 's'} · {t.po_count} PO{t.po_count === 1 ? '' : 's'}</td>{COLS.map(([k]) => <td key={k} className="px-3 py-2.5 text-right num">{cell(k, t[k], t.invoices_waiting)}</td>)}</tr></tfoot>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </>
  );
}
