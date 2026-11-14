import React, { useEffect, useState } from 'react';
import { Mail, MessageCircle, Share2, Copy } from 'lucide-react';
import { api, post } from '../api';
import { Modal, Field, Input, Notice, useToast } from '../ui';

/** pt.516 / pt.517 — "Send to supplier": e-mail with the PDF attached (+ one-tap confirm button) · WhatsApp short note "your PO has been sent to
 *  your e-mail — please confirm through the e-mail" (no links — the supplier is outside Nishka One) · share the PDF + note from this phone.
 *  The procurement inbox reads the supplier's e-mail reply. */
const digits = (v) => String(v || '').replace(/\D/g, '');

export function SendToSupplierModal({ po, open, onClose, onEmail, onChanged }) {
  const toast = useToast();
  const [phone, setPhone] = useState('');
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState('');
  const [sent, setSent] = useState(null);
  const [ready, setReady] = useState(null);

  useEffect(() => {
    if (!open) return;
    setPhone(digits(po.supplier_ack_state?.phone || po.supplier?.phone)); setSent(null); setReady(null);
    let live = true;
    api(`/api/procurement/purchase-orders/${po.po_id}/pdf`, { raw: true }).then(async (r) => {
      if (live && r.ok) setFile(new File([await r.blob()], `${po.number}.pdf`, { type: 'application/pdf' }));
    }).catch(() => {});
    return () => { live = false; };
  }, [open, po.po_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const record = async (mode) => {
    const r = await post(`/api/procurement/purchase-orders/${po.po_id}/whatsapp-supplier`, { phone: phone || undefined, mode });
    setSent(r); onChanged?.();
    return r;
  };
  const viaLink = async () => {
    const w = window.open('', '_blank');
    setBusy('link');
    try { const r = await record('link'); if (w) w.location.href = r.wa_url; else window.location.href = r.wa_url; toast(`WhatsApp opened — short note for ${po.supplier?.name}: the PO is in their e-mail, confirm through the e-mail`, 'success'); }
    catch (e) { if (w) w.close(); toast(e.detail || 'Could not prepare the WhatsApp message', 'error'); } finally { setBusy(''); }
  };
  const doShare = async (data) => {
    try { await navigator.share(data); setReady(null); toast('Shared — pick the supplier in WhatsApp', 'success'); }
    catch (e) { if (e?.name === 'NotAllowedError') setReady(data); else if (e?.name !== 'AbortError') toast(e?.message || 'Share failed', 'error'); }
  };
  const viaShare = async () => {
    setBusy('share');
    try {
      const r = await record('share');
      const data = file && navigator.canShare?.({ files: [file] }) ? { files: [file], text: r.text, title: po.number } : null;
      if (data) await doShare(data);
      else {
        if (file) { const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = file.name; a.click(); }
        await navigator.clipboard?.writeText(r.text).catch(() => {});
        toast('This device cannot share files — the PDF was downloaded and the message copied. Attach both in WhatsApp.', 'info');
      }
    } catch (e) { toast(e.detail || 'Could not prepare the share', 'error'); } finally { setBusy(''); }
  };
  const copy = async () => { await navigator.clipboard?.writeText(sent.text).catch(() => {}); toast('Message copied', 'success'); };

  return (
    <Modal open={open} onClose={onClose} width="max-w-lg" title={`Send ${po.number} to ${po.supplier?.name || 'the supplier'}`} testId="po-send-modal">
      <p className="text-[12.5px] text-ink/60 mb-3">E-mail the PO first (PDF attached). The WhatsApp note only tells the supplier the PO is in their e-mail and asks them to confirm through the e-mail — no links, they never need Nishka One. Their reply is read automatically — a confirmation or a query is recorded on this PO and the requester and Vibin are told.</p>
      <div className="grid gap-2">
        {onEmail && <button className="btn-dark justify-start" disabled={!!busy} onClick={() => { onClose(); onEmail(); }} data-testid="po-send-email"><Mail size={15} /> E-mail with the PDF attached{po.supplier?.email ? ` · ${po.supplier.email}` : ''}</button>}
        <Field label="Supplier WhatsApp number" hint="Leave empty to pick the contact inside WhatsApp."><Input value={phone} onChange={(e) => setPhone(digits(e.target.value))} placeholder="9715XXXXXXXX" inputMode="tel" data-testid="po-send-phone" /></Field>
        <button className="btn-success justify-start" disabled={!!busy} onClick={viaLink} data-testid="po-send-wa-link"><MessageCircle size={15} /> {busy === 'link' ? 'Preparing…' : 'WhatsApp — “your PO is in your e-mail, please confirm there”'}</button>
        <button className="btn-ghost justify-start" disabled={!!busy} onClick={viaShare} data-testid="po-send-wa-share"><Share2 size={15} /> {busy === 'share' ? 'Preparing…' : `Share the PDF + note from this phone${file ? '' : ' (loading PDF…)'}`}</button>
        {ready && <button className="btn-primary justify-start" onClick={() => doShare(ready)} data-testid="po-send-share-now"><Share2 size={15} /> Open the share sheet</button>}
      </div>
      {sent && (
        <div className="mt-4" data-testid="po-send-result">
          <Notice tone="success">Recorded on the PO — {sent.mode === 'share' ? 'shared from the phone' : 'WhatsApp note prepared'}{sent.phone ? ` for +${sent.phone}` : ''}.{!sent.emailed ? ' The PO has not been e-mailed yet — send the e-mail too.' : ''}</Notice>
          <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-paper p-3 text-[11.5px] text-ink/70" data-testid="po-send-text">{sent.text}</pre>
          <div className="flex gap-2 mt-2">
            <button className="btn-ghost btn-sm" onClick={copy} data-testid="po-send-copy"><Copy size={13} /> Copy message</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
