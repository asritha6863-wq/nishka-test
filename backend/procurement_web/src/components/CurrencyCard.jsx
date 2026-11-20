import React, { useEffect } from 'react';
import { Field, Input } from '../ui';
import { Cur, CUR_NAME, DhText, fmt2 } from './Money.jsx';

/* pt.544 — the rate is typed the way Travel shows it: 1 USD = ? AED. Stored as units per 1 AED.
   pt.545 — local purchases in AED, imports (India too) in USD only — no INR. */
const KIND = { AED: 'Local purchase', USD: 'Import' };
export const rateInput = (cur, perAed) => (!perAed ? '' : cur === 'USD' ? (1 / perAed).toFixed(4) : String(Number(perAed)));
export const perAedFrom = (cur, typed) => { const v = Number(typed || 0); if (!(v > 0)) return null; return cur === 'USD' ? 1 / v : v; };
export const toAed = (amount, cur, perAed) => (cur === 'AED' ? Number(amount || 0) : perAed > 0 ? Number(amount || 0) / perAed : 0);
/** Units per 1 AED for the form — the exact stored / company rate while the typed box still shows it (no rounding drift), else the typed rate */
export const perAedOf = (f) => {
  const cur = f.currency || 'AED';
  if (cur === 'AED') return 1;
  if (f.fx_keep && String(f.fx_rate) === String(f.fx_keep_typed)) return f.fx_keep;
  return perAedFrom(cur, f.fx_rate);
};

function RateField({ cur, value, onChange, company }) {
  const label = cur === 'USD' ? <span>1 <Cur cur={cur} /> {cur} = ? <Cur cur="AED" /> AED</span> : <span>1 <Cur cur="AED" /> AED = ? <Cur cur={cur} /> {cur}</span>;   // pt.556 — INR typed as rupees per dirham
  return (
    <Field label={label} hint={company ? <span data-testid="pr-fx-company">Company rate <DhText text={company} /> — change it for this request only</span> : 'No company rate set yet — type the rate'}>
      <Input type="number" min="0" step="any" value={value} onChange={(e) => onChange(e.target.value)} data-testid="pr-fx-rate" />
    </Field>
  );
}

function ConditionField({ value, onChange, picks }) {
  return (
    <Field label="Payment condition" hint="Printed on the PO — pick one or type your own" className="sm:col-span-2">
      <Input list="pr-paycond-list" value={value} onChange={(e) => onChange(e.target.value)} placeholder="e.g. Advance payment prior to delivery" data-testid="pr-payment-condition" />
      <datalist id="pr-paycond-list">{picks.map((p) => <option key={p} value={p} />)}</datalist>
      <div className="flex flex-wrap gap-1.5 mt-2" data-testid="pr-paycond-chips">
        {picks.map((p, i) => <button key={p} type="button" onClick={() => onChange(value === p ? '' : p)} data-testid={`pr-paycond-${i}`}
          className={`pill !py-1 border transition-colors ${value === p ? 'bg-ink text-white border-ink' : 'bg-white border-ink/10 text-ink/60 hover:border-ink/30'}`}>{p}</button>)}
      </div>
    </Field>
  );
}

/** form patch for picking a currency (company rate pre-filled) — also used when a scanned bill names its currency (pt.555) */
export const currencyPatch = (c, lk) => {
  const per = c === 'AED' ? null : (lk.fx_per_aed || {})[c] || null;
  const typed = c === 'AED' ? '' : rateInput(c, per);
  return { currency: c, fx_rate: typed, fx_keep: per, fx_keep_typed: typed, vat_applies: c === 'AED' };
};

/** Currency · rate · VAT on/off · payment condition for a purchase request (billMode: currency + rate only). `total` is in the request currency. */
export default function CurrencyCard({ form, setForm, lk, total, billMode = false }) {
  const cur = form.currency || 'AED';
  const company = cur !== 'AED' ? (lk.fx_text || {})[cur] : '';
  const perAed = perAedOf(form);
  const pick = (c) => setForm((f) => ({ ...f, ...currencyPatch(c, lk) }));
  // lookups still loading when Import was picked → fill the company rate once it arrives (never over a typed rate)
  const companyPer = cur !== 'AED' ? (lk.fx_per_aed || {})[cur] : null;
  useEffect(() => {
    if (companyPer && !form.fx_rate) setForm((f) => ({ ...f, fx_rate: rateInput(cur, companyPer), fx_keep: companyPer, fx_keep_typed: rateInput(cur, companyPer) }));
  }, [companyPer]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="grid sm:grid-cols-2 gap-4" data-testid="pr-currency-card">
      <Field label={billMode ? 'Bill currency' : 'Local or import'} className="sm:col-span-2" hint={billMode ? 'The currency printed on the bill (AED, US Dollars or Indian Rupees) — it is paid in that currency; approvals and budgets use the AED value.' : 'Local purchases are in AED. Imports — India included — are in US Dollars only.'}>
        <div className="flex flex-wrap gap-2">{(billMode ? lk.bill_currencies || ['AED', 'USD', 'INR'] : lk.currencies || ['AED', 'USD']).map((c) => (
          <button key={c} type="button" onClick={() => pick(c)} aria-pressed={cur === c} data-testid={`pr-currency-${c}`}
            className={`pill !py-1.5 !px-3 border inline-flex items-center gap-1.5 transition-colors ${cur === c ? 'bg-brand text-white border-transparent' : 'bg-white border-ink/10 text-ink/70 hover:border-ink/30'}`}>
            {billMode ? c : KIND[c] || c} · <Cur cur={c} /> {CUR_NAME[c]}
          </button>))}</div>
      </Field>
      {cur !== 'AED' && <RateField cur={cur} value={form.fx_rate} company={company} onChange={(v) => setForm((f) => ({ ...f, fx_rate: v }))} />}
      {cur !== 'AED' && (
        <div className="rounded-xl bg-paper px-3 py-2 text-[12.5px] self-end" data-testid="pr-fx-aed-value">
          <div className="text-ink/50">AED value (used for approval limits and budgets)</div>
          <div className="num font-extrabold text-[15px]"><Cur cur="AED" />{fmt2(toAed(total, cur, perAed))}</div>
        </div>
      )}
      {!billMode && <label className="flex items-start gap-2 text-[13px] font-semibold cursor-pointer sm:col-span-2" data-testid="pr-vat-label">
        <input type="checkbox" className="mt-0.5" checked={!!form.vat_applies} onChange={(e) => setForm((f) => ({ ...f, vat_applies: e.target.checked }))} data-testid="pr-vat-applies" />
        <span>Add VAT ({lk.vat_pct ?? 5}%) on the quotation and PO<span className="block text-[11.5px] text-ink/50 font-normal">{cur === 'AED' ? 'Normal for local purchases.' : 'Usually off for imports — VAT is paid at customs instead.'}</span></span>
      </label>}
      {!billMode && <ConditionField value={form.payment_condition || ''} onChange={(v) => setForm((f) => ({ ...f, payment_condition: v }))} picks={lk.payment_conditions || []} />}
    </div>
  );
}
