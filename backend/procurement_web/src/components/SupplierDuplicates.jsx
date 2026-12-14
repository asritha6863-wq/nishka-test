import React, { useEffect, useState } from 'react';
import { GitMerge, ChevronDown, Pencil, ArrowLeftRight, Repeat } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { get, post } from '../api';
import { Card, Modal, Notice, Select, useToast } from '../ui';
import { fmtDate } from '../format';

/* pt.643 — one company, one supplier card: the same company added twice is merged; a name that is not a company ('Subscription') is renamed. */
const SOURCE = { quote_scan: 'from a scanned quotation', record_po: 'while recording a PO', import: 'imported from Excel' };
const tag = (s) => `${s.name} (${s.code || '—'})`;
const list = (o) => Object.entries(o || {}).map(([k, n]) => `${n} ${k}`).join(' · ');

/** Merge `others` into the kept card. `keep` may be empty — then the person picks which supplier to keep from `suppliers`. */
export function MergeModal({ merge, suppliers = [], onClose, onDone }) {
  const toast = useToast();
  const [keep, setKeep] = useState(null);
  const [others, setOthers] = useState([]);
  const [plan, setPlan] = useState(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { setKeep(merge?.keep || null); setOthers(merge?.others || []); setPlan(null); setErr(''); }, [merge]);
  useEffect(() => {
    if (!keep || !others.length) { setPlan(null); return undefined; }
    let on = true;
    setErr(''); setPlan(null);
    Promise.all(others.map((o) => post('/api/procurement/supplier-duplicates/merge', { keep_id: keep.supplier_id, merge_id: o.supplier_id, dry_run: true })))
      .then((rs) => on && setPlan(rs)).catch((e) => on && setErr(e.detail || 'These two cannot be merged'));
    return () => { on = false; };
  }, [keep, others]);
  if (!merge) return null;
  const swap = () => { setOthers([keep]); setKeep(others[0]); };
  const run = async () => {
    setBusy(true);
    try {
      for (const o of others) await post('/api/procurement/supplier-duplicates/merge', { keep_id: keep.supplier_id, merge_id: o.supplier_id });   // eslint-disable-line no-await-in-loop
      toast(`${others.map((o) => o.name).join(', ')} merged into ${keep.name}`, 'success');
      onClose(); await onDone?.();
    } catch (e) { setErr(e.detail || 'Merge failed'); } finally { setBusy(false); }
  };
  const pickable = suppliers.filter((s) => s.is_active !== false && !others.some((o) => o.supplier_id === s.supplier_id));
  return (
    <Modal open onClose={onClose} title="Merge suppliers" width="max-w-xl" testId="merge-modal">
      <div className="space-y-3 text-[13px]">
        <div className="rounded-xl bg-moss-soft/60 px-4 py-3" data-testid="merge-keep">
          <div className="label mb-1">Keep this card</div>
          {merge.keep ? <div className="font-extrabold">{keep ? tag(keep) : '—'}</div> : (
            <Select value={keep?.supplier_id || ''} onChange={(e) => setKeep(pickable.find((s) => s.supplier_id === e.target.value) || null)} data-testid="merge-keep-select">
              <option value="">— choose the supplier to keep —</option>
              {pickable.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{tag(s)}</option>)}
            </Select>)}
        </div>
        <div className="rounded-xl bg-rust-soft/60 px-4 py-3" data-testid="merge-close-card">
          <div className="label mb-1">Close {others.length > 1 ? 'these cards' : 'this card'} — everything on {others.length > 1 ? 'them' : 'it'} moves to the kept card</div>
          {others.map((o) => <div key={o.supplier_id} className="font-extrabold">{tag(o)}</div>)}
        </div>
        {keep && others.length === 1 && <button type="button" className="text-[12.5px] font-bold text-brand inline-flex items-center gap-1" onClick={swap} data-testid="merge-swap"><ArrowLeftRight size={13} /> Keep {others[0].name} instead</button>}
        {err && <Notice tone="error" testId="merge-error">{err}</Notice>}
        {plan && plan.map((p) => (
          <div key={p.merge.supplier_id} className="rounded-xl border border-ink/10 px-4 py-3 space-y-1" data-testid={`merge-preview-${p.merge.supplier_id}`}>
            <div data-testid="merge-moves"><b>Moves to {p.keep.name}:</b> {list(p.moves) || 'nothing — this card was never used'}</div>
            {!!p.filled.length && <div data-testid="merge-filled"><b>The kept card takes its:</b> {p.filled.join(', ')}</div>}
            {!!Object.keys(p.dropped).length && <div className="text-ink/60" data-testid="merge-dropped"><b>Not carried over</b> (the kept card has its own): {Object.entries(p.dropped).map(([k, v]) => `${k} ${v}`).join(' · ')}</div>}
          </div>))}
        <Notice tone="warn" testId="merge-warning">A merge cannot be undone. The closed card stays on the list as inactive, marked “merged”.</Notice>
      </div>
      <div className="flex justify-end gap-2 mt-5">
        <button className="btn-ghost" onClick={onClose} data-testid="merge-cancel">Cancel</button>
        <button className="btn-primary" disabled={busy || !plan || !!err} onClick={run} data-testid="merge-confirm"><GitMerge size={14} /> Merge</button>
      </div>
    </Modal>
  );
}

function Group({ g, canMerge, onMerge, onNotSame }) {
  const [keepId, setKeepId] = useState(g.keep_id);
  const keep = g.suppliers.find((s) => s.supplier_id === keepId) || g.suppliers[0];
  return (
    <div className="border-t border-ink/[0.06] px-4 py-3" data-testid={`sup-dup-group-${g.key}`}>
      <div className="text-[12px] text-ink/60 mb-2" data-testid={`sup-dup-why-${g.key}`}>{g.sure ? 'One company, added more than once' : 'Looks like one company'} — {g.why.join(' · ')}</div>
      <div className="overflow-auto">
        <table className="w-full text-[13px]">
          <thead><tr><th className="th w-16">Keep</th><th className="th">Supplier</th><th className="th">Contact</th><th className="th">TRN</th><th className="th">Used on</th></tr></thead>
          <tbody>{g.suppliers.map((s) => (
            <tr key={s.supplier_id} className="border-t border-ink/[0.06] align-top" data-testid={`sup-dup-row-${s.supplier_id}`}>
              <td className="td"><input type="radio" name={`keep-${g.key}`} checked={keepId === s.supplier_id} disabled={!canMerge} onChange={() => setKeepId(s.supplier_id)} data-testid={`sup-dup-keep-${s.supplier_id}`} aria-label={`Keep ${s.name}`} /></td>
              <td className="td"><div className="font-bold">{s.name}</div><div className="text-[11px] text-ink/45"><span className="num">{s.code}</span> · added {fmtDate(s.created_at)}{s.created_by ? ` by ${s.created_by}` : ''}{SOURCE[s.source] ? ` ${SOURCE[s.source]}` : ''}</div></td>
              <td className="td"><div>{s.contact_person || '—'}</div><div className="text-[11.5px] text-ink/50">{[s.phone, s.email].filter(Boolean).join(' · ')}</div></td>
              <td className="td num">{s.trn || '—'}</td>
              <td className="td text-[12px]">{s.po_count} PO{s.po_count === 1 ? '' : 's'}{s.open_pos ? ` (${s.open_pos} open)` : ''} · {s.quotes} quotation{s.quotes === 1 ? '' : 's'} · {s.bills} bill{s.bills === 1 ? '' : 's'}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {canMerge ? (
        <div className="flex flex-wrap gap-2 mt-3">
          <button className="btn-primary btn-sm" onClick={() => onMerge({ keep, others: g.suppliers.filter((s) => s.supplier_id !== keep.supplier_id) })} data-testid={`sup-dup-merge-${g.key}`}><GitMerge size={13} /> Merge into {keep.name}</button>
          <button className="btn-ghost btn-sm" onClick={() => onNotSame(g)} data-testid={`sup-dup-notsame-${g.key}`}>Different companies — keep both</button>
        </div>
      ) : <div className="text-[12px] text-ink/55 mt-2">Only the Procurement team can merge suppliers.</div>}
    </div>
  );
}

export function SupplierDuplicates({ suppliers, onEdit, onChanged }) {
  const toast = useToast();
  const nav = useNavigate();
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(true);
  const [merge, setMerge] = useState(null);
  const load = () => get('/api/procurement/supplier-duplicates').then(setD).catch(() => setD(null));
  useEffect(() => { load(); }, [suppliers]);
  if (!d || (!d.groups.length && !d.placeholders.length)) return null;
  const notSame = async (g) => {
    if (!window.confirm(`Keep ${g.suppliers.map((s) => s.name).join(' and ')} as separate suppliers? They will not be offered for a merge again.`)) return;
    try { await post('/api/procurement/supplier-duplicates/not-same', { supplier_ids: g.suppliers.map((s) => s.supplier_id) }); toast('Kept as separate suppliers', 'success'); await load(); } catch (e) { toast(e.detail || 'Could not save', 'error'); }
  };
  return (
    <Card pad={false} className="rise mb-4 border-rust/30" testId="sup-dup-card">
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
        <button type="button" className="flex items-center gap-2 font-extrabold text-[14px]" onClick={() => setOpen(!open)} data-testid="sup-dup-toggle">
          <GitMerge size={16} className="text-rust" /> Suppliers to tidy up
          {!!d.groups.length && <span className="pill bg-rust/10 text-rust" data-testid="sup-dup-count">{d.groups.length} added twice</span>}
          {!!d.placeholders.length && <span className="pill bg-amber-soft text-amber" data-testid="sup-fake-count">{d.placeholders.length} not a company</span>}
          <ChevronDown size={15} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>
        <span className="text-[12px] text-ink/55 flex-1 min-w-[240px]" data-testid="sup-dup-summary">One company has one card: the same name (spaces, capitals and LLC ignored), TRN, phone or company e-mail is matched to the card already here. Merge the ones added twice so their POs, quotations and bills sit together.</span>
      </div>
      {open && d.placeholders.map((s) => (
        <div key={s.supplier_id} className="border-t border-ink/[0.06] px-4 py-3 flex flex-wrap items-center gap-3" data-testid={`sup-fake-row-${s.supplier_id}`}>
          <div className="flex-1 min-w-[240px]">
            <div className="font-bold">“{s.name}” is not a supplier <span className="text-[11px] text-ink/45 num font-normal">{s.code}</span></div>
            <div className="text-[12px] text-ink/60">Rename this card to the company you are buying from. No PO can be raised or issued to it until then{s.pos.length ? ` — waiting: ${s.pos.map((p) => `${p.number} (${p.status})`).join(', ')}` : ''}.</div>
          </div>
          <button className="btn-ghost btn-sm" title="A monthly app / service charge is listed under Subscriptions, with the company it is paid to" data-testid={`sup-fake-subscription-${s.supplier_id}`}
            onClick={() => nav(`/subscriptions?new=1${s.pos[0]?.total ? `&amount=${s.pos[0].total}&currency=${s.pos[0].currency || 'AED'}` : ''}&notes=${encodeURIComponent(`Was on the supplier card “${s.name}” (${s.code})${s.pos.length ? ` — ${s.pos.map((p) => p.number).join(', ')}` : ''}`)}`)}><Repeat size={13} /> It is a monthly subscription</button>
          {d.can_edit && <button className="btn-primary btn-sm" onClick={() => onEdit(s.supplier_id)} data-testid={`sup-fake-rename-${s.supplier_id}`}><Pencil size={13} /> Rename</button>}
        </div>))}
      {open && d.groups.map((g) => <Group key={g.key} g={g} canMerge={d.can_merge} onMerge={setMerge} onNotSame={notSame} />)}
      <MergeModal merge={merge} suppliers={suppliers} onClose={() => setMerge(null)} onDone={async () => { await load(); await onChanged?.(); }} />
    </Card>
  );
}
