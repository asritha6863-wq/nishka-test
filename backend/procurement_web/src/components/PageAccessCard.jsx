import React, { useEffect, useState } from 'react';
import { Check, RotateCcw, Save } from 'lucide-react';
import { get, put } from '../api';
import { Card, Field, Select, useToast, Notice } from '../ui';

/* pt.564 — who sees which Procurement page: defaults by job + a person's own ticked list (admins always see everything) */
function Defaults({ pages }) {
  return (
    <div className="grid gap-1 text-[12.5px]" data-testid="page-access-defaults">
      {pages.map((p) => (
        <div key={p.route} className="flex items-center justify-between gap-3 border-b border-ink/5 py-1" data-testid={`page-default-${p.route === '/' ? 'dashboard' : p.route.slice(1)}`}>
          <span className="font-semibold">{p.label}</span><span className="text-ink/55 text-right">{p.group_label}</span>
        </div>
      ))}
    </div>
  );
}

function PersonPages({ person, ticks, setTicks, onSave, busy }) {
  const own = Array.isArray(person.own_pages);
  const toggle = (r) => setTicks(ticks.includes(r) ? ticks.filter((x) => x !== r) : [...ticks, r]);
  if (person.is_admin) return <Notice tone="info" testId="page-access-admin">{person.name} is an admin — admins always see every Procurement page.</Notice>;
  return (
    <div data-testid="page-access-person">
      {!person.has_module && <div className="mb-2"><Notice tone="warn" testId="page-access-no-module">{person.name} cannot open Procurement at all yet — these pages only apply once Procurement is given in Permission Center → Employee Overrides.</Notice></div>}
      <div className="text-[12px] text-ink/60 mb-2" data-testid="page-access-mode">{own ? <><b className="text-ink">Own list</b> — exactly the ticked pages.</> : <><b className="text-ink">Job default</b> — ticking and saving makes this their own list.</>}</div>
      <div className="grid sm:grid-cols-2 gap-1.5 mb-3">
        {person.catalog.map((p) => (
          <label key={p.route} className="flex items-start gap-2 text-[13px] cursor-pointer" data-testid={`page-tick-${p.route === '/' ? 'dashboard' : p.route.slice(1)}`}>
            <input type="checkbox" className="mt-0.5" checked={ticks.includes(p.route)} onChange={() => toggle(p.route)} />
            <span><span className="font-semibold">{p.label}</span>{person.job_pages.includes(p.route) && <span className="block text-[11px] text-ink/45">in their job default</span>}</span>
          </label>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" onClick={() => onSave(ticks)} disabled={busy} data-testid="page-access-save"><Save size={14} /> Save their pages</button>
        {own && <button className="btn-ghost" onClick={() => onSave(null)} disabled={busy} data-testid="page-access-reset"><RotateCcw size={14} /> Back to job default</button>}
      </div>
    </div>
  );
}

export function PageAccessCard({ users }) {
  const toast = useToast();
  const [ov, setOv] = useState(null);
  const [eid, setEid] = useState('');
  const [person, setPerson] = useState(null);
  const [ticks, setTicks] = useState([]);
  const [busy, setBusy] = useState(false);
  const load = () => get('/api/procurement/page-access').then(setOv).catch(() => setOv({ pages: [], people: [] }));
  useEffect(() => { load(); }, []);
  const pick = async (id) => {
    setEid(id); setPerson(null);
    if (!id) return;
    try { const p = await get(`/api/procurement/page-access/${encodeURIComponent(id)}`); setPerson(p); setTicks(p.pages); } catch (e) { toast(e.detail || 'Could not load', 'error'); }
  };
  const save = async (pages) => {
    setBusy(true);
    try { const p = await put(`/api/procurement/page-access/${encodeURIComponent(eid)}`, { pages }); await load(); setPerson(p); setTicks(p.pages); toast(pages === null ? 'Back to the job default' : 'Pages saved', 'success'); }
    catch (e) { toast(e.detail || 'Save failed', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card title="Page access — who sees which Procurement page" className="rise" testId="settings-page-access">
      <p className="text-[12.5px] text-ink/60 mb-3">Each page opens for a group by job. Pick a person to give them their own list of pages (it also blocks pages opened from a link). Also in Permission Center → Employee Overrides.</p>
      <Field label="Person">
        <Select value={eid} onChange={(e) => pick(e.target.value)} data-testid="page-access-person-select">
          <option value="">Choose an employee…</option>
          {users.map((u) => <option key={u.employee_id} value={u.employee_id}>{u.employee_id} · {u.name}</option>)}
        </Select>
      </Field>
      {person && <div className="mt-3"><PersonPages person={person} ticks={ticks} setTicks={setTicks} onSave={save} busy={busy} /></div>}
      {!!ov?.people?.length && (
        <div className="mt-4" data-testid="page-access-own-lists">
          <div className="section-title mb-1">People with their own list · {ov.people.length}</div>
          {ov.people.map((p) => (
            <button key={p.employee_id} className="w-full text-left flex items-center justify-between gap-2 py-1.5 border-b border-ink/5 text-[12.5px] hover:bg-ink/[0.03]" onClick={() => pick(p.employee_id)} data-testid={`page-access-own-${p.employee_id}`}>
              <span><b>{p.name}</b> <span className="text-ink/45">{p.employee_id}</span></span><span className="text-ink/55"><Check size={12} className="inline" /> {p.pages.length} page{p.pages.length === 1 ? '' : 's'}</span>
            </button>
          ))}
        </div>
      )}
      <details className="mt-4"><summary className="text-[12.5px] font-semibold cursor-pointer" data-testid="page-access-defaults-toggle">Default group of every page</summary><div className="mt-2">{ov && <Defaults pages={ov.pages} />}</div></details>
    </Card>
  );
}
