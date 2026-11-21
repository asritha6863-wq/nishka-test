import React from 'react';
import { Money, fmt2 } from './components/Money.jsx';

// pt.352 — `money()` renders the Dirham sign + amount (JSX); `moneyText()` is the plain "AED 1,234.00" for places that cannot carry the sign (placeholders).
export const money = (v, cur = 'AED') => React.createElement(Money, { v, cur });
export const moneyText = (v, cur = 'AED') => `${cur} ${fmt2(v)}`;
export const amount = fmt2;
export const num = (v, dp = 0) => Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: dp, maximumFractionDigits: Math.max(dp, 3) });
export const qty = (v) => Number(v || 0).toLocaleString('en-AE', { maximumFractionDigits: 3 });

export function fmtDate(s) {
  if (!s) return '—';
  const d = new Date(s.length === 10 ? `${s}T00:00:00` : s);
  if (isNaN(d)) return String(s);
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
}
export function fmtDateTime(s) {
  if (!s) return '—';
  const d = new Date(s);
  if (isNaN(d)) return String(s);
  return `${fmtDate(s)} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}
export const todayISO = () => new Date().toISOString().slice(0, 10);

export const STATUS = {
  draft: { label: 'Draft', cls: 'bg-ink/5 text-ink/60' },
  pending_line_manager: { label: 'Line Manager / HOD', cls: 'bg-sky-soft text-sky' },
  pending_store_head: { label: 'Store Head approval', cls: 'bg-sky-soft text-sky' },
  pending_cluster_head: { label: 'Cluster Head approval', cls: 'bg-sky-soft text-sky' },
  pending_tech_validation: { label: 'Technical validation', cls: 'bg-sky-soft text-sky' },
  pending_category_head: { label: 'Category Head', cls: 'bg-sky-soft text-sky' },
  pending_budget: { label: 'Budget Controller', cls: 'bg-amber-soft text-amber' },
  pending_operations: { label: 'Operations Head', cls: 'bg-brand-soft text-brand-deep' },
  pending_finance: { label: 'Finance approval', cls: 'bg-amber-soft text-amber' },
  pending_md: { label: 'Managing Director', cls: 'bg-brand-soft text-brand-deep' },
  pending_issue: { label: 'HO store to issue', cls: 'bg-brand-soft text-brand-deep' },
  pending_procurement: { label: 'Procurement review', cls: 'bg-sky-soft text-sky' },
  pending_coo: { label: 'COO approval', cls: 'bg-brand-soft text-brand-deep' },
  approved: { label: 'Approved · PO to raise', cls: 'bg-moss-soft text-moss' },
  po_created: { label: 'PO created', cls: 'bg-moss-soft text-moss' },
  goods_received: { label: 'Goods received', cls: 'bg-moss-soft text-moss' },
  invoice_submitted: { label: 'Invoice with Accounts', cls: 'bg-amber-soft text-amber' },
  bill_cleared: { label: 'Bill cleared', cls: 'bg-ink text-white' },
  closed: { label: 'Closed', cls: 'bg-ink text-white' },
  invoice_created: { label: 'Bill approved', cls: 'bg-moss-soft text-moss' },
  issued: { label: 'Issued', cls: 'bg-sky-soft text-sky' },
  billed: { label: 'Bill PO', cls: 'bg-amber-soft text-amber' },   // pt.563 — e-mailed to the supplier for acceptance
  partially_received: { label: 'Partly received', cls: 'bg-amber-soft text-amber' },
  received: { label: 'Received', cls: 'bg-moss-soft text-moss' },
  matched: { label: 'Matched', cls: 'bg-moss-soft text-moss' },
  mismatch: { label: 'Mismatch', cls: 'bg-rust-soft text-rust' },
  paid: { label: 'Paid', cls: 'bg-ink text-white' },
  posted: { label: 'Posted', cls: 'bg-moss-soft text-moss' },
  rejected: { label: 'Rejected', cls: 'bg-rust-soft text-rust' },
  cancelled: { label: 'Cancelled', cls: 'bg-ink/5 text-ink/60' },
};
export const statusOf = (s) => STATUS[s] || { label: String(s || '—').replace(/_/g, ' '), cls: 'bg-ink/5 text-ink/60' };

export const OPEN_STAGES = ['pending_line_manager', 'pending_store_head', 'pending_cluster_head', 'pending_tech_validation', 'pending_category_head', 'pending_budget', 'pending_operations', 'pending_finance', 'pending_md', 'pending_issue', 'pending_procurement', 'pending_coo'];
// pt.314 — the request keeps moving in the SAME ticket after approval
export const POST_APPROVAL = ['approved', 'po_created', 'goods_received', 'invoice_submitted', 'bill_cleared'];
export const IN_PROGRESS = [...POST_APPROVAL, 'invoice_created', 'issued'];
export const DOC_KIND = { po: 'PO copy', delivery_note: 'Delivery note / GRN', invoice: 'Supplier invoice', payment_proof: 'Payment proof' };
export const PRIORITY = { low: 'text-ink/50', normal: 'text-ink/70', high: 'text-amber', urgent: 'text-rust font-bold' };
// pt.283 — request types
export const TYPES = {
  purchase: { label: 'Purchase', short: 'Purchase', cls: 'bg-ink/5 text-ink/70', hint: 'Buy something new — Procurement sources it and raises a PO after approval.' },
  issue: { label: 'Issue from HO store', short: 'Issue from HO', cls: 'bg-sky-soft text-sky', hint: 'Already in the HO store (stationery, uniforms, packaging) — the HO team hands it over after approval.' },
  bill: { label: 'Bill / expense approval', short: 'Bill', cls: 'bg-amber-soft text-amber', hint: 'A bill already received (agency, courier, utility) — Finance approves it and it lands in Invoices for payment.' },
};
export const typeOf = (t) => TYPES[t] || TYPES.purchase;

export const ACTION_LABEL = {
  pr_created: 'Requisition created', pr_submitted: 'Requisition submitted', pr_edited: 'Requisition edited', pr_approved: 'Requisition approved',
  pr_rejected: 'Requisition rejected', pr_returned: 'Requisition returned', pr_cancelled: 'Requisition cancelled', pr_handed_back: 'Handed back to IT',
  quotation_added: 'Quotation recorded', quotation_selected: 'Quotation selected', po_created: 'PO created', po_issued: 'PO issued',
  po_cancelled: 'PO cancelled', po_closed: 'PO closed', grn_posted: 'Goods received', invoice_recorded: 'Invoice recorded',
  invoice_approved: 'Invoice approved', invoice_rejected: 'Invoice rejected', invoice_paid: 'Invoice paid', supplier_created: 'Supplier added',
  supplier_updated: 'Supplier updated', supplier_deactivated: 'Supplier deactivated', item_created: 'Item added', item_updated: 'Item updated',
  settings_updated: 'Settings changed', stock_in: 'Stock in', stock_out: 'Stock out', stock_adjust: 'Stock adjusted', stock_transfer: 'Stock transfer',
  pr_po_created: 'PO recorded on the request', pr_goods_received: 'Goods received', pr_invoice_submitted: 'Supplier invoice submitted', pr_bill_cleared: 'Bill cleared by Accounts',
};
export const actionLabel = (a) => ACTION_LABEL[a] || String(a || '').replace(/_/g, ' ');
