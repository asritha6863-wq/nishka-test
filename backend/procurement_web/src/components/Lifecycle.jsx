import React, { useEffect, useRef, useState } from 'react';
import { Check, FileText, PackageCheck, Receipt, BadgeCheck, Paperclip, ExternalLink, Lock, Sparkles } from 'lucide-react';
import { uploadForm, openFile, get } from '../api';
import { useAuth } from '../auth';
import { Card, Modal, Field, Input, Textarea, Notice, useToast } from '../ui';
import { money, fmtDate, fmtDateTime, todayISO, DOC_KIND, qty as fmtQty } from '../format';
import { SupplierPicker } from './SupplierPicker';
import { SupplierModal, toForm } from './SupplierModal';
import { DateInput } from './DateInput';

const curMoney = (pr) => (v) => money(v, pr?.currency || 'AED');  // pt.544 — USD / INR requests: every amount in the request currency

/* pt.379 — three-way match banner for ERP-recorded POs (invoice vs recorded PO total, tolerance from settings) */
function MatchBanner({ pr }) {
  const inv = pr.supplier_invoice || {};
  const m = curMoney(pr);
  if (!inv.match || inv.match === 'unchecked') return null;
  if (inv.match === 'matched') return <div className="text-[12px] text-moss inline-flex items-center gap-1" data-testid="life-invoice-match" data-match="matched"><Check size={12} /> Invoice {m(inv.amount)} matches the PO {m(inv.po_total)} (within {inv.tolerance_pct}%)</div>;
  return (
    <Notice tone="warn" testId="life-invoice-match">
      <span data-match="mismatch"><b>Invoice differs from the PO by {inv.variance_pct > 0 ? '+' : ''}{inv.variance_pct}%</b> — invoice {m(inv.amount)} vs recorded PO {m(inv.po_total)} ({inv.variance_aed > 0 ? '+' : ''}{m(inv.variance_aed)}; tolerance {inv.tolerance_pct}%). Check quantities / prices with the supplier before clearing the bill.</span>
    </Notice>
  );
}

/* pt.378 — quick quote capture: unit prices for a supplier who never quoted; pre-filled from the estimates, or spread from the PO total */
function QuickQuote({ pr, form, setForm, vatPct }) {
  const prices = form.quote_prices || {};
  const m = curMoney(pr);
  const setPrice = (id, v) => setForm((f) => ({ ...f, quote_prices: { ...(f.quote_prices || {}), [id]: v } }));
  const spread = () => {
    const incl = Number(form.total) || 0;
    if (!incl) return;
    const ex = incl / (1 + (Number(vatPct) || 0) / 100);
    const est = pr.lines.reduce((s, l) => s + Number(l.est_total || 0), 0);
    const units = pr.lines.reduce((s, l) => s + Number(l.qty || 0), 0);
    const next = {};
    pr.lines.forEach((l) => { const share = est > 0 ? ex * Number(l.est_total || 0) / est : units > 0 ? ex * Number(l.qty || 0) / units : 0; next[l.line_id] = Number(l.qty) > 0 ? (share / Number(l.qty)).toFixed(2) : ''; });
    setForm((f) => ({ ...f, quote_prices: next }));
  };
  const ex = pr.lines.reduce((s, l) => s + (Number(prices[l.line_id]) || 0) * Number(l.qty || 0), 0);
  return (
    <div className="rounded-xl border border-ink/10 bg-paper-2/40 p-3 mt-1" data-testid="life-po-quote">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <Sparkles size={13} className="text-brand" /><b>Quotation from {form.supplier_name || 'this supplier'}</b>
        <span className="text-ink/50">unit prices ex-VAT · fill at least one line</span>
        <span className="flex-1" />
        <button type="button" className="btn-ghost btn-sm" disabled={!Number(form.total)} title="Split the PO total (incl. VAT) across the lines in proportion to the estimates, else by quantity" onClick={spread} data-testid="life-po-quote-spread">Spread PO total across lines</button>
      </div>
      <div className="mt-2 max-h-56 overflow-auto space-y-1.5">{pr.lines.map((l) => (
        <div key={l.line_id} className="grid grid-cols-[1fr_80px_120px] gap-2 items-center text-[12.5px]"><span className="font-semibold truncate" title={l.description}>{l.description}</span><span className="num text-ink/50 text-right">{fmtQty(l.qty)} {l.unit}</span>
          <Input type="number" step="any" min="0" value={prices[l.line_id] ?? ''} placeholder="unit price" onChange={(e) => setPrice(l.line_id, e.target.value)} data-testid={`life-po-quote-price-${l.line_id}`} /></div>))}</div>
      <div className="mt-2 text-[12px] text-ink/55 num" data-testid="life-po-quote-total">Quote ex-VAT {m(ex)} · incl. {vatPct || 0}% VAT {m(ex * (1 + (Number(vatPct) || 0) / 100))}</div>
    </div>
  );
}

/* pt.377 — where the Record-PO supplier / total come from: the selected quote, else the only quote, else the lowest of several, else estimates */
function poPrefill(pr, vatPct = 0) {
  const quotes = pr.quotations || [];
  const sel = quotes.find((x) => x.is_selected);
  const q = sel || quotes[0];
  if (!q) {
    const est = Number((pr.currency && pr.currency !== 'AED' ? pr.est_total_fc : pr.est_total) || 0);   // pt.580 — already incl. VAT
    return { supplier_name: pr.selected_supplier_name || '', total: est ? est.toFixed(2) : '', source: est ? 'estimate' : null, vatPct };
  }
  const source = sel ? 'selected' : quotes.length === 1 ? 'only' : 'lowest';
  return { supplier_name: q.supplier_name, supplier_id: q.supplier_id, quote_id: q.quote_id, total: q.total || (pr.currency && pr.currency !== 'AED' ? pr.est_total_fc : pr.est_total) || '', source, quote: q, count: quotes.length, cur: pr.currency || 'AED' };
}
const PREFILL_HINT = {
  selected: (p) => <>From the selected quotation — <b>{p.quote.supplier_name}</b> · {money(p.quote.total, p.cur)}</>,
  only: (p) => <>From the only quotation on file (not yet marked Selected) — <b>{p.quote.supplier_name}</b> · {money(p.quote.total, p.cur)}. Recording the PO marks it as the winning quote.</>,
  lowest: (p) => <>⚠ {p.count} quotations, none selected — pre-filled from the <b>lowest</b> ({p.quote.supplier_name} · {money(p.quote.total, p.cur)}). Pick another from the list if the PO went elsewhere.</>,
  estimate: (p) => <>From the requisition's estimates{p.vatPct ? ` incl. ${p.vatPct}% VAT` : ''} — no quotation on file.</>,
};

/* pt.314 — post-approval lifecycle inside the SAME request:
   Approved → PO created → Goods received → Invoice submitted → Bill cleared (closed). */
const STEPS = [
  { key: 'approved', label: 'Approved', icon: Check },
  { key: 'po_created', label: 'PO created', icon: FileText, action: 'external_po', btn: 'Record an outside PO', kind: 'po', path: 'external-po', who: 'Procurement / Category Head' },
  { key: 'goods_received', label: 'Goods received', icon: PackageCheck, action: 'goods_received', btn: 'Goods received', kind: 'delivery_note', path: 'goods-received', who: 'Requester / Store Head / Procurement' },
  { key: 'invoice_submitted', label: 'Supplier invoice', icon: Receipt, action: 'invoice_submitted', btn: 'Submit invoice', kind: 'invoice', path: 'invoice-submitted', who: 'Requester / Procurement / Finance' },
  { key: 'bill_cleared', label: 'Bill cleared', icon: BadgeCheck, action: 'bill_cleared', btn: 'Clear bill', kind: 'payment_proof', path: 'bill-cleared', who: 'Accounts / Finance' },
];
const TITLES = { external_po: 'Record a PO made outside Nishka One', goods_received: 'Confirm goods / service received', invoice_submitted: 'Submit the supplier invoice to Accounts', bill_cleared: 'Clear the bill (payment made)' };

function doneInfo(pr, key) {
  const w = (o) => (o?.by?.name ? `${o.by.name} · ${fmtDateTime(o.at)}` : '');
  const m = curMoney(pr);
  if (key === 'approved') return pr.approved_at ? { line: pr.approved_by?.name ? `${pr.approved_by.name} · ${fmtDateTime(pr.approved_at)}` : fmtDateTime(pr.approved_at) } : null;
  if (key === 'po_created') {
    if (pr.external_po) return { head: <>{pr.external_po.po_number}{pr.external_po.supplier_name ? ` · ${pr.external_po.supplier_name}` : ''}{pr.external_po.total ? <> · {m(pr.external_po.total)}</> : null}{pr.external_po.expected_delivery ? ` · expected ${fmtDate(pr.external_po.expected_delivery)}` : ''}</>, line: w(pr.external_po) };
    if (pr.po_id) return { head: <>{pr.po_number} (internal PO){pr.po?.total ? <> · {m(pr.po.total)}</> : null}</>, line: pr.po?.created_by?.name ? `${pr.po.created_by.name} · ${fmtDateTime(pr.po.created_at)}` : '' };
    return null;
  }
  if (key === 'goods_received') return pr.goods_received ? { head: pr.goods_received.grn ? `${pr.goods_received.grn}` : `Received${pr.goods_received.received_on ? ` on ${fmtDate(pr.goods_received.received_on)}` : ''}`, line: w(pr.goods_received), note: pr.goods_received.note } : null;
  if (key === 'invoice_submitted') return pr.supplier_invoice ? { head: <>{pr.supplier_invoice.no}{pr.supplier_invoice.amount ? <> · {m(pr.supplier_invoice.amount)}</> : null}{pr.supplier_invoice.invoice_date ? ` · dated ${fmtDate(pr.supplier_invoice.invoice_date)}` : ''}</>, line: w(pr.supplier_invoice), note: pr.supplier_invoice.note } : null;
  if (key === 'bill_cleared') return pr.bill_cleared ? { head: <>{pr.bill_cleared.payment_ref}{pr.bill_cleared.amount ? <> · {m(pr.bill_cleared.amount)}</> : null}{pr.bill_cleared.paid_on ? ` · paid ${fmtDate(pr.bill_cleared.paid_on)}` : ''}</>, line: w(pr.bill_cleared), note: pr.bill_cleared.note } : null;
  return null;
}

function Docs({ pr, kind }) {
  const docs = (pr.attachments || []).filter((a) => a.kind === kind);
  if (!docs.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5 mt-1.5">{docs.map((a) => (
      <button key={a.file_id} className="pill bg-white border border-ink/10 text-ink/75 !py-1 inline-flex items-center gap-1 hover:border-brand hover:text-brand-deep" onClick={() => openFile(a.file_id)} data-testid={`pr-doc-${kind}-${a.file_id}`} title={DOC_KIND[kind]}>
        <Paperclip size={11} /><span className="max-w-[200px] truncate">{a.name}</span><ExternalLink size={10} className="opacity-50" />
      </button>))}</div>
  );
}

/* pt.552 — a number in Nishka One's own PO format (PO-2026-0162) or the request number → they meant 'Create PO' */
const looksInternal = (no, pr) => /^PO-(IMP-)?\d{4}-\d{3,}$/.test(String(no || '').trim()) || String(no || '').trim() === String(pr.number || '').toUpperCase();

export function Lifecycle({ pr, onDone, onOpenPo, canCreatePo, onCreatePo }) {
  const toast = useToast();
  const { me } = useAuth();
  const vatPct = pr.vat_applies === false ? 0 : (me?.settings?.vat_pct ?? 5);
  const cur = pr.currency || 'AED';
  const [action, setAction] = useState(null);
  const [form, setForm] = useState({});
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [suppliers, setSuppliers] = useState([]);
  const [prefill, setPrefill] = useState(null);
  const [editSup, setEditSup] = useState(null);
  const loadSuppliers = () => get('/api/procurement/suppliers').then((d) => setSuppliers(d.suppliers || [])).catch(() => {});
  const fileRef = useRef(null);
  const can = pr.post_approval || {};
  const closed = pr.status === 'closed';
  const hasStep = canCreatePo || STEPS.some((s) => s.action && can[s.action]);
  const svc = pr.supply_kind === 'service';   // pt.590 — a service is 'received / done', not goods
  const lbl = (s) => (svc && s.key === 'goods_received' ? 'Service received' : s.label);
  const btnOf = (s) => (svc && s.key === 'goods_received' ? 'Service received / done' : s.btn);
  useEffect(() => { if (action === 'external_po' && !suppliers.length) loadSuppliers(); }, [action]);
  const start = (a) => {
    const p = a === 'external_po' ? poPrefill(pr, vatPct) : null;
    setPrefill(p);
    const defaults = { external_po: { po_number: '', supplier_name: p?.supplier_name || '', supplier_id: p?.supplier_id || '', quote_id: p?.quote_id || '', total: p?.total || '', expected_delivery: '', note: '' },
      goods_received: { received_on: todayISO(), note: '' }, invoice_submitted: { invoice_no: '', amount: pr.external_po?.total || pr.po?.total || pr.est_total || '', invoice_date: todayISO(), note: '' },
      bill_cleared: { payment_ref: '', amount: pr.supplier_invoice?.amount || '', paid_on: todayISO(), note: '' } }[a];
    setForm(defaults); setFile(null); setAction(a);
  };
  const required = { external_po: 'po_number', goods_received: null, invoice_submitted: 'invoice_no', bill_cleared: 'payment_ref' }[action];
  // pt.378 — the chosen supplier has no quotation on this request → offer to capture one while recording the PO
  const quotedNames = new Set((pr.quotations || []).map((x) => (x.supplier_name || '').toLowerCase()));
  const unquoted = action === 'external_po' && !!(form.supplier_name || '').trim() && !form.quote_id && !quotedNames.has(form.supplier_name.trim().toLowerCase());
  const quoteLines = unquoted && form.add_quote ? pr.lines.filter((l) => form.quote_prices?.[l.line_id] !== '' && form.quote_prices?.[l.line_id] != null).map((l) => ({ line_id: l.line_id, unit_price: Number(form.quote_prices[l.line_id]) })) : [];
  const submit = async () => {
    const step = STEPS.find((s) => s.action === action);
    if (unquoted && form.add_quote && !quoteLines.length) { toast('Enter at least one unit price for the quotation, or untick "Also record its quotation"', 'error'); return; }
    const { quote_prices, add_quote, ...fields } = form;
    if (quoteLines.length) fields.new_quote = JSON.stringify({ supplier_id: form.supplier_id || '', supplier_name: form.supplier_name, quote_ref: form.po_number, lines: quoteLines });
    setBusy(true);
    try { await uploadForm(`/api/procurement/requisitions/${pr.pr_id}/${step.path}`, fields, file); toast(`${step.label} · ${pr.number}${quoteLines.length ? ' · quotation captured' : ''}`, 'success'); await onDone?.(); setAction(null); }
    catch (e) { toast(e.detail || 'Could not save', 'error'); } finally { setBusy(false); }
  };
  return (
    <Card title="After approval · PO → goods → invoice → payment" className="rise rise-1" testId="pr-lifecycle" right={closed ? <span className="pill bg-ink text-white" data-testid="pr-lifecycle-closed"><Lock size={11} /> Closed {fmtDate(pr.closed_at)}</span> : null}>
      <ol className="space-y-3">{STEPS.map((s, i) => {
        const info = doneInfo(pr, s.key);
        const createHere = s.key === 'po_created' && !!canCreatePo && !info;   // pt.552 — 'Create PO' first, the outside-PO record second
        const actionable = !!can[s.action] || createHere;
        const state = info ? 'done' : actionable ? 'current' : 'todo';
        const Icon = s.icon;
        return (
          <li key={s.key} className="flex gap-3" data-testid={`pr-life-${s.key}`} data-state={state}>
            <div className="flex flex-col items-center"><span className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 ${state === 'done' ? 'bg-moss text-white' : state === 'current' ? 'bg-brand text-white' : 'bg-ink/5 text-ink/35'}`}><Icon size={14} /></span>{i < STEPS.length - 1 && <span className={`w-px flex-1 my-1 ${state === 'done' ? 'bg-moss/40' : 'bg-ink/10'}`} />}</div>
            <div className="flex-1 min-w-0 pb-1">
              <div className="flex flex-wrap items-center gap-2">
                <b className={`text-[13px] ${state === 'todo' ? 'text-ink/45' : ''}`}>{lbl(s)}</b>
                {state === 'current' && <span className="pill bg-brand-soft text-brand-deep">your step</span>}
                {state === 'todo' && !info && s.who && <span className="text-[11px] text-ink/40">{s.who}</span>}
                {createHere && <span className="ml-auto inline-flex items-center gap-3">
                  {can[s.action] && <button className="text-[11.5px] text-ink/50 underline underline-offset-2 hover:text-ink" onClick={() => start(s.action)} data-testid="pr-life-btn-external_po">Record an outside PO</button>}
                  <button className="btn-sm btn-primary" onClick={onCreatePo} data-testid="pr-life-btn-create-po"><Icon size={13} /> Create PO</button>
                </span>}
                {!createHere && can[s.action] && <button className={`btn-sm ml-auto ${s.action === 'bill_cleared' ? 'btn-dark' : 'btn-primary'}`} onClick={() => start(s.action)} data-testid={`pr-life-btn-${s.action}`}><Icon size={13} /> {btnOf(s)}</button>}
                {s.key === 'po_created' && info && pr.po_id && <button className="btn-ghost btn-sm ml-auto" onClick={() => onOpenPo?.(pr.po_id)} data-testid="pr-life-open-po">Open {pr.po_number}</button>}
              </div>
              {info?.head && <div className="text-[13px] num mt-0.5" data-testid={`pr-life-head-${s.key}`}>{info.head}</div>}
              {info?.line && <div className="text-[11.5px] text-ink/50">{info.line}</div>}
              {info?.note && <div className="text-[12px] text-ink/65 mt-0.5">“{info.note}”</div>}
              {s.key === 'invoice_submitted' && info && <div className="mt-1"><MatchBanner pr={pr} /></div>}
              {s.kind && <Docs pr={pr} kind={s.kind} />}
            </div>
          </li>);
      })}</ol>
      {!closed && !hasStep && <div className="mt-3 text-[12px] text-ink/45" data-testid="pr-life-waiting">Waiting for the next person in the chain — you will see a button here when it is your step.</div>}

      <Modal open={!!action} onClose={() => { if (!editSup) setAction(null); }} width="max-w-lg" title={(svc && action === 'goods_received' ? 'Confirm the service was received / done' : TITLES[action]) || ''} testId="pr-life-modal">
        {action && <div className="space-y-3">
          {action === 'external_po' && <>
            <Notice tone="info" testId="life-po-outside-note">Only for a PO <b>already made outside Nishka One</b> (accounting / ERP / paper) — record its number and attach the copy. Nishka One makes no PDF, seal or signatures for it.{canCreatePo && <> To make the PO here, <span className="whitespace-nowrap"><button type="button" className="underline font-semibold" onClick={() => { setAction(null); onCreatePo?.(); }} data-testid="life-po-use-create">use Create PO</button>.</span></>}</Notice>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Outside PO number (required)"><Input value={form.po_number} onChange={(e) => setForm({ ...form, po_number: e.target.value.toUpperCase() })} data-testid="life-po-number" autoFocus placeholder="e.g. PO-ERP-10234" /></Field>
              <Field label="Supplier">
                <SupplierPicker value={form.supplier_name} suppliers={suppliers} quoted={pr.quotations || []} testId="life-po-supplier"
                  onChange={(v) => setForm((f) => ({ ...f, supplier_name: v }))}
                  onEdit={(s) => setEditSup(toForm(s))}
                  onPick={(x) => setForm((f) => x?.quote ? { ...f, supplier_name: x.quote.supplier_name, supplier_id: x.quote.supplier_id || '', quote_id: x.quote.quote_id, total: x.quote.total || f.total } : x?.supplier ? { ...f, supplier_id: x.supplier.supplier_id, quote_id: '' } : { ...f, supplier_id: '', quote_id: '' })} />
              </Field>
              <Field label={`PO total (${cur}${vatPct ? ', incl. VAT' : ''})`}><Input type="number" step="any" min="0" value={form.total} onChange={(e) => setForm({ ...form, total: e.target.value })} data-testid="life-po-total" /></Field>
              <Field label="Expected delivery"><DateInput value={form.expected_delivery} onChange={(e) => setForm({ ...form, expected_delivery: e.target.value })} data-testid="life-po-delivery" /></Field>
            </div>
            {looksInternal(form.po_number, pr) && <Notice tone="warn" testId="life-po-internal-warn"><b>{form.po_number}</b> looks like a Nishka One number. Recording it here makes <b>no PO document</b> — no PDF, no seal, no signatures.{canCreatePo ? <> <button type="button" className="underline font-semibold" onClick={() => { setAction(null); onCreatePo?.(); }} data-testid="life-po-warn-create">Use Create PO instead</button>.</> : ' Ask Procurement to use Create PO instead.'}</Notice>}
            {prefill?.source && <div className={`text-[12px] ${prefill.source === 'lowest' ? 'text-amber' : 'text-ink/55'}`} data-testid="life-po-prefill-hint" data-source={prefill.source}>{PREFILL_HINT[prefill.source](prefill)}</div>}
            {unquoted && (
              <label className="flex items-start gap-2 text-[12.5px] mt-1" data-testid="life-po-add-quote-label">
                <input type="checkbox" className="mt-0.5" checked={!!form.add_quote} onChange={(e) => setForm((f) => ({ ...f, add_quote: e.target.checked, quote_prices: f.quote_prices || Object.fromEntries(pr.lines.filter((l) => Number(l.est_unit_price) > 0).map((l) => [l.line_id, String(l.est_unit_price)])) }))} data-testid="life-po-add-quote" />
                <span><b>{form.supplier_name}</b> has not quoted on this request — <b>also record its quotation</b> so the comparison and audit trail are complete{form.supplier_id ? '' : ' (the supplier is added to the master too)'}.</span>
              </label>
            )}
            {unquoted && form.add_quote && <QuickQuote pr={pr} form={form} setForm={setForm} vatPct={vatPct} />}
          </>}
          {action === 'goods_received' && <>
            <Notice tone="info">Confirms the goods / service arrived at <b>{pr.branch}</b>. Attach the delivery note or GRN if you have it — Accounts uses it for the three-way check.</Notice>
            <Field label="Received on"><DateInput value={form.received_on} onChange={(e) => setForm({ ...form, received_on: e.target.value })} data-testid="life-grn-date" /></Field>
          </>}
          {action === 'invoice_submitted' && <>
            <Notice tone="info">Hands the supplier's invoice to Accounts. They match it against the request, the PO and the delivery before paying.</Notice>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Supplier invoice no. (required)"><Input value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} data-testid="life-inv-no" autoFocus /></Field>
              <Field label={`Invoice amount (${cur}${vatPct ? ', incl. VAT' : ''})`}><Input type="number" step="any" min="0" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} data-testid="life-inv-amount" /></Field>
              <Field label="Invoice date"><DateInput value={form.invoice_date} onChange={(e) => setForm({ ...form, invoice_date: e.target.value })} data-testid="life-inv-date" /></Field>
            </div>
          </>}
          {action === 'bill_cleared' && <>
            <Notice tone="warn">Payment made — enter the voucher / transfer reference and attach the proof. The request closes.</Notice>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Payment reference (required)"><Input value={form.payment_ref} onChange={(e) => setForm({ ...form, payment_ref: e.target.value })} data-testid="life-pay-ref" autoFocus placeholder="voucher / transfer no." /></Field>
              <Field label={`Amount paid (${cur})`}><Input type="number" step="any" min="0" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} data-testid="life-pay-amount" /></Field>
              <Field label="Paid on"><DateInput value={form.paid_on} onChange={(e) => setForm({ ...form, paid_on: e.target.value })} data-testid="life-pay-date" /></Field>
            </div>
          </>}
          <Field label="Note (optional)"><Textarea value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} data-testid="life-note" /></Field>
          <div>
            <div className="label">{svc && action === 'goods_received' ? 'Proof — policy copy, completion note…' : DOC_KIND[STEPS.find((s) => s.action === action)?.kind]} (optional)</div>
            <input ref={fileRef} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.xlsx,.xls,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} data-testid="life-file-input" />
            <div className="flex items-center gap-2"><button className="btn-ghost btn-sm" onClick={() => fileRef.current?.click()} data-testid="life-file-btn"><Paperclip size={13} /> {file ? 'Change file' : 'Attach file'}</button>{file && <span className="text-[12px] text-ink/70 truncate" data-testid="life-file-name">{file.name}</span>}</div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setAction(null)}>Back</button>
            <button className={action === 'bill_cleared' ? 'btn-dark' : action === 'external_po' && looksInternal(form.po_number, pr) ? 'btn-ghost' : 'btn-primary'} disabled={busy || (required && !String(form[required] || '').trim())} onClick={submit} data-testid="life-confirm">{busy ? 'Saving…' : btnOf(STEPS.find((s) => s.action === action) || {})}</button>
          </div>
        </div>}
      </Modal>
      <SupplierModal edit={editSup} setEdit={setEditSup} onSaved={async (saved) => { toast(`${saved?.name || 'Supplier'} updated`, 'success'); await loadSuppliers(); if (saved?.name) setForm((f) => ({ ...f, supplier_name: saved.name, supplier_id: saved.supplier_id })); }} />
    </Card>
  );
}
