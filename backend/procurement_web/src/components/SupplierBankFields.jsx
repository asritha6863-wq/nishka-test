import React from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { Field, Input } from '../ui';

/** pt.553 — exporter + bank details of a supplier outside the UAE (printed on the import PO: Supplier / exporter block + bank table) */
export function SupplierBankFields({ edit, setEdit }) {
  const set = (k) => (e) => setEdit({ ...edit, [k]: e.target.value });
  const inter = edit.bank_intermediaries || [];
  const setInter = (i, k, v) => setEdit({ ...edit, bank_intermediaries: inter.map((x, j) => (j === i ? { ...x, [k]: v } : x)) });
  return (
    <div className="sm:col-span-2 rounded-xl bg-paper p-3 grid sm:grid-cols-2 gap-3" data-testid="supplier-export-bank">
      <div className="sm:col-span-2 label mb-0">Exporter &amp; bank details · printed on the import PO</div>
      <Field label="PAN"><Input value={edit.pan || ''} onChange={(e) => setEdit({ ...edit, pan: e.target.value.toUpperCase() })} maxLength={12} placeholder="e.g. AADFV5909Q" data-testid="supplier-pan" /></Field>
      <Field label="GJEPC No." hint="Membership number only — the validity year is not printed"><Input value={edit.rcmc || ''} onChange={set('rcmc')} placeholder="e.g. GJEPC/RO-CHE/7000004731/M/IV" data-testid="supplier-rcmc" /></Field>
      <Field label="Beneficiary name" hint="As on the supplier's signed bank letter"><Input value={edit.bank_beneficiary || ''} onChange={set('bank_beneficiary')} data-testid="supplier-bank-beneficiary" /></Field>
      <Field label="Beneficiary bank"><Input value={edit.bank_name || ''} onChange={set('bank_name')} placeholder="e.g. City Union Bank Limited" data-testid="supplier-bank-name" /></Field>
      <Field label="Account no."><Input value={edit.bank_account || ''} onChange={set('bank_account')} data-testid="supplier-bank-account" /></Field>
      <Field label="SWIFT"><Input value={edit.bank_swift || ''} onChange={(e) => setEdit({ ...edit, bank_swift: e.target.value.toUpperCase() })} maxLength={11} data-testid="supplier-bank-swift" /></Field>
      <Field label="IFSC (India)"><Input value={edit.bank_ifsc || ''} onChange={(e) => setEdit({ ...edit, bank_ifsc: e.target.value.toUpperCase() })} maxLength={11} placeholder="e.g. SBIN0020633" data-testid="supplier-bank-ifsc" /></Field>
      <Field label="Bank branch"><Input value={edit.bank_branch || ''} onChange={set('bank_branch')} placeholder="e.g. Jayanagar 5th Block" data-testid="supplier-bank-branch" /></Field>
      <div className="sm:col-span-2 text-[12px] font-bold text-ink/60">USD intermediary banks (options)</div>
      {inter.map((x, i) => (
        <div key={i} className="sm:col-span-2 grid grid-cols-[1.6fr_1fr_1fr_1.2fr_auto] gap-2 items-center" data-testid={`supplier-inter-${i}`}>
          <Input value={x.bank || ''} onChange={(e) => setInter(i, 'bank', e.target.value)} placeholder="Bank, city" data-testid={`supplier-inter-bank-${i}`} />
          <Input value={x.swift || ''} onChange={(e) => setInter(i, 'swift', e.target.value.toUpperCase())} placeholder="SWIFT" data-testid={`supplier-inter-swift-${i}`} />
          <Input value={x.routing || ''} onChange={(e) => setInter(i, 'routing', e.target.value)} placeholder="Routing no." data-testid={`supplier-inter-routing-${i}`} />
          <Input value={x.account || ''} onChange={(e) => setInter(i, 'account', e.target.value)} placeholder="A/c with intermediary" data-testid={`supplier-inter-account-${i}`} />
          <button type="button" className="text-ink/40 hover:text-rust transition-colors" onClick={() => setEdit({ ...edit, bank_intermediaries: inter.filter((_, j) => j !== i) })} title="Remove" data-testid={`supplier-inter-remove-${i}`}><Trash2 size={15} /></button>
        </div>
      ))}
      {inter.length < 4 && <button type="button" className="sm:col-span-2 justify-self-start text-[12px] font-bold text-brand inline-flex items-center gap-1" onClick={() => setEdit({ ...edit, bank_intermediaries: [...inter, { bank: '', swift: '', routing: '', account: '' }] })} data-testid="supplier-inter-add"><Plus size={13} /> Add intermediary bank</button>}
    </div>
  );
}
