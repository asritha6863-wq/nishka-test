import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, ArrowUpRight, Boxes, UserPlus } from 'lucide-react';
import { get } from '../api';
import { DhText } from '../components/Money';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Stat, Empty, useAsync, Badge, GradePill } from '../ui';
import { money, amount, fmtDateTime, actionLabel } from '../format';
import { SpendCard } from '../SpendCard';
import { SignaturesBoard } from '../components/SignaturesBoard';
import { AckBoard } from '../components/AckBoard';

function Bars({ data }) {
  const max = Math.max(...data.map((d) => d.value), 1);
  if (!data.length) return <Empty title="No purchase orders yet" hint="Spend appears here once the first PO is issued." />;
  return (
    <div className="flex items-end gap-3 h-40 pt-2" data-testid="spend-bars">
      {data.map((d) => (
        <div key={d.month} className="flex-1 flex flex-col items-center gap-1 group">
          <div className="text-[11px] num text-ink/60 opacity-0 group-hover:opacity-100 transition-opacity">{amount(d.value)}</div>
          <div className="w-full rounded-t-lg bg-brand/85 group-hover:bg-brand-deep transition-colors" style={{ height: `${Math.max(6, (d.value / max) * 120)}px` }} />
          <div className="text-[11px] font-bold text-ink/55">{d.month.slice(5)}/{d.month.slice(2, 4)}</div>
        </div>
      ))}
    </div>
  );
}

export default function Dashboard() {
  const nav = useNavigate();
  const { me, caps } = useAuth();
  const { data, loading } = useAsync(() => get('/api/procurement/dashboard'), []);
  if (loading) return <Spinner />;
  const d = data || {};
  const hour = new Date().getHours();
  const greet = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  return (
    <>
      <PageHeader eyebrow="Overview" title={`${greet}, ${(me?.name || '').split(' ')[0]}`} sub={`${d.open_prs || 0} open requisitions · ${d.inbox_count || 0} item(s) waiting for you`}
        actions={<div className="flex flex-wrap gap-2 justify-end">{(me?.po_categories || []).map((c) => <button key={c.category_id} className="btn-ghost" style={{ borderColor: c.color || undefined }} onClick={() => nav(`/requisitions/new?reorder=${c.category_id}`)} data-testid={`dash-reorder-${c.category_id}`}><Boxes size={16} /> Reorder {c.name.split(' (')[0]}</button>)}<button className="btn-ghost" onClick={() => nav('/requisitions/new?joiner=1')} data-testid="dash-joiner"><UserPlus size={16} /> New joiner kit</button><button className="btn-primary" onClick={() => nav('/requisitions/new')} data-testid="dash-new-pr"><Plus size={16} /> New requisition</button></div>} />
      <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-3 mb-6">
        <Stat label="Awaiting approval" value={d.pending_approval || 0} tone="brand" sub="requisitions in the chain" onClick={() => nav('/approvals')} testId="stat-pending" />
        <Stat label="Aging requisitions" value={d.aging_count || 0} tone={d.aging_count ? 'amber' : 'ink'} sub={`> ${d.aging_limit_days || 2} working days at one stage`} onClick={() => nav('/approvals')} testId="stat-aging" />
        <Stat label="Open POs" value={d.open_pos?.n || 0} tone="sky" sub={money(d.open_pos?.value)} onClick={() => nav('/purchase-orders?status=issued,partially_received')} testId="stat-open-pos" />
        <Stat label="Overdue deliveries" value={d.overdue_deliveries || 0} tone={d.overdue_deliveries ? 'rust' : 'ink'} sub="past expected date" onClick={() => nav('/purchase-orders?status=issued,partially_received')} testId="stat-overdue" />
        <Stat label="Invoices to approve" value={d.invoices_pending?.n || 0} tone={d.invoices_pending?.mismatch ? 'amber' : 'moss'} sub={`${d.invoices_pending?.mismatch || 0} with mismatches`} onClick={() => nav('/invoices?status=matched,mismatch')} testId="stat-invoices" />
        <Stat label="Approved, unpaid" value={money(d.invoices_unpaid?.value)} tone="ink" sub={`${d.invoices_unpaid?.n || 0} invoice(s)`} onClick={() => nav('/invoices?status=approved')} testId="stat-unpaid" />
        <Stat label="Your inbox" value={d.inbox_count || 0} tone="moss" sub="actions waiting" onClick={() => nav('/approvals')} testId="stat-inbox" />
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Spend by month (POs)" className="lg:col-span-2 rise rise-1" testId="card-spend"><Bars data={d.spend_by_month || []} /></Card>
        <Card title="Top suppliers" className="rise rise-2" testId="card-suppliers">
          {!d.top_suppliers?.length ? <Empty title="No supplier spend yet" /> : (
            <ul className="divide-y divide-ink/[0.06]">
              {d.top_suppliers.map((s, i) => (
                <li key={s.name} className="flex items-center gap-3 py-2.5">
                  <span className="w-6 h-6 rounded-lg bg-paper-2 text-[11px] font-extrabold flex items-center justify-center">{i + 1}</span>
                  <span className="flex-1 font-semibold truncate">{s.name}</span>
                  <span className="num text-[12.5px] text-ink/70">{money(s.value)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {(caps.finance || caps.procurement || caps.admin || caps.budget || caps.operations) && <div className="lg:col-span-2"><SpendCard /></div>}
        <Card title="Requisition value by store" className="rise rise-2" testId="card-branches">
          {!d.by_branch?.length ? <Empty title="No requisitions yet" /> : (
            <ul className="space-y-2">
              {d.by_branch.map((b) => { const max = d.by_branch[0].value || 1; return (
                <li key={b.branch}>
                  <div className="flex justify-between text-[12.5px]"><span className="font-bold">{b.branch}</span><span className="num text-ink/60">{money(b.value)} · {b.n}</span></div>
                  <div className="h-1.5 rounded-full bg-paper-2 mt-1"><div className="h-full rounded-full bg-ink" style={{ width: `${(b.value / max) * 100}%` }} /></div>
                </li>); })}
            </ul>
          )}
        </Card>
        <Card title="Supplier scorecard" className="lg:col-span-2 rise rise-2" testId="card-scorecard" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/suppliers')}>All suppliers <ArrowUpRight size={14} /></button>}>
          {!d.supplier_scorecard?.length ? <Empty title="No supplier history yet" hint="On-time delivery and price variance appear once POs are received and invoiced." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]" data-testid="scorecard-table">
                <thead><tr><th className="th">Supplier</th><th className="th text-right">POs</th><th className="th text-right">On-time</th><th className="th text-right">Avg late</th><th className="th text-right">Price var.</th><th className="th text-right">Score</th></tr></thead>
                <tbody>{d.supplier_scorecard.map((s) => (
                  <tr key={s.supplier_id} className="tr-link" onClick={() => nav('/suppliers')} data-testid={`scorecard-row-${s.supplier_id}`}>
                    <td className="td font-semibold">{s.name}<div className="text-[11px] text-ink/45 num">{money(s.spend)}</div></td>
                    <td className="td text-right num">{s.po_count}</td>
                    <td className="td text-right num">{s.on_time_pct == null ? <span className="text-ink/35">—</span> : <span className={s.on_time_pct >= 90 ? 'text-moss font-bold' : s.on_time_pct >= 70 ? 'text-amber font-bold' : 'text-rust font-bold'}>{s.on_time_pct}%</span>}{s.overdue_open ? <div className="text-[10.5px] text-rust">{s.overdue_open} overdue open</div> : null}</td>
                    <td className="td text-right num">{s.late ? `${s.avg_days_late} d` : <span className="text-ink/35">—</span>}</td>
                    <td className="td text-right num">{s.price_variance_pct == null ? <span className="text-ink/35">—</span> : <span className={Math.abs(s.price_variance_pct) <= (d.scorecard_tolerance_pct ?? 2) ? 'text-moss' : 'text-rust'}>{s.price_variance_pct > 0 ? '+' : ''}{s.price_variance_pct}%</span>}</td>
                    <td className="td text-right"><GradePill grade={s.grade} /></td>
                  </tr>))}</tbody>
              </table>
              <div className="text-[11px] text-ink/45 mt-2 px-1">A = {d.scorecard_legend?.A} · B = {d.scorecard_legend?.B} · C = below B. Open POs past their expected date count as late.</div>
            </div>
          )}
        </Card>
        <SignaturesBoard compact testId="dash-signatures" />
        <AckBoard compact testId="dash-ack" />
        {d.aging?.length > 0 && (
          <Card title={`Aging requisitions · ${d.aging_count}`} className="rise rise-3" testId="card-aging" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/approvals')}>Inbox <ArrowUpRight size={14} /></button>}>
            <ul className="divide-y divide-ink/[0.06]">{d.aging.map((a) => (
              <li key={a.pr_id} className="flex items-center gap-3 py-2.5 text-[13px] cursor-pointer" onClick={() => nav(`/requisitions/${a.pr_id}`)} data-testid={`aging-row-${a.number}`}>
                <span className="num font-bold">{a.number}</span><span className="text-ink/60">{a.branch}</span>
                <span className="flex-1 text-ink/55 truncate">{a.stage_label}</span>
                <span className="pill bg-amber-soft text-amber">⏳ {a.aging_days} d</span>
              </li>))}</ul>
          </Card>
        )}
        <Card title={`Deliveries due / overdue · ${(d.deliveries?.overdue || 0) + (d.deliveries?.due_soon || 0)}`} className="rise rise-3" testId="card-deliveries" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/purchase-orders?status=issued,partially_received')}>Open POs <ArrowUpRight size={14} /></button>}>
          {!d.deliveries?.rows?.length ? <Empty title="Nothing due this week" hint={`Open POs expected within ${d.deliveries?.horizon_days || 7} days, or already overdue, appear here.`} /> : (
            <ul className="divide-y divide-ink/[0.06]">{d.deliveries.rows.map((r) => (
              <li key={r.po_id} className="flex items-center gap-3 py-2.5 text-[13px] cursor-pointer" onClick={() => nav(`/purchase-orders/${r.po_id}`)} data-testid={`delivery-row-${r.number}`}>
                <div className="min-w-0 flex-1"><span className="num font-bold">{r.number}</span> <span className="text-ink/60">{r.branch}</span><div className="text-[11.5px] text-ink/50 truncate">{r.supplier} · {r.received_pct}% received{r.reminded ? ' · reminded ✓' : ''}</div></div>
                <span className={`pill ${r.state === 'overdue' ? 'bg-rust-soft text-rust' : 'bg-sky-soft text-sky'}`} data-testid={`delivery-state-${r.number}`}>{r.state === 'overdue' ? `⚠ ${Math.abs(r.days_to_due)} d late` : r.days_to_due === 0 ? '📦 today' : `📦 in ${r.days_to_due} d`}</span>
              </li>))}</ul>
          )}
          <div className="text-[11px] text-ink/45 mt-2">{d.deliveries?.enabled === false ? 'Reminders are switched OFF in Settings.' : `Reminders go out T-${d.deliveries?.lead_days ?? 2} and the day after a missed delivery.`}</div>
        </Card>
        <Card title="Recent activity" className="lg:col-span-2 rise rise-3" testId="card-activity" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/audit')}>All activity <ArrowUpRight size={14} /></button>}>
          {!d.recent?.length ? <Empty title="No activity yet" /> : (
            <ul className="divide-y divide-ink/[0.06]">
              {d.recent.map((a) => (
                <li key={a.audit_id} className="flex items-start gap-3 py-2.5 text-[13px]">
                  <Badge status={a.entity_type} className="mt-0.5 !bg-paper-2 !text-ink/60 uppercase">{a.entity_type.replace(/_/g, ' ')}</Badge>
                  <div className="flex-1 min-w-0"><span className="font-bold">{actionLabel(a.action)}</span> {a.number && <span className="num text-ink/70">{a.number}</span>} <span className="text-ink/55"><DhText text={a.note} /></span></div>
                  <div className="text-[11.5px] text-ink/45 whitespace-nowrap">{a.by?.name?.split(' ')[0]} · {fmtDateTime(a.at)}</div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
