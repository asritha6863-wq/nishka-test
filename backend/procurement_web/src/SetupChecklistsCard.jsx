import React, { useEffect, useState } from 'react';
import { Save, ListChecks, Trash2, ArrowUp, ArrowDown, Plus, RotateCcw } from 'lucide-react';
import { get, put } from './api';
import { Card, Spinner, Input, useToast, useAsync, Notice, Tabs } from './ui';

const KINDS = ['software', 'hardware', 'mixed'];

/* pt.318 — default tick-lists every new IT setup ticket starts with; IT Head / admins edit */
export function SetupChecklistsCard() {
  const toast = useToast();
  const { data, loading, reload, error } = useAsync(() => get('/api/tickets/setup/checklist-templates'), []);
  const [kind, setKind] = useState('software');
  const [draft, setDraft] = useState([]);
  const [add, setAdd] = useState('');
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) { setDraft(data.templates?.[kind] || []); setDirty(false); setAdd(''); } }, [data, kind]);

  if (loading && !data) return <Card title="IT setup checklists" testId="settings-setup-checklists"><Spinner /></Card>;
  if (error || !data) return <Card title="IT setup checklists" testId="settings-setup-checklists"><Notice tone="error">{String(error?.message || 'Could not load the default lists')}</Notice></Card>;
  const ro = !data.can_edit;
  const upd = (next) => { setDraft(next); setDirty(true); };
  const move = (i, d) => { const j = i + d; if (j < 0 || j >= draft.length) return; const n = [...draft]; [n[i], n[j]] = [n[j], n[i]]; upd(n); };
  const save = async (restore = false) => {
    const list = restore ? [] : [...draft, ...(add.trim() ? [add.trim()] : [])];
    if (!restore && !list.length) { toast('Add at least one item, or restore the default list', 'warn'); return; }
    setBusy(true);
    try { await put('/api/tickets/setup/checklist-templates', { [kind]: list }); toast(restore ? 'Default list restored' : 'Saved — new setup tickets start with this list', 'success'); reload(); }
    catch (e) { toast(e.detail || e.message || 'Could not save', 'error'); } finally { setBusy(false); }
  };

  return (
    <Card title="IT setup checklists" className="rise rise-3" testId="settings-setup-checklists"
      right={!ro && <button className="btn-primary btn-sm" disabled={busy || (!dirty && !add.trim())} onClick={() => save(false)} data-testid="settings-setup-checklists-save"><Save size={14} /> Save list</button>}>
      <p className="text-[12.5px] text-ink/60 mb-3 flex items-start gap-2"><ListChecks size={15} className="mt-0.5 shrink-0" />The steps IT ticks off on every new setup ticket (software access · device · both). Changes apply to new tickets only — open tickets keep their own list. Up to 25 items.</p>
      <Tabs testId="settings-setup-kind" value={kind} onChange={setKind} tabs={KINDS.map((k) => ({ value: k, label: data.kind_labels?.[k] || k, count: data.custom?.[k] ? '✎' : null }))} />
      <div className="text-[11.5px] text-ink/50 mb-2" data-testid="settings-setup-state">{data.custom?.[kind] ? `Customised list${data.updated?.at ? ` · last changed by ${data.updated.by_name || data.updated.by}` : ''}` : 'Using the built-in default list'}</div>
      <ol className="space-y-1.5" data-testid="settings-setup-list">
        {draft.map((label, i) => (
          <li key={i} className="flex items-center gap-2" data-testid={`settings-setup-item-${i}`}>
            <span className="w-5 text-right text-[12px] text-ink/40 font-bold">{i + 1}.</span>
            {ro ? <span className="flex-1 text-[13px]">{label}</span> : <Input value={label} onChange={(e) => upd(draft.map((x, j) => (j === i ? e.target.value : x)))} data-testid={`settings-setup-input-${i}`} />}
            {!ro && (
              <>
                <button className="btn-ghost btn-sm !px-2" disabled={i === 0} onClick={() => move(i, -1)} title="Move up" data-testid={`settings-setup-up-${i}`}><ArrowUp size={14} /></button>
                <button className="btn-ghost btn-sm !px-2" disabled={i === draft.length - 1} onClick={() => move(i, 1)} title="Move down" data-testid={`settings-setup-down-${i}`}><ArrowDown size={14} /></button>
                <button className="btn-ghost btn-sm !px-2 text-rust" onClick={() => upd(draft.filter((_, j) => j !== i))} title="Remove" data-testid={`settings-setup-remove-${i}`}><Trash2 size={14} /></button>
              </>
            )}
          </li>
        ))}
      </ol>
      {!ro ? (
        <div className="flex items-center gap-2 mt-3">
          <Input value={add} placeholder="Add an item — e.g. VPN profile installed" onChange={(e) => setAdd(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && add.trim()) { upd([...draft, add.trim()]); setAdd(''); } }} data-testid="settings-setup-add-input" />
          <button className="btn-ghost btn-sm" onClick={() => { if (add.trim()) { upd([...draft, add.trim()]); setAdd(''); } }} data-testid="settings-setup-add-btn"><Plus size={14} /> Add</button>
          {data.custom?.[kind] && <button className="btn-ghost btn-sm" disabled={busy} onClick={() => save(true)} data-testid="settings-setup-restore"><RotateCcw size={14} /> Restore default</button>}
        </div>
      ) : <Notice tone="info" testId="settings-setup-readonly">Only the IT Head or a procurement admin can change these lists.</Notice>}
    </Card>
  );
}
