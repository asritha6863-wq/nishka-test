import React, { useEffect, useMemo, useState } from 'react';
import { Save, Laptop, Users, Trash2, Plus, X, Eye, Package } from 'lucide-react';
import { get, put, post } from './api';
import { Card, Spinner, Input, Select, useToast, useAsync, Notice } from './ui';

/* pt.328 — extra setup steps per IT catalogue item + role / designation access profiles.
   New setup tickets get: kind list + the steps of every item on the PR + the requester's profile (PRs for a person). */

function StepList({ steps, onChange, ro, testId, placeholder }) {
  const [add, setAdd] = useState('');
  const commit = () => { const v = add.trim(); if (!v) return; onChange([...steps, v]); setAdd(''); };
  return (
    <div data-testid={testId}>
      <ol className="space-y-1.5">
        {steps.map((label, i) => (
          <li key={i} className="flex items-center gap-2" data-testid={`${testId}-item-${i}`}>
            <span className="w-5 text-right text-[12px] text-ink/40 font-bold">{i + 1}.</span>
            {ro ? <span className="flex-1 text-[13px]">{label}</span> : <Input value={label} onChange={(e) => onChange(steps.map((x, j) => (j === i ? e.target.value : x)))} data-testid={`${testId}-input-${i}`} />}
            {!ro && <button className="btn-ghost btn-sm !px-2 text-rust" onClick={() => onChange(steps.filter((_, j) => j !== i))} title="Remove" data-testid={`${testId}-remove-${i}`}><Trash2 size={14} /></button>}
          </li>
        ))}
        {!steps.length && <li className="text-[12.5px] text-ink/45 italic" data-testid={`${testId}-empty`}>No extra steps yet.</li>}
      </ol>
      {!ro && (
        <div className="flex items-center gap-2 mt-2">
          <Input value={add} placeholder={placeholder} onChange={(e) => setAdd(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') commit(); }} data-testid={`${testId}-add-input`} />
          <button className="btn-ghost btn-sm" onClick={commit} data-testid={`${testId}-add-btn`}><Plus size={14} /> Add</button>
        </div>
      )}
    </div>
  );
}

function ItemSteps({ data, reload, ro }) {
  const toast = useToast();
  const [itemId, setItemId] = useState('');
  const [draft, setDraft] = useState([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const items = data.items || [];
  const withSteps = useMemo(() => new Set(Object.keys(data.item_steps || {})), [data]);
  useEffect(() => { setDraft(itemId ? (data.item_steps?.[itemId] || []) : []); setDirty(false); }, [itemId, data]);
  const save = async (clear = false) => {
    setBusy(true);
    try { await put('/api/tickets/setup/checklist-templates', { item_steps: { [itemId]: clear ? [] : draft } }); toast(clear ? 'Steps removed for this item' : 'Saved — new setup tickets for this item include these steps', 'success'); reload(); }
    catch (e) { toast(e.detail || e.message || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  const name = items.find((i) => i.item_id === itemId)?.name;
  return (
    <div data-testid="settings-item-steps">
      <p className="text-[12.5px] text-ink/60 mb-2 flex items-start gap-2"><Laptop size={15} className="mt-0.5 shrink-0" />Extra steps per IT catalogue item — e.g. Laptop → “Install JewelStep client”, “Join domain”. Every item on the purchase request adds its steps to the setup ticket.</p>
      <div className="flex flex-wrap gap-2 mb-3" data-testid="settings-item-chips">
        {[...withSteps].map((id) => { const it = items.find((i) => i.item_id === id); return <button key={id} className={`pill !py-1 ${itemId === id ? 'bg-ink text-white' : 'bg-ink/5 text-ink'}`} onClick={() => setItemId(id)} data-testid={`settings-item-chip-${id}`}>{it?.name || id} <span className="opacity-60 num">{(data.item_steps[id] || []).length}</span></button>; })}
        {!withSteps.size && <span className="text-[12px] text-ink/45 italic" data-testid="settings-item-chips-empty">No item has extra steps yet — pick one below.</span>}
      </div>
      <Select value={itemId} onChange={(e) => setItemId(e.target.value)} data-testid="settings-item-select">
        <option value="">Choose an IT catalogue item…</option>
        {items.map((i) => <option key={i.item_id} value={i.item_id}>{i.name}{withSteps.has(i.item_id) ? ` · ${(data.item_steps[i.item_id] || []).length} step(s)` : ''}</option>)}
      </Select>
      {itemId && (
        <div className="mt-3 rounded-xl bg-paper p-3" data-testid="settings-item-editor">
          <div className="text-[12px] font-bold mb-2">{name}</div>
          <StepList steps={draft} onChange={(n) => { setDraft(n); setDirty(true); }} ro={ro} testId="settings-item-step" placeholder="e.g. Install JewelStep client" />
          {!ro && (
            <div className="flex items-center gap-2 mt-3">
              <button className="btn-primary btn-sm" disabled={busy || !dirty} onClick={() => save(false)} data-testid="settings-item-steps-save"><Save size={14} /> Save steps</button>
              {withSteps.has(itemId) && <button className="btn-ghost btn-sm text-rust" disabled={busy} onClick={() => { if (window.confirm(`Remove every extra step for ${name}?`)) save(true); }} data-testid="settings-item-steps-clear"><Trash2 size={14} /> Remove all</button>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function KitEditor({ kit, onChange, items, ro, t }) {
  const [pick, setPick] = useState('');
  const [qty, setQty] = useState('1');
  const byId = useMemo(() => Object.fromEntries((items || []).map((i) => [i.item_id, i])), [items]);
  const add = () => { if (!pick) return; const q = Math.max(1, Math.min(50, Number(qty) || 1)); onChange([...(kit || []).filter((k) => k.item_id !== pick), { item_id: pick, qty: q }]); setPick(''); setQty('1'); };
  return (
    <div data-testid={`${t}-kit`}>
      <div className="label flex items-center gap-1.5"><Package size={12} /> New-joiner kit (catalogue items)</div>
      <div className="flex flex-wrap gap-1.5 mb-2 min-h-[26px]">
        {(kit || []).map((k) => <span key={k.item_id} className="pill bg-moss-soft text-moss !py-1" data-testid={`${t}-kit-${k.item_id}`}>{byId[k.item_id]?.name || k.item_id} × {k.qty}{!ro && <button onClick={() => onChange(kit.filter((x) => x.item_id !== k.item_id))} className="ml-1 rounded-full hover:bg-black/10 p-0.5" aria-label="Remove"><X size={11} /></button>}</span>)}
        {!(kit || []).length && <span className="text-[12px] text-ink/45 italic">No kit yet — e.g. Laptop × 1, Mobile phone × 1, Software subscription × 1.</span>}
      </div>
      {!ro && (
        <div className="flex gap-2">
          <Select value={pick} onChange={(e) => setPick(e.target.value)} data-testid={`${t}-kit-select`}><option value="">Add a catalogue item…</option>{(items || []).map((i) => <option key={i.item_id} value={i.item_id}>{i.name}{i.category ? ` (${i.category})` : ''}</option>)}</Select>
          <Input type="number" min="1" max="50" value={qty} onChange={(e) => setQty(e.target.value)} className="!w-20" data-testid={`${t}-kit-qty`} />
          <button className="btn-ghost btn-sm" disabled={!pick} onClick={add} data-testid={`${t}-kit-add`}><Plus size={14} /></button>
        </div>
      )}
    </div>
  );
}

function ProfileEditor({ p, onChange, onRemove, designations, roles, ro, idx, items }) {
  const [pickD, setPickD] = useState('');
  const [pickR, setPickR] = useState('');
  const t = `settings-profile-${idx}`;
  return (
    <div className="rounded-xl border border-ink/10 bg-white p-3" data-testid={t}>
      <div className="flex items-center gap-2 mb-2">
        {ro ? <div className="font-bold text-[13px] flex-1">{p.name}</div> : <Input value={p.name} placeholder="Profile name — e.g. Sales Executive" onChange={(e) => onChange({ ...p, name: e.target.value })} data-testid={`${t}-name`} />}
        {!ro && <button className="btn-ghost btn-sm !px-2 text-rust" onClick={onRemove} title="Remove profile" data-testid={`${t}-remove`}><Trash2 size={14} /></button>}
      </div>
      <div className="label">Applies to designations</div>
      <div className="flex flex-wrap gap-1.5 mb-2 min-h-[26px]" data-testid={`${t}-designations`}>
        {(p.designations || []).map((d) => <span key={d} className="pill bg-ink text-white !py-1" data-testid={`${t}-desig-${d}`}>{d}{!ro && <button onClick={() => onChange({ ...p, designations: p.designations.filter((x) => x !== d) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove"><X size={11} /></button>}</span>)}
        {(p.roles || []).map((r) => <span key={r} className="pill bg-brand/15 text-brand !py-1" data-testid={`${t}-role-${r}`}>role: {r.replace(/_/g, ' ')}{!ro && <button onClick={() => onChange({ ...p, roles: p.roles.filter((x) => x !== r) })} className="ml-1 rounded-full hover:bg-black/10 p-0.5" aria-label="Remove"><X size={11} /></button>}</span>)}
        {!(p.designations || []).length && !(p.roles || []).length && <span className="text-[12px] text-ink/45 italic">Nobody yet — add a designation or a role.</span>}
      </div>
      {!ro && (
        <div className="grid sm:grid-cols-2 gap-2 mb-3">
          <div className="flex gap-2"><Select value={pickD} onChange={(e) => setPickD(e.target.value)} data-testid={`${t}-desig-select`}><option value="">Add a designation…</option>{designations.filter((d) => !(p.designations || []).includes(d)).map((d) => <option key={d} value={d}>{d}</option>)}</Select><button className="btn-ghost btn-sm" disabled={!pickD} onClick={() => { onChange({ ...p, designations: [...(p.designations || []), pickD] }); setPickD(''); }} data-testid={`${t}-desig-add`}><Plus size={14} /></button></div>
          <div className="flex gap-2"><Select value={pickR} onChange={(e) => setPickR(e.target.value)} data-testid={`${t}-role-select`}><option value="">Add an app role…</option>{roles.filter((r) => !(p.roles || []).includes(r)).map((r) => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}</Select><button className="btn-ghost btn-sm" disabled={!pickR} onClick={() => { onChange({ ...p, roles: [...(p.roles || []), pickR] }); setPickR(''); }} data-testid={`${t}-role-add`}><Plus size={14} /></button></div>
        </div>
      )}
      <div className="label">Accesses / steps IT must give</div>
      <StepList steps={p.steps || []} onChange={(n) => onChange({ ...p, steps: n })} ro={ro} testId={`${t}-step`} placeholder="e.g. JewelStep POS login" />
      <div className="mt-3"><KitEditor kit={p.kit || []} onChange={(n) => onChange({ ...p, kit: n })} items={items} ro={ro} t={t} /></div>
    </div>
  );
}

function RoleProfiles({ data, reload, ro }) {
  const toast = useToast();
  const [draft, setDraft] = useState(data.role_profiles || []);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setDraft(data.role_profiles || []); setDirty(false); }, [data]);
  const upd = (next) => { setDraft(next); setDirty(true); };
  const save = async () => {
    setBusy(true);
    try { await put('/api/tickets/setup/checklist-templates', { role_profiles: draft }); toast('Access profiles saved', 'success'); reload(); }
    catch (e) { toast(e.detail || e.message || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <div data-testid="settings-role-profiles">
      <p className="text-[12.5px] text-ink/60 mb-2 flex items-start gap-2"><Users size={15} className="mt-0.5 shrink-0" />What each role needs — e.g. Sales Executive → JewelStep POS login, Teams, e-mail. Added to the setup ticket when the purchase request is for a person with that designation / role (not for department-wide requests). The <b>kit</b> is what the “New joiner kit” button puts on a purchase request.</p>
      <div className="space-y-3">
        {draft.map((p, i) => <ProfileEditor key={p.profile_id || i} idx={i} p={p} ro={ro} items={data.all_items || []} designations={data.designations || []} roles={data.roles || []} onChange={(n) => upd(draft.map((x, j) => (j === i ? n : x)))} onRemove={() => upd(draft.filter((_, j) => j !== i))} />)}
        {!draft.length && <div className="text-[12.5px] text-ink/45 italic" data-testid="settings-role-profiles-empty">No access profiles yet.</div>}
      </div>
      {!ro && (
        <div className="flex items-center gap-2 mt-3">
          <button className="btn-ghost btn-sm" disabled={draft.length >= 20} onClick={() => upd([...draft, { name: '', designations: [], roles: [], steps: [], kit: [] }])} data-testid="settings-profile-add"><Plus size={14} /> Add profile</button>
          <button className="btn-primary btn-sm" disabled={busy || !dirty} onClick={save} data-testid="settings-role-profiles-save"><Save size={14} /> Save profiles</button>
        </div>
      )}
    </div>
  );
}

function Preview({ data }) {
  const [kind, setKind] = useState('hardware');
  const [itemId, setItemId] = useState('');
  const [eid, setEid] = useState('');
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try { const it = (data.items || []).find((i) => i.item_id === itemId); setOut(await post('/api/tickets/setup/checklist-preview', { kind, lines: it ? [{ item_id: it.item_id, description: it.name }] : [], for_employee_id: eid.trim() })); }
    catch (e) { setOut({ error: e.detail || e.message }); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl bg-paper p-3" data-testid="settings-setup-preview">
      <div className="text-[12px] font-bold mb-2 flex items-center gap-2"><Eye size={14} /> Try it — what list would a setup ticket get?</div>
      <div className="grid sm:grid-cols-4 gap-2 items-end">
        <Select value={kind} onChange={(e) => setKind(e.target.value)} data-testid="settings-preview-kind"><option value="software">Software access</option><option value="hardware">Device setup</option><option value="mixed">Device + software</option></Select>
        <Select value={itemId} onChange={(e) => setItemId(e.target.value)} data-testid="settings-preview-item"><option value="">No catalogue item</option>{(data.items || []).map((i) => <option key={i.item_id} value={i.item_id}>{i.name}</option>)}</Select>
        <Input value={eid} placeholder="For employee ID (e.g. 017)" onChange={(e) => setEid(e.target.value)} data-testid="settings-preview-eid" />
        <button className="btn-dark btn-sm" disabled={busy} onClick={run} data-testid="settings-preview-run">Preview list</button>
      </div>
      {out && (out.error ? <Notice tone="error">{out.error}</Notice> : (
        <ol className="mt-3 space-y-1 text-[12.5px]" data-testid="settings-preview-list">
          {out.for && <li className="text-ink/55 italic mb-1">For {out.for.name} · {out.for.designation || out.for.role}</li>}
          {out.items.map((it, i) => <li key={i} data-testid={`settings-preview-item-${i}`}><span className="num text-ink/40 font-bold mr-1">{i + 1}.</span>{it.label}{it.group && <span className="ml-2 pill bg-brand/15 text-brand">{it.group}</span>}</li>)}
        </ol>
      ))}
    </div>
  );
}

export function SetupExtrasCard() {
  const { data, loading, reload, error } = useAsync(() => get('/api/tickets/setup/checklist-templates'), []);
  if (loading && !data) return <Card title="Setup steps per item · role access profiles" testId="settings-setup-extras"><Spinner /></Card>;
  if (error || !data) return <Card title="Setup steps per item · role access profiles" testId="settings-setup-extras"><Notice tone="error">{String(error?.message || 'Could not load')}</Notice></Card>;
  const ro = !data.can_edit;
  return (
    <Card title="Setup steps per item · role access profiles" className="rise rise-3" testId="settings-setup-extras">
      <div className="space-y-5">
        <ItemSteps data={data} reload={reload} ro={ro} />
        <div className="border-t border-ink/10" />
        <RoleProfiles data={data} reload={reload} ro={ro} />
        <Preview data={data} />
        {ro && <Notice tone="info" testId="settings-setup-extras-readonly">Only the IT Head or a procurement admin can change these.</Notice>}
      </div>
    </Card>
  );
}
