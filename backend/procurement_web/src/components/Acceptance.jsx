import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Zap, Turtle, Clock, Timer } from 'lucide-react';
import { get } from '../api';
import { Card, Spinner, Empty } from '../ui';

/* pt.583 — supplier acceptance scoreboard: how fast each supplier accepts our POs (first e-mail / WhatsApp → accepted).
   One request per page view (shared by the Suppliers list, the supplier pickers and the dashboard). */
let cache = { at: 0, days: 0, p: null };
export function loadAcceptance(days = 180) {
  if (!cache.p || cache.days !== days || Date.now() - cache.at > 60000) cache = { at: Date.now(), days, p: get(`/api/procurement/suppliers/acceptance?days=${days}`).catch(() => ({ suppliers: [] })) };
  return cache.p;
}

export function useAcceptance(days = 180) {
  const [d, setD] = useState(null);
  useEffect(() => { let on = true; loadAcceptance(days).then((r) => on && setD(r)); return () => { on = false; }; }, [days]);
  const rows = d?.suppliers || [];
  const byId = Object.fromEntries(rows.filter((r) => r.supplier_id).map((r) => [r.supplier_id, r]));
  const byName = Object.fromEntries(rows.map((r) => [(r.name || '').trim().toLowerCase(), r]));
  return { data: d, rows, find: (id, name) => (id && byId[id]) || byName[(name || '').trim().toLowerCase()] || null };
}

export const BAND = {
  fast: { label: 'Fast', cls: 'bg-moss-soft text-moss', icon: Zap },
  ok: { label: 'OK', cls: 'bg-sky-soft text-sky', icon: Clock },
  slow: { label: 'Slow', cls: 'bg-rust-soft text-rust', icon: Turtle },
  new: { label: 'New', cls: 'bg-paper-2 text-ink/55', icon: Timer },
};

/** One-line summary for a supplier, e.g. "accepts in ~5 h · 4 POs" / "1 PO waiting ~4 days". */
export const acceptText = (s) => {
  if (!s) return '';
  const parts = [];
  if (s.speed_text) parts.push(`usually accepts in ${s.speed_text}`);
  else if (!s.accepted) parts.push('no PO accepted yet');
  if (s.waiting) parts.push(`${s.waiting} PO${s.waiting === 1 ? '' : 's'} waiting${s.oldest_waiting_text ? ` ${s.oldest_waiting_text}` : ''}`);
  if (s.avg_reminders) parts.push(`~${s.avg_reminders} reminder${s.avg_reminders === 1 ? '' : 's'} needed`);
  return parts.join(' · ');
};
// plain text for <option> labels
export const optionHint = (s) => (!s ? '' : s.band === 'slow' ? `  — slow to accept POs (${s.speed_text || s.oldest_waiting_text || '3+ days'})` : s.band === 'fast' ? `  — accepts POs fast (${s.speed_text})` : '');

export function AcceptBadge({ s, testId, withText = false }) {
  if (!s) return withText ? <span className="text-ink/35 text-[11.5px]" data-testid={testId}>no PO sent yet</span> : null;
  const b = BAND[s.band] || BAND.new;
  const I = b.icon;
  return (
    <span className="inline-flex flex-col gap-0.5" data-testid={testId}>
      <span className={`pill ${b.cls} inline-flex items-center gap-1 w-fit`} title={acceptText(s)}><I size={11} /> {b.label}{s.speed_text ? ` · ${s.speed_text}` : ''}</span>
      {withText && <span className="text-[10.5px] text-ink/50">{s.accepted}/{s.sent} accepted{s.waiting ? ` · ${s.waiting} waiting` : ''}{s.avg_reminders ? ` · ~${s.avg_reminders} reminders` : ''}</span>}
    </span>
  );
}

/** Under a supplier field: a warning for a slow supplier, a reassurance for a fast one. */
export function AcceptNote({ s, testId }) {
  if (!s || s.band === 'new' || s.band === 'ok') return null;
  const slow = s.band === 'slow';
  return (
    <div className={`mt-1.5 text-[12px] rounded-lg px-2.5 py-1.5 ${slow ? 'bg-rust-soft text-rust' : 'bg-moss-soft text-moss'}`} data-testid={testId}>
      {slow ? <Turtle size={12} className="inline -mt-0.5 mr-1" /> : <Zap size={12} className="inline -mt-0.5 mr-1" />}
      <b>{s.name}</b> {slow ? 'is slow to accept POs' : 'accepts POs fast'} — {acceptText(s)}{slow ? '. Expect to chase, or pick another supplier.' : '.'}
    </div>
  );
}

function RankList({ rows, title, tone, testId, nav }) {
  return (
    <div data-testid={testId}>
      <div className={`label mb-1.5 ${tone}`}>{title}</div>
      {!rows.length ? <div className="text-[12px] text-ink/40 py-2">—</div> : (
        <ul className="divide-y divide-ink/[0.06]">{rows.map((s, i) => (
          <li key={s.supplier_id || s.name} className={`flex items-center gap-2 py-2 text-[12.5px] ${s.supplier_id ? 'cursor-pointer hover:bg-paper-2/60 -mx-1 px-1 rounded-lg' : ''}`} onClick={() => s.supplier_id && nav(`/suppliers/${s.supplier_id}`)} data-testid={`${testId}-row-${i}`}>
            <span className="num text-ink/35 w-4">{i + 1}</span>
            <span className="flex-1 min-w-0"><span className="font-semibold truncate block" title={s.name}>{s.name}</span><span className="text-[11px] text-ink/45 block">{acceptText(s)}</span></span>
            <span className="shrink-0"><AcceptBadge s={s} /></span>
          </li>))}</ul>
      )}
    </div>
  );
}

/** Dashboard: fastest and slowest suppliers to accept POs (last 90 days). */
export function AcceptanceRanking({ testId = 'dash-accept-rank' }) {
  const nav = useNavigate();
  const { data, rows } = useAcceptance(90);
  if (!data) return <Card title="Supplier acceptance" testId={testId}><Spinner /></Card>;
  const fast = rows.filter((r) => r.band === 'fast' || r.band === 'ok').slice(0, 5);
  const slow = rows.filter((r) => r.band === 'slow').sort((a, b) => (b.oldest_waiting_hours || b.median_hours || 0) - (a.oldest_waiting_hours || a.median_hours || 0)).slice(0, 5);
  return (
    <Card title="Supplier acceptance · last 3 months" className="rise rise-3" testId={testId} right={<span className="text-[11px] text-ink/45">{rows.length} supplier{rows.length === 1 ? '' : 's'} sent POs</span>}>
      {!rows.length ? <Empty title="No POs sent to suppliers yet" hint="Once POs are e-mailed, this shows who accepts fast and who needs chasing." /> : (
        <div className="grid gap-4">
          <RankList rows={fast} title="Fastest to accept" tone="text-moss" testId={`${testId}-fast`} nav={nav} />
          <RankList rows={slow} title="Slowest — expect to chase" tone="text-rust" testId={`${testId}-slow`} nav={nav} />
        </div>
      )}
      <div className="text-[11px] text-ink/45 mt-3" data-testid={`${testId}-rule`}>From the first e-mail / WhatsApp of a PO to the supplier's acceptance · fast = usually within a day · slow = over 3 days, accepts fewer than half, or a PO waiting over 3 days.</div>
    </Card>
  );
}
