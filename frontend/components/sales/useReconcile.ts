import { useCallback, useState } from 'react';
import { api } from '../../services/api';

export type ReconRow = {
  employee_id: string; name: string; branch: string; issues: string[];
  card_gp: number; audit_gp: number; payout_gp: number;
  card_ach: number; audit_ach: number; payout_ach: number;
  card_direct: number; audit_direct: number; payout_direct: number;
};
export type ReconMissing = { employee_id: string; name: string; branch: string; missing_from: string[] };
export type ReconResult = {
  reconciled: boolean; checked_count: number; mismatch_count: number; period_label: string; scope: string | string[];
  payout_matched_direct_total: number; audit_matched_direct_total: number; card_matched_direct_total: number;
  mismatches: ReconRow[]; missing: ReconMissing[];
  open_capped_bills: { count: number; excluded_gp: number; by_branch: Record<string, { count: number; excluded_gp: number }> };
  books_closed?: BooksClosed | null;
};

/* pt.360 — "books closed through <month>": the month is fully paid via payroll (nothing to settle / correct). */
export type BooksClosed = {
  closed: true; through_year: number; through_month: number; through_label: string;
  message: string; employee_note: string; note?: string | null; set_by?: string; set_by_name?: string | null; set_at?: string;
};

/* pt.358/359 — one 3-way check (Staff Card ↔ Audit ↔ Payout) shared by the panel and "Mark PAID". */
export function useReconcile(year: number, month: number, employeeId?: string) {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<ReconResult | null>(null);
  const [err, setErr] = useState('');
  const [forKey, setForKey] = useState('');
  const key = `${year}-${month}`;

  const run = useCallback(async (): Promise<ReconResult | null> => {
    if (!employeeId) return null;
    setBusy(true); setErr(''); setRes(null);
    try {
      const r = await api.get('/incentive-pool/reconciliation', { params: { year, month, employee_id: employeeId } });
      setRes(r.data); setForKey(key);
      return r.data as ReconResult;
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e?.message || 'Could not reconcile');
      return null;
    } finally { setBusy(false); }
  }, [year, month, employeeId, key]);

  return { busy, res, err, stale: !!res && forKey !== key, run };
}

export type ReconcileController = ReturnType<typeof useReconcile>;

/* Text for the "Mark PAID" confirm — warn-only (user choice): never blocks, says what was found. */
export function reconcileWarning(r: ReconResult | null): { ok: boolean; text: string } {
  if (!r) return { ok: false, text: 'The 3-way check could not run — you can still mark PAID, but please re-check afterwards.' };
  if (r.books_closed) return { ok: true, text: `🔒 ${r.books_closed.message}` };
  const capped = r.open_capped_bills?.count || 0;
  const parts: string[] = [];
  if (r.mismatch_count > 0) parts.push(`${r.mismatch_count} seller${r.mismatch_count === 1 ? '' : 's'} differ between Staff Card / Audit / Payout`);
  if (capped > 0) parts.push(`${capped} capped bill${capped === 1 ? '' : 's'} still under review (GP not counted anywhere)`);
  if (!parts.length) return { ok: true, text: `✓ 3-way check clean — ${r.checked_count} sellers match on Staff Card, Audit and Payout.` };
  return { ok: false, text: `⚠ ${parts.join(' · ')}. Nothing is blocked — see the panel above for details.` };
}
