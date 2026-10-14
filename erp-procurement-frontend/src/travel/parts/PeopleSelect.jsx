/* pt.367 — pick people by name (search → chips). Replaces the comma-separated employee-ID inputs in Travel settings. */
import React, { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { get } from '../../api';

export function PeopleSelect({ value = [], onChange, disabled, testId, placeholder = 'Type a name or employee ID…' }) {
  const [q, setQ] = useState('');
  const [hits, setHits] = useState([]);
  const [open, setOpen] = useState(false);
  const timer = useRef();
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); setOpen(false); return undefined; }
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const r = await get(`/api/travel/people?q=${encodeURIComponent(q.trim())}`);
        setHits((r.people || []).filter((p) => !value.some((v) => v.employee_id === p.employee_id)));
        setOpen(true);
      } catch { setHits([]); }
    }, 200);
    return () => clearTimeout(timer.current);
  }, [q, value]);
  const add = (p) => { onChange([...value, { employee_id: p.employee_id, name: p.name, designation: p.designation, department: p.department }]); setQ(''); setHits([]); setOpen(false); };
  const remove = (id) => onChange(value.filter((v) => v.employee_id !== id));
  return (
    <div className="relative" data-testid={testId}>
      <div className={`input flex flex-wrap gap-1.5 items-center min-h-[42px] ${disabled ? 'bg-paper-2' : ''}`}>
        {value.map((p) => (
          <span key={p.employee_id} className="inline-flex items-center gap-1 rounded-full bg-paper-2 border border-ink/10 px-2 py-0.5 text-[12px] font-semibold" data-testid={`${testId}-chip-${p.employee_id}`}>
            {p.name} <span className="text-ink/45 font-normal">· {p.employee_id}</span>
            {!disabled && <button type="button" onClick={() => remove(p.employee_id)} className="text-ink/50 hover:text-rust" aria-label={`Remove ${p.name}`} data-testid={`${testId}-remove-${p.employee_id}`}><X size={12} /></button>}
          </span>
        ))}
        {value.length === 0 && disabled && <span className="text-ink/40 text-[13px]">—</span>}
        {!disabled && <input value={q} onChange={(e) => setQ(e.target.value)} onFocus={() => hits.length && setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)} placeholder={value.length ? 'Add another…' : placeholder} className="flex-1 min-w-[150px] bg-transparent outline-none text-[13px] placeholder:text-ink/30" data-testid={`${testId}-search`} />}
      </div>
      {open && hits.length > 0 && (
        <div className="absolute z-20 mt-1 w-full rounded-xl border border-ink/10 bg-white shadow-lg max-h-56 overflow-auto" data-testid={`${testId}-results`}>
          {hits.map((p) => (
            <button type="button" key={p.employee_id} onMouseDown={(e) => e.preventDefault()} onClick={() => add(p)} className="w-full text-left px-3 py-2 text-[13px] hover:bg-paper-2 flex items-center justify-between gap-2" data-testid={`${testId}-hit-${p.employee_id}`}>
              <span><b>{p.name}</b> <span className="text-ink/50">· {p.employee_id}</span></span>
              <span className="text-[11px] text-ink/45 truncate">{[p.designation, p.department, p.branch_id].filter(Boolean).join(' · ')}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
