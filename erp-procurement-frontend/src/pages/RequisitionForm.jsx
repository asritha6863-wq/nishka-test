import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Plus, Trash2, Save, Send } from 'lucide-react';
import { get, post, put } from '../api';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Field, Input, Select, Textarea, useToast, Notice } from '../ui';
import { money } from '../format';

const blankLine = () => ({ line_id: Math.random().toString(36).slice(2, 10), item_id: '', description: '', qty: 1, unit: 'pcs', est_unit_price: 0 });

export default function RequisitionForm() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { me, caps } = useAuth();
  const [lk, setLk] = useState({ branches: [], items: [] });
  const [form, setForm] = useState({ branch: me?.branch_id || '', department: me?.department || '', needed_by: '', priority: 'normal', justification: '', lines: [blankLine()] });
  const [loading, setLoading] = useState(!!id);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    Promise.all([get('/api/procurement/lookups'), get('/api/procurement/items')]).then(([l, it]) => setLk({ branches: l.branches, items: it.items }));
    if (id) get(`/api/procurement/requisitions/${id}`).then((pr) => { setForm({ branch: pr.branch, department: pr.department || '', needed_by: pr.needed_by || '', priority: pr.priority, justification: pr.justification || '', lines: pr.lines.map((l) => ({ ...l, item_id: l.item_id || '' })) }); setLoading(false); }).catch((e) => { setErr(e.detail); setLoading(false); });
  }, [id]);

  const setLine = (i, patch) => setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }));
  const pickItem = (i, item_id) => {
    const it = lk.items.find((x) => x.item_id === item_id);
    setLine(i, it ? { item_id, description: it.name, unit: it.unit || 'pcs', est_unit_price: it.default_price || 0 } : { item_id: '' });
  };
  const total = form.lines.reduce((s, l) => s + Number(l.qty || 0) * Number(l.est_unit_price || 0), 0);
  const branches = caps.all_branches ? lk.branches : Array.from(new Set([me?.branch_id, ...(me?.assigned_branches || [])].filter(Boolean)));

  const save = async (submit) => {
    setErr(''); setBusy(true);
    try {
      const body = { ...form, needed_by: form.needed_by || null, submit, lines: form.lines.map((l) => ({ ...l, item_id: l.item_id || null, qty: Number(l.qty), est_unit_price: Number(l.est_unit_price || 0) })) };
      const pr = id ? await put(`/api/procurement/requisitions/${id}`, body) : await post('/api/procurement/requisitions', body);
      toast(submit ? `${pr.number} submitted for procurement review` : `${pr.number} saved as draft`, 'success');
      nav(`/requisitions/${pr.pr_id}`);
    } catch (e) { setErr(e.detail || 'Could not save'); } finally { setBusy(false); }
  };

  if (loading) return <Spinner />;
  return (
    <>
      <PageHeader eyebrow="Purchase requisition" title={id ? 'Edit requisition' : 'New requisition'} sub="Describe what the store needs; procurement will source and price it." />
      {err && <div className="mb-4"><Notice tone="error" testId="pr-form-error">{err}</Notice></div>}
      <div className="grid lg:grid-cols-[1fr_320px] gap-4 items-start">
        <div className="space-y-4">
          <Card title="Request details" className="rise" testId="pr-form-details">
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Store / deliver to"><Select value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} data-testid="pr-branch" disabled={!caps.all_branches && branches.length <= 1}>
                <option value="">Select store…</option>{branches.map((b) => <option key={b} value={b}>{b}</option>)}</Select></Field>
              <Field label="Department"><Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value.toUpperCase() })} placeholder="e.g. RETAIL, IT, MAINTENANCE" data-testid="pr-department" /></Field>
              <Field label="Needed by"><Input type="date" value={form.needed_by} onChange={(e) => setForm({ ...form, needed_by: e.target.value })} data-testid="pr-needed-by" /></Field>
              <Field label="Priority"><Select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} data-testid="pr-priority">
                {['low', 'normal', 'high', 'urgent'].map((p) => <option key={p} value={p}>{p[0].toUpperCase() + p.slice(1)}</option>)}</Select></Field>
            </div>
            <Field label="Justification" className="mt-4" hint="Why is this needed? Approvers read this first."><Textarea value={form.justification} onChange={(e) => setForm({ ...form, justification: e.target.value })} data-testid="pr-justification" placeholder="e.g. Display trays for the new silver counter opening 1 July" /></Field>
          </Card>
          <Card title="Lines" className="rise rise-1" testId="pr-form-lines" right={<button className="btn-ghost btn-sm" onClick={() => setForm((f) => ({ ...f, lines: [...f.lines, blankLine()] }))} data-testid="pr-add-line"><Plus size={14} /> Add line</button>}>
            <div className="space-y-3">
              {form.lines.map((l, i) => (
                <div key={l.line_id} className="grid grid-cols-12 gap-2 items-end rounded-xl bg-paper/70 p-3" data-testid={`pr-line-${i}`}>
                  <Field label="Catalogue item" className="col-span-12 sm:col-span-3"><Select value={l.item_id} onChange={(e) => pickItem(i, e.target.value)} data-testid={`pr-line-item-${i}`}><option value="">Free text</option>{lk.items.map((it) => <option key={it.item_id} value={it.item_id}>{it.code} · {it.name}</option>)}</Select></Field>
                  <Field label="Description" className="col-span-12 sm:col-span-4"><Input value={l.description} onChange={(e) => setLine(i, { description: e.target.value })} placeholder="What exactly is needed" data-testid={`pr-line-desc-${i}`} /></Field>
                  <Field label="Qty" className="col-span-4 sm:col-span-1"><Input type="number" min="0.001" step="any" value={l.qty} onChange={(e) => setLine(i, { qty: e.target.value })} data-testid={`pr-line-qty-${i}`} /></Field>
                  <Field label="Unit" className="col-span-4 sm:col-span-1"><Input value={l.unit} onChange={(e) => setLine(i, { unit: e.target.value })} data-testid={`pr-line-unit-${i}`} /></Field>
                  <Field label="Est. price" className="col-span-4 sm:col-span-2"><Input type="number" min="0" step="any" value={l.est_unit_price} onChange={(e) => setLine(i, { est_unit_price: e.target.value })} data-testid={`pr-line-price-${i}`} /></Field>
                  <div className="col-span-12 sm:col-span-1 flex justify-end"><button className="p-2 rounded-lg text-rust hover:bg-rust-soft" onClick={() => setForm((f) => ({ ...f, lines: f.lines.length > 1 ? f.lines.filter((_, j) => j !== i) : f.lines }))} data-testid={`pr-line-remove-${i}`} aria-label="Remove line"><Trash2 size={16} /></button></div>
                </div>
              ))}
            </div>
          </Card>
        </div>
        <Card title="Summary" className="rise rise-2 lg:sticky lg:top-6" testId="pr-form-summary">
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Lines</span><span className="num font-bold">{form.lines.length}</span></div>
          <div className="flex justify-between text-[13px] py-1"><span className="text-ink/60">Estimated total</span><span className="num font-extrabold text-lg" data-testid="pr-form-total">{money(total)}</span></div>
          <div className="mt-2 text-[12px] text-ink/50" data-testid="pr-form-chain-note">Approval chain: {(me?.chain || []).map((c) => c.label.replace(' approval', '')).join(' → ') || 'Store Head → Budget Controller → Operations Head → Finance'} → Procurement raises the PO.</div>
          <div className="flex flex-col gap-2 mt-4">
            <button className="btn-primary justify-center" disabled={busy || !form.branch} onClick={() => save(true)} data-testid="pr-submit"><Send size={15} /> Submit for approval</button>
            <button className="btn-ghost justify-center" disabled={busy || !form.branch} onClick={() => save(false)} data-testid="pr-save-draft"><Save size={15} /> Save as draft</button>
            <button className="btn-ghost justify-center !border-0" onClick={() => nav(-1)} data-testid="pr-cancel">Cancel</button>
          </div>
        </Card>
      </div>
    </>
  );
}
