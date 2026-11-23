import React, { useState } from 'react';
import { Search } from 'lucide-react';
import { get } from '../api';
import { DhText } from '../components/Money';
import { Card, PageHeader, Spinner, Table, Input, Select, useAsync, Empty } from '../ui';
import { fmtDateTime, actionLabel } from '../format';

const TYPES = ['', 'requisition', 'quotation', 'purchase_order', 'grn', 'invoice', 'supplier', 'item', 'movement', 'settings'];

export default function Audit() {
  const [type, setType] = useState('');
  const [q, setQ] = useState('');
  const [applied, setApplied] = useState('');
  const { data, loading } = useAsync(() => get(`/api/procurement/audit?limit=500${type ? `&entity_type=${type}` : ''}${applied ? `&q=${encodeURIComponent(applied)}` : ''}`), [type, applied]);
  return (
    <>
      <PageHeader eyebrow="Compliance" title="Audit trail" sub="Every create, approve, reject, receive, match and payment — who, when, what." />
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <Select className="!w-52" value={type} onChange={(e) => setType(e.target.value)} data-testid="audit-type">{TYPES.map((t) => <option key={t} value={t}>{t ? t.replace(/_/g, ' ') : 'All types'}</option>)}</Select>
        <form className="relative w-80" onSubmit={(e) => { e.preventDefault(); setApplied(q); }}><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="!pl-9" placeholder="Search number, note, person… (Enter)" value={q} onChange={(e) => setQ(e.target.value)} data-testid="audit-search" /></form>
      </div>
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="audit-table" rows={data?.audit || []} rowKey={(a) => a.audit_id} empty={<Empty title="No audit entries" />} cols={[
            { h: 'When', render: (a) => <span className="whitespace-nowrap">{fmtDateTime(a.at)}</span> },
            { h: 'Who', render: (a) => <><div className="font-semibold">{a.by?.name}</div><div className="text-[11px] text-ink/45 num">{a.by?.employee_id}</div></> },
            { h: 'Action', render: (a) => <span className="font-bold">{actionLabel(a.action)}</span> },
            { h: 'Type', render: (a) => <span className="pill bg-paper-2 text-ink/60 uppercase">{a.entity_type.replace(/_/g, ' ')}</span> },
            { h: 'Number', render: (a) => <span className="num">{a.number || '—'}</span> },
            { h: 'Store', render: (a) => a.branch || '—' },
            { h: 'Detail', render: (a) => <span className="text-ink/70"><DhText text={a.note} /></span> },
          ]} />
        )}
      </Card>
    </>
  );
}
