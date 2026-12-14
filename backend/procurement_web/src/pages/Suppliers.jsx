import React, { useState } from 'react';
import { Plus, Pencil, Search, Upload, GitMerge } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { get } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Input, useToast, useAsync, Empty, GradePill } from '../ui';
import { money } from '../format';
import { SupplierModal, toForm } from '../components/SupplierModal';
import { SupplierImportModal } from '../components/SupplierImportModal';
import { SupplierCountryCleanup } from '../components/SupplierCountryCleanup.jsx';
import { SupplierContactCheck } from '../components/SupplierContactCheck.jsx';
import { SupplierDuplicates, MergeModal } from '../components/SupplierDuplicates.jsx';
import { useAcceptance, AcceptBadge } from '../components/Acceptance';

export default function Suppliers() {
  const toast = useToast();
  const nav = useNavigate();
  const { caps } = useAuth();
  const [showInactive, setShowInactive] = useState(false);
  const [q, setQ] = useState('');
  const { data, loading, reload } = useAsync(() => get(`/api/procurement/suppliers?include_inactive=${showInactive}`), [showInactive]);
  const [edit, setEdit] = useState(null);
  const [importing, setImporting] = useState(false);
  const [merge, setMerge] = useState(null);   // pt.643 — merge this card into another supplier
  const byId = Object.fromEntries((data?.suppliers || []).map((s) => [s.supplier_id, s]));
  const acc = useAcceptance();   // pt.583
  const rows = (data?.suppliers || []).filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()) || (s.categories || []).join(' ').toLowerCase().includes(q.toLowerCase()) || (s.code || '').toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <PageHeader eyebrow="Master data" title="Suppliers" sub="Vendors you buy from — spend, on-time delivery and price variance roll up automatically. Click a supplier for its purchase-order history."
        actions={caps.supplier_editor && <div className="flex gap-2">{caps.procurement && <button className="btn-ghost" onClick={() => setImporting(true)} data-testid="import-suppliers-btn"><Upload size={16} /> Import Excel / CSV</button>}<button className="btn-primary" onClick={() => setEdit(toForm(null))} data-testid="new-supplier-btn"><Plus size={16} /> Add supplier</button></div>} />
      <div className="flex items-center gap-3 mb-4">
        <div className="relative w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="!pl-9" placeholder="Search suppliers…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="supplier-search" /></div>
        <label className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/60"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} data-testid="supplier-show-inactive" /> Show inactive</label>
      </div>
      {!loading && <SupplierDuplicates suppliers={data?.suppliers || []} onEdit={(id) => byId[id] && setEdit(toForm(byId[id]))} onChanged={reload} />}
      <SupplierContactCheck onSaved={reload} />
      {caps.supplier_editor && !loading && <SupplierCountryCleanup suppliers={(data?.suppliers || []).filter((s) => s.is_active !== false)} onSaved={reload} />}
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="supplier-table" rows={rows} rowKey={(s) => s.supplier_id} onRow={(s) => nav(`/suppliers/${s.supplier_id}`)} empty={<Empty title="No suppliers yet" hint="Add your first vendor to start recording quotations and purchase orders." />} cols={[
            { h: 'Supplier', render: (s) => <><div className="font-bold" data-testid={`supplier-row-name-${s.supplier_id}`}>{s.name} {s.is_active === false && <span className="pill bg-ink/5 text-ink/50 ml-1" data-testid={`supplier-inactive-${s.supplier_id}`}>{s.merged_into ? `merged into ${byId[s.merged_into]?.name || 'another supplier'}` : 'inactive'}</span>}</div><div className="text-[11px] text-ink/45 num">{s.code}{s.country && <span className="ml-1.5" data-testid={`supplier-row-country-${s.supplier_id}`}>· {s.country} · {s.country === 'UAE' ? 'AED' : 'USD'}</span>}</div></> },
            { h: 'Contact', render: (s) => <><div>{s.contact_person || '—'}</div><div className="text-[11.5px] text-ink/50">{[s.phone, s.whatsapp && s.whatsapp !== s.phone ? `WA ${s.whatsapp}` : '', s.email].filter(Boolean).join(' · ')}</div></> },
            { h: 'Categories', render: (s) => <div className="flex flex-wrap gap-1">{(s.categories || []).map((c) => <span key={c} className="pill bg-paper-2 text-ink/60">{c}</span>)}</div> },
            { h: 'Terms', render: (s) => <>{s.payment_terms || '—'}<div className="text-[11.5px] text-ink/50">{s.lead_time_days ?? '—'} day lead</div></> },
            { h: 'Rating', render: (s) => <span className="text-amber">{'★'.repeat(s.rating || 0)}<span className="text-ink/15">{'★'.repeat(5 - (s.rating || 0))}</span></span> },
            { h: 'On-time', right: true, render: (s) => { const c = s.scorecard || {}; return c.on_time_pct == null ? <span className="text-ink/35">—</span> : <span className={c.on_time_pct >= 90 ? 'text-moss font-bold' : c.on_time_pct >= 70 ? 'text-amber font-bold' : 'text-rust font-bold'} data-testid={`sup-ontime-${s.supplier_id}`}>{c.on_time_pct}%{c.avg_days_late ? <div className="text-[10.5px] font-normal text-ink/50">avg {c.avg_days_late} d late</div> : null}</span>; } },
            { h: 'Accepts POs', render: (s) => <AcceptBadge s={acc.find(s.supplier_id, s.name)} withText testId={`sup-accept-${s.supplier_id}`} /> },
            { h: 'Price var.', right: true, render: (s) => { const c = s.scorecard || {}; return c.price_variance_pct == null ? <span className="text-ink/35">—</span> : <span className={Math.abs(c.price_variance_pct) <= (data?.tolerance_pct ?? 2) ? 'text-moss' : 'text-rust'} data-testid={`sup-var-${s.supplier_id}`}>{c.price_variance_pct > 0 ? '+' : ''}{c.price_variance_pct}%{c.mismatch_count ? <div className="text-[10.5px] text-rust">{c.mismatch_count} mismatch</div> : null}</span>; } },
            { h: 'Score', right: true, render: (s) => <GradePill grade={s.scorecard?.grade} testId={`sup-grade-${s.supplier_id}`} /> },
            { h: 'POs', right: true, key: 'po_count' },
            { h: 'Spend', right: true, render: (s) => money(s.spend) },
            { h: '', render: (s) => caps.supplier_editor && !s.merged_into && <span className="inline-flex">
              <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5 text-ink/45" title="Edit supplier" onClick={(e) => { e.stopPropagation(); setEdit(toForm(s)); }} data-testid={`supplier-edit-${s.supplier_id}`}><Pencil size={14} /></button>
              {caps.procurement && s.is_active !== false && <button type="button" className="p-1.5 rounded-lg hover:bg-ink/5 text-ink/45" title="Same company as another card? Merge this one into it" onClick={(e) => { e.stopPropagation(); setMerge({ keep: null, others: [s] }); }} data-testid={`supplier-merge-${s.supplier_id}`}><GitMerge size={14} /></button>}
            </span> },
          ]} />
        )}
      </Card>
      <SupplierModal edit={edit} setEdit={setEdit} onSaved={async () => { toast('Supplier saved', 'success'); await reload(); }} />
      <SupplierImportModal open={importing} onClose={() => setImporting(false)} onDone={reload} />
      <MergeModal merge={merge} suppliers={data?.suppliers || []} onClose={() => setMerge(null)} onDone={reload} />
    </>
  );
}
