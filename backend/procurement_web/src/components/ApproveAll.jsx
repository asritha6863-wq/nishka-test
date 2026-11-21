import React, { useState } from 'react';
import { CheckCheck, ListChecks } from 'lucide-react';
import { post } from '../api';
import { Modal, Notice } from '../ui';

/** pt.569 — Approve all on an approval list: one confirm for everything, or tick some and approve only those. */
export function ApproveAll({ kind, rows, idKey, label, onDone, testPrefix }) {
  const [open, setOpen] = useState(null);   // 'all' | 'pick'
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  if (rows.length < 2) return null;
  const close = () => { setOpen(null); setPicked([]); setErr(''); };
  const run = async () => {
    setBusy(true); setErr('');
    try { const r = await post('/api/procurement/approvals/approve-all', { kind, ids: open === 'pick' ? picked : undefined }); close(); await onDone(r.message); }
    catch (e) { setErr(e.message || 'Could not approve'); }
    finally { setBusy(false); }
  };
  const n = open === 'pick' ? picked.length : rows.length;
  return (
    <span className="inline-flex gap-1.5" onClick={(e) => e.stopPropagation()}>
      <button className="btn-ghost btn-sm" disabled={busy} onClick={() => setOpen('pick')} data-testid={`${testPrefix}-select`}><ListChecks size={13} /> Select…</button>
      <button className="btn-primary btn-sm" disabled={busy} onClick={() => setOpen('all')} data-testid={`${testPrefix}-all`}><CheckCheck size={13} /> {busy ? 'Refreshing…' : `Approve all ${rows.length}`}</button>
      <Modal open={!!open} onClose={close} width="max-w-lg" title={open === 'pick' ? 'Approve the ticked ones' : `Approve all ${rows.length}?`} testId={`${testPrefix}-modal`}>
        <p className="text-[12.5px] text-ink/60 mb-3">{open === 'pick' ? 'Tick what you approve — the rest stays waiting.' : 'Every one in this list is approved, exactly as if you pressed Approve on each.'} Anything that needs a note (over budget, technical validation) is left for you to open.</p>
        <div className="max-h-[50vh] overflow-auto divide-y divide-line border border-line rounded-xl">
          {rows.map((r) => (
            <label key={r[idKey]} className="flex items-start gap-2.5 px-3 py-2 text-[12.5px] cursor-pointer" data-testid={`${testPrefix}-row-${r.number}`}>
              {open === 'pick' && <input type="checkbox" className="mt-0.5" checked={picked.includes(r[idKey])} onChange={() => setPicked((p) => (p.includes(r[idKey]) ? p.filter((x) => x !== r[idKey]) : [...p, r[idKey]]))} data-testid={`${testPrefix}-pick-${r.number}`} />}
              <span className="flex-1"><b className="num">{r.number}</b> <span className="text-ink/60">{label(r)}</span></span>
            </label>
          ))}
        </div>
        {err && <div className="mt-3"><Notice tone="error" testId={`${testPrefix}-error`}>{err}</Notice></div>}
        <div className="flex justify-end gap-2 mt-4">
          <button className="btn-ghost" onClick={close}>Back</button>
          <button className="btn-primary" disabled={busy || !n} onClick={run} data-testid={`${testPrefix}-confirm`}><CheckCheck size={15} /> {busy ? 'Approving…' : `Approve ${n}`}</button>
        </div>
      </Modal>
    </span>
  );
}
