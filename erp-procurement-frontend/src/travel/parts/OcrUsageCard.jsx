/* pt.370 — OCR usage meter: receipts read this month (by source), readability, estimated LLM cost. Travel admins + Accounts.
   pt.371 — monthly budget cap: progress bar, 80 % / 100 % alert state, editable cap (admins / Ops Head). */
import React, { useEffect, useState } from 'react';
import { ScanLine, ChevronLeft, ChevronRight, Gauge } from 'lucide-react';
import { get, put } from '../../api';
import { Card, Spinner, Stat, useAsync, useToast } from '../../ui';
import { fmtDateTime } from '../../format';

const SOURCE = { read: 'Pre-fill (claim form)', receipt: 'Receipt upload', bill: 'Early taxi bill' };
const monthLabel = (m) => { const [y, mm] = m.split('-'); return new Date(Number(y), Number(mm) - 1, 1).toLocaleString('en-GB', { month: 'long', year: 'numeric' }); };

function CapBar({ cap, canEdit, onSaved }) {
  const toast = useToast();
  const [v, setV] = useState(String(cap?.cap ?? 0));
  const [busy, setBusy] = useState(false);
  useEffect(() => { setV(String(cap?.cap ?? 0)); }, [cap?.cap]);
  const save = async () => {
    setBusy(true);
    try { await put('/api/travel/settings', { ocr_monthly_cap: Number(v) || 0 }); toast(Number(v) ? `Cap set to ${Number(v)} receipts / month` : 'Cap removed — unlimited reads', 'success'); onSaved(); }
    catch (e) { toast(e.detail || 'Could not save the cap', 'error'); } finally { setBusy(false); }
  };
  const pct = Math.min(100, cap?.pct || 0);
  const tone = cap?.reached ? 'bg-rust' : pct >= 80 ? 'bg-amber' : 'bg-brand';
  return (
    <div className="rounded-xl border border-ink/10 p-3 mb-4" data-testid="ocr-cap">
      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <Gauge size={14} className="text-ink/60" />
        <b>Monthly cap</b>
        {cap?.cap ? <span data-testid="ocr-cap-summary"><span className="num font-bold">{cap.used}</span> of <span className="num">{cap.cap}</span> reads used · <span className={`num font-bold ${cap.reached ? 'text-rust' : pct >= 80 ? 'text-amber' : 'text-moss'}`}>{cap.pct}%</span>{cap.remaining != null && !cap.reached ? ` · ${cap.remaining} left` : ''}</span>
          : <span className="text-ink/55" data-testid="ocr-cap-summary">no cap — reads are unlimited</span>}
        <span className="flex-1" />
        {canEdit && (
          <div className="flex items-center gap-1.5">
            <input type="number" min="0" max="100000" step="10" className="input !w-28 !py-1 !text-[12px]" value={v} onChange={(e) => setV(e.target.value)} data-testid="ocr-cap-input" />
            <span className="text-[11.5px] text-ink/50">receipts / month (0 = none)</span>
            <button className="btn-primary btn-sm" onClick={save} disabled={busy || String(cap?.cap ?? 0) === v} data-testid="ocr-cap-save">{busy ? 'Saving…' : 'Set cap'}</button>
          </div>
        )}
      </div>
      {cap?.cap > 0 && (
        <>
          <div className="mt-2 h-2 rounded-full bg-ink/[0.06] overflow-hidden relative" data-testid="ocr-cap-bar">
            <div className={`h-full rounded-full ${tone}`} style={{ width: `${Math.max(2, pct)}%` }} />
            <div className="absolute top-0 bottom-0 w-px bg-amber/70" style={{ left: '80%' }} title="80 % alert" />
          </div>
          <div className="text-[11.5px] text-ink/50 mt-1.5" data-testid="ocr-cap-note">
            {cap.reached ? <span className="text-rust font-bold">Cap reached — receipts are no longer read this month; travelers type the amounts. Raise the cap to resume.</span>
              : pct >= 80 ? <span className="text-amber font-bold">Over 80 % — the Operations Head and Finance head were alerted.</span>
                : 'The Operations Head and Finance head are alerted once at 80 % and once at 100 %.'}
            {cap.warned_80 && <span className="ml-2">· 80 % alert sent {fmtDateTime(cap.warned_80)}</span>}
            {cap.warned_100 && <span className="ml-2">· cap alert sent {fmtDateTime(cap.warned_100)}</span>}
          </div>
        </>
      )}
    </div>
  );
}

export function OcrUsageCard() {
  const [month, setMonth] = useState('');
  const { data, loading, reload } = useAsync(() => get(`/api/travel/ocr/usage${month ? `?month=${month}` : ''}`), [month]);
  if (loading && !data) return <Card title="Receipt OCR usage" testId="ocr-usage-card"><Spinner /></Card>;
  if (!data) return null;
  const months = data.months || [data.month];
  const idx = months.indexOf(data.month);
  const max = Math.max(1, ...(data.by_day || []).map((d) => d.n));
  return (
    <Card title={<span className="inline-flex items-center gap-2"><ScanLine size={15} /> Receipt OCR usage · {monthLabel(data.month)}</span>} testId="ocr-usage-card"
      right={<div className="flex items-center gap-1">
        <button className="btn-ghost btn-sm" disabled={idx >= months.length - 1} onClick={() => setMonth(months[idx + 1])} data-testid="ocr-usage-prev"><ChevronLeft size={13} /></button>
        <button className="btn-ghost btn-sm" disabled={idx <= 0} onClick={() => setMonth(months[idx - 1])} data-testid="ocr-usage-next"><ChevronRight size={13} /></button>
      </div>}>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <Stat label="Receipts read" value={data.total} tone="brand" testId="ocr-usage-total" />
        <Stat label="Readable · unreadable" value={`${data.ok} · ${data.unreadable}`} tone="moss" testId="ocr-usage-ok" />
        <Stat label="Model errors" value={data.failed} tone={data.failed ? 'rust' : 'ink'} testId="ocr-usage-failed" />
        <Stat label="Est. LLM cost" value={`$${(data.est_cost_usd || 0).toFixed(2)}`} tone="amber" testId="ocr-usage-cost" />
      </div>
      <CapBar cap={data.cap} canEdit={data.can_edit_cap} onSaved={reload} />
      <div className="text-[11.5px] text-ink/50 mb-3" data-testid="ocr-usage-note">
        Estimate at ${data.per_call_est_usd}/receipt on {data.model} (set <code>OCR_EST_COST_USD</code> on the server to tune) · avg {data.avg_ms ? `${(data.avg_ms / 1000).toFixed(1)} s` : '—'} per read ·
        {' '}{Object.entries(data.by_source || {}).map(([k, v]) => `${SOURCE[k] || k}: ${v}`).join(' · ') || 'no reads yet'}
      </div>
      {data.by_day?.length > 0 && (
        <div className="flex items-end gap-1 h-14 mb-3" data-testid="ocr-usage-chart">
          {data.by_day.map((d) => <div key={d.day} title={`${d.day}: ${d.n}`} className="flex-1 bg-brand/70 rounded-t" style={{ height: `${Math.max(8, Math.round((d.n / max) * 100))}%` }} />)}
        </div>
      )}
      {data.recent?.length > 0 && (
        <table className="w-full text-[12px]" data-testid="ocr-usage-recent">
          <tbody>
            {data.recent.map((r, i) => (
              <tr key={i} className="border-t border-ink/[0.05]">
                <td className="py-1 text-ink/55 whitespace-nowrap">{fmtDateTime(r.at)}</td>
                <td className="py-1">{r.name || r.employee_id}</td>
                <td className="py-1 text-ink/55">{SOURCE[r.source] || r.source}</td>
                <td className="py-1">{r.error ? <span className="text-rust">{r.error}</span> : r.ok ? <>{r.merchant || '—'} · <span className="num">{r.currency} {Number(r.amount).toFixed(2)}</span></> : <span className="text-amber">unreadable</span>}</td>
                <td className="py-1 text-right text-ink/45 num">{r.ms ? `${(r.ms / 1000).toFixed(1)} s` : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
