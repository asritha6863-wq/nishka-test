export const money = (v, cur = 'AED') => `${cur} ${Number(v || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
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
  pending_store_head: { label: 'Store Head approval', cls: 'bg-sky-soft text-sky' },
  pending_budget: { label: 'Budget Controller', cls: 'bg-amber-soft text-amber' },
  pending_operations: { label: 'Operations Head', cls: 'bg-brand-soft text-brand-deep' },
  pending_finance: { label: 'Finance approval', cls: 'bg-amber-soft text-amber' },
  pending_procurement: { label: 'Procurement review', cls: 'bg-sky-soft text-sky' },
  pending_coo: { label: 'COO approval', cls: 'bg-brand-soft text-brand-deep' },
  approved: { label: 'Approved', cls: 'bg-moss-soft text-moss' },
  po_created: { label: 'PO created', cls: 'bg-moss-soft text-moss' },
  rejected: { label: 'Rejected', cls: 'bg-rust-soft text-rust' },
  cancelled: { label: 'Cancelled', cls: 'bg-ink/5 text-ink/50 line-through' },
  closed: { label: 'Closed', cls: 'bg-ink text-white' },
  issued: { label: 'Issued', cls: 'bg-sky-soft text-sky' },
  partially_received: { label: 'Partly received', cls: 'bg-amber-soft text-amber' },
  received: { label: 'Received', cls: 'bg-moss-soft text-moss' },
  matched: { label: 'Matched', cls: 'bg-moss-soft text-moss' },
  mismatch: { label: 'Mismatch', cls: 'bg-rust-soft text-rust' },
  paid: { label: 'Paid', cls: 'bg-ink text-white' },
  posted: { label: 'Posted', cls: 'bg-moss-soft text-moss' },
};
export const statusOf = (s) => STATUS[s] || { label: String(s || '—').replace(/_/g, ' '), cls: 'bg-ink/5 text-ink/60' };

export const OPEN_STAGES = ['pending_store_head', 'pending_budget', 'pending_operations', 'pending_finance', 'pending_procurement', 'pending_coo'];
export const PRIORITY = { low: 'text-ink/50', normal: 'text-ink/70', high: 'text-amber', urgent: 'text-rust font-bold' };

export const ACTION_LABEL = {
  pr_created: 'Requisition created', pr_submitted: 'Requisition submitted', pr_edited: 'Requisition edited', pr_approved: 'Requisition approved',
  pr_rejected: 'Requisition rejected', pr_returned: 'Requisition returned', pr_cancelled: 'Requisition cancelled',
  quotation_added: 'Quotation recorded', quotation_selected: 'Quotation selected', po_created: 'PO created', po_issued: 'PO issued',
  po_cancelled: 'PO cancelled', po_closed: 'PO closed', grn_posted: 'Goods received', invoice_recorded: 'Invoice recorded',
  invoice_approved: 'Invoice approved', invoice_rejected: 'Invoice rejected', invoice_paid: 'Invoice paid', supplier_created: 'Supplier added',
  supplier_updated: 'Supplier updated', supplier_deactivated: 'Supplier deactivated', item_created: 'Item added', item_updated: 'Item updated',
  settings_updated: 'Settings changed', stock_in: 'Stock in', stock_out: 'Stock out', stock_adjust: 'Stock adjusted', stock_transfer: 'Stock transfer',
};
export const actionLabel = (a) => ACTION_LABEL[a] || String(a || '').replace(/_/g, ' ');
