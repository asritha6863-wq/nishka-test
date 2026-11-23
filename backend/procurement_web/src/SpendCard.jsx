import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, ChevronDown, ArrowUpRight, FileSpreadsheet } from 'lucide-react';
import { get, openPdf } from './api';
import { Card, Spinner, Empty, useAsync } from './ui';
import { money, amount } from './format';
import { OverheadsBox } from './OverheadsBox';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (m) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const shift = (m, d) => { const y = Number(m.slice(0, 4)); const mo = Number(m.slice(5, 7)) - 1 + d; const dt = new Date(y, mo, 1); return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`; };
const thisMonth = () => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`; };

/* pt.284 — approved spend this month by category × department, drill-down to the requests */
export function SpendCard() {
  const nav = useNavigate();
  const [month, setMonth] = useState(thisMonth());
  const [open, setOpen] = useState(null);
  const { data, loading } = useAsync(() => get(`/api/procurement/spend?month=${month}`), [month]);
  const d = data || {};
  const max = Math.max(...(d.by_category || []).map((c) => Math.max(c.value, c.budget || 0)), 1);
  const delta = d.prev_total ? ((d.total - d.prev_total) / d.prev_total) * 100 : null;
  const go = (c, dept) => nav(`/requisitions?tab=all&month=${month}&category=${c.category_id}${dept ? `&dept=${encodeURIComponent(dept)}` : ''}`);
  return (
    <Card title={d.scope?.limited ? 'Approved spend · your categories' : 'Approved spend by category'} className="rise rise-1" testId="card-spend-category" right={
      <div className="flex items-center gap-1">
        <button className="btn-ghost btn-sm !px-2" onClick={() => setMonth(shift(month, -1))} aria-label="Previous month" data-testid="spend-prev"><ChevronLeft size={14} /></button>
        <span className="text-[12.5px] font-extrabold num min-w-[80px] text-center" data-testid="spend-month">{monthLabel(month)}</span>
        <button className="btn-ghost btn-sm !px-2" onClick={() => setMonth(shift(month, 1))} disabled={month >= thisMonth()} aria-label="Next month" data-testid="spend-next"><ChevronRight size={14} /></button>
        {/* pt.583 — HO budget review: Excel with branch × category for approved spend AND POs issued (AED incl. VAT) + both lists */}
        <button className="btn-ghost btn-sm ml-1" onClick={() => openPdf(`/api/procurement/spend/branch-sheet/${month}.xlsx`)} title={`Download ${monthLabel(month)}: branch × category — approved spend and POs issued (AED incl. VAT)`} data-testid="spend-branch-sheet-download"><FileSpreadsheet size={14} /> Branch sheet</button>
      </div>}>
      {loading ? <Spinner /> : (
        <>
          <div className="flex flex-wrap items-end gap-x-6 gap-y-1 mb-4">
            <div><div className="label !mb-0">Approved this month</div><div className="num text-2xl font-extrabold" data-testid="spend-total">{money(d.total)}</div></div>
            <div className="text-[12px] text-ink/55 pb-1" data-testid="spend-compare">{d.count || 0} request(s){delta != null ? <> · <span className={delta > 0 ? 'text-rust font-bold' : 'text-moss font-bold'}>{delta > 0 ? '▲' : '▼'} {Math.abs(delta).toFixed(0)}%</span> vs {monthLabel(d.prev_month || shift(month, -1))} ({money(d.prev_total)})</> : d.prev_total === 0 ? <> · nothing approved in {monthLabel(d.prev_month || shift(month, -1))}</> : null}</div>
            {d.in_approval?.n > 0 && <div className="text-[12px] text-amber pb-1" data-testid="spend-in-approval">{money(d.in_approval.value)} in {d.in_approval.n} request(s) still in the approval chain</div>}
            {d.total_budget > 0 && <div className={`text-[12px] pb-1 ${d.over_count ? 'text-rust font-bold' : 'text-ink/55'}`} data-testid="spend-budget-total">{money(d.total)} of {money(d.total_budget)} budget ({d.budget_pct}%){d.over_count ? ` · ${d.over_count} categor${d.over_count > 1 ? 'ies' : 'y'} over` : ''}</div>}
          </div>
          {!(d.by_category || []).length ? <Empty title={`Nothing approved in ${monthLabel(month)}`} hint="Purchase and bill requests appear here once Finance gives the final approval." /> : (
            <ul className="space-y-1.5" data-testid="spend-categories">
              {d.by_category.map((c) => (
                <li key={c.category_id} className="rounded-xl hover:bg-paper/70 transition-colors" data-testid={`spend-cat-${c.category_id}`}>
                  <div className="flex items-center gap-3 px-2 py-1.5 cursor-pointer" onClick={() => setOpen(open === c.category_id ? null : c.category_id)}>
                    <ChevronDown size={14} className={`text-ink/40 transition-transform ${open === c.category_id ? '' : '-rotate-90'}`} />
                    <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: c.color }} />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-3 text-[13px]"><span className="font-bold truncate">{c.name}{c.over && <span className="pill bg-rust-soft text-rust ml-2 !py-0" data-testid={`spend-cat-over-${c.category_id}`}>over budget</span>}</span><span className="num font-extrabold" data-testid={`spend-cat-value-${c.category_id}`}>{money(c.value)}{c.budget ? <span className="text-ink/40 font-semibold text-[11px]"> / {amount(c.budget)}</span> : null}</span></div>
                      <div className="relative h-1.5 rounded-full bg-ink/[0.06] mt-1 overflow-hidden">
                        {c.budget ? <div className="absolute inset-y-0 left-0 rounded-full bg-ink/[0.08]" style={{ width: `${Math.max(3, (c.budget / max) * 100)}%` }} /> : null}
                        <div className="absolute inset-y-0 left-0 h-full rounded-full" style={{ width: `${Math.max(3, (c.value / max) * 100)}%`, backgroundColor: c.over ? '#B42318' : c.color }} />
                      </div>
                      <div className="text-[11px] text-ink/45 mt-0.5">{c.n} request(s){c.bills ? <> · bills {money(c.bills)}</> : null} · {c.departments.length} department(s){c.budget ? <span className={c.over ? 'text-rust font-bold' : ''} data-testid={`spend-cat-budget-${c.category_id}`}> · {c.over ? <>over by {money(c.value - c.budget)}</> : <>{money(c.remaining)} left ({c.pct}%)</>}</span> : null}</div>
                    </div>
                    <button className="btn-ghost btn-sm !px-2" onClick={(e) => { e.stopPropagation(); go(c); }} title="Open these requests" data-testid={`spend-cat-open-${c.category_id}`}><ArrowUpRight size={14} /></button>
                  </div>
                  {open === c.category_id && (
                    <>
                    {(c.branches || []).length > 0 && <div className="ml-9 mr-2 mb-1.5 flex flex-wrap gap-1.5" data-testid={`spend-stores-${c.category_id}`}><span className="text-[11px] font-bold text-ink/45 self-center">By store</span>
                      {c.branches.map((b) => <span key={b.branch} className="pill bg-paper-2 text-ink/75 !py-0.5" data-testid={`spend-store-${c.category_id}-${b.branch.replace(/[^A-Z0-9]+/gi, '-')}`}>{b.branch} <span className="num font-extrabold ml-1">{amount(b.value)}</span> <span className="text-ink/40">· {b.n}</span></span>)}</div>}
                    <ul className="ml-9 mr-2 mb-2 divide-y divide-ink/[0.05] rounded-lg bg-white border border-ink/[0.06]" data-testid={`spend-depts-${c.category_id}`}>
                      {c.departments.map((dp) => (
                        <li key={dp.department} className="flex items-center justify-between gap-3 px-3 py-1.5 text-[12.5px] hover:bg-brand-soft/40 cursor-pointer" onClick={() => go(c, dp.department)} data-testid={`spend-dept-${c.category_id}-${dp.department.replace(/[^A-Z0-9]+/gi, '-')}`}>
                          <span className="font-semibold">{dp.department === 'UNASSIGNED' ? 'No department' : dp.department}</span>
                          <span className="text-ink/45">{dp.n} req</span>
                          <span className="num font-bold">{money(dp.value)}</span>
                        </li>
                      ))}
                    </ul>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          {(d.by_branch || []).length > 0 && (
            <div className="mt-4 pt-3 border-t border-ink/[0.06]">
              <div className="label">By store (cost center)</div>
              <div className="flex flex-wrap gap-1.5" data-testid="spend-stores">
                {d.by_branch.map((b) => <span key={b.branch} className="pill bg-paper-2 text-ink/75 !py-1" data-testid={`spend-store-pill-${b.branch.replace(/[^A-Z0-9]+/gi, '-')}`}>{b.branch} <span className="num font-extrabold ml-1">{amount(b.value)}</span></span>)}
              </div>
            </div>
          )}
          {(d.by_department || []).length > 0 && (
            <div className="mt-4 pt-3 border-t border-ink/[0.06]">
              <div className="label">By department</div>
              <div className="flex flex-wrap gap-1.5" data-testid="spend-departments">
                {d.by_department.map((dp) => <button key={dp.department} className="pill bg-paper-2 text-ink/75 hover:bg-brand-soft hover:text-brand-deep !py-1" onClick={() => nav(`/requisitions?tab=all&month=${month}&dept=${encodeURIComponent(dp.department)}`)} data-testid={`spend-dept-pill-${dp.department.replace(/[^A-Z0-9]+/gi, '-')}`}>{dp.department === 'UNASSIGNED' ? 'No department' : dp.department} <span className="num font-extrabold ml-1">{amount(dp.value)}</span></button>)}
              </div>
            </div>
          )}
          {d.scope?.limited && <div className="text-[11.5px] text-ink/55 italic mt-3" data-testid="spend-scope">Showing only the categories you look after ({(d.scope.category_names || []).join(', ')}) — company-wide figures are for Finance, the Chairman and the MD.</div>}
          <div className="text-[11px] text-ink/40 mt-3">{d.basis}</div>
          <OverheadsBox month={month} procurementTotal={d.total} />
        </>
      )}
    </Card>
  );
}
