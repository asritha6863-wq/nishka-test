/* pt.353 — Travel settings: who is who · re-approval limits · exchange rates · option mode · SLAs · policy · vendors · delegates */
import React, { useEffect, useState } from 'react';
import { Plus, Trash2, Eye, Send, Copy, Mail } from 'lucide-react';
import { get, put, post } from '../api';
import { Card, PageHeader, Spinner, Field, Input, Select, Notice, useAsync, useToast } from '../ui';
import { Cur, CUR_NAME, DhText } from '../components/Money';
import { TravelSubnav, useTravel } from './shared';
import { PeopleSelect } from './parts/PeopleSelect';
import { OcrUsageCard } from './parts/OcrUsageCard';
import { QuoteInboxCard } from './parts/QuoteInboxCard';
import { DateInput } from '../components/DateInput';

/** pt.375 — add an agency / airline portal to the server-side catalog (enabled straight away; Save to keep) */
function PortalAdd({ onAdd, existing = [] }) {
  const toast = useToast();
  const [p, setP] = useState({ name: '', url: '', kind: 'other' });
  const ok = p.name.trim() && /^https?:\/\//.test(p.url.trim());
  const add = () => {
    if (!ok) return;
    const key = p.name.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || `p-${existing.length + 1}`;
    if (existing.some((x) => x.key === key)) { toast(`"${p.name.trim()}" is already in the list — remove it first to change its link`, 'error'); return; }
    onAdd({ key, name: p.name.trim(), url: p.url.trim(), kind: p.kind }); setP({ name: '', url: '', kind: 'other' });
  };
  return (
    <div className="grid grid-cols-[1fr_2fr_auto_auto] gap-2 mb-2 items-center" data-testid="ts-portal-add">
      <Input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} placeholder="Agency / airline name" data-testid="ts-portal-name" />
      <Input value={p.url} onChange={(e) => setP({ ...p, url: e.target.value })} placeholder="https://b2b.agency.com/login" data-testid="ts-portal-url" />
      <Select value={p.kind} onChange={(e) => setP({ ...p, kind: e.target.value })} data-testid="ts-portal-kind"><option value="flight">Flights</option><option value="hotel">Hotels</option><option value="other">Both / other</option></Select>
      <button type="button" className="btn-ghost btn-sm" disabled={!ok} onClick={add} data-testid="ts-portal-add-btn"><Plus size={13} /> Add to list</button>
    </div>
  );
}

const CUR = ['AED', 'INR', 'USD'];
const ids = (arr) => (arr || []).map((p) => String(p.employee_id || '').trim()).filter(Boolean);
const PEOPLE_KEY = { _access: 'settings_access_ids', _ops: 'operations_head_ids', _desk: 'travel_desk_ids', _acc: 'accounts_ids', _fin: 'finance_head_ids', _digest: 'digest_recipient_ids', _hotelalert: 'hotel_reply_alert_ids' };
const peopleOf = (data, k) => (data.people?.[PEOPLE_KEY[k]] || []).map((p) => ({ ...p }));

export default function TravelSettings() {
  const toast = useToast();
  const { reload: reloadMe } = useTravel();
  const { data, loading, reload, error } = useAsync(() => get('/api/travel/settings'), []);
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const [digest, setDigest] = useState(null);
  const [digestBusy, setDigestBusy] = useState(false);
  useEffect(() => { if (data) setF({ ...data, _access: peopleOf(data, '_access'), _ops: peopleOf(data, '_ops'), _desk: peopleOf(data, '_desk'), _acc: peopleOf(data, '_acc'), _fin: peopleOf(data, '_fin'), _digest: peopleOf(data, '_digest'), _hotelalert: peopleOf(data, '_hotelalert'), _usd_aed: data.fx_per_aed?.USD ? (1 / data.fx_per_aed.USD).toFixed(4) : '3.67', rules: (data.policy_rules_effective || []).map((r) => ({ ...r })) }); }, [data]);
  if (error) return <><TravelSubnav /><div className="mt-4"><Notice tone="warn" testId="ts-locked">{error.detail || 'Travel settings are not open for you'}</Notice></div></>;
  if (loading || !f) return <Spinner />;
  const ro = !data.can_edit;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const setMap = (m, k) => (e) => setF({ ...f, [m]: { ...f[m], [k]: e.target.value } });
  const save = async () => {
    setBusy(true);
    try {
      const body = { ...(data.can_grant ? { settings_access_ids: ids(f._access) } : {}), operations_head_ids: ids(f._ops), travel_desk_ids: ids(f._desk), accounts_ids: ids(f._acc), finance_head_ids: ids(f._fin),
        reapproval_limits: Object.fromEntries(CUR.map((c) => [c, Number(f.reapproval_limits[c] || 0)])), hotel_cap_per_night: Object.fromEntries(CUR.map((c) => [c, Number(f.hotel_cap_per_night[c] || 0)])),
        per_diem_daily: Object.fromEntries(CUR.map((c) => [c, Number(f.per_diem_daily[c] || 0)])),
        fx_per_aed: { INR: Number(f.fx_per_aed.INR || 0), USD: Number(f._usd_aed) > 0 ? 1 / Number(f._usd_aed) : 0 },
        option_mode: f.option_mode, quote_validity_days: Number(f.quote_validity_days), sla_approver_hours: Number(f.sla_approver_hours), sla_desk_hours: Number(f.sla_desk_hours), passport_warn_months: Number(f.passport_warn_months), min_advance_days: Number(f.min_advance_days), passport_nudge_repeat_days: Number(f.passport_nudge_repeat_days || 7), passport_nudge_enabled: !!f.passport_nudge_enabled,
        class_by_grade: f.class_by_grade, desk_contact: f.desk_contact, hotel_accounts_email: f.hotel_accounts_email || '', checkin_reminder_enabled: f.checkin_reminder_enabled !== false, checkin_reminder_hour: Number(f.checkin_reminder_hour || 10), checkout_reminder_enabled: f.checkout_reminder_enabled !== false, checkout_reminder_hour: Number(f.checkout_reminder_hour || 9), reply_nudge_enabled: f.reply_nudge_enabled !== false, reply_nudge_hours: Number(f.reply_nudge_hours || 3), emergency_contact: f.emergency_contact || '', vendors: f.vendors, desk_links: (f.desk_links || []).filter((l) => l.name && l.url), desk_links_enabled: f.desk_links_enabled || [], ...(Array.isArray(f.portal_catalog) ? { portal_catalog: f.portal_catalog } : {}), fare_watch_pct: Number(f.fare_watch_pct ?? 25), delegates: f.delegates, notify_whatsapp: !!f.notify_whatsapp, notify_email: !!f.notify_email, quick_confirm_enabled: f.quick_confirm_enabled !== false,
        policy_rules: (f.rules || []).map((r) => ({ key: r.key, enabled: r.enabled !== false, action: r.action, params: r.param ? { [r.param.name]: r.params?.[r.param.name] } : {} })),
        digest_enabled: f.digest_enabled !== false, digest_recipient_ids: ids(f._digest), hotel_reply_alert_ids: ids(f._hotelalert), digest_day: Number(f.digest_day || 1), digest_hour_uae: Number(f.digest_hour_uae ?? 9), desk_auto_assign: f.desk_auto_assign !== false };
      await put('/api/travel/settings', body);
      toast('Travel settings saved', 'success'); reload(); reloadMe();
    } catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  const setRule = (i, patch) => setF({ ...f, rules: f.rules.map((r, j) => (j === i ? { ...r, ...patch } : r)) });
  const runDigest = async (dry) => {
    if (!dry && !window.confirm('Send the travel spend digest for last month to the recipients now (WhatsApp + e-mail + in-app)?')) return;
    setDigestBusy(true);
    try { const r = await post('/api/travel/digest/run-now', { dry_run: dry }); setDigest(r); toast(dry ? 'Preview ready' : 'Digest sent', 'success'); }
    catch (e) { toast(e.detail || 'Could not run the digest', 'error'); } finally { setDigestBusy(false); }
  };
  const people = (k, label, hint) => <Field label={label} hint={hint}><PeopleSelect value={f[k]} onChange={(v) => setF({ ...f, [k]: v })} disabled={ro} testId={`ts-${k.slice(1)}`} /></Field>;
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Travel settings" sub="Approval matrix, limits, currencies and policy — changes apply immediately." actions={!ro && <button className="btn-primary" onClick={save} disabled={busy} data-testid="ts-save">{busy ? 'Saving…' : 'Save settings'}</button>} />
      {ro && <div className="mb-4"><Notice tone="info" testId="ts-readonly">Read-only — only admins, the Operations Head or people an admin names can change these.</Notice></div>}
      <Card title="Who can open Travel settings" testId="ts-access" className="mb-4">
        <div className="text-[12.5px] text-ink/60 mb-2">Admins and the Operations Head always can. Nobody else sees this page unless an admin adds them here{data.can_grant ? '' : ' (only admins can change this list)'}.</div>
        <PeopleSelect value={f._access} onChange={(v) => setF({ ...f, _access: v })} disabled={!data.can_grant} testId="ts-access" />
      </Card>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Who is who" testId="ts-people">
          <div className="grid gap-3">
            {people('_ops', 'Operations Head (second approval)')}
            {people('_desk', 'Travel desk (one queue for UAE + India)')}
            <Field label="Desk workload" hint="A trip that reaches the desk is handed to the member with the fewest active trips (ties → fewest urgent → order above). Anyone can still Take or hand it over."><label className="flex items-center gap-2 input"><input type="checkbox" checked={f.desk_auto_assign !== false} onChange={set('desk_auto_assign')} disabled={ro} data-testid="ts-desk-auto-assign" /> Auto-assign new desk trips to the lightest-loaded member</label></Field>
            {people('_acc', 'Accounts — bill verification')}
            {people('_hotelalert', 'Hotel & agency reply WhatsApp', "WhatsApp the moment a hotel's rate / booking reply or an agency's quote / e-ticket arrives. The trip's desk handler gets it too.")}
            {people('_fin', 'Finance head (sees bills, clears payment)')}
            <Field label="Travel desk contact shown on itineraries"><Input value={f.desk_contact || ''} onChange={set('desk_contact')} disabled={ro} placeholder="Amina · +971 …" data-testid="ts-desk-contact" /></Field>
            <Field label="Check-in WhatsApp to the guests (day before)" hint="Hotel, address, map pin, confirmation and who pays"><div className="flex gap-2"><Select value={f.checkin_reminder_enabled === false ? 'off' : 'on'} onChange={(e) => setF({ ...f, checkin_reminder_enabled: e.target.value === 'on' })} disabled={ro} data-testid="ts-checkin-enabled"><option value="on">On</option><option value="off">Off</option></Select><Select value={String(f.checkin_reminder_hour || 10)} onChange={set('checkin_reminder_hour')} disabled={ro || f.checkin_reminder_enabled === false} data-testid="ts-checkin-hour">{[8, 9, 10, 11, 12, 14, 16, 18, 20].map((h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00 UAE</option>)}</Select></div></Field>
            <Field label="Check-out WhatsApp (check-out morning)" hint="Check-out time, what is paid, keep the bill, 1-tap star rating"><div className="flex gap-2"><Select value={f.checkout_reminder_enabled === false ? 'off' : 'on'} onChange={(e) => setF({ ...f, checkout_reminder_enabled: e.target.value === 'on' })} disabled={ro} data-testid="ts-checkout-enabled"><option value="on">On</option><option value="off">Off</option></Select><Select value={String(f.checkout_reminder_hour || 9)} onChange={set('checkout_reminder_hour')} disabled={ro || f.checkout_reminder_enabled === false} data-testid="ts-checkout-hour">{[6, 7, 8, 9, 10, 11, 12].map((h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00 UAE</option>)}</Select></div></Field>
            <Field label="No-reply reminder (hotels & agencies)" hint="Silent for this many office hours (09:00–19:00 UAE, Mon–Sat) → WhatsApp to the people above + one polite reminder e-mail to the hotel / agency"><div className="flex gap-2"><Select value={f.reply_nudge_enabled === false ? 'off' : 'on'} onChange={(e) => setF({ ...f, reply_nudge_enabled: e.target.value === 'on' })} disabled={ro} data-testid="ts-reply-nudge-enabled"><option value="on">On</option><option value="off">Off</option></Select><Select value={String(f.reply_nudge_hours || 3)} onChange={set('reply_nudge_hours')} disabled={ro || f.reply_nudge_enabled === false} data-testid="ts-reply-nudge-hours">{[1, 2, 3, 4, 5, 6, 8, 10].map((h) => <option key={h} value={h}>{h} office hour{h > 1 ? 's' : ''}</option>)}</Select></div></Field>
            <Field label="Nishka Accounts e-mail for hotel bills" hint="Copied on hotel booking requests; hotels billing after the stay send their invoice here. Blank = the Accounts people above."><Input value={f.hotel_accounts_email || ''} onChange={set('hotel_accounts_email')} disabled={ro} placeholder="accounts@nishkajewellery.com" data-testid="ts-hotel-accounts-email" /></Field>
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
            <Field label="Fare watch (% above what we paid before)" hint="Flags a typed fare more than this % above the typical fare we paid on the same route & cabin; the Ops Head is told when such options are sent. 0 = off"><Input type="number" min="0" max="200" value={f.fare_watch_pct ?? 25} onChange={set('fare_watch_pct')} disabled={ro} data-testid="ts-fare-watch" /></Field>
          </div>
          <div className="flex flex-wrap gap-4 mt-3 text-[13px]">
            <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.notify_whatsapp} onChange={set('notify_whatsapp')} disabled={ro} data-testid="ts-notify-wa" /> WhatsApp alerts</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.notify_email} onChange={set('notify_email')} disabled={ro} data-testid="ts-notify-email" /> E-mail alerts</label>
            <label className="flex items-center gap-2" title="Single-quote recommendations carry a public, single-use confirm link (valid until the quote expires, max 7 days) so the traveler can accept from the WhatsApp / e-mail message without signing in"><input type="checkbox" checked={f.quick_confirm_enabled !== false} onChange={set('quick_confirm_enabled')} disabled={ro} data-testid="ts-quick-confirm" /> One-tap confirm link for single-quote recommendations</label>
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
          <div className="text-[11.5px] text-ink/50 mt-2">What happens when a limit is crossed is decided per rule below (Policy rules).</div>
          <Field label="Company emergency contact (printed in the trip pack)" className="mt-3"><Input value={f.emergency_contact || ''} onChange={set('emergency_contact')} disabled={ro} placeholder="HR / Admin · +971 …" data-testid="ts-emergency-contact" /></Field>
        </Card>
        <Card title="Policy rules — what happens when a rule is crossed" testId="ts-policy-rules" className="lg:col-span-2">
          <div className="text-[12.5px] text-ink/60 mb-3"><b>Flag</b> warns the approvers and the desk · <b>Block</b> stops the submission / selection · <b>Needs Operations Head</b> skips the line manager at submission, or asks for re-approval at selection.</div>
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]" data-testid="ts-rules-table">
              <thead><tr><th className="th w-10">On</th><th className="th">Rule</th><th className="th">Stage</th><th className="th w-56">Parameter</th><th className="th w-56">Action</th></tr></thead>
              <tbody>
                {(f.rules || []).map((r, i) => (
                  <tr key={r.key} className={r.enabled === false ? 'opacity-50' : ''} data-testid={`ts-rule-${r.key}`}>
                    <td className="td"><input type="checkbox" checked={r.enabled !== false} onChange={(e) => setRule(i, { enabled: e.target.checked })} disabled={ro} data-testid={`ts-rule-${r.key}-enabled`} /></td>
                    <td className="td"><b>{r.label}</b><div className="text-[11.5px] text-ink/50">{r.hint}</div></td>
                    <td className="td text-[12px] text-ink/60">{{ submit: 'At submission', select: 'At option selection', both: 'Submission + selection' }[r.stage]}</td>
                    <td className="td">{r.param ? <div className="flex items-center gap-2"><Input type="number" step={r.param.type === 'money' ? '0.01' : '1'} value={r.params?.[r.param.name] ?? ''} onChange={(e) => setRule(i, { params: { ...(r.params || {}), [r.param.name]: e.target.value } })} disabled={ro || r.key === 'advance_notice'} className="!w-28" data-testid={`ts-rule-${r.key}-param`} /><span className="text-[11.5px] text-ink/50">{r.key === 'advance_notice' ? 'uses "Min. advance booking" above' : r.param.label}</span></div> : <span className="text-[11.5px] text-ink/40">{r.key === 'hotel_cap' ? 'cap per night above' : r.key === 'selection_limit' ? 're-approval limits above' : r.key === 'cabin_by_grade' ? 'class by grade above' : '—'}</span>}</td>
                    <td className="td"><Select value={r.action} onChange={(e) => setRule(i, { action: e.target.value })} disabled={ro} data-testid={`ts-rule-${r.key}-action`}>{(data.policy_actions || []).map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}</Select></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card title="Monthly Finance digest" testId="ts-digest" className="lg:col-span-2">
          <div className="grid sm:grid-cols-4 gap-3">
            <Field label="Send the digest"><label className="flex items-center gap-2 input"><input type="checkbox" checked={f.digest_enabled !== false} onChange={set('digest_enabled')} disabled={ro} data-testid="ts-digest-enabled" /> Enabled</label></Field>
            <Field label="Day of month (1–28)"><Input type="number" min="1" max="28" value={f.digest_day ?? 1} onChange={set('digest_day')} disabled={ro} data-testid="ts-digest-day" /></Field>
            <Field label="Hour (UAE, 0–23)"><Input type="number" min="0" max="23" value={f.digest_hour_uae ?? 9} onChange={set('digest_hour_uae')} disabled={ro} data-testid="ts-digest-hour" /></Field>
            <Field label="Recipients"><PeopleSelect value={f._digest} onChange={(v) => setF({ ...f, _digest: v })} disabled={ro} testId="ts-digest-recipients" /></Field>
          </div>
          <div className="text-[12px] text-ink/55 mt-2">Last month's travel spend by department, cost center, project and destination + the Excel — WhatsApp, e-mail and in-app. Runs once per month on the day above (hourly scheduler + platform cron).{data.digest_last_month ? <> Last sent for <b>{data.digest_last_month}</b>.</> : null}</div>
          <div className="flex flex-wrap gap-2 mt-3">
            <button className="btn-ghost btn-sm" onClick={() => runDigest(true)} disabled={digestBusy} data-testid="ts-digest-preview"><Eye size={13} /> Preview last month</button>
            {!ro && <button className="btn-primary btn-sm" onClick={() => runDigest(false)} disabled={digestBusy} data-testid="ts-digest-send"><Send size={13} /> Send now</button>}
          </div>
          {digest && <div className="mt-3 rounded-xl bg-paper-2 p-3 text-[12.5px] whitespace-pre-wrap" data-testid="ts-digest-out"><DhText text={digest.text} />{digest.recipients && <div className="text-ink/50 mt-2">Recipients: {digest.recipients.join(', ') || '—'}</div>}{digest.sent && <div className="text-ink/50 mt-2">Sent: {digest.sent.map((r) => `${r.name} (WhatsApp ${r.whatsapp || '—'} · e-mail ${r.email || '—'})`).join(' · ')}</div>}</div>}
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
          <div className="text-[11px] text-ink/45 mt-1">Put the agency e-mail and/or WhatsApp number in Contact — the desk's "Send quote request" uses them.</div>
          <div className="label mt-4">Desk quick links</div>
          <div className="text-[11.5px] text-ink/50 mb-1">Skyscanner, Google Flights, Kayak, Booking.com, Google Hotels and Agoda are always on. Switch on the agency / airline portals the desk uses (the list is kept on the server — add your own agencies below):</div>
          <div className="flex flex-wrap gap-1.5 mb-2" data-testid="ts-suggested">
            {(Array.isArray(f.portal_catalog) ? f.portal_catalog : data.suggested_links || []).map((l) => { const on = (f.desk_links_enabled || []).includes(l.key); return (
              <span key={l.key} className="inline-flex items-center">
                <button type="button" disabled={ro} onClick={() => setF({ ...f, desk_links_enabled: on ? f.desk_links_enabled.filter((k) => k !== l.key) : [...(f.desk_links_enabled || []), l.key] })} className={`pill border ${on ? 'bg-brand-soft text-brand-deep border-brand/40' : 'bg-white border-ink/10 text-ink/60'}`} data-testid={`ts-suggested-${l.key}`} aria-pressed={on} title={l.url}>{on ? '✓ ' : ''}{l.name}</button>
                {!ro && <button type="button" className="ml-0.5 p-0.5 rounded text-ink/30 hover:text-rust" title="Remove from the list" onClick={() => { const cat = (Array.isArray(f.portal_catalog) ? f.portal_catalog : data.suggested_links || []).filter((x) => x.key !== l.key); setF({ ...f, portal_catalog: cat, desk_links_enabled: (f.desk_links_enabled || []).filter((k) => k !== l.key) }); }} data-testid={`ts-suggested-${l.key}-remove`}><Trash2 size={11} /></button>}
              </span>); })}
          </div>
          {!ro && <PortalAdd existing={Array.isArray(f.portal_catalog) ? f.portal_catalog : data.suggested_links || []} onAdd={(p) => { const cat = [...(Array.isArray(f.portal_catalog) ? f.portal_catalog : data.suggested_links || []), p]; setF({ ...f, portal_catalog: cat, desk_links_enabled: [...(f.desk_links_enabled || []), p.key] }); }} />}
          <div className="text-[11.5px] text-ink/50 mb-1">Your own portals — placeholders: {'{from_iata} {to_iata} {from_city} {to_city} {depart} {return} {check_in} {check_out} {nights} {adults} {rooms}'}</div>
          {(f.desk_links || []).map((l, i) => (
            <div key={i} className="grid grid-cols-[1fr_2fr_auto_auto] gap-2 mb-1 items-center" data-testid={`ts-link-${i}`}>
              <Input value={l.name} onChange={(e) => setF({ ...f, desk_links: f.desk_links.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} disabled={ro} placeholder="Name" data-testid={`ts-link-${i}-name`} />
              <Input value={l.url} onChange={(e) => setF({ ...f, desk_links: f.desk_links.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)) })} disabled={ro} placeholder="https://…?from={from_iata}&to={to_iata}&date={depart}" data-testid={`ts-link-${i}-url`} />
              <Select value={l.kind || 'other'} onChange={(e) => setF({ ...f, desk_links: f.desk_links.map((x, j) => (j === i ? { ...x, kind: e.target.value } : x)) })} disabled={ro}><option value="flight">Flights</option><option value="hotel">Hotels</option><option value="other">Other</option></Select>
              {!ro && <button className="p-1 rounded hover:bg-rust-soft text-rust" onClick={() => setF({ ...f, desk_links: f.desk_links.filter((_, j) => j !== i) })} data-testid={`ts-link-${i}-remove`}><Trash2 size={13} /></button>}
            </div>
          ))}
          {!ro && <button className="btn-ghost btn-sm mt-1" onClick={() => setF({ ...f, desk_links: [...(f.desk_links || []), { name: '', url: '', kind: 'other' }] })} data-testid="ts-link-add"><Plus size={13} /> Add quick link</button>}
          <div className="label mt-4">Approval delegation (when an approver is on leave)</div>
          {(f.delegates || []).map((d, i) => (
            <div key={i} className="grid grid-cols-[1fr_1fr_1fr_32px] gap-2 mb-1 items-center">
              <Input value={d.for} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, for: e.target.value } : x)) })} disabled={ro} placeholder="Approver ID" data-testid={`ts-delegate-${i}-for`} />
              <Input value={d.to} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, to: e.target.value } : x)) })} disabled={ro} placeholder="Delegate ID" data-testid={`ts-delegate-${i}-to`} />
              <DateInput value={d.until || ''} onChange={(e) => setF({ ...f, delegates: f.delegates.map((x, j) => (j === i ? { ...x, until: e.target.value } : x)) })} disabled={ro} />
              {!ro && <button className="p-1 rounded hover:bg-rust-soft text-rust" onClick={() => setF({ ...f, delegates: f.delegates.filter((_, j) => j !== i) })}><Trash2 size={13} /></button>}
            </div>
          ))}
          {!ro && <button className="btn-ghost btn-sm mt-1" onClick={() => setF({ ...f, delegates: [...(f.delegates || []), { for: '', to: '', until: '' }] })} data-testid="ts-delegate-add"><Plus size={13} /> Add delegate</button>}
        </Card>
        <OcrUsageCard />
        <QuoteInboxCard info={data.inbound_quote} />
      </div>
    </>
  );
}
