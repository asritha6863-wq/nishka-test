import React, { useEffect, useMemo, useState } from 'react';
import { Save, UserPlus, X, Clock, Send, BellRing, Boxes, Plus, Pencil, ImageUp, Trash2 } from 'lucide-react';
import { get, put, post, upload, blobUrl } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, Textarea, useToast, Notice, useAsync, Modal } from '../ui';
import { TYPES, fmtDate, fmtDateTime } from '../format';
import { Dh } from '../components/Money.jsx';
import { BudgetsCard } from '../BudgetsCard';
import { CategoryFollowersCard } from '../CategoryFollowersCard';
import { SetupChecklistsCard } from '../SetupChecklistsCard';
import { SetupExtrasCard } from '../SetupExtrasCard';
import { CurrencySettingsCard } from '../components/CurrencySettings.jsx';
import { ImportBuyerFields } from '../components/ImportBuyerFields.jsx';
import { PageAccessCard } from '../components/PageAccessCard.jsx';

/* pt.343 — the logo printed top-right on every PO PDF (SuperAdmin upload; the official Nishka logo is the default) */
function LogoBox({ logo, canManage, onChanged }) {
  const toast = useToast();
  const [src, setSrc] = useState(null);
  const [busy, setBusy] = useState(false);
  const stamp = logo?.at || 'default';
  useEffect(() => { let url; blobUrl('/api/procurement/settings/logo').then((u) => { url = u; setSrc(u); }); return () => { if (url) URL.revokeObjectURL(url); }; }, [stamp]);
  const pick = async (e) => {
    const f = e.target.files?.[0]; e.target.value = '';
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) { toast('Image too large (max 2 MB)', 'error'); return; }
    setBusy(true);
    try { await upload('/api/procurement/settings/logo', f); toast('Logo updated — it prints on every new PO PDF', 'success'); await onChanged(); } catch (er) { toast(er.detail || 'Upload failed', 'error'); } finally { setBusy(false); }
  };
  const remove = async () => { setBusy(true); try { await post('/api/procurement/settings/logo/remove', {}); toast('Back to the default Nishka logo', 'success'); await onChanged(); } catch (er) { toast(er.detail || 'Could not remove', 'error'); } finally { setBusy(false); } };
  return (
    <div className="sm:col-span-2 flex flex-wrap items-center gap-4 rounded-xl bg-paper p-3" data-testid="settings-logo-box">
      <div className="h-20 w-36 rounded-lg bg-white border border-ink/10 flex items-center justify-center overflow-hidden">{src ? <img src={src} alt="Company logo" className="max-h-16 max-w-[8rem] object-contain" data-testid="settings-logo-preview" /> : <span className="text-[11px] text-ink/40">no logo</span>}</div>
      <div className="flex-1 min-w-[200px] text-[12.5px]">
        <div className="label mb-0.5">Company logo (top-right of the PO PDF)</div>
        <div className="text-ink/60" data-testid="settings-logo-source">{logo?.path ? <>Custom logo · uploaded {fmtDate(logo.at)}{logo.name ? ` · ${logo.name}` : ''}</> : 'Default — the official Nishka logo'}</div>
        {canManage && <div className="flex gap-2 mt-2">
          <label className={`btn-ghost cursor-pointer ${busy ? 'opacity-50 pointer-events-none' : ''}`}><ImageUp size={14} /> {logo?.path ? 'Replace' : 'Upload logo'}<input type="file" accept="image/*" className="hidden" onChange={pick} data-testid="settings-logo-input" /></label>
          {logo?.path && <button type="button" className="btn-ghost text-rust" disabled={busy} onClick={remove} data-testid="settings-logo-remove"><Trash2 size={14} /> Use default</button>}
        </div>}
        <div className="text-[11px] text-ink/45 mt-1">PNG / JPG, max 2 MB · white margins are trimmed automatically.</div>
      </div>
    </div>
  );
}

/* pt.283 — request categories: owners (Category Head step), keywords (auto-suggest), default request type */
const fourOn = (c) => (c.po_four_signers ?? c.category_id === 'marketing');

/* pt.519 — 4 signature boxes on the PO PDF (Prepared · Line Manager · Director · Owner) — SuperAdmin / 007 only */
function FourSigners({ edit, setEdit, users, canFour }) {
  const on = fourOn(edit);
  const pick = (k, label, auto, tid) => <Field label={label}><Select value={edit[k] || ''} disabled={!canFour || !on || !users.length} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} data-testid={tid}><option value="">{users.length ? auto : 'Loading people…'}</option>{users.map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name}</option>)}</Select></Field>;
  return (
    <div className="rounded-xl bg-paper p-3" data-testid="settings-category-four-signers">
      <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={on} disabled={!canFour} onChange={(e) => setEdit({ ...edit, po_four_signers: e.target.checked })} data-testid="settings-category-four-toggle" /> 4 signatures on the PO PDF</label>
      <p className="text-[12px] text-ink/55 mt-1 mb-2">Prepared by (creator) → <b>Manager</b> → <b>Director</b> → <b>Owner</b>. Leave a box on automatic to use the creator's own manager / director from Employee Management, and 007 as the owner.{!canFour && ' Only SuperAdmin or 007 can change this.'}</p>
      {on && <div className="grid gap-3">
        {pick('po_line_manager_id', 'Manager', "Automatic — creator's manager", 'settings-category-four-manager')}
        {pick('po_director_id', 'Director', "Automatic — creator's director", 'settings-category-four-director')}
        {pick('po_owner_id', 'Owner', 'Automatic — 007', 'settings-category-four-owner')}
      </div>}
    </div>
  );
}

function CategoriesCard({ users, canManage }) {
  const toast = useToast();
  const { user, me } = useAuth();
  const who = me || user || {};
  const canFour = String(who.employee_id || '') === '007' || String(who.role || '').toLowerCase() === 'superadmin';
  const { data, loading, reload } = useAsync(() => get('/api/procurement/categories?include_inactive=true'), []);
  const [edit, setEdit] = useState(null); // {category_id?, name, keywords, owner_ids, default_type, is_active}
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const body = { name: edit.name, keywords: String(edit.keywords || '').split(',').map((k) => k.trim()).filter(Boolean), owner_ids: edit.owner_ids, validator_ids: edit.validator_ids || [], po_issuer_ids: edit.po_issuer_ids || [], po_checked_by_id: edit.po_checked_by_id || '', po_approved_by_id: edit.po_approved_by_id || '', default_type: edit.default_type, is_active: edit.is_active !== false,
        ...(canFour ? { po_four_signers: fourOn(edit), po_line_manager_id: edit.po_line_manager_id || '', po_director_id: edit.po_director_id || '', po_owner_id: edit.po_owner_id || '' } : {}) };
      if (edit.category_id) await put(`/api/procurement/categories/${edit.category_id}`, body); else await post('/api/procurement/categories', body);
      toast(edit.category_id ? 'Category updated' : 'Category added', 'success'); setEdit(null); await reload();
    } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); }
  };
  const byId = useMemo(() => Object.fromEntries(users.map((u) => [u.employee_id, u])), [users]);
  return (
    <Card title="Request categories, Technical Validators, Category Heads & PO owners" className="rise rise-1" testId="settings-categories" right={canManage && <button className="btn-ghost btn-sm" onClick={() => setEdit({ name: '', keywords: '', owner_ids: [], validator_ids: [], po_issuer_ids: [], default_type: 'purchase', is_active: true })} data-testid="settings-category-add"><Plus size={14} /> Add category</button>}>
      <p className="text-[12.5px] text-ink/60 mb-3">Every request carries a category (IT, Stationery, Uniforms, Marketing…). It is suggested from what the requester types — the <b>keywords</b> below drive that. A category with a <b>Technical Validator</b> (e.g. the IT engineer) adds a specs / stock check first; a <b>Category Head</b> (e.g. IT Head, Marketing Head, HR for uniforms) then approves before the money steps. <b>Raises the PO</b> names who is told "ready for purchase order" and converts the request once it is fully approved (e.g. the IT head for IT, the gold / diamond buyers for stock) — leave it empty to use the Procurement team from the card below. The <b>default type</b> only pre-selects the request type in the form.</p>
      {loading ? <Spinner /> : (
        <ul className="divide-y divide-ink/[0.06]">{(data?.categories || []).map((c) => (
          <li key={c.category_id} className={`py-2.5 flex items-start gap-3 ${c.is_active === false ? 'opacity-50' : ''}`} data-testid={`settings-category-${c.category_id}`}>
            <span className="mt-1 w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: c.color }} />
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-[13px]"><b>{c.name}</b><span className={`pill !py-0 ${TYPES[c.default_type]?.cls || ''}`}>{TYPES[c.default_type]?.short || c.default_type}</span>{c.is_active === false && <span className="pill bg-ink/5 text-ink/50 !py-0">hidden</span>}</div>
              {(c.validators || []).length > 0 && <div className="text-[12px] mt-0.5" data-testid={`settings-category-validators-${c.category_id}`}>Technical Validator: <b>{c.validators.map((o) => `${o.name} (${o.employee_id})`).join(', ')}</b></div>}
              <div className="text-[12px] mt-0.5" data-testid={`settings-category-owners-${c.category_id}`}>{(c.owners || []).length ? <>Category Head: <b>{c.owners.map((o) => `${o.name} (${o.employee_id})`).join(', ')}</b>{c.owner_auto && <span className="text-ink/45"> · auto-detected</span>}</> : <span className="text-ink/45">No Category Head — goes straight to Budget</span>}</div>
              {fourOn(c) && <div className="text-[12px] mt-0.5 text-brand font-semibold" data-testid={`settings-category-four-${c.category_id}`}>4 signatures on the PO: Prepared · Manager · Director · Owner</div>}
              <div className="text-[12px] mt-0.5" data-testid={`settings-category-po-${c.category_id}`}>{(c.po_issuers || []).length ? <>Raises the PO: <b>{c.po_issuers.map((o) => `${o.name} (${o.employee_id})`).join(', ')}</b></> : <span className="text-ink/45">Raises the PO: Procurement team (default)</span>}</div>
              <div className="text-[11px] text-ink/45 truncate mt-0.5">{(c.keywords || []).slice(0, 14).join(' · ')}{(c.keywords || []).length > 14 ? ` · +${c.keywords.length - 14} more` : ''}</div>
            </div>
            {canManage && <button className="btn-ghost btn-sm" onClick={() => setEdit({ ...c, keywords: (c.keywords || []).join(', '), owner_ids: c.owner_ids || [], validator_ids: c.validator_ids || [], po_issuer_ids: c.po_issuer_ids || [] })} data-testid={`settings-category-edit-${c.category_id}`}><Pencil size={13} /> Edit</button>}
          </li>))}</ul>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.category_id ? `Edit · ${edit.name}` : 'New category'} width="max-w-lg" testId="settings-category-modal">
        {edit && <div className="space-y-3">
          <Field label="Name"><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} data-testid="settings-category-name" autoFocus /></Field>
          <Field label="Default request type"><Select value={edit.default_type} onChange={(e) => setEdit({ ...edit, default_type: e.target.value })} data-testid="settings-category-type">{Object.entries(TYPES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}</Select></Field>
          <Field label="Keywords (comma-separated)" hint="Words in a line description or justification that pick this category automatically"><Input value={edit.keywords} onChange={(e) => setEdit({ ...edit, keywords: e.target.value })} data-testid="settings-category-keywords" /></Field>
          <div>
            <div className="label">Technical Validator(s) — specs / stock check before the Category Head</div>
            <div className="flex flex-wrap gap-2 mb-2 min-h-[28px]">{!(edit.validator_ids || []).length && <span className="text-[12px] text-ink/45 italic">Nobody — no technical validation step for this category.</span>}
              {(edit.validator_ids || []).map((id) => <span key={id} className="pill bg-sky text-white !py-1 !pl-3" data-testid={`settings-category-validator-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span><button onClick={() => setEdit({ ...edit, validator_ids: edit.validator_ids.filter((x) => x !== id) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={12} /></button></span>)}</div>
            <Select value="" onChange={(e) => e.target.value && setEdit({ ...edit, validator_ids: [...(edit.validator_ids || []), e.target.value] })} data-testid="settings-category-validator-select"><option value="">Add a Technical Validator…</option>{users.filter((u) => !(edit.validator_ids || []).includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
          </div>
          <div>
            <div className="label">Category Head(s) — approve after the technical check</div>
            <div className="flex flex-wrap gap-2 mb-2 min-h-[28px]">{!edit.owner_ids.length && <span className="text-[12px] text-ink/45 italic">Nobody — no extra approval step for this category.</span>}
              {edit.owner_ids.map((id) => <span key={id} className="pill bg-ink text-white !py-1 !pl-3" data-testid={`settings-category-owner-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span><button onClick={() => setEdit({ ...edit, owner_ids: edit.owner_ids.filter((x) => x !== id) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={12} /></button></span>)}</div>
            <Select value="" onChange={(e) => e.target.value && setEdit({ ...edit, owner_ids: [...edit.owner_ids, e.target.value] })} data-testid="settings-category-owner-select"><option value="">Add a Category Head…</option>{users.filter((u) => !edit.owner_ids.includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
          </div>
          <div>
            <div className="label">Raises the PO — told "ready for purchase order" after the last approval</div>
            <div className="flex flex-wrap gap-2 mb-2 min-h-[28px]">{!(edit.po_issuer_ids || []).length && <span className="text-[12px] text-ink/45 italic">Nobody named — the Procurement team (Settings below) raises POs for this category.</span>}
              {(edit.po_issuer_ids || []).map((id) => <span key={id} className="pill bg-brand text-white !py-1 !pl-3" data-testid={`settings-category-po-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span><button onClick={() => setEdit({ ...edit, po_issuer_ids: edit.po_issuer_ids.filter((x) => x !== id) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={12} /></button></span>)}</div>
            <Select value="" onChange={(e) => e.target.value && setEdit({ ...edit, po_issuer_ids: [...(edit.po_issuer_ids || []), e.target.value] })} data-testid="settings-category-po-select"><option value="">Add a PO owner…</option>{users.filter((u) => !(edit.po_issuer_ids || []).includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
          </div>
          {!fourOn(edit) && <div data-testid="settings-category-po-signers">
            <div className="label">PO PDF signature boxes (pt.342)</div>
            <p className="text-[12px] text-ink/55 mb-2">By default <b>Checked and Verified by</b> is the Category Head who approved (else the Technical Validator) and <b>Approved by</b> is the Operations Head (or the MD when that step applied). Name someone here to print a fixed person for this category instead.</p>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Checked and Verified by"><Select value={edit.po_checked_by_id || ''} onChange={(e) => setEdit({ ...edit, po_checked_by_id: e.target.value })} data-testid="settings-category-po-checked"><option value="">Automatic — from the approval chain</option>{users.map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name}</option>)}</Select></Field>
              <Field label="Approved by"><Select value={edit.po_approved_by_id || ''} onChange={(e) => setEdit({ ...edit, po_approved_by_id: e.target.value })} data-testid="settings-category-po-approved"><option value="">Automatic — Operations Head / MD</option>{users.map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name}</option>)}</Select></Field>
            </div>
          </div>}
          {edit.category_id && <FourSigners edit={edit} setEdit={setEdit} users={users} canFour={canFour} />}
          {edit.category_id && <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={edit.is_active !== false} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} data-testid="settings-category-active" /> Shown to requesters</label>}
          <div className="flex justify-end gap-2 pt-2"><button className="btn-ghost" onClick={() => setEdit(null)} data-testid="settings-category-back">Back</button><button className="btn-primary" disabled={busy || !edit.name.trim()} onClick={save} data-testid="settings-category-save"><Save size={15} /> Save</button></div>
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
          <span key={id} className="pill bg-ink text-white !py-1 !pl-3" data-testid={`${testId}-chip-${id}`}>{byId[id]?.name || (users.length ? id : 'loading…')} <span className="opacity-60 num">{id}</span>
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
  const { caps, me, refreshMe } = useAuth();
  const { data, loading, error, reload } = useAsync(() => get('/api/procurement/settings'), []);
  const [users, setUsers] = useState([]);
  const [branches, setBranches] = useState([]);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [deptHeads, setDeptHeads] = useState({});   // pt.644 — who heads each department (approves requests tagged for it)
  useEffect(() => { get('/api/procurement/lookups').then((l) => { setUsers(l.users); setBranches(l.branches || []); setDeptHeads(l.department_heads || {}); }); }, []);
  useEffect(() => { if (data) setForm({ procurement_ids: data.procurement_ids || [], quote_scanner_ids: data.quote_scanner_ids || [], supplier_editor_ids: data.supplier_editor_ids || [], own_requests_only_ids: data.own_requests_only_ids || [], bank_alert_emails: (data.bank_alert_emails || []).join(', '), po_date_editor_ids: data.po_date_editor_ids || [], po_backdate_max_days: data.po_backdate_max_days ?? 10, po_backdate_from: data.po_backdate_from || 'created', finance_ids: data.finance_ids || [], pay_approver_ids: data.pay_approver_ids || [], payer_ids: data.payer_ids || [], pay_fyi_ids: data.pay_fyi_ids || [], unasked_digest_ids: data.unasked_digest_ids || [], late_pay_ids: data.late_pay_ids || [], budget_ids: data.budget_ids || [], budget_free_upto: data.budget_free_upto ?? 50000, operations_ids: data.operations_ids || [], issue_ids: data.issue_ids || [], md_ids: data.md_ids || [], md_threshold: data.md_threshold ?? 25000, senior_approval_paused: data.senior_approval_paused !== false, senior_signer_ids: data.senior_signer_ids || [], purchase_finance_stage: !!data.purchase_finance_stage, skip_store_head_ho: data.skip_store_head_ho !== false, admin_inbox_own_only: data.admin_inbox_own_only !== false, auto_setup_tickets: data.auto_setup_tickets !== false, ho_branch: data.ho_branch || 'HO', bills_skip_operations: !!data.bills_skip_operations, stage_order: data.stage_order || 'budget_operations_finance', vat_pct: data.vat_pct, price_tolerance_pct: data.price_tolerance_pct, company_name: data.company_name || '', company_address: data.company_address || '', company_trn: data.company_trn || '', company_trade_licence: data.company_trade_licence || '', import_buyer: { address: '', contact: '', phone: '', email: '', ...(data.import_buyer || {}) }, company_import_code: data.company_import_code || '', company_phone: data.company_phone || '', po_valid_days: data.po_valid_days ?? 30, po_terms: (data.po_terms || []).join('\n'), notify_whatsapp: data.notify_whatsapp !== false, notify_email: data.notify_email !== false, aging_enabled: data.aging_enabled !== false, aging_working_days: data.aging_working_days ?? 2, aging_cc_ids: data.aging_cc_ids || ['007'], delivery_reminders_enabled: data.delivery_reminders_enabled !== false, delivery_lead_days: data.delivery_lead_days ?? 2, overstock_digest_enabled: data.overstock_digest_enabled !== false, digest_ids: data.digest_ids || [], digest_top_n: data.digest_top_n ?? 5, digest_hour_uae: data.digest_hour_uae ?? 10, ack_chase_mode: data.ack_chase_mode || 'three', ack_chase_whatsapp: data.ack_chase_whatsapp !== false, ack_chase_email: data.ack_chase_email !== false, grn_proof_to_supplier: data.grn_proof_to_supplier !== false }); }, [data]);
  const ro = !caps.admin;
  const save = async () => { setBusy(true); try { await put('/api/procurement/settings', { ...form, bank_alert_emails: String(form.bank_alert_emails || '').split(/[,;\s]+/).filter(Boolean), vat_pct: Number(form.vat_pct), price_tolerance_pct: Number(form.price_tolerance_pct), md_threshold: Number(form.md_threshold), budget_free_upto: Number(form.budget_free_upto), aging_working_days: Number(form.aging_working_days), delivery_lead_days: Number(form.delivery_lead_days), digest_top_n: Number(form.digest_top_n), digest_hour_uae: Number(form.digest_hour_uae), po_valid_days: Number(form.po_valid_days), po_backdate_max_days: Number(form.po_backdate_max_days), po_terms: String(form.po_terms || '').split('\n').map((x) => x.trim()).filter(Boolean) }); await refreshMe(); toast('Settings saved', 'success'); } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); } };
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
  const [ackBusy, setAckBusy] = useState(false); const [ack, setAck] = useState(null);  // pt.436
  const runAck = async (dry) => { setAckBusy(true); try { const r = await post('/api/procurement/ack-reminders/run-now', { dry_run: dry }); setAck({ ...r, dry }); if (!dry) toast(r.sent ? `Chased ${r.sent} supplier(s)${r.escalated ? ` · told the buyer on ${r.escalated}` : ''}` : 'Nothing to chase right now', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setAckBusy(false); } };
  const runDeliveries = async (dry) => { setDelivBusy(true); try { const r = await post('/api/procurement/deliveries/run-now', { dry_run: dry }); setDeliv({ ...r, dry }); if (!dry) toast(r.sent ? `Sent ${r.sent} delivery reminder(s)` : 'Nothing to remind', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setDelivBusy(false); } };
  const [poCopy, setPoCopy] = useState(null);
  const [copyBusy, setCopyBusy] = useState(false);
  const runPoCopy = async (dry) => { setCopyBusy(true); try { const r = await post('/api/procurement/deliveries/po-copy-nudges/run-now', { dry_run: dry }); setPoCopy({ ...r, dry }); if (!dry) toast(r.nudged ? `Reminded ${r.nudged} recorder(s)` : 'Nothing to remind', 'success'); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setCopyBusy(false); } };
  const [inbox, setInbox] = useState(null);
  const loadInbox = async () => { try { setInbox(await get('/api/procurement/deliveries/po-copy-inbox')); } catch (e) { toast(e.detail || 'Failed', 'error'); } };
  if (error) {
    const denied = error.status === 403;
    return (
      <>
        <PageHeader eyebrow="Configuration" title={denied ? 'IT setup checklists' : 'Procurement settings'} sub={denied ? 'The default tick-lists every new IT setup ticket starts with.' : 'Could not load the settings.'} />
        <div className="mb-4"><Notice tone={denied ? 'info' : 'error'} testId="settings-limited">{denied ? 'You do not have access to the procurement settings — only the IT setup checklists below are open to you.' : String(error.detail || error.message || 'Could not load the settings')}</Notice></div>
        {denied && <div className="max-w-3xl space-y-4"><SetupChecklistsCard /><SetupExtrasCard /></div>}
      </>
    );
  }
  if (loading || !form) return <Spinner />;
  return (
    <>
      <PageHeader eyebrow="Configuration" title="Procurement settings" sub="Who approves what, and the thresholds the workflow enforces."
        actions={!ro && <button className="btn-primary" onClick={save} disabled={busy} data-testid="settings-save"><Save size={15} /> Save settings</button>} />
      {ro && <div className="mb-4"><Notice tone="info" testId="settings-readonly">Read-only — only SuperAdmin can change procurement settings.</Notice></div>}
      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <Card title="Approval chain" className="rise" testId="settings-chain">
          <ol className="text-[13px] space-y-1 mb-3 text-ink/70">
            <li><b className="text-ink">1. Requester</b> raises the request — a <b>Purchase</b> (products, marketing, office / store needs…), an <b>Issue from the HO store</b>, or a <b>Bill approval</b>. Staff hardware / software needs come through <b>Helpdesk</b>; IT hands them over as a Purchase Request.</li>
            <li><b className="text-ink">2. Line Manager / HOD</b> approves the need (plain employees only). <b>Store Head</b> approves store requests — the store's Director from Branch Management (its Manager when no director is set){form.skip_store_head_ho ? '; HO requests skip this step' : ''}.</li>
            <li><b className="text-ink">3. Technical validation</b> — the category's validator (e.g. the IT engineer) checks specs / stock and records a recommendation. Only for categories with a validator (card on the right).</li>
            <li><b className="text-ink">4. Category Head / Dept Head</b> — the category's head (e.g. IT Head) and, when the request is tagged <i>for department X</i>, X's HOD approve. Category Heads are set on the <b>Request categories</b> card; department heads in the main portal: <b>Masters → Departments → HOD</b>.</li>
            <li><b className="text-ink">5. Budget Controller</b> — <b data-testid="settings-budget-rule">only for a request above <Dh />{Number(form.budget_free_upto || 0).toLocaleString('en-AE')} that also takes the month over its budget</b> (or has no budget set); every other request skips this step. Any one of these gives it: the head of the budget that pays, the requester's department head, the Finance head.</li>
            {form.purchase_finance_stage ? (form.stage_order === 'budget_finance_operations' ? <>
              <li><b className="text-ink">6. Finance</b> approves.</li>
              <li><b className="text-ink">7. Operations Head</b> approves.</li>
            </> : <>
              <li><b className="text-ink">6. Operations Head</b> approves.</li>
              <li><b className="text-ink">7. Finance</b> approves.</li>
            </>) : <li><b className="text-ink">6. Operations Head</b> approves (purchases: Finance joins later, at the bill-clearing step; bills: Finance still gives the final approval).</li>}
            <li><b className="text-ink">{form.purchase_finance_stage ? '8' : '7'}. Managing Director</b> — {form.senior_approval_paused ? <b data-testid="settings-md-paused-note">paused — nothing goes to the MD / Chairman; Javeed gives the final approval at any amount</b> : <><b>only above <Dh />{Number(form.md_threshold || 0).toLocaleString('en-AE')}</b>; smaller requests end with the step before.</>}</li>
            <li><b className="text-ink">Then, in the same request:</b> Procurement (or the Category Head) raises / records the <b>PO</b> → the requester / store confirms <b>goods received</b> (delivery note) → the <b>supplier invoice</b> goes to Accounts → Accounts <b>clears the bill</b> (payment proof) → closed. <b>Bill →</b> lands in Invoices as approved, Finance marks it paid. <b>Issue →</b> the HO store team hands the items over and marks it issued.</li>
            <li className="text-ink/60">One person holding consecutive steps approves once — the later steps clear with the same approval. Admins see only their own steps in the inbox{form.admin_inbox_own_only ? '' : ' (currently: all steps)'} and can “Approve on behalf” from the request itself.</li>
          </ol>
          <div className="text-[12px] text-ink/60 mb-4 rounded-xl bg-paper-2 px-3 py-2" data-testid="settings-dept-heads"><b className="text-ink">Department heads today</b> (Masters → Departments → HOD; where none is set, the senior-most person of the department): {Object.keys(deptHeads).length ? Object.entries(deptHeads).sort().map(([d, h]) => <span key={d} className="inline-block mr-2" data-testid={`settings-dept-head-${d}`}><b className="text-ink/80">{d}</b> — {h.name} ({h.employee_id}) ·</span>) : 'none'}</div>
          <div className="space-y-5">
            <Field label="Order after Budget" hint="Applies to requests submitted after you save; requests already in the chain keep their stored order.">
              <Select value={form.stage_order} onChange={(e) => setForm({ ...form, stage_order: e.target.value })} disabled={ro} data-testid="settings-stage-order">
                <option value="budget_operations_finance">Budget → Operations Head → Finance (default)</option>
                <option value="budget_finance_operations">Budget → Finance → Operations Head</option>
              </Select>
            </Field>
            <People label="Budget Controller(s)" ids={form.budget_ids} onChange={(v) => setForm({ ...form, budget_ids: v })} users={users} disabled={ro} testId="settings-budget" hint="Stand-ins only: the Budget Controller approval is given by the head of the budget that pays, the requester's department head or the Finance head. The people named here are asked when a request has none of those." />
            <Field label="Budget Controller limit (AED, incl. VAT estimate)" hint="Requests up to this amount skip the Budget Controller step. Above it the step is skipped as long as the month stays within the budget. 0 = no amount limit."><Input type="number" min="0" step="500" value={form.budget_free_upto} onChange={(e) => setForm({ ...form, budget_free_upto: e.target.value })} disabled={ro} data-testid="settings-budget-free-upto" /></Field>
            <People label="Operations Head(s)" ids={form.operations_ids} onChange={(v) => setForm({ ...form, operations_ids: v })} users={users} disabled={ro} testId="settings-operations" hint="Defaults to the COO role when empty." />
            <People label="Finance approvers" ids={form.finance_ids} onChange={(v) => setForm({ ...form, finance_ids: v })} users={users} disabled={ro} testId="settings-finance" hint="HODs of a FINANCE / ACCOUNTS department are also finance approvers. Finance / Accounts clears the bill at the end of every purchase." />
            <People label="Supplier payment approver (Finance head)" ids={form.pay_approver_ids} onChange={(v) => setForm({ ...form, pay_approver_ids: v })} users={users} disabled={ro} testId="settings-pay-approvers" empty="Nobody named — the Finance approvers above approve supplier payments" hint="Approves every advance / balance the buyer asks for on a PO (WhatsApp one-tap + e-mail with the PO PDF)." />
            <People label="Supplier payment maker (Accounts)" ids={form.payer_ids} onChange={(v) => setForm({ ...form, payer_ids: v })} users={users} disabled={ro} testId="settings-payers" empty="Nobody named — the Finance approvers above pay" hint="Gets an e-mail + WhatsApp once the Finance head approves; pays, records the bank reference and attaches the payment slip (required) — the supplier and the buyer are then told, slip attached." />
            <People label="Accounts team — told when a payment is asked" ids={form.pay_fyi_ids} onChange={(v) => setForm({ ...form, pay_fyi_ids: v })} users={users} disabled={ro} testId="settings-pay-fyi" empty="Nobody named — everyone in the FINANCE & ACCOUNTS department (plus the payment maker)" hint="WhatsApp + e-mail the moment a requester presses “Ask for payment” on a PO (the payment approver is asked separately)." />
            <People label="Monday summary — issued POs nobody asked to pay" ids={form.unasked_digest_ids} onChange={(v) => setForm({ ...form, unasked_digest_ids: v })} users={users} disabled={ro} testId="settings-unasked-digest" empty="Nobody named — no Monday summary" hint="Every Monday 10:00 UAE: WhatsApp + e-mail listing the issued POs where nobody has asked Accounts for payment yet (with the requester, days since issue and the due date)." />
            <People label="Late payments — daily list (5+ working days)" ids={form.late_pay_ids} onChange={(v) => setForm({ ...form, late_pay_ids: v })} users={users} disabled={ro} testId="settings-late-pay" empty="Nobody named — no daily list" hint="Every working morning (Mon–Sat, 10:00 UAE) while any supplier payment has waited 5+ working days at its step: one WhatsApp + e-mail listing them all." />

            <div className="rounded-xl bg-paper p-3 space-y-3" data-testid="settings-md-block">
              <People label="Managing Director (final approval above the threshold)" ids={form.md_ids} onChange={(v) => setForm({ ...form, md_ids: v })} users={users} disabled={ro} testId="settings-md" empty="Nobody named — the MD role acts (else COO / Chairman)." hint="Not every request goes to the MD — only purchases and bills whose total is above the threshold below." />
              <Field label="MD threshold (AED, incl. VAT estimate)" hint="Requests above this amount add the Managing Director step after Operations, and POs above it get the Chairman / MD signature boxes below. 0 = never (nothing goes to them)."><Input type="number" min="0" step="500" value={form.md_threshold} onChange={(e) => setForm({ ...form, md_threshold: e.target.value })} disabled={ro} data-testid="settings-md-threshold" /></Field>
              <People label="Chairman / MD on PO signatures" ids={form.senior_signer_ids} onChange={(v) => setForm({ ...form, senior_signer_ids: v })} users={users} disabled={ro} testId="settings-senior-signers" empty="Nobody named — anyone may sign any PO." hint="These people sign and approve a PO only when it is above the MD threshold; below it (or with 0) their box is left out and the next person signs." />
            </div>
            <People label="Procurement team" ids={form.procurement_ids} onChange={(v) => setForm({ ...form, procurement_ids: v })} users={users} disabled={ro} testId="settings-procurement" hint="Raise POs, record quotations, manage suppliers. Anyone in a PROCUREMENT / PURCHASE department is also treated as procurement." />
            <People label="Can add / edit suppliers" ids={form.supplier_editor_ids} onChange={(v) => setForm({ ...form, supplier_editor_ids: v })} users={users} disabled={ro} testId="settings-supplier-editors" empty="Nobody named — only the Procurement team adds suppliers." hint="Add and edit supplier details (country, GSTIN / TRN, contacts) — no quote, PO or payment powers. The Procurement team can always." />
            <People label="See only their own requests & POs" ids={form.own_requests_only_ids} onChange={(v) => setForm({ ...form, own_requests_only_ids: v })} users={users} disabled={ro} testId="settings-own-only" empty="Nobody named — everyone sees their own plus their department's / categories' requests as usual." hint="These people see only the requests and POs they raised (plus anything they must approve) — not their category's or department's. A payer here still pays her own categories' POs and bills." />
            <People label="Can set a back-dated PO date" ids={form.po_date_editor_ids} onChange={(v) => setForm({ ...form, po_date_editor_ids: v })} users={users} disabled={ro} testId="settings-po-date-editors" empty="Nobody named — only SuperAdmins." hint="When a supplier asks for an earlier PO date (e.g. imports from India): they pick the date on Create PO, a draft or an issued PO (an issued PO gets a new PDF version to re-send), with a reason. The real created / issued times stay in the history. SuperAdmins can always." />
            <div className="rounded-xl bg-paper p-3" data-testid="settings-backdate-limit">
              <div className="grid sm:grid-cols-2 gap-3 items-end">
                <Field label="Back-date limit (days)" hint="How far back a PO can be dated — for everyone, incl. SuperAdmin. 0 = no back-dating."><Input type="number" min="0" max="365" step="1" value={form.po_backdate_max_days} onChange={(e) => setForm({ ...form, po_backdate_max_days: e.target.value })} disabled={!me?.can_edit_backdate_limit} data-testid="settings-po-backdate-days" /></Field>
                <Field label="Counted from"><select className="input" value={form.po_backdate_from} onChange={(e) => setForm({ ...form, po_backdate_from: e.target.value })} disabled={!me?.can_edit_backdate_limit} data-testid="settings-po-backdate-from">
                  <option value="created">The day the PO was created</option>
                  <option value="today">Today</option>
                </select></Field>
              </div>
              <div className="text-[11.5px] text-ink/50 mt-2" data-testid="settings-backdate-who">{me?.can_edit_backdate_limit ? 'Only SuperAdmin and 007 can change this limit.' : 'Only SuperAdmin and 007 can change this limit — read only for you.'}</div>
            </div>
            <People label="Quote scanners (scan only)" ids={form.quote_scanner_ids} onChange={(v) => setForm({ ...form, quote_scanner_ids: v })} users={users} disabled={ro} testId="settings-quote-scanners" empty="Nobody named — only the Procurement team can scan quotations." hint="Can scan a supplier quotation / proforma (app, web or WhatsApp) — it becomes a purchase request that goes through the normal approvals; no PO or supplier powers. Procurement team members scan already, no need to list them." />
            <People label="HO store issuers (Issue-from-HO requests)" ids={form.issue_ids} onChange={(v) => setForm({ ...form, issue_ids: v })} users={users} disabled={ro} testId="settings-issuers" empty="Nobody named yet — 'please issue' alerts fall back to the procurement team and HR." hint="Named store-keepers get the 'please issue' alerts (together with the category / dept head). When nobody is named, the procurement team and HR are alerted instead. Admins and procurement can always mark issued in an emergency." />
            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Field label="HO store branch" hint="Stock for issued catalogue items moves from this branch to the requesting store"><Input value={form.ho_branch} onChange={(e) => setForm({ ...form, ho_branch: e.target.value.toUpperCase() })} disabled={ro} data-testid="settings-ho-branch" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.bills_skip_operations} onChange={(e) => setForm({ ...form, bills_skip_operations: e.target.checked })} disabled={ro} data-testid="settings-bills-skip-ops" /> Bills skip the Operations Head step</label>
            </div>
            <div className="grid gap-2" data-testid="settings-chain-toggles">
              <label className="flex items-start gap-2 text-[13px] font-semibold"><input type="checkbox" className="mt-0.5" checked={form.senior_approval_paused} onChange={(e) => setForm({ ...form, senior_approval_paused: e.target.checked })} disabled={ro} data-testid="settings-senior-paused" /><span>Pause MD / Chairman approval — final approval by Javeed at any amount<span className="block text-[11.5px] text-ink/45 font-normal">The MD threshold and the senior signers stay saved; while this is on, no request or PO goes to the MD / Chairman.</span></span></label>
              <label className="flex items-start gap-2 text-[13px] font-semibold"><input type="checkbox" className="mt-0.5" checked={form.purchase_finance_stage} onChange={(e) => setForm({ ...form, purchase_finance_stage: e.target.checked })} disabled={ro} data-testid="settings-purchase-finance" /><span>Purchases also need a Finance approval before the PO<span className="block text-[11.5px] text-ink/45 font-normal">Off (default): Finance joins at bill clearing only. Bills always need Finance.</span></span></label>
              <label className="flex items-start gap-2 text-[13px] font-semibold"><input type="checkbox" className="mt-0.5" checked={form.skip_store_head_ho} onChange={(e) => setForm({ ...form, skip_store_head_ho: e.target.checked })} disabled={ro} data-testid="settings-skip-store-head-ho" /><span>HO requests skip the Store Head step<span className="block text-[11.5px] text-ink/45 font-normal">Head Office is not a store — the Line Manager / HOD approval covers the need.</span></span></label>
              <label className="flex items-start gap-2 text-[13px] font-semibold"><input type="checkbox" className="mt-0.5" checked={form.admin_inbox_own_only} onChange={(e) => setForm({ ...form, admin_inbox_own_only: e.target.checked })} disabled={ro} data-testid="settings-admin-inbox-own" /><span>Admins see only their own steps in the inbox<span className="block text-[11.5px] text-ink/45 font-normal">Other pending requests stay under “Approve on behalf” on the Approvals page and in All requests.</span></span></label>
              <label className="flex items-start gap-2 text-[13px] font-semibold"><input type="checkbox" className="mt-0.5" checked={form.auto_setup_tickets} onChange={(e) => setForm({ ...form, auto_setup_tickets: e.target.checked })} disabled={ro} data-testid="settings-auto-setup-tickets" /><span>IT purchases open a Helpdesk setup ticket on approval<span className="block text-[11.5px] text-ink/45 font-normal">When an IT &amp; Electronics purchase is fully approved, a ticket goes straight to the IT team to create the user IDs / software access or set up and hand over the device. More can be raised from the request itself.</span></span></label>
            </div>
          </div>
        </Card>
        <div className="space-y-4">
          {caps.admin && <PageAccessCard users={users} />}
          <CategoriesCard users={users} canManage={caps.admin || caps.procurement} />
          <CategoryFollowersCard users={users} />
          <BudgetsCard branches={branches} />
          <SetupChecklistsCard />
          <SetupExtrasCard />
          <Card title="Tax & matching" className="rise rise-1" testId="settings-tax">
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="VAT %" hint="Applied to quotations and purchase orders"><Input type="number" step="any" value={form.vat_pct} onChange={(e) => setForm({ ...form, vat_pct: e.target.value })} disabled={ro} data-testid="settings-vat" /></Field>
              <Field label="Price tolerance ± %" hint="Invoice unit price may differ from the PO by this much and still match"><Input type="number" step="any" value={form.price_tolerance_pct} onChange={(e) => setForm({ ...form, price_tolerance_pct: e.target.value })} disabled={ro} data-testid="settings-tolerance" /></Field>
            </div>
          </Card>
          <CurrencySettingsCard data={data} canEdit={!!(caps.admin || caps.finance)} />
          <Card title="Company details (on PO PDF)" className="rise rise-2" testId="settings-company">
            <div className="grid gap-3">
              <LogoBox logo={data?.company_logo} canManage={caps.admin} onChanged={reload} />
              <Field label="Company name"><Input value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} disabled={ro} data-testid="settings-company-name" /></Field>
              <Field label="Address"><Input value={form.company_address} onChange={(e) => setForm({ ...form, company_address: e.target.value })} disabled={ro} /></Field>
              <Field label="TRN"><Input value={form.company_trn} onChange={(e) => setForm({ ...form, company_trn: e.target.value })} disabled={ro} data-testid="settings-company-trn" /></Field>
              <Field label="Trade licence no." hint="Printed with the TRN on POs, payment statements and goods receipts"><Input value={form.company_trade_licence} onChange={(e) => setForm({ ...form, company_trade_licence: e.target.value })} disabled={ro} maxLength={30} data-testid="settings-company-trade-licence" /></Field>
              <ImportBuyerFields form={form} setForm={setForm} ro={ro} />
              <Field label="Bank-change alert e-mails" hint="E-mailed when the bank on a bill differs from the supplier's card (comma separated)"><Input value={form.bank_alert_emails} onChange={(e) => setForm({ ...form, bank_alert_emails: e.target.value })} disabled={ro} placeholder="nishkaone@nishkajewellery.com" data-testid="settings-bank-alert-emails" /></Field>
              <Field label="Import code (Dubai Customs)" hint="Fixed once — printed under Invoice to on every PO to a supplier outside the UAE (India / other country). Leave blank to print nothing."><Input value={form.company_import_code} onChange={(e) => setForm({ ...form, company_import_code: e.target.value.toUpperCase() })} disabled={ro} maxLength={30} placeholder="e.g. AE-1234567" data-testid="settings-company-import-code" /></Field>
              <Field label="Company phone" hint="Office landline printed in the Delivery-to / Invoice-to blocks — leave blank to print no phone (never a personal mobile)"><Input value={form.company_phone} onChange={(e) => setForm({ ...form, company_phone: e.target.value })} disabled={ro} data-testid="settings-company-phone" /></Field>
              <Field label="PO valid for (days)" hint="“Valid till” = PO date + this many days"><Input type="number" min="0" max="365" value={form.po_valid_days} onChange={(e) => setForm({ ...form, po_valid_days: e.target.value })} disabled={ro} data-testid="settings-po-valid-days" /></Field>
              <Field label="Payment terms & other remarks (one per line)" hint="Printed at the bottom of every PO PDF"><Textarea rows={5} value={form.po_terms} onChange={(e) => setForm({ ...form, po_terms: e.target.value })} disabled={ro} data-testid="settings-po-terms" /></Field>
              <p className="text-[12px] text-ink/55">Delivery-to on the PDF uses the ordering store's address and phone from <b>Branch Management</b> (falls back to the HO address above). Signatures: each signer draws or uploads theirs once under <b>My signature</b> (sidebar) — or Profile → Signature in the app; admins can also set them in Employee Management.</p>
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
              <Field label="Aging limit (working days, Mon–Sat)" hint="A requisition sitting at one stage longer than this nudges the approver(s) and the requester — and keeps nudging every N working days while it stays stuck. Reminder #2 also copies each approver's own manager / HOD; reminder #3 onwards also copies the people below. Checked hourly 08:00–20:00 UAE."><Input type="number" min="0.5" max="30" step="0.5" value={form.aging_working_days} onChange={(e) => setForm({ ...form, aging_working_days: e.target.value })} disabled={ro} data-testid="settings-aging-days" /></Field>
              <label className="flex items-center gap-2 text-[13px] font-semibold mb-6"><input type="checkbox" checked={form.aging_enabled} onChange={(e) => setForm({ ...form, aging_enabled: e.target.checked })} disabled={ro} data-testid="settings-aging-enabled" /> Aging nudges enabled</label>
            </div>
            <div className="mb-3"><People label="Copied from the 3rd reminder (escalation contacts)" ids={form.aging_cc_ids} onChange={(v) => setForm({ ...form, aging_cc_ids: v })} users={users} disabled={ro} testId="settings-aging-cc" empty="Nobody — Javeed (007) is copied by default." hint="Reminder #2 copies the stuck approver's manager / HOD automatically; from reminder #3 these people are copied too." /></div>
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
                  <li key={r.pr_id} data-testid={`aging-result-${r.number}`}><span className="num font-bold">{r.number}</span> · {r.branch} · {r.stage_label} · <span className="text-amber font-bold">{r.aging_days} d</span> — {r.skipped ? <span className="text-ink/50">{r.skipped}</span> : r.would_notify ? `reminder #${r.nudge_no || 1}: would notify ${r.would_notify.map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}${r.would_cc?.length ? ` · cc ${r.would_cc.map((p) => p.name.split(' ')[0]).join(', ')}` : ''}${r.requester ? ` + requester ${r.requester.name.split(' ')[0]}` : ''}` : `reminder #${r.nudge_no || 1}: nudged ${(r.nudged || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}${r.cc?.length ? ` · cc ${r.cc.map((p) => p.name.split(' ')[0]).join(', ')}` : ''}`}</li>))}</ul>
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
          <Card title="Supplier confirmation chase" className="rise rise-4" testId="settings-ack-chase">
            <p className="text-[12.5px] text-ink/60 mb-3">When a PO is e-mailed to a supplier it carries a one-tap “confirm” link. If nothing comes back after <b>2 working days (Mon–Sat)</b> the supplier is chased — a WhatsApp to the number on the supplier card and / or the PO e-mail re-sent with the PDF — every 2 working days, from 10:00 UAE. Each reminder e-mail <b>copies the PO creator, the requester and the requesting department</b> (line manager / HOD, department and category heads). When the automatic reminders are used up the same people, Vibin and the procurement team are told on WhatsApp, e-mail and in the app.</p>
            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Field label="How persistent" hint="In the last option the buyer is told after the 3rd reminder and the chase carries on."><select className="input" value={form.ack_chase_mode} onChange={(e) => setForm({ ...form, ack_chase_mode: e.target.value })} disabled={ro} data-testid="settings-ack-mode">
                <option value="once">Once, then tell the buyer</option>
                <option value="three">Every 2 working days, 3 times, then tell the buyer</option>
                <option value="forever">Every 2 working days until confirmed</option>
              </select></Field>
              <div className="flex flex-col gap-2 mb-1">
                <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={form.ack_chase_whatsapp} onChange={(e) => setForm({ ...form, ack_chase_whatsapp: e.target.checked })} disabled={ro} data-testid="settings-ack-wa" /> WhatsApp the supplier</label>
                <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={form.ack_chase_email} onChange={(e) => setForm({ ...form, ack_chase_email: e.target.checked })} disabled={ro} data-testid="settings-ack-email" /> Re-send the PO e-mail with each reminder</label>
                <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={form.grn_proof_to_supplier} onChange={(e) => setForm({ ...form, grn_proof_to_supplier: e.target.checked })} disabled={ro} data-testid="settings-grn-proof" /> Send the signed delivery note to the supplier as proof of delivery</label>
              </div>
            </div>
            {(caps.admin || caps.procurement || caps.finance) && (
              <div className="flex flex-wrap gap-2 mt-2">
                <button className="btn-ghost" disabled={ackBusy} onClick={() => runAck(true)} data-testid="settings-ack-preview"><Clock size={15} /> Preview unconfirmed POs</button>
                <button className="btn-dark" disabled={ackBusy} onClick={() => { if (window.confirm('Chase every supplier whose confirmation is overdue now (WhatsApp / e-mail per the switches above)?')) runAck(false); }} data-testid="settings-ack-run"><Send size={15} /> Chase now</button>
              </div>
            )}
            {ack && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-ack-result">
                <div className="font-bold mb-1">{ack.dry ? 'Preview' : 'Sent'} · {ack.checked} unconfirmed PO(s){ack.dry ? '' : ` · ${ack.sent} chased · ${ack.escalated || 0} buyer(s) told`}</div>
                <div className="text-ink/55 mb-1">{ack.rule}</div>
                {!ack.results?.length && <div className="text-ink/55">Every e-mailed purchase order has been confirmed.</div>}
                <ul className="space-y-1">{(ack.results || []).map((r) => (
                  <li key={r.po_id} data-testid={`ack-result-${r.number}`}><span className="num font-bold">{r.number}</span> · {r.branch} · {r.supplier} · <span className="text-amber font-bold">{r.waiting_days} wd</span> · {r.reminders} automatic reminder(s){r.escalated ? ' · buyer told' : ''} — {r.skipped ? <span className="text-ink/50">{r.skipped}</span> : r.would_send ? `would chase ${[r.phone ? 'WhatsApp' : null, r.to ? 'e-mail' : null].filter(Boolean).join(' + ') || '(no contact!)'}` : r.error ? <span className="text-rust">{r.error}</span> : `chased: WhatsApp ${r.sent?.whatsapp} · e-mail ${r.sent?.email}${r.escalation ? ' · buyer told' : ''}`}</li>))}</ul>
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
          <Card title="PO copy reminders" className="rise rise-4" testId="settings-po-copy">
            <p className="text-[12.5px] text-ink/60 mb-3">When a purchase order is recorded on a request (raised in the ERP) without the PO copy attached, the person who recorded it gets a WhatsApp + in-app nudge the next day from 10:00 UAE (Mon–Sat) — daily, at most three times; the third one copies the HOD Supply Chain. Attaching the PO copy stops it — <b>replying to the WhatsApp reminder with a photo / PDF of the PO attaches it automatically</b>.</p>
            {(caps.admin || caps.procurement || caps.finance) && (
              <div className="flex flex-wrap gap-2">
                <button className="btn-ghost" disabled={copyBusy} onClick={() => runPoCopy(true)} data-testid="settings-po-copy-preview"><Clock size={15} /> Preview missing PO copies</button>
                <button className="btn-dark" disabled={copyBusy} onClick={() => { if (window.confirm('Remind every recorder now whose PO copy is still missing (ignores the once-a-day rule)?')) runPoCopy(false); }} data-testid="settings-po-copy-run"><Send size={15} /> Send reminders now</button>
                <button className="btn-ghost" onClick={loadInbox} data-testid="settings-po-copy-inbox-btn">WhatsApp replies</button>
              </div>
            )}
            {inbox && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-po-copy-inbox">
                <div className="font-bold mb-1">PO copies received on WhatsApp · {inbox.attached_30d} attached so far</div>
                {inbox.webhook_url ? <div className="text-ink/60 break-all">IT: paste this URL into ConnectPanels → WhatsApp → <b>Incoming message webhook</b>: <code className="num text-[11px]" data-testid="settings-po-copy-webhook-url">{inbox.webhook_url}</code></div> : <div className="text-amber">PUBLIC_BASE_URL is not set on the server — the webhook URL cannot be built yet.</div>}
                {!inbox.recent?.length && <div className="text-ink/50 mt-1">No WhatsApp replies received yet.</div>}
                <ul className="mt-1 space-y-0.5">{(inbox.recent || []).map((r, i) => <li key={i} data-testid={`po-copy-inbox-row-${i}`}><span className="num text-ink/50">{fmtDateTime(r.received_at)}</span> · {r.phone || 'no phone'} · {r.media ? 'photo/PDF' : 'text'}{r.text ? ` “${r.text.slice(0, 40)}”` : ''} → <b>{r.result?.outcome}</b>{r.result?.pr ? ` · ${r.result.pr}` : ''}</li>)}</ul>
              </div>
            )}
            {poCopy && (
              <div className="mt-3 rounded-xl bg-paper p-3 text-[12.5px]" data-testid="settings-po-copy-result">
                <div className="font-bold mb-1">{poCopy.dry ? 'Preview' : 'Sent'} · {poCopy.checked} PO(s) without a copy{poCopy.dry ? '' : ` · ${poCopy.nudged} reminded`}</div>
                {!poCopy.results?.length && <div className="text-ink/55">Every recorded PO has its copy attached (or was recorded today).</div>}
                <ul className="space-y-1">{(poCopy.results || []).map((r) => (
                  <li key={r.pr_id} data-testid={`po-copy-result-${r.number}`}><span className="num font-bold">{r.number}</span> · {r.po_number}{r.supplier ? ` · ${r.supplier}` : ''} · recorded by {r.recorded_by || '—'} {r.hours < 48 ? `${Math.round(r.hours)} h` : `${Math.round(r.hours / 24)} d`} ago — {r.skipped ? <span className="text-ink/50">{r.skipped}</span> : r.would_notify ? `would remind ${r.would_notify.map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'}${r.final ? ' (final, HOD copied)' : ''}` : `reminded ${(r.nudged || []).map((p) => p.name.split(' ')[0]).join(', ') || 'nobody'} (#${r.n}${r.final ? ', final — HOD copied' : ''})`}</li>))}</ul>
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
