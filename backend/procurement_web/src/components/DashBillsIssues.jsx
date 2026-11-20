import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowUpRight } from 'lucide-react';
import { Card, Empty, Badge } from '../ui';
import { money, amount, fmtDate } from '../format';

/* pt.560 — Procurement dashboard: spend split POs · bills · HO issues, Bills card, HO → store issues card */
const PARTS = [['po', 'POs', 'bg-brand/85'], ['bill', 'Bills', 'bg-amber'], ['issue', 'HO issues', 'bg-sky']];

export function SpendBars({ data }) {
  const max = Math.max(...data.map((d) => d.value), 1);
  if (!data.length) return <Empty title="No spend yet" hint="POs, approved bills and HO → store issues appear here." />;
  return (
    <>
      <div className="flex items-end gap-3 h-40 pt-2" data-testid="spend-bars">
        {data.map((d) => (
          <div key={d.month} className="flex-1 flex flex-col items-center gap-1 group" data-testid={`spend-bar-${d.month}`}>
            <div className="text-[11px] num text-ink/60 opacity-0 group-hover:opacity-100 transition-opacity">{amount(d.value)}</div>
            <div className="w-full flex flex-col-reverse rounded-t-lg overflow-hidden" style={{ height: `${Math.max(6, (d.value / max) * 120)}px` }}
              title={PARTS.map(([k, l]) => `${l}: ${amount(d[k] || 0)}`).join(' · ')}>
              {PARTS.map(([k, , cls]) => (d[k] > 0 ? <div key={k} className={cls} style={{ height: `${(d[k] / (d.value || 1)) * 100}%` }} data-testid={`spend-seg-${k}-${d.month}`} /> : null))}
            </div>
            <div className="text-[11px] font-bold text-ink/55">{d.month.slice(5)}/{d.month.slice(2, 4)}</div>
          </div>
        ))}
      </div>
      <div className="flex gap-4 mt-3 text-[11.5px] text-ink/60" data-testid="spend-legend">
        {PARTS.map(([k, l, cls]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={`w-2.5 h-2.5 rounded-sm ${cls}`} />{l} <b className="num text-ink/80">{amount(data.reduce((s, d) => s + (d[k] || 0), 0))}</b></span>)}
      </div>
    </>
  );
}

const Mini = ({ label, n, value, tone, testId, onClick }) => (
  <button onClick={onClick} className="text-left rounded-xl bg-paper-2/70 px-3 py-2 hover:bg-paper-2 transition-colors" data-testid={testId}>
    <div className="text-[10.5px] font-bold uppercase tracking-wide text-ink/45">{label}</div>
    <div className={`text-[17px] font-extrabold num ${tone || ''}`}>{n}</div>
    {value != null && <div className="text-[11px] text-ink/55">{money(value)}</div>}
  </button>
);

export function BillsCard({ b }) {
  const nav = useNavigate();
  if (!b) return null;
  return (
    <Card title="Bills" className="rise rise-2" testId="card-bills" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/requisitions?tab=all&type=bill')} data-testid="bills-all">All bills <ArrowUpRight size={14} /></button>}>
      <div className="grid grid-cols-3 gap-2 mb-3">
        <Mini label="Waiting approval" n={b.waiting?.n || 0} value={b.waiting?.value} tone={b.waiting?.n ? 'text-amber' : ''} testId="bills-waiting" onClick={() => nav('/requisitions?tab=open&type=bill')} />
        <Mini label="Approved, unpaid" n={b.unpaid?.n || 0} value={b.unpaid?.value} tone={b.unpaid?.n ? 'text-rust' : ''} testId="bills-unpaid" onClick={() => nav('/purchase-orders?tab=bills')} />
        <Mini label="Paid this month" n={b.paid_month?.n || 0} value={b.paid_month?.value} tone="text-moss" testId="bills-paid" onClick={() => nav('/purchase-orders?tab=bills')} />
      </div>
      {!b.rows?.length ? <Empty title="No bills yet" hint="Bills raised as requests appear here once submitted." /> : (
        <ul className="divide-y divide-ink/[0.06]">{b.rows.map((r) => (
          <li key={r.pr_id} className="flex items-center gap-3 py-2.5 text-[13px] cursor-pointer" onClick={() => nav(r.po_id ? `/purchase-orders/${r.po_id}` : `/requisitions/${r.pr_id}`)} data-testid={`bill-row-${r.number}`}>
            <div className="min-w-0 flex-1"><span className="num font-bold">{r.po_number || r.number}</span> <span className="text-ink/60">{r.branch}</span>
              <div className="text-[11.5px] text-ink/50 truncate">{r.supplier}{r.po_number ? ` · ${r.number}` : ''}{r.inv_number ? ` · ${r.inv_number}` : ''}</div></div>
            <span className="num text-[12.5px]">{money(r.currency !== 'AED' && r.amount_fc != null ? r.amount_fc : r.est_total, r.currency)}</span>
            <Badge status={r.inv_status === 'paid' ? 'paid' : r.status}>{r.inv_status === 'paid' ? 'Paid' : r.stage_label || undefined}</Badge>
          </li>))}</ul>
      )}
    </Card>
  );
}

export function IssuesCard({ i }) {
  const nav = useNavigate();
  if (!i) return null;
  const max = Math.max(...(i.by_store || []).map((s) => s.n), 1);
  return (
    <Card title="HO → store issues" className="rise rise-2" testId="card-issues" right={<button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/requisitions?tab=all&type=issue')} data-testid="issues-all">All issues <ArrowUpRight size={14} /></button>}>
      <div className="grid grid-cols-3 gap-2 mb-3">
        <Mini label="Waiting approval" n={i.waiting?.n || 0} value={i.waiting?.value} tone={i.waiting?.n ? 'text-amber' : ''} testId="issues-waiting" onClick={() => nav('/requisitions?tab=open&type=issue')} />
        <Mini label="Ready to issue" n={i.to_issue?.n || 0} value={i.to_issue?.value} tone={i.to_issue?.n ? 'text-sky' : ''} testId="issues-to-issue" onClick={() => nav('/approvals')} />
        <Mini label="Issued this month" n={i.issued_month?.n || 0} value={i.issued_month?.value} tone="text-moss" testId="issues-issued" onClick={() => nav('/requisitions?tab=all&type=issue')} />
      </div>
      {i.by_store?.length > 0 && <ul className="space-y-1.5 mb-3" data-testid="issues-by-store">{i.by_store.map((s) => (
        <li key={s.branch}><div className="flex justify-between text-[12px]"><span className="font-bold">{s.branch}</span><span className="num text-ink/60">{s.n} · {money(s.value)}</span></div>
          <div className="h-1.5 rounded-full bg-paper-2 mt-1"><div className="h-full rounded-full bg-sky" style={{ width: `${(s.n / max) * 100}%` }} /></div></li>))}</ul>}
      {!i.rows?.length ? <Empty title="No HO issues yet" hint="Store requests filled from HO stock appear here." /> : (
        <ul className="divide-y divide-ink/[0.06]">{i.rows.map((r) => (
          <li key={r.pr_id} className="flex items-center gap-3 py-2.5 text-[13px] cursor-pointer" onClick={() => nav(`/requisitions/${r.pr_id}`)} data-testid={`issue-row-${r.number}`}>
            <div className="min-w-0 flex-1"><span className="num font-bold">{r.number}</span> <span className="text-ink/60">{r.branch}</span>
              <div className="text-[11.5px] text-ink/50">{r.items} item(s){r.issued_at ? ` · issued ${fmtDate(r.issued_at)}` : ''}</div></div>
            <span className="num text-[12.5px]">{money(r.est_total)}</span>
            <Badge status={r.status}>{r.stage_label || undefined}</Badge>
          </li>))}</ul>
      )}
    </Card>
  );
}
