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
/** Body fields for the API: whole-line prices go as line_total; weights only on gold / diamond requests; ornament type on Diamond Ornaments */
export const linePayload = (l, withWeights, withOrnaments) => ({
  ...l, ornament_manual: undefined, ornament_type: withOrnaments ? (l.ornament_type || null) : null, ornament_other: withOrnaments && l.ornament_type === 'other' ? String(l.ornament_other || '').trim() : null,
  item_id: l.item_id || null, qty: Number(l.qty), est_unit_price: l.price_is_total ? 0 : Number(l.est_unit_price || 0), price_is_total: !!l.price_is_total,
  line_total: l.price_is_total ? Number(l.est_unit_price || 0) : null, gross_weight: withWeights ? num(l.gross_weight) : null, net_weight: withWeights ? num(l.net_weight) : null,
});

/* pt.552 — Diamond Ornaments requests: every line says which ornament it is (one PO can mix gold, studded / diamond, silver, platinum, other) */
const GUESS_ORDER = ['platinum', 'silver', 'studded', 'gold'];
export const guessOrnament = (text, types) => {
  const words = new Set((String(text || '').toLowerCase().match(/[a-z0-9]+/g) || []).flatMap((w) => (w.endsWith('s') ? [w, w.slice(0, -1)] : [w])));
  const of = Object.fromEntries((types || []).map((t) => [t.key, t.words || []]));
  return GUESS_ORDER.find((k) => (of[k] || []).some((w) => words.has(w))) || '';
};
export const ornamentMissing = (l) => !l.ornament_type || (l.ornament_type === 'other' && !String(l.ornament_other || '').trim());

export function OrnamentPick({ line, types, onChange, i }) {
  return (
    <div className="col-span-12" data-testid={`pr-line-ornament-${i}`}>
      <div className="label">Ornament type</div>
      <div className="flex flex-wrap items-center gap-1.5">
        {(types || []).map((t) => {
          const on = line.ornament_type === t.key;
          return (
            <button key={t.key} type="button" onClick={() => onChange({ ornament_type: t.key, ornament_manual: true })} aria-pressed={on} data-testid={`pr-line-ornament-${i}-${t.key}`}
              className={`pill !py-1 border transition-colors ${on ? 'bg-[#8A6A12] text-white border-[#8A6A12]' : 'bg-white border-ink/10 text-ink/60 hover:border-ink/30'}`}>{t.label}</button>
          );
        })}
        {line.ornament_type === 'other' && (
          <Input className="!w-56 !py-1.5" value={line.ornament_other || ''} onChange={(e) => onChange({ ornament_other: e.target.value })} placeholder="Type it, e.g. Polki, Precious" maxLength={60} autoFocus data-testid={`pr-line-ornament-other-${i}`} />
        )}
        {ornamentMissing(line) && <span className="text-[11px] text-rust font-semibold" data-testid={`pr-line-ornament-missing-${i}`}>{line.ornament_type === 'other' ? 'type the ornament type' : 'pick one'}</span>}
      </div>
    </div>
  );
}

export const OrnamentTag = ({ text, testId }) => (text ? <span className="pill !py-0 ml-2 bg-[#FBF3DC] text-[#8A6A12] text-[10.5px]" data-testid={testId}>{text}</span> : null);

/* pt.552 — company seal on the PO (Yes / No, starts at Yes) */
export function SealChoice({ value, onChange, testId, disabled, hint }) {
  return (
    <div className="flex flex-wrap items-center gap-3" data-testid={testId}>
      <span className="text-[13px] font-semibold">Company seal needed?</span>
      <div className="inline-flex rounded-lg border border-ink/10 bg-white p-0.5" role="group">
        {[[true, 'Yes'], [false, 'No']].map(([v, label]) => (
          <button key={label} type="button" disabled={disabled} onClick={() => onChange(v)} aria-pressed={value === v} data-testid={`${testId}-${v ? 'yes' : 'no'}`}
            className={`px-3 py-1 rounded-md text-[12px] font-bold transition-colors disabled:opacity-50 ${value === v ? 'bg-ink text-white' : 'text-ink/55 hover:text-ink'}`}>{label}</button>
        ))}
      </div>
      <span className="text-[11.5px] text-ink/50" data-testid={`${testId}-hint`}>{hint || (value ? 'The round Nishka seal is stamped over the signature boxes on the PO.' : 'The PO prints without the seal.')}</span>
    </div>
  );
}
