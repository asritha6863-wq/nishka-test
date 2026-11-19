/* pt.353 — the bill to Accounts (auto-filled from the booking) and the Accounts clearance */
import React, { useState } from 'react';
import { Receipt, BadgeCheck, Undo2 } from 'lucide-react';
import { post } from '../../api';
import { Modal, Field, Input, Select, Textarea, Notice, useToast } from '../../ui';
import { fmtDate, fmtDateTime } from '../../format';
import { Money, Cur, DhText, CUR_NAME } from '../../components/Money';
import { useTravel } from '../shared';
import { Row } from './common';
import { DateInput } from '../../components/DateInput';

export function BillModal({ open, onClose, d, onSaved }) {
  const toast = useToast();
  const { me } = useTravel();
  const bk = d.booking || {};
  const prev = d.bill || {};
  const active = d.travelers.filter((t) => t.status !== 'removed');
  const [f, setF] = useState({ vendor_name: prev.vendor_name || '', vendor_invoice_no: prev.vendor_invoice_no || '', invoice_date: prev.invoice_date || '', currency: prev.currency || d.currency,
    flight_cost: prev.flight_cost ?? bk.flight?.cost ?? '', hotel_cost: prev.hotel_cost ?? bk.hotel?.cost ?? '', other_cost: prev.other_cost ?? bk.other?.cost ?? '', other_note: prev.other_note || bk.other?.note || '',
    tax_type: prev.tax_type || (d.requester_country === 'India' ? 'GST' : 'VAT'), tax_amount: prev.tax_amount ?? '', note: '' });
  const [splitMode, setSplitMode] = useState('equal');
  const [split, setSplit] = useState(() => active.map((t) => ({ employee_id: t.employee_id, name: t.name, amount: prev.split?.find((x) => x.employee_id === t.employee_id)?.amount ?? '' })));
  const [busy, setBusy] = useState(false);
  const penalties = (d.changes || []).reduce((a, c) => a + (c.penalty || 0) - (c.refund || 0), 0);
  const total = ['flight_cost', 'hotel_cost', 'other_cost'].reduce((a, k) => a + Number(f[k] || 0), 0) + penalties + (f.tax_type === 'none' ? 0 : Number(f.tax_amount || 0));
  const vendors = me?.settings ? [] : [];
  const save = async () => {
    setBusy(true);
    try {
      const body = { ...f, flight_cost: Number(f.flight_cost || 0), hotel_cost: Number(f.hotel_cost || 0), other_cost: Number(f.other_cost || 0), tax_amount: Number(f.tax_amount || 0), invoice_date: f.invoice_date || null };
      if (splitMode === 'custom') body.split = split.map((x) => ({ employee_id: x.employee_id, amount: Number(x.amount || 0) }));
      await post(`/api/travel/requests/${d.trip_id}/bill`, body);
      toast('Bill sent to Accounts', 'success'); onSaved(); onClose();
    } catch (e) { toast(e.detail || 'Could not submit the bill', 'error'); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={`Bill to Accounts · ${d.number}`} width="max-w-3xl" testId="bill-modal">
      <p className="text-[12.5px] text-ink/55 mb-3">Travelers, route, reason, cost center and approvals are attached automatically from the request.</p>
      <div className="grid sm:grid-cols-3 gap-3">
        <Field label="Vendor / agency *"><Input list="travel-vendors" value={f.vendor_name} onChange={(e) => setF({ ...f, vendor_name: e.target.value })} data-testid="bill-vendor" /><datalist id="travel-vendors">{vendors.map((v) => <option key={v.name} value={v.name} />)}</datalist></Field>
        <Field label="Vendor invoice no."><Input value={f.vendor_invoice_no} onChange={(e) => setF({ ...f, vendor_invoice_no: e.target.value })} data-testid="bill-invoice-no" /></Field>
        <Field label="Invoice date"><DateInput value={f.invoice_date} onChange={(e) => setF({ ...f, invoice_date: e.target.value })} data-testid="bill-invoice-date" /></Field>
        <Field label="Currency"><Select value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })} data-testid="bill-currency">{Object.entries(CUR_NAME).map(([k, v]) => <option key={k} value={k}>{k === 'INR' ? '₹ ' : k === 'USD' ? '$ ' : ''}{v}</option>)}</Select></Field>
        <Field label="Flight"><Input type="number" step="0.01" value={f.flight_cost} onChange={(e) => setF({ ...f, flight_cost: e.target.value })} data-testid="bill-flight" /></Field>
        <Field label="Hotel"><Input type="number" step="0.01" value={f.hotel_cost} onChange={(e) => setF({ ...f, hotel_cost: e.target.value })} data-testid="bill-hotel" /></Field>
        <Field label="Other charges"><Input type="number" step="0.01" value={f.other_cost} onChange={(e) => setF({ ...f, other_cost: e.target.value })} data-testid="bill-other" /></Field>
        <Field label="Other note" className="sm:col-span-2"><Input value={f.other_note} onChange={(e) => setF({ ...f, other_note: e.target.value })} /></Field>
        <Field label="Tax"><Select value={f.tax_type} onChange={(e) => setF({ ...f, tax_type: e.target.value })} data-testid="bill-tax-type"><option value="VAT">VAT (UAE)</option><option value="GST">GST (India)</option><option value="none">No tax</option></Select></Field>
        <Field label="Tax amount"><Input type="number" step="0.01" value={f.tax_amount} onChange={(e) => setF({ ...f, tax_amount: e.target.value })} disabled={f.tax_type === 'none'} data-testid="bill-tax" /></Field>
        <Field label="Total" hint={penalties ? `includes change penalties/refunds ${penalties.toFixed(2)}` : ''}><div className="input bg-paper-2 font-extrabold num" data-testid="bill-total-preview"><Money v={total} cur={f.currency} /></div></Field>
      </div>
      <div className="mt-4">
        <div className="flex items-center gap-3 mb-1"><span className="label !mb-0">Cost split per traveler</span><Select value={splitMode} onChange={(e) => setSplitMode(e.target.value)} className="!w-auto" data-testid="bill-split-mode"><option value="equal">Equal split</option><option value="custom">Custom amounts</option></Select></div>
        {splitMode === 'custom' && split.map((x, i) => (
          <div key={x.employee_id} className="grid grid-cols-2 gap-2 items-center mb-1"><span className="text-[13px]">{x.name}</span><Input type="number" step="0.01" value={x.amount} onChange={(e) => setSplit((r) => r.map((y, j) => (j === i ? { ...y, amount: e.target.value } : y)))} data-testid={`bill-split-${x.employee_id}`} /></div>
        ))}
      </div>
      <Field label="Note to Accounts" className="mt-3"><Textarea value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="bill-note" /></Field>
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={save} disabled={busy} data-testid="bill-submit">{busy ? 'Submitting…' : prev.bill_no ? 'Resubmit bill' : 'Submit bill to Accounts'}</button></div>
    </Modal>
  );
}

export function BillPanel({ d, reload }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [decide, setDecide] = useState(null); // 'paid' | 'return'
  const [f, setF] = useState({ payment_ref: '', paid_on: new Date().toISOString().slice(0, 10), comment: '' });
  const [busy, setBusy] = useState(false);
  const can = d.can || {};
  const b = d.bill;
  if (!b && !can.submit_bill) return null;
  const go = async () => {
    setBusy(true);
    try { await post(`/api/travel/requests/${d.trip_id}/bill/decide`, { action: decide, ...f }); toast(decide === 'paid' ? 'Bill cleared — trip closed' : 'Bill returned to the travel desk', 'success'); setDecide(null); reload(); }
    catch (e) { toast(e.detail || 'Could not save the decision', 'error'); } finally { setBusy(false); }
  };
  return (
    <div className="card p-4" data-testid="bill-panel">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h3 className="section-title">Bill to Accounts {b?.bill_no && <span className="num text-ink/50 normal-case tracking-normal font-semibold">· {b.bill_no}</span>}</h3>
        <div className="flex gap-2">
          {can.submit_bill && <button className="btn-primary btn-sm" onClick={() => setOpen(true)} data-testid="bill-btn"><Receipt size={13} /> {b ? 'Resubmit bill' : 'Submit bill to Accounts'}</button>}
          {can.accounts_decide && <><button className="btn-success btn-sm" onClick={() => setDecide('paid')} data-testid="bill-paid-btn"><BadgeCheck size={13} /> Mark paid</button><button className="btn-ghost btn-sm" onClick={() => setDecide('return')} data-testid="bill-return-btn"><Undo2 size={13} /> Return to desk</button></>}
        </div>
      </div>
      {b ? (
        <>
          {b.status === 'returned' && <div className="mb-2"><Notice tone="warn" testId="bill-returned-notice">Returned by Accounts — {b.accounts?.comment}</Notice></div>}
          {Math.abs(b.variance || 0) > 0.5 && b.status !== 'paid' && <div className="mb-2"><Notice tone="warn" testId="bill-variance-notice">Vendor bill differs from the booked amount by <Money v={b.variance} cur={b.currency} /> (before tax and penalties).</Notice></div>}
          <Row k="Vendor" v={`${b.vendor_name}${b.vendor_invoice_no ? ` · inv ${b.vendor_invoice_no}` : ''}${b.invoice_date ? ` · ${fmtDate(b.invoice_date)}` : ''}`} />
          <Row k="Flight · Hotel · Other" v={<span><Money v={b.flight_cost} cur={b.currency} /> · <Money v={b.hotel_cost} cur={b.currency} /> · <Money v={b.other_cost} cur={b.currency} />{b.penalties ? <> · penalties <Money v={b.penalties} cur={b.currency} /></> : null}</span>} />
          <Row k={b.tax_type === 'none' ? 'Tax' : b.tax_type} v={b.tax_type === 'none' ? 'none' : <Money v={b.tax_amount} cur={b.currency} />} />
          <Row k="Total" v={<span className="num text-[15px]"><Money v={b.total} cur={b.currency} />{b.currency !== 'AED' && <span className="text-ink/50 text-[12px] font-normal"> ≈ <Money v={b.total_aed} /> · <DhText text={b.fx_rate_text} /></span>}</span>} testId="bill-total" />
          {(b.advance_total > 0 || b.per_diem_total > 0) && <Row k="Advance · per diem" v={<span><Money v={b.advance_total} cur={d.currency} /> · <Money v={b.per_diem_total} cur={d.currency} /> (approved with the request)</span>} />}
          <Row k="Submitted" v={`${b.submitted_by?.name} · ${fmtDateTime(b.submitted_at)}${b.resubmitted ? ' · resubmitted' : ''}`} />
          <Row k="Status" v={<span className={`pill ${b.status === 'paid' ? 'bg-ink text-white' : b.status === 'returned' ? 'bg-amber-soft text-amber' : 'bg-sky-soft text-sky'}`} data-testid="bill-status">{b.status}</span>} />
          {b.accounts?.action === 'paid' && <Row k="Paid" v={`ref ${b.accounts.payment_ref} · ${fmtDate(b.accounts.paid_on)} · by ${b.accounts.by?.name}${b.accounts.comment ? ` — ${b.accounts.comment}` : ''}`} testId="bill-paid" />}
          <div className="mt-2">
            <div className="label">Cost split</div>
            {b.split?.map((x) => <div key={x.employee_id} className="flex justify-between text-[12.5px] py-0.5" data-testid={`bill-split-row-${x.employee_id}`}><span>{x.name}</span><span className="num"><Money v={x.amount} cur={b.currency} /></span></div>)}
          </div>
        </>
      ) : <div className="text-[12.5px] text-ink/45">No bill yet — submit the vendor bill once the trip is booked.</div>}
      {open && <BillModal open onClose={() => setOpen(false)} d={d} onSaved={reload} />}
      <Modal open={!!decide} onClose={() => setDecide(null)} title={decide === 'paid' ? 'Clear the bill' : 'Return the bill to the travel desk'} width="max-w-md" testId="bill-decide-modal">
        {decide === 'paid' ? <div className="grid gap-3"><Field label="Payment reference *"><Input value={f.payment_ref} onChange={(e) => setF({ ...f, payment_ref: e.target.value })} data-testid="bill-payment-ref" autoFocus /></Field><Field label="Paid on"><DateInput value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} data-testid="bill-paid-on" /></Field></div> : null}
        <Field label={decide === 'paid' ? 'Comment (optional)' : 'What should the desk correct? *'} className="mt-3"><Textarea value={f.comment} onChange={(e) => setF({ ...f, comment: e.target.value })} data-testid="bill-decide-comment" /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setDecide(null)}>Cancel</button><button className={decide === 'paid' ? 'btn-success' : 'btn-dark'} onClick={go} disabled={busy} data-testid="bill-decide-submit">{busy ? 'Saving…' : decide === 'paid' ? 'Mark as paid' : 'Return bill'}</button></div>
      </Modal>
    </div>
  );
}
