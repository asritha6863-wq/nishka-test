/* pt.624 — "Hand over": the request (with its PO) moves into another person's name. They see it under their own requests, get the
   requester's reminders, ask Accounts for the payment and confirm the goods. Offered to the person it is under and to admins;
   the giver keeps following it. */
import React, { useEffect, useMemo, useState } from 'react';
import { ArrowRightLeft, Check } from 'lucide-react';
import { get, post } from '../api';
import { Modal, Field, Input, Textarea, Notice, useToast } from '../ui';
import { fmtDateTime } from '../format';

const first = (n) => String(n || '').split(' ')[0];

export function HandOverButton({ pr, onDone }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [people, setPeople] = useState(null);
  const [q, setQ] = useState('');
  const [pick, setPick] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const base = `/api/procurement/requisitions/${pr.pr_id}/hand-over`;

  useEffect(() => {
    if (!open) return;
    setPeople(null); setQ(''); setPick(null); setNote(''); setErr('');
    get(`${base}/people`).then((d) => setPeople(d.people || [])).catch((e) => { setPeople([]); setErr(e.detail || 'Could not load the staff list'); });
  }, [open, base]);

  const found = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return (people || []).filter((p) => { const hay = `${p.name} ${p.employee_id} ${p.designation || ''} ${p.department || ''}`.toLowerCase(); return words.every((w) => hay.includes(w)); }).slice(0, 8);
  }, [people, q]);

  const send = async () => {
    setBusy(true); setErr('');
    try { await post(base, { to_id: pick.employee_id, note }); toast(`Handed over to ${pick.name}`, 'success'); setOpen(false); await onDone?.(); }
    catch (e) { setErr(e.detail || 'Could not hand it over'); } finally { setBusy(false); }
  };

  if (!pr.can_hand_over) return null;
  return (
    <>
      <button className="btn-ghost" onClick={() => setOpen(true)} data-testid="pr-hand-over-btn"><ArrowRightLeft size={15} /> Hand over</button>
      <Modal open={open} onClose={() => !busy && setOpen(false)} width="max-w-lg" title={`Hand ${pr.number} over to someone else`} testId="pr-handover-modal">
        <Notice tone="info" testId="pr-handover-info">
          <b>{pr.number}</b>{pr.po_number ? <> and <b>{pr.po_number}</b> move</> : ' moves'} into that person's name. From then on they get the reminders, ask Accounts for the payment and confirm the goods.
          {' '}{pr.is_owner ? 'You' : first(pr.requested_by?.name)} can still open it and follow it.
        </Notice>
        <Field label={`Now under ${pr.requested_by?.name} — hand over to`} className="mt-3">
          <Input value={q} onChange={(e) => { setQ(e.target.value); setPick(null); setErr(''); }} placeholder={people === null ? 'Loading the staff list…' : 'Type a name or staff number'} disabled={people === null} autoFocus data-testid="pr-handover-search" />
        </Field>
        {pick ? (
          <div className="mt-2 rounded-xl border border-brand bg-brand-soft/60 p-2.5 text-[13px] flex items-center gap-2" data-testid="pr-handover-picked">
            <Check size={15} className="text-brand-deep shrink-0" /><div><b>{pick.name}</b> <span className="num text-ink/50">{pick.employee_id}</span><div className="text-[11.5px] text-ink/55">{[pick.designation, pick.department].filter(Boolean).join(' · ')}</div></div>
          </div>
        ) : q.trim() && people !== null && (
          <div className="mt-2 rounded-xl border border-ink/10 divide-y divide-ink/5 max-h-[260px] overflow-y-auto" data-testid="pr-handover-results">
            {found.map((p) => (
              <button key={p.employee_id} type="button" onClick={() => setPick(p)} className="w-full text-left px-3 py-2 text-[13px] hover:bg-ink/5 transition-colors" data-testid={`pr-handover-person-${p.employee_id}`}>
                <b>{p.name}</b> <span className="num text-ink/50">{p.employee_id}</span><div className="text-[11.5px] text-ink/55">{[p.designation, p.department].filter(Boolean).join(' · ')}</div>
              </button>))}
            {!found.length && <div className="px-3 py-2 text-[12.5px] text-ink/50" data-testid="pr-handover-none">Nobody matches “{q.trim()}”.</div>}
          </div>
        )}
        <Field label="Note for them (optional)" className="mt-3"><Textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="e.g. I raised this for you — please take it from here" data-testid="pr-handover-note" /></Field>
        {err && <div className="mt-3"><Notice tone="error" testId="pr-handover-error">{err}</Notice></div>}
        <div className="flex justify-end gap-2 mt-4">
          <button className="btn-ghost" onClick={() => setOpen(false)} disabled={busy} data-testid="pr-handover-back">Back</button>
          <button className="btn-dark" disabled={!pick || busy} onClick={send} data-testid="pr-handover-confirm"><ArrowRightLeft size={15} /> {busy ? 'Handing over…' : pick ? `Hand over to ${first(pick.name)}` : 'Hand over'}</button>
        </div>
      </Modal>
    </>
  );
}

export function HandOverNote({ pr }) {
  const h = pr.handover;
  if (!h) return null;
  return (
    <div className="mb-4"><Notice tone="info" testId="pr-handover-box">
      Handed over from <b>{h.from?.name}</b> to <b>{h.to?.name}</b> by {h.by?.name} on {fmtDateTime(h.at)}{h.note ? <> — “{h.note}”</> : ''}. {first(h.from?.name)} still follows it.
    </Notice></div>
  );
}
