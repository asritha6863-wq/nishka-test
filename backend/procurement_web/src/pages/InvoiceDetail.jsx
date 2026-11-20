import React, { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Check, X, RefreshCw, Banknote, FileText } from 'lucide-react';
import { get, post, openFile } from '../api';
import { DhText } from '../components/Money';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Modal, Field, Input, Textarea, useToast, Notice, useAsync } from '../ui';
import { money as fmtMoney, fmtDate, fmtDateTime, qty, todayISO } from '../format';
import { DateInput } from '../components/DateInput';
import { InvoiceBankCheck } from '../components/BankCheck.jsx';

export default function InvoiceDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { caps } = useAuth();
  const { data: inv, loading, reload } = useAsync(() => get(`/api/procurement/invoices/${id}`), [id]);
  const [modal, setModal] = useState(null);
  const [note, setNote] = useState('');
  const [pay, setPay] = useState({ payment_ref: '', paid_at: todayISO() });
  const [busy, setBusy] = useState(false);

  const act = async (path, body, ok) => { setBusy(true); try { await post(path, body); toast(ok, 'success'); setModal(null); setNote(''); await reload(); } catch (e) { toast(e.detail || 'Action failed', 'error'); } finally { setBusy(false); } };

  if (loading) return <Spinner />;
  if (!inv) return <Notice tone="error">Invoice not found.</Notice>;
  const cur = inv.currency || 'AED';   // pt.544 — invoice in the PO currency
  const money = (v) => fmtMoney(v, cur);
  const m = inv.match || {};
  const isBill = inv.source === 'bill_request' || !inv.po_id;
  const issuesByLine = (lid) => (m.issues || []).filter((i) => i.line_id === lid);
  const grnReceived = (lid) => (inv.po?.lines || []).find((l) => l.line_id === lid)?.received_qty ?? 0;
  return (
    <>
      <PageHeader eyebrow={`${isBill ? 'Approved bill' : 'Supplier invoice'} · ${inv.supplier_name}`} title={<span className="num">{inv.supplier_invoice_no}</span>} sub={<span className="flex items-center gap-2"><Badge status={inv.status} /> <span className="num text-ink/55">{inv.number}</span> · {isBill ? <>from bill request <button className="num underline decoration-dotted" onClick={() => nav(`/requisitions/${inv.pr_id}`)} data-testid="inv-open-pr">{inv.pr_number}</button></> : <>against <button className="num underline decoration-dotted" onClick={() => nav(`/purchase-orders/${inv.po_id}`)}>{inv.po_number}</button></>}</span>}
        actions={<>
          {!isBill && ['matched', 'mismatch'].includes(inv.status) && (caps.procurement || caps.finance) && <button className="btn-ghost" onClick={() => act(`/api/procurement/invoices/${id}/rematch`, {}, 'Matching re-run')} data-testid="inv-rematch-btn"><RefreshCw size={15} /> Re-match</button>}
          {inv.can_approve && <button className="btn-success" onClick={() => setModal('approve')} data-testid="inv-approve-btn"><Check size={15} /> {inv.status === 'mismatch' ? 'Approve with override' : 'Approve'}</button>}
          {inv.can_pay && <button className="btn-dark" onClick={() => setModal('pay')} disabled={!!inv.bank_check?.needs_check} title={inv.bank_check?.needs_check ? 'Confirm the new bank details by phone first' : undefined} data-testid="inv-pay-btn"><Banknote size={15} /> Mark paid</button>}
          {!['paid', 'rejected'].includes(inv.status) && (caps.finance || caps.procurement) && <button className="btn-danger" onClick={() => setModal('reject')} data-testid="inv-reject-btn"><X size={15} /> Reject</button>}
          {isBill ? <button className="btn-ghost" onClick={() => nav(`/requisitions/${inv.pr_id}`)} data-testid="inv-open-pr-btn"><FileText size={15} /> Open request</button> : <button className="btn-ghost" onClick={() => nav(`/purchase-orders/${inv.po_id}`)} data-testid="inv-open-po"><FileText size={15} /> Open PO</button>}
        </>} />

      <div className="mb-4 space-y-3">
        {inv.status === 'approved' && <InvoiceBankCheck inv={inv} onDone={reload} />}
        {isBill && inv.status === 'approved' && <Notice tone="info" testId="inv-bill-note"><b>Bill approved through the requisition chain</b> ({inv.pr_number}{inv.category_name ? ` · ${inv.category_name}` : ''}{inv.for_department ? ` · for ${inv.for_department}` : ''}) by {inv.approved_by?.name} on {fmtDateTime(inv.approved_at)}. No PO or goods receipt applies — Finance can mark it paid.{(inv.attachments || []).length ? <> Attached: {inv.attachments.map((a) => <button key={a.file_id} className="underline decoration-dotted ml-1" onClick={() => openFile(a.file_id)} data-testid={`inv-attachment-${a.file_id}`}>{a.name}</button>)}</> : null}</Notice>}
        {!isBill && inv.status === 'matched' && <Notice tone="success" testId="match-ok"><b>3-way match passed.</b> Quantities agree with goods received, prices are within ±{m.tolerance_pct}% of the PO, VAT matches. Finance can approve.</Notice>}
        {inv.status === 'mismatch' && <Notice tone="error" testId="match-issues"><b>{m.issues.length} matching issue(s).</b> Fix at source (extra GRN, credit note, PO amendment) and re-match, or Finance may approve with a written override.<ul className="mt-2 list-disc pl-5 space-y-0.5">{m.issues.map((i, k) => <li key={k} data-testid={`match-issue-${i.type}`}><b className="uppercase text-[11px] tracking-wide">{i.type.replace(/_/g, ' ')}</b> — {i.detail}</li>)}</ul></Notice>}
        {!isBill && inv.status === 'approved' && <Notice tone="info" testId="inv-approved-note">Approved by {inv.approved_by?.name} on {fmtDateTime(inv.approved_at)}{inv.override_note && <> — override: “{inv.override_note}”</>}. Awaiting payment.</Notice>}
        {inv.status === 'paid' && <Notice tone="success" testId="inv-paid-note">Paid on {fmtDate(inv.paid_at)} {inv.payment_ref && <>· ref <b className="num">{inv.payment_ref}</b></>} by {inv.paid_by?.name}.</Notice>}
        {inv.status === 'rejected' && <Notice tone="error">Rejected — {inv.history?.slice(-1)[0]?.note}</Notice>}
      </div>

      <div className="grid lg:grid-cols-[1fr_340px] gap-4 items-start">
        <div className="space-y-4">
          <Card title={isBill ? 'Bill lines' : 'Lines — invoice vs PO vs GRN'} pad={false} className="rise" testId="inv-lines">
            <Table testId="inv-lines-table" rows={inv.lines} rowKey={(l) => l.line_id} cols={[
              { h: 'Description', render: (l) => <><div className="font-semibold">{l.description}</div>{issuesByLine(l.line_id).map((i, k) => <div key={k} className="text-[11.5px] text-rust mt-0.5">⚠ {i.detail}</div>)}</> },
              { h: 'Invoiced qty', right: true, render: (l) => <b>{qty(l.qty)}</b> },
              ...(isBill ? [] : [{ h: 'GRN received', right: true, render: (l) => <span className={Number(l.qty) > Number(grnReceived(l.line_id)) ? 'text-rust font-bold' : 'text-moss'}>{qty(grnReceived(l.line_id))}</span> }]),
              { h: 'Invoice price', right: true, render: (l) => <b>{money(l.unit_price)}</b> },
              ...(isBill ? [] : [{ h: 'PO price', right: true, render: (l) => <span className={Math.abs(l.unit_price - l.po_unit_price) > 0.005 ? 'text-amber' : 'text-ink/60'}>{money(l.po_unit_price)}</span> }]),
              { h: 'Total', right: true, render: (l) => money(l.total) },
            ]} />
            <div className="px-4 py-3 border-t border-ink/[0.06] text-[13px] space-y-1">
              <div className="flex justify-end gap-6"><span className="text-ink/55">Subtotal</span><span className="num w-32 text-right">{money(inv.subtotal)}</span></div>
              <div className="flex justify-end gap-6"><span className="text-ink/55">VAT</span><span className="num w-32 text-right">{money(inv.vat_amount)}</span></div>
              <div className="flex justify-end gap-6 font-extrabold text-base"><span>Total</span><span className="num w-32 text-right" data-testid="inv-total">{money(inv.total)}</span></div>
              {cur !== 'AED' && <div className="flex justify-end gap-6 text-[12px] text-ink/55" data-testid="inv-total-aed"><span>AED value</span><span className="num w-32 text-right font-bold text-ink">{fmtMoney(inv.total_aed)}</span></div>}
              {!isBill && <div className="flex justify-end gap-6 text-ink/50"><span>PO total</span><span className="num w-32 text-right">{money(inv.po?.total)}</span></div>}
            </div>
          </Card>
          {!isBill && <Card title={`Goods receipts on ${inv.po_number} · ${inv.grns?.length || 0}`} pad={false} className="rise rise-1" testId="inv-grns">
            <Table testId="inv-grn-table" rows={inv.grns || []} rowKey={(g) => g.grn_id} cols={[
              { h: 'GRN', render: (g) => <span className="num font-bold">{g.number}</span> }, { h: 'Received', render: (g) => fmtDateTime(g.received_at) }, { h: 'By', render: (g) => g.received_by?.name },
              { h: 'Units', right: true, render: (g) => qty(g.lines.reduce((s, l) => s + l.received_qty, 0)) }, { h: 'Value', right: true, render: (g) => money(g.total_value) }]} />
          </Card>}
        </div>
        <div className="space-y-4">
          <Card title="Details" className="rise rise-1" testId="inv-details">
            <dl className="text-[13px] space-y-2.5">{[['Supplier', inv.supplier_name], ['Store', inv.branch], ['Invoice date', fmtDate(inv.invoice_date)], ['Due date', fmtDate(inv.due_date)], ['Recorded by', inv.created_by?.name], ['Recorded', fmtDateTime(inv.created_at)], ['Match tolerance', `±${m.tolerance_pct}%`]].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3"><dt className="text-ink/50">{k}</dt><dd className="font-semibold text-right">{v}</dd></div>))}</dl>
            {inv.notes && <div className="mt-4 rounded-xl bg-paper p-3 text-[13px]"><div className="label">Notes</div>{inv.notes}</div>}
          </Card>
          <Card title="Timeline" className="rise rise-2" testId="inv-timeline">
            <ul className="space-y-2 text-[12.5px]">{[...(inv.history || [])].reverse().map((h, i) => (<li key={i} className="flex gap-2"><span className="w-2 h-2 rounded-full bg-brand mt-1.5 shrink-0" /><div><b className="capitalize">{h.action.replace(/[:_]/g, ' ')}</b> <span className="text-ink/50">— {h.by?.name} · {fmtDateTime(h.at)}</span>{h.note && <div className="text-ink/60"><DhText text={h.note} /></div>}</div></li>))}</ul>
          </Card>
        </div>
      </div>

      <Modal open={modal === 'approve' || modal === 'reject'} onClose={() => setModal(null)} width="max-w-md" title={modal === 'approve' ? (inv.status === 'mismatch' ? 'Approve with override' : 'Approve invoice') : 'Reject invoice'} testId="inv-action-modal">
        {modal === 'approve' && inv.status === 'mismatch' && <Notice tone="warn">You are approving despite {m.issues.length} matching issue(s). The override note is recorded in the audit trail.</Notice>}
        <Field label={modal === 'approve' && inv.status === 'matched' ? 'Note (optional)' : 'Reason / override note'} className="mt-3"><Textarea value={note} onChange={(e) => setNote(e.target.value)} data-testid="inv-action-note" autoFocus /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className={modal === 'approve' ? 'btn-success' : 'btn-danger'} disabled={busy || ((modal === 'reject' || inv.status === 'mismatch') && !note.trim())} data-testid="inv-action-confirm" onClick={() => act(`/api/procurement/invoices/${id}/${modal}`, { note }, modal === 'approve' ? 'Invoice approved for payment' : 'Invoice rejected')}>Confirm</button></div>
      </Modal>
      <Modal open={modal === 'pay'} onClose={() => setModal(null)} width="max-w-md" title={`Mark ${inv.supplier_invoice_no} as paid`} testId="inv-pay-modal">
        <div className="grid gap-3"><Field label="Payment reference"><Input value={pay.payment_ref} onChange={(e) => setPay({ ...pay, payment_ref: e.target.value })} placeholder="Bank ref / cheque no." data-testid="inv-pay-ref" autoFocus /></Field>
          <Field label="Paid on"><DateInput value={pay.paid_at} onChange={(e) => setPay({ ...pay, paid_at: e.target.value })} data-testid="inv-pay-date" /></Field></div>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy} data-testid="inv-pay-confirm" onClick={() => act(`/api/procurement/invoices/${id}/mark-paid`, { payment_ref: pay.payment_ref, paid_at: pay.paid_at ? `${pay.paid_at}T12:00:00+04:00` : null }, <>{money(inv.total)} marked as paid</>)}><Banknote size={15} /> Confirm payment</button></div>
      </Modal>
    </>
  );
}
