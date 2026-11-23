import React, { useState } from 'react';
import { MailCheck, Sparkles, Save } from 'lucide-react';
import { post } from '../api';
import { Modal, Field, Input, Textarea, Notice, useToast } from '../ui';
import { DateInput } from './DateInput';

// the reply time is UAE time whatever the browser's time zone
const dubai = () => Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dubai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date()).map((p) => [p.type, p.value]));
const blank = (po) => { const d = dubai(); return { text: '', intent: 'confirm', delivery_date: (po.expected_delivery || '').slice(0, 10), note: '', name: po.supplier?.contact_person || '', day: `${d.year}-${d.month}-${d.day}`, time: `${d.hour}:${d.minute}` }; };
export const fmtDubai = (s) => (s ? new Date(s).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).replace(',', '') : '—');

/** pt.582 — the supplier replied to the PO e-mail instead of clicking ACCEPT: record it here (paste the reply → the AI reads it). */
export function RecordReply({ po, onChanged }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState(() => blank(po));
  const [busy, setBusy] = useState('');
  const [err, setErr] = useState('');
  const [read, setRead] = useState(null);
  if (!po.can_record_reply) return null;
  const set = (p) => setF((x) => ({ ...x, ...p }));
  const start = () => { setF(blank(po)); setErr(''); setRead(null); setOpen(true); };
  const readIt = async () => {
    setBusy('read'); setErr('');
    try {
      const r = await post(`/api/procurement/purchase-orders/${po.po_id}/supplier-reply`, { text: f.text, preview: true });
      setRead(r);
      set({ intent: r.intent === 'query' ? 'query' : 'confirm', delivery_date: r.delivery_date || f.delivery_date, note: r.summary ? `Reply summary: ${r.summary}` : '' });
    } catch (e) { setErr(e.detail || 'Could not read the reply'); } finally { setBusy(''); }
  };
  const save = async () => {
    setBusy('save'); setErr('');
    try {
      await post(`/api/procurement/purchase-orders/${po.po_id}/supplier-reply`, { text: f.text, intent: f.intent, delivery_date: f.intent === 'confirm' ? f.delivery_date || undefined : undefined, note: f.note, name: f.name, received_at: f.day ? `${f.day}T${f.time || '00:00'}` : undefined });
      toast(f.intent === 'confirm' ? 'Recorded — the supplier accepted the PO by e-mail' : 'Recorded — the supplier raised a query', 'success');
      setOpen(false); onChanged();
    } catch (e) { setErr(e.detail || 'Could not record the reply'); } finally { setBusy(''); }
  };
  return (
    <>
      <button className="btn-ghost btn-sm mt-3" onClick={start} data-testid="po-record-reply-btn"><MailCheck size={13} /> {po.supplier_ack?.status ? 'Record another supplier reply' : 'Supplier replied by e-mail? Record it'}</button>
      <Modal open={open} onClose={() => setOpen(false)} width="max-w-lg" title={`Record ${po.supplier?.name || 'the supplier'}'s reply · ${po.number}`} testId="po-record-reply-modal">
        <div className="space-y-3">
          <Field label="Paste the supplier's e-mail reply (optional)" hint="The AI reads it and fills in the answer below — check it before saving.">
            <Textarea rows={4} value={f.text} onChange={(e) => set({ text: e.target.value })} placeholder="e.g. Thanks for your LPO. Uniforms will be ready in 2 days — delivery on the 26th." data-testid="po-reply-text" />
          </Field>
          <button className="btn-ghost btn-sm" disabled={!f.text.trim() || !!busy} onClick={readIt} data-testid="po-reply-read"><Sparkles size={13} /> {busy === 'read' ? 'Reading…' : 'Read the reply'}</button>
          {read && <Notice tone={read.intent === 'query' ? 'warn' : 'success'} testId="po-reply-read-result">{read.intent === 'confirm' ? 'Reads as: accepted' : read.intent === 'query' ? 'Reads as: a query' : 'Reads as: not an acceptance — choose below'}{read.delivery_date ? ` · delivery ${read.delivery_date.split('-').reverse().join('/')}` : ''}</Notice>}
          <div className="flex gap-2" data-testid="po-reply-intent">
            <button className={`btn-sm flex-1 ${f.intent === 'confirm' ? 'btn-success' : 'btn-ghost'}`} onClick={() => set({ intent: 'confirm' })} data-testid="po-reply-intent-confirm">✓ Accepted the PO</button>
            <button className={`btn-sm flex-1 ${f.intent === 'query' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => set({ intent: 'query' })} data-testid="po-reply-intent-query">❓ Raised a query</button>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Who replied"><Input value={f.name} onChange={(e) => set({ name: e.target.value })} placeholder={po.supplier?.name} data-testid="po-reply-name" /></Field>
            {f.intent === 'confirm' && <Field label="Delivery date promised"><DateInput value={f.delivery_date} onChange={(e) => set({ delivery_date: e.target.value })} data-testid="po-reply-date" /></Field>}
            <Field label="Reply received on"><DateInput value={f.day} onChange={(e) => set({ day: e.target.value })} data-testid="po-reply-day" /></Field>
            <Field label="at (UAE time)"><Input type="time" value={f.time} onChange={(e) => set({ time: e.target.value })} data-testid="po-reply-time" /></Field>
          </div>
          <Field label={f.intent === 'query' ? "The supplier's query" : 'Note (optional)'}><Textarea rows={2} value={f.note} onChange={(e) => set({ note: e.target.value })} data-testid="po-reply-note" /></Field>
          {err && <Notice tone="error" testId="po-reply-error">{err}</Notice>}
          <div className="flex justify-end gap-2 pt-1"><button className="btn-ghost" onClick={() => setOpen(false)} data-testid="po-reply-cancel">Back</button>
            <button className="btn-primary" disabled={!!busy} onClick={save} data-testid="po-reply-save"><Save size={15} /> {busy === 'save' ? 'Saving…' : 'Record on the PO'}</button></div>
          <p className="text-[11.5px] text-ink/50">Recorded as "{f.intent === 'confirm' ? 'accepted' : 'query'} by e-mail reply" with the date and time above; the PO creator, the person who e-mailed it, the requester and the PO team are told by WhatsApp + e-mail.</p>
        </div>
      </Modal>
    </>
  );
}
