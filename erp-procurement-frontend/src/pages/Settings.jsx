import React, { useEffect, useMemo, useState } from 'react';
import { Save, UserPlus, X, Clock, Send, BellRing, Boxes, Plus, Pencil } from 'lucide-react';
import { get, put, post } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, useToast, Notice, useAsync, Modal } from '../ui';
import { TYPES } from '../format';
import { BudgetsCard } from '../BudgetsCard';

/* pt.283 — request categories: owners (Category Head step), keywords (auto-suggest), default request type */
function CategoriesCard({ users, canManage }) {
  const toast = useToast();
  const { data, loading, reload } = useAsync(() => get('/api/procurement/categories?include_inactive=true'), []);
  const [edit, setEdit] = useState(null); // {category_id?, name, keywords, owner_ids, default_type, is_active}
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const body = { name: edit.name, keywords: String(edit.keywords || '').split(',').map((k) => k.trim()).filter(Boolean), owner_ids: edit.owner_ids, default_type: edit.default_type, is_active: edit.is_active !== false };
      if (edit.category_id) await put(`/api/procurement/categories/${edit.category_id}`, body); else await post('/api/procurement/categories', body);
      toast(edit.category_id ? 'Category updated' : 'Category added', 'success'); setEdit(null); await reload();
    } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); }
  };
  const byId = useMemo(() => Object.fromEntries(users.map((u) => [u.employee_id, u])), [users]);
  return (
    <Card title="Request categories & Category Heads" className="rise rise-1" testId="settings-categories" right={canManage && <button className="btn-ghost btn-sm" onClick={() => setEdit({ name: '', keywords: '', owner_ids: [], default_type: 'purchase', is_active: true })} data-testid="settings-category-add"><Plus size={14} /> Add category</button>}>
      <p className="text-[12.5px] text-ink/60 mb-3">Every request carries a category (IT, Stationery, Uniforms, Marketing…). It is suggested from what the requester types — the <b>keywords</b> below drive that. A category with a <b>Category Head</b> adds their approval right after the Store Head (e.g. IT → IT Director, Marketing → Marketing Head, Uniforms → HR). The <b>default type</b> only pre-selects the request type in the form.</p>
      {loading ? <Spinner /> : (
        <ul className="divide-y divide-ink/[0.06]">{(data?.categories || []).map((c) => (
          <li key={c.category_id} className={`py-2.5 flex items-start gap-3 ${c.is_active === false ? 'opacity-50' : ''}`} data-testid={`settings-category-${c.category_id}`}>
            <span className="mt-1 w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: c.color }} />
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-[13px]"><b>{c.name}</b><span className={`pill !py-0 ${TYPES[c.default_type]?.cls || ''}`}>{TYPES[c.default_type]?.short || c.default_type}</span>{c.is_active === false && <span className="pill bg-ink/5 text-ink/50 !py-0">hidden</span>}</div>
              <div className="text-[12px] mt-0.5" data-testid={`settings-category-owners-${c.category_id}`}>{(c.owners || []).length ? <>Category Head: <b>{c.owners.map((o) => `${o.name} (${o.employee_id})`).join(', ')}</b>{c.owner_auto && <span className="text-ink/45"> · auto-detected</span>}</> : <span className="text-ink/45">No Category Head — goes straight from Store Head to Budget</span>}</div>
              <div className="text-[11px] text-ink/45 truncate mt-0.5">{(c.keywords || []).slice(0, 14).join(' · ')}{(c.keywords || []).length > 14 ? ` · +${c.keywords.length - 14} more` : ''}</div>
            </div>
            {canManage && <button className="btn-ghost btn-sm" onClick={() => setEdit({ ...c, keywords: (c.keywords || []).join(', '), owner_ids: c.owner_ids || [] })} data-testid={`settings-category-edit-${c.category_id}`}><Pencil size={13} /> Edit</button>}
          </li>))}</ul>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.category_id ? `Edit · ${edit.name}` : 'New category'} width="max-w-lg" testId="settings-category-modal">
        {edit && <div className="space-y-3">
          <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} data-testid="settings-category-name" autoFocus /></Field>
          <Field label="Default request type"><Select value={edit.default_type} onChange={(e) => setEdit({ ...edit, default_type: e.target.value })} data-testid="settings-category-type">{Object.entries(TYPES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}</Select></Field>
          <Field label="Keywords (comma-separated)" hint="Words in a line description or justification that pick this category automatically"><Input value={edit.keywords} onChange={(e) => setEdit({ ...edit, keywords: e.target.value })} data-testid="settings-category-keywords" /></Field>
          <div>
            <div className="label">Category Head(s) — approve after the Store Head</div>
            <div className="flex flex-wrap gap-2 mb-2 min-h-[28px]">{!edit.owner_ids.length && <span className="text-[12px] text-ink/45 italic">Nobody — no extra approval step for this category.</span>}
              {edit.owner_ids.map((id) => <span key={id} className="pill bg-ink text-white !py-1 !pl-3" data-testid={`settings-category-owner-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span><button onClick={() => setEdit({ ...edit, owner_ids: edit.owner_ids.filter((x) => x !== id) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={12} /></button></span>)}</div>
            <Select value="" onChange={(e) => e.target.value && setEdit({ ...edit, owner_ids: [...edit.owner_ids, e.target.value] })} data-testid="settings-category-owner-select"><option value="">Add a Category Head…</option>{users.filter((u) => !edit.owner_ids.includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
          </div>
          {edit.category_id && <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={edit.is_active !== false} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} data-testid="settings-category-active" /> Shown to requesters</label>}
          <div className="flex justify-end gap-2 pt-2"><button className="btn-ghost" onClick={() => setEdit(null)}>Back</button><button className="btn-primary" disabled={busy || !edit.name.trim()} onClick={save} data-testid="settings-category-save"><Save size={15} /> Save</button></div>
        </div>}
      </Modal>
    </Card>
  );
}

function People({ label, ids, onChange, users, disabled, testId, hint, empty }) {
  const [pick, setPick] = useState('');
  const byId = useMemo(() => Object.fromEntries(users.map((u) => [u.employee_id, u])), [users]);
  return (
    <div data-testid={testId}>
      <div className="label">{label}</div>
      <div className="flex flex-wrap gap-2 mb-2 min-h-[32px]">
        {!ids.length && <span className="text-[12.5px] text-ink/45 italic" data-testid={`${testId}-empty`}>{empty || 'Nobody assigned — SuperAdmin and COOs act by default.'}</span>}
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
  const [branches, setBranches] = useState([]);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { get('/api/procurement/lookups').then((l) => { setUsers(l.users); setBranches(l.branches || []); }); }, []);
  useEffect(() => { if (data) setForm({ procurement_ids: data.procurement_ids || [], finance_ids: data.finance_ids || [], budget_ids: data.budget_ids || [], operations_ids: data.operations_ids || [], issue_ids: data.issue_ids || [], ho_branch: data.ho_branch || 'HO', bills_skip_operations: !!data.bills_skip_operations, stage_order: data.stage_order || 'budget_operations_finance', vat_pct: data.vat_pct, price_tolerance_pct: data.price_tolerance_pct, company_name: data.company_name || '', company_address: data.company_address || '', company_trn: data.company_trn || '', notify_whatsapp: data.notify_whatsapp !== false, notify_email: data.notify_email !== false, aging_enabled: data.aging_enabled !== false, aging_working_days: data.aging_working_days ?? 2, delivery_reminders_enabled: data.delivery_reminders_enabled !== false, delivery_lead_days: data.delivery_lead_days ?? 2, overstock_digest_enabled: data.overstock_digest_enabled !== false, digest_ids: data.digest_ids || [], digest_top_n: data.digest_top_n ?? 5, digest_hour_uae: data.digest_hour_uae ?? 10 }); }, [data]);
  const ro = !caps.admin;
  const save = async () => { setBusy(true); try { await put('/api/procurement/settings', { ...form, vat_pct: Number(form.vat_pct), price_tolerance_pct: Number(form.price_tolerance_pct), aging_working_days: Number(form.aging_working_days), delivery_lead_days: Number(form.delivery_lead_days), digest_top_n: Number(form.digest_top_n), digest_hour_uae: Number(form.digest_hour_uae) }); await refreshMe(); toast('Settings saved', 'success'); } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); } };
  const [aging, setAging] = useState(null);
  const [agingBusy, setAgingBusy] = useState(false);
  const runAging = async (dry) => { setAgingBusy(true); try { const r = await post('/api/procurement/aging/run-now', { dry_run: dry }); setAging({ ...r, dry }); if (!dry) toast(r.nudged ? `Nudged ${r.nudged} requisition(s)` : 'Nothing to nudge', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setAgingBusy(false); } };
  const [deliv, setDeliv] = useState(null);
  const [digest, setDigest] = useState(null);
  const [digestBusy, setDigestBusy] = useState(false);
  const runDigest = async (dry) => { setDigestBusy(true); try { const r = await post('/api/procurement/deliveries/digest/run-now', { dry_run: dry }); setDigest({ ...r, dry }); if (!dry) toast(r.sent ? `Digest sent to ${r.sent} person(s)` : 'Nobody to send to', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setDigestBusy(false); } };
  const [apTest, setApTest] = useState(null);
  const [apBusy, setApBusy] = useState(false);
  const runApproverTest = async () => { if (!window.confirm('Send the “approval alerts are live” WhatsApp + e-mail to every named approver and the procurement team now?')) return; setApBusy(true); try { const r = await post('/api/procurement/notify-test', {}); setApTest(r); toast(`Test alert sent to ${r.sent} people`, 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setApBusy(false); } };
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
          <ol className="text-[13px] space-y-1 mb-3 text-ink/70">
            <li><b className="text-ink">1. Requester</b> (store manager, Store Head, Category Head or the procurement team) raises the request for their store — a <b>Purchase</b>, an <b>Issue from the HO store</b>, or a <b>Bill approval</b>. Staff hardware / software needs come through <b>Helpdesk</b>; IT hands them over as a Purchase Request and the requester's <b>Line Manager / HOD</b> approves the need first.</li>
            <li><b className="text-ink">2. Store Head</b> approves — the store's Director from Branch Management (its Manager when no director is set; never the requester).</li>
            <li><b className="text-ink">2b. Category Head / Dept Head</b> — the category's head (see the card below) and, when the request is tagged <i>for department X</i>, X's HOD from the Departments master (or its senior-most member) approve.</li>
            <li><b className="text-ink">3. Budget Controller</b> approves the spend against budget.</li>
            {form.stage_order === 'budget_finance_operations' ? <>
              <li><b className="text-ink">4. Finance</b> approves.</li>
              <li><b className="text-ink">5. Operations Head</b> gives the final approval.</li>
            </> : <>
              <li><b className="text-ink">4. Operations Head</b> approves.</li>
              <li><b className="text-ink">5. Finance</b> gives the final approval.</li>
            </>}
            <li><b className="text-ink">6. Purchase →</b> Procurement (or the Category Head for their own category) records quotations, picks the supplier and raises / issues the PO. <b>Bill →</b> lands in Invoices as approved, Finance marks it paid. <b>Issue →</b> skips 3–5: the HO store team hands the items over and marks it issued.</li>
            <li className="text-ink/60">One person holding consecutive steps (e.g. Line Manager + Budget + Finance) approves once — the later steps clear with the same approval.</li>
          </ol>
          <div className="space-y-5">
            <Field label="Order after Budget" hint="Applies to requests submitted after you save; requests already in the chain keep their stored order.">
              <Select value={form.stage_order} onChange={(e) => setForm({ ...form, stage_order: e.target.value })} disabled={ro} data-testid="settings-stage-order">
                <option value="budget_operations_finance">Budget → Operations Head → Finance (default)</option>
                <option value="budget_finance_operations">Budget → Finance → Operations Head</option>
              </Select>
            </Field>
            <People label="Budget Controller(s)" ids={form.budget_ids} onChange={(v) => setForm({ ...form, budget_ids: v })} users={users} disabled={ro} testId="settings-budget" hint="Until someone is named here, people with BUDGET in their designation/department act — else COO / Chairman / MD." />
            <People label="Operations Head(s)" ids={form.operations_ids} onChange={(v) => setForm({ ...form, operations_ids: v })} users={users} disabled={ro} testId="settings-operations" hint="Defaults to the COO role when empty." />
            <People label="Finance approvers" ids={form.finance_ids} onChange={(v) => setForm({ ...form, finance_ids: v })} users={users} disabled={ro} testId="settings-finance" hint="HODs of a FINANCE / ACCOUNTS department are also finance approvers." />
            <People label="Procurement team" ids={form.procurement_ids} onChange={(v) => setForm({ ...form, procurement_ids: v })} users={users} disabled={ro} testId="settings-procurement" hint="Raise POs, record quotations, manage suppliers. Anyone in a PROCUREMENT / PURCHASE department is also treated as procurement." />
            <People label="HO store issuers (Issue-from-HO requests)" ids={form.issue_ids} onChange={(v) => setForm({ ...form, issue_ids: v })} users={users} disabled={ro} testId="settings-issuers" empty="Nobody named yet — 'please issue' alerts fall back to the procurement team and HR." hint="Named store-keepers get the 'please issue' alerts (together with the category / dept head). When nobody is named, the procurement team and HR are alerted instead. Admins and procurement can always mark issued in an emergency." />
            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Field label="HO store branch" hint="Stock for issued catalogue items moves from this branch to the requesting store"><Input value={form.ho_branch} onChange={(e) => setForm({ ...form, ho_branch: e.target.value.toUpperCase() })} disabled={ro} data-testid="settings-ho-branch" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.bills_skip_operations} onChange={(e) => setForm({ ...form, bills_skip_operations: e.target.checked })} disabled={ro} data-testid="settings-bills-skip-ops" /> Bills skip the Operations Head step</label>
            </div>
          </div>
        </Card>
        <div className="space-y-4">
          <CategoriesCard users={users} canManage={caps.admin || caps.procurement} />
          <BudgetsCard branches={branches} />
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
          <Card title="Monday overstock digest" className="rise rise-4" testId="settings-digest">
            <p className="text-[12.5px] text-ink/60 mb-3">Every Monday morning the named people get a WhatsApp + e-mail + in-app digest of the top overstocked categories (average stock above the proposal, last 30 days) — each line with a one-tap <b>Raise PR</b> link that opens New Requisition prefilled. Sent once per week.</p>
            <People label="Digest recipients" ids={form.digest_ids} onChange={(v) => setForm({ ...form, digest_ids: v })} users={users} disabled={ro} testId="settings-digest-people" hint="Falls back to the procurement team when empty." />
            <div className="grid sm:grid-cols-3 gap-4 items-end mt-2">
              <Field label="Categories per digest" hint="1–20"><Input type="number" min="1" max="20" step="1" value={form.digest_top_n} onChange={(e) => setForm({ ...form, digest_top_n: e.target.value })} disabled={ro} data-testid="settings-digest-top" /></Field>
              <Field label="Send at (hour, UAE)" hint="06–20 · Mondays"><Input type="number" min="6" max="20" step="1" value={form.digest_hour_uae} onChange={(e) => setForm({ ...form, digest_hour_uae: e.target.value })} disabled={ro} data-testid="settings-digest-hour" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.overstock_digest_enabled} onChange={(e) => setForm({ ...form, overstock_digest_enabled: e.target.checked })} disabled={ro} data-testid="settings-digest-enabled" /> Digest enabled</label>
            </div>
            {(caps.admin || caps.procurement || caps.finance) && (
              <div className="flex flex-wrap gap-2 mt-2">
                <button className="btn-ghost" disabled={digestBusy} onClick={() => runDigest(true)} data-testid="settings-digest-preview"><Boxes size={15} /> Preview this week's digest</button>
                <button className="btn-dark" disabled={digestBusy} onClick={() => { if (window.confirm('Send the overstock digest now to the recipients above?')) runDigest(false); }} data-testid="settings-digest-run"><Send size={15} /> Send digest now</button>
              </div>
            )}
            {digest && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-digest-result">
                <div className="font-bold mb-1">{digest.dry ? 'Preview' : 'Sent'} · {digest.from && `${digest.from.split('-').reverse().join('/')} – ${digest.to.split('-').reverse().join('/')}`} · {digest.total_overstocked} overstocked, showing {digest.rows?.length || 0}{digest.dry ? ` · would go to ${(digest.would_notify || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}` : ` · sent to ${(digest.recipients || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}`}</div>
                {!digest.rows?.length && <div className="text-ink/55">Nothing is above its proposal stock right now.</div>}
                <ol className="space-y-1 list-decimal pl-5">{(digest.rows || []).map((r) => (
                  <li key={`${r.branch}-${r.category}`} data-testid={`digest-row-${r.branch}-${r.category}`}><b>{r.category}</b> · {r.branch} · avg {Number(r.avg).toLocaleString()} vs proposal {Number(r.proposal).toLocaleString()} {r.unit} <span className="text-rust font-bold">+{r.excess_pct}%</span> · turn {r.turn ?? '—'}×{r.on_hold ? <span className="pill bg-amber-soft text-amber ml-1">on hold</span> : ''}</li>))}</ol>
              </div>
            )}
          </Card>
          {caps.admin && (
            <Card title="Approver test alert" className="rise rise-4" testId="settings-approver-test">
              <p className="text-[12.5px] text-ink/60 mb-3">One-off WhatsApp + e-mail + in-app to every named Budget Controller, Operations Head, Finance approver and the procurement team: “approval alerts are live”, with their role and the inbox link. Use it once after naming the approvers above.{data?.approver_test_last ? ` Last sent ${new Date(data.approver_test_last.at).toLocaleString('en-GB')} by ${data.approver_test_last.by} to ${data.approver_test_last.count} people.` : ''}</p>
              <button className="btn-dark" disabled={apBusy} onClick={runApproverTest} data-testid="settings-approver-test-run"><BellRing size={15} /> Send test alert to approvers</button>
              {apTest && (
                <ul className="mt-3 rounded-xl bg-paper p-3 text-[12.5px] space-y-1" data-testid="settings-approver-test-result">{apTest.recipients.map((r) => (
                  <li key={r.employee_id} data-testid={`approver-test-${r.employee_id}`}><b>{r.name}</b> <span className="num text-ink/50">{r.employee_id}</span> · {r.role} · WhatsApp {r.whatsapp} · e-mail {r.email}</li>))}</ul>
              )}
            </Card>
          )}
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
