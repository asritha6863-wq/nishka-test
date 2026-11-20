import React, { useRef, useState } from 'react';
import { FileSignature, Upload } from 'lucide-react';
import { openFile, upload } from '../api';
import { fmtDateTime } from '../format';
import { useToast } from '../ui';

/** pt.554 — supplier's signed & stamped PO copy: kept on record (never blocks a receipt); with no confirmation yet it records the PO as accepted */
export function SignedCopy({ po, onChanged }) {
  const ref = useRef(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const copies = po.signed_copies || [];
  if (!copies.length && !po.can_upload_signed) return null;
  const pick = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (!f) return;
    setBusy(true);
    try {
      const r = await upload(`/api/procurement/purchase-orders/${po.po_id}/signed-copy`, f);
      toast(r.supplier_ack?.source === 'signed_copy' && !po.supplier_ack?.status ? 'Signed copy uploaded — PO recorded as accepted by the supplier' : 'Signed copy uploaded', 'success');
      onChanged();
    } catch (err) { toast(err.message, 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 rounded-xl bg-paper p-2.5 text-[12px]" data-testid="po-signed-copy">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="inline-flex items-center gap-1 text-ink/80"><FileSignature size={13} /> Supplier's signed PO</b>
        {po.can_upload_signed && <button className="btn-ghost btn-sm" disabled={busy} onClick={() => ref.current?.click()} data-testid="po-signed-upload"><Upload size={13} /> {busy ? 'Uploading…' : copies.length ? 'Upload another' : 'Upload signed copy'}</button>}
        <input ref={ref} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif" className="hidden" onChange={pick} data-testid="po-signed-input" />
      </div>
      {copies.length ? (
        <ul className="mt-1 space-y-0.5" data-testid="po-signed-list">{copies.map((c) => (
          <li key={c.file_id}><button type="button" className="text-brand font-semibold hover:underline" onClick={() => openFile(c.file_id)} data-testid={`po-signed-open-${c.file_id}`}>{c.name}</button>
            <span className="text-ink/50"> · {fmtDateTime(c.at)} · {c.uploaded_by?.name}</span></li>))}</ul>
      ) : <div className="text-ink/50 mt-0.5" data-testid="po-signed-empty">Optional — the e-mail link confirmation already counts as acceptance.</div>}
    </div>
  );
}
