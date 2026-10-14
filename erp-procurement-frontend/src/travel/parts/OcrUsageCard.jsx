/* pt.370 — OCR usage meter: receipts read this month (by source), readability, estimated LLM cost. Travel admins + Accounts. */
import React, { useState } from 'react';
import { ScanLine, ChevronLeft, ChevronRight } from 'lucide-react';
import { get } from '../../api';
import { Card, Spinner, Stat, useAsync } from '../../ui';
import { fmtDateTime } from '../../format';

const SOURCE = { read: 'Pre-fill (claim form)', receipt: 'Receipt upload', bill: 'Early taxi bill' };
const monthLabel = (m) => { const [y, mm] = m.split('-'); return new Date(Number(y), Number(mm) - 1, 1).toLocaleString('en-GB', { month: 'long', year: 'numeric' }); };

export function OcrUsageCard() {
  const [month, setMonth] = useState('');
  const { data, loading } = useAsync(() => get(`/api/travel/ocr/usage${month ? `?month=${month}` : ''}`), [month]);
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
