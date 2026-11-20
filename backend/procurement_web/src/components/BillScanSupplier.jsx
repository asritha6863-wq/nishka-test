import React from 'react';
import { CheckCircle2, UserPlus } from 'lucide-react';
import { post } from '../api';
import { toForm } from './SupplierModal';

const COUNTRY = (c) => { const v = String(c || '').trim().toLowerCase(); return !v ? '' : v === 'india' ? 'India' : ['uae', 'united arab emirates', 'u.a.e.', 'dubai'].includes(v) ? 'UAE' : 'Other'; };

/** pt.555 — a supplier card from a scanned bill: name, address, country, tax ids, e-mail, bank (SBI · account · IFSC · branch …) */
export function supplierFromScan(r) {
  const d = r.supplier_details || {};
  const country = COUNTRY(d.country);
  return { name: r.supplier_name || '', contact_person: d.contact_person || '', phone: d.phone || '', email: d.email || '', website: d.website || '',
    address: d.address || '', address2: [d.city_line, d.country].filter(Boolean).join(', '), country: country || 'UAE', trn: r.trn || '',
    iec_code: d.iec || (country === 'India' ? d.pan || '' : ''), pan: d.pan || '', bank_beneficiary: d.bank_beneficiary || r.supplier_name || '', bank_name: d.bank_name || '',
    bank_account: d.bank_account || '', bank_swift: d.bank_swift || '', bank_ifsc: d.bank_ifsc || '', bank_branch: d.bank_branch || '', bank_iban: d.bank_iban || '',
    bank_intermediaries: [], payment_terms: '30 days', lead_time_days: 7, categories: [], rating: 0, notes: `Registered from scanned bill ${r.bill_no || ''}`.trim(), is_active: true };
}

/** create the supplier straight from the scan; on a validation error the caller opens the pre-filled form instead */
export async function registerFromScan(r) {
  const body = supplierFromScan(r);
  try { return { ok: true, supplier: await post('/api/procurement/suppliers', body) }; }
  catch (e) { return { ok: false, error: e.detail || e.message, draft: toForm(body) }; }
}

/** status line under the bill's supplier fields after a scan */
export function BillSupplierNotice({ state, onReview }) {
  if (!state) return null;
  if (state.kind === 'created') return (
    <div className="sm:col-span-2 rounded-xl bg-moss-soft text-moss px-3 py-2 text-[12.5px] flex flex-wrap items-center justify-between gap-2" data-testid="pr-bill-supplier-created">
      <span className="inline-flex items-center gap-1.5 font-semibold"><CheckCircle2 size={14} /> {state.supplier.name} registered as a new supplier ({state.supplier.code}) from the bill — address, tax numbers and bank filled in.</span>
      <button type="button" className="btn-ghost btn-sm" onClick={onReview} data-testid="pr-bill-supplier-review">Check supplier details</button>
    </div>
  );
  if (state.kind === 'failed') return (
    <div className="sm:col-span-2 rounded-xl bg-amber-soft text-amber px-3 py-2 text-[12.5px] flex flex-wrap items-center justify-between gap-2" data-testid="pr-bill-supplier-failed">
      <span className="font-semibold">Not registered yet — {state.error}</span>
      <button type="button" className="btn-primary btn-sm" onClick={onReview} data-testid="pr-bill-supplier-register"><UserPlus size={13} /> Register this supplier</button>
    </div>
  );
  return <div className="sm:col-span-2 text-[12px] text-ink/55" data-testid="pr-bill-supplier-noperm">{state.name} is not a registered supplier — Procurement can add it (the bill still goes for approval with the typed name).</div>;
}
