import React, { useEffect, useState } from 'react';
import { Repeat, MousePointerClick, Inbox, Zap } from 'lucide-react';
import { post, put } from '../api';
import { Modal, Field, Input, Select, Textarea, Notice, useToast } from '../ui';
import { SupplierPicker } from './SupplierPicker';

/* pt.645 — add / edit a subscription: what it is, the company it is paid to, how much, which day, and how the bill is raised.
   pt.646 — billed monthly, every 3 months or yearly; what a forwarded invoice does when the bill is not raised yet. */
export const blankSub = (lk, me, patch = {}) => ({ sub_id: null, name: '', supplier_id: null, supplier_name: '', amount_incl_vat: '', vat_amount: '', currency: 'AED', category_id: 'services',
  branch: lk?.ho_branch || 'HO', for_department: '', bill_day: 1, mode: 'tap', frequency: 'monthly', on_invoice: 'wait', first_month: '', owner_id: me?.employee_id || '', paid_by: '', notes: '', ...patch });
export const subToForm = (s) => ({ ...s, vat_amount: s.vat_amount ?? '', owner_id: s.owner?.employee_id || '', frequency: s.frequency || 'monthly', on_invoice: s.on_invoice || 'wait' });

const MODES = [
  { key: 'auto', icon: Repeat, title: 'By itself', text: 'On the bill day the bill is created and sent for approval. The person responsible is told and can attach the invoice.' },
  { key: 'tap', icon: MousePointerClick, title: 'One tap', text: 'On the bill day the person responsible gets a reminder and raises the bill with one tap.' },
];
const FREQ = [['monthly', 'Monthly', 'every month'], ['quarterly', 'Every 3 months', 'every 3 months'], ['yearly', 'Yearly', 'every year']];
const ON_INVOICE = [
  { key: 'wait', icon: Inbox, title: 'Keep it for the bill', text: 'The invoice waits with the subscription and attaches itself as soon as the bill is raised.' },
  { key: 'raise', icon: Zap, title: 'Raise the bill now', text: 'The forwarded invoice raises the bill for approval straight away and is attached to it.' },
];
const monthsFrom = (iso, n) => { const [y, m] = iso.split('-').map(Number); return Array.from({ length: n }, (_, i) => { const d = new Date(Date.UTC(y, m - 1 + i, 1)); return { v: d.toISOString().slice(0, 7), label: d.toLocaleString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }) }; }); };

export function SubscriptionModal({ form: initial, lookups, suppliers = [], month, canManageAll, me, onClose, onSaved }) {
  const toast = useToast();
  const [form, setForm] = useState(initial);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { setForm(initial); setErr(''); }, [initial]);
  if (!initial || !form) return null;   // closed (the form state follows one render later)
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const every = (FREQ.find((x) => x[0] === form.frequency) || FREQ[0])[2];
  const months = monthsFrom(month, form.frequency === 'monthly' ? 3 : 12);
  if (form.first_month && !months.some((x) => x.v === form.first_month)) months.unshift(monthsFrom(form.first_month, 1)[0]);
  const users = lookups?.users || [];
  const save = async () => {
    if (form.name.trim().length < 2) { setErr('What is the subscription? Type its name, e.g. Canva Pro'); return; }
    if (!(Number(form.amount_incl_vat) > 0)) { setErr(`Type the amount paid ${every}`); return; }
    setBusy(true); setErr('');
    const body = { name: form.name, supplier_id: form.supplier_id || null, supplier_name: form.supplier_name || '', amount_incl_vat: Number(form.amount_incl_vat), vat_amount: form.vat_amount === '' ? null : Number(form.vat_amount),
      currency: form.currency, category_id: form.category_id, branch: form.branch, for_department: form.for_department || '', bill_day: Number(form.bill_day), mode: form.mode, frequency: form.frequency || 'monthly', on_invoice: form.on_invoice || 'wait', first_month: form.first_month || null,
      owner_id: form.owner_id || null, paid_by: form.paid_by || '', notes: form.notes || '' };
    try {
      const row = form.sub_id ? await put(`/api/procurement/subscriptions/${form.sub_id}`, body) : await post('/api/procurement/subscriptions', body);
      toast(form.sub_id ? `${row.name} saved` : `${row.name} added as ${row.number}`, 'success');
      onClose(); await onSaved?.(row);
    } catch (e) { setErr(e.detail || 'Could not save'); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={form.sub_id ? `Edit ${initial.name}` : 'New subscription'} width="max-w-2xl" testId="sub-modal">
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label="What is it?" hint="The app or service, as your team calls it"><Input value={form.name} onChange={(e) => set({ name: e.target.value })} placeholder="e.g. Canva Pro, ChatGPT Plus, Zoom" data-testid="sub-name" autoFocus /></Field>
        <Field label="Paid to" hint="The company on the invoice — never “Subscription” or “Online”. Not sure yet? Leave it blank: no bill is raised until it is added.">
          <SupplierPicker value={form.supplier_name} suppliers={suppliers.filter((s) => s.is_active !== false)} testId="sub-seller" placeholder="Type or pick the company…"
            onChange={(v) => set({ supplier_name: v, supplier_id: null })} onPick={(x) => x?.supplier && set({ supplier_id: x.supplier.supplier_id })} />
        </Field>
        <Field label="How often is it billed?" hint={form.frequency === 'monthly' ? 'A bill every month' : 'The person responsible is reminded a week before each renewal'}>
          <Select value={form.frequency} onChange={(e) => set({ frequency: e.target.value })} data-testid="sub-frequency">{FREQ.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
        </Field>
        <Field label="Bill day" hint="The day of the month its bill is raised">
          <Select value={form.bill_day} onChange={(e) => set({ bill_day: Number(e.target.value) })} data-testid="sub-bill-day">{Array.from({ length: 28 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}</Select>
        </Field>
        <Field label={`Amount ${every} (incl. VAT)`}>
          <div className="flex gap-2">
            <Select className="!w-24" value={form.currency} onChange={(e) => set({ currency: e.target.value })} data-testid="sub-currency">{(lookups?.bill_currencies || ['AED']).map((c) => <option key={c}>{c}</option>)}</Select>
            <Input type="number" min="0" step="any" value={form.amount_incl_vat} onChange={(e) => set({ amount_incl_vat: e.target.value })} data-testid="sub-amount" />
          </div>
        </Field>
        <Field label="VAT in that amount" hint={form.currency === 'AED' ? 'Blank = worked out from the VAT setting' : 'Blank = no VAT (foreign bill)'}><Input type="number" min="0" step="any" value={form.vat_amount} onChange={(e) => set({ vat_amount: e.target.value })} data-testid="sub-vat" /></Field>
        <Field label="First bill" hint={form.frequency === 'monthly' ? '' : `Then ${every} from that month`} className="sm:col-span-2">
          <Select value={form.first_month || ''} onChange={(e) => set({ first_month: e.target.value })} data-testid="sub-first-month">
            {!form.sub_id && <option value="">This month if the bill day is still ahead, else next month</option>}
            {months.map((x) => <option key={x.v} value={x.v}>{x.label}</option>)}
          </Select>
        </Field>
        <div className="sm:col-span-2">
          <div className="label">How is the bill raised?</div>
          <div className="grid sm:grid-cols-2 gap-2">{MODES.map((m) => (
            <button type="button" key={m.key} onClick={() => set({ mode: m.key })} aria-pressed={form.mode === m.key} data-testid={`sub-mode-${m.key}`}
              className={`text-left rounded-xl border px-4 py-3 transition-colors ${form.mode === m.key ? 'border-brand bg-brand-soft/60' : 'border-ink/10 hover:border-ink/25'}`}>
              <div className="font-extrabold text-[13px] inline-flex items-center gap-1.5"><m.icon size={14} className={form.mode === m.key ? 'text-brand' : 'text-ink/40'} /> {m.title}</div>
              <div className="text-[12px] text-ink/60 mt-0.5">{m.text}</div>
            </button>))}</div>
        </div>
        <div className="sm:col-span-2">
          <div className="label">The seller's invoice is forwarded by e-mail before the bill is raised</div>
          <div className="grid sm:grid-cols-2 gap-2">{ON_INVOICE.map((m) => (
            <button type="button" key={m.key} onClick={() => set({ on_invoice: m.key })} aria-pressed={form.on_invoice === m.key} data-testid={`sub-on-invoice-${m.key}`}
              className={`text-left rounded-xl border px-4 py-3 transition-colors ${form.on_invoice === m.key ? 'border-brand bg-brand-soft/60' : 'border-ink/10 hover:border-ink/25'}`}>
              <div className="font-extrabold text-[13px] inline-flex items-center gap-1.5"><m.icon size={14} className={form.on_invoice === m.key ? 'text-brand' : 'text-ink/40'} /> {m.title}</div>
              <div className="text-[12px] text-ink/60 mt-0.5">{m.text}</div>
            </button>))}</div>
        </div>
        <Field label="Category"><Select value={form.category_id} onChange={(e) => set({ category_id: e.target.value })} data-testid="sub-category">{(lookups?.categories || []).map((c) => <option key={c.category_id} value={c.category_id}>{c.name}</option>)}</Select></Field>
        <Field label="Store"><Select value={form.branch} onChange={(e) => set({ branch: e.target.value })} data-testid="sub-branch">{[...new Set([form.branch, ...(lookups?.branches || [])])].filter(Boolean).map((b) => <option key={b}>{b}</option>)}</Select></Field>
        <Field label="For department" hint="Optional — its head approves the bill too"><Select value={form.for_department || ''} onChange={(e) => set({ for_department: e.target.value })} data-testid="sub-department"><option value="">—</option>{(lookups?.departments || []).map((x) => <option key={x}>{x}</option>)}</Select></Field>
        <Field label="Person responsible" hint="The bill is raised in this person's name">
          {canManageAll ? <Select value={form.owner_id} onChange={(e) => set({ owner_id: e.target.value })} data-testid="sub-owner">{users.map((u) => <option key={u.employee_id} value={u.employee_id}>{u.name} ({u.employee_id})</option>)}</Select>
            : <Input value={users.find((u) => u.employee_id === form.owner_id)?.name || me?.name || ''} disabled data-testid="sub-owner" />}
        </Field>
        <Field label="Paid by" hint="Optional"><Input value={form.paid_by} onChange={(e) => set({ paid_by: e.target.value })} placeholder="e.g. company card ending 4321" data-testid="sub-paid-by" /></Field>
        <Field label="Notes" hint="Optional"><Textarea value={form.notes} onChange={(e) => set({ notes: e.target.value })} placeholder="Who uses it, plan, renewal terms…" data-testid="sub-notes" /></Field>
      </div>
      {err && <div className="mt-4"><Notice tone="error" testId="sub-error">{err}</Notice></div>}
      <div className="flex justify-end gap-2 mt-5">
        <button className="btn-ghost" onClick={onClose} data-testid="sub-cancel">Cancel</button>
        <button className="btn-primary" disabled={busy} onClick={save} data-testid="sub-save">{form.sub_id ? 'Save' : 'Add subscription'}</button>
      </div>
    </Modal>
  );
}
