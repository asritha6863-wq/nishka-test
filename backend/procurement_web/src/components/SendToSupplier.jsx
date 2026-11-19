import React, { useEffect, useState } from 'react';
import { Mail, MessageCircle, Share2, Copy } from 'lucide-react';
import { api, post } from '../api';
import { Modal, Field, Input, Notice, useToast } from '../ui';

/** pt.516 / pt.517 / pt.518 — "Send to supplier": e-mail with the PDF attached (+ one-tap confirm button) · WhatsApp short note sent in one tap from the company number (e& Nexus): "your PO has been sent to
 *  your e-mail — please confirm through the e-mail" (no links — the supplier is outside Nishka One) · share the PDF + note from this phone.
 *  The procurement inbox reads the supplier's e-mail reply. */
const digits = (v) => String(v || '').replace(/\D/g, '');

/** pt.552 — the supplier has an older version than the PO now → banner with one-tap re-send (e-mail / company WhatsApp); last-used channel highlighted. */
export function ResendBanner({ po, busy, canEmail, canWa, onEmail, onWhatsApp }) {
  const c = po.supplier_copy || {};
  const [which, setWhich] = useState('');
  useEffect(() => { if (!busy) setWhich(''); }, [busy]);
  if (!c.resend || (!canEmail && !canWa)) return null;
  const go = (ch, fn) => { setWhich(ch); fn(); };
  const how = c.channel === 'whatsapp' ? 'WhatsApp' : 'e-mail';
  const btn = (ch) => (c.channel === ch ? 'btn-primary' : 'btn-ghost');
  return (
    <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 flex flex-wrap items-center gap-3" data-testid="po-resend-banner">
      <div className="flex-1 min-w-[260px] text-[13px] text-ink/80">
        <b>{po.supplier?.name || 'The supplier'}</b> has <b data-testid="po-resend-supplier-version">version {c.version}</b> (last sent by {how}) — this PO is now <b data-testid="po-resend-current-version">version {po.version}</b>{po.po_date_resend ? ', with a new PO date' : ''}. Re-send so they work from the latest one.
      </div>
      <div className="flex gap-2">
        {canEmail && <button className={`btn-sm ${btn('email')}`} disabled={busy} onClick={() => go('email', onEmail)} data-testid="po-resend-email"><Mail size={13} /> {busy && which === 'email' ? 'Sending…' : `E-mail version ${po.version}`}</button>}
        {canWa && <button className={`btn-sm ${btn('whatsapp')}`} disabled={busy} onClick={() => go('whatsapp', onWhatsApp)} title="E-mails the new PDF and sends the WhatsApp note that points to it" data-testid="po-resend-whatsapp"><MessageCircle size={13} /> {busy && which === 'whatsapp' ? 'Sending…' : 'E-mail + WhatsApp'}</button>}
      </div>
    </div>
  );
}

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
  const viaSend = async () => {
    if (!phone) { toast('Enter the supplier WhatsApp number first', 'error'); return; }
    setBusy('send');
    try { const r = await record('send'); toast(r.message || `Sent on WhatsApp to +${r.phone}`, r.status === 'sent' ? 'success' : 'info'); }
    catch (e) { toast(e.detail || 'WhatsApp could not send the note', 'error'); } finally { setBusy(''); }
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
        <Field label="Supplier WhatsApp number" hint="Goes from the company WhatsApp number in one tap — nothing opens on your phone."><Input value={phone} onChange={(e) => setPhone(digits(e.target.value))} placeholder="9715XXXXXXXX" inputMode="tel" data-testid="po-send-phone" /></Field>
        <button className="btn-success justify-start" disabled={!!busy || !phone} onClick={viaSend} data-testid="po-send-wa-send"><MessageCircle size={15} /> {busy === 'send' ? 'Sending…' : 'Send on WhatsApp now — “your PO is in your e-mail, please confirm there”'}</button>
        <button className="btn-ghost justify-start" disabled={!!busy} onClick={viaShare} data-testid="po-send-wa-share"><Share2 size={15} /> {busy === 'share' ? 'Preparing…' : `Share the PDF + note from this phone${file ? '' : ' (loading PDF…)'}`}</button>
        {ready && <button className="btn-primary justify-start" onClick={() => doShare(ready)} data-testid="po-send-share-now"><Share2 size={15} /> Open the share sheet</button>}
      </div>
      {sent && (
        <div className="mt-4" data-testid="po-send-result">
          <Notice tone="success">Recorded on the PO — {sent.mode === 'share' ? 'shared from the phone' : sent.mode === 'send' ? `WhatsApp ${sent.status === 'sent' ? 'sent from the company number' : sent.status}` : 'WhatsApp note prepared'}{sent.phone ? ` · +${sent.phone}` : ''}.{!sent.emailed ? ' The PO has not been e-mailed yet — send the e-mail too.' : ''}</Notice>
          <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-paper p-3 text-[11.5px] text-ink/70" data-testid="po-send-text">{sent.text}</pre>
          <div className="flex gap-2 mt-2">
            <button className="btn-ghost btn-sm" onClick={copy} data-testid="po-send-copy"><Copy size={13} /> Copy message</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
