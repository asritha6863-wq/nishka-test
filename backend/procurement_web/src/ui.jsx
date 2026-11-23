import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X, Loader2, Inbox, AlertTriangle, CheckCircle2, Info } from 'lucide-react';
import { statusOf } from './format';

/* ---------- toasts ---------- */
const ToastCtx = createContext(() => {});
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((msg, kind = 'info') => {
    const id = Math.random().toString(36).slice(2);
    setItems((s) => [...s, { id, msg, kind }]);
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 4200);
  }, []);
  const Icon = { success: CheckCircle2, error: AlertTriangle, info: Info };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-[100] flex flex-col gap-2" data-testid="toast-stack">
        {items.map((t) => {
          const I = Icon[t.kind] || Info;
          return (
            <div key={t.id} data-testid={`toast-${t.kind}`} className={`rise flex items-start gap-2 rounded-xl px-4 py-3 text-[13px] shadow-card max-w-sm ${t.kind === 'error' ? 'bg-rust text-white' : t.kind === 'success' ? 'bg-moss text-white' : 'bg-ink text-white'}`}>
              <I size={16} className="mt-0.5 shrink-0" /><span>{t.msg}</span>
            </div>
          );
        })}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

/* ---------- primitives ---------- */
export const Spinner = ({ label = 'Loading…' }) => (
  <div className="flex items-center gap-2 text-ink/50 py-10 justify-center" data-testid="spinner"><Loader2 className="animate-spin" size={18} /> {label}</div>
);

export const Empty = ({ title = 'Nothing here yet', hint, action }) => (
  <div className="flex flex-col items-center justify-center py-14 text-center" data-testid="empty-state">
    <div className="w-12 h-12 rounded-2xl bg-paper-2 flex items-center justify-center text-ink/40 mb-3"><Inbox size={22} /></div>
    <div className="font-bold text-ink/80">{title}</div>
    {hint && <div className="text-[13px] text-ink/50 mt-1 max-w-sm">{hint}</div>}
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const Badge = ({ status, children, className = '' }) => {
  const s = statusOf(status);
  return <span className={`pill ${s.cls} ${className}`} data-testid={`badge-${status}`}>{children || s.label}</span>;
};

export const PageHeader = ({ eyebrow, title, sub, actions }) => (
  <div className="flex flex-wrap items-end justify-between gap-4 mb-6 rise">
    <div>
      {eyebrow && <div className="section-title mb-1">{eyebrow}</div>}
      <h1 className="text-[26px] leading-tight font-extrabold tracking-tight text-ink">{title}</h1>
      {sub && <div className="text-[13px] text-ink/55 mt-1">{sub}</div>}
    </div>
    {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
  </div>
);

export const Card = ({ title, right, children, className = '', pad = true, testId }) => (
  <section className={`card ${className}`} data-testid={testId}>
    {(title || right) && (
      <header className="flex items-center justify-between px-5 pt-4 pb-2">
        {title && <h3 className="section-title">{title}</h3>}
        {right}
      </header>
    )}
    <div className={pad ? 'px-5 pb-5' : ''}>{children}</div>
  </section>
);

export const Field = ({ label, hint, children, className = '' }) => (
  <label className={`block ${className}`}>
    {label && <span className="label">{label}</span>}
    {children}
    {hint && <span className="block text-[11px] text-ink/45 mt-1">{hint}</span>}
  </label>
);

export const Input = (props) => <input {...props} className={`input ${props.className || ''}`} />;
export const Textarea = (props) => <textarea {...props} className={`input min-h-[76px] ${props.className || ''}`} />;
export const Select = ({ children, ...props }) => <select {...props} className={`input ${props.className || ''}`}>{children}</select>;

export function Modal({ open, onClose, title, children, width = 'max-w-2xl', testId = 'modal' }) {
  useEffect(() => {
    if (!open) return;
    const h = (e) => e.key === 'Escape' && onClose?.();
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [open, onClose]);
  if (!open) return null;
  // portal → document.body so a `.rise` (transformed) Card ancestor cannot trap the fixed overlay
  return createPortal(
    <div className="fixed inset-0 z-[90] flex items-start justify-center overflow-y-auto bg-ink/50 backdrop-blur-sm p-4 sm:p-8" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className={`rise w-full ${width} card p-6 my-4`} data-testid={testId} role="dialog">
        <div className="flex items-start justify-between mb-4">
          <h2 className="text-lg font-extrabold">{title}</h2>
          <button onClick={onClose} className="p-1 rounded-lg hover:bg-ink/5" data-testid={`${testId}-close`} aria-label="Close"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

// pt.583 — `sortable`: tap a heading to sort (again = reverse, third tap = back to the original order); a column sorts by c.sort(r) or r[c.key]
const sortVal = (c, r) => (c.sort ? c.sort(r) : c.key ? r[c.key] : undefined);
const blank = (v) => v === undefined || v === null || v === '';
const cmpVals = (a, b) => (typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b), 'en', { numeric: true, sensitivity: 'base' }));
const slug = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

export function Table({ cols, rows, rowKey, onRow, empty, testId = 'table', sortable = false }) {
  const [sort, setSort] = useState(null);   // { i, dir }
  if (!rows?.length) return empty || <Empty />;
  const canSort = (c) => sortable && (c.sort || c.key);
  const list = !sort ? rows : [...rows].sort((a, b) => {   // empty values always go last
    const x = sortVal(cols[sort.i], a), y = sortVal(cols[sort.i], b);
    return blank(x) || blank(y) ? (blank(x) === blank(y) ? 0 : blank(x) ? 1 : -1) : cmpVals(x, y) * sort.dir;
  });
  const tap = (i) => setSort((s) => (!s || s.i !== i ? { i, dir: 1 } : s.dir === 1 ? { i, dir: -1 } : null));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]" data-testid={testId}>
        <thead><tr>{cols.map((c, i) => (
          <th key={c.key || c.h} className={`th ${c.right ? 'text-right' : ''}`}>
            {canSort(c) ? (
              <button type="button" onClick={() => tap(i)} className={`inline-flex items-center gap-1 uppercase hover:text-brand-deep transition-colors ${sort?.i === i ? 'text-brand-deep' : ''}`} title="Sort by this column" data-testid={`${testId}-sort-${slug(c.h)}`}>
                {c.h}<span className={`text-[10px] ${sort?.i === i ? '' : 'opacity-30'}`}>{sort?.i === i ? (sort.dir === 1 ? '▲' : '▼') : '↕'}</span>
              </button>
            ) : c.h}
          </th>
        ))}</tr></thead>
        <tbody>
          {list.map((r, i) => (
            <tr key={rowKey ? rowKey(r) : i} className={onRow ? 'tr-link' : ''} onClick={onRow ? () => onRow(r) : undefined} data-testid={`${testId}-row`}>
              {cols.map((c) => <td key={c.key || c.h} className={`td ${c.right ? 'text-right num' : ''} ${c.cls || ''}`}>{c.render ? c.render(r, i) : r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const statSize = (v) => { const n = String(v ?? '').length; return n > 12 ? 'text-[14px]' : n > 8 ? 'text-[17px]' : 'text-[22px]'; };   // pt.565 — long amounts shrink instead of running out of the card

export const Stat = ({ label, value, sub, tone = 'ink', onClick, testId }) => (
  <button onClick={onClick} disabled={!onClick} className={`card text-left p-4 w-full min-w-0 overflow-hidden transition-transform hover:-translate-y-0.5 disabled:hover:translate-y-0 border-l-4 ${{ ink: 'border-l-ink', brand: 'border-l-brand', moss: 'border-l-moss', amber: 'border-l-amber', rust: 'border-l-rust', sky: 'border-l-sky' }[tone]}`} data-testid={testId}>
    <div className="label mb-2">{label}</div>
    <div className={`${statSize(value)} font-extrabold num leading-none whitespace-nowrap`} title={String(value ?? '')}>{value}</div>
    {sub && <div className="text-[12px] text-ink/50 mt-2 break-words">{sub}</div>}
  </button>
);

export const Tabs = ({ tabs, value, onChange, testId = 'tabs' }) => (
  <div className="inline-flex gap-1 p-1 rounded-full bg-paper-2 mb-4" data-testid={testId}>
    {tabs.map((t) => (
      <button key={t.value} onClick={() => onChange(t.value)} data-testid={`${testId}-${t.value}`} className={`px-4 py-1.5 rounded-full text-[12.5px] font-bold transition-colors ${value === t.value ? 'bg-white text-brand-deep shadow-sm' : 'text-ink/55 hover:text-ink'}`}>
        {t.label}{t.count != null && <span className="ml-1.5 text-[10.5px] px-1.5 rounded-full bg-ink/10">{t.count}</span>}
      </button>
    ))}
  </div>
);

/* pt.276 — supplier scorecard grade */
export const GradePill = ({ grade, testId }) => {
  const cls = { A: 'bg-moss text-white', B: 'bg-amber text-white', C: 'bg-rust text-white' }[grade] || 'bg-ink/5 text-ink/40';
  return <span className={`pill ${cls} !px-2.5 font-extrabold`} data-testid={testId} title={grade ? `Supplier grade ${grade}` : 'Not enough history to grade'}>{grade || '—'}</span>;
};

export const Notice = ({ tone = 'info', children, testId }) => (
  <div data-testid={testId} className={`flex gap-2 items-start rounded-xl px-4 py-3 text-[13px] ${{ info: 'bg-sky-soft text-sky', warn: 'bg-amber-soft text-amber', error: 'bg-rust-soft text-rust', success: 'bg-moss-soft text-moss' }[tone]}`}>
    {tone === 'error' || tone === 'warn' ? <AlertTriangle size={16} className="mt-0.5 shrink-0" /> : tone === 'success' ? <CheckCircle2 size={16} className="mt-0.5 shrink-0" /> : <Info size={16} className="mt-0.5 shrink-0" />}
    <div>{children}</div>
  </div>
);

export function useAsync(fn, deps) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const run = useCallback(() => {
    // soft reload: keep the current data on screen while re-fetching (no full-page spinner on every action)
    setState((s) => ({ ...s, loading: s.data == null, error: null }));
    return fn().then((data) => setState({ loading: false, data, error: null })).catch((error) => setState({ loading: false, data: null, error }));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, [run]);
  return { ...state, reload: run, setData: (data) => setState({ loading: false, data, error: null }) };
}
