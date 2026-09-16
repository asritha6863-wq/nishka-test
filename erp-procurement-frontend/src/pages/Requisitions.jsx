import React, { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Plus, Search } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Table, Badge, Tabs, Input, useAsync, Empty } from '../ui';
import { money, fmtDate, PRIORITY } from '../format';

const TABS = [
  { value: 'open', label: 'Open', statuses: ['draft', 'pending_procurement', 'pending_finance', 'pending_coo', 'approved'] },
  { value: 'ordered', label: 'Ordered', statuses: ['po_created'] },
  { value: 'closed', label: 'Closed', statuses: ['closed', 'rejected', 'cancelled'] },
  { value: 'all', label: 'All', statuses: null },
];

export default function Requisitions() {
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get('tab') || 'open';
  const mine = sp.get('mine') === '1';
  const [q, setQ] = useState('');
  const { data, loading } = useAsync(() => get(`/api/procurement/requisitions?limit=500${mine ? '&mine=true' : ''}`), [mine]);
  const rows = useMemo(() => {
    const t = TABS.find((x) => x.value === tab);
    let r = data?.requisitions || [];
    if (t?.statuses) r = r.filter((x) => t.statuses.includes(x.status));
    if (q) { const s = q.toLowerCase(); r = r.filter((x) => x.number.toLowerCase().includes(s) || x.branch.toLowerCase().includes(s) || (x.requested_by?.name || '').toLowerCase().includes(s) || x.lines.some((l) => l.description.toLowerCase().includes(s))); }
    return r;
  }, [data, tab, q]);
  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.value, (data?.requisitions || []).filter((x) => !t.statuses || t.statuses.includes(x.status)).length])), [data]);

  return (
    <>
      <PageHeader eyebrow="Purchase requisitions" title="Requisitions" sub="Raise, track and approve purchase requests from every store."
        actions={<button className="btn-primary" onClick={() => nav('/requisitions/new')} data-testid="new-pr-btn"><Plus size={16} /> New requisition</button>} />
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <Tabs tabs={TABS.map((t) => ({ ...t, count: counts[t.value] }))} value={tab} onChange={(v) => setSp({ tab: v, ...(mine ? { mine: '1' } : {}) })} testId="pr-tabs" />
        <label className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/60 mb-4"><input type="checkbox" checked={mine} onChange={(e) => setSp({ tab, ...(e.target.checked ? { mine: '1' } : {}) })} data-testid="pr-mine-toggle" /> Only mine</label>
        <div className="relative mb-4 ml-auto w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="pl-9" placeholder="Search number, store, item…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="pr-search" /></div>
      </div>
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="pr-table" rows={rows} rowKey={(r) => r.pr_id} onRow={(r) => nav(`/requisitions/${r.pr_id}`)} empty={<Empty title="No requisitions in this view" hint="Create one with the button above." />} cols={[
            { h: 'Number', render: (r) => <span className="num font-bold">{r.number}</span> },
            { h: 'Store', key: 'branch' },
            { h: 'Requested by', render: (r) => <><div className="font-semibold">{r.requested_by?.name}</div><div className="text-[11px] text-ink/45">{fmtDate(r.created_at)}</div></> },
            { h: 'Items', render: (r) => <div className="max-w-[320px] truncate text-ink/75">{r.lines.map((l) => l.description).join(', ')}</div> },
            { h: 'Priority', render: (r) => <span className={`capitalize ${PRIORITY[r.priority] || ''}`}>{r.priority}</span> },
            { h: 'Needed by', render: (r) => fmtDate(r.needed_by) },
            { h: 'Status', render: (r) => <><Badge status={r.status} />{r.can_act && <span className="pill bg-brand text-white ml-1.5">your turn</span>}{r.is_aging && <span className="pill bg-amber-soft text-amber ml-1.5" title={`Waiting ${r.aging_days} working days at this stage`} data-testid={`aging-${r.number}`}>⏳ {r.aging_days} d</span>}</> },
            { h: 'Est. total', right: true, render: (r) => money(r.est_total) },
          ]} />
        )}
      </Card>
    </>
  );
}
