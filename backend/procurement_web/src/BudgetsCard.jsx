import React, { useEffect, useState } from 'react';
import { Save, ChevronDown, Wallet } from 'lucide-react';
import { get, put } from './api';
import { Card, Spinner, Input, useToast, useAsync, Notice } from './ui';
import { money, amount } from './format';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/* pt.285 — Finance sets a monthly AED budget per category (company-wide) with optional per-store overrides */
export function BudgetsCard({ branches }) {
  const toast = useToast();
  const { data, loading, reload } = useAsync(() => get('/api/procurement/budgets'), []);
  const [edit, setEdit] = useState({}); // {cid: {amount, branches: {BR: amount}}}
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setEdit(Object.fromEntries(data.rows.map((r) => [r.category_id, { amount: r.amount ?? '', branches: { ...(r.branches || {}) } }]))); }, [data]);
  if (loading) return <Card title="Monthly budgets by category" testId="settings-budgets"><Spinner /></Card>;
  if (!data) return null; // pt.500 — budgets are for Finance / Chairman / MD / category heads only
  const ro = !data.can_edit;
  const setAmt = (cid, v) => setEdit((e) => ({ ...e, [cid]: { ...e[cid], amount: v } }));
  const setBr = (cid, br, v) => setEdit((e) => ({ ...e, [cid]: { ...e[cid], branches: { ...e[cid].branches, [br]: v } } }));
  const save = async () => {
    setBusy(true);
    try {
      const body = Object.fromEntries(Object.entries(edit).map(([cid, b]) => [cid, { amount: b.amount === '' ? null : Number(b.amount), branches: Object.fromEntries(Object.entries(b.branches).filter(([, v]) => v !== '' && v != null).map(([k, v]) => [k, Number(v)])) }]));
      await put('/api/procurement/budgets', { category_budgets: body });
      toast('Budgets saved', 'success'); await reload();
    } catch (e) { toast(e.detail || 'Could not save budgets', 'error'); } finally { setBusy(false); }
  };
  const m = data.month;
  const allBranches = Array.from(new Set([...(branches || []), ...(data.branches || [])])).sort();
  return (
    <Card title={data.scope?.limited ? "Budgets you look after" : "Monthly budgets by category"} className="rise rise-2" testId="settings-budgets" right={!ro && <button className="btn-primary btn-sm" disabled={busy} onClick={save} data-testid="settings-budgets-save"><Save size={14} /> Save budgets</button>}>
      <p className="text-[12.5px] text-ink/60 mb-3">Company-wide AED per month per category; expand a row to give a store its own limit. When a purchase or bill would push the month's <b>approved</b> spend over the limit, every approver sees a red <b>over budget</b> flag (request, inbox, WhatsApp/e-mail) and <b>Finance must add an override note</b> to approve. Blank = no limit. {ro && <span className="text-amber font-semibold">Only Finance or SuperAdmin can edit.</span>}</p>
      <div className="flex flex-wrap gap-x-6 gap-y-1 mb-3 text-[12.5px]">
        <span><span className="text-ink/50">{MONTHS[Number(m.slice(5, 7)) - 1]} {m.slice(0, 4)} budget</span> <b className="num" data-testid="settings-budgets-total">{money(data.total_budget)}</b></span>
        <span><span className="text-ink/50">approved so far</span> <b className="num" data-testid="settings-budgets-spent">{money(data.total_spent)}</b></span>
      </div>
      <ul className="divide-y divide-ink/[0.06]">
        {data.rows.filter((r) => r.is_active !== false || r.amount).map((r) => {
          const e = edit[r.category_id] || { amount: '', branches: {} };
          const eff = r.amount_effective ?? r.amount;   // pt.556 — incl. this month's approved top-ups
          const pct = eff ? Math.min(100, Math.round((r.spent / eff) * 100)) : null;
          const storeCount = Object.values(e.branches).filter((v) => v !== '' && v != null && Number(v) > 0).length;
          return (
            <li key={r.category_id} className="py-2" data-testid={`settings-budget-${r.category_id}`}>
              <div className="flex items-center gap-3">
                <button className="p-1 rounded hover:bg-ink/5" onClick={() => setOpen(open === r.category_id ? null : r.category_id)} aria-label="Stores" data-testid={`settings-budget-expand-${r.category_id}`}><ChevronDown size={14} className={`text-ink/40 transition-transform ${open === r.category_id ? '' : '-rotate-90'}`} /></button>
                <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: r.color }} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 text-[13px]"><b className="truncate">{r.name}</b>{storeCount > 0 && <span className="pill bg-paper-2 text-ink/60 !py-0">{storeCount} store limit{storeCount > 1 ? 's' : ''}</span>}</div>
                  {r.amount ? <div className="flex items-center gap-2 mt-1"><div className="h-1.5 flex-1 rounded-full bg-ink/[0.06] overflow-hidden"><div className={`h-full rounded-full ${r.spent > eff ? 'bg-rust' : pct >= 80 ? 'bg-amber' : 'bg-moss'}`} style={{ width: `${pct}%` }} /></div><span className={`num text-[11px] ${r.spent > eff ? 'text-rust font-bold' : 'text-ink/55'}`} data-testid={`settings-budget-spent-${r.category_id}`}>{money(r.spent)} · {r.spent > eff ? <>over by {money(r.spent - eff)}</> : <>{money(r.remaining)} left</>}{r.topup > 0 && <span className="text-sky font-semibold" data-testid={`settings-budget-topup-${r.category_id}`}> · incl. +{money(r.topup)} top-up this month</span>}</span></div>
                    : <div className="text-[11px] text-ink/40 mt-0.5">No company limit{r.spent ? <> · {money(r.spent)} approved this month</> : null}</div>}
                </div>
                <div className="w-36"><Input type="number" min="0" step="any" placeholder="AED / month" value={e.amount} disabled={ro} onChange={(ev) => setAmt(r.category_id, ev.target.value)} data-testid={`settings-budget-amount-${r.category_id}`} /></div>
              </div>
              {open === r.category_id && (
                <div className="ml-9 mt-2 grid sm:grid-cols-2 lg:grid-cols-3 gap-2" data-testid={`settings-budget-stores-${r.category_id}`}>
                  {allBranches.map((br) => (
                    <label key={br} className="flex items-center gap-2 text-[12px]"><span className="w-24 font-bold text-ink/70 truncate">{br}</span>
                      <Input type="number" min="0" step="any" placeholder={r.amount ? 'share of company' : 'AED / month'} value={e.branches[br] ?? ''} disabled={ro} onChange={(ev) => setBr(r.category_id, br, ev.target.value)} data-testid={`settings-budget-store-${r.category_id}-${br}`} />
                      {r.spent_branches?.[br] ? <span className="num text-[11px] text-ink/45 whitespace-nowrap">{amount(r.spent_branches[br])} used</span> : null}
                    </label>))}
                  {!allBranches.length && <Notice tone="info">No stores found.</Notice>}
                </div>
              )}
            </li>);
        })}
      </ul>
      <div className="text-[11px] text-ink/40 mt-3 inline-flex items-center gap-1"><Wallet size={12} /> Approved spend = purchase & bill requests whose final approval fell in the month (bill amount for bills).</div>
    </Card>
  );
}
