import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BellRing, PenLine, ImageUp, ArrowUpRight } from 'lucide-react';
import { get, post, uploadForm } from '../api';
import { useAuth } from '../auth';
import { Card, Spinner, Empty, useToast, useAsync } from '../ui';
import { fmtDateTime, money } from '../format';
import { SignaturePad } from './SignaturePad';

/* pt.346 — Signature Status Board: draft POs waiting on signatures, who is missing, one-tap Remind / Remind all,
   and (for admins · 007 · HR · Procurement team) draw / upload on a signer's behalf straight from the row. */
export function useSignaturesBoard() { return useAsync(() => get('/api/procurement/signatures/board'), []); }

export function OnBehalfButtons({ signer, poId, canSignFor, meId, onDone, busy, setBusy, size = 'sm' }) {
  const toast = useToast();
  const [pad, setPad] = useState(false);
  if (!signer?.employee_id) return null;
  const mine = signer.employee_id === meId;
  if (!mine && !canSignFor) return null;
  const first = (signer.name || signer.employee_id).split(' ')[0];
  const done = async (msg) => { toast(msg, 'success'); await onDone?.(); };
  const draw = async (strokes, width, height) => {
    setBusy?.(true);
    try { await post(`/api/users/${encodeURIComponent(signer.employee_id)}/signature/draw`, { strokes, width, height, po_id: poId || undefined }); setPad(false); await done(mine ? 'Signature saved — your box is now signed' : `Signature saved for ${signer.name} — recorded on the PO as set by you`); }
    catch (e) { toast(e.detail || 'Could not save the signature', 'error'); } finally { setBusy?.(false); }
  };
  const pick = async (e) => {
    const f = e.target.files?.[0]; e.target.value = '';
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) { toast('Image too large (max 2 MB)', 'error'); return; }
    setBusy?.(true);
    try { await uploadForm(`/api/users/${encodeURIComponent(signer.employee_id)}/signature`, { po_id: poId || '' }, f); await done(`Signature uploaded for ${mine ? 'you' : signer.name}`); }
    catch (er) { toast(er.detail || 'Upload failed — try a PNG or JPG', 'error'); } finally { setBusy?.(false); }
  };
  const cls = size === 'sm' ? 'btn-ghost btn-sm' : 'btn-ghost';
  return (
    <span className="inline-flex flex-wrap gap-1.5" onClick={(e) => e.stopPropagation()}>
      <button type="button" className={mine ? (size === 'sm' ? 'btn-primary btn-sm' : 'btn-primary') : cls} disabled={busy} onClick={() => setPad(true)} data-testid={`sign-for-${signer.employee_id}`}><PenLine size={13} /> {mine ? 'Draw my signature now' : `Draw for ${first}`}</button>
      <label className={`${cls} cursor-pointer ${busy ? 'opacity-50 pointer-events-none' : ''}`} data-testid={`upload-for-${signer.employee_id}`}><ImageUp size={13} /> {mine ? 'Upload' : `Upload for ${first}`}<input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={pick} /></label>
      <SignaturePad open={pad} onClose={() => setPad(false)} onSave={draw} saving={busy} title={mine ? `Draw your signature · ${signer.label || ''}` : `Signature of ${signer.name} · ${signer.label || ''}`} subtitle={mine ? undefined : `You are drawing on behalf of ${signer.name} (${signer.employee_id}) — the PO history will record it as set by you.`} />
    </span>
  );
}

export function SignaturesBoard({ compact = false, title = 'Awaiting signatures', testId = 'signatures-board' }) {
  const nav = useNavigate();
  const toast = useToast();
  const { me } = useAuth();
  const { data, loading, error, reload } = useSignaturesBoard();
  const [busy, setBusy] = useState(false);
  if (error) return null;
  if (loading || !data) return compact ? null : <Spinner />;
  const rows = compact ? data.pending.slice(0, 5) : data.pending;
  const remind = async (po) => {
    setBusy(true);
    try {
      if (po) { const r = await post(`/api/procurement/purchase-orders/${po.po_id}/signatures/remind`, {}); toast(r.message, r.nudged?.length ? 'success' : 'error'); }
      else { const r = await post('/api/procurement/signature-nudges/run-now', { dry_run: false }); toast(r.nudged ? `Reminded the signers on ${r.nudged} purchase order(s)` : 'Nobody to remind right now', r.nudged ? 'success' : 'error'); }
      await reload();
    } catch (e) { toast(e.detail || 'Could not remind', 'error'); } finally { setBusy(false); }
  };
  if (compact && !data.pending.length && !data.mine?.length) return null;
  const right = (
    <div className="flex items-center gap-2">
      {data.can_remind && data.pending.length > 0 && <button className="btn-ghost btn-sm text-amber" disabled={busy} onClick={() => remind()} data-testid={`${testId}-remind-all`}><BellRing size={13} /> Remind all</button>}
      {compact && <button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/purchase-orders?tab=signatures')} data-testid={`${testId}-open`}>Board <ArrowUpRight size={14} /></button>}
    </div>
  );
  return (
    <Card title={`${title} · ${data.count}`} className={compact ? 'rise rise-3' : 'rise'} testId={testId} right={right}>
      {data.mine?.length > 0 && (
        <div className="mb-3 rounded-xl bg-amber-soft/70 border border-amber/30 p-3 text-[13px] flex flex-wrap items-center gap-3" data-testid={`${testId}-mine`}>
          <div className="flex-1 min-w-[200px]"><b className="text-amber">Your signature is needed</b> — {data.mine.map((m) => `${m.number} (${(m.my_labels || []).join(' / ')})`).join(', ')}. Sign once; it prints on every PO that names you.</div>
          <OnBehalfButtons signer={{ employee_id: me?.employee_id, name: me?.name, label: data.mine[0]?.my_labels?.[0] }} poId={data.mine[0]?.po_id} canSignFor meId={me?.employee_id} onDone={reload} busy={busy} setBusy={setBusy} />
        </div>
      )}
      {!data.pending.length ? <Empty title="No purchase order is waiting on a signature" hint="Draft POs whose Prepared / Checked / Approved boxes are still blank appear here." /> : (
        <ul className="divide-y divide-ink/[0.06]">{rows.map((r) => (
          <li key={r.po_id} className="py-2.5 text-[13px]" data-testid={`${testId}-row-${r.number}`}>
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-0 flex-1 cursor-pointer" onClick={() => nav(`/purchase-orders/${r.po_id}`)}>
                <span className="num font-bold">{r.number}</span> <span className="text-ink/60">{r.branch}</span>{r.supplier && <span className="text-ink/60"> · {r.supplier}</span>}{r.total != null && <span className="num text-ink/45"> · {money(r.total)}</span>}
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {r.missing.map((m) => (
                    <span key={m.label} className="inline-flex items-center gap-1.5 rounded-full bg-amber-soft text-amber px-2 py-0.5 text-[11.5px] font-bold" data-testid={`${testId}-missing-${r.number}-${m.label.split(' ')[0].toLowerCase()}`}>
                      {m.label}: {m.unmapped ? 'not mapped' : m.name}{m.employee_id === me?.employee_id && <span className="rounded-full bg-amber text-white px-1.5 text-[10px]">you</span>}
                      {!compact && <OnBehalfButtons signer={m} poId={r.po_id} canSignFor={data.can_sign_for} meId={me?.employee_id} onDone={reload} busy={busy} setBusy={setBusy} />}
                    </span>))}
                </div>
                <div className="text-[11.5px] text-ink/45 mt-1">{r.signed}/{r.total_boxes} signed{r.last_nudge?.at ? ` · last reminder ${fmtDateTime(r.last_nudge.at)} → ${r.last_nudge.names}` : ' · not reminded yet'}</div>
              </div>
              {data.can_remind && <button className="btn-ghost btn-sm text-amber" disabled={busy} onClick={() => remind(r)} data-testid={`${testId}-remind-${r.number}`}><BellRing size={13} /> Remind</button>}
            </div>
          </li>))}</ul>
      )}
      {compact && data.pending.length > rows.length && <div className="text-[12px] text-ink/50 mt-2">+{data.pending.length - rows.length} more on the board</div>}
      {!compact && data.staff_without_signature && (
        <div className="mt-4 pt-3 border-t border-ink/[0.06]" data-testid={`${testId}-gaps`}>
          <div className="label">Likely signers with no signature on file · {data.staff_without_signature.length} of {data.likely_signers}</div>
          {!data.staff_without_signature.length ? <div className="text-[12.5px] text-moss font-semibold">Everyone who signs POs has a signature on file.</div> : (
            <ul className="grid sm:grid-cols-2 gap-x-6 divide-y sm:divide-y-0 divide-ink/[0.06]">{data.staff_without_signature.map((g) => (
              <li key={g.employee_id} className="py-1.5 text-[12.5px] flex items-start gap-2" data-testid={`${testId}-gap-${g.employee_id}`}>
                <div className="flex-1 min-w-0"><b>{g.name}</b> <span className="num text-ink/50">{g.employee_id}</span><div className="text-[11px] text-ink/50 truncate">{g.roles.join(' · ')}</div></div>
                <OnBehalfButtons signer={{ employee_id: g.employee_id, name: g.name }} canSignFor={data.can_sign_for} meId={me?.employee_id} onDone={reload} busy={busy} setBusy={setBusy} />
              </li>))}</ul>
          )}
        </div>
      )}
    </Card>
  );
}
