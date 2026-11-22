import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CalendarClock, ChevronLeft, ChevronRight, Download } from 'lucide-react';
import { get, openPdf } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Stat, Table, Empty, Notice, useAsync } from '../ui';

/* pt.550 — Back-Date Report: every PO date change in a month — who, which PO, real date → PO date, how many days back, why.
   SuperAdmin, 007, Finance and the people allowed to back-date. */
const ym = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
const shift = (m, n) => { const [y, mo] = m.split('-').map(Number); return ym(new Date(y, mo - 1 + n, 1)); };
const STAGE = { draft: 'Draft', create: 'On Create PO', after_issue: 'After issue · PDF re-sent' };

export default function BackDatedReport() {
  const nav = useNavigate();
  const now = new Date(Date.now() + 4 * 3600e3).toISOString().slice(0, 7);
  const [month, setMonth] = useState(now);
  const { data, loading, error } = useAsync(() => get(`/api/procurement/reports/back-dated?month=${month}`), [month]);
  const s = data?.summary;
  const canDl = useAuth()?.me?.can_download !== false;   // pt.576
  return (
    <>
      <PageHeader eyebrow="Reports" title="Back-dated POs" sub="Every PO date change in the month — who changed it, how many days back from the real date, and why."
        actions={canDl ? <button className="btn-ghost" onClick={() => openPdf(`/api/procurement/reports/back-dated/${month}.xlsx`)} disabled={!data?.rows?.length} data-testid="backdated-excel"><Download size={14} /> Excel</button> : null} />
      <div className="flex items-center gap-2 mb-4" data-testid="backdated-month-nav">
        <button className="btn-ghost !px-2" onClick={() => setMonth(shift(month, -1))} data-testid="backdated-prev" aria-label="Previous month"><ChevronLeft size={16} /></button>
        <span className="text-[15px] font-extrabold min-w-[150px] text-center" data-testid="backdated-month">{data?.month_label || month}</span>
        <button className="btn-ghost !px-2" onClick={() => setMonth(shift(month, 1))} disabled={month >= now} data-testid="backdated-next" aria-label="Next month"><ChevronRight size={16} /></button>
      </div>
      {error && <Notice tone="error" testId="backdated-error">{error.detail || 'Could not load the report'}</Notice>}
      {loading ? <Spinner /> : data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4 rise">
            <Stat label="PO date changes" value={s.changes} sub={`${s.pos} PO${s.pos === 1 ? '' : 's'}${s.resets ? ` · ${s.resets} back to the real date` : ''}`} tone="brand" testId="backdated-stat-changes" />
            <Stat label="Most days back" value={s.max_days ?? '—'} sub={s.avg_days != null ? `average ${s.avg_days} days` : 'no back dates'} tone="amber" testId="backdated-stat-max" />
            <Stat label="After the PO was issued" value={s.after_issue} sub="new PDF version re-sent to the supplier" tone="rust" testId="backdated-stat-after-issue" />
            <Stat label="Changed by" value={s.by_person.length} sub={s.by_person.map((p) => `${p.name.split(' ')[0]} ${p.count}`).join(' · ') || '—'} tone="sky" testId="backdated-stat-people" />
          </div>
          <Card pad={false} className="rise">
            <Table testId="backdated-table" rows={data.rows} rowKey={(r) => `${r.po_id}-${r.at}`} onRow={(r) => nav(`/purchase-orders/${r.po_id}`)}
              empty={<Empty title={`No back-dated POs in ${data.month_label}`} hint="PO dates changed on Create PO, a draft or an issued PO show here." />} cols={[
                { h: 'Changed on', render: (r) => <span className="whitespace-nowrap num">{r.at_display}</span> },
                { h: 'PO', render: (r) => <><div className="num font-bold">{r.number}</div><div className="text-[11px] text-ink/45">{r.supplier || '—'} · {r.branch || '—'}</div></> },
                { h: 'Real date', render: (r) => <span className="num">{r.created || '—'}</span> },
                { h: 'PO date', render: (r) => (r.kind === 'reset' ? <span className="text-ink/50">back to the real date</span> : <span className="num font-bold text-amber"><CalendarClock size={12} className="inline -mt-0.5" /> {r.po_date}</span>) },
                { h: 'Days back', right: true, render: (r) => (r.days_back != null ? <b data-testid={`backdated-days-${r.number}`}>{r.days_back}</b> : '—') },
                { h: 'Changed by', render: (r) => <><div className="font-semibold">{r.by?.name || '—'}</div><div className="text-[11px] text-ink/45 num">{r.by?.employee_id}</div></> },
                { h: 'Why', render: (r) => <span className="text-ink/75">{r.reason || '—'}</span> },
                { h: 'When', render: (r) => <span className={`pill ${r.stage === 'after_issue' ? 'bg-rust/10 text-rust' : 'bg-paper-2 text-ink/60'}`}>{STAGE[r.stage] || r.stage}{r.version ? ` · v${r.version}` : ''}</span> },
              ]} />
          </Card>
        </>
      )}
    </>
  );
}
