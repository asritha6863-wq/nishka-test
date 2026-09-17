import React, { useEffect, useMemo, useState } from 'react';
import { Save, UserPlus, X, Clock, Send } from 'lucide-react';
import { get, put, post } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, useToast, Notice, useAsync } from '../ui';

function People({ label, ids, onChange, users, disabled, testId, hint }) {
  const [pick, setPick] = useState('');
  const byId = useMemo(() => Object.fromEntries(users.map((u) => [u.employee_id, u])), [users]);
  return (
    <div data-testid={testId}>
      <div className="label">{label}</div>
      <div className="flex flex-wrap gap-2 mb-2 min-h-[32px]">
        {!ids.length && <span className="text-[12.5px] text-ink/45 italic">Nobody assigned — SuperAdmin and COOs act by default.</span>}
        {ids.map((id) => (
          <span key={id} className="pill bg-ink text-white !py-1 !pl-3" data-testid={`${testId}-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span>
            {!disabled && <button onClick={() => onChange(ids.filter((x) => x !== id))} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={12} /></button>}</span>
        ))}
      </div>
      {!disabled && <div className="flex gap-2"><Select value={pick} onChange={(e) => setPick(e.target.value)} data-testid={`${testId}-select`}><option value="">Add a person…</option>{users.filter((u) => !ids.includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
        <button className="btn-ghost" disabled={!pick} onClick={() => { onChange([...ids, pick]); setPick(''); }} data-testid={`${testId}-add`}><UserPlus size={15} /> Add</button></div>}
      {hint && <div className="text-[11.5px] text-ink/45 mt-1">{hint}</div>}
    </div>
  );
}

export default function Settings() {
  const toast = useToast();
  const { caps, refreshMe } = useAuth();
  const { data, loading } = useAsync(() => get('/api/procurement/settings'), []);
  const [users, setUsers] = useState([]);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { get('/api/procurement/lookups').then((l) => setUsers(l.users)); }, []);
  useEffect(() => { if (data) setForm({ procurement_ids: data.procurement_ids || [], finance_ids: data.finance_ids || [], budget_ids: data.budget_ids || [], operations_ids: data.operations_ids || [], vat_pct: data.vat_pct, price_tolerance_pct: data.price_tolerance_pct, company_name: data.company_name || '', company_address: data.company_address || '', company_trn: data.company_trn || '', notify_whatsapp: data.notify_whatsapp !== false, notify_email: data.notify_email !== false, aging_enabled: data.aging_enabled !== false, aging_working_days: data.aging_working_days ?? 2, delivery_reminders_enabled: data.delivery_reminders_enabled !== false, delivery_lead_days: data.delivery_lead_days ?? 2 }); }, [data]);
  const ro = !caps.admin;
  const save = async () => { setBusy(true); try { await put('/api/procurement/settings', { ...form, vat_pct: Number(form.vat_pct), price_tolerance_pct: Number(form.price_tolerance_pct), aging_working_days: Number(form.aging_working_days), delivery_lead_days: Number(form.delivery_lead_days) }); await refreshMe(); toast('Settings saved', 'success'); } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); } };
  const [aging, setAging] = useState(null);
  const [agingBusy, setAgingBusy] = useState(false);
  const runAging = async (dry) => { setAgingBusy(true); try { const r = await post('/api/procurement/aging/run-now', { dry_run: dry }); setAging({ ...r, dry }); if (!dry) toast(r.nudged ? `Nudged ${r.nudged} requisition(s)` : 'Nothing to nudge', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setAgingBusy(false); } };
  const [deliv, setDeliv] = useState(null);
  const [delivBusy, setDelivBusy] = useState(false);
  const runDeliveries = async (dry) => { setDelivBusy(true); try { const r = await post('/api/procurement/deliveries/run-now', { dry_run: dry }); setDeliv({ ...r, dry }); if (!dry) toast(r.sent ? `Sent ${r.sent} delivery reminder(s)` : 'Nothing to remind', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setDelivBusy(false); } };
  if (loading || !form) return <Spinner />;
  return (
    <>
      <PageHeader eyebrow="Configuration" title="Procurement settings" sub="Who approves what, and the thresholds the workflow enforces."
        actions={!ro && <button className="btn-primary" onClick={save} disabled={busy} data-testid="settings-save"><Save size={15} /> Save settings</button>} />
      {ro && <div className="mb-4"><Notice tone="info" testId="settings-readonly">Read-only — only SuperAdmin can change procurement settings.</Notice></div>}
      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <Card title="Approval chain" className="rise" testId="settings-chain">
          <ol className="text-[13px] space-y-1 mb-5 text-ink/70">
            <li><b className="text-ink">1. Requester</b> (store manager or anyone) raises the requisition for their store.</li>
            <li><b className="text-ink">2. Store Head</b> approves — the store's Director from Branch Management (its Manager when no director is set; never the requester).</li>
            <li><b className="text-ink">3. Budget Controller</b> approves the spend against budget.</li>
            <li><b className="text-ink">4. Operations Head</b> approves.</li>
            <li><b className="text-ink">5. Finance</b> gives the final approval.</li>
            <li><b className="text-ink">6. Procurement</b> records quotations, picks the supplier and raises / issues the purchase order.</li>
          </ol>
          <div className="space-y-5">
            <People label="Budget Controller(s)" ids={form.budget_ids} onChange={(v) => setForm({ ...form, budget_ids: v })} users={users} disabled={ro} testId="settings-budget" hint="Until someone is named here, people with BUDGET in their designation/department act — else COO / Chairman / MD." />
            <People label="Operations Head(s)" ids={form.operations_ids} onChange={(v) => setForm({ ...form, operations_ids: v })} users={users} disabled={ro} testId="settings-operations" hint="Defaults to the COO role when empty." />
            <People label="Finance approvers" ids={form.finance_ids} onChange={(v) => setForm({ ...form, finance_ids: v })} users={users} disabled={ro} testId="settings-finance" hint="HODs of a FINANCE / ACCOUNTS department are also finance approvers." />
            <People label="Procurement team" ids={form.procurement_ids} onChange={(v) => setForm({ ...form, procurement_ids: v })} users={users} disabled={ro} testId="settings-procurement" hint="Raise POs, record quotations, manage suppliers. Anyone in a PROCUREMENT / PURCHASE department is also treated as procurement." />
          </div>
        </Card>
        <div className="space-y-4">
          <Card title="Tax & matching" className="rise rise-1" testId="settings-tax">
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="VAT %" hint="Applied to quotations and purchase orders"><Input type="number" step="any" value={form.vat_pct} onChange={(e) => setForm({ ...form, vat_pct: e.target.value })} disabled={ro} data-testid="settings-vat" /></Field>
              <Field label="Price tolerance ± %" hint="Invoice unit price may differ from the PO by this much and still match"><Input type="number" step="any" value={form.price_tolerance_pct} onChange={(e) => setForm({ ...form, price_tolerance_pct: e.target.value })} disabled={ro} data-testid="settings-tolerance" /></Field>
            </div>
          </Card>
          <Card title="Company details (on PO PDF)" className="rise rise-2" testId="settings-company">
            <div className="grid gap-3">
              <Field label="Company name"><Input value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} disabled={ro} data-testid="settings-company-name" /></Field>
              <Field label="Address"><Input value={form.company_address} onChange={(e) => setForm({ ...form, company_address: e.target.value })} disabled={ro} /></Field>
              <Field label="TRN"><Input value={form.company_trn} onChange={(e) => setForm({ ...form, company_trn: e.target.value })} disabled={ro} data-testid="settings-company-trn" /></Field>
            </div>
          </Card>
          <Card title="Notifications & aging alerts" className="rise rise-3" testId="settings-notify">
            <p className="text-[12.5px] text-ink/60 mb-3">Approvers get a WhatsApp + e-mail with a one-tap portal link the moment a requisition reaches their stage; requesters are told when it is approved, returned or rejected.</p>
            {(!form.budget_ids.length || !form.operations_ids.length || !form.procurement_ids.length) && <div className="mb-3"><Notice tone="warn" testId="settings-notify-warning">{[!form.budget_ids.length && 'Budget Controller', !form.operations_ids.length && 'Operations Head', !form.procurement_ids.length && 'Procurement team'].filter(Boolean).join(', ')} not set — those alerts go to every COO / Chairman / MD until you name the people above.</Notice></div>}
            <div className="flex flex-wrap gap-5 mb-4">
              <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={form.notify_whatsapp} onChange={(e) => setForm({ ...form, notify_whatsapp: e.target.checked })} disabled={ro} data-testid="settings-notify-wa" /> WhatsApp</label>
              <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={form.notify_email} onChange={(e) => setForm({ ...form, notify_email: e.target.checked })} disabled={ro} data-testid="settings-notify-email" /> E-mail</label>
            </div>
            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Field label="Aging limit (working days, Mon–Sat)" hint="A requisition sitting at one stage longer than this nudges the approver(s) and the requester once per stage. Checked hourly 08:00–20:00 UAE."><Input type="number" min="0.5" max="30" step="0.5" value={form.aging_working_days} onChange={(e) => setForm({ ...form, aging_working_days: e.target.value })} disabled={ro} data-testid="settings-aging-days" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.aging_enabled} onChange={(e) => setForm({ ...form, aging_enabled: e.target.checked })} disabled={ro} data-testid="settings-aging-enabled" /> Aging nudges enabled</label>
            </div>
            {(caps.admin || caps.procurement || caps.finance) && (
              <div className="flex flex-wrap gap-2 mt-2">
                <button className="btn-ghost" disabled={agingBusy} onClick={() => runAging(true)} data-testid="settings-aging-preview"><Clock size={15} /> Preview who would be nudged</button>
                <button className="btn-dark" disabled={agingBusy} onClick={() => { if (window.confirm('Send aging reminders now to approvers of every over-limit requisition?')) runAging(false); }} data-testid="settings-aging-run"><Send size={15} /> Nudge now</button>
              </div>
            )}
            {aging && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-aging-result">
                <div className="font-bold mb-1">{aging.dry ? 'Preview' : 'Sent'} · {aging.checked} pending checked · {aging.aging} over the {aging.limit_working_days}-day limit{aging.dry ? '' : ` · ${aging.nudged} nudged`}</div>
                {!aging.results?.length && <div className="text-ink/55">Nothing is over the limit right now.</div>}
                <ul className="space-y-1">{(aging.results || []).map((r) => (
                  <li key={r.pr_id} data-testid={`aging-result-${r.number}`}><span className="num font-bold">{r.number}</span> · {r.branch} · {r.stage_label} · <span className="text-amber font-bold">{r.aging_days} d</span> — {r.skipped ? <span className="text-ink/50">{r.skipped}</span> : r.would_notify ? `would notify ${r.would_notify.map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}${r.requester ? ` + requester ${r.requester.name.split(' ')[0]}` : ''}` : `nudged ${(r.nudged || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}`}</li>))}</ul>
              </div>
            )}
          </Card>
          <Card title="Delivery reminders (purchase orders)" className="rise rise-4" testId="settings-delivery">
            <p className="text-[12.5px] text-ink/60 mb-3">Before a PO's expected delivery date the store manager, the requester and the procurement team get a WhatsApp + e-mail heads-up; if the goods are still not fully received the day after, everyone gets one “overdue, not received” nudge. Each reminder fires once per PO per expected date — change the date on the PO to restart the cycle.</p>
            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Field label="Remind this many days before delivery" hint="0 = on the day itself. Checked hourly 08:00–20:00 UAE."><Input type="number" min="0" max="14" step="1" value={form.delivery_lead_days} onChange={(e) => setForm({ ...form, delivery_lead_days: e.target.value })} disabled={ro} data-testid="settings-delivery-lead" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.delivery_reminders_enabled} onChange={(e) => setForm({ ...form, delivery_reminders_enabled: e.target.checked })} disabled={ro} data-testid="settings-delivery-enabled" /> Delivery reminders enabled</label>
            </div>
            {(caps.admin || caps.procurement || caps.finance) && (
              <div className="flex flex-wrap gap-2 mt-2">
                <button className="btn-ghost" disabled={delivBusy} onClick={() => runDeliveries(true)} data-testid="settings-delivery-preview"><Clock size={15} /> Preview due / overdue POs</button>
                <button className="btn-dark" disabled={delivBusy} onClick={() => { if (window.confirm('Send delivery reminders now for every due / overdue purchase order that has not been reminded yet?')) runDeliveries(false); }} data-testid="settings-delivery-run"><Send size={15} /> Send reminders now</button>
              </div>
            )}
            {deliv && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-delivery-result">
                <div className="font-bold mb-1">{deliv.dry ? 'Preview' : 'Sent'} · {deliv.checked} open PO(s) checked · {deliv.due} due / overdue{deliv.dry ? '' : ` · ${deliv.sent} reminded`} · T-{deliv.lead_days}</div>
                {!deliv.results?.length && <div className="text-ink/55">No purchase order is due within {deliv.lead_days} day(s) or overdue right now.</div>}
                <ul className="space-y-1">{(deliv.results || []).map((r) => (
                  <li key={r.po_id} data-testid={`delivery-result-${r.number}`}><span className="num font-bold">{r.number}</span> · {r.branch} · {r.supplier} · <span className={r.kind === 'delivery_overdue' ? 'text-rust font-bold' : 'text-sky font-bold'}>{r.kind === 'delivery_overdue' ? `overdue ${Math.abs(r.days_to_due)} d` : r.days_to_due === 0 ? 'due today' : `due in ${r.days_to_due} d`}</span> · {r.received_pct}% received — {r.skipped ? <span className="text-ink/50">{r.skipped}</span> : r.would_notify ? `would notify ${r.would_notify.map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}` : `reminded ${(r.sent || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}`}</li>))}</ul>
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
