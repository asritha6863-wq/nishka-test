import React, { useMemo, useState } from 'react';
import { Trophy, Building2, ChevronDown, Pencil } from 'lucide-react';
import { money } from '../format';
import { useAcceptance, AcceptBadge, AcceptNote } from './Acceptance';

/* pt.377 — searchable supplier field: quotations on this request first, then the supplier master; free typing still allowed.
   pt.379 — pencil on master rows / the chosen supplier → onEdit(supplier) so TRN / contact can be fixed without leaving the request. */
export function SupplierPicker({ value, onChange, onPick, onEdit, suppliers = [], quoted = [], testId = 'supplier-picker', placeholder = 'Type or pick a supplier…' }) {
  const [open, setOpen] = useState(false);
  const [typing, setTyping] = useState(false);
  const acc = useAcceptance();   // pt.583 — how fast each supplier accepts POs   // filter by the text only while the user is typing — the toggle / focus shows the whole list
  const q = typing ? (value || '').trim().toLowerCase() : '';
  const hit = (name) => !q || (name || '').toLowerCase().includes(q);
  const quotedRows = useMemo(() => quoted.filter((r) => hit(r.supplier_name)), [quoted, q]);
  const quotedNames = new Set(quoted.map((r) => (r.supplier_name || '').toLowerCase()));
  const masterRows = useMemo(() => suppliers.filter((s) => hit(s.name) && !quotedNames.has((s.name || '').toLowerCase())).slice(0, 40), [suppliers, q]);
  const pick = (name, extra) => { onChange(name); onPick?.(extra); setOpen(false); setTyping(false); };
  const current = suppliers.find((s) => (s.name || '').toLowerCase() === (value || '').trim().toLowerCase());
  return (
    <div className="relative">
      <input className={`input ${onEdit && current ? 'pr-14' : 'pr-8'}`} value={value || ''} placeholder={placeholder} onChange={(e) => { onChange(e.target.value); onPick?.(null); setTyping(true); setOpen(true); }} onFocus={() => { setTyping(false); setOpen(true); }} onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false); if (e.key === 'Enter' && open && typing) { const f = quotedRows[0] || masterRows[0]; if (f) { e.preventDefault(); f.quote_id ? pick(f.supplier_name, { quote: f }) : pick(f.name, { supplier: f }); } } }}
        data-testid={testId} autoComplete="off" />
      {onEdit && current && <button type="button" className="absolute right-8 top-1/2 -translate-y-1/2 text-ink/40 hover:text-brand" title={`Edit ${current.name} (TRN, contact…)`} onMouseDown={(e) => e.preventDefault()} onClick={() => onEdit(current)} data-testid={`${testId}-edit`} aria-label="Edit supplier"><Pencil size={13} /></button>}
      <button type="button" className="absolute right-2 top-1/2 -translate-y-1/2 text-ink/40 hover:text-ink" onMouseDown={(e) => e.preventDefault()} onClick={() => { setTyping(false); setOpen((o) => !o); }} data-testid={`${testId}-toggle`} aria-label="Show suppliers"><ChevronDown size={14} /></button>
      {open && (quotedRows.length > 0 || masterRows.length > 0) && (
        <div className="absolute z-30 mt-1 w-full max-h-64 overflow-auto rounded-xl border border-ink/10 bg-white shadow-lg text-[13px]" data-testid={`${testId}-list`}>
          {quotedRows.length > 0 && <div className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wider text-ink/45">Quoted on this request</div>}
          {quotedRows.map((r) => (
            <button type="button" key={r.quote_id} className="w-full text-left px-3 py-1.5 hover:bg-brand-soft/60 flex items-center gap-2" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(r.supplier_name, { quote: r })} data-testid={`${testId}-quote-${r.quote_id}`}>
              <Trophy size={12} className={r.is_selected ? 'text-amber' : 'text-ink/30'} /><span className="flex-1 truncate font-semibold">{r.supplier_name}</span><AcceptBadge s={acc.find(r.supplier_id, r.supplier_name)} testId={`${testId}-quote-accept-${r.quote_id}`} /><span className="num text-ink/60">{money(r.total)}</span>{r.is_selected && <span className="pill bg-amber-soft text-amber">selected</span>}
            </button>))}
          {masterRows.length > 0 && <div className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wider text-ink/45">Supplier master</div>}
          {masterRows.map((s) => (
            <div key={s.supplier_id} className="flex items-center hover:bg-brand-soft/60">
              <button type="button" className="flex-1 min-w-0 text-left px-3 py-1.5 flex items-center gap-2" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(s.name, { supplier: s })} data-testid={`${testId}-sup-${s.supplier_id}`}>
                <Building2 size={12} className="text-ink/35" /><span className="flex-1 truncate">{s.name}</span><AcceptBadge s={acc.find(s.supplier_id, s.name)} testId={`${testId}-sup-accept-${s.supplier_id}`} />{s.trn && <span className="text-[11px] text-ink/40 num">TRN {s.trn}</span>}{s.code && <span className="text-[11px] text-ink/40">{s.code}</span>}
              </button>
              {onEdit && <button type="button" className="px-2 py-1.5 text-ink/35 hover:text-brand" title="Edit supplier" onMouseDown={(e) => e.preventDefault()} onClick={() => { setOpen(false); onEdit(s); }} data-testid={`${testId}-edit-${s.supplier_id}`} aria-label={`Edit ${s.name}`}><Pencil size={12} /></button>}
            </div>))}
        </div>
      )}
      <AcceptNote s={acc.find(current?.supplier_id, value)} testId={`${testId}-accept-note`} />
    </div>
  );
}
