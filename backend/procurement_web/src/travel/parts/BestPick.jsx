/* pt.515 — Best pick (flights: shortest journey, then first reply · hotels: cheapest, then best guest rating, then fastest reply)
   + who we are still waiting for (reminded after N office hours) — top of the Desk tools card */
import React from 'react';
import { Trophy, Plane, Hotel, Clock, BellRing } from 'lucide-react';
import { Money } from '../../components/Money';
import { fmtDateTime } from '../../format';

function Pick({ icon: Icon, label, p, extra, testId }) {
  return (
    <div className="flex-1 min-w-[240px] rounded-xl border border-moss/30 bg-moss-soft/25 p-3" data-testid={testId}>
      <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-moss"><Icon size={13} /> {label}</div>
      <div className="mt-1 flex items-baseline justify-between gap-2">
        <b className="text-[14px]" data-testid={`${testId}-title`}>{p.title}</b>
        {p.total > 0 && <span className="num font-bold text-[14px]" data-testid={`${testId}-total`}><Money v={p.total} cur={p.currency} /></span>}
      </div>
      <div className="text-[12px] text-ink/60">{[p.sub, p.duration && `journey ${p.duration}`, p.stops != null && (p.stops ? `${p.stops} stop${p.stops > 1 ? 's' : ''}` : 'non-stop'), p.breakfast && 'breakfast'].filter(Boolean).join(' · ')}</div>
      <div className="mt-1 text-[11.5px] text-ink/55">from <b>{p.source}</b>{p.at ? ` · ${fmtDateTime(p.at)}` : ''}</div>
      <div className="mt-1 inline-flex items-center gap-1 rounded-full bg-moss px-2 py-0.5 text-[10.5px] font-semibold text-white" data-testid={`${testId}-why`}><Trophy size={10} /> {p.why}</div>
      {extra}
    </div>
  );
}

export function BestPickCard({ ctx }) {
  const bp = ctx.best_pick || {};
  const waiting = ctx.waiting || [];
  if (!bp.flight && !bp.hotel && !waiting.length) return null;
  const ch = bp.flight?.cheapest;
  return (
    <div className="space-y-2" data-testid="desk-best-pick">
      {(bp.flight || bp.hotel) && (
        <div className="flex flex-wrap gap-2">
          {bp.flight && <Pick icon={Plane} label={`Best flight · of ${bp.flight.count}`} p={bp.flight.best} testId="best-flight"
            extra={ch && <div className="mt-1.5 text-[11.5px] text-ink/60" data-testid="best-flight-cheapest">Cheapest: <b>{ch.title}</b> <Money v={ch.total} cur={ch.currency} />{ch.duration ? ` · ${ch.duration}` : ''} · {ch.source}</div>} />}
          {bp.hotel && <Pick icon={Hotel} label={`Best hotel · of ${bp.hotel.count}`} p={bp.hotel.best} testId="best-hotel" />}
        </div>
      )}
      {waiting.length > 0 && (
        <div className="rounded-xl border border-amber/30 bg-amber-soft/30 px-3 py-2 text-[12px]" data-testid="desk-waiting">
          <div className="flex items-center gap-1.5 font-semibold"><Clock size={13} className="text-amber" /> Waiting for a reply <span className="text-ink/50 font-normal">· reminder after {ctx.reply_nudge_hours} office hours (09:00–19:00 UAE, Mon–Sat)</span></div>
          {waiting.map((w, i) => (
            <div key={`${w.kind}-${w.name}`} className="mt-1 flex flex-wrap items-center gap-2" data-testid={`desk-waiting-${i}`}>
              {w.kind === 'hotel' ? <Hotel size={12} className="text-ink/50" /> : <Plane size={12} className="text-ink/50" />}
              <b>{w.name}</b><span className="text-ink/55">asked {fmtDateTime(w.asked_at)} · {w.office_hours} office h</span>
              {w.reminded_at && <span className="pill bg-amber-soft text-amber inline-flex items-center gap-1"><BellRing size={10} /> reminded {fmtDateTime(w.reminded_at)}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
