/* pt.353 — Travel settings: who is who · re-approval limits · exchange rates · option mode · SLAs · policy · vendors · delegates */
import React, { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { get, put } from '../api';
import { Card, PageHeader, Spinner, Field, Input, Select, Notice, useAsync, useToast } from '../ui';
import { Cur, CUR_NAME } from '../components/Money';
import { TravelSubnav, useTravel } from './shared';

const CUR = ['AED', 'INR', 'USD'];
const ids = (s) => String(s || '').split(/[,\s]+/).map((x) => x.trim()).filter(Boolean);

export default function TravelSettings() {
  const toast = useToast();
  const { reload: reloadMe } = useTravel();
  const { data, loading, reload } = useAsync(() => get('/api/travel/settings'), []);
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setF({ ...data, _ops: data.operations_head_ids.join(', '), _desk: data.travel_desk_ids.join(', '), _acc: data.accounts_ids.join(', '), _fin: data.finance_head_ids.join(', '), _usd_aed: data.fx_per_aed?.USD ? (1 / data.fx_per_aed.USD).toFixed(4) : '3.67' }); }, [data]);
  if (loading || !f) return <Spinner />;
  const ro = !data.can_edit;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const setMap = (m, k) => (e) => setF({ ...f, [m]: { ...f[m], [k]: e.target.value } });
  const save = async () => {
    setBusy(true);
    try {
      const body = { operations_head_ids: ids(f._ops), travel_desk_ids: ids(f._desk), accounts_ids: ids(f._acc), finance_head_ids: ids(f._fin),
        reapproval_limits: Object.fromEntries(CUR.map((c) => [c, Number(f.reapproval_limits[c] || 0)])), hotel_cap_per_night: Object.fromEntries(CUR.map((c) => [c, Number(f.hotel_cap_per_night[c] || 0)])),
        per_diem_daily: Object.fromEntries(CUR.map((c) => [c, Number(f.per_diem_daily[c] || 0)])),
        fx_per_aed: { INR: Number(f.fx_per_aed.INR || 0), USD: Number(f._usd_aed) > 0 ? 1 / Number(f._usd_aed) : 0 },
        option_mode: f.option_mode, quote_validity_days: Number(f.quote_validity_days), sla_approver_hours: Number(f.sla_approver_hours), sla_desk_hours: Number(f.sla_desk_hours), passport_warn_months: Number(f.passport_warn_months), min_advance_days: Number(f.min_advance_days), passport_nudge_repeat_days: Number(f.passport_nudge_repeat_days || 7), passport_nudge_enabled: !!f.passport_nudge_enabled,
        class_by_grade: f.class_by_grade, desk_contact: f.desk_contact, vendors: f.vendors, delegates: f.delegates, notify_whatsapp: !!f.notify_whatsapp, notify_email: !!f.notify_email };
      await put('/api/travel/settings', body);
      toast('Travel settings saved', 'success'); reload(); reloadMe();
    } catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  const people = (k, label, hint) => <Field label={label} hint={hint}><Input value={f[k]} onChange={set(k)} disabled={ro} placeholder="employee IDs, comma separated" data-testid={`ts-${k.slice(1)}`} /><div className="text-[11.5px] text-ink/50 mt-1">{(data.people?.[{ _ops: 'operations_head_ids', _desk: 'travel_desk_ids', _acc: 'accounts_ids', _fin: 'finance_head_ids' }[k]] || []).map((p) => p.name).join(' · ') || '—'}</div></Field>;
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Travel settings" sub="Approval matrix, limits, currencies and policy — changes apply immediately." actions={!ro && <button className="btn-primary" onClick={save} disabled={busy} data-testid="ts-save">{busy ? 'Saving…' : 'Save settings'}</button>} />
      {ro && <div className="mb-4"><Notice tone="info" testId="ts-readonly">Read-only — only admins or the Operations Head can change these.</Notice></div>}
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Who is who" testId="ts-people">
          <div className="grid gap-3">
            {people('_ops', 'Operations Head (second approval)')}
            {people('_desk', 'Travel desk (one queue for UAE + India)')}
            {people('_acc', 'Accounts — bill verification')}
            {people('_fin', 'Finance head (sees bills, clears payment)')}
            <Field label="Travel desk contact shown on itineraries"><Input value={f.desk_contact || ''} onChange={set('desk_contact')} disabled={ro} placeholder="Amina · +971 …" data-testid="ts-desk-contact" /></Field>
          </div>
        </Card>
        <Card title="Limits, currencies & modes" testId="ts-limits">
          <div className="grid sm:grid-cols-3 gap-3">
            {CUR.map((c) => <Field key={c} label={<span>Re-approval above <Cur cur={c} /> ({CUR_NAME[c]})</span>}><Input type="number" value={f.reapproval_limits[c]} onChange={setMap('reapproval_limits', c)} disabled={ro} data-testid={`ts-limit-${c}`} /></Field>)}
            <Field label={<span>1 <Cur cur="AED" /> = ? <Cur cur="INR" /></span>}><Input type="number" step="0.0001" value={f.fx_per_aed.INR} onChange={setMap('fx_per_aed', 'INR')} disabled={ro} data-testid="ts-fx-inr" /></Field>
            <Field label={<span>1 <Cur cur="USD" /> = ? <Cur cur="AED" /></span>}><Input type="number" step="0.0001" value={f._usd_aed} onChange={set('_usd_aed')} disabled={ro} data-testid="ts-fx-usd" /></Field>
            <Field label="Reporting currency"><div className="input bg-paper-2"><Cur cur="AED" /> {CUR_NAME.AED}</div></Field>
            <Field label="Options mode"><Select value={f.option_mode} onChange={set('option_mode')} disabled={ro} data-testid="ts-option-mode"><option value="three">3-option · requester compares</option><option value="single">Single quote · requester confirms</option></Select></Field>
            <Field label="Quote validity (days)"><Input type="number" value={f.quote_validity_days} onChange={set('quote_validity_days')} disabled={ro} data-testid="ts-quote-days" /></Field>
            <Field label="Min. advance booking (days)"><Input type="number" value={f.min_advance_days} onChange={set('min_advance_days')} disabled={ro} data-testid="ts-min-advance" /></Field>
            <Field label="Approver SLA (hours)"><Input type="number" value={f.sla_approver_hours} onChange={set('sla_approver_hours')} disabled={ro} data-testid="ts-sla-approver" /></Field>
            <Field label="Travel desk SLA (hours)"><Input type="number" value={f.sla_desk_hours} onChange={set('sla_desk_hours')} disabled={ro} data-testid="ts-sla-desk" /></Field>
            <Field label="Passport / visa warning (months before expiry)"><Input type="number" value={f.passport_warn_months} onChange={set('passport_warn_months')} disabled={ro} data-testid="ts-passport-months" /></Field>
            <Field label="Expiry nudge repeats every (days)" hint="Traveler + line manager + travel desk, WhatsApp / e-mail / in-app, until the passport details are fixed"><Input type="number" value={f.passport_nudge_repeat_days ?? 7} onChange={set('passport_nudge_repeat_days')} disabled={ro} data-testid="ts-nudge-days" /></Field>
            <Field label="Expiry nudges"><label className="flex items-center gap-2 input"><input type="checkbox" checked={f.passport_nudge_enabled !== false} onChange={set('passport_nudge_enabled')} disabled={ro} data-testid="ts-nudge-enabled" /> Send passport / visa expiry nudges</label></Field>
          </div>
          <div className="flex flex-wrap gap-4 mt-3 text-[13px]">
            <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.notify_whatsapp} onChange={set('notify_whatsapp')} disabled={ro} data-testid="ts-notify-wa" /> WhatsApp alerts</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.notify_email} onChange={set('notify_email')} disabled={ro} data-testid="ts-notify-email" /> E-mail alerts</label>
          </div>
        </Card>
        <Card title="Travel policy" testId="ts-policy">
          <div className="label">Flight class allowed by grade (first letter of the grade)</div>
          <div className="grid grid-cols-5 gap-2 mb-3">
            {['A', 'B', 'C', 'D', 'E'].map((g) => <Field key={g} label={`Grade ${g}`}><Select value={f.class_by_grade[g] || 'economy'} onChange={setMap('class_by_grade', g)} disabled={ro} data-testid={`ts-class-${g}`}><option value="economy">Economy</option><option value="premium_economy">Premium eco.</option><option value="business">Business</option><option value="first">First</option></Select></Field>)}
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
            {CUR.map((c) => <Field key={c} label={<span>Hotel cap / night <Cur cur={c} /> ({CUR_NAME[c]})</span>}><Input type="number" value={f.hotel_cap_per_night[c]} onChange={setMap('hotel_cap_per_night', c)} disabled={ro} data-testid={`ts-hotel-cap-${c}`} /></Field>)}
            {CUR.map((c) => <Field key={c} label={<span>Per diem / day <Cur cur={c} /> ({CUR_NAME[c]})</span>}><Input type="number" value={f.per_diem_daily[c]} onChange={setMap('per_diem_daily', c)} disabled={ro} data-testid={`ts-per-diem-${c}`} /></Field>)}
          </div>
          <div className="text-[11.5px] text-ink/50 mt-2">A selection above the class or hotel cap goes back to the Operations Head for re-approval — nothing is blocked.</div>
        </Card>
        <Card title="Vendors & delegates" testId="ts-vendors">
          <div className="label">Preferred agencies / airlines / hotels</div>
          {(f.vendors || []).map((v, i) => (
            <div key={i} className="grid grid-cols-[1fr_110px_1fr_90px_32px] gap-2 mb-1 items-center">
              <Input value={v.name} onChange={(e) => setF({ ...f, vendors: f.vendors.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} disabled={ro} placeholder="Name" data-testid={`ts-vendor-${i}-name`} />
              <Select value={v.type || 'agency'} onChange={(e) => setF({ ...f, vendors: f.vendors.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)) })} disabled={ro}><option value="agency">Agency</option><option value="airline">Airline</option><option value="hotel">Hotel</option></Select>
              <Input value={v.contact || ''} onChange={(e) => setF({ ...f, vendors: f.vendors.map((x, j) => (j === i ? { ...x, contact: e.target.value } : x)) })} disabled={ro} placeholder="Contact" />
              <Select value={v.country || ''} onChange={(e) => setF({ ...f, vendors: f.vendors.map((x, j) => (j === i ? { ...x, country: e.target.value } : x)) })} disabled={ro}><option value="">Both</option><option>UAE</option><option>India</option></Select>
              {!ro && <button className="p-1 rounded hover:bg-rust-soft text-rust" onClick={() => setF({ ...f, vendors: f.vendors.filter((_, j) => j !== i) })}><Trash2 size={13} /></button>}
            </div>
          ))}
          {!ro && <button className="btn-ghost btn-sm mt-1" onClick={() => setF({ ...f, vendors: [...(f.vendors || []), { name: '', type: 'agency', contact: '', country: '' }] })} data-testid="ts-vendor-add"><Plus size={13} /> Add vendor</button>}
          <div className="label mt-4">Approval delegation (when an approver is on leave)</div>
          {(f.delegates || []).map((d, i) => (
            <div key={i} className="grid grid-cols-[1fr_1fr_1fr_32px] gap-2 mb-1 items-center">
              <Input value={d.for} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, for: e.target.value } : x)) })} disabled={ro} placeholder="Approver ID" data-testid={`ts-delegate-${i}-for`} />
              <Input value={d.to} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, to: e.target.value } : x)) })} disabled={ro} placeholder="Delegate ID" data-testid={`ts-delegate-${i}-to`} />
              <Input type="date" value={d.until || ''} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, until: e.target.value } : x)) })} disabled={ro} />
              {!ro && <button className="p-1 rounded hover:bg-rust-soft text-rust" onClick={() => setF({ ...f, delegates: f.delegates.filter((_, j) => j !== i) })}><Trash2 size={13} /></button>}
            </div>
          ))}
          {!ro && <button className="btn-ghost btn-sm mt-1" onClick={() => setF({ ...f, delegates: [...(f.delegates || []), { for: '', to: '', until: '' }] })} data-testid="ts-delegate-add"><Plus size={13} /> Add delegate</button>}
        </Card>
      </div>
    </>
  );
}
