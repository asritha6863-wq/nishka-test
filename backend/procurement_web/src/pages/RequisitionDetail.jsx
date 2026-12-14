import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Check, X, Undo2, Ban, Pencil, FileText, Plus, Trophy, Send, ArrowRight, Paperclip, PackageCheck, Receipt, Image as ImageIcon, ExternalLink, ScanLine, Repeat } from 'lucide-react';
import { get, post, upload, openFile } from '../api';
import { DhText, CurName } from '../components/Money';
import { useAuth } from '../auth';
import { Card, PageHeader, Spinner, Table, Badge, Modal, Field, Input, Select, Textarea, useToast, Notice, useAsync, Empty } from '../ui';
import { money, moneyText, fmtDate, fmtDateTime, qty, PRIORITY, OPEN_STAGES, POST_APPROVAL, DOC_KIND, typeOf } from '../format';
import { Lifecycle } from '../components/Lifecycle';
import { SetupTickets } from '../components/SetupTickets';
import { DateInput } from '../components/DateInput';
import { PoDateFields, badPoDate } from '../components/PoDate.jsx';
import { OrnamentTag } from '../components/LineExtras.jsx';
import { BudgetTopup } from '../components/BudgetTopup.jsx';
import { BudgetMove } from '../components/BudgetMove.jsx';
import { BankCheckNotice, bankText } from '../components/BankCheck.jsx';
import { ResendApproval } from '../components/ResendApproval.jsx';
import { useAcceptance, AcceptNote, AcceptBadge, optionHint } from '../components/Acceptance';
import { SupplyKindRow } from '../components/SupplyKind.jsx';
import { HandOverButton, HandOverNote } from '../components/HandOver.jsx';
import { ApproverTold } from '../components/ApproverTold.jsx';

const NOTIF_LABEL = {
  approval_needed: 'Approvers notified', ready_for_po: 'Procurement told to raise the PO', requester_approved_stage: 'Requester told: approved, moved on',
  requester_approved_final: 'Requester told: fully approved', requester_rejected: 'Requester told: rejected', requester_returned: 'Requester told: returned',
  requester_po_issued: 'Requester told: PO issued', requester_bill_approved: 'Requester told: bill approved', requester_issued: 'Requester told: issued by HO store',
  requester_handed_over: 'New requester told: handed over to them', requester_goods_received: 'Requester told: goods received', requester_bill_cleared: 'Requester told: bill cleared', goods_received_finance: 'Accounts told: goods received',
  invoice_for_accounts: 'Accounts told: invoice submitted', bill_cleared_procurement: 'Procurement told: bill cleared',
  aging_approver: 'Aging nudge → approvers', aging_requester: 'Aging nudge → requester',
  setup_ticket: 'IT told: setup ticket raised',
  store_head_fyi: 'FYI → above the Store Head (Store Head raised it himself)',
  delivery_due: 'Delivery due reminder', delivery_overdue: 'Overdue delivery nudge',
  po_pay_nudge: 'Requester told: PO issued — ask Accounts for the payment', payment_asked_accounts: 'Accounts told: payment asked',
};

/** pt.566 — the request's PO is issued → ask Accounts for the payment on the PO page */
function PayHint({ h, nav, svc }) {
  const m = (v) => money(v, h.currency);
  const open = h.open || [];
  const accounts = h.accounts_names?.length ? h.accounts_names.join(', ') : (h.payer_names || []).join(', ') || 'Accounts';
  const paidUp = h.remaining <= 0 && !open.length;
  return (
    <div className="mb-4"><Notice tone={paidUp ? 'success' : 'info'} testId="pr-pay-hint">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <b className="num">{h.number}</b> to {h.supplier} is {h.status === 'issued' ? 'issued' : svc && ['received', 'partially_received'].includes(h.status) ? 'confirmed — service received' : h.status.replace('_', ' ')} · total <b className="num">{m(h.total)}</b>{h.paid > 0 && <> · paid <b className="num">{m(h.paid)}</b></>}.{' '}
          {paidUp ? 'Fully paid.' : open.length ? <span data-testid="pr-pay-open">{open.map((r) => `${r.number} (${moneyText(r.amount, h.currency)}) — ${r.status === 'requested' ? `waiting for ${(h.approver_names || []).join(', ') || 'the Finance head'}'s approval` : `approved, ${(h.payer_names || []).join(', ') || 'Accounts'} to pay`}`).join(' · ')}.</span>
            : h.locked ? <span data-testid="pr-pay-locked">🔒 {h.locked}</span>
            : <>When the payment is due, ask Accounts for it on the PO — <b>{accounts}</b> are told at once, {(h.approver_names || []).join(', ') || 'the Finance head'} approves, then {(h.payer_names || []).join(', ') || 'Accounts'} pays.</>}
        </div>
        {h.can_request && !h.locked && <button className="btn-primary !py-1.5 !px-3 text-[12px] shrink-0" onClick={() => nav(`/purchase-orders/${h.po_id}?ask=pay`)} data-testid="pr-pay-ask-btn">{open.length || h.paid > 0 ? 'Ask for more / balance' : 'Ask Accounts for payment'}</button>}
      </div>
      {h.payment_due_date && <div className="text-[12px] mt-1 font-semibold" data-testid="pr-pay-due">Payment due {fmtDate(h.payment_due_date)}</div>}
      {h.nudge?.status === 'sent' && <div className="text-[11.5px] opacity-70 mt-1" data-testid="pr-pay-nudge">Reminder sent to {String(h.nudge.name || '').split(' ')[0]} · {fmtDateTime(h.nudge.at)}</div>}
    </Notice></div>
  );
}
// pt.317 — WhatsApp delivery ticks (send log paired with provider receipts)
const WA_TICK = {
  read: { glyph: '✓✓', cls: 'text-sky', label: 'Read' }, delivered: { glyph: '✓✓', cls: 'text-ink/60', label: 'Delivered' }, sent: { glyph: '✓', cls: 'text-moss', label: 'Sent' },
  awaiting: { glyph: '⏳', cls: 'text-amber', label: 'No receipt yet' }, failed: { glyph: '✗', cls: 'text-rust', label: 'Failed' }, undelivered: { glyph: '✗', cls: 'text-rust', label: 'Undelivered' },
  rejected: { glyph: '✗', cls: 'text-rust', label: 'Rejected' }, suppressed: { glyph: '◌', cls: 'text-ink/40', label: 'Preview — not sent' },
};

function Chain({ pr }) {
  // pt.277 — steps come from the backend (Requester → Store Head → Budget → Operations → Finance → Approved → PO)
  const steps = pr.steps || [];
  const cls = { done: 'bg-moss-soft text-moss', current: 'bg-brand text-white', todo: 'bg-ink/5 text-ink/45', failed: 'bg-rust-soft text-rust' };
  return (
    <ol className="flex items-center gap-2 flex-wrap" data-testid="approval-chain">
      {steps.map((s, i) => (
        <React.Fragment key={s.key}>
          {i > 0 && <ArrowRight size={14} className="text-ink/30" />}
          <li className={`pill ${cls[s.state] || cls.todo}`} data-testid={`chain-${s.key}`}>{s.key === 'draft' ? 'Requester' : s.label}{s.state === 'failed' ? ' ✕' : ''}</li>
        </React.Fragment>
      ))}
      {pr.status === 'cancelled' && <><ArrowRight size={14} className="text-ink/30" /><li className={`pill ${pr.handed_back ? 'bg-paper-2 text-ink/70' : 'bg-rust-soft text-rust'}`} data-testid="pr-chain-cancelled">{pr.handed_back ? 'handed back to IT' : 'cancelled'}</li></>}
    </ol>
  );
}

export default function RequisitionDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const { caps, me } = useAuth();
  const { data: pr, loading, reload } = useAsync(() => get(`/api/procurement/requisitions/${id}`), [id]);
  const [modal, setModal] = useState(null); // approve|reject|return|cancel|quote|convert|select
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [suppliers, setSuppliers] = useState([]);
  const [quote, setQuote] = useState({ supplier_id: '', quote_ref: '', quote_date: '', valid_until: '', delivery_days: '', payment_terms: '', notes: '', lines: {} });
  const [convert, setConvert] = useState({ supplier_id: '', quote_id: '', expected_delivery: '', payment_terms: '', notes: '', po_date: '', po_date_reason: '' });
  const acc = useAcceptance();   // pt.583 — how fast each supplier accepts POs (picker + quote comparison)
  const [compare, setCompare] = useState(null);
  const [issue, setIssue] = useState({ note: '', post_stock: true });
  const fileRef = useRef(null);

  useEffect(() => { if (modal === 'quote' || modal === 'convert') get('/api/procurement/suppliers').then((d) => setSuppliers(d.suppliers)); }, [modal]);
  // pt.378 — compare is keyed on the quotation set (ids + selection) so a quick quote captured while recording the PO shows up without a page reload
  const quoteSig = (pr?.quotations || []).map((q) => `${q.quote_id}:${q.is_selected ? 1 : 0}:${q.total}`).join('|');
  useEffect(() => {
    let live = true;
    if (!quoteSig) { setCompare(null); return undefined; }
    get(`/api/procurement/requisitions/${id}/quotations/compare`).then((d) => { if (live) setCompare({ ...d, sig: quoteSig }); }).catch(() => {});
    return () => { live = false; };
  }, [quoteSig, id]);
  const compareReady = compare && compare.sig === quoteSig;

  const act = async (path, body = {}, ok) => {
    setBusy(true);
    try { await post(path, body); toast(ok, 'success'); await reload(); setModal(null); setNote(''); }
    catch (e) { toast(e.detail || 'Action failed', 'error'); } finally { setBusy(false); }
  };
  const attach = async (list) => {
    for (const file of Array.from(list || [])) {
      try { await upload(`/api/procurement/requisitions/${id}/attachments`, file); toast(`${file.name} attached`, 'success'); }
      catch (e) { toast(e.detail || `Could not upload ${file.name}`, 'error'); }
    }
    if (fileRef.current) fileRef.current.value = '';
    await reload();
  };

  if (loading) return <Spinner />;
  if (!pr) return <Notice tone="error">Requisition not found.</Notice>;
  const rtype = pr.request_type || 'purchase';
  const isBill = rtype === 'bill';
  const isIssue = rtype === 'issue';
  const sourcing = !!(pr.can_source || caps.procurement);  // pt.307 — procurement team or this category's head (e.g. IT head for IT & Electronics)
  const editable = (pr.status === 'draft' && (pr.is_owner || caps.admin)) || (OPEN_STAGES.includes(pr.status) && (sourcing || caps.admin));
  const canQuote = !isBill && !isIssue && sourcing && [...OPEN_STAGES, 'approved'].includes(pr.status);
  const canConvert = !isBill && !isIssue && sourcing && pr.status === 'approved';
  const quotes = pr.quotations || [];
  const openConvert = () => { setConvert((c) => ({ ...c, supplier_id: pr.selected_supplier_id || '', quote_id: pr.selected_quotation_id || (quotes.length === 1 ? quotes[0].quote_id : '') })); setModal('convert'); };
  const poQuote = quotes.find((q) => q.quote_id === convert.quote_id) || null;   // the quotation the PO is raised from
  const varTone = (v) => (v?.state === 'over' ? 'text-rust' : v?.state === 'under' ? 'text-moss' : 'text-ink/55');
  const canCancel = ['draft', ...OPEN_STAGES, 'approved'].includes(pr.status) && (pr.is_owner || caps.procurement);
  const canAttach = pr.post_approval ? !!pr.post_approval.attach : (['draft', ...OPEN_STAGES, 'approved'].includes(pr.status) && (pr.is_owner || caps.procurement || caps.admin || caps.finance));
  // pt.307 — raised from a Helpdesk ticket → may go back to IT (repair / reuse) by procurement, the Category Head or the current approver
  const canHandBack = !!pr.ticket_id && ['draft', ...OPEN_STAGES, 'approved'].includes(pr.status) && (sourcing || pr.can_act || caps.admin);
  const atIssue = pr.status === 'pending_issue' && pr.can_act;
  const atTech = pr.status === 'pending_tech_validation';
  const onBehalf = !!pr.acting_on_behalf;
  const overBudget = !!pr.budget?.over;
  const overrideNeeded = overBudget && pr.status === 'pending_finance' && modal === 'approve';
  const techNoteShort = atTech && modal === 'approve' && note.trim().length < 5;
  const showLifecycle = !isBill && !isIssue && [...POST_APPROVAL, 'closed'].includes(pr.status);
  const waitingOn = (pr.waiting_on || []).map((w) => `${w.name} (${w.employee_id})`).join(', ');
  // pt.544 — a purchase in USD / INR: every price in that currency; est_total stays the AED value (approval limits, budgets)
  const cur = pr.currency || 'AED';
  const m = (v) => money(v, cur);
  const grams = (v) => (v == null || v === '' ? '—' : `${qty(v)} g`);

  return (
    <>
      <PageHeader eyebrow={<span className="inline-flex items-center gap-2">Requisition · {pr.branch} <span className={`pill ${typeOf(rtype).cls}`} data-testid="pr-type-badge">{typeOf(rtype).label}</span>{pr.category_name && <span className="pill bg-paper-2 text-ink/70" data-testid="pr-category-badge">{pr.category_name}</span>}{pr.subscription_number && <button type="button" className="pill bg-brand-soft text-brand" title="Raised from the Subscriptions list" onClick={() => nav('/subscriptions')} data-testid="pr-subscription-badge"><Repeat size={11} /> {pr.subscription_name} · {pr.subscription_number}</button>}</span>} title={<span className="num">{pr.number}</span>} sub={<Chain pr={pr} />}
        actions={<>
          {pr.status === 'draft' && pr.is_owner && <button className="btn-primary" onClick={() => act(`/api/procurement/requisitions/${id}/submit`, {}, 'Submitted for approval')} data-testid="pr-submit-btn"><Send size={15} /> Submit</button>}
          {editable && <button className="btn-ghost" onClick={() => nav(`/requisitions/${id}/edit`)} data-testid="pr-edit-btn"><Pencil size={15} /> Edit</button>}
          {atIssue && <button className="btn-success" onClick={() => setModal('issue')} data-testid="pr-issue-btn"><PackageCheck size={15} /> Mark issued</button>}
          {pr.can_act && <>
            {!atIssue && <button className={onBehalf ? 'btn-dark' : 'btn-success'} onClick={() => setModal('approve')} data-testid="pr-approve-btn"><Check size={15} /> {onBehalf ? 'Approve on behalf' : atTech ? 'Validate & recommend' : 'Approve'}</button>}
            <button className="btn-ghost" onClick={() => setModal('return')} data-testid="pr-return-btn"><Undo2 size={15} /> Return</button>
            <button className="btn-danger" onClick={() => setModal('reject')} data-testid="pr-reject-btn"><X size={15} /> Reject</button>
          </>}
          {canQuote && <button className="btn-ghost" onClick={() => { setQuote((q) => ({ ...q, lines: Object.fromEntries(pr.lines.map((l) => [l.line_id, (l.price_is_total ? l.est_total : l.est_unit_price) || ''])) })); setModal('quote'); }} data-testid="pr-add-quote-btn"><Plus size={15} /> Record quotation</button>}
          {pr.can_scan_quote && <button className="btn-ghost" onClick={() => nav(`/quote-scan?pr_id=${id}`)} data-testid="pr-scan-quote-btn"><ScanLine size={15} /> Scan quotation</button>}
          {canConvert && <button className="btn-dark" onClick={openConvert} data-testid="pr-convert-btn"><FileText size={15} /> Create purchase order</button>}
          {pr.po_id && <button className="btn-dark" onClick={() => nav(`/purchase-orders/${pr.po_id}`)} data-testid="pr-open-po-btn"><FileText size={15} /> Open {pr.po_number}</button>}
          {pr.inv_id && <button className="btn-dark" onClick={() => nav(`/invoices/${pr.inv_id}`)} data-testid="pr-open-invoice-btn"><Receipt size={15} /> Open {pr.inv_number}</button>}
          {canAttach && <><input ref={fileRef} type="file" className="hidden" multiple accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.xlsx,.xls,.docx" onChange={(e) => attach(e.target.files)} data-testid="pr-attach-input" /><button className="btn-ghost" onClick={() => fileRef.current?.click()} data-testid="pr-attach-btn"><Paperclip size={15} /> Attach</button></>}
          <HandOverButton pr={pr} onDone={reload} />
          {canCancel && <button className="btn-ghost text-rust" onClick={() => setModal('cancel')} data-testid="pr-cancel-btn"><Ban size={15} /> Cancel</button>}
          {canHandBack && <button className="btn-ghost" style={{ color: '#0F766E' }} onClick={() => setModal('hand-back')} data-testid="pr-hand-back-btn"><Undo2 size={15} /> Hand back to IT</button>}
        </>} />

      {pr.ticket_number && <div className="mb-4"><Notice tone={pr.handed_back ? 'warn' : 'info'} testId="pr-ticket-note">
        Raised from Helpdesk ticket <b className="num">{pr.ticket_number}</b> on behalf of {pr.requested_by?.name}.
        {pr.handed_back ? <> <b>Handed back to IT</b> by {pr.handed_back.by?.name}: “{pr.handed_back.note}”.</> : <> The ticket shows this request's progress and closes automatically once the goods are delivered.</>}
      </Notice></div>}

      <HandOverNote pr={pr} />
      {pr.po_ready && <div className="mb-4"><Notice tone="info" testId="pr-po-ready">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div><b>Fully approved — your turn to raise the purchase order.</b> Put the supplier's quotation on this request (scan it or record it), then create the PO from it.
            {pr.approved_est_total != null && <> Approved amount <b className="num" data-testid="pr-po-ready-approved">{money(pr.approved_est_total)}</b> incl. VAT — a higher quotation is allowed, the difference is shown.</>}</div>
          <div className="flex gap-2 shrink-0">
            <button className="btn-primary !py-1.5 !px-3 text-[12px]" onClick={() => nav(`/quote-scan?pr_id=${id}`)} data-testid="pr-po-ready-scan"><ScanLine size={13} /> Scan quotation</button>
            <button className="btn-dark !py-1.5 !px-3 text-[12px]" onClick={openConvert} data-testid="pr-po-ready-create"><FileText size={13} /> Create PO</button>
          </div>
        </div>
      </Notice></div>}
      {pr.can_act && <div className="mb-4"><Notice tone={onBehalf ? 'warn' : 'info'} testId={onBehalf ? 'pr-on-behalf' : 'pr-your-turn'}>{onBehalf ? <>This step (<b>{pr.stage_label}</b>) is waiting on <b>{waitingOn || 'nobody — no approver is set for it'}</b> — not you. As admin you can <b>approve on their behalf</b>; the decision is recorded under your name with an "on behalf" note.</> : atIssue ? <>This request is waiting for the <b>HO store</b> to issue the items — that's you. Mark it issued once handed over (the stock transfer is posted for catalogue items), or return / reject it.</> : atTech ? <>This request needs your <b>technical validation</b> — check the specs, stock / spare units and the supplier options, then record your recommendation (required) to pass it to the Category Head. Return it if the requester should change something.</> : <>This requisition is waiting for <b>{pr.stage_label}</b> — that's you. Approve to move it to the next step, return it to the requester for changes, or reject it with a reason.</>}</Notice></div>}
      {!pr.can_act && OPEN_STAGES.includes(pr.status) && waitingOn && <div className="mb-4"><Notice tone="info" testId="pr-waiting-on">Waiting for <b>{pr.stage_label}</b> — {waitingOn}.</Notice></div>}
      {pr.head_step && <div className="mb-4 rounded-xl border border-ink/10 bg-white px-4 py-3 text-[12.5px] text-ink/65" data-testid="pr-head-step"><b className="text-ink">Who is “{pr.head_step.label}” on this request?</b>{(pr.head_step.text || []).map((t, i) => <span key={i} className="block mt-0.5">{t}</span>)}</div>}
      {pr.can_resend_approval && !(pr.can_act && !onBehalf) && <div className="mb-4" data-testid="pr-resend-box"><ResendApproval path={`/api/procurement/requisitions/${id}/resend-approval`} name={(pr.waiting_on || []).slice(0, 2).map((w) => (w.name || '').split(' ')[0]).join(', ')} last={pr.approval_resent?.stage === pr.status ? pr.approval_resent : null} onSent={reload} testId="pr-resend-approval" /></div>}
      <ApproverTold told={pr.approver_told} />
      {pr.budget && ['draft', ...OPEN_STAGES].includes(pr.status) && (
        <div className="mb-4"><Notice tone={overBudget ? 'error' : 'success'} testId="pr-budget-note">
          <div className="font-bold">{overBudget ? '⚠ ' : '✓ '}{pr.budget.headline}</div>
          <ul className="mt-1 text-[12px] space-y-0.5">{pr.budget.lines.map((l) => <li key={l.scope} data-testid={`pr-budget-line-${l.scope}`}>{l.label}: spent {money(l.spent)} + this {money(pr.budget.amount)} = <b>{money(l.after)}</b> of {money(l.budget)} budget{l.over ? <span className="text-rust font-bold"> · over by {money(l.over_by)}</span> : <span className="text-moss"> · {money(l.remaining - pr.budget.amount)} left after</span>}</li>)}</ul>
          {overBudget && pr.status === 'pending_finance' && pr.can_act && <div className="mt-1 text-[12px]">Finance can still approve — an <b>override note</b> is required.</div>}
        </Notice></div>
      )}
      <BudgetMove pr={pr} onDone={reload} />
      <BudgetTopup pr={pr} onDone={reload} />
      <BankCheckNotice check={pr.bank_check} />
      {pr.budget_override && <div className="mb-4"><Notice tone="warn" testId="pr-budget-override-note"><b>Approved over budget</b> by {pr.budget_override.by?.name} on {fmtDateTime(pr.budget_override.at)} — “{pr.budget_override.note}” ({pr.budget_override.headline})</Notice></div>}
      {pr.status === 'invoice_created' && <div className="mb-4"><Notice tone="success" testId="pr-bill-approved-note">Bill approved — <b>{pr.inv_number}</b> is an approved invoice{pr.po_number ? <> and <b>{pr.po_number}</b> is its PO (e-mailed to the supplier for acceptance)</> : ''}.{pr.invoice?.status === 'paid' ? ' Already paid.' : pr.po_id ? <> To get it paid, open the PO and tap <b>Ask for payment</b> — the Finance head approves, then Accounts pays. <button className="btn-primary !py-1 !px-3 text-[12px] ml-1" onClick={() => nav(`/purchase-orders/${pr.po_id}?ask=pay`)} data-testid="pr-bill-ask-payment">Ask for payment</button></> : ' Ready for Finance to mark paid.'}</Notice></div>}
      {pr.po_pay && <PayHint h={pr.po_pay} nav={nav} svc={pr.supply_kind === 'service'} />}
      {pr.status === 'issued' && <div className="mb-4"><Notice tone="success" testId="pr-issued-note">Issued by <b>{pr.issued_by?.name}</b> on {fmtDateTime(pr.issued_at)}{(pr.stock_movements || []).length ? ` · ${pr.stock_movements.length / 2} catalogue item(s) transferred to ${pr.branch}` : ''}.</Notice></div>}
      {pr.is_aging && <div className="mb-4"><Notice tone="warn" testId="pr-aging-notice">⏳ Waiting <b>{pr.aging_days} working days</b> at {pr.stage_label} (since {fmtDateTime(pr.stage_since)}).{pr.aging_alerted ? ' The approver(s) have been reminded.' : ' A reminder will go to the approver(s) on the next hourly check.'}</Notice></div>}
      {pr.status === 'draft' && pr.approvals.some((a) => a.action === 'returned') && <div className="mb-4"><Notice tone="warn" testId="pr-returned-note">Returned by {pr.approvals.filter((a) => a.action === 'returned').slice(-1)[0].by.name}: “{pr.approvals.filter((a) => a.action === 'returned').slice(-1)[0].note}”. Edit and re-submit.</Notice></div>}
      {(pr.reorder_hold_warnings || []).length > 0 && <div className="mb-4"><Notice tone="warn" testId="pr-hold-flag"><b>Reorders on hold</b> at {pr.branch} for {pr.reorder_hold_warnings.map((w) => <span key={w.hold_id} data-testid={`pr-hold-flag-${w.category}`}><b>{w.category}</b>{w.note ? ` — “${w.note}”` : ''} ({w.by_name})</span>).reduce((acc, x, i) => (i ? [...acc, '; ', x] : [x]), [])}. Procurement flagged this category from Stock Turn — check before approving.</Notice></div>}
      {pr.stock_review?.category && <div className="mb-4"><Notice tone="info" testId="pr-stock-review-note">Raised from <b>Stock Turn</b> · {pr.stock_review.category}{pr.stock_review.status ? ` · ${pr.stock_review.status}` : ''}{pr.stock_review.turn != null ? ` · turn ${Number(pr.stock_review.turn).toFixed(2)}× vs goal ${pr.stock_review.goal ?? '—'}×` : ''}{pr.stock_review.avg_stock != null ? ` · avg stock ${Number(pr.stock_review.avg_stock).toLocaleString()} ${pr.stock_review.unit || ''} vs proposal ${Number(pr.stock_review.proposal || 0).toLocaleString()} ${pr.stock_review.unit || ''}` : ''}</Notice></div>}

      <div className="grid lg:grid-cols-[1fr_340px] gap-4 items-start">
        <div className="space-y-4">
          {isBill && pr.bill && (
            <Card title="Bill to approve" className="rise" testId="pr-bill">
              <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-2 text-[13px]">
                {[['Supplier / biller', pr.bill.supplier_name], ['Bill number', <span className="num">{pr.bill.bill_no}</span>], ['Bill date', fmtDate(pr.bill.bill_date)], ['For', pr.bill.description || '—'],
                  ['Amount incl. VAT', <b className="num" data-testid="pr-bill-amount">{money(pr.bill.amount_incl_vat, cur)}</b>], ['VAT', <span className="num">{money(pr.bill.vat_amount, cur)}</span>],
                  ...(pr.bill.bank && Object.keys(pr.bill.bank).length ? [['Bank on the bill', <span className="text-[12px]" data-testid="pr-bill-bank">{bankText(pr.bill.bank)}</span>]] : []),
                  ...(cur !== 'AED' ? [['AED value (approvals & budget)', <span className="num" data-testid="pr-bill-aed">{money(pr.est_total)}{pr.fx_text ? <span className="text-ink/45 font-normal"> · {pr.fx_text}</span> : null}</span>]] : [])].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 border-b border-ink/[0.05] py-1"><dt className="text-ink/50">{k}</dt><dd className="font-semibold text-right">{v}</dd></div>))}
              </dl>
              {pr.invoice && <div className="mt-3 text-[12.5px] text-ink/60">Invoice <button className="num underline decoration-dotted font-bold text-ink" onClick={() => nav(`/invoices/${pr.inv_id}`)} data-testid="pr-bill-invoice-link">{pr.inv_number}</button> · <Badge status={pr.invoice.status} /></div>}
            </Card>
          )}
          <Card title={isBill ? 'Line detail' : isIssue ? `Items to issue → ${pr.branch}` : 'Lines'} pad={false} className="rise" testId="pr-lines">
            <Table testId="pr-lines-table" rows={pr.lines} rowKey={(l) => l.line_id} cols={[
              { h: '#', render: (l, i) => <span className="text-ink/40">{i + 1}</span> },
              { h: 'Description', render: (l) => <><span className="font-semibold">{l.description}</span><OrnamentTag text={l.ornament_text} testId={`pr-line-ornament-tag-${l.line_id}`} />{l.item_id && <span className="pill bg-moss-soft text-moss ml-2 !py-0">catalogue</span>}{(l.brand || l.model) && <div className="text-[11px] text-ink/50" data-testid={`pr-line-brand-model-${l.line_id}`}>{[l.brand && `Brand: ${l.brand}`, l.model && `Model: ${l.model}`].filter(Boolean).join(' · ')}</div>}</> },
              { h: pr.with_weights ? 'Pieces' : 'Qty', right: true, render: (l) => `${qty(l.qty)} ${pr.with_weights ? 'pcs' : l.unit || ''}` },
              ...(pr.with_weights ? [{ h: 'Gross / Net wt.', right: true, render: (l) => <span className="num text-[12px]" data-testid={`pr-line-weights-${l.line_id}`}>{grams(l.gross_weight)} / {grams(l.net_weight)}</span> }] : []),
              { h: isIssue ? 'Value' : 'Unit price', right: true, render: (l) => <span className={l.price_is_total ? 'text-ink/50' : ''}>{l.discount ? <span data-testid={`pr-line-list-price-${l.line_id}`}>{m(l.list_price)}</span> : m(l.est_unit_price)}</span> },
              ...(pr.lines.some((l) => Number(l.discount) > 0) ? [{ h: 'Discount', right: true, render: (l) => (Number(l.discount) > 0 ? <span className="num text-moss" data-testid={`pr-line-discount-${l.line_id}`}>− {m(l.discount)}</span> : <span className="text-ink/30">—</span>) }] : []),
              { h: isBill ? 'Total' : 'Amount (before VAT)', right: true, render: (l) => <><b>{m(l.est_total)}</b>{l.price_is_total && <div className="text-[10.5px] text-ink/45" data-testid={`pr-line-total-price-${l.line_id}`}>priced for the line</div>}</> },
            ]} />
            <div className="px-4 py-3 border-t border-ink/[0.06] text-[13px] space-y-1">
              {Number(pr.est_vat) > 0 && <>
                <div className="flex justify-end text-[12.5px]"><span className="text-ink/55 mr-4">Subtotal (before VAT)</span><span className="num" data-testid="pr-subtotal">{m(cur === 'AED' ? pr.est_subtotal : pr.est_subtotal_fc)}</span></div>
                <div className="flex justify-end text-[12.5px]"><span className="text-ink/55 mr-4">VAT {Number(pr.est_vat_pct || 0)}%</span><span className="num" data-testid="pr-vat">{m(cur === 'AED' ? pr.est_vat : pr.est_vat_fc)}</span></div>
              </>}
              <div className="flex justify-end"><span className="text-ink/55 mr-4">{isBill ? 'Bill amount incl. VAT' : Number(pr.est_vat) > 0 ? 'Total incl. VAT' : 'Total (no VAT)'}</span><span className="num font-extrabold text-lg" data-testid="pr-total">{m(cur === 'AED' ? pr.est_total : (pr.est_total_fc ?? pr.est_total))}</span></div>
              {cur !== 'AED' && <div className="flex justify-end text-[12px] text-ink/55" data-testid="pr-total-aed">AED value <span className="num font-bold text-ink ml-2">{money(pr.est_total)}</span><span className="ml-2">· <DhText text={pr.fx_text} /></span></div>}
            </div>
          </Card>

          {showLifecycle && <Lifecycle pr={pr} onDone={reload} onOpenPo={(poId) => nav(`/purchase-orders/${poId}`)} canCreatePo={canConvert} onCreatePo={openConvert} />}
          <SetupTickets pr={pr} onDone={reload} />

          <Card title={`Attachments · ${(pr.attachments || []).length}`} className="rise rise-1" testId="pr-attachments">
            {!(pr.attachments || []).length ? <div className="text-[13px] text-ink/50">{isBill ? 'No bill attached yet — use Attach to add the PDF or photo.' : 'No files attached.'}</div> : (
              <ul className="flex flex-wrap gap-2">{pr.attachments.map((a) => (
                <li key={a.file_id}>
                  <button className="pill bg-paper-2 text-ink/80 !py-1.5 !pl-2.5 inline-flex items-center gap-1.5 hover:bg-brand-soft hover:text-brand-deep" onClick={() => openFile(a.file_id)} data-testid={`pr-attachment-${a.file_id}`} title={`Uploaded by ${a.uploaded_by?.name || ''} · ${fmtDateTime(a.at)}`}>
                    {/\.(jpe?g|png|webp|heic|heif)$/i.test(a.name) ? <ImageIcon size={13} /> : <FileText size={13} />}<span className="max-w-[240px] truncate">{a.name}</span>
                    {a.kind && DOC_KIND[a.kind] && <span className="pill bg-ink text-white !py-0 !px-1.5 text-[9.5px]" data-testid={`pr-attachment-kind-${a.file_id}`}>{DOC_KIND[a.kind]}</span>}
                    <span className="text-ink/40 text-[10.5px]">{Math.max(1, Math.round((a.size || 0) / 1024))} KB</span><ExternalLink size={11} className="opacity-50" />
                  </button>
                </li>))}</ul>
            )}
          </Card>

          {!isBill && !isIssue && <Card title={`Quotations · ${pr.quotations.length}`} className="rise rise-1" testId="pr-quotations">
            {!pr.quotations.length ? <Empty title="No quotations recorded" hint={caps.procurement ? 'Record at least two supplier quotes to compare before approving.' : 'Procurement will attach supplier quotations here.'} /> : !compareReady ? <div className="text-[12.5px] text-ink/50 py-3" data-testid="quote-compare-loading">Loading comparison…</div> : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-[13px]" data-testid="quote-compare">
                    <thead><tr><th className="th">Line</th><th className="th text-right">Qty</th>{compare?.quotes?.map((q) => <th key={q.quote_id} className="th text-right">{q.supplier_name}{q.is_selected && <Trophy size={12} className="inline ml-1 text-amber" />}<div className="mt-1 flex justify-end normal-case tracking-normal"><AcceptBadge s={acc.find(q.supplier_id, q.supplier_name)} testId={`quote-accept-${q.quote_id}`} /></div></th>)}</tr></thead>
                    <tbody>
                      {compare?.matrix?.map((m) => (
                        <tr key={m.line_id}><td className="td font-semibold">{m.description}{m.price_is_total && <div className="text-[10.5px] text-ink/45 font-normal">line total</div>}</td><td className="td text-right num">{qty(m.qty)}</td>
                          {m.cells.map((c) => <td key={c.quote_id} className={`td text-right num ${c.is_lowest ? 'text-moss font-bold' : ''}`} data-testid={`quote-cell-${m.line_id}-${c.quote_id}`}>{c.unit_price == null ? <span className="text-ink/30">—</span> : m.price_is_total ? money(c.total, cur) : money(c.unit_price, cur)}</td>)}</tr>
                      ))}
                      <tr className="bg-paper/60"><td className="td font-extrabold">{pr.vat_applies === false ? 'Total (no VAT)' : 'Total incl. VAT'}</td><td className="td" />
                        {compare?.quotes?.map((q) => { const t = compare.totals.find((x) => x.quote_id === q.quote_id); return <td key={q.quote_id} className={`td text-right num font-extrabold ${t?.is_cheapest ? 'text-moss' : ''}`}>{money(q.total, cur)}{t?.is_cheapest && <div className="text-[10px] uppercase tracking-wide">cheapest</div>}</td>; })}</tr>
                      <tr><td className="td text-ink/55">Delivery · terms</td><td className="td" />{compare?.quotes?.map((q) => <td key={q.quote_id} className="td text-right text-[12px] text-ink/60">{q.delivery_days ?? '—'} days · {q.payment_terms || '—'}</td>)}</tr>
                      {compare?.quotes?.some((q) => q.vs_approved) && (
                        <tr data-testid="quote-variance-row"><td className="td text-ink/55">Against the approved amount</td><td className="td" />{compare.quotes.map((q) => <td key={q.quote_id} className={`td text-right text-[12px] font-semibold ${varTone(q.vs_approved)}`} data-testid={`quote-variance-${q.quote_id}`}>{q.vs_approved?.text || '—'}</td>)}</tr>
                      )}
                      {sourcing && !pr.po_id && [...OPEN_STAGES, 'approved'].includes(pr.status) && (
                        <tr><td className="td" /><td className="td" />{compare?.quotes?.map((q) => <td key={q.quote_id} className="td text-right">{q.is_selected ? <span className="pill bg-amber-soft text-amber">Selected</span> : <button className="btn-ghost btn-sm" onClick={() => act(`/api/procurement/quotations/${q.quote_id}/select`, {}, `${q.supplier_name} selected — requisition re-priced`)} data-testid={`select-quote-${q.quote_id}`}>Select</button>}</td>)}</tr>
                      )}
                    </tbody>
                  </table>
                </div>
                {pr.selected_supplier_name && <div className="mt-3 text-[12.5px] text-ink/60">Selected supplier: <b className="text-ink">{pr.selected_supplier_name}</b> — requisition lines were re-priced from this quote.</div>}
              </>
            )}
          </Card>}

          <Card title="Approval history" className="rise rise-2" testId="pr-approvals">
            {!pr.approvals.length ? <div className="text-[13px] text-ink/50">No decisions yet.</div> : (
              <ul className="space-y-2">{pr.approvals.map((a, i) => (
                <li key={i} className="flex items-start gap-3 text-[13px]" data-testid={`approval-${a.action}`}>
                  <Badge status={a.action === 'approved' ? 'approved' : a.action === 'rejected' ? 'rejected' : 'draft'}>{a.action}</Badge>
                  <div className="flex-1"><b>{a.stage_label}</b> by {a.by.name}{a.on_behalf && <span className="pill bg-amber-soft text-amber ml-1.5" data-testid="approval-on-behalf">on behalf</span>} <span className="text-ink/45">· {fmtDateTime(a.at)}</span>{a.note && <div className="text-ink/65 mt-0.5">“<DhText text={a.note} />”</div>}</div>
                </li>))}</ul>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Details" className="rise rise-1" testId="pr-details">
            <dl className="text-[13px] space-y-2.5">
              {[['Status', <Badge status={pr.status}>{pr.status === 'goods_received' && pr.supply_kind === 'service' ? 'Service received' : pr.head_step ? pr.head_step.label : null}</Badge>], ...(OPEN_STAGES.includes(pr.status) && waitingOn ? [['Waiting on', <span data-testid="pr-detail-waiting-on">{waitingOn}</span>]] : []), ['Type', <span data-testid="pr-detail-type">{typeOf(rtype).label}</span>], ...(rtype === 'purchase' ? [['Goods / service', <SupplyKindRow pr={pr} onDone={reload} />], ['Currency', <span data-testid="pr-detail-currency"><CurName cur={cur} />{cur !== 'AED' && pr.fx_text ? <span className="block text-[11px] text-ink/50 font-normal"><DhText text={pr.fx_text} /> (this request)</span> : null}</span>], ['VAT', <span data-testid="pr-detail-vat">{pr.vat_applies === false ? 'No VAT' : 'VAT added'}</span>], ...(pr.payment_condition ? [['Payment condition', <span data-testid="pr-detail-paycond">{pr.payment_condition}</span>]] : []), ['Company seal', <span data-testid="pr-detail-seal">{pr.company_seal === false ? 'No — PO prints without the seal' : 'Yes — stamped on the PO'}</span>], ...(pr.po_date_preset?.po_date ? [['PO date', <span data-testid="pr-detail-po-date-preset">{fmtDate(pr.po_date_preset.po_date)}<span className="block text-[11px] text-ink/50 font-normal">fixed in advance · {pr.po_date_preset.reason}</span></span>]] : [])] : []), ['Category', <span data-testid="pr-detail-category">{pr.category_name || '—'}{pr.category_owners?.length ? <span className="block text-[11px] text-ink/50 font-normal">head: {pr.category_owners.map((o) => o.name).join(', ')}</span> : null}{pr.tech_validators?.length ? <span className="block text-[11px] text-ink/50 font-normal" data-testid="pr-detail-validators">tech check: {pr.tech_validators.map((o) => o.name).join(', ')}</span> : null}{pr.po_issuers?.length ? <span className="block text-[11px] text-ink/50 font-normal" data-testid="pr-detail-po-owners">PO raised by: {pr.po_issuers.map((o) => o.name).join(', ')}{pr.po_by_category ? '' : ' (Procurement team)'}</span> : null}</span>], ['Requested by', <span data-testid="pr-detail-requested-by">{pr.requested_by.name}{pr.handover ? <span className="block text-[11px] text-ink/50 font-normal">handed over from {pr.handover.from?.name}</span> : null}</span>], ...(pr.new_joiner ? [['New joiner', <span data-testid="pr-detail-new-joiner">{pr.new_joiner.name}{pr.new_joiner.employee_id ? ` (${pr.new_joiner.employee_id})` : ''} · {pr.new_joiner.designation}{pr.new_joiner.start_date_ddmm ? ` · starts ${pr.new_joiner.start_date_ddmm}` : ''}</span>]] : []), ...(pr.for_employee?.name ? [['For', <span data-testid="pr-detail-for-employee">{pr.for_employee.name} ({pr.for_employee.employee_id}){pr.for_employee.designation ? ` · ${pr.for_employee.designation}` : ''}</span>]] : []), ['For department', <span data-testid="pr-detail-for-department">{pr.for_department || '—'}</span>], ['Requester dept', pr.department || '—'], ...(pr.recurring ? [['Repeats', <span className="pill bg-sky-soft text-sky" data-testid="pr-detail-recurring">🔁 monthly</span>]] : []), ['Priority', <span className={`capitalize ${PRIORITY[pr.priority]}`}>{pr.priority}</span>], ['Needed by', fmtDate(pr.needed_by)], ['Created', fmtDateTime(pr.created_at)], ['Submitted', fmtDateTime(pr.submitted_at)], ['Approval chain', <span data-testid="pr-detail-chain-steps">{(pr.chain || []).filter((k) => k.startsWith('pending_')).length + ' steps'}{(pr.chain || []).includes('pending_md') ? <span className="block text-[11px] text-brand-deep font-normal">incl. Managing Director (above threshold)</span> : null}</span>]].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3"><dt className="text-ink/50">{k}</dt><dd className="font-semibold text-right">{v}</dd></div>))}
            </dl>
            {pr.justification && <div className="mt-4 rounded-xl bg-paper p-3 text-[13px]"><div className="label">Justification</div>{pr.justification}</div>}
          </Card>
          <Card title="Timeline" className="rise rise-2" testId="pr-timeline">
            <ul className="space-y-2 text-[12.5px]">{[...pr.history].reverse().map((h, i) => (
              <li key={i} className="flex gap-2"><span className="w-2 h-2 rounded-full bg-brand mt-1.5 shrink-0" /><div><b className="capitalize">{h.action === 'goods_received' && pr.supply_kind === 'service' ? 'service received' : h.action.replace(/[:_]/g, ' ')}</b> <span className="text-ink/50">— {h.by?.name} · {fmtDateTime(h.at)}</span>{h.note && <div className="text-ink/60"><DhText text={h.note} /></div>}</div></li>))}</ul>
          </Card>
          <Card title={`Notifications sent · ${(pr.notifications || []).length}`} className="rise rise-3" testId="pr-notifications">
            {!(pr.notifications || []).length ? <div className="text-[13px] text-ink/50">No WhatsApp / e-mail alerts yet — approvers are notified the moment the requisition reaches their stage.</div> : (
              <ul className="space-y-2.5 text-[12.5px]">{pr.notifications.map((n) => (
                <li key={n.log_id} data-testid={`pr-notif-${n.kind}`}>
                  <div className="flex justify-between gap-2"><b>{NOTIF_LABEL[n.kind] || n.kind.replace(/_/g, ' ')}</b><span className="text-ink/45 whitespace-nowrap">{fmtDateTime(n.at)}</span></div>
                  <div className="flex flex-wrap gap-1 mt-1">{n.recipients.map((r) => { const d = r.wa_delivery; const tk = d ? (WA_TICK[d.tick] || WA_TICK.sent) : null; return (
                    <span key={r.employee_id} className="pill bg-paper-2 text-ink/70" title={`WhatsApp: ${r.whatsapp || 'off'}${tk ? ` → ${tk.label}${d.tick_at ? ' ' + fmtDateTime(d.tick_at) : ''}${d.error ? ' — ' + d.error : ''}` : ''} · E-mail: ${r.email || 'off'}`} data-testid={`pr-notif-rcpt-${r.employee_id}`}>
                      {r.name?.split(' ').slice(0, 2).join(' ')} <span className="opacity-60 num">{r.employee_id}</span>
                      {tk ? <span className={`ml-1 font-black ${tk.cls}`} data-testid={`pr-wa-tick-${r.employee_id}`}>{tk.glyph}</span>
                        : <span className={`ml-1 ${/sent|suppressed/.test(r.whatsapp || '') ? 'text-moss' : 'text-ink/35'}`}>WA</span>}
                      <span className={`ml-1 ${/sent|suppressed/.test(r.email || '') ? 'text-moss' : 'text-ink/35'}`}>✉</span>
                    </span>); })}
                    {!n.recipients.length && <span className="text-ink/45 italic">nobody to notify</span>}</div>
                </li>))}</ul>
            )}
            {!!(pr.notifications || []).length && pr.wa_receipts_connected === false && <div className="text-[11px] text-amber mt-2" data-testid="pr-wa-hint">✓ = accepted by WhatsApp. Delivered / read ticks (✓✓) appear once ConnectPanels posts status callbacks to Nishka One.</div>}
          </Card>
        </div>
      </div>

      <Modal open={['approve', 'reject', 'return', 'cancel', 'hand-back'].includes(modal)} onClose={() => setModal(null)} width="max-w-md" title={{ approve: onBehalf ? `Approve on behalf · ${pr.stage_label}` : atTech ? 'Technical validation' : `Approve · ${pr.stage_label}`, reject: 'Reject requisition', return: 'Return to requester', cancel: 'Cancel requisition', 'hand-back': `Hand ${pr.number} back to IT` }[modal] || ''} testId="pr-action-modal">
        {overrideNeeded && <div className="mb-3"><Notice tone="error" testId="pr-override-required">{pr.budget.headline}. Add an override note explaining why Finance approves this over budget.</Notice></div>}
        {modal === 'approve' && onBehalf && <div className="mb-3"><Notice tone="warn" testId="pr-on-behalf-note">You are approving <b>on behalf of {waitingOn || 'the named approver'}</b>. The approval history will show your name with an "on behalf" tag.</Notice></div>}
        {modal === 'approve' && atTech && <div className="mb-3"><Notice tone="info" testId="pr-tech-note">Record what you checked — specs, stock / spare units, estimate. This recommendation is shown to the Category Head and every approver after you.</Notice></div>}
        {modal === 'hand-back' && <div className="mb-3"><Notice tone="info" testId="pr-hand-back-note">The request closes as <b>handed back</b>; ticket <b className="num">{pr.ticket_number}</b> returns to its IT assignee with your note as a comment. IT can send it to Procurement again later if a purchase is still needed.</Notice></div>}
        <Field label={modal === 'approve' ? (overrideNeeded ? 'Override note (required — over budget)' : atTech ? 'Technical recommendation (required)' : 'Note (optional)') : modal === 'hand-back' ? 'Why does this go back to IT? (required)' : 'Reason'}><Textarea value={note} onChange={(e) => setNote(e.target.value)} data-testid="pr-action-note" autoFocus placeholder={modal === 'hand-back' ? 'e.g. Existing laptop can be repaired / a spare unit is available' : atTech && modal === 'approve' ? 'e.g. Specs OK for the role; no spare unit in stock — recommend purchase, est. AED 4,200 from Jumbo' : undefined} /></Field>
        <div className="flex justify-end gap-2 mt-4">
          <button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className={modal === 'approve' ? (onBehalf ? 'btn-dark' : 'btn-success') : modal === 'hand-back' ? 'btn-dark' : 'btn-danger'} disabled={busy || techNoteShort || ((modal !== 'approve' || overrideNeeded) && !note.trim())} data-testid="pr-action-confirm"
            onClick={() => act(`/api/procurement/requisitions/${id}/${modal}`, { note }, { approve: onBehalf ? 'Approved on behalf' : atTech ? 'Validated — passed to the Category Head' : 'Approved', reject: 'Rejected', return: 'Returned to requester', cancel: 'Cancelled', 'hand-back': 'Handed back to IT' }[modal])}>Confirm</button>
        </div>
      </Modal>

      <Modal open={modal === 'issue'} onClose={() => setModal(null)} width="max-w-md" title={`Mark ${pr.number} as issued`} testId="pr-issue-modal">
        <Notice tone="info">Confirms the HO store handed the items over to <b>{pr.branch}</b>. The requester is notified and the request closes as <b>Issued</b>.</Notice>
        <Field label="Note (optional)" className="mt-3"><Textarea value={issue.note} onChange={(e) => setIssue({ ...issue, note: e.target.value })} placeholder="e.g. sent with the Tuesday van" data-testid="pr-issue-note" autoFocus /></Field>
        <label className="flex items-center gap-2 text-[13px] font-semibold mt-3"><input type="checkbox" checked={issue.post_stock} onChange={(e) => setIssue({ ...issue, post_stock: e.target.checked })} data-testid="pr-issue-post-stock" /> Post stock transfer for catalogue items ({pr.lines.filter((l) => l.item_id).length} of {pr.lines.length} lines)</label>
        <div className="flex justify-end gap-2 mt-4">
          <button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-success" disabled={busy} data-testid="pr-issue-confirm" onClick={() => act(`/api/procurement/requisitions/${id}/issue`, issue, `${pr.number} marked as issued`)}><PackageCheck size={15} /> Mark issued</button>
        </div>
      </Modal>

      <Modal open={modal === 'quote'} onClose={() => setModal(null)} title="Record supplier quotation" testId="quote-modal">
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Supplier"><Select value={quote.supplier_id} onChange={(e) => setQuote({ ...quote, supplier_id: e.target.value })} data-testid="quote-supplier"><option value="">Select…</option>{suppliers.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.name}{optionHint(acc.find(s.supplier_id, s.name))}</option>)}</Select><AcceptNote s={quote.supplier_id ? acc.find(quote.supplier_id) : null} testId="quote-supplier-accept-note" /></Field>
          <Field label="Quote reference"><Input value={quote.quote_ref} onChange={(e) => setQuote({ ...quote, quote_ref: e.target.value })} data-testid="quote-ref" /></Field>
          <Field label="Quote date"><DateInput value={quote.quote_date} onChange={(e) => setQuote({ ...quote, quote_date: e.target.value })} /></Field>
          <Field label="Valid until"><DateInput value={quote.valid_until} onChange={(e) => setQuote({ ...quote, valid_until: e.target.value })} /></Field>
          <Field label="Delivery (days)"><Input type="number" value={quote.delivery_days} onChange={(e) => setQuote({ ...quote, delivery_days: e.target.value })} data-testid="quote-delivery" /></Field>
          <Field label="Payment terms"><Input value={quote.payment_terms} onChange={(e) => setQuote({ ...quote, payment_terms: e.target.value })} placeholder={pr.payment_condition || 'e.g. 30 days'} /></Field>
        </div>
        <div className="mt-4 label" data-testid="quote-prices-label">Prices ({cur}, ex-VAT) — unit price, or the whole line where marked</div>
        <div className="space-y-2">{pr.lines.map((l) => (
          <div key={l.line_id} className="grid grid-cols-[1fr_90px_130px] gap-2 items-center text-[13px]"><span className="font-semibold truncate">{l.description}{l.price_is_total && <span className="pill bg-paper-2 text-ink/60 !py-0 ml-1.5 text-[10px]" data-testid={`quote-line-total-${l.line_id}`}>line total</span>}</span><span className="num text-ink/50 text-right">{qty(l.qty)} {l.unit}</span>
            <Input type="number" step="any" min="0" value={quote.lines[l.line_id] ?? ''} onChange={(e) => setQuote({ ...quote, lines: { ...quote.lines, [l.line_id]: e.target.value } })} data-testid={`quote-price-${l.line_id}`} /></div>))}</div>
        <Field label="Notes" className="mt-3"><Input value={quote.notes} onChange={(e) => setQuote({ ...quote, notes: e.target.value })} /></Field>
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-primary" disabled={busy || !quote.supplier_id} data-testid="quote-save" onClick={() => act(`/api/procurement/requisitions/${id}/quotations`, { ...quote, delivery_days: quote.delivery_days === '' ? null : Number(quote.delivery_days), quote_date: quote.quote_date || null, valid_until: quote.valid_until || null, lines: pr.lines.filter((l) => quote.lines[l.line_id] !== '' && quote.lines[l.line_id] != null).map((l) => (l.price_is_total ? { line_id: l.line_id, unit_price: 0, line_total: Number(quote.lines[l.line_id]) } : { line_id: l.line_id, unit_price: Number(quote.lines[l.line_id]) })) }, 'Quotation recorded')}>Save quotation</button></div>
      </Modal>

      <Modal open={modal === 'convert'} onClose={() => setModal(null)} title="Create purchase order" width="max-w-lg" testId="convert-modal">
        <Notice tone="info">{quotes.length ? 'Pick the quotation this PO is raised from — its supplier and prices go on the PO.' : 'No quotation on this request — pick the supplier; the request\'s own prices are used.'} The PO is created as a draft you then issue.</Notice>
        <div className="grid sm:grid-cols-2 gap-3 mt-4">
          {quotes.length > 0 && <Field label="Quotation" className="sm:col-span-2"><Select value={convert.quote_id} onChange={(e) => setConvert({ ...convert, quote_id: e.target.value })} data-testid="convert-quote"><option value="">Select the quotation…</option>{quotes.map((q) => <option key={q.quote_id} value={q.quote_id}>{q.supplier_name} · {moneyText(q.total, q.currency || cur)}{q.quote_ref ? ` · ${q.quote_ref}` : ''}{q.is_selected ? ' · selected' : ''}</option>)}</Select>
            {poQuote?.vs_approved && <div className={`text-[12px] font-semibold mt-1 ${varTone(poQuote.vs_approved)}`} data-testid="convert-quote-variance">{poQuote.vs_approved.text}{poQuote.vs_approved.state === 'over' ? ' — allowed; the people who sign the PO see the difference.' : ''}</div>}
            <AcceptNote s={poQuote ? acc.find(poQuote.supplier_id, poQuote.supplier_name) : null} testId="convert-quote-accept-note" /></Field>}
          {!quotes.length && <Field label="Supplier" className="sm:col-span-2"><Select value={convert.supplier_id} onChange={(e) => setConvert({ ...convert, supplier_id: e.target.value })} data-testid="convert-supplier"><option value="">{pr.selected_supplier_name ? `Selected quote — ${pr.selected_supplier_name}` : 'Select supplier…'}</option>{suppliers.map((s) => <option key={s.supplier_id} value={s.supplier_id}>{s.name}{optionHint(acc.find(s.supplier_id, s.name))}</option>)}</Select><AcceptNote s={acc.find(convert.supplier_id || pr.selected_supplier_id, convert.supplier_id ? '' : pr.selected_supplier_name)} testId="convert-supplier-accept-note" /></Field>}
          <Field label="Expected delivery"><DateInput value={convert.expected_delivery} onChange={(e) => setConvert({ ...convert, expected_delivery: e.target.value })} data-testid="convert-delivery" /></Field>
          <Field label="Payment terms"><Input value={convert.payment_terms} onChange={(e) => setConvert({ ...convert, payment_terms: e.target.value })} placeholder={pr.payment_condition || 'from supplier / quote'} data-testid="convert-payment-terms" /></Field>
          <Field label="Notes for supplier" className="sm:col-span-2"><Input value={convert.notes} onChange={(e) => setConvert({ ...convert, notes: e.target.value })} /></Field>
        </div>
        {(() => {   // pt.552 — import PO to an Indian supplier without its IEC → warn before the PO is made
          const sup = suppliers.find((s) => s.supplier_id === (poQuote?.supplier_id || convert.supplier_id || pr.selected_supplier_id));
          return sup && sup.country === 'India' && !sup.iec_code ? (
            <div className="mt-3"><Notice tone="warn" testId="convert-iec-warn"><b>{sup.name}</b> is an Indian supplier with <b>no export IEC code</b> yet — the PO will print without it. <button type="button" className="underline font-semibold" onClick={() => { setModal(null); nav(`/suppliers/${sup.supplier_id}`); }} data-testid="convert-iec-open-supplier">Add it on the supplier card</button> first, or create the PO now and re-send it once the IEC is in.</Notice></div>
          ) : null;
        })()}
        {pr.po_date_preset?.po_date && !convert.po_date && <div className="mt-3"><Notice tone="info" testId="convert-po-date-preset">This PO will be dated {fmtDate(pr.po_date_preset.po_date)} — fixed in advance ({pr.po_date_preset.reason}).</Notice></div>}
        {caps.po_date_editor && <div className="mt-4 rounded-xl border border-ink/10 p-3" data-testid="convert-po-date">
          <div className="label">PO date — back-date when the supplier asks for an earlier date</div>
          <PoDateFields allowReal testId="convert-po-date" limit={me?.po_date_limit} value={convert.po_date} reason={convert.po_date_reason} onChange={(v) => setConvert({ ...convert, po_date: v.po_date, po_date_reason: v.reason })} />
        </div>}
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setModal(null)}>Back</button>
          <button className="btn-dark" disabled={busy || (quotes.length ? !convert.quote_id : (!convert.supplier_id && !pr.selected_supplier_id)) || (!!convert.po_date && (!convert.po_date_reason.trim() || badPoDate(convert.po_date, me?.po_date_limit)))} data-testid="convert-confirm" onClick={async () => { setBusy(true); try { const po = await post(`/api/procurement/requisitions/${id}/convert-to-po`, { ...convert, quote_id: quotes.length ? convert.quote_id : null, supplier_id: quotes.length ? null : (convert.supplier_id || null), expected_delivery: convert.expected_delivery || null, payment_terms: convert.payment_terms || null, po_date: convert.po_date || null, po_date_reason: convert.po_date ? convert.po_date_reason : '' }); toast(`${po.number} created as draft${po.po_date ? ` · dated ${fmtDate(po.po_date)}` : ''}`, 'success'); nav(`/purchase-orders/${po.po_id}`); } catch (e) { toast(e.detail || 'Failed', 'error'); } finally { setBusy(false); } }}>Create PO</button></div>
      </Modal>
    </>
  );
}
