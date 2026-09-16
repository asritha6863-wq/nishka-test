import React, { useEffect, useMemo, useState } from 'react';
import { Save, UserPlus, X } from 'lucide-react';
import { get, put } from '../api';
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
  useEffect(() => { if (data) setForm({ procurement_ids: data.procurement_ids || [], finance_ids: data.finance_ids || [], coo_threshold: data.coo_threshold, vat_pct: data.vat_pct, price_tolerance_pct: data.price_tolerance_pct, company_name: data.company_name || '', company_address: data.company_address || '', company_trn: data.company_trn || '' }); }, [data]);
  const ro = !caps.admin;
  const save = async () => { setBusy(true); try { await put('/api/procurement/settings', { ...form, coo_threshold: Number(form.coo_threshold), vat_pct: Number(form.vat_pct), price_tolerance_pct: Number(form.price_tolerance_pct) }); await refreshMe(); toast('Settings saved', 'success'); } catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); } };
  if (loading || !form) return <Spinner />;
  return (
    <>
      <PageHeader eyebrow="Configuration" title="Procurement settings" sub="Who approves what, and the thresholds the workflow enforces."
        actions={!ro && <button className="btn-primary" onClick={save} disabled={busy} data-testid="settings-save"><Save size={15} /> Save settings</button>} />
      {ro && <div className="mb-4"><Notice tone="info" testId="settings-readonly">Read-only — only SuperAdmin can change procurement settings.</Notice></div>}
      <div className="grid lg:grid-cols-2 gap-4 items-start">
        <Card title="Approval chain" className="rise" testId="settings-chain">
          <ol className="text-[13px] space-y-1 mb-5 text-ink/70">
            <li><b className="text-ink">1. Store Manager</b> raises the requisition for their store.</li>
            <li><b className="text-ink">2. Procurement</b> reviews, records supplier quotations, selects the best and forwards.</li>
            <li><b className="text-ink">3. Finance HOD</b> approves the spend.</li>
            <li><b className="text-ink">4. COO</b> approves only when the requisition total is above the threshold.</li>
          </ol>
          <div className="space-y-5">
            <People label="Procurement team" ids={form.procurement_ids} onChange={(v) => setForm({ ...form, procurement_ids: v })} users={users} disabled={ro} testId="settings-procurement" hint="Anyone in a PROCUREMENT / PURCHASE department is also treated as procurement." />
            <People label="Finance approvers" ids={form.finance_ids} onChange={(v) => setForm({ ...form, finance_ids: v })} users={users} disabled={ro} testId="settings-finance" hint="HODs of a FINANCE / ACCOUNTS department are also finance approvers." />
            <Field label="COO approval threshold (AED)" hint="Requisitions above this need COO sign-off after Finance. COO, Chairman and MD roles approve this stage."><Input type="number" min="0" step="any" value={form.coo_threshold} onChange={(e) => setForm({ ...form, coo_threshold: e.target.value })} disabled={ro} data-testid="settings-threshold" /></Field>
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
        </div>
      </div>
    </>
  );
}
