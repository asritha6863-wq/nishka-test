import React, { useState } from 'react';
import { Save, RotateCcw } from 'lucide-react';
import { put } from '../api';
import { Card, Field, Input, Textarea, useToast, Notice } from '../ui';
import { Cur, DhText } from './Money.jsx';
import { rateInput, perAedFrom } from './CurrencyCard.jsx';

/* pt.544 — Procurement's own USD rate (start of every new import request) + payment-condition quick picks.
   SuperAdmin or the Finance team; empty = follow the Travel module's rate. pt.545 — no INR: imports are in USD only. */
const travelText = (per, cur = 'USD') => (!(per > 0) ? '' : cur === 'USD' ? `1 USD = ${(1 / per).toFixed(4)} AED` : `1 AED = ${Number(per).toFixed(2)} ${cur}`);
const formOf = (d) => ({ USD: rateInput('USD', d.fx_effective?.USD), INR: rateInput('INR', d.fx_effective?.INR), conds: (d.payment_conditions || []).join('\n') });

function RateBox({ cur, value, onChange, travel, disabled }) {
  const label = cur === 'USD' ? <span>1 <Cur cur={cur} /> {cur} = ? <Cur cur="AED" /> AED</span> : <span>1 <Cur cur="AED" /> AED = ? <Cur cur={cur} /> {cur}</span>;
  return (
    <Field label={label} hint={travel ? <span>Travel module: <DhText text={travel} /></span> : 'No Travel rate set'}>
      <Input type="number" min="0" step="any" value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled} data-testid={`settings-fx-${cur.toLowerCase()}`} />
    </Field>
  );
}

export function CurrencySettingsCard({ data, canEdit }) {
  const toast = useToast();
  const [d, setD] = useState(data);
  const [f, setF] = useState(() => formOf(data));
  const [busy, setBusy] = useState(false);
  const eff = d.fx_effective || {};
  const keep = (cur) => (String(f[cur]) === String(rateInput(cur, eff[cur])) ? eff[cur] : perAedFrom(cur, f[cur]));
  const send = async (body, ok) => {
    setBusy(true);
    try { const r = await put('/api/procurement/settings/fx', body); setD(r); setF(formOf(r)); toast(ok, 'success'); }
    catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); }
  };
  const save = () => {
    const usd = keep('USD');
    const inr = keep('INR');   // pt.556 — rupee bills
    if (!(usd > 0)) { toast('Type the USD rate as a positive number', 'error'); return; }
    if (!(inr > 0)) { toast('Type the INR rate as a positive number', 'error'); return; }
    const conds = f.conds.split('\n').map((x) => x.trim()).filter(Boolean);
    const body = {};
    const rates = { ...(usd !== eff.USD ? { USD: usd } : {}), ...(inr !== eff.INR ? { INR: inr } : {}) };
    if (Object.keys(rates).length) body.fx_per_aed = rates;
    if (conds.join('\n') !== (d.payment_conditions || []).join('\n')) body.payment_conditions = conds;
    if (!Object.keys(body).length) { toast('Nothing changed', 'info'); return; }
    send(body, 'Currency settings saved — new import requests start with this rate');
  };
  return (
    <Card title="Currencies & payment conditions" className="rise rise-1" testId="settings-fx"
      right={canEdit && <button className="btn-primary btn-sm" disabled={busy} onClick={save} data-testid="settings-fx-save"><Save size={14} /> Save</button>}>
      <div className="text-[12.5px] text-ink/60 mb-3" data-testid="settings-fx-source">
        Local purchases are in <b>AED</b>; imports (India included) are in <b>USD</b> only; bills can also be in <b>INR</b> (Indian agencies billing in rupees). These rates fill the rate box on a new import request — the buyer can change it for that one request, and every request keeps the rate it was raised with (approval limits and budgets use its AED value). {d.fx_from_travel ? <b className="text-sky">Now following the Travel module's rate.</b> : <b className="text-brand-deep">Procurement's own rate is in use.</b>}
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        <RateBox cur="USD" value={f.USD} onChange={(v) => setF({ ...f, USD: v })} travel={travelText(d.fx_travel?.USD)} disabled={!canEdit || busy} />
        <RateBox cur="INR" value={f.INR} onChange={(v) => setF({ ...f, INR: v })} travel={travelText(d.fx_travel?.INR, 'INR')} disabled={!canEdit || busy} />
      </div>
      {canEdit && !d.fx_from_travel && (
        <button className="btn-ghost btn-sm mt-3" disabled={busy} onClick={() => send({ use_travel: true }, 'Rates now follow the Travel module')} data-testid="settings-fx-use-travel"><RotateCcw size={13} /> Follow the Travel module's rate again</button>
      )}
      <Field label="Payment conditions (one per line)" className="mt-4" hint="Quick picks on the request form and the PO — the buyer can still type their own. Printed on the PO PDF.">
        <Textarea rows={4} value={f.conds} onChange={(e) => setF({ ...f, conds: e.target.value })} disabled={!canEdit || busy} data-testid="settings-paycond" />
      </Field>
      {!canEdit && <div className="mt-3"><Notice tone="info" testId="settings-fx-readonly">Only SuperAdmin or the Finance team can change the company rate.</Notice></div>}
    </Card>
  );
}
