import React, { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Plus, Search, X, Boxes, UserPlus } from 'lucide-react';
import { get } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Tabs, Input, useAsync, Empty } from '../ui';
import { money, fmtDate, PRIORITY, OPEN_STAGES, IN_PROGRESS, typeOf } from '../format';

const prHit = (q) => { const s = q.toLowerCase(); return (x) => [x.number, x.po_number, x.po_supplier, x.selected_supplier_name, x.branch, x.requested_by?.name, x.category_name, ...(x.lines || []).map((l) => l.description)].some((v) => (v || '').toLowerCase().includes(s)); };
const TABS = [
  { value: 'open', label: 'Open', statuses: ['draft', ...OPEN_STAGES] },
  { value: 'ordered', label: 'Approved · PO → payment', statuses: IN_PROGRESS },
  { value: 'closed', label: 'Closed', statuses: ['closed', 'rejected', 'cancelled'] },
  { value: 'all', label: 'All', statuses: null },
];

export default function Requisitions() {
  const nav = useNavigate();
  const { me } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') || 'open';
  const mine = sp.get('mine') === '1';
  // pt.284 — drill-down filters from the spend card
  const filters = { category: sp.get('category') || '', dept: sp.get('dept') || '', month: sp.get('month') || '', type: sp.get('type') || '' };
  const hasFilters = Object.values(filters).some(Boolean);
  const [q, setQ] = useState('');
  const { data, loading } = useAsync(() => get(`/api/procurement/requisitions?limit=500${mine ? '&mine=true' : ''}${filters.category ? `&category_id=${encodeURIComponent(filters.category)}` : ''}${filters.dept ? `&department=${encodeURIComponent(filters.dept)}` : ''}${filters.month ? `&approved_month=${filters.month}` : ''}${filters.type ? `&request_type=${filters.type}` : ''}`), [mine, filters.category, filters.dept, filters.month, filters.type]);
  const keep = (extra) => ({ ...(filters.category ? { category: filters.category } : {}), ...(filters.dept ? { dept: filters.dept } : {}), ...(filters.month ? { month: filters.month } : {}), ...(filters.type ? { type: filters.type } : {}), ...extra });
  const catName = (data?.requisitions || []).find((r) => r.category_id === filters.category)?.category_name || filters.category;
  const rows = useMemo(() => {
    const t = TABS.find((x) => x.value === tab);
    let r = data?.requisitions || [];
    if (t?.statuses) r = r.filter((x) => t.statuses.includes(x.status));
    if (q) r = r.filter(prHit(q));
    return r;
  }, [data, tab, q]);
  const elsewhere = q && tab !== 'all' ? (data?.requisitions || []).filter(prHit(q)).length - rows.length : 0;   // pt.570
  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.value, (data?.requisitions || []).filter((x) => !t.statuses || t.statuses.includes(x.status)).length])), [data]);

  return (
    <>
      <PageHeader eyebrow="Purchase requisitions" title="Requisitions" sub="Raise, track and approve purchase requests from every store."
        actions={<div className="flex flex-wrap gap-2 justify-end">{(me?.po_categories || []).map((c) => <button key={c.category_id} className="btn-ghost" onClick={() => nav(`/requisitions/new?reorder=${c.category_id}`)} data-testid={`reorder-${c.category_id}`}><Boxes size={16} /> Reorder {c.name.split(' (')[0]}</button>)}<button className="btn-ghost" onClick={() => nav('/requisitions/new?joiner=1')} data-testid="joiner-btn"><UserPlus size={16} /> New joiner kit</button><button className="btn-primary" onClick={() => nav('/requisitions/new')} data-testid="new-pr-btn"><Plus size={16} /> New requisition</button></div>} />
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <Tabs tabs={TABS.map((t) => ({ ...t, count: counts[t.value] }))} value={tab} onChange={(v) => setSp(keep({ tab: v, ...(mine ? { mine: '1' } : {}) }))} testId="pr-tabs" />
        <label className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/60 mb-4"><input type="checkbox" checked={mine} onChange={(e) => setSp(keep({ tab, ...(e.target.checked ? { mine: '1' } : {}) }))} data-testid="pr-mine-toggle" /> Only mine</label>
        <div className="relative mb-4 ml-auto w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="!pl-9" placeholder="Search number, PO, supplier, store, item…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="pr-search" /></div>
      </div>
      {elsewhere > 0 && <button className="text-[12.5px] font-bold text-brand mb-3 underline" onClick={() => setSp(keep({ tab: 'all', ...(mine ? { mine: '1' } : {}) }))} data-testid="pr-search-elsewhere">{elsewhere} more in other tabs — show all</button>}
      {hasFilters && (
        <div className="flex flex-wrap items-center gap-2 mb-3" data-testid="pr-filters">
          <span className="text-[12px] font-bold text-ink/50">Filtered:</span>
          {filters.month && <span className="pill bg-ink text-white" data-testid="pr-filter-month">approved {filters.month.slice(5)}/{filters.month.slice(0, 4)}</span>}
          {filters.category && <span className="pill bg-ink text-white" data-testid="pr-filter-category">{catName}</span>}
          {filters.dept && <span className="pill bg-ink text-white" data-testid="pr-filter-dept">{filters.dept === 'UNASSIGNED' ? 'no department' : `for ${filters.dept}`}</span>}
          {filters.type && <span className="pill bg-ink text-white" data-testid="pr-filter-type">{typeOf(filters.type).short}</span>}
          <button className="pill bg-white border border-ink/15 text-ink/70 hover:border-ink/40 inline-flex items-center gap-1" onClick={() => setSp({ tab: 'all' })} data-testid="pr-filters-clear"><X size={11} /> Clear</button>
          <span className="text-[12px] text-ink/45 ml-1">{rows.length} request(s) · {money(rows.reduce((s, r) => s + Number(r.est_total || 0), 0))}</span>
        </div>
      )}
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="pr-table" rows={rows} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} empty={<Empty title="No requisitions in this view" hint="Create one with the button above." />} cols={[
            { h: 'Number', render: (r) => <><span className="num font-bold">{r.number}</span><div className="mt-0.5"><span className={`pill !py-0 !px-2 text-[10.5px] ${typeOf(r.request_type || 'purchase').cls}`} data-testid={`pr-type-${r.number}`}>{typeOf(r.request_type || 'purchase').short}</span></div></> },
            { h: 'Store', render: (r) => <>{r.branch}{r.for_department && <div className="text-[11px] text-ink/45">for {r.for_department}</div>}</> },
            { h: 'Requested by', render: (r) => <><div className="font-semibold">{r.requested_by?.name}</div><div className="text-[11px] text-ink/45">{fmtDate(r.created_at)}</div></> },
            { h: 'Items', render: (r) => <><div className="max-w-[320px] truncate text-ink/75">{r.lines.map((l) => l.description).join(', ')}</div>{r.category_name && <div className="text-[11px] text-ink/45">{r.category_name}{(r.attachments || []).length ? ` · 📎 ${r.attachments.length}` : ''}</div>}</> },
            { h: 'Priority', render: (r) => <span className={`capitalize ${PRIORITY[r.priority] || ''}`}>{r.priority}</span> },
            { h: 'Needed by', render: (r) => fmtDate(r.needed_by) },
            { h: 'Status', render: (r) => <><Badge status={r.status} />{r.budget?.over && <span className="pill bg-rust-soft text-rust ml-1.5" title={r.budget.headline} data-testid={`over-budget-${r.number}`}>⚠ over budget</span>}{r.can_act && (r.acting_on_behalf ? <span className="pill bg-ink/10 text-ink/70 ml-1.5" data-testid={`on-behalf-${r.number}`}>approve on behalf</span> : <span className="pill bg-brand text-white ml-1.5" data-testid={`your-turn-${r.number}`}>your turn</span>)}{r.is_aging && <span className="pill bg-amber-soft text-amber ml-1.5" title={`Waiting ${r.aging_days} working days at this stage`} data-testid={`aging-${r.number}`}>⏳ {r.aging_days} d</span>}</> },
            { h: 'Total incl. VAT', right: true, render: (r) => (r.currency && r.currency !== 'AED' ? money(r.est_total_fc ?? r.est_total, r.currency) : money(r.est_total)) },
          ]} />
        )}
      </Card>
    </>
  );
}
