/* pt.354 — Trip calendar: who is travelling where this month (travel desk · Operations Head · Accounts · admin) */
import React, { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { get } from '../api';
import { Card, PageHeader, Spinner, Empty, useAsync } from '../ui';
import { fmtDate } from '../format';
import { TBadge, TravelSubnav } from './shared';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DOT = { booked: 'bg-moss', bill_submitted: 'bg-brand', paid: 'bg-ink/40', options_sent: 'bg-sky', option_selected: 'bg-sky' };
const dot = (s) => DOT[s] || 'bg-amber';
const shift = (m, by) => { const d = new Date(+m.slice(0, 4), +m.slice(5, 7) - 1 + by, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function TravelCalendar() {
  const nav = useNavigate();
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [sel, setSel] = useState(null);
  const { data: d, loading } = useAsync(() => get(`/api/travel/calendar?month=${month}`), [month]);
  const byId = useMemo(() => Object.fromEntries((d?.trips || []).map((t) => [t.trip_id, t])), [d]);
  const cells = useMemo(() => {
    if (!d) return [];
    const first = new Date(`${d.first}T00:00:00`), last = new Date(`${d.last}T00:00:00`);
    const out = Array((first.getDay() + 6) % 7).fill(null);
    for (let day = 1; day <= last.getDate(); day += 1) out.push(`${month}-${String(day).padStart(2, '0')}`);
    while (out.length % 7) out.push(null);
    return out;
  }, [d, month]);
  const pax = (iso) => (d?.days?.[iso] || []).reduce((a, id) => a + (byId[id]?.travelers?.length || 0), 0);
  const list = sel ? (d?.days?.[sel] || []).map((id) => byId[id]).filter(Boolean) : d?.trips || [];
  return (
    <>
      <TravelSubnav />
      <PageHeader eyebrow="Travel" title="Trip calendar" sub="Who is travelling where — tap a day to see the travelers on the road that day."
        actions={<div className="inline-flex items-center gap-2">
          <button className="btn-ghost" onClick={() => { setMonth((m) => shift(m, -1)); setSel(null); }} data-testid="cal-prev"><ChevronLeft size={16} /></button>
          <span className="font-extrabold text-[15px] min-w-[150px] text-center" data-testid="cal-month">{MONTHS[+month.slice(5, 7) - 1]} {month.slice(0, 4)}</span>
          <button className="btn-ghost" onClick={() => { setMonth((m) => shift(m, 1)); setSel(null); }} data-testid="cal-next"><ChevronRight size={16} /></button>
        </div>} />
      {loading && !d ? <Spinner /> : (
        <div className="grid lg:grid-cols-[1.4fr_1fr] gap-5">
          <Card testId="cal-grid-card" right={<div className="flex gap-2 text-[12px]" data-testid="cal-summary"><span className="pill bg-brand-soft text-brand">{d.summary.trips} trips</span><span className="pill bg-ink/5 text-ink/60">{d.summary.travelers} travelers</span>{d.today?.startsWith(month) && <span className={`pill ${d.summary.away_today ? 'bg-moss-soft text-moss' : 'bg-ink/5 text-ink/40'}`}>{d.summary.away_today} away today</span>}</div>}>
            <div className="grid grid-cols-7 gap-1 mb-1">{DOW.map((w) => <div key={w} className="text-center text-[11px] font-bold text-ink/45">{w}</div>)}</div>
            <div className="grid grid-cols-7 gap-1">
              {cells.map((iso, i) => {
                if (!iso) return <div key={`e${i}`} className="aspect-square" />;
                const ids = d.days?.[iso] || [];
                const isSel = iso === sel, isToday = iso === d.today;
                return (
                  <button key={iso} onClick={() => setSel(isSel ? null : iso)} data-testid={`cal-day-${iso}`}
                    className={`aspect-square rounded-xl flex flex-col items-center justify-center gap-0.5 border transition-colors ${isSel ? 'bg-brand text-white border-brand' : ids.length ? 'bg-sky-soft/60 border-transparent hover:bg-sky-soft' : 'border-transparent hover:bg-paper-2'} ${isToday && !isSel ? 'ring-2 ring-brand' : ''}`}>
                    <span className={`text-[13px] ${isToday || isSel ? 'font-extrabold' : 'font-semibold'}`}>{+iso.slice(8, 10)}</span>
                    {ids.length > 0 && <span className="flex gap-0.5">{ids.slice(0, 5).map((id) => <i key={id} className={`block w-1.5 h-1.5 rounded-full ${isSel ? 'bg-white' : dot(byId[id]?.status)}`} />)}</span>}
                    {ids.length > 0 && <span className={`text-[10px] ${isSel ? 'text-white/80' : 'text-ink/50'}`}>{pax(iso)} pax</span>}
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap gap-3 mt-3 text-[11px] text-ink/55">{[['bg-amber', 'with desk / approvals'], ['bg-sky', 'options'], ['bg-moss', 'booked'], ['bg-brand', 'billed'], ['bg-ink/40', 'paid']].map(([c, l]) => <span key={l} className="inline-flex items-center gap-1"><i className={`block w-2 h-2 rounded-full ${c}`} />{l}</span>)}</div>
          </Card>
          <Card title={sel ? `${fmtDate(sel)} · ${pax(sel)} traveling` : `Trips in ${MONTHS[+month.slice(5, 7) - 1]} · ${list.length}`} testId="cal-list" right={sel && <button className="btn-ghost text-[12px]" onClick={() => setSel(null)} data-testid="cal-clear-day">All month</button>}>
            {list.length === 0 ? <Empty title={sel ? 'Nobody traveling this day' : 'No trips this month'} /> : (
              <div className="space-y-2">
                {list.map((t) => (
                  <button key={t.trip_id} onClick={() => nav(`/travel/requests/${t.trip_id}`)} className="w-full text-left rounded-xl border border-ink/8 p-3 hover:bg-paper-2 transition-colors" data-testid={`cal-trip-${t.number}`}>
                    <div className="flex items-center gap-2"><span className="num font-bold">{t.number}</span>{t.urgent && <span className="text-rust text-[11px] font-bold">⚡ urgent</span>}<span className="flex-1" /><TBadge status={t.status} /></div>
                    <div className="font-semibold text-[13.5px] mt-1">{t.from_city} → {t.to_city} <span className="text-ink/45 font-normal">· {fmtDate(t.depart_date)}{t.return_date ? ` – ${fmtDate(t.return_date)}` : ''} · {t.days} day{t.days === 1 ? '' : 's'}</span></div>
                    <div className="text-[12.5px] text-ink/70 mt-0.5">{t.travelers.map((x) => `${x.name}${x.department ? ` (${x.department})` : ''}`).join(', ')}</div>
                    <div className="text-[11px] text-ink/45 mt-0.5">{t.reason_label} · requested by {t.requested_by}</div>
                  </button>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </>
  );
}
