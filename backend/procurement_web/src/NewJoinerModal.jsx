import React, { useEffect, useState } from 'react';
import { Dh } from './components/Money.jsx';
import { UserPlus, Search, Sparkles } from 'lucide-react';
import { get } from './api';
import { Modal, Input, Select, Field, Notice, useToast } from './ui';
import { DateInput } from './components/DateInput';

/* pt.329 — New Joiner Kit: pick an existing employee OR type the joiner; the designation's role profile supplies the
   catalogue items (laptop · phone · software…) and the access steps IT will do. */
export function NewJoinerModal({ open, onClose, onApply, branches = [], defaultBranch = '' }) {
  const toast = useToast();
  const [mode, setMode] = useState('existing');
  const [q, setQ] = useState('');
  const [people, setPeople] = useState([]);
  const [picked, setPicked] = useState(null);
  const [form, setForm] = useState({ name: '', designation: '', start_date: '', branch: defaultBranch });
  const [kit, setKit] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (!open) { setPicked(null); setKit(null); setQ(''); setPeople([]); setForm({ name: '', designation: '', start_date: '', branch: defaultBranch }); } }, [open, defaultBranch]);
  useEffect(() => {
    if (q.trim().length < 2) { setPeople([]); return; }
    const t = setTimeout(() => get(`/api/procurement/joiner-kit/people?q=${encodeURIComponent(q.trim())}`).then((r) => setPeople(r.people || [])).catch(() => setPeople([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => { get('/api/procurement/joiner-kit').then(setKit).catch(() => {}); }, [open]);

  const designation = mode === 'existing' ? picked?.designation || '' : form.designation;
  const [preview, setPreview] = useState(null);
  useEffect(() => {
    if (!designation) { setPreview(null); return; }
    const params = mode === 'existing' && picked ? `employee_id=${encodeURIComponent(picked.employee_id)}` : `designation=${encodeURIComponent(designation)}&name=${encodeURIComponent(form.name || 'new joiner')}`;
    get(`/api/procurement/joiner-kit?${params}`).then(setPreview).catch((e) => toast(e.detail || 'Could not load the kit', 'error'));
  }, [designation, picked, mode]);

  const apply = async () => {
    if (!preview) return;
    if (!preview.lines.length) { toast('This designation has no kit yet — add kit items to its access profile in Settings.', 'error'); return; }
    if (mode === 'typed' && !form.name.trim()) { toast('Type the joiner\'s name', 'error'); return; }
    setBusy(true);
    try {
      const joiner = mode === 'existing' ? { employee_id: picked.employee_id, name: picked.name, designation: picked.designation, start_date: form.start_date || null }
        : { employee_id: null, name: form.name.trim(), designation: form.designation, start_date: form.start_date || null };
      onApply({ joiner, lines: preview.lines, category_id: preview.category_id, title: preview.title, steps: preview.profile?.steps || [], branch: mode === 'existing' ? (picked.branch_id || form.branch) : form.branch });
      onClose();
    } finally { setBusy(false); }
  };

  return (
    <Modal open={open} onClose={onClose} title="New joiner kit" testId="joiner-modal">
      <p className="text-[12.5px] text-ink/60 mb-3 flex items-start gap-2"><UserPlus size={15} className="mt-0.5 shrink-0" />One tap fills the purchase request with everything the designation needs (laptop, phone, software…) and tells IT which logins to create. Kits are set per role in Settings → access profiles.</p>
      <div className="flex gap-2 mb-3">
        {[['existing', 'Already in the system'], ['typed', 'Not in the system yet']].map(([k, l]) => <button key={k} type="button" className={`pill !py-1.5 !px-3 ${mode === k ? 'bg-ink text-white' : 'bg-ink/5 text-ink'}`} onClick={() => setMode(k)} data-testid={`joiner-mode-${k}`}>{l}</button>)}
      </div>
      {mode === 'existing' ? (
        <div>
          <div className="relative"><Search size={14} className="absolute left-3 top-3 text-ink/40" /><Input className="!pl-8" value={q} onChange={(e) => { setQ(e.target.value); setPicked(null); }} placeholder="Search by name or employee ID…" data-testid="joiner-search" /></div>
          {!picked && people.length > 0 && (
            <div className="mt-2 rounded-xl border border-ink/10 divide-y divide-ink/5 max-h-56 overflow-y-auto" data-testid="joiner-people">
              {people.map((p) => <button key={p.employee_id} type="button" className="w-full text-left px-3 py-2 hover:bg-ink/5 text-[13px]" onClick={() => { setPicked(p); setQ(`${p.name} (${p.employee_id})`); }} data-testid={`joiner-person-${p.employee_id}`}><b>{p.name}</b> <span className="text-ink/50">· {p.employee_id} · {p.designation || '—'} · {p.branch_id || p.department || ''}</span></button>)}
            </div>
          )}
          {picked && <div className="mt-2 text-[12.5px]" data-testid="joiner-picked">Designation <b>{picked.designation || '—'}</b> · {picked.branch_id || picked.department || ''}</div>}
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Joiner's name"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Fathima Rahman" data-testid="joiner-name" /></Field>
          <Field label="Designation" hint={kit?.designations_with_kits?.length ? `Kits exist for: ${kit.designations_with_kits.join(', ')}` : 'No designation has a kit yet — add kit items in Settings → access profiles.'}>
            <Select value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} data-testid="joiner-designation">
              <option value="">Choose…</option>
              {(kit?.designations || []).map((d) => <option key={d} value={d}>{d}{kit?.designations_with_kits?.includes(d) ? ' ✓ kit' : ''}</option>)}
            </Select>
          </Field>
          <Field label="Store / department"><Select value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} data-testid="joiner-branch">{branches.map((b) => <option key={b} value={b}>{b}</option>)}</Select></Field>
        </div>
      )}
      <div className="mt-3"><Field label="Start date (optional)"><DateInput value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} data-testid="joiner-start" /></Field></div>
      {preview && (
        <div className="mt-4 rounded-xl bg-paper p-3" data-testid="joiner-preview">
          {preview.lines.length ? (
            <>
              <div className="text-[12px] font-bold mb-1 flex items-center gap-1.5"><Sparkles size={13} /> Kit for {preview.joiner?.designation} · {preview.profile?.name}</div>
              <ul className="text-[12.5px] space-y-0.5">{preview.lines.map((l) => <li key={l.item_id} data-testid={`joiner-line-${l.item_id}`}>• {l.description} × {l.qty} {l.unit}{l.est_unit_price ? <> · <Dh />{l.est_unit_price.toLocaleString()}</> : null}</li>)}</ul>
              {preview.profile?.steps?.length > 0 && <div className="text-[12px] text-ink/60 mt-2">IT will set up: {preview.profile.steps.join(' · ')}</div>}
            </>
          ) : <Notice tone="warn" testId="joiner-no-kit">No kit defined for <b>{preview.joiner?.designation || 'this designation'}</b> yet. Add kit items to its access profile in Settings, or build the lines by hand.</Notice>}
        </div>
      )}
      <div className="flex justify-end gap-2 mt-4">
        <button className="btn-ghost" onClick={onClose} data-testid="joiner-cancel">Cancel</button>
        <button className="btn-primary" disabled={busy || !preview?.lines?.length} onClick={apply} data-testid="joiner-apply"><UserPlus size={15} /> Fill the request</button>
      </div>
    </Modal>
  );
}
