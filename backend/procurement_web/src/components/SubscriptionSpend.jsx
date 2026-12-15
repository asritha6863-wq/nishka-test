import React, { useEffect, useState } from 'react';
import { get } from '../api';
import { Card, Empty, Select, Spinner } from '../ui';
import { money, moneyText } from '../format';

/* pt.646 — what each subscription cost, month by month, with the total for the year. */
const COLORS = ['#0F6E9E', '#C04365', '#0F766E', '#B45309', '#6D28D9', '#475569', '#BE123C', '#15803D'];
const BAR = 150;

export function SubscriptionSpend({ refreshKey = 0 }) {
  const [year, setYear] = useState('');
  const [d, setD] = useState(null);
  useEffect(() => { get(`/api/procurement/subscriptions/spend${year ? `?year=${year}` : ''}`).then(setD).catch(() => setD(null)); }, [year, refreshKey]);
  if (!d) return <Card title="Spend by month" className="rise rise-1 mt-4" testId="sub-spend"><Spinner /></Card>;
  const max = Math.max(...d.month_totals, 1);
  const color = (i) => COLORS[i % COLORS.length];
  return (
    <Card title={`Spend by month · ${d.year}`} className="rise rise-1 mt-4" testId="sub-spend"
      right={<div className="flex items-center gap-3"><span className="text-[12.5px] text-ink/60">Total for the year <b className="text-ink text-[14px]" data-testid="sub-spend-total">{money(d.total)}</b></span>
        <Select className="!w-24 !py-1" value={d.year} onChange={(e) => setYear(e.target.value)} data-testid="sub-spend-year">{d.years.map((y) => <option key={y} value={y}>{y}</option>)}</Select></div>}>
      {!d.rows.length ? <Empty title={`No subscription bill in ${d.year}`} hint="Bills raised from this page show here in the month they were billed." /> : (
        <>
          <div className="flex items-end gap-1.5 sm:gap-3" data-testid="sub-spend-chart">
            {d.months.map((m, i) => (
              <div key={m} className="flex-1 min-w-0 text-center" data-testid={`sub-spend-month-${i + 1}`}>
                <div className="text-[10.5px] font-bold text-ink/60 h-4 truncate num">{d.month_totals[i] ? Math.round(d.month_totals[i]).toLocaleString('en-AE') : ''}</div>
                <div className="flex flex-col justify-end rounded-md overflow-hidden bg-ink/[0.03]" style={{ height: BAR }}>
                  {d.rows.map((r, ri) => r.months[i] > 0 && <div key={r.sub_id} title={`${r.name} · ${m} ${d.year} · ${moneyText(r.months[i])}`} style={{ height: Math.max(2, (r.months[i] / max) * BAR), background: color(ri) }} />)}
                </div>
                <div className="text-[11px] font-semibold text-ink/50 mt-1">{m}</div>
              </div>))}
          </div>
          <ul className="mt-4 divide-y divide-ink/[0.06] text-[13px]">
            {d.rows.map((r, ri) => (
              <li key={r.sub_id} className="flex flex-wrap items-center gap-3 py-2" data-testid={`sub-spend-row-${r.sub_id}`}>
                <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: color(ri) }} />
                <span className="font-bold min-w-[160px] flex-1">{r.name} <span className="num text-[11px] text-ink/40 font-semibold">{r.number}</span>
                  <span className="block text-[11.5px] font-normal text-ink/50">{[r.supplier_name, r.frequency_label, r.ended && 'ended'].filter(Boolean).join(' · ')}</span></span>
                <span className="text-[11.5px] text-ink/50">{r.months.filter((v) => v > 0).length} bill month{r.months.filter((v) => v > 0).length === 1 ? '' : 's'}</span>
                <span className="font-extrabold w-32 text-right num">{money(r.total)}</span>
              </li>))}
          </ul>
        </>)}
      <div className="text-[11.5px] text-ink/45 mt-3">{d.note}</div>
    </Card>
  );
}
