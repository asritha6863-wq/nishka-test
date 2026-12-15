import React, { useEffect, useState } from 'react';
import { Star, ExternalLink } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { get, post, put } from '../api';
import { Modal, Field, Input, Select, Textarea, Notice, Badge } from '../ui';
import { money, fmtDate } from '../format';
import { useAuth } from '../auth';
import { SupplierBankFields } from './SupplierBankFields';

export const BLANK_SUPPLIER = { name: '', contact_person: '', phone: '', whatsapp: '', email: '', address: '', address2: '', website: '', trn: '', iec_code: '', pan: '', rcmc: '', bank_beneficiary: '', bank_name: '', bank_account: '', bank_swift: '', bank_ifsc: '', bank_branch: '', bank_iban: '', bank_intermediaries: [], country: 'UAE', payment_terms: '30 days', lead_time_days: 7, categories: '', rating: 0, notes: '', is_active: true };
/* pt.545 — country → tax number (UAE TRN 15 digits · Indian GSTIN 15 characters) and the only currency the supplier is ordered in */
export const TAX = {
  UAE: { label: 'TRN (UAE VAT)', hint: '15 digits, e.g. 100551630500003', ok: (v) => /^\d{15}$/.test(v), cur: 'AED · local purchase' },
  India: { label: 'GSTIN (India GST)', hint: '15 characters: 2-digit state code + 10-character PAN + 3, e.g. 27AAPFU0939F1ZV', ok: (v) => /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(v), cur: 'USD · import' },
  Other: { label: 'Tax / VAT number', hint: "The supplier's tax registration number", ok: () => true, cur: 'USD · import' },
};
const taxClean = (v) => String(v || '').replace(/[\s-]/g, '').toUpperCase();

export const toForm = (s) => (s ? { ...s, categories: (s.categories || []).join(', ') } : { ...BLANK_SUPPLIER });

/** pt.343 — compact PO history inside the edit modal (full table lives on the supplier page) */
function RecentPos({ supplierId, onClose }) {
  const nav = useNavigate();
  const [d, setD] = useState(null);
  useEffect(() => { let on = true; get(`/api/procurement/suppliers/${supplierId}`).then((r) => on && setD(r)).catch(() => on && setD({ purchase_orders: [] })); return () => { on = false; }; }, [supplierId]);
  const rows = (d?.purchase_orders || []).slice(0, 6);
  return (
    <div className="sm:col-span-2 rounded-xl bg-paper p-3" data-testid="supplier-modal-pos">
      <div className="flex items-center justify-between"><div className="label mb-0">Purchase orders · {d ? d.summary?.po_count ?? rows.length : '…'}</div>
        <button type="button" className="text-[12px] font-bold text-brand inline-flex items-center gap-1" onClick={() => { onClose?.(); nav(`/suppliers/${supplierId}`); }} data-testid="supplier-modal-open-page"><ExternalLink size={12} /> Full history</button></div>
      {d && !rows.length && <div className="text-[12.5px] text-ink/50 mt-1">No purchase orders yet.</div>}
      {!!rows.length && <ul className="mt-2 space-y-1 text-[12.5px]">{rows.map((p) => (
        <li key={p.po_id} className="flex items-center justify-between gap-2" data-testid={`supplier-modal-po-${p.number}`}>
          <button type="button" className="num font-bold text-brand hover:underline" onClick={() => { onClose?.(); nav(`/purchase-orders/${p.po_id}`); }}>{p.number}</button>
          <span className="text-ink/50">{fmtDate(p.date)}</span><Badge status={p.status} /><span className="text-ink/50">v{p.version}</span>
          <span className="num font-semibold">{money(p.total)}</span>
        </li>))}</ul>}
    </div>
  );
}

/** Add / edit supplier — shared by the Suppliers list and the supplier page */
export function SupplierModal({ edit, setEdit, onSaved }) {
  const { caps = {} } = useAuth();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [likely, setLikely] = useState(false);   // pt.643 — same phone / company e-mail as a card already on the list
  useEffect(() => { setErr(''); setLikely(false); }, [edit?.supplier_id]);
  const tax = TAX[edit?.country] || null;
  const taxBad = !!(tax && edit?.trn && !tax.ok(taxClean(edit.trn)));
  const iec = taxClean(edit?.iec_code);   // pt.552 — Indian exporter's IEC: 10 letters / numbers, required for India
  const iecBad = !!iec && !/^[A-Z0-9]{10}$/.test(iec);
  const iecMissing = edit?.country === 'India' && !iec;
  const save = async (different = false) => {
    setBusy(true); setErr(''); setLikely(false);
    const body = { ...edit, lead_time_days: Number(edit.lead_time_days || 0), rating: Number(edit.rating || 0), categories: String(edit.categories || '').split(',').map((s) => s.trim()).filter(Boolean) };
    try {
      const saved = edit.supplier_id ? await put(`/api/procurement/suppliers/${edit.supplier_id}`, body) : await post(`/api/procurement/suppliers${different ? '?different_company=1' : ''}`, body);
      setEdit(null); await onSaved?.(saved);
    } catch (e) { setErr(e.detail); setLikely(e.code === 'likely_same_supplier'); } finally { setBusy(false); }
  };
  return (
    <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.supplier_id ? `Edit ${edit.name}` : 'New supplier'} testId="supplier-modal">
      {edit && (
        <>
          {err && <div className="mb-3"><Notice tone="error" testId="supplier-error">{err}{likely && <div className="mt-2"><button type="button" className="btn-ghost btn-sm" disabled={busy} onClick={() => save(true)} data-testid="supplier-different-company">It is a different company — add it anyway</button></div>}</Notice></div>}
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Name" className="sm:col-span-2"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} data-testid="supplier-name" autoFocus /></Field>
            <Field label="Contact person" className="sm:col-span-2"><Input value={edit.contact_person} onChange={(e) => setEdit({ ...edit, contact_person: e.target.value })} data-testid="supplier-contact" /></Field>
            <Field label="Mobile"><Input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} data-testid="supplier-phone" /></Field>
            <Field label="WhatsApp" hint="POs are not issued without e-mail, mobile and WhatsApp"><Input value={edit.whatsapp || ''} onChange={(e) => setEdit({ ...edit, whatsapp: e.target.value })} data-testid="supplier-whatsapp" /></Field>
            <Field label="Email" hint="Purchase orders are e-mailed here. Several addresses? Separate them with a comma — the PO goes to all and any of them can confirm"><Input value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} data-testid="supplier-email" /></Field>
            <Field label="Country" hint={tax ? <span data-testid="supplier-currency-hint">Ordered in {tax.cur}</span> : 'Pick the country — it sets the tax number type and the order currency'}>
              <Select value={edit.country || ''} onChange={(e) => setEdit({ ...edit, country: e.target.value })} data-testid="supplier-country">
                {!edit.country && <option value="">— choose —</option>}<option value="UAE">UAE (local · AED)</option><option value="India">India (import · USD)</option><option value="Other">Other country (import · USD)</option>
              </Select>
            </Field>
            <Field label={tax ? tax.label : 'TRN (VAT)'} hint={taxBad ? <span className="text-rust font-semibold" data-testid="supplier-trn-error">Check the number — {tax.hint}</span> : tax?.hint}>
              <Input value={edit.trn} onChange={(e) => setEdit({ ...edit, trn: e.target.value })} placeholder={edit.country === 'India' ? '27AAPFU0939F1ZV' : edit.country === 'UAE' ? '100551630500003' : ''} maxLength={20} data-testid="supplier-trn" />
            </Field>
            <Field label="Address line 1" hint="Building / street — printed on the PO"><Input value={edit.address} onChange={(e) => setEdit({ ...edit, address: e.target.value })} placeholder="e.g. #227, Al Garhoud Business Center" data-testid="supplier-address" /></Field>
            {['India', 'Other'].includes(edit.country) && (
              <Field label={edit.country === 'India' ? 'Export IEC code (required)' : 'Export IEC code'} hint={iecBad ? <span className="text-rust font-semibold" data-testid="supplier-iec-error">The IEC code is exactly 10 letters / numbers — this has {iec.length}</span> : iecMissing ? <span className="text-rust font-semibold" data-testid="supplier-iec-missing">Indian suppliers need their IEC (from their DGFT certificate)</span> : 'Importer-Exporter Code: 10 letters / numbers — printed on the PO'}>
                <Input value={edit.iec_code || ''} onChange={(e) => setEdit({ ...edit, iec_code: e.target.value.toUpperCase() })} maxLength={14} placeholder="10 characters" data-testid="supplier-iec" />
              </Field>
            )}
            <Field label="Address line 2" hint="Area · city · country — printed under line 1"><Input value={edit.address2 || ''} onChange={(e) => setEdit({ ...edit, address2: e.target.value })} placeholder="e.g. Al Garhoud, Dubai, UAE" data-testid="supplier-address2" /></Field>
            <Field label="Website" hint="Printed on the PO"><Input value={edit.website || ''} onChange={(e) => setEdit({ ...edit, website: e.target.value })} data-testid="supplier-website" /></Field>
            {['India', 'Other'].includes(edit.country) && <SupplierBankFields edit={edit} setEdit={setEdit} />}
            <Field label="Payment terms"><Input value={edit.payment_terms} onChange={(e) => setEdit({ ...edit, payment_terms: e.target.value })} data-testid="supplier-terms" /></Field>
            <Field label="Lead time (days)"><Input type="number" value={edit.lead_time_days} onChange={(e) => setEdit({ ...edit, lead_time_days: e.target.value })} /></Field>
            <Field label="Categories" hint="Comma separated, e.g. Packaging, Displays, IT"><Input value={edit.categories} onChange={(e) => setEdit({ ...edit, categories: e.target.value })} data-testid="supplier-categories" /></Field>
            <Field label="Rating"><Select value={edit.rating} onChange={(e) => setEdit({ ...edit, rating: e.target.value })}>{[0, 1, 2, 3, 4, 5].map((r) => <option key={r} value={r}>{r ? '★'.repeat(r) : 'Unrated'}</option>)}</Select></Field>
            <Field label="Notes" className="sm:col-span-2"><Textarea value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></Field>
            <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={edit.is_active !== false} disabled={!caps.procurement && edit.is_active !== false} title={caps.procurement ? undefined : 'Only the Procurement team can deactivate a supplier'} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} data-testid="supplier-active" /> Active supplier</label>
            {edit.supplier_id && <RecentPos supplierId={edit.supplier_id} onClose={() => setEdit(null)} />}
          </div>
          <div className="flex justify-end gap-2 mt-5"><button className="btn-ghost" onClick={() => setEdit(null)}>Cancel</button><button className="btn-primary" disabled={busy || !edit.name.trim() || taxBad} onClick={() => save()} data-testid="supplier-save"><Star size={14} /> Save supplier</button></div>
        </>
      )}
    </Modal>
  );
}
