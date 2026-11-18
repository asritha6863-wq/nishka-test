import React from 'react';
import { useNavigate } from 'react-router-dom';
import { get } from '../api';
import { Card, Spinner, Stat, Empty, Notice, useAsync } from '../ui';
import { money, fmtDate } from '../format';

/** pt.519 — supplier payment calendar: balances falling due week by week (due = delivery date + credit days) for cash-flow planning. */
const weekLabel = (b, i) => (i === 0 ? 'This week' : i === 1 ? 'Next week' : `Week of ${fmtDate(b.start)}`);

function Bucket({ title, sub, b, tone, nav, testId }) {
  return (
    <Card title={<span>{title} <span className="text-ink/45 font-normal text-[12px]">· {b.count} PO{b.count === 1 ? '' : 's'}</span></span>} pad={false} testId={testId}
      right={<span className={`num font-bold text-[13px] ${tone || ''}`} data-testid={`${testId}-total`}>{money(b.total)}</span>}>
      {sub && <div className="px-4 pt-2 text-[11.5px] text-ink/50">{sub}</div>}
      <ul className="divide-y divide-line">
        {b.items.map((x) => (
          <li key={x.po_id} className="px-4 py-2 flex items-center gap-3 text-[12.5px] hover:bg-paper/60 cursor-pointer" onClick={() => nav(`/purchase-orders/${x.po_id}`)} data-testid={`cal-po-${x.number}`}>
            <div className="w-24 shrink-0 num font-semibold" data-testid={`cal-due-${x.number}`}>{x.due_date ? fmtDate(x.due_date) : '—'}</div>
            <div className="flex-1 min-w-0">
              <div className="truncate"><b>{x.supplier}</b> <span className="text-ink/45">· <span className="num">{x.number}</span> · {x.branch}</span></div>
              <div className="text-[11.5px] text-ink/50">
                {x.delivery_date ? <>{x.delivery_basis === 'expected' ? 'expected delivery' : 'delivered'} {fmtDate(x.delivery_date)} + {x.credit_days} credit day{x.credit_days === 1 ? '' : 's'}</> : 'no delivery date on the PO yet'}
                {x.to_pay > 0 && <span className="text-moss"> · {money(x.to_pay, x.currency)} approved, to pay</span>}
                {x.awaiting_approval > 0 && <span className="text-amber"> · {money(x.awaiting_approval, x.currency)} waiting approval</span>}
              </div>
            </div>
            {x.delivery_basis === 'expected' && <span className="pill bg-amber/10 text-amber !py-0 text-[10.5px]" data-testid={`cal-expected-${x.number}`}>expected</span>}
            <div className="num font-bold w-32 text-right">{money(x.balance_due, x.currency)}</div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function PaymentsCalendar() {
  const nav = useNavigate();
  const { data, loading, error } = useAsync(() => get('/api/procurement/payments/calendar?weeks=12'), []);
  if (loading) return <Spinner />;
  if (error) return <Notice tone="error" testId="cal-error">{error.detail || 'Could not load the calendar'}</Notice>;
  const t = data.totals || {};
  const weeks = data.weeks.map((b, i) => ({ b, i })).filter(({ b }) => b.count);
  return (
    <div className="space-y-4" data-testid="payments-calendar">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 rise">
        <Stat label="Balance due (all)" value={money(t.balance_due)} sub={`${t.pos || 0} PO${t.pos === 1 ? '' : 's'}`} tone="rust" testId="cal-total" />
        <Stat label="Overdue" value={money(t.overdue)} tone="rust" testId="cal-total-overdue" />
        <Stat label="Due in the next 4 weeks" value={money(t.next_4_weeks)} tone="amber" testId="cal-total-4w" />
        <Stat label="No delivery date yet" value={money(data.undated.total)} sub={`${data.undated.count} PO${data.undated.count === 1 ? '' : 's'}`} testId="cal-total-undated" />
      </div>
      <div className="text-[11.5px] text-ink/50">Due date = delivery date + the PO's credit days. Until the goods are received the PO's expected delivery date is used (marked “expected”).</div>
      {!t.pos && <Empty title="Nothing due" hint="Every issued PO is fully paid." />}
      {data.overdue.count > 0 && <Bucket title="Overdue" b={data.overdue} tone="text-rust" nav={nav} testId="cal-overdue" />}
      {weeks.map(({ b, i }) => <Bucket key={b.key} title={weekLabel(b, i)} sub={`${fmtDate(b.start)} – ${fmtDate(b.end)}`} b={b} nav={nav} testId={`cal-week-${i}`} />)}
      {data.later.count > 0 && <Bucket title="Later" b={data.later} nav={nav} testId="cal-later" />}
      {data.undated.count > 0 && <Bucket title="No delivery date yet" sub="Add the expected delivery date on the PO to place it on the calendar." b={data.undated} nav={nav} testId="cal-undated" />}
    </div>
  );
}
