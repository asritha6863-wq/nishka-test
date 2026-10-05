import React, { useEffect, useState } from 'react';
import { ChevronDown, Lock, Unlock, Save, Plus, X, Sparkles } from 'lucide-react';
import { get, put, post } from './api';
import { Spinner, Input, useToast, useAsync } from './ui';
import { money, fmtDateTime } from './format';

const fmt = (v) => money(v).replace('AED ', '');
const n = (v) => (v === '' || v == null ? 0 : Number(v) || 0);
const cleanVals = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== '' && v != null).map(([k, v]) => [k, Number(v)]));
const toEdit = (d) => ({ company: { ...(d.company || {}) }, by_store: Object.fromEntries(d.stores.map((s) => [s, { ...((d.by_store || {})[s] || {}) }])), heads: d.heads.filter((h) => !h.builtin).map(({ key, label }) => ({ key, label })) });

function HeadCell({ head, value, placeholder, suggestion, ro, onChange, onRemove, testId, compact }) {
  const v = value ?? '';
  return (
    <div className="min-w-0">
      {!compact && <div className="flex items-center justify-between gap-1"><span className="label !mb-0.5 truncate">{head.label}</span>{onRemove && <button className="text-ink/35 hover:text-rust" onClick={onRemove} aria-label={`Remove ${head.label}`} data-testid={`${testId}-remove`}><X size={12} /></button>}</div>}
      {ro ? <div className={`num font-extrabold ${compact ? 'text-[12px]' : 'text-[13px]'}`} data-testid={testId}>{v === '' ? <span className="text-ink/35 font-semibold">{placeholder || '—'}</span> : fmt(v)}</div>
        : <Input type="number" min="0" step="any" value={v} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} className={compact ? '!py-1 !px-2 !text-[12px] !rounded-lg' : ''} data-testid={testId} />}
      {suggestion != null && !ro && n(v) !== suggestion && <button className="text-[11px] text-brand font-bold mt-0.5 inline-flex items-center gap-1 hover:underline" onClick={() => onChange(String(suggestion))} title="Use the suggested figure" data-testid={`${testId}-use`}><Sparkles size={11} /> {fmt(suggestion)}</button>}
    </div>
  );
}

function LockPill({ lock }) {
  if (lock.locked) return <span className="pill bg-rust-soft text-rust" data-testid="overheads-lock"><Lock size={11} /> Locked since {lock.closes_ddmm}</span>;
  if (lock.unlocked_until) return <span className="pill bg-amber-soft text-amber" data-testid="overheads-lock"><Unlock size={11} /> Unlocked by {lock.unlocked_by} until {fmtDateTime(lock.unlocked_until)}</span>;
  return <span className="pill bg-moss-soft text-moss" data-testid="overheads-lock"><Unlock size={11} /> Open until {lock.closes_ddmm}</span>;
}

/* pt.323 — Salary · Incentive · Rent (+ extra heads) per month, company-wide + per store; Procurement spend + Overheads = Total month cost */
export function OverheadsBox({ month, procurementTotal }) {
  const toast = useToast();
  const { data, loading, reload } = useAsync(() => get(`/api/procurement/overheads?month=${month}`), [month]);
  const [edit, setEdit] = useState(null);
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState('');
  const [newHead, setNewHead] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) { setEdit(toEdit(data)); setNote(''); } }, [data]);
  if (loading || !data || !edit) return <div className="mt-4 pt-3 border-t border-ink/[0.06]"><Spinner label="Loading overheads…" /></div>;
  const ro = !data.can_edit || data.lock.locked;
  const heads = [...data.heads.filter((h) => h.builtin), ...edit.heads.map((h) => ({ ...h, builtin: false }))];
  const storesSum = (k) => data.stores.reduce((a, s) => a + n(edit.by_store[s]?.[k]), 0);
  const effective = (k) => (edit.company[k] === '' || edit.company[k] == null ? storesSum(k) : n(edit.company[k]));
  const overheadsTotal = heads.reduce((a, h) => a + effective(h.key), 0);
  const procTotal = procurementTotal ?? data.procurement_total ?? 0;
  const total = procTotal + overheadsTotal;
  const prevDelta = data.prev?.total_month_cost ? ((total - data.prev.total_month_cost) / data.prev.total_month_cost) * 100 : null;
  const sug = (k, store) => { const s = data.suggestions?.[k]; if (!s?.available) return null; const v = store ? s.by_store?.[store] : s.company; return v == null ? null : v; };
  const setCompany = (k, v) => setEdit((e) => ({ ...e, company: { ...e.company, [k]: v } }));
  const setStore = (s, k, v) => setEdit((e) => ({ ...e, by_store: { ...e.by_store, [s]: { ...(e.by_store[s] || {}), [k]: v } } }));
  const addHead = () => {
    const label = newHead.trim(); if (!label) return;
    const key = `x_${label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40) || 'head'}`;
    if (heads.some((h) => h.key === key || h.label.toLowerCase() === label.toLowerCase())) { toast('That head already exists', 'error'); return; }
    setEdit((e) => ({ ...e, heads: [...e.heads, { key, label }] })); setNewHead('');
  };
  const removeHead = (key) => setEdit((e) => {
    const { [key]: _c, ...company } = e.company;
    const by_store = Object.fromEntries(Object.entries(e.by_store).map(([s, vals]) => { const { [key]: _v, ...rest } = vals || {}; return [s, rest]; }));
    return { ...e, heads: e.heads.filter((h) => h.key !== key), company, by_store };
  });
  const save = async () => {
    setBusy(true);
    try {
      await put('/api/procurement/overheads', { month, company: cleanVals(edit.company), by_store: Object.fromEntries(data.stores.map((s) => [s, cleanVals(edit.by_store[s])])), heads: edit.heads, note });
      toast(`Overheads for ${data.label} saved`, 'success'); await reload();
    } catch (e) { toast(e.detail || 'Could not save overheads', 'error'); } finally { setBusy(false); }
  };
  const unlock = async (relock) => {
    setBusy(true);
    try { await post('/api/procurement/overheads/unlock', { month, relock }); toast(relock ? `${data.label} locked again` : `${data.label} unlocked for 24 hours`, 'success'); await reload(); }
    catch (e) { toast(e.detail || 'Could not change the lock', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="mt-4 pt-3 border-t border-ink/[0.06]" data-testid="overheads-box">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap"><span className="label !mb-0">Overheads · {data.label}</span><LockPill lock={data.lock} /></div>
        <div className="flex items-center gap-2 flex-wrap justify-end">
          {data.can_unlock && data.lock.past_deadline && (data.lock.locked
            ? <button className="btn-ghost btn-sm" disabled={busy} onClick={() => unlock(false)} data-testid="overheads-unlock"><Unlock size={13} /> Unlock 24 h</button>
            : <button className="btn-ghost btn-sm" disabled={busy} onClick={() => unlock(true)} data-testid="overheads-relock"><Lock size={13} /> Lock again</button>)}
          {!ro && <><div className="w-56"><Input placeholder="Note for the audit log (optional)" value={note} onChange={(e) => setNote(e.target.value)} className="!py-1.5" data-testid="overheads-note" /></div>
            <button className="btn-primary btn-sm" disabled={busy} onClick={save} data-testid="overheads-save"><Save size={13} /> Save overheads</button></>}
        </div>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3" data-testid="overheads-company">
        {heads.map((h) => <HeadCell key={h.key} head={h} value={edit.company[h.key]} placeholder={storesSum(h.key) ? `Σ stores ${fmt(storesSum(h.key))}` : 'AED / month'} suggestion={sug(h.key)} ro={ro} onChange={(v) => setCompany(h.key, v)} onRemove={!h.builtin && !ro ? () => removeHead(h.key) : null} testId={`overheads-company-${h.key}`} />)}
        {!ro && <div className="min-w-0"><span className="label !mb-0.5">Extra head</span><div className="flex items-center gap-1"><Input placeholder="e.g. Utilities" value={newHead} onChange={(e) => setNewHead(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addHead(); } }} data-testid="overheads-add-head-input" /><button className="btn-ghost btn-sm !px-2" onClick={addHead} aria-label="Add head" data-testid="overheads-add-head"><Plus size={14} /></button></div></div>}
      </div>
      <div className="text-[11px] text-ink/45 mt-1.5" data-testid="overheads-suggestion-notes">{data.suggestions?.salary?.note} · {data.suggestions?.incentive?.note}{!ro && (data.suggestions?.salary?.available || data.suggestions?.incentive?.available) ? <> · Tap a <Sparkles size={10} className="inline" /> figure to use it — you can still overtype.</> : null}</div>
      <button className="flex items-center gap-1 text-[12px] font-bold text-ink/65 mt-3 hover:text-ink" onClick={() => setOpen(!open)} data-testid="overheads-stores-toggle">
        <ChevronDown size={14} className={`transition-transform ${open ? '' : '-rotate-90'}`} /> By store ({data.stores.length}) · <span className="num">{fmt(data.stores.reduce((a, s) => a + heads.reduce((b, h) => b + n(edit.by_store[s]?.[h.key]), 0), 0))}</span>
      </button>
      {open && (
        <div className="overflow-x-auto mt-2">
          <table className="w-full text-[12px]" data-testid="overheads-stores">
            <thead><tr className="text-left text-ink/50"><th className="py-1 pr-2 font-bold">Store</th>{heads.map((h) => <th key={h.key} className="py-1 px-1 font-bold">{h.label}</th>)}<th className="py-1 pl-2 font-bold text-right">Total</th></tr></thead>
            <tbody className="divide-y divide-ink/[0.05]">
              {data.stores.map((s) => (
                <tr key={s} data-testid={`overheads-store-${s}`}>
                  <td className="py-1.5 pr-2 font-extrabold whitespace-nowrap">{s}</td>
                  {heads.map((h) => <td key={h.key} className="py-1 px-1 min-w-[110px]"><HeadCell compact head={h} value={edit.by_store[s]?.[h.key]} suggestion={sug(h.key, s)} ro={ro} onChange={(v) => setStore(s, h.key, v)} testId={`overheads-store-${s}-${h.key}`} /></td>)}
                  <td className="py-1.5 pl-2 num font-extrabold text-right whitespace-nowrap" data-testid={`overheads-store-total-${s}`}>{fmt(heads.reduce((b, h) => b + n(edit.by_store[s]?.[h.key]), 0))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="mt-3 rounded-xl bg-ink text-white px-4 py-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px]" data-testid="overheads-total-strip">
        <span className="text-white/70">Procurement spend</span><b className="num" data-testid="overheads-procurement">{money(procTotal)}</b>
        <span className="text-white/50">+</span><span className="text-white/70">Overheads</span><b className="num" data-testid="overheads-total">{money(overheadsTotal)}</b>
        <span className="text-white/50">=</span><span className="text-white/70">Total month cost</span><b className="num text-[16px]" data-testid="overheads-month-cost">{money(total)}</b>
        {prevDelta != null && <span className={`ml-auto text-[11.5px] font-bold ${prevDelta > 0 ? 'text-[#FCA5A5]' : 'text-[#86EFAC]'}`} data-testid="overheads-prev-delta">{prevDelta > 0 ? '▲' : '▼'} {Math.abs(prevDelta).toFixed(0)}% vs {data.prev.label} ({money(data.prev.total_month_cost)})</span>}
      </div>
      <div className="text-[11px] text-ink/40 mt-2" data-testid="overheads-footnote">{data.rule}{data.updated?.at ? ` · last saved ${fmtDateTime(data.updated.at)} by ${data.updated.by_name || data.updated.by}` : ''}{!data.can_edit && <span className="text-amber font-semibold"> · Read-only for you.</span>}</div>
    </div>
  );
}
