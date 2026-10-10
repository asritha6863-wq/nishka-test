import React, { useState } from 'react';
import { Plus, Pencil, Star, Search } from 'lucide-react';
import { get, post, put } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Modal, Field, Input, Select, Textarea, useToast, useAsync, Empty, Notice, GradePill } from '../ui';
import { money } from '../format';

const blank = { name: '', contact_person: '', phone: '', email: '', address: '', website: '', trn: '', payment_terms: '30 days', lead_time_days: 7, categories: '', rating: 0, notes: '', is_active: true };

export default function Suppliers() {
  const toast = useToast();
  const { caps } = useAuth();
  const [showInactive, setShowInactive] = useState(false);
  const [q, setQ] = useState('');
  const { data, loading, reload } = useAsync(() => get(`/api/procurement/suppliers?include_inactive=${showInactive}`), [showInactive]);
  const [edit, setEdit] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const open = (s) => { setErr(''); setEdit(s ? { ...s, categories: (s.categories || []).join(', ') } : { ...blank }); };
  const save = async () => {
    setBusy(true); setErr('');
    const body = { ...edit, lead_time_days: Number(edit.lead_time_days || 0), rating: Number(edit.rating || 0), categories: String(edit.categories || '').split(',').map((s) => s.trim()).filter(Boolean) };
    try { if (edit.supplier_id) await put(`/api/procurement/suppliers/${edit.supplier_id}`, body); else await post('/api/procurement/suppliers', body); toast('Supplier saved', 'success'); setEdit(null); await reload(); }
    catch (e) { setErr(e.detail); } finally { setBusy(false); }
  };
  const rows = (data?.suppliers || []).filter((s) => !q || s.name.toLowerCase().includes(q.toLowerCase()) || (s.categories || []).join(' ').toLowerCase().includes(q.toLowerCase()) || (s.code || '').toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <PageHeader eyebrow="Master data" title="Suppliers" sub="Vendors you buy from — spend, on-time delivery and price variance roll up automatically."
        actions={caps.procurement && <button className="btn-primary" onClick={() => open(null)} data-testid="new-supplier-btn"><Plus size={16} /> Add supplier</button>} />
      <div className="flex items-center gap-3 mb-4">
        <div className="relative w-72"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink/35" /><Input className="pl-9" placeholder="Search suppliers…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="supplier-search" /></div>
        <label className="flex items-center gap-2 text-[12.5px] font-semibold text-ink/60"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} data-testid="supplier-show-inactive" /> Show inactive</label>
      </div>
      <Card pad={false} className="rise">
        {loading ? <Spinner /> : (
          <Table testId="supplier-table" rows={rows} rowKey={(s) => s.supplier_id} onRow={caps.procurement ? (s) => open(s) : undefined} empty={<Empty title="No suppliers yet" hint="Add your first vendor to start recording quotations and purchase orders." />} cols={[
            { h: 'Supplier', render: (s) => <><div className="font-bold">{s.name} {s.is_active === false && <span className="pill bg-ink/5 text-ink/50 ml-1">inactive</span>}</div><div className="text-[11px] text-ink/45 num">{s.code}</div></> },
            { h: 'Contact', render: (s) => <><div>{s.contact_person || '—'}</div><div className="text-[11.5px] text-ink/50">{[s.phone, s.email].filter(Boolean).join(' · ')}</div></> },
            { h: 'Categories', render: (s) => <div className="flex flex-wrap gap-1">{(s.categories || []).map((c) => <span key={c} className="pill bg-paper-2 text-ink/60">{c}</span>)}</div> },
            { h: 'Terms', render: (s) => <>{s.payment_terms || '—'}<div className="text-[11.5px] text-ink/50">{s.lead_time_days ?? '—'} day lead</div></> },
            { h: 'Rating', render: (s) => <span className="text-amber">{'★'.repeat(s.rating || 0)}<span className="text-ink/15">{'★'.repeat(5 - (s.rating || 0))}</span></span> },
            { h: 'On-time', right: true, render: (s) => { const c = s.scorecard || {}; return c.on_time_pct == null ? <span className="text-ink/35">—</span> : <span className={c.on_time_pct >= 90 ? 'text-moss font-bold' : c.on_time_pct >= 70 ? 'text-amber font-bold' : 'text-rust font-bold'} data-testid={`sup-ontime-${s.supplier_id}`}>{c.on_time_pct}%{c.avg_days_late ? <div className="text-[10.5px] font-normal text-ink/50">avg {c.avg_days_late} d late</div> : null}</span>; } },
            { h: 'Price var.', right: true, render: (s) => { const c = s.scorecard || {}; return c.price_variance_pct == null ? <span className="text-ink/35">—</span> : <span className={Math.abs(c.price_variance_pct) <= (data?.tolerance_pct ?? 2) ? 'text-moss' : 'text-rust'} data-testid={`sup-var-${s.supplier_id}`}>{c.price_variance_pct > 0 ? '+' : ''}{c.price_variance_pct}%{c.mismatch_count ? <div className="text-[10.5px] text-rust">{c.mismatch_count} mismatch</div> : null}</span>; } },
            { h: 'Score', right: true, render: (s) => <GradePill grade={s.scorecard?.grade} testId={`sup-grade-${s.supplier_id}`} /> },
            { h: 'POs', right: true, key: 'po_count' },
            { h: 'Spend', right: true, render: (s) => money(s.spend) },
            { h: '', render: () => caps.procurement && <Pencil size={14} className="text-ink/35" /> },
          ]} />
        )}
      </Card>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.supplier_id ? `Edit ${edit.name}` : 'New supplier'} testId="supplier-modal">
        {edit && (
          <>
            {err && <div className="mb-3"><Notice tone="error" testId="supplier-error">{err}</Notice></div>}
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Name" className="sm:col-span-2"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} data-testid="supplier-name" autoFocus /></Field>
              <Field label="Contact person"><Input value={edit.contact_person} onChange={(e) => setEdit({ ...edit, contact_person: e.target.value })} data-testid="supplier-contact" /></Field>
              <Field label="Phone"><Input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} data-testid="supplier-phone" /></Field>
              <Field label="Email"><Input value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} data-testid="supplier-email" /></Field>
              <Field label="TRN (VAT)"><Input value={edit.trn} onChange={(e) => setEdit({ ...edit, trn: e.target.value })} data-testid="supplier-trn" /></Field>
              <Field label="Address" className="sm:col-span-2"><Input value={edit.address} onChange={(e) => setEdit({ ...edit, address: e.target.value })} /></Field>
              <Field label="Website" hint="Printed on the PO"><Input value={edit.website || ''} onChange={(e) => setEdit({ ...edit, website: e.target.value })} data-testid="supplier-website" /></Field>
              <Field label="Payment terms"><Input value={edit.payment_terms} onChange={(e) => setEdit({ ...edit, payment_terms: e.target.value })} data-testid="supplier-terms" /></Field>
              <Field label="Lead time (days)"><Input type="number" value={edit.lead_time_days} onChange={(e) => setEdit({ ...edit, lead_time_days: e.target.value })} /></Field>
              <Field label="Categories" hint="Comma separated, e.g. Packaging, Displays, IT"><Input value={edit.categories} onChange={(e) => setEdit({ ...edit, categories: e.target.value })} data-testid="supplier-categories" /></Field>
              <Field label="Rating"><Select value={edit.rating} onChange={(e) => setEdit({ ...edit, rating: e.target.value })}>{[0, 1, 2, 3, 4, 5].map((r) => <option key={r} value={r}>{r ? '★'.repeat(r) : 'Unrated'}</option>)}</Select></Field>
              <Field label="Notes" className="sm:col-span-2"><Textarea value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={edit.is_active !== false} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} data-testid="supplier-active" /> Active supplier</label>
            </div>
            <div className="flex justify-end gap-2 mt-5"><button className="btn-ghost" onClick={() => setEdit(null)}>Cancel</button><button className="btn-primary" disabled={busy || !edit.name.trim()} onClick={save} data-testid="supplier-save"><Star size={14} /> Save supplier</button></div>
          </>
        )}
      </Modal>
    </>
  );
}
