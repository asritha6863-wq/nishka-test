import React, { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Pencil, ArrowLeft, Mail, Globe, Phone, MapPin } from 'lucide-react';
import { get } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Notice, useToast, useAsync, Empty, GradePill, Stat } from '../ui';
import { money, fmtDate } from '../format';
import { DeliveryPill } from '../components/DeliveryPill';
import { SupplierModal, toForm } from '../components/SupplierModal';
import { DocsCard } from '../components/DocsCard';

/** pt.343 — supplier page: contact card, scorecard and every purchase order with PDF version, delivery and e-mail status */
export default function SupplierDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { caps } = useAuth();
  const { data, loading, error, reload } = useAsync(() => get(`/api/procurement/suppliers/${id}`), [id]);
  const [edit, setEdit] = useState(null);
  if (loading) return <Spinner />;
  if (error || !data) return <Notice tone="error">Supplier not found.</Notice>;
  const s = data.supplier, sc = data.scorecard || {}, sum = data.summary || {};
  const EmailState = ({ p }) => !p.emailed ? <span className="text-ink/35" data-testid={`sup-po-emailed-${p.number}`}>—</span>
    : <span className={`pill ${p.emailed.status === 'sent' ? 'bg-moss-soft text-moss' : 'bg-paper-2 text-ink/60'}`} title={`${p.emailed.to} · by ${p.emailed.by || ''} · PDF v${p.emailed.version ?? 0}${p.email_count > 1 ? ` · sent ${p.email_count}×` : ''}`} data-testid={`sup-po-emailed-${p.number}`}>✉ {fmtDate(p.emailed.at)}{p.email_count > 1 ? ` ×${p.email_count}` : ''}</span>;
  return (
    <>
      <PageHeader eyebrow={<button className="inline-flex items-center gap-1 hover:text-brand" onClick={() => nav('/suppliers')} data-testid="supplier-back"><ArrowLeft size={12} /> Suppliers · {s.code}</button>}
        title={<span data-testid="supplier-title">{s.name}{s.is_active === false && <span className="pill bg-ink/5 text-ink/50 ml-2 align-middle">inactive</span>}</span>}
        sub={<span className="flex flex-wrap items-center gap-2">{(s.categories || []).map((c) => <span key={c} className="pill bg-paper-2 text-ink/60">{c}</span>)}<span className="text-amber">{'★'.repeat(s.rating || 0)}<span className="text-ink/15">{'★'.repeat(5 - (s.rating || 0))}</span></span></span>}
        actions={caps.supplier_editor && <button className="btn-primary" onClick={() => setEdit(toForm(s))} data-testid="supplier-edit-btn"><Pencil size={15} /> Edit supplier</button>} />

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <Stat label="Purchase orders" value={sum.po_count ?? 0} sub={`${sum.open ?? 0} open${sum.overdue ? ` · ${sum.overdue} overdue` : ''}`} testId="supplier-stat-pos" />
        <Stat label="Spend" value={money(sum.spend)} sub={sum.last_po_at ? `last PO ${fmtDate(sum.last_po_at)}` : 'no POs yet'} testId="supplier-stat-spend" />
        <Stat label="On-time delivery" value={sc.on_time_pct == null ? '—' : `${sc.on_time_pct}%`} sub={sc.avg_days_late ? `avg ${sc.avg_days_late} d late` : `${sc.rated_deliveries ?? 0} rated`} tone={sc.on_time_pct == null ? 'ink' : sc.on_time_pct >= 90 ? 'moss' : sc.on_time_pct >= 70 ? 'amber' : 'rust'} testId="supplier-stat-ontime" />
        <Stat label="Score" value={<GradePill grade={sc.grade} testId="supplier-grade" />} sub={sc.price_variance_pct == null ? 'no invoices matched yet' : `price var. ${sc.price_variance_pct > 0 ? '+' : ''}${sc.price_variance_pct}%${sc.mismatch_count ? ` · ${sc.mismatch_count} mismatch` : ''}`} testId="supplier-stat-grade" />
      </div>

      <div className="grid lg:grid-cols-[320px_1fr] gap-4 items-start">
        <Card title="Contact & terms" className="rise" testId="supplier-contact-card">
          <dl className="text-[13px] space-y-2.5">
            {[['Contact', s.contact_person], ['Phone', s.phone, Phone], ['E-mail', s.email, Mail], ['Website', s.website, Globe], ['Address', [s.address, s.address2].filter(Boolean).join(', '), MapPin], ['Country', s.country ? `${s.country} · ordered in ${s.country === 'UAE' ? 'AED' : 'USD'}` : ''], [s.tax_label || 'TRN', s.trn], ...(s.iec_code ? [['IEC code', s.iec_code]] : []), ...(s.pan ? [['PAN', s.pan]] : []), ...(s.rcmc ? [['GJEPC No.', s.rcmc]] : []), ...(s.bank_account ? [['Bank', [s.bank_name, s.bank_branch, `A/c ${s.bank_account}`, s.bank_ifsc && `IFSC ${s.bank_ifsc}`, s.bank_swift && `SWIFT ${s.bank_swift}`].filter(Boolean).join(', ')]] : []), ...((s.bank_intermediaries || []).length ? [['Intermediary banks', s.bank_intermediaries.map((x) => [x.bank, x.swift].filter(Boolean).join(' · ')).join(' | ')]] : []), ['Payment terms', s.payment_terms], ['Lead time', s.lead_time_days != null ? `${s.lead_time_days} days` : null]].map(([k, v, Icon]) => (
              <div key={k} className="flex justify-between gap-3"><dt className="text-ink/50 inline-flex items-center gap-1">{Icon && <Icon size={12} />}{k}</dt><dd className="font-semibold text-right break-all" data-testid={`supplier-field-${k.toLowerCase().replace(/[^a-z]/g, '')}`}>{v || <span className="text-ink/35">—</span>}</dd></div>))}
          </dl>
          {!s.email && <div className="mt-3"><Notice tone="warn" testId="supplier-no-email">No e-mail on file — purchase orders cannot be e-mailed to this supplier until one is added.</Notice></div>}
          {s.notes && <div className="mt-4 rounded-xl bg-paper p-3 text-[13px]"><div className="label">Notes</div>{s.notes}</div>}
        </Card>
        <div className="lg:row-start-2"><DocsCard title="Supplier documents" docs={s.documents} uploadPath={`/api/procurement/suppliers/${s.supplier_id}/documents`} canUpload={!!(caps.supplier_editor || caps.admin)} onChange={reload} testId="supplier-docs" /></div>
        <Card title={`Purchase orders · ${(data.purchase_orders || []).length}`} pad={false} className="rise rise-1" testId="supplier-po-history">
          <Table testId="supplier-po-table" rows={data.purchase_orders || []} rowKey={(p) => p.po_id} onRow={(p) => nav(`/purchase-orders/${p.po_id}`)} empty={<Empty title="No purchase orders yet" hint="POs raised for this supplier appear here with their PDF version, delivery and e-mail status." />} cols={[
            { h: 'PO', render: (p) => <><div className="num font-bold" data-testid={`sup-po-${p.number}`}>{p.number}</div><div className="text-[11px] text-ink/45">{p.pr_number} · {p.branch}</div></> },
            { h: 'Date', render: (p) => fmtDate(p.date) },
            { h: 'Items', render: (p) => <span className="text-ink/70" title={p.lines_brief}>{p.line_count} line{p.line_count === 1 ? '' : 's'}<div className="text-[11px] text-ink/45 truncate max-w-[220px]">{p.lines_brief}</div></span> },
            { h: 'Status', render: (p) => <Badge status={p.status} /> },
            { h: 'PDF', right: true, render: (p) => <span className="num" data-testid={`sup-po-version-${p.number}`}>v{p.version}</span> },
            { h: 'Delivery', render: (p) => <>{['received', 'closed'].includes(p.status) ? <span className="pill bg-moss-soft text-moss" data-testid={`sup-po-delivery-${p.number}`}>✓ received</span> : <DeliveryPill d={p.delivery} testId={`sup-po-delivery-${p.number}`} />}{p.received_pct > 0 && p.received_pct < 100 && <div className="text-[11px] text-amber">{p.received_pct}% in</div>}</> },
            { h: 'E-mailed', render: (p) => <EmailState p={p} /> },
            { h: 'Confirmed', render: (p) => { const a = p.supplier_ack; return !a?.status ? <span className="text-ink/35" data-testid={`sup-po-ack-${p.number}`}>{p.emailed ? 'awaiting' : '—'}</span> : <span className={`pill ${a.status === 'confirmed' ? 'bg-moss-soft text-moss' : 'bg-amber-soft text-amber'}`} title={`${a.name}${a.note ? ` · ${a.note}` : ''}`} data-testid={`sup-po-ack-${p.number}`}>{a.status === 'confirmed' ? `✓ ${a.delivery_date ? fmtDate(a.delivery_date) : 'confirmed'}` : 'query'}</span>; } },
            { h: 'Total', right: true, render: (p) => <b>{money(p.total, p.currency)}</b> },
          ]} />
        </Card>
      </div>
      <SupplierModal edit={edit} setEdit={setEdit} onSaved={async () => { toast('Supplier saved', 'success'); await reload(); }} />
    </>
  );
}
