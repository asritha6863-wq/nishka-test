import React, { useRef, useState } from 'react';
import { Upload, FileSpreadsheet, Download, CheckCircle2, AlertTriangle } from 'lucide-react';
import { uploadForm, API_BASE, SESSION_HEADERS } from '../api';
import { Modal, Notice, useToast } from '../ui';
import { useAuth } from '../auth';

/* pt.378 — Supplier master import: drop an Excel / CSV → server previews (dry run) → confirm → created / updated counts. */
const ACTION_TONE = { created: 'bg-moss-soft text-moss', updated: 'bg-amber-soft text-amber', unchanged: 'bg-ink/5 text-ink/50', skipped: 'bg-rust/10 text-rust' };

export function SupplierImportModal({ open, onClose, onDone }) {
  const toast = useToast();
  const fileRef = useRef(null);
  const [file, setFile] = useState(null);
  const [plan, setPlan] = useState(null);
  const [busy, setBusy] = useState(false);
  const canDl = useAuth()?.me?.can_download !== false;   // pt.576
  const [result, setResult] = useState(null);
  const reset = () => { setFile(null); setPlan(null); setResult(null); };
  const preview = async (f) => {
    setFile(f); setPlan(null); setResult(null); setBusy(true);
    try { setPlan(await uploadForm('/api/procurement/suppliers/import?dry_run=true', {}, f)); }
    catch (e) { toast(e.detail || 'Could not read the file', 'error'); setFile(null); }
    finally { setBusy(false); }
  };
  const run = async () => {
    setBusy(true);
    try { const r = await uploadForm('/api/procurement/suppliers/import', {}, file); setResult(r); toast(`${r.created} supplier(s) added · ${r.updated} updated`, 'success'); await onDone?.(); }
    catch (e) { toast(e.detail || 'Import failed', 'error'); }
    finally { setBusy(false); }
  };
  const template = async () => {
    const res = await fetch(`${API_BASE}/api/procurement/suppliers/import-template.xlsx`, { headers: SESSION_HEADERS, credentials: 'same-origin' });
    if (!res.ok) { toast('Could not download the template', 'error'); return; }
    const blob = await res.blob();
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'supplier-import-template.xlsx'; a.click(); URL.revokeObjectURL(a.href);
  };
  const counts = (result || plan)?.counts || {};
  return (
    <Modal open={open} onClose={() => { reset(); onClose(); }} width="max-w-3xl" title="Import suppliers from Excel / CSV" testId="supplier-import-modal">
      <Notice tone="info">One row per supplier. Recognised columns: <b>Supplier name</b> (required), TRN, Contact person, Phone, Email, Address, City / Emirate, Website, Payment terms, Lead time (days), Categories, Notes — any order, extra columns are ignored. Rows that match an existing supplier by TRN or name only fill in blanks; nothing is overwritten.</Notice>
      <div className="flex flex-wrap items-center gap-2 mt-3">
        <input ref={fileRef} type="file" className="hidden" accept=".xlsx,.xlsm,.csv,.txt" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) preview(f); }} data-testid="supplier-import-file" />
        <button className="btn-primary" disabled={busy} onClick={() => fileRef.current?.click()} data-testid="supplier-import-pick"><Upload size={15} /> {file ? 'Choose another file' : 'Choose file'}</button>
        {canDl && <button className="btn-ghost" onClick={template} data-testid="supplier-import-template"><Download size={15} /> Download template</button>}
        {file && <span className="text-[12.5px] text-ink/65 inline-flex items-center gap-1" data-testid="supplier-import-filename"><FileSpreadsheet size={14} /> {file.name}</span>}
        {busy && <span className="text-[12px] text-ink/50">Reading…</span>}
      </div>
      {plan && (
        <div className="mt-4" data-testid="supplier-import-preview">
          <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
            <b>{plan.rows} row(s)</b>
            {['created', 'updated', 'unchanged', 'skipped'].map((k) => <span key={k} className={`pill ${ACTION_TONE[k]}`} data-testid={`supplier-import-count-${k}`}>{counts[k] || 0} {k === 'created' ? 'new' : k}</span>)}
            {plan.unmapped?.length > 0 && <span className="text-ink/45">ignored columns: {plan.unmapped.join(', ')}</span>}
          </div>
          <div className="mt-2 max-h-72 overflow-auto rounded-xl border border-ink/10">
            <table className="w-full text-[12.5px]">
              <thead className="sticky top-0 bg-paper-2"><tr><th className="th">#</th><th className="th">Supplier</th><th className="th">TRN</th><th className="th">Contact</th><th className="th">Action</th></tr></thead>
              <tbody>{plan.plan.map((p) => { const r = p.record || p.fills || {}; return (
                <tr key={p.row} data-testid={`supplier-import-row-${p.row}`}>
                  <td className="td num text-ink/45">{p.row}</td>
                  <td className="td font-semibold">{p.name || <span className="text-ink/40">—</span>}</td>
                  <td className="td num">{r.trn || ''}</td>
                  <td className="td text-ink/65">{[r.contact_person, r.phone, r.email].filter(Boolean).join(' · ')}</td>
                  <td className="td"><span className={`pill ${ACTION_TONE[p.action]}`}>{p.action === 'created' ? 'new' : p.action}</span>{p.reason && <span className="text-ink/45 ml-1">{p.reason}</span>}{p.action === 'updated' && <span className="text-ink/45 ml-1">fills {Object.keys(p.fills).join(', ')}</span>}</td>
                </tr>); })}</tbody>
            </table>
          </div>
        </div>
      )}
      {result && <div className="mt-3 rounded-xl bg-moss-soft/50 text-moss p-3 text-[13px] inline-flex items-center gap-2" data-testid="supplier-import-done"><CheckCircle2 size={16} /> Imported — {result.created} added, {result.updated} updated{result.counts?.skipped ? `, ${result.counts.skipped} skipped` : ''}. The Record PO picker now lists them.</div>}
      {plan && !result && !(counts.created || counts.updated) && <div className="mt-3 text-[12.5px] text-amber inline-flex items-center gap-1" data-testid="supplier-import-nothing"><AlertTriangle size={14} /> Nothing to import — every row already exists or has no name.</div>}
      <div className="flex justify-end gap-2 mt-4">
        <button className="btn-ghost" onClick={() => { reset(); onClose(); }}>{result ? 'Close' : 'Cancel'}</button>
        {plan && !result && <button className="btn-primary" disabled={busy || !(counts.created || counts.updated)} onClick={run} data-testid="supplier-import-run">{busy ? 'Importing…' : `Import ${(counts.created || 0) + (counts.updated || 0)} supplier(s)`}</button>}
      </div>
    </Modal>
  );
}
