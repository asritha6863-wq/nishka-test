import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Aed } from '../../components/Aed';
import { ProfitWarningRow, type FlagRow } from '../../components/sales/ProfitWarningRow';
import { confirmDialog, showAlert } from '../../utils/dialog';

const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const money = (v: number) => Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
type Data = {
  label: string; year: number; month: number; batch_id?: string | null; cap_pct: number;
  counts: { total: number; open: number; accepted: number; reclaimed: number; excluded_profit: number };
  by_branch: Record<string, { count: number; excluded_gp: number }>; rows: FlagRow[];
  viewer: { scope: string | string[]; can_accept_any: boolean; view_only: boolean };
};

/* pt.359 — Profit warnings (capped bills) for directors / Finance / HR, opened from the alert or the Incentive Audit. */
export default function ProfitWarningsPage() {
  const router = useRouter();
  const p = useLocalSearchParams<{ year?: string; month?: string; ref?: string; row?: string }>();
  const now = new Date();
  // ref from the in-app alert: "YYYY-MM" (pre-payout reminder), an upload id, or "row:<fingerprint>" (nudge)
  const ref = typeof p.ref === 'string' ? p.ref : '';
  const refMonth = /^\d{4}-\d{2}$/.test(ref) ? ref : '';
  const rowFp = (typeof p.row === 'string' && p.row) || (ref.startsWith('row:') ? ref.slice(4) : '');
  const batchId = ref && !refMonth && !ref.startsWith('row:') ? ref : '';
  const [year, setYear] = useState(Number(p.year) || (refMonth ? Number(refMonth.slice(0, 4)) : now.getFullYear()));
  const [month, setMonth] = useState(Number(p.month) || (refMonth ? Number(refMonth.slice(5, 7)) : now.getMonth() + 1));
  const [data, setData] = useState<Data | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [err, setErr] = useState('');
  const [filter, setFilter] = useState<'open' | 'all'>('open');
  const [busyFp, setBusyFp] = useState('');
  const [mode, setMode] = useState<'month' | 'batch' | 'row'>(rowFp ? 'row' : batchId ? 'batch' : 'month');

  const load = useCallback(async () => {
    try {
      setErr('');
      const params: any = mode === 'row' ? { row: rowFp } : mode === 'batch' ? { batch_id: batchId } : { year, month };
      const r = await api.get('/gp-flags/review', { params });
      setData(r.data);
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e?.message || 'Could not load');
    } finally { setLoading(false); setRefreshing(false); }
  }, [mode, rowFp, batchId, year, month]);
  useEffect(() => { load(); }, [load]);

  const adjustMonth = (d: number) => {
    setMode('month');
    let m = month + d, y = year;
    if (m < 1) { m = 12; y -= 1; } if (m > 12) { m = 1; y += 1; }
    setMonth(m); setYear(y);
  };

  const accept = async (r: FlagRow) => {
    const ok = await confirmDialog('Count full profit?', `${r.invoice_no} (${r.branch}) — GP ${money(r.gp_used)} (${Number(r.gp_pct || 0).toFixed(1)}% of the sale) will count in ALL GP reports and in ${r.sales_person}'s incentive.`, 'Count full profit');
    if (!ok) return;
    setBusyFp(r.row_fingerprint);
    try { await api.post(`/gp-flags/review/${r.row_fingerprint}/accept`, { trusted: true }); await load(); }
    catch (e: any) { showAlert('Could not accept', e?.response?.data?.detail || e?.message || 'Failed'); }
    finally { setBusyFp(''); }
  };
  const undo = async (r: FlagRow) => {
    if (!(await confirmDialog('Undo?', `${r.invoice_no} will be capped again by the implausible-GP guard.`, 'Undo'))) return;
    setBusyFp(r.row_fingerprint);
    try { await api.post(`/gp-flags/review/${r.row_fingerprint}/accept`, { trusted: false }); await load(); }
    catch (e: any) { showAlert('Could not undo', e?.response?.data?.detail || e?.message || 'Failed'); }
    finally { setBusyFp(''); }
  };
  const nudge = async (r: FlagRow) => {
    if (!(await confirmDialog('Ask Finance to count this bill?', `Tharique / Javeed / Finance get a WhatsApp + in-app note with a one-tap "Count full profit" link for ${r.invoice_no}.`, 'Send'))) return;
    setBusyFp(r.row_fingerprint);
    try {
      const res = await api.post(`/gp-flags/review/${r.row_fingerprint}/nudge`, {});
      showAlert('Sent', `Asked ${res.data?.recipients?.map((x: any) => x.name?.split(' ')[0]).join(', ') || 'Finance'} to review ${r.invoice_no}.`);
      await load();
    } catch (e: any) { showAlert('Not sent', e?.response?.data?.detail || e?.message || 'Failed'); }
    finally { setBusyFp(''); }
  };

  const rows = (data?.rows || []).filter(r => filter === 'all' || r.status === 'capped');
  const c = data?.counts;
  const scopeText = !data ? '' : data.viewer.scope === 'all' ? 'All stores' : (data.viewer.scope as string[]).join(', ');

  return (
    <SafeAreaView style={s.container} edges={['top']}>
      <View style={s.header}>
        <BackButton onPress={() => router.back()} />
        <View style={{ flex: 1 }}>
          <Text style={s.title} testID="pw-title">Profit warnings</Text>
          <Text style={s.subtitle}>Capped bills — not counted in GP or incentives until reviewed{data ? ` · cap ${data.cap_pct}%` : ''}</Text>
        </View>
      </View>
      <View style={s.filterRow}>
        <TouchableOpacity onPress={() => adjustMonth(-1)} style={s.navBtn} testID="pw-prev-month"><Ionicons name="chevron-back" size={18} color={Colors.textPrimary} /></TouchableOpacity>
        <Text style={s.monthLabel} testID="pw-period">{mode === 'month' ? `${MONTHS[month - 1]} ${year}` : (data?.label || '…')}</Text>
        <TouchableOpacity onPress={() => adjustMonth(1)} style={s.navBtn} testID="pw-next-month"><Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} /></TouchableOpacity>
      </View>
      <ScrollView style={{ flex: 1 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {loading ? (
          <View style={s.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
        ) : err ? (
          <View style={s.center}><Text style={s.err} testID="pw-error">{err}</Text></View>
        ) : data && (
          <>
            <View style={s.summary} testID="pw-summary">
              <View style={[s.sumCard, { backgroundColor: c!.open ? '#FEF3C7' : '#D1FAE5', borderColor: c!.open ? '#FDE68A' : '#A7F3D0' }]}>
                <Text style={s.sumLbl}>Capped — under review</Text>
                <Text style={[s.sumVal, { color: c!.open ? '#92400E' : '#065F46' }]} testID="pw-open-count">{c!.open}</Text>
                <View style={{ flexDirection: 'row', alignItems: 'center' }}><Aed amount={c!.excluded_profit} size={11} bold color={c!.open ? '#92400E' : '#065F46'} format={money} /><Text style={s.sumHint}> GP not counted</Text></View>
              </View>
              <View style={[s.sumCard, { backgroundColor: '#EFF6FF', borderColor: '#BFDBFE' }]}>
                <Text style={s.sumLbl}>Reviewed</Text>
                <Text style={[s.sumVal, { color: '#1E40AF' }]}>{c!.accepted + c!.reclaimed}</Text>
                <Text style={s.sumHint}>{c!.accepted} accepted · {c!.reclaimed} reclaimed</Text>
              </View>
            </View>
            <View style={s.scopeRow}>
              <Ionicons name={data.viewer.view_only ? 'eye-outline' : 'shield-checkmark-outline'} size={13} color="#6B7280" />
              <Text style={s.scopeText} testID="pw-scope">
                {scopeText}{data.viewer.view_only ? ' · view only — tap "Ask Finance to count" to nudge Tharique / Javeed / Finance' : data.viewer.scope === 'all' ? ' · you can accept any bill' : ' · you can accept bills in your stores; others go to Finance'}
              </Text>
            </View>
            <View style={s.chips}>
              {(['open', 'all'] as const).map(f => (
                <TouchableOpacity key={f} onPress={() => setFilter(f)} style={[s.chip, filter === f && s.chipOn]} testID={`pw-filter-${f}`}>
                  <Text style={[s.chipText, filter === f && s.chipTextOn]}>{f === 'open' ? `Capped (${c!.open})` : `All (${c!.total})`}</Text>
                </TouchableOpacity>
              ))}
              {mode !== 'month' && (
                <TouchableOpacity onPress={() => setMode('month')} style={s.chip} testID="pw-mode-month"><Text style={s.chipText}>Show whole month</Text></TouchableOpacity>
              )}
            </View>
            {rows.length === 0 ? (
              <View style={s.center} testID="pw-empty">
                <Ionicons name="checkmark-circle" size={44} color="#10B981" />
                <Text style={s.emptyText}>{filter === 'open' ? 'No capped bills — every surface counts the full GP' : 'Nothing flagged'}</Text>
              </View>
            ) : rows.map(r => (
              <ProfitWarningRow key={r.row_fingerprint} r={r} busy={busyFp === r.row_fingerprint} highlight={!!rowFp && r.row_fingerprint === rowFp}
                onAccept={accept} onUndo={undo} onNudge={nudge} />
            ))}
            <View style={{ height: 32 }} />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 10 },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  subtitle: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  filterRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 12, paddingVertical: 6 },
  navBtn: { padding: 6, borderRadius: 8, backgroundColor: '#FFF', borderWidth: 1, borderColor: Colors.border },
  monthLabel: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary, minWidth: 150, textAlign: 'center' },
  center: { alignItems: 'center', justifyContent: 'center', padding: 36, gap: 8 },
  err: { color: '#B91C1C', fontWeight: '600' },
  summary: { flexDirection: 'row', gap: 8, paddingHorizontal: 12, marginTop: 6 },
  sumCard: { flex: 1, borderRadius: 12, borderWidth: 1, padding: 12, gap: 2 },
  sumLbl: { fontSize: 10, fontWeight: '700', color: '#6B7280', textTransform: 'uppercase', letterSpacing: 0.4 },
  sumVal: { fontSize: 24, fontWeight: '900' },
  sumHint: { fontSize: 10, color: '#6B7280' },
  scopeRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, paddingHorizontal: 14, marginTop: 10 },
  scopeText: { flex: 1, fontSize: 11, color: '#6B7280', lineHeight: 15 },
  chips: { flexDirection: 'row', gap: 6, paddingHorizontal: 12, marginTop: 10, flexWrap: 'wrap' },
  chip: { borderRadius: 999, borderWidth: 1, borderColor: '#D1D5DB', backgroundColor: '#FFF', paddingHorizontal: 12, paddingVertical: 6 },
  chipOn: { backgroundColor: '#1F2937', borderColor: '#1F2937' },
  chipText: { fontSize: 11, fontWeight: '700', color: '#374151' },
  chipTextOn: { color: '#FFF' },
  emptyText: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
});
