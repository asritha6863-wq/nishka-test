/** pt.329 — Store scorecard with month-on-month trend (▲ / ▼ vs the previous month) for the Escalation Board. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Trend = { prev: number | null; delta: number; dir: 'up' | 'down' | 'same'; good: boolean | null } | null;
type Row = { store_id: string; store: string; raised: number; emergency: number; resolved: number; avg_res_h: number | null; within_sla_pct: number | null; reopens: number; confirmed: number; timeouts: number; escalations: number; repeat_alerts: number; open_now: number; sla_breached_now: number; avg_rating: number | null; rated: number; low_ratings: number; trend?: Record<string, Trend> };

const GOOD = '#34D399', BAD = '#F87171', SAME = '#9CA3AF';
const shiftMonth = (ym: string, d: number) => { const [y, m] = ym.split('-').map(Number); const t = new Date(Date.UTC(y, m - 1 + d, 1)); return `${t.getUTCFullYear()}-${String(t.getUTCMonth() + 1).padStart(2, '0')}`; };

export function Delta({ t, unit = '', testID }: { t?: Trend; unit?: string; testID?: string }) {
  if (!t) return null;
  const color = t.good === true ? GOOD : t.good === false ? BAD : SAME;
  const sym = t.dir === 'up' ? '▲' : t.dir === 'down' ? '▼' : '=';
  return <Text style={[styles.delta, { color }]} testID={testID}>{sym}{t.dir !== 'same' ? ` ${Math.abs(t.delta)}${unit}` : ''}</Text>;
}

const fmtH = (v: number | null) => (v == null ? '—' : `${v} h`);
const fmtP = (v: number | null) => (v == null ? '—' : `${v}%`);
const fmtR = (v: number | null, n: number) => (v == null ? '—' : `★ ${v}${n ? ` (${n})` : ''}`);

function Metric({ label, value, t, unit, testID, light }: { label: string; value: string | number; t?: Trend; unit?: string; testID: string; light?: boolean }) {
  return (
    <View style={styles.metric} testID={testID}>
      <Text style={[styles.metricV, light && { color: '#fff' }]}>{value} <Delta t={t} unit={unit} /></Text>
      <Text style={[styles.metricL, light && { color: '#CBD5E1' }]}>{label}</Text>
    </View>
  );
}

export function ScorecardPanel({ initialMonth }: { initialMonth?: string }) {
  const [month, setMonth] = useState<string>(initialMonth || '');
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let live = true;
    setLoading(true);
    api.get(`/tickets/escalation/scorecard${month ? `?month=${month}` : ''}`, { timeout: 20000 })
      .then((r) => { if (live) { setData(r.data); setErr(''); if (!month) setMonth(r.data.month); } })
      .catch((e) => { if (live) setErr(e?.response?.data?.detail || 'Could not load the scorecard'); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [month]);
  const total: Row | undefined = data?.total;
  const stores: Row[] = data?.stores || [];
  const canNext = !!month && shiftMonth(month, 1) <= new Date().toISOString().slice(0, 7);
  return (
    <View style={styles.wrap} testID="scorecard-panel">
      <View style={styles.head}>
        <Ionicons name="stats-chart-outline" size={16} color={Colors.primary} />
        <Text style={styles.title}>Store scorecard</Text>
        <View style={{ flex: 1 }} />
        <TouchableOpacity onPress={() => month && setMonth(shiftMonth(month, -1))} style={styles.nav} testID="scorecard-prev"><Ionicons name="chevron-back" size={18} color={Colors.textPrimary} /></TouchableOpacity>
        <Text style={styles.month} testID="scorecard-month">{data?.period || month || '…'}</Text>
        <TouchableOpacity onPress={() => canNext && setMonth(shiftMonth(month, 1))} style={[styles.nav, !canNext && { opacity: 0.3 }]} disabled={!canNext} testID="scorecard-next"><Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} /></TouchableOpacity>
      </View>
      {!!data?.prev_period && <Text style={styles.hint} testID="scorecard-vs">▲ ▼ vs {data.prev_period} · green = better, red = worse</Text>}
      {loading && !data ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 12 }} /> : err ? <Text style={styles.err} testID="scorecard-error">{err}</Text> : total && (
        <>
          <View style={styles.totalCard} testID="scorecard-total">
            <Text style={styles.totalTitle}>All stores</Text>
            <View style={styles.metrics}>
              <Metric label="raised" value={total.raised} t={total.trend?.raised} light testID="scorecard-total-raised" />
              <Metric label="resolved" value={total.resolved} t={total.trend?.resolved} light testID="scorecard-total-resolved" />
              <Metric label="avg" value={fmtH(total.avg_res_h)} t={total.trend?.avg_res_h} unit=" h" light testID="scorecard-total-avg" />
              <Metric label="within SLA" value={fmtP(total.within_sla_pct)} t={total.trend?.within_sla_pct} unit=" pts" light testID="scorecard-total-sla" />
              <Metric label="reopens" value={total.reopens} t={total.trend?.reopens} light testID="scorecard-total-reopens" />
              <Metric label="escalations" value={total.escalations} t={total.trend?.escalations} light testID="scorecard-total-esc" />
              <Metric label="repeat alerts" value={total.repeat_alerts} t={total.trend?.repeat_alerts} light testID="scorecard-total-repeat" />
              <Metric label="open now" value={total.open_now} t={total.trend?.open_now} light testID="scorecard-total-open" />
              <Metric label="store rating" value={fmtR(total.avg_rating, total.rated)} t={total.trend?.avg_rating} light testID="scorecard-total-rating" />
            </View>
          </View>
          {stores.length === 0 ? <Text style={styles.hint} testID="scorecard-empty">No helpdesk activity in {data.period}.</Text> : stores.map((r) => (
            <View key={r.store_id} style={styles.storeRow} testID={`scorecard-store-${r.store_id}`}>
              <Text style={styles.storeName}>{r.store}</Text>
              <View style={styles.metrics}>
                <Metric label="raised" value={r.raised} t={r.trend?.raised} testID={`scorecard-${r.store_id}-raised`} />
                <Metric label="resolved" value={r.resolved} t={r.trend?.resolved} testID={`scorecard-${r.store_id}-resolved`} />
                <Metric label="avg" value={fmtH(r.avg_res_h)} t={r.trend?.avg_res_h} unit=" h" testID={`scorecard-${r.store_id}-avg`} />
                <Metric label="SLA" value={fmtP(r.within_sla_pct)} t={r.trend?.within_sla_pct} unit=" pts" testID={`scorecard-${r.store_id}-sla`} />
                <Metric label="reopens" value={r.reopens} t={r.trend?.reopens} testID={`scorecard-${r.store_id}-reopens`} />
                <Metric label="confirmed" value={`${r.confirmed}/${r.confirmed + r.timeouts}`} t={r.trend?.confirm_pct} unit=" pts" testID={`scorecard-${r.store_id}-confirm`} />
                <Metric label={r.low_ratings ? `rating · ${r.low_ratings} low` : 'rating'} value={fmtR(r.avg_rating, r.rated)} t={r.trend?.avg_rating} testID={`scorecard-${r.store_id}-rating`} />
              </View>
            </View>
          ))}
          {!!(data.gone_quiet || []).length && <Text style={styles.hint}>No tickets this month (had some last month): {data.gone_quiet.join(', ')}</Text>}
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 18, marginBottom: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  title: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  nav: { padding: 4 },
  month: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary, minWidth: 110, textAlign: 'center' },
  hint: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginBottom: 8 },
  err: { color: BAD, fontSize: 13 },
  totalCard: { backgroundColor: '#1F2937', borderRadius: 12, padding: 12, marginBottom: 10 },
  totalTitle: { color: '#fff', fontWeight: '800', fontSize: 13, marginBottom: 6 },
  metrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  metric: { minWidth: 70 },
  metricV: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  metricL: { fontSize: 10.5, color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  delta: { fontSize: 11, fontWeight: '800' },
  storeRow: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#F1E8E8', padding: 12, marginBottom: 8 },
  storeName: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary, marginBottom: 6 },
});
