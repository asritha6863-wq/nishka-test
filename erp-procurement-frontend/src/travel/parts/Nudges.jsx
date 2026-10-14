/* pt.364 — "Nudges sent" panel (travel desk / Ops Head / Accounts): reminders, morning digests, escalations, HR chain-fix asks behind one trip + WhatsApp ticks */
import React, { useState } from 'react';
import { Bell } from 'lucide-react';
import { get } from '../../api';
import { useAsync } from '../../ui';
import { fmtDateTime } from '../../format';

const TICK = { read: ['✓✓ read', 'text-sky'], delivered: ['✓✓ delivered', 'text-moss'], sent: ['✓ sent', 'text-ink/50'], awaiting: ['… awaiting receipt', 'text-amber'], failed: ['✗ failed', 'text-rust'], undelivered: ['✗ undelivered', 'text-rust'], rejected: ['✗ rejected', 'text-rust'], suppressed: ['suppressed (safety mode)', 'text-ink/40'] };
const TONE = { escalation: 'bg-rust-soft text-rust', chain_fix: 'bg-brand-soft text-brand-deep', approver_digest: 'bg-amber-soft text-amber', approver_digest_requester: 'bg-amber-soft text-amber', approver_reminder: 'bg-amber-soft text-amber', desk_reminder: 'bg-amber-soft text-amber' };

export function NudgePanel({ d }) {
  const [open, setOpen] = useState(false);
  const { data } = useAsync(() => (d.can?.nudge_log ? get(`/api/travel/requests/${d.trip_id}/nudges`) : Promise.resolve(null)), [d.trip_id, d.history?.length]);
  if (!d.can?.nudge_log) return null;
  const rows = data?.rows || [];
  const shown = open ? rows : rows.slice(0, 4);
  return (
    <div className="card p-4" data-testid="nudge-log">
      <h3 className="section-title mb-2 flex items-center gap-2"><Bell size={13} /> Nudges sent · {rows.length}</h3>
      {data && rows.length === 0 && <div className="text-[12.5px] text-ink/45" data-testid="nudge-log-empty">No reminders, digests or escalations yet for this trip.</div>}
      <div className="divide-y divide-ink/5">
        {shown.map((r) => (
          <div key={r.log_id} className="py-2 space-y-1" data-testid={`nudge-${r.log_id}`}>
            <div className="flex flex-wrap items-center gap-2"><span className={`pill ${TONE[r.kind] || 'bg-ink/5 text-ink/60'}`}>{data.kinds?.[r.kind] || r.kind}</span><span className="text-[11.5px] text-ink/50">{fmtDateTime(r.at)}</span></div>
            {(r.recipients || []).map((p) => {
              const [tl, tc] = TICK[p.tick] || (p.whatsapp === 'sent' ? TICK.sent : p.whatsapp === 'no mobile' ? ['no mobile', 'text-ink/40'] : String(p.whatsapp || '').startsWith('failed') ? TICK.failed : p.whatsapp === 'suppressed' ? TICK.suppressed : ['in-app only', 'text-ink/40']);
              return <div key={p.employee_id} className="flex items-center gap-2 text-[12.5px]" data-testid={`nudge-${r.log_id}-${p.employee_id}`}><b className="flex-1">{p.name || p.employee_id}</b><span className={`font-semibold text-[11.5px] ${tc}`}>WhatsApp {tl}</span>{p.email && <span className={`text-[11.5px] ${p.email === 'sent' ? 'text-moss' : 'text-ink/40'}`}>· e-mail {p.email}</span>}</div>;
            })}
            <div className={`text-[11.5px] text-ink/60 whitespace-pre-line ${open ? '' : 'line-clamp-2'}`}>{r.message}</div>
          </div>
        ))}
      </div>
      {rows.length > 4 && <button className="btn-ghost btn-sm mt-2" onClick={() => setOpen((s) => !s)} data-testid="nudge-log-toggle">{open ? 'Show less' : `Show all ${rows.length}`}</button>}
    </div>
  );
}
