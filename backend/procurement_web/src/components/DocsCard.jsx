import React, { useRef, useState } from 'react';
import { FileText, Upload } from 'lucide-react';
import { openPdf, uploadForm } from '../api';
import { Card, Select, useToast } from '../ui';
import { fmtDate } from '../format';

/* pt.560 — documents on a supplier card / purchase order (IEC, GJEPC membership, trade licence …) */
const KINDS = [['iec', 'IEC certificate'], ['gjepc', 'GJEPC membership certificate'], ['trade_licence', 'Trade licence'], ['tax', 'Tax / GST certificate'], ['bank', 'Bank letter'], ['other', 'Other']];

export function DocsCard({ title = 'Documents', docs, uploadPath, canUpload, onChange, testId = 'docs' }) {
  const toast = useToast();
  const ref = useRef(null);
  const [kind, setKind] = useState('other');
  const [busy, setBusy] = useState(false);
  const list = docs || [];
  if (!list.length && !canUpload) return null;
  const pick = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (!f) return;
    setBusy(true);
    try { await uploadForm(uploadPath, { kind }, f); toast(`${f.name} added`, 'success'); onChange?.(); }
    catch (err) { toast(err.detail || 'Upload failed', 'error'); }
    finally { setBusy(false); }
  };
  return (
    <Card title={`${title} · ${list.length}`} className="rise rise-2" testId={testId}>
      {!list.length ? <div className="text-[12.5px] text-ink/50">No documents yet.</div> : (
        <ul className="divide-y divide-ink/[0.06]">{list.map((d) => (
          <li key={d.file_id} className="py-2 flex items-start gap-2 text-[13px]">
            <FileText size={15} className="mt-0.5 text-brand shrink-0" />
            <div className="min-w-0 flex-1">
              <button className="font-semibold text-left hover:underline truncate block max-w-full" onClick={() => openPdf(`/api/procurement/files/${d.file_id}`)} data-testid={`${testId}-open-${d.kind}`}>{d.kind_label || 'Document'}</button>
              <div className="text-[11px] text-ink/45 truncate">{d.name} · {fmtDate(d.at)}{d.by?.name ? ` · ${d.by.name}` : ''}</div>
            </div>
          </li>))}</ul>
      )}
      {canUpload && (
        <div className="flex gap-2 mt-3">
          <Select value={kind} onChange={(e) => setKind(e.target.value)} className="!py-1.5 text-[12.5px]" data-testid={`${testId}-kind`}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
          <button className="btn-ghost !py-1.5 text-[12.5px] shrink-0" disabled={busy} onClick={() => ref.current?.click()} data-testid={`${testId}-upload`}><Upload size={13} /> {busy ? 'Uploading…' : 'Add'}</button>
          <input ref={ref} type="file" accept=".pdf,image/*" className="hidden" onChange={pick} data-testid={`${testId}-file`} />
        </div>
      )}
    </Card>
  );
}

export function PureSummary({ rows }) {
  if (!rows?.length) return null;
  const total = rows.reduce((s, r) => s + Number(r.pure_weight || 0), 0);
  return (
    <div className="mt-3 rounded-xl bg-amber-soft/50 p-3 text-[12.5px]" data-testid="po-pure-summary">
      <div className="font-bold text-amber mb-1">Pure weight by group</div>
      {rows.map((r) => <div key={r.label} className="flex justify-between"><span>{r.label} {r.purity}</span><span className="num font-semibold">{Number(r.pure_weight).toFixed(3)} g</span></div>)}
      <div className="flex justify-between border-t border-amber/20 mt-1 pt-1 font-extrabold"><span>Total pure</span><span className="num" data-testid="po-pure-total">{total.toFixed(3)} g</span></div>
    </div>
  );
}
