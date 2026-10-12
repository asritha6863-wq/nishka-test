import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Aed } from '../Aed';

type Row = {
  employee_id: string; name: string; branch: string; issues: string[];
  card_gp: number; audit_gp: number; payout_gp: number;
  card_ach: number; audit_ach: number; payout_ach: number;
  card_direct: number; audit_direct: number; payout_direct: number;
};
type Missing = { employee_id: string; name: string; branch: string; missing_from: string[] };
type Result = {
  reconciled: boolean; checked_count: number; mismatch_count: number; period_label: string; scope: string | string[];
  payout_matched_direct_total: number; audit_matched_direct_total: number; card_matched_direct_total: number;
  mismatches: Row[]; missing: Missing[];
  open_capped_bills: { count: number; excluded_gp: number; by_branch: Record<string, { count: number; excluded_gp: number }> };
};

const SRC: Record<string, string> = { staff_card: 'Staff Card', audit: 'Audit', payout: 'Payout Sheet' };
const money = (v: number) => Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/* pt.358 — one-tap 3-way check (Staff Card ↔ Incentive Audit ↔ Payout Sheet). Warn-only. */
export function ReconcilePanel({ year, month, employeeId }: { year: number; month: number; employeeId?: string }) {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState('');
  const [showMissing, setShowMissing] = useState(false);
  const [forKey, setForKey] = useState('');
  const key = `${year}-${month}`;

  const run = async () => {
    if (!employeeId) return;
    setBusy(true); setErr(''); setRes(null);
    try {
      const r = await api.get('/incentive-pool/reconciliation', { params: { year, month, employee_id: employeeId } });
      setRes(r.data); setForKey(key);
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e?.message || 'Could not reconcile');
    } finally { setBusy(false); }
  };
  const stale = !!res && forKey !== key;
  const ok = !!res && res.reconciled;
  const capped = res?.open_capped_bills;

  return (
    <View style={s.wrap} testID="reconcile-panel">
      <View style={s.head}>
        <View style={{ flex: 1 }}>
          <Text style={s.title}>3-way check before payout</Text>
          <Text style={s.sub}>Staff Card · Incentive Audit · Payout Sheet — GP, achievement % and direct incentive</Text>
        </View>
        <TouchableOpacity onPress={run} disabled={busy} style={[s.btn, busy && { opacity: 0.5 }]} testID="reconcile-now-btn">
          {busy ? <ActivityIndicator size="small" color="#FFF" /> : <Ionicons name="git-compare-outline" size={14} color="#FFF" />}
          <Text style={s.btnText}>{busy ? 'Checking…' : res ? 'Re-check' : 'Reconcile now'}</Text>
        </TouchableOpacity>
      </View>
      {busy && <Text style={s.busyHint} testID="reconcile-busy">Recomputing all three surfaces — about 15 seconds…</Text>}
      {!!err && <Text style={s.err} testID="reconcile-error">{err}</Text>}
      {res && !busy && (
        <View style={[s.result, ok ? s.resultOk : s.resultWarn]} testID={ok ? 'reconcile-ok' : 'reconcile-warn'}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <Ionicons name={ok ? 'checkmark-circle' : 'warning'} size={18} color={ok ? '#065F46' : '#92400E'} />
            <Text style={[s.resultTitle, { color: ok ? '#065F46' : '#92400E' }]} testID="reconcile-headline">
              {ok ? `Reconciled — ${res.checked_count} sellers match on all three` : `${res.mismatch_count} mismatch${res.mismatch_count === 1 ? '' : 'es'} — review before releasing`}
            </Text>
          </View>
          {stale && <Text style={s.stale}>Result is for {res.period_label} — tap Re-check for the selected month.</Text>}
          <View style={s.totals}>
            {[['Staff Card', res.card_matched_direct_total], ['Audit', res.audit_matched_direct_total], ['Payout', res.payout_matched_direct_total]].map(([l, v]) => (
              <View key={String(l)} style={s.total}>
                <Text style={s.totalLbl}>{l as string}</Text>
                <Aed amount={v as number} size={11} bold color="#1F2937" format={money} />
              </View>
            ))}
          </View>
          {res.mismatches.map(r => (
            <View key={r.employee_id} style={s.mm} testID={`reconcile-mismatch-${r.employee_id}`}>
              <Text style={s.mmName}>{r.name} <Text style={s.meta}>({r.employee_id}) · {r.branch}</Text></Text>
              <Text style={s.mmIssue}>Differs on: {r.issues.join(', ')}</Text>
              <View style={s.mmGrid}>
                <Text style={s.mmCell}>Card {money(r.card_direct)}</Text>
                <Text style={s.mmCell}>Audit {money(r.audit_direct)}</Text>
                <Text style={s.mmCell}>Payout {money(r.payout_direct)}</Text>
              </View>
              {r.issues.includes('gp') && <Text style={s.meta}>GP {money(r.card_gp)} / {money(r.audit_gp)} / {money(r.payout_gp)}</Text>}
              {r.issues.includes('achievement') && <Text style={s.meta}>Achievement {r.card_ach}% / {r.audit_ach}% / {r.payout_ach}%</Text>}
            </View>
          ))}
          {!!capped && capped.count > 0 && (
            <View style={s.capped} testID="reconcile-capped">
              <Ionicons name="alert-circle" size={14} color="#92400E" />
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap' }}>
                  <Text style={s.cappedText}>{capped.count} capped {capped.count === 1 ? 'bill' : 'bills'} still under review · </Text>
                  <Aed amount={capped.excluded_gp} size={11} bold color="#78350F" format={money} />
                  <Text style={s.cappedText}> GP not counted on any surface</Text>
                </View>
                <Text style={s.cappedText}>
                  {Object.entries(capped.by_branch).map(([b, v]) => `${b} ${v.count}`).join(', ')} — review in portal Sales Analysis → Profit warnings before payout.
                </Text>
              </View>
            </View>
          )}
          {res.missing.length > 0 && (
            <TouchableOpacity onPress={() => setShowMissing(m => !m)} style={s.missingToggle} testID="reconcile-missing-toggle">
              <Ionicons name="information-circle-outline" size={13} color="#4B5563" />
              <Text style={s.missingText}>{res.missing.length} present in only some sources (info) {showMissing ? '▴' : '▾'}</Text>
            </TouchableOpacity>
          )}
          {showMissing && res.missing.map(m => (
            <Text key={m.employee_id} style={s.meta} testID={`reconcile-missing-${m.employee_id}`}>
              {m.name} ({m.employee_id}) · {m.branch} — not in {m.missing_from.map(x => SRC[x] || x).join(', ')}
            </Text>
          ))}
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { marginHorizontal: 12, marginTop: 8, backgroundColor: '#FFF', borderRadius: 12, borderWidth: 1, borderColor: '#E5E7EB', padding: 12, gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  title: { fontSize: 13, fontWeight: '800', color: '#111827' },
  sub: { fontSize: 10, color: '#6B7280', marginTop: 2 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#1E3A8A', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 8 },
  btnText: { color: '#FFF', fontSize: 11, fontWeight: '800' },
  busyHint: { fontSize: 10, color: '#6B7280' },
  err: { fontSize: 11, color: '#B91C1C', fontWeight: '600' },
  result: { borderRadius: 10, borderWidth: 1, padding: 10, gap: 8 },
  resultOk: { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' },
  resultWarn: { backgroundColor: '#FFFBEB', borderColor: '#FCD34D' },
  resultTitle: { fontSize: 13, fontWeight: '800', flex: 1 },
  stale: { fontSize: 10, color: '#92400E', fontWeight: '600' },
  totals: { flexDirection: 'row', gap: 8, flexWrap: 'wrap' },
  total: { flex: 1, minWidth: 90, backgroundColor: 'rgba(255,255,255,0.7)', borderRadius: 8, padding: 6 },
  totalLbl: { fontSize: 9, color: '#6B7280', fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.4 },
  mm: { backgroundColor: '#FFF', borderRadius: 8, borderWidth: 1, borderColor: '#FDE68A', padding: 8, gap: 3 },
  mmName: { fontSize: 12, fontWeight: '800', color: '#111827' },
  mmIssue: { fontSize: 10, color: '#92400E', fontWeight: '700' },
  mmGrid: { flexDirection: 'row', gap: 10, flexWrap: 'wrap' },
  mmCell: { fontSize: 11, color: '#1F2937', fontWeight: '600' },
  meta: { fontSize: 10, color: '#6B7280', fontWeight: '500' },
  capped: { flexDirection: 'row', gap: 6, alignItems: 'flex-start', backgroundColor: '#FFF', borderRadius: 8, borderWidth: 1, borderColor: '#FDE68A', padding: 8 },
  cappedText: { fontSize: 11, color: '#78350F', lineHeight: 16 },
  missingToggle: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  missingText: { fontSize: 11, color: '#4B5563', fontWeight: '600' },
});

export default ReconcilePanel;
