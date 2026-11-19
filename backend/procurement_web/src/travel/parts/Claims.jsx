/* pt.355 — expense claims: panel on the request page (list · decide · settle) and the Accounts settlement queue */
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BadgeCheck, Check, Undo2, X, Receipt, AlertTriangle, Hand } from 'lucide-react';
import { get, post } from '../../api';
import { Card, Modal, Field, Input, Textarea, Table, Empty, Stat, Spinner, Tabs, useAsync, useToast } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { Money, DhText } from '../../components/Money';
import { openTravelFile } from '../shared';
import { CommentModal } from './common';
import { DateInput } from '../../components/DateInput';

export const CLAIM_CLS = { submitted: 'bg-sky-soft text-sky', approved: 'bg-brand-soft text-brand-deep', returned: 'bg-amber-soft text-amber', rejected: 'bg-rust-soft text-rust', settled: 'bg-moss-soft text-moss', withdrawn: 'bg-ink/5 text-ink/60' };
export const ClaimBadge = ({ c }) => <span className={`pill ${CLAIM_CLS[c.status] || 'bg-ink/5 text-ink/60'}`} data-testid={`claim-${c.number}-status`}>{c.status_label}</span>;

export function SettleModal({ claim, onClose, onDone }) {
  const toast = useToast();
  const [f, setF] = useState({ payment_ref: '', paid_on: new Date().toISOString().slice(0, 10), comment: '' });
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { await post(`/api/travel/claims/${claim.claim_id}/settle`, f); toast(`${claim.number} settled`, 'success'); onDone(); onClose(); }
    catch (e) { toast(e.detail || 'Could not settle the claim', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open={!!claim} onClose={onClose} title={claim ? `Settle ${claim.number} · ${claim.name}` : ''} width="max-w-md" testId="claim-settle-modal">
      {claim && <div className="text-[13px] mb-3">Net payable <b className="num"><Money v={claim.net_payable} cur={claim.currency} /></b>{claim.currency !== 'AED' && <span className="text-ink/50"> ≈ <Money v={claim.net_aed} /></span>} — total <Money v={claim.total} cur={claim.currency} />{claim.advance_deducted > 0 && <> less advance <Money v={claim.advance_deducted} cur={claim.currency} /></>}</div>}
      <div className="grid gap-3">
        <Field label="Payment reference *"><Input value={f.payment_ref} onChange={(e) => setF({ ...f, payment_ref: e.target.value })} data-testid="claim-settle-ref" autoFocus /></Field>
        <Field label="Paid on"><DateInput value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} data-testid="claim-settle-date" /></Field>
        <Field label="Comment (optional)"><Textarea value={f.comment} onChange={(e) => setF({ ...f, comment: e.target.value })} data-testid="claim-settle-comment" /></Field>
      </div>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-success" onClick={go} disabled={busy || !f.payment_ref.trim()} data-testid="claim-settle-submit">{busy ? 'Saving…' : 'Mark as paid'}</button></div>
    </Modal>
  );
}

function ClaimLines({ c }) {
  return (
    <div className="mt-2 text-[12.5px]" data-testid={`claim-${c.number}-lines`}>
      {c.items.map((it) => (
        <div key={it.item_id} className="flex gap-3 py-1 border-b border-ink/[0.05] last:border-0">
          <span className="flex-1"><b>{it.type_label}</b> · {it.description}{it.date ? ` · ${fmtDate(it.date)}` : ''}
            {it.receipts?.map((f) => <button key={f.file_id} className="ml-2 underline text-brand-deep" onClick={(e) => { e.stopPropagation(); openTravelFile(f.file_id); }} data-testid={`receipt-${f.file_id}`}><Receipt size={11} className="inline mr-0.5" />{f.name}</button>)}
            {it.receipt_check?.status === 'mismatch' && <div className="mt-1 inline-flex items-center gap-1 rounded-md bg-amber-soft text-amber px-2 py-0.5 text-[11.5px] font-bold" data-testid={`claim-item-${it.item_id}-mismatch`}><AlertTriangle size={11} /> {it.receipt_check.note}</div>}
            {it.receipt_check?.status === 'confirmed' && <div className="mt-1 inline-flex items-center gap-1 rounded-md bg-brand-soft text-brand-deep px-2 py-0.5 text-[11.5px] font-bold" data-testid={`claim-item-${it.item_id}-confirmed`}><Hand size={11} /> {it.receipt_check.note}</div>}
            {it.receipt_check?.status === 'match' && <span className="ml-2 text-[11px] text-moss font-bold" data-testid={`claim-item-${it.item_id}-match`}>✓ matches receipt</span>}
          </span>
          <span className="num"><Money v={it.amount} cur={c.currency} /></span>
        </div>
      ))}
      <div className="flex justify-between py-1 font-bold"><span>Total{c.advance_deducted > 0 ? ' · advance deducted' : ''}</span><span className="num"><Money v={c.total} cur={c.currency} />{c.advance_deducted > 0 && <span className="text-rust"> − <Money v={c.advance_deducted} cur={c.currency} /></span>} = <Money v={c.net_payable} cur={c.currency} /></span></div>
      {c.note && <div className="text-ink/60">Note: {c.note}</div>}
      {c.decision && <div className={c.decision.action === 'approve' ? 'text-moss' : 'text-amber'} data-testid={`claim-${c.number}-decision`}>{{ approve: 'Approved', return: 'Returned', reject: 'Rejected' }[c.decision.action]} by {c.decision.by?.name} · {fmtDateTime(c.decision.at)}{c.decision.comment ? ` — ${c.decision.comment}` : ''}</div>}
      {c.settlement && <div className="text-moss" data-testid={`claim-${c.number}-settlement`}>Paid by {c.settlement.by?.name} · ref {c.settlement.payment_ref} · {fmtDate(c.settlement.paid_on)}{c.settlement.comment ? ` — ${c.settlement.comment}` : ''}</div>}
    </div>
  );
}

/** On the request page: every claim on the trip with the viewer's actions */
export function ClaimsPanel({ d, reload }) {
  const toast = useToast();
  const show = ['booked', 'bill_submitted', 'paid'].includes(d.status) || (d.travel_mode === 'ground' && d.status === 'approved');
  const { data, reload: reloadClaims } = useAsync(() => (show ? get(`/api/travel/requests/${d.trip_id}/claims`) : Promise.resolve(null)), [d.trip_id, d.updated_at]);
  const [decide, setDecide] = useState(null); // {claim, action}
  const [settle, setSettle] = useState(null);
  if (!show || !data?.claims?.length) return null;
  const refresh = () => { reloadClaims(); reload(); };
  const go = async (comment) => {
    await post(`/api/travel/claims/${decide.claim.claim_id}/decide`, { action: decide.action, comment });
    toast(decide.action === 'approve' ? 'Claim approved — sent to Accounts' : decide.action === 'return' ? 'Returned to the traveler' : 'Claim rejected', 'success');
    refresh();
  };
  return (
    <div className="card p-4" data-testid="claims-panel">
      <h3 className="section-title mb-2">Expense claims · {data.claims.length}</h3>
      {data.claims.map((c) => (
        <div key={c.claim_id} className="py-2 border-b border-ink/[0.06] last:border-0" data-testid={`claim-${c.number}`}>
          <div className="flex flex-wrap items-center gap-2">
            <span className="num font-bold">{c.number}</span><ClaimBadge c={c} />{c.mismatches > 0 && <span className="pill bg-amber-soft text-amber" data-testid={`claim-${c.number}-mismatches`}><AlertTriangle size={11} /> {c.mismatches} receipt mismatch{c.mismatches > 1 ? 'es' : ''}</span>}{c.confirmed_mismatches > 0 && <span className="pill bg-brand-soft text-brand-deep" data-testid={`claim-${c.number}-confirmed`}><Hand size={11} /> {c.confirmed_mismatches} difference{c.confirmed_mismatches > 1 ? 's' : ''} confirmed by traveler</span>}<span className="text-[12.5px] text-ink/60">{c.name} · submitted {fmtDateTime(c.submitted_at)}</span>
            <span className="flex-1" /><span className="num font-extrabold text-[15px]" data-testid={`claim-${c.number}-net`}><Money v={c.net_payable} cur={c.currency} /></span>
            {c.can?.decide && <><button className="btn-success btn-sm" onClick={() => setDecide({ claim: c, action: 'approve' })} data-testid={`claim-${c.number}-approve`}><Check size={13} /> Approve</button><button className="btn-ghost btn-sm" onClick={() => setDecide({ claim: c, action: 'return' })} data-testid={`claim-${c.number}-return`}><Undo2 size={13} /> Return</button><button className="btn-danger btn-sm" onClick={() => setDecide({ claim: c, action: 'reject' })} data-testid={`claim-${c.number}-reject`}><X size={13} /> Reject</button></>}
            {c.can?.settle && <button className="btn-primary btn-sm" onClick={() => setSettle(c)} data-testid={`claim-${c.number}-settle`}><BadgeCheck size={13} /> Settle</button>}
          </div>
          <ClaimLines c={c} />
        </div>
      ))}
      <CommentModal open={!!decide} onClose={() => setDecide(null)} title={decide ? `${{ approve: 'Approve', return: 'Return', reject: 'Reject' }[decide.action]} ${decide.claim.number}` : ''} need={decide?.action !== 'approve'}
        submitLabel={decide ? { approve: 'Approve', return: 'Return to traveler', reject: 'Reject' }[decide.action] : ''} tone={decide?.action === 'approve' ? 'btn-success' : decide?.action === 'reject' ? 'btn-danger' : 'btn-dark'} testId="claim-decide-modal" onSubmit={go} />
      <SettleModal claim={settle} onClose={() => setSettle(null)} onDone={refresh} />
    </div>
  );
}

/** Bills & Accounts → Expense claims tab */
export function ClaimsQueue() {
  const nav = useNavigate();
  const [tab, setTab] = useState('approved');
  const { data, loading, reload } = useAsync(() => get('/api/travel/claims/my?queue=accounts'), []);
  const [settle, setSettle] = useState(null);
  const d = data || { claims: [], totals: {} };
  const rows = d.claims.filter((c) => (tab === 'all' ? true : c.status === tab));
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-5">
        <Stat label="Approved · awaiting settlement" value={d.totals.approved_n || 0} tone="amber" testId="claims-approved-count" />
        <Stat label="To pay (consolidated)" value={<Money v={d.totals.approved_aed || 0} />} tone="brand" testId="claims-approved-aed" />
        <Stat label="Settled (consolidated)" value={<Money v={d.totals.settled_aed || 0} />} tone="moss" testId="claims-settled-aed" />
      </div>
      <Tabs value={tab} onChange={setTab} testId="claims-tabs" tabs={[{ value: 'approved', label: 'To settle', count: d.totals.approved_n }, { value: 'settled', label: 'Settled' }, { value: 'all', label: 'All' }]} />
      {loading && !data ? <Spinner /> : (
        <Card pad={false} testId="claims-table-card">
          <Table testId="claims-table" rows={rows} rowKey={(c) => c.claim_id} onRow={(c) => nav(`/travel/requests/${c.trip_id}`)} empty={<Empty title="No expense claims here" hint="Approved claims from line managers land here for settlement." />}
            cols={[
              { h: 'Claim', render: (c) => <><span className="num font-bold">{c.number}</span><div className="text-[11px] text-ink/45">{c.trip_number}</div></> },
              { h: 'Traveler', render: (c) => <>{c.name}<div className="text-[11px] text-ink/45">{c.department || '—'}</div></> },
              { h: 'Trip', render: (c) => <>{c.to_city}<div className="text-[11px] text-ink/45">{fmtDate(c.depart_date)}{c.return_date ? ` – ${fmtDate(c.return_date)}` : ''}</div></> },
              { h: 'Lines', render: (c) => <span className="text-[12px]">{c.items.map((i) => i.type_label).join(', ')}</span> },
              { h: 'Approved by', render: (c) => c.decision ? <span className="text-[12px]">{c.decision.by?.name} · {fmtDate(c.decision.at)}</span> : '—' },
              { h: 'Status', render: (c) => <><ClaimBadge c={c} />{c.settlement && <div className="text-[11px] text-ink/45 mt-0.5">ref {c.settlement.payment_ref} · {fmtDate(c.settlement.paid_on)}</div>}</> },
              { h: 'Net payable', right: true, render: (c) => <><Money v={c.net_payable} cur={c.currency} />{c.currency !== 'AED' && <div className="text-[11px] text-ink/45">≈ <Money v={c.net_aed} /> · <DhText text={c.fx_rate_text} /></div>}</> },
              { h: '', render: (c) => c.can?.settle ? <button className="btn-primary btn-sm" onClick={(e) => { e.stopPropagation(); setSettle(c); }} data-testid={`claim-${c.number}-settle`}><BadgeCheck size={13} /> Settle</button> : null },
            ]} />
        </Card>
      )}
      <SettleModal claim={settle} onClose={() => setSettle(null)} onDone={reload} />
    </>
  );
}
