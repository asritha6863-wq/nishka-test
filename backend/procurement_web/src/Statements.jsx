import React, { useState } from 'react';
import { ChevronLeft, ChevronRight, FileDown, Files } from 'lucide-react';
import { get, openPdf } from './api';
import { useAuth } from './auth';
import { Card, Spinner, Table, Empty, useAsync, Notice } from './ui';
import { money } from './format';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthLabel = (m) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const shift = (m, d) => { const dt = new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1 + d, 1); return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`; };
const thisMonth = () => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`; };

/* pt.286 — Supplier statements: a month's approved (+ paid) invoices per supplier → PDF, or all suppliers in one payment-run PDF */
export function Statements() {
  const [month, setMonth] = useState(thisMonth());
  const [unpaidOnly, setUnpaidOnly] = useState(false);
  const { data, loading } = useAsync(() => get(`/api/procurement/statements?month=${month}`), [month]);
  const canPdf = useAuth()?.me?.can_po_docs !== false;   // pt.576 — Procurement team only
  const d = data || { suppliers: [] };
  const q = `month=${month}${unpaidOnly ? '&unpaid_only=true' : ''}`;
  return (
    <Card title="Supplier statements" className="rise" testId="statements" right={
      <div className="flex items-center gap-2">
        <label className="flex items-center gap-1.5 text-[12px] font-semibold text-ink/60 mr-2"><input type="checkbox" checked={unpaidOnly} onChange={(e) => setUnpaidOnly(e.target.checked)} data-testid="stmt-unpaid-only" /> Unpaid only in PDFs</label>
        <button className="btn-ghost btn-sm !px-2" onClick={() => setMonth(shift(month, -1))} aria-label="Previous month" data-testid="stmt-prev"><ChevronLeft size={14} /></button>
        <span className="text-[12.5px] font-extrabold num min-w-[80px] text-center" data-testid="stmt-month">{monthLabel(month)}</span>
        <button className="btn-ghost btn-sm !px-2" onClick={() => setMonth(shift(month, 1))} disabled={month >= thisMonth()} aria-label="Next month" data-testid="stmt-next"><ChevronRight size={14} /></button>
        {canPdf && <button className="btn-dark btn-sm" disabled={!d.suppliers.length} onClick={() => openPdf(`/api/procurement/statements/pdf?${q}&all=true`)} data-testid="stmt-download-all"><Files size={14} /> Download all</button>}
      </div>}>
      <p className="text-[12.5px] text-ink/60 mb-3">Invoices <b>approved by Finance in {monthLabel(month)}</b> (PO invoices and bill-approval requests), grouped by supplier. Paid ones are marked with the payment date and reference — tick <i>Unpaid only</i> for a pure payment run.</p>
      {loading ? <Spinner /> : (
        <>
          <div className="flex flex-wrap gap-x-6 gap-y-1 mb-3 text-[12.5px]">
            <span><span className="text-ink/50">Suppliers</span> <b className="num" data-testid="stmt-suppliers">{d.suppliers.length}</b></span>
            <span><span className="text-ink/50">Invoices</span> <b className="num" data-testid="stmt-count">{d.count || 0}</b></span>
            <span><span className="text-ink/50">Total</span> <b className="num" data-testid="stmt-total">{money(d.total)}</b></span>
            <span><span className="text-ink/50">To pay</span> <b className={`num ${d.unpaid_total ? 'text-rust' : ''}`} data-testid="stmt-unpaid">{money(d.unpaid_total)}</b></span>
            <span><span className="text-ink/50">Paid</span> <b className="num text-moss" data-testid="stmt-paid">{money(d.paid_total)}</b></span>
          </div>
          <Table testId="stmt-table" rows={d.suppliers} rowKey={(s) => s.supplier_key} empty={<Empty title={`No approved invoices in ${monthLabel(month)}`} hint="Approve supplier invoices or bill requests and they appear here." />} cols={[
            { h: 'Supplier', render: (s) => <><div className="font-bold">{s.supplier_name}</div>{!s.supplier_id && <div className="text-[11px] text-ink/45">not a registered supplier</div>}</> },
            { h: 'Stores', render: (s) => s.branches.join(', ') || '—' },
            { h: 'Invoices', right: true, render: (s) => <span className="num">{s.count} <span className="text-ink/45 text-[11px]">({s.paid_count} paid)</span></span> },
            { h: 'Total', right: true, render: (s) => <b className="num">{money(s.total)}</b> },
            { h: 'To pay', right: true, render: (s) => <span className={`num font-bold ${s.unpaid_total ? 'text-rust' : 'text-moss'}`} data-testid={`stmt-unpaid-${s.supplier_key}`}>{money(s.unpaid_total)}</span> },
            { h: '', right: true, render: (s) => (canPdf ? <button className="btn-ghost btn-sm" onClick={(e) => { e.stopPropagation(); openPdf(`/api/procurement/statements/pdf?${q}&supplier=${encodeURIComponent(s.supplier_key)}`); }} data-testid={`stmt-pdf-${s.supplier_key}`}><FileDown size={14} /> PDF</button> : null) },
          ]} />
          {d.basis && <div className="text-[11px] text-ink/40 mt-3">{d.basis}</div>}
        </>
      )}
      {!loading && !d.suppliers.length && d.count === 0 && <Notice tone="info" testId="stmt-empty-hint">Tip: bill-approval requests land here as approved invoices the moment Finance gives the final approval.</Notice>}
    </Card>
  );
}
