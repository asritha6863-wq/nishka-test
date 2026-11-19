import React, { useMemo, useState } from 'react';
import { Globe2, Save, ChevronDown } from 'lucide-react';
import { put } from '../api';
import { Card, Input, Select, useToast } from '../ui';
import { TAX } from './SupplierModal';

/* pt.546 — older suppliers have no country yet: tag UAE / India / Other + type the TRN / GSTIN on the same row, save them all in one go. */
const clean = (v) => String(v || '').replace(/[\s-]/g, '').toUpperCase();
const rowError = (r) => (r.country && r.trn && !TAX[r.country].ok(clean(r.trn)) ? TAX[r.country].hint : '');

function CleanupRow({ s, r, setR, err }) {
  const tax = TAX[r.country];
  const bad = rowError(r);
  return (
    <tr className="border-t border-ink/[0.06]" data-testid={`country-row-${s.supplier_id}`}>
      <td className="td"><div className="font-bold">{s.name}</div><div className="text-[11px] text-ink/45 num">{s.code}</div></td>
      <td className="td w-56">
        <Select value={r.country} onChange={(e) => setR({ ...r, country: e.target.value })} data-testid={`country-select-${s.supplier_id}`}>
          <option value="">— choose —</option><option value="UAE">UAE (local · AED)</option><option value="India">India (import · USD)</option><option value="Other">Other country (import · USD)</option>
        </Select>
      </td>
      <td className="td w-72">
        <Input value={r.trn} onChange={(e) => setR({ ...r, trn: e.target.value })} placeholder={tax ? tax.label : 'TRN / GSTIN'} maxLength={20} data-testid={`country-trn-${s.supplier_id}`} />
        {(bad || err) && <div className="text-[11px] text-rust font-semibold mt-1" data-testid={`country-error-${s.supplier_id}`}>{err || `Check the number — ${bad}`}</div>}
      </td>
    </tr>
  );
}

export function SupplierCountryCleanup({ suppliers, onSaved }) {
  const toast = useToast();
  const todo = useMemo(() => suppliers.filter((s) => !s.country), [suppliers]);
  const [open, setOpen] = useState(true);
  const [rows, setRows] = useState({});
  const [errs, setErrs] = useState({});
  const [busy, setBusy] = useState(false);
  if (!todo.length) return null;
  const rowOf = (s) => rows[s.supplier_id] || { country: '', trn: s.trn || '' };
  const ready = todo.filter((s) => rowOf(s).country && !rowError(rowOf(s)));
  const allUae = () => setRows(Object.fromEntries(todo.map((s) => [s.supplier_id, rowOf(s).country ? rowOf(s) : { ...rowOf(s), country: 'UAE' }])));
  const save = async () => {
    setBusy(true);
    try {
      const r = await put('/api/procurement/suppliers/countries', { rows: ready.map((s) => ({ supplier_id: s.supplier_id, country: rowOf(s).country, trn: rowOf(s).trn })) });
      setErrs(Object.fromEntries(r.rows.filter((x) => !x.ok).map((x) => [x.supplier_id, x.error])));
      toast(`${r.saved} supplier${r.saved === 1 ? '' : 's'} tagged${r.failed ? ` · ${r.failed} need a fix` : ''}`, r.failed ? 'error' : 'success');
      if (r.saved) await onSaved();
    } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card pad={false} className="rise mb-4 border-amber/40" testId="country-cleanup">
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
        <button type="button" className="flex items-center gap-2 font-extrabold text-[14px]" onClick={() => setOpen(!open)} data-testid="country-cleanup-toggle">
          <Globe2 size={16} className="text-amber" /> Suppliers without a country <span className="pill bg-amber-soft text-amber" data-testid="country-cleanup-count">{todo.length}</span>
          <ChevronDown size={15} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>
        <span className="text-[12px] text-ink/55 flex-1 min-w-[220px]">The country decides the tax number (UAE TRN · Indian GSTIN) and the order currency (UAE → AED, India / other → USD).</span>
        {open && <button className="btn-ghost btn-sm" onClick={allUae} disabled={busy} data-testid="country-cleanup-all-uae">Set the empty ones to UAE</button>}
        {open && <button className="btn-primary btn-sm" onClick={save} disabled={busy || !ready.length} data-testid="country-cleanup-save"><Save size={14} /> Save {ready.length || ''}</button>}
      </div>
      {open && (
        <div className="max-h-[420px] overflow-auto">
          <table className="w-full text-[13px]"><thead className="sticky top-0 bg-paper"><tr><th className="th">Supplier</th><th className="th">Country</th><th className="th">TRN / GSTIN</th></tr></thead>
            <tbody>{todo.map((s) => <CleanupRow key={s.supplier_id} s={s} r={rowOf(s)} err={errs[s.supplier_id]} setR={(v) => { setRows((o) => ({ ...o, [s.supplier_id]: v })); setErrs((o) => ({ ...o, [s.supplier_id]: '' })); }} />)}</tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
