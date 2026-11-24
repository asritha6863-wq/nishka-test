/* pt.590 — Goods or Service on a purchase request. Goods → goods receipt (stock); Service → 'service received / done' (no stock).
   The requester picks it on every new purchase; the requester / procurement can switch it until something is received. */
import React, { useState } from 'react';
import { Package, Wrench } from 'lucide-react';
import { post } from '../api';
import { useToast } from '../ui';

export const SUPPLY = {
  goods: { label: 'Goods', hint: 'Items delivered — a goods receipt is posted and stock is updated', icon: Package },
  service: { label: 'Service', hint: 'Insurance, subscription, repair, consultant… — confirmed as "service received / done", no stock', icon: Wrench },
};

export function SupplyPicker({ value, onChange }) {
  return (
    <div className="mt-3" data-testid="pr-supply-kind">
      <div className="text-[12px] font-bold text-ink/70 mb-1.5">Goods or service? <span className="text-brand-deep">*</span></div>
      <div className="grid sm:grid-cols-2 gap-2">
        {Object.entries(SUPPLY).map(([k, t]) => { const Icon = t.icon; const on = value === k; return (
          <button key={k} type="button" onClick={() => onChange(k)} data-testid={`pr-supply-${k}`} aria-pressed={on}
            className={`text-left rounded-xl border p-2.5 transition-colors ${on ? 'border-brand bg-brand-soft/60 ring-2 ring-brand/30' : 'border-ink/10 hover:border-ink/25 bg-white'}`}>
            <div className={`flex items-center gap-2 font-extrabold text-[13px] ${on ? 'text-brand-deep' : 'text-ink'}`}><Icon size={15} /> {t.label}</div>
            <div className="text-[11.5px] text-ink/55 mt-0.5 leading-snug">{t.hint}</div>
          </button>); })}
      </div>
    </div>
  );
}

export function SupplyKindRow({ pr, onDone }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const cur = pr.supply_kind || '';
  const other = cur === 'service' ? 'goods' : 'service';
  const flip = async () => {
    setBusy(true);
    try { await post(`/api/procurement/requisitions/${pr.pr_id}/supply-kind`, { kind: other }); toast(`Marked as ${SUPPLY[other].label}`, 'success'); await onDone?.(); }
    catch (e) { toast(e.detail || 'Could not change it', 'error'); } finally { setBusy(false); }
  };
  return (
    <span data-testid="pr-detail-supply-kind">
      {cur ? SUPPLY[cur].label : <span className="text-ink/50">Not set (treated as goods)</span>}
      {pr.can_set_supply_kind && <button className="ml-2 text-[11.5px] font-bold text-brand-deep underline decoration-dotted" disabled={busy} onClick={flip} data-testid="pr-supply-switch">{busy ? '…' : `Mark as ${SUPPLY[other].label}`}</button>}
    </span>
  );
}
