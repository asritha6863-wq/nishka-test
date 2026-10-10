import React, { useCallback, useEffect, useState } from 'react';
import { PenLine, ImageUp, Trash2 } from 'lucide-react';
import { post, uploadForm, blobUrl } from '../api';
import { useToast } from '../ui';
import { SignaturePad } from './SignaturePad';

/* pt.345 — the handwritten signature printed in this person's box on PO PDFs: preview + draw / upload / remove */
export function SignatureCard({ employeeId, canEdit = true, onChanged, poId }) {
  const toast = useToast();
  const [src, setSrc] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [pad, setPad] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { const u = await blobUrl(`/api/users/${encodeURIComponent(employeeId)}/signature`); setSrc((old) => { if (old) URL.revokeObjectURL(old); return u; }); }
    catch { setSrc(null); }
    finally { setLoading(false); }
  }, [employeeId]);
  useEffect(() => { load(); }, [load]);

  const saved = async (msg) => { toast(msg, 'success'); await load(); if (onChanged) await onChanged(); };
  const saveDrawn = async (strokes, width, height) => {
    setBusy(true);
    try { await post(`/api/users/${encodeURIComponent(employeeId)}/signature/draw`, { strokes, width, height, po_id: poId || undefined }); setPad(false); await saved('Signature saved — it prints in your box on purchase orders from now on'); }
    catch (e) { toast(e.detail || 'Could not save the signature', 'error'); }
    finally { setBusy(false); }
  };
  const pick = async (e) => {
    const f = e.target.files?.[0]; e.target.value = '';
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) { toast('Image too large (max 2 MB)', 'error'); return; }
    setBusy(true);
    try { await uploadForm(`/api/users/${encodeURIComponent(employeeId)}/signature`, { po_id: poId || '' }, f); await saved('Signature uploaded — the white background was made transparent'); }
    catch (er) { toast(er.detail || 'Upload failed — try a PNG or JPG', 'error'); }
    finally { setBusy(false); }
  };
  const remove = async () => {
    if (!window.confirm('Remove this signature? The box on purchase orders will be left blank for a wet signature.')) return;
    setBusy(true);
    try { await post(`/api/users/${encodeURIComponent(employeeId)}/signature/remove`, {}); await saved('Signature removed'); }
    catch (e) { toast(e.detail || 'Could not remove', 'error'); }
    finally { setBusy(false); }
  };

  return (
    <div data-testid="signature-card">
      <div className="h-32 rounded-xl border border-dashed border-ink/20 bg-paper flex items-center justify-center p-3" data-testid="signature-preview">
        {loading ? <span className="text-[12px] text-ink/40">Loading…</span> : src ? <img src={src} alt="Signature" className="max-h-full max-w-full object-contain" data-testid="signature-image" /> : <span className="text-[12.5px] text-ink/45 text-center" data-testid="signature-none">No signature yet — the box stays blank for a wet signature.</span>}
      </div>
      {canEdit && (
        <div className="flex flex-wrap gap-2 mt-3">
          <button type="button" className="btn-primary" disabled={busy} onClick={() => setPad(true)} data-testid="signature-draw-btn"><PenLine size={15} /> {src ? 'Draw new' : 'Draw signature'}</button>
          <label className={`btn-ghost cursor-pointer ${busy ? 'opacity-50 pointer-events-none' : ''}`} data-testid="signature-upload-label"><ImageUp size={15} /> Upload photo<input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={pick} data-testid="signature-upload-input" /></label>
          {src && <button type="button" className="btn-ghost text-rust" disabled={busy} onClick={remove} data-testid="signature-remove-btn"><Trash2 size={15} /> Remove</button>}
        </div>
      )}
      <SignaturePad open={pad} onClose={() => setPad(false)} onSave={saveDrawn} saving={busy} />
    </div>
  );
}
