import React from 'react';
import { Field, Input } from '../ui';

/* pt.544 — per line: price for one piece vs the whole line · gross / net weight (gold & diamond stock only) */
export function PriceMode({ line, onChange, testId }) {
  const opts = [[false, 'Price per piece'], [true, 'Total for the line']];
  return (
    <div className="inline-flex rounded-lg border border-ink/10 bg-white p-0.5" role="group" data-testid={testId}>
      {opts.map(([v, label]) => (
        <button key={label} type="button" onClick={() => onChange({ price_is_total: v })} aria-pressed={!!line.price_is_total === v} data-testid={`${testId}-${v ? 'total' : 'unit'}`}
          className={`px-2.5 py-1 rounded-md text-[11.5px] font-bold transition-colors ${!!line.price_is_total === v ? 'bg-ink text-white' : 'text-ink/55 hover:text-ink'}`}>{label}</button>
      ))}
    </div>
  );
}

export function Weights({ line, onChange, i }) {
  const bad = line.gross_weight !== '' && line.net_weight !== '' && line.gross_weight != null && line.net_weight != null && Number(line.net_weight) > Number(line.gross_weight);
  return (
    <>
      <Field label="Gross wt. (g)" className="col-span-6 sm:col-span-2"><Input type="number" min="0" step="any" value={line.gross_weight ?? ''} onChange={(e) => onChange({ gross_weight: e.target.value })} data-testid={`pr-line-gross-${i}`} /></Field>
      <Field label="Net wt. (g)" className="col-span-6 sm:col-span-2"><Input type="number" min="0" step="any" value={line.net_weight ?? ''} onChange={(e) => onChange({ net_weight: e.target.value })} data-testid={`pr-line-net-${i}`} /></Field>
      {bad && <div className="col-span-12 -mt-1 text-[11px] text-rust font-semibold" data-testid={`pr-line-weight-error-${i}`}>Net weight cannot be more than gross weight</div>}
    </>
  );
}

/** Line total in the request currency, whichever way the price was typed */
export const lineTotal = (l) => (l.price_is_total ? Number(l.est_unit_price || 0) : Number(l.qty || 0) * Number(l.est_unit_price || 0));
const num = (v) => (v === '' || v == null ? null : Number(v));
/** Body fields for the API: whole-line prices go as line_total; weights only on gold / diamond requests */
export const linePayload = (l, withWeights) => ({
  ...l, item_id: l.item_id || null, qty: Number(l.qty), est_unit_price: l.price_is_total ? 0 : Number(l.est_unit_price || 0), price_is_total: !!l.price_is_total,
  line_total: l.price_is_total ? Number(l.est_unit_price || 0) : null, gross_weight: withWeights ? num(l.gross_weight) : null, net_weight: withWeights ? num(l.net_weight) : null,
});
