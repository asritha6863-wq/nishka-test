import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react';

/* pt.548 — the same dd/mm/yyyy date field on every browser (replaces <input type="date">). value / onChange stay ISO
   (YYYY-MM-DD) so callers keep `e.target.value`; typing or pasting dd/mm/yyyy or YYYY-MM-DD both work. */
const pad = (n) => String(n).padStart(2, '0');
const isoOf = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;
export const isoToDmy = (iso) => (/^\d{4}-\d{2}-\d{2}/.test(iso || '') ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');
const valid = (y, m, d) => { const t = new Date(Date.UTC(y, m, d)); return t.getUTCFullYear() === y && t.getUTCMonth() === m && t.getUTCDate() === d; };
function parse(text) {
  const s = text.trim();
  let m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (m) return valid(+m[1], +m[2] - 1, +m[3]) ? s : null;
  m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s);
  return m && valid(+m[3], +m[2] - 1, +m[1]) ? isoOf(+m[3], +m[2] - 1, +m[1]) : null;
}
const mask = (raw) => {
  if (/^\d{4}-/.test(raw)) return raw.slice(0, 10);
  const d = raw.replace(/\D/g, '').slice(0, 8);
  return [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join('/');
};
const today = () => new Date(Date.now() + 4 * 3600e3).toISOString().slice(0, 10);
const rangeText = (min, max) => (min && max ? `Pick a date from ${isoToDmy(min)} to ${isoToDmy(max)}` : min ? `Earliest allowed: ${isoToDmy(min)}` : max ? `Latest allowed: ${isoToDmy(max)}` : 'Not a valid date (dd/mm/yyyy)');
const inRange = (iso, min, max) => (!min || iso >= min.slice(0, 10)) && (!max || iso <= max.slice(0, 10));

/** emitOutOfRange: also hand a real date outside min / max to the parent (it validates and blocks saving) — else such a date is not taken. */
export function DateInput({ value, onChange, min, max, disabled, className = '', placeholder = 'dd/mm/yyyy', emitOutOfRange = false, ...rest }) {
  const tid = rest['data-testid'] || 'date';
  const iso = (value || '').slice(0, 10);
  const [text, setText] = useState(isoToDmy(iso));
  const [bad, setBad] = useState(false);
  const [open, setOpen] = useState(null);
  const box = useRef(null);
  const off = (v) => !!v && !inRange(v, min, max);
  useEffect(() => { setText(isoToDmy(iso)); setBad(off(iso)); }, [iso, min, max]);  // eslint-disable-line react-hooks/exhaustive-deps
  const emit = (v) => onChange?.({ target: { value: v } });
  const type = (raw) => {
    const t = mask(raw);
    const p = t ? parse(t) : null;
    setText(p && /^\d{4}-/.test(t) ? isoToDmy(p) : t);
    if (!t) { setBad(false); emit(''); return; }
    setBad(!!(t.length >= 10 && (!p || off(p))));
    if (p && (emitOutOfRange || !off(p))) emit(p);
  };
  const toggle = () => {
    if (open) { setOpen(null); return; }
    const r = box.current.getBoundingClientRect();
    const base = iso || (max && max < today() ? max.slice(0, 10) : today());
    setOpen({ top: Math.min(r.bottom + 6, window.innerHeight - 330), left: Math.min(r.left, window.innerWidth - 290), y: +base.slice(0, 4), m: +base.slice(5, 7) - 1 });
  };
  return (
    <div ref={box} className="relative">
      <input {...rest} type="text" inputMode="numeric" autoComplete="off" disabled={disabled} placeholder={placeholder} value={text}
        onChange={(e) => type(e.target.value)} onBlur={() => { setText(isoToDmy(iso)); setBad(off(iso)); }}
        className={`input pr-9 num ${bad ? '!border-rust' : ''} ${className}`} />
      <button type="button" disabled={disabled} onClick={toggle} className="absolute right-1.5 top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-ink/45 hover:text-brand hover:bg-ink/5 transition-colors" data-testid={`${tid}-cal`} aria-label="Open calendar"><CalendarDays size={15} /></button>
      {bad && <div className="text-[11px] font-semibold text-rust mt-1" data-testid={`${tid}-range-error`}>{rangeText(min, max)}</div>}
      {open && <Calendar anchor={box} at={open} setAt={setOpen} iso={iso} min={min} max={max} tid={tid} onPick={(v) => { emit(v); setOpen(null); }} onClose={() => setOpen(null)} />}
    </div>
  );
}

const DOW = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

function Calendar({ anchor, at, setAt, iso, min, max, tid, onPick, onClose }) {
  const ref = useRef(null);
  useEffect(() => {
    const out = (e) => { if (!ref.current?.contains(e.target) && !anchor.current?.contains(e.target)) onClose(); };
    const esc = (e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose(); } };   // only the calendar, not the modal under it
    document.addEventListener('mousedown', out);
    window.addEventListener('keydown', esc, true);
    window.addEventListener('resize', onClose);
    return () => { document.removeEventListener('mousedown', out); window.removeEventListener('keydown', esc, true); window.removeEventListener('resize', onClose); };
  }, [onClose, anchor]);
  const { y, m } = at;
  const lead = (new Date(Date.UTC(y, m, 1)).getUTCDay() + 6) % 7;
  const days = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  const cells = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  const step = (n) => setAt({ ...at, y: m + n < 0 ? y - 1 : m + n > 11 ? y + 1 : y, m: (m + n + 12) % 12 });
  const t = today();
  return createPortal(
    <div ref={ref} onMouseDown={(e) => e.stopPropagation()} className="fixed z-[120] w-[276px] card p-3 shadow-card rise" style={{ top: at.top, left: at.left }} data-testid={`${tid}-calendar`}>
      <div className="flex items-center justify-between mb-2">
        <button type="button" className="p-1 rounded-lg hover:bg-ink/5" onClick={() => step(-1)} data-testid={`${tid}-prev`} aria-label="Previous month"><ChevronLeft size={16} /></button>
        <span className="text-[13px] font-extrabold" data-testid={`${tid}-month`}>{MONTHS[m]} {y}</span>
        <button type="button" className="p-1 rounded-lg hover:bg-ink/5" onClick={() => step(1)} data-testid={`${tid}-next`} aria-label="Next month"><ChevronRight size={16} /></button>
      </div>
      <div className="grid grid-cols-7 gap-0.5 text-center">
        {DOW.map((d) => <span key={d} className="text-[10px] font-bold text-ink/40 py-1">{d}</span>)}
        {cells.map((d, i) => {
          if (!d) return <span key={`b${i}`} />;
          const v = isoOf(y, m, d);
          const off = !inRange(v, min, max);
          return (
            <button key={v} type="button" disabled={off} onClick={() => onPick(v)} data-testid={`${tid}-day-${v}`}
              className={`h-8 rounded-lg text-[12.5px] num transition-colors ${v === iso ? 'bg-brand text-white font-bold' : v === t ? 'ring-1 ring-brand/40 font-bold' : ''} ${off ? 'text-ink/20 cursor-not-allowed' : v === iso ? '' : 'hover:bg-brand/10'}`}>{d}</button>
          );
        })}
      </div>
      <div className="flex justify-between mt-2 pt-2 border-t border-ink/[0.06]">
        <button type="button" className="text-[12px] font-bold text-ink/50 hover:text-rust px-1" onClick={() => onPick('')} data-testid={`${tid}-clear`}>Clear</button>
        <button type="button" disabled={!inRange(t, min, max)} className="text-[12px] font-bold text-brand disabled:text-ink/25 px-1" onClick={() => onPick(t)} data-testid={`${tid}-today`}>Today</button>
      </div>
    </div>,
    document.body,
  );
}
