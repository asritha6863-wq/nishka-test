/* pt.353 — small shared pieces for the travel request page */
import React, { useState } from 'react';
import { Modal, Textarea, Field } from '../../ui';

/** One-comment confirmation modal — `onSubmit(comment)`; comment required when `need` */
export function CommentModal({ open, onClose, title, hint, need = false, submitLabel = 'Confirm', tone = 'btn-primary', onSubmit, testId = 'comment-modal' }) {
  const [c, setC] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const go = async () => {
    if (need && c.trim().length < 3) { setErr('Please add a comment (at least 3 characters)'); return; }
    setBusy(true); setErr('');
    try { await onSubmit(c.trim()); setC(''); onClose(); } catch (e) { setErr(e?.detail || 'Something went wrong'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={title} width="max-w-md" testId={testId}>
      {hint && <p className="text-[13px] text-ink/60 mb-3">{hint}</p>}
      <Field label={need ? 'Comment (required)' : 'Comment (optional)'}><Textarea value={c} onChange={(e) => setC(e.target.value)} data-testid={`${testId}-comment`} autoFocus /></Field>
      {err && <div className="text-rust text-[12.5px] mt-2" data-testid={`${testId}-error`}>{err}</div>}
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className={tone} onClick={go} disabled={busy} data-testid={`${testId}-submit`}>{busy ? 'Saving…' : submitLabel}</button></div>
    </Modal>
  );
}

export const Row = ({ k, v, testId }) => (v === undefined || v === null || v === '' ? null : <div className="flex gap-3 text-[13px] py-1 border-b border-ink/[0.05] last:border-0" data-testid={testId}><span className="w-40 shrink-0 text-ink/50">{k}</span><span className="font-semibold break-words min-w-0">{v}</span></div>);

export const Who = ({ p }) => (p ? <span>{p.name} <span className="text-ink/40">({p.employee_id})</span></span> : '—');
