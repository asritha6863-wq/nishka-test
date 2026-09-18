/** pt.280 — Reorder holds report: every active hold with age / until / the PRs that hit it, plus recent releases. */
import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { PauseCircle, PlayCircle, Clock } from 'lucide-react';
import { get, del } from '../api';
import { Card, PageHeader, Spinner, Empty, Badge, Notice, useToast } from '../ui';
import { fmtDate, fmtDateTime, money } from '../format';

const ago = (d) => (d == null ? '—' : d === 0 ? 'today' : `${d} d ago`);

export default function ReorderHolds() {
  const nav = useNavigate();
  const toast = useToast();
  const [d, setD] = useState(null);
  const [err, setErr] = useState('');
  const load = () => get('/api/procurement/reorder-holds/report').then(setD).catch((e) => setErr(e.detail || 'Could not load'));
  useEffect(() => { load(); }, []);
  const release = async (h) => {
    if (!window.confirm(`Release the hold on ${h.category} at ${h.branch}? Reorders will be allowed again.`)) return;
    try { await del(`/api/procurement/reorder-holds/${h.hold_id}`); toast('Hold released', 'success'); load(); } catch (e) { toast(e.detail || 'Failed', 'error'); }
  };
  if (err) return <Notice tone="error" testId="holds-error">{err}</Notice>;
  if (!d) return <Spinner />;
  return (
    <>
      <PageHeader eyebrow="Stock Turn ⇄ Procurement" title="Reorder holds" sub="Categories procurement has paused from Stock Turn. A hold shows on the Stock Turn row and is flagged on every requisition raised for it; holds with an “until” date lift themselves the day after and the team is told." />
      <Card title={`Active holds · ${d.holds.length}`} pad={false} className="rise" testId="holds-active">
        {!d.holds.length ? <div className="p-6"><Empty title="No reorders on hold" hint="Use “Hold reorders” on a slow or overstocked category in Stock Turn." /></div> : (
          <ul className="divide-y divide-ink/[0.06]">{d.holds.map((h) => (
            <li key={h.hold_id} className="flex flex-wrap items-start gap-3 px-4 py-3 text-[13px]" data-testid={`hold-row-${h.branch}-${h.category}`}>
              <PauseCircle size={18} className="text-amber mt-0.5 shrink-0" />
              <div className="min-w-[220px] flex-1">
                <div className="font-extrabold">{h.category} <span className="text-ink/50 font-semibold">· {h.branch}</span></div>
                {h.note && <div className="italic text-ink/70">“{h.note}”</div>}
                <div className="text-[11.5px] text-ink/50 mt-0.5">by {h.by_name || h.by} · {fmtDateTime(h.at)} · <span data-testid={`hold-age-${h.branch}-${h.category}`}>{h.age_days === 0 ? 'placed today' : `${h.age_days} d old`}</span></div>
              </div>
              <div className="min-w-[150px] text-[12.5px]" data-testid={`hold-until-${h.branch}-${h.category}`}>
                {h.until ? <span className={`pill ${h.days_left <= 1 ? 'bg-amber-soft text-amber' : 'bg-paper-2 text-ink/70'}`}><Clock size={12} /> until {fmtDate(h.until)} · {h.days_left === 0 ? 'lifts tomorrow' : `${h.days_left} d left`}</span> : <span className="pill bg-paper-2 text-ink/60">until released</span>}
              </div>
              <div className="min-w-[220px] flex-1 text-[12.5px]" data-testid={`hold-prs-${h.branch}-${h.category}`}>
                {!h.prs.length ? <span className="text-ink/45">No requisition has hit this hold</span> : (
                  <ul className="space-y-1">{h.prs.map((p) => (
                    <li key={p.pr_id} className="flex items-center gap-2 cursor-pointer" onClick={() => nav(`/requisitions/${p.pr_id}`)} data-testid={`hold-pr-${p.number}`}>
                      <span className="num font-bold text-brand">{p.number}</span><Badge status={p.status} /><span className="text-ink/55 truncate">{p.requested_by} · {money(p.est_total)}</span>
                    </li>))}</ul>
                )}
              </div>
              {d.can_manage && <button className="btn-ghost btn-sm" onClick={() => release(h)} data-testid={`hold-release-${h.branch}-${h.category}`}><PlayCircle size={14} /> Release</button>}
            </li>))}</ul>
        )}
      </Card>
      <Card title={`Recently released · ${d.released.length}`} pad={false} className="rise rise-1 mt-4" testId="holds-released">
        {!d.released.length ? <div className="p-6 text-[13px] text-ink/50">Nothing released yet.</div> : (
          <ul className="divide-y divide-ink/[0.06]">{d.released.map((h) => (
            <li key={h.hold_id} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-[12.5px]" data-testid={`released-row-${h.hold_id}`}>
              <span className="font-bold">{h.category} <span className="text-ink/50 font-semibold">· {h.branch}</span></span>
              <span className={`pill ${h.release_reason === 'expired' ? 'bg-amber-soft text-amber' : 'bg-moss-soft text-moss'}`} data-testid={`released-reason-${h.hold_id}`}>{h.release_reason === 'expired' ? `lapsed (until ${fmtDate(h.until)})` : h.release_reason === 'replaced' ? 'replaced' : 'released'}</span>
              <span className="text-ink/50">{fmtDateTime(h.released_at)} · {h.released_by?.name || h.released_by || ''}</span>
              {!!h.prs?.length && <span className="text-ink/50">· hit by {h.prs.map((p) => p.number).join(', ')}</span>}
            </li>))}</ul>
        )}
      </Card>
    </>
  );
}
