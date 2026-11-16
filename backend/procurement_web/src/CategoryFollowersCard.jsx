import React, { useMemo, useState } from 'react';
import { Eye, Pencil, Save, UserPlus, X } from 'lucide-react';
import { get, put } from './api';
import { Card, Spinner, Select, useToast, useAsync, Notice } from './ui';

/* pt.533 — Category followers: who sees EVERY request of a category (IT → Shanbacker + Mansur, Product → Vibin / Jeby / Dinesh).
   Anyone with Procurement can read; only 007 / Super Admin can change. */
export function CategoryFollowersCard({ users }) {
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => get('/api/procurement/category-followers'), []);
  const [edit, setEdit] = useState(null); // {category_id, ids}
  const [pick, setPick] = useState('');
  const [busy, setBusy] = useState(false);
  const byId = useMemo(() => Object.fromEntries((users || []).map((u) => [u.employee_id, u])), [users]);
  if (loading) return <Card title="Category followers" testId="settings-followers"><Spinner /></Card>;
  if (error || !data) return <Card title="Category followers" testId="settings-followers"><Notice tone="error" testId="settings-followers-error">{String(error?.detail || error?.message || 'Could not load the category followers')}</Notice></Card>;
  const save = async () => {
    setBusy(true);
    try { await put(`/api/procurement/category-followers/${edit.category_id}`, { employee_ids: edit.ids }); toast('Followers saved', 'success'); setEdit(null); await reload(); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  const rows = data.categories.filter((c) => c.is_active || c.followers.length);
  return (
    <Card title="Category followers — who sees every request" className="rise rise-2" testId="settings-followers">
      <p className="text-[12.5px] text-ink/60 mb-2">Followers see <b>every</b> request of the category — pending and completed. {data.always_all} {data.no_followers}</p>
      {!data.can_edit && <div className="mb-3"><Notice tone="info" testId="settings-followers-readonly">Read-only — only 007 and Super Admin can change followers.</Notice></div>}
      <ul className="divide-y divide-ink/[0.06]">
        {rows.map((c) => {
          const open = edit?.category_id === c.category_id;
          return (
            <li key={c.category_id} className="py-2.5" data-testid={`settings-followers-row-${c.category_id}`}>
              <div className="flex items-start gap-3">
                <div className="flex-1 min-w-0">
                  <div className="font-semibold text-[13.5px]">{c.name}{!c.is_active && <span className="ml-2 text-[11px] text-ink/45">(inactive)</span>}</div>
                  {!open && <div className="text-[12px] mt-0.5" data-testid={`settings-followers-list-${c.category_id}`}>
                    {c.followers.length ? <><Eye size={12} className="inline -mt-0.5 mr-1 text-brand" /><b>{c.followers.map((p) => `${p.name} (${p.employee_id})`).join(', ')}</b></>
                      : <span className="text-ink/45">No followers — 007, Finance, store & department heads</span>}
                  </div>}
                  {!open && !!c.named.length && <div className="text-[11.5px] text-ink/45 mt-0.5">Named on it: {c.named.map((p) => `${p.name} — ${p.as}`).join(' · ')}</div>}
                </div>
                {data.can_edit && !open && <button className="btn-ghost btn-sm" onClick={() => { setEdit({ category_id: c.category_id, ids: c.followers.map((p) => p.employee_id) }); setPick(''); }} data-testid={`settings-followers-edit-${c.category_id}`}><Pencil size={13} /> Edit</button>}
              </div>
              {open && <div className="mt-2 rounded-xl bg-paper p-3" data-testid="settings-followers-editor">
                <div className="flex flex-wrap gap-2 mb-2 min-h-[28px]">
                  {!edit.ids.length && <span className="text-[12px] text-ink/45 italic">Nobody — the category follows the default rules.</span>}
                  {edit.ids.map((id) => <span key={id} className="pill bg-ink text-white !py-1 !pl-3" data-testid={`settings-followers-chip-${id}`}>{byId[id]?.name || id} <span className="opacity-60 num">{id}</span>
                    <button onClick={() => setEdit({ ...edit, ids: edit.ids.filter((x) => x !== id) })} className="ml-1 rounded-full hover:bg-white/20 p-0.5" aria-label="Remove" data-testid={`settings-followers-remove-${id}`}><X size={12} /></button></span>)}
                </div>
                <div className="flex gap-2">
                  <Select value={pick} onChange={(e) => setPick(e.target.value)} data-testid="settings-followers-select"><option value="">Add a person…</option>
                    {(users || []).filter((u) => !edit.ids.includes(u.employee_id)).map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name} — {(u.role || '').replace(/_/g, ' ')}{u.department ? ` · ${u.department}` : ''}</option>)}</Select>
                  <button className="btn-ghost" disabled={!pick} onClick={() => { setEdit({ ...edit, ids: [...edit.ids, pick] }); setPick(''); }} data-testid="settings-followers-add"><UserPlus size={15} /> Add</button>
                </div>
                <div className="flex justify-end gap-2 pt-3">
                  <button className="btn-ghost" onClick={() => setEdit(null)} data-testid="settings-followers-cancel">Cancel</button>
                  <button className="btn-primary" disabled={busy} onClick={save} data-testid="settings-followers-save"><Save size={15} /> Save followers</button>
                </div>
              </div>}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
