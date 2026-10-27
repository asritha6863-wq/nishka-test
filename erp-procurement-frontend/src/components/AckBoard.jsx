import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BellRing, ArrowUpRight, MessageCircle, Mail, AlertTriangle, CheckCircle2, HelpCircle } from 'lucide-react';
import { get, post } from '../api';
import { Card, Spinner, Empty, useToast, useAsync } from '../ui';
import { fmtDate, money } from '../format';

/* pt.436 — Awaiting supplier confirmation: e-mailed POs the supplier has not confirmed, how long since the last chase, reminders sent
   (automatic vs manual · WhatsApp + e-mail), next automatic chase, whether the buyer has been told — plus the suppliers who replied in the last 14 days. */
export function useAckBoard() { return useAsync(() => get('/api/procurement/ack-chase/awaiting'), []); }

const MODE = { once: '1 automatic reminder, then the buyer is told', three: 'up to 3 automatic reminders, then the buyer is told', forever: 'reminders continue until confirmed (buyer told after the 3rd)' };
const remsText = (a) => { const manual = (a.reminders || 0) - (a.auto_reminders || 0); return `${a.auto_reminders || 0}${a.max ? ` / ${a.max}` : ''} auto${manual > 0 ? ` · ${manual} manual` : ''}`; };

function Contact({ a }) {
  return (
    <span className="text-[11px] text-ink/45 inline-flex items-center gap-2">
      {a.to && <span className="inline-flex items-center gap-1"><Mail size={11} /> {a.to}</span>}
      {a.phone && <span className="inline-flex items-center gap-1"><MessageCircle size={11} /> +{a.phone}</span>}
      {!a.to && !a.phone && 'no contact on record'}
    </span>
  );
}

export function AckBoard({ compact = false, title = 'Awaiting supplier confirmation', testId = 'ack-board' }) {
  const nav = useNavigate();
  const toast = useToast();
  const { data, loading, error, reload } = useAckBoard();
  const [busy, setBusy] = useState(false);
  if (error) return null;
  if (loading || !data) return compact ? null : <Spinner />;
  const rows = compact ? data.awaiting.slice(0, 5) : data.awaiting;
  if (compact && !rows.length) return null;
  const remind = async (po) => {
    setBusy(true);
    try { const r = await post(`/api/procurement/purchase-orders/${po.po_id}/ack/remind`, {}); toast(r.message, 'success'); await reload(); }
    catch (e) { toast(e.detail || 'Could not remind the supplier', 'error'); } finally { setBusy(false); }
  };
  const chan = [data.whatsapp ? 'WhatsApp' : null, data.email ? 'e-mail' : null].filter(Boolean).join(' + ') || 'no channel enabled';
  const right = compact ? <button className="text-[12px] font-bold text-brand flex items-center gap-1" onClick={() => nav('/purchase-orders?tab=confirmation')} data-testid={`${testId}-all`}>All <ArrowUpRight size={14} /></button> : null;
  return (
    <Card title={`${title} · ${data.count}`} pad={!compact} className="rise" testId={testId} right={right}>
      {compact ? (
        <ul className="divide-y divide-ink/[0.06]" data-testid={`${testId}-list`}>{rows.map((r) => (
          <li key={r.po_id} className="py-2 flex items-center gap-3 cursor-pointer" onClick={() => nav(`/purchase-orders/${r.po_id}`)} data-testid={`${testId}-row-${r.number}`}>
            <div className="flex-1 min-w-0">
              <div className="text-[13px] truncate"><span className="num font-bold">{r.number}</span> · {r.supplier}</div>
              <div className="text-[11px] text-ink/50 truncate">{r.branch} · {money(r.total)} · {remsText(r.ack)}{r.ack.escalated ? ' · buyer told' : ''}</div>
            </div>
            <span className={`text-[12px] font-bold whitespace-nowrap ${r.ack.waiting_days >= data.after_working_days ? 'text-amber' : 'text-ink/60'}`} data-testid={`${testId}-wait-${r.number}`}>{r.ack.waiting_days} wd</span>
            {r.can_remind && <button className="btn-ghost btn-sm text-amber whitespace-nowrap" disabled={busy} onClick={(e) => { e.stopPropagation(); remind(r); }} data-testid={`${testId}-remind-${r.number}`}><BellRing size={13} /> Remind</button>}
          </li>))}</ul>
      ) : (
        <>
          <div className="px-4 pt-3 text-[12px] text-ink/60" data-testid={`${testId}-rule`}>
            Chased by <b>{chan}</b> after {data.after_working_days} working days (Mon–Sat) without a reply · {MODE[data.mode] || MODE.three}. “Waiting” counts working days since the PO e-mail or the last reminder.
            {data.overdue ? <span className="text-amber font-bold"> {data.overdue} overdue</span> : null}{data.escalated ? <span className="text-rust font-bold"> · {data.escalated} buyer told</span> : null}
          </div>
          {!rows.length ? <Empty title="Every e-mailed purchase order is confirmed" hint="When a PO goes to a supplier it appears here until they confirm it." /> : (
            <table className="w-full text-[13px] mt-2" data-testid={`${testId}-table`}>
              <thead><tr className="text-[11px] uppercase tracking-wide text-ink/45"><th className="th text-left">PO</th><th className="th text-left">Supplier</th><th className="th text-left">Waiting</th><th className="th text-left">Reminders</th><th className="th text-left">Next auto</th><th className="th text-right">Value</th><th className="th" /></tr></thead>
              <tbody>{rows.map((r) => {
                const a = r.ack;
                return (
                  <tr key={r.po_id} className="border-t border-line/60 hover:bg-paper/60 cursor-pointer" onClick={() => nav(`/purchase-orders/${r.po_id}`)} data-testid={`${testId}-row-${r.number}`}>
                    <td className="td"><div className="num font-bold">{r.number}</div><div className="text-[11px] text-ink/45">{r.branch}{r.expected_delivery ? ` · due ${fmtDate(r.expected_delivery)}` : ''}</div></td>
                    <td className="td"><div className="font-semibold">{r.supplier}</div><Contact a={a} /></td>
                    <td className="td"><span className={`font-bold ${a.waiting_days >= data.after_working_days ? 'text-amber' : ''}`} data-testid={`${testId}-wait-${r.number}`}>{a.waiting_days} wd</span><div className="text-[11px] text-ink/45">{a.reminders ? `since reminder ${fmtDate(a.last_sent_at)}` : `since PO e-mail ${fmtDate(a.requested_at)}`}</div></td>
                    <td className="td"><span data-testid={`${testId}-rems-${r.number}`}>{remsText(a)}</span>{a.escalated && <div className="text-[11px] text-rust font-bold inline-flex items-center gap-1" data-testid={`${testId}-esc-${r.number}`}><AlertTriangle size={11} /> buyer told {fmtDate(a.escalated.at)}</div>}</td>
                    <td className="td text-[12px]">{a.exhausted ? <span className="text-ink/50">automatic reminders done</span> : a.next_due_at ? fmtDate(a.next_due_at) : '—'}</td>
                    <td className="td text-right"><b>{money(r.total)}</b></td>
                    <td className="td text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      {r.can_remind && <button className="btn-ghost btn-sm text-amber" disabled={busy} onClick={() => remind(r)} data-testid={`${testId}-remind-${r.number}`}><BellRing size={13} /> Remind now</button>}
                      <button className="btn-ghost btn-sm" onClick={() => nav(`/purchase-orders/${r.po_id}`)} data-testid={`${testId}-open-${r.number}`}><ArrowUpRight size={13} /></button>
                    </td>
                  </tr>);
              })}</tbody>
            </table>
          )}
          {data.responded?.length > 0 && (
            <div className="border-t border-line/60 px-4 py-3" data-testid={`${testId}-responded`}>
              <div className="text-[11px] uppercase tracking-wide text-ink/45 mb-1.5">Replied in the last 14 days</div>
              <ul className="space-y-1 text-[12.5px]">{data.responded.slice(0, 8).map((r) => (
                <li key={r.po_id} className="inline-flex items-center gap-2 w-full cursor-pointer hover:underline" onClick={() => nav(`/purchase-orders/${r.po_id}`)} data-testid={`${testId}-replied-${r.number}`}>
                  {r.ack.status === 'confirmed' ? <CheckCircle2 size={13} className="text-moss" /> : <HelpCircle size={13} className="text-amber" />}
                  <span className="num font-bold">{r.number}</span> · {r.supplier} · {r.ack.status === 'confirmed' ? 'confirmed' : 'raised a query'} {fmtDate(r.responded?.at)}{r.responded?.delivery_date ? ` · delivery ${fmtDate(r.responded.delivery_date)}` : ''}
                </li>))}</ul>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
