// pt.508 — Approval Speed: how long store tickets wait at the store manager and store director steps, slowest first.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Step = { name?: string; state?: string; hours: number } | null;
type Row = { ticket_id: string; title?: string; store: string; type_name?: string; raised_by?: string; created_at: string; status: string; manager: Step; director: Step; total_hours: number; waiting_at?: string | null };
type StoreRow = { store: string; tickets: number; avg_manager_hours: number | null; avg_director_hours: number | null; waiting_now: number; oldest_waiting_hours: number };
type Data = { days: number; totals: { tickets: number; avg_manager_hours: number | null; avg_director_hours: number | null; waiting_now: number }; stores: StoreRow[]; tickets: Row[] };

const PERIODS = [7, 30, 90];

const fmtHours = (h?: number | null) => {
  if (h === null || h === undefined) return '—';
  if (h < 1) return 'under 1 h';
  if (h < 24) return `${Math.round(h)} h`;
  const d = Math.floor(h / 24);
  const r = Math.round(h - d * 24);
  return r ? `${d} d ${r} h` : `${d} d`;
};

const tone = (h?: number | null) => (h === null || h === undefined ? Colors.textSecondary : h >= 48 ? '#B91C1C' : h >= 24 ? '#B45309' : '#0F766E');

function StepChip({ label, step, id }: { label: string; step: Step; id: string }) {
  if (!step) return null;
  const waiting = step.state === 'waiting';
  const icon = waiting ? 'hourglass-outline' : step.state === 'rejected' ? 'close-circle-outline' : 'checkmark-circle-outline';
  return (
    <View style={[s.chip, { borderColor: tone(step.hours) + '55', backgroundColor: tone(step.hours) + '12' }]} testID={id}>
      <Ionicons name={icon as any} size={13} color={tone(step.hours)} />
      <Text style={[s.chipText, { color: tone(step.hours) }]} numberOfLines={1}>
        {label} · {(step.name || '').split(' ')[0]} · {fmtHours(step.hours)}{waiting ? ' so far' : ''}
      </Text>
    </View>
  );
}

function Stat({ label, value, id }: { label: string; value: string; id: string }) {
  return (
    <View style={s.stat} testID={id}>
      <Text style={s.statValue}>{value}</Text>
      <Text style={s.statLabel}>{label}</Text>
    </View>
  );
}

export default function ApprovalSpeedScreen() {
  const router = useRouter();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (d: number) => {
    setError('');
    try {
      const r = await api.get(`/helpdesk/approval-speed?days=${d}`);
      setData(r.data);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not load approval speed');
      setData(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { setLoading(true); load(days); }, [days, load]);

  return (
    <SafeAreaView style={s.container} testID="approval-speed-screen">
      <View style={s.header}>
        <BackButton />
        <Text style={s.headerTitle}>Approval speed</Text>
        <View style={{ width: 40 }} />
      </View>
      <View style={s.periods}>
        {PERIODS.map((p) => (
          <TouchableOpacity key={p} onPress={() => setDays(p)} style={[s.period, days === p && s.periodOn]} testID={`speed-days-${p}`}>
            <Text style={[s.periodText, days === p && s.periodTextOn]}>{p} days</Text>
          </TouchableOpacity>
        ))}
      </View>
      {loading ? (
        <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} />
      ) : error ? (
        <Text style={s.error} testID="speed-error">{error}</Text>
      ) : data ? (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(days); }} />}>
          <Text style={s.lead}>Store tickets raised in the last {data.days} days — how long they waited for the store manager and the store director.</Text>
          <View style={s.stats}>
            <Stat label="Avg at manager" value={fmtHours(data.totals.avg_manager_hours)} id="speed-avg-manager" />
            <Stat label="Avg at director" value={fmtHours(data.totals.avg_director_hours)} id="speed-avg-director" />
            <Stat label="Waiting now" value={String(data.totals.waiting_now)} id="speed-waiting-now" />
          </View>
          {data.stores.length > 1 && (
            <View style={s.card} testID="speed-stores">
              <Text style={s.cardTitle}>By store</Text>
              {data.stores.map((st) => (
                <View key={st.store} style={s.storeRow} testID={`speed-store-${st.store}`}>
                  <Text style={s.storeName} numberOfLines={1}>{st.store}</Text>
                  <Text style={[s.storeCell, { color: tone(st.avg_manager_hours) }]}>{fmtHours(st.avg_manager_hours)}</Text>
                  <Text style={[s.storeCell, { color: tone(st.avg_director_hours) }]}>{fmtHours(st.avg_director_hours)}</Text>
                  <Text style={s.storeCount}>{st.waiting_now ? `${st.waiting_now} waiting` : `${st.tickets}`}</Text>
                </View>
              ))}
              <Text style={s.legend}>Store · avg at manager · avg at director · waiting now (or tickets)</Text>
            </View>
          )}
          <Text style={s.sectionTitle}>Slowest first</Text>
          {data.tickets.length === 0 ? (
            <Text style={s.empty} testID="speed-empty">No store tickets needed approval in this period.</Text>
          ) : data.tickets.map((t, i) => (
            <TouchableOpacity key={t.ticket_id} style={s.ticket} onPress={() => router.push(`/tickets/${t.ticket_id}`)} testID={`speed-ticket-${i}`}>
              <View style={s.ticketTop}>
                <Text style={s.ticketId}>{t.ticket_id} · {t.store}</Text>
                <Text style={[s.total, { color: tone(t.total_hours) }]} testID={`speed-ticket-total-${i}`}>{fmtHours(t.total_hours)}</Text>
              </View>
              <Text style={s.ticketTitle} numberOfLines={1}>{t.title}</Text>
              <Text style={s.meta} numberOfLines={1}>{t.type_name} · raised by {t.raised_by}</Text>
              <View style={s.chips}>
                <StepChip label="Manager" step={t.manager} id={`speed-ticket-${i}-manager`} />
                <StepChip label="Director" step={t.director} id={`speed-ticket-${i}-director`} />
              </View>
            </TouchableOpacity>
          ))}
        </ScrollView>
      ) : null}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  periods: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingBottom: 4 },
  period: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  periodOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  periodText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  periodTextOn: { color: '#fff' },
  lead: { fontSize: 13, color: Colors.textSecondary, marginBottom: 12 },
  stats: { flexDirection: 'row', gap: 8, marginBottom: 14 },
  stat: { flex: 1, backgroundColor: '#fff', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border },
  statValue: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  statLabel: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border, marginBottom: 14 },
  cardTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 6 },
  storeRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  storeName: { flex: 1.4, fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  storeCell: { flex: 1, fontSize: 12.5, fontWeight: '700' },
  storeCount: { flex: 1, fontSize: 12, color: Colors.textSecondary, textAlign: 'right' },
  legend: { fontSize: 11, color: Colors.textSecondary, marginTop: 6 },
  sectionTitle: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  empty: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 20 },
  error: { margin: 24, fontSize: 14, color: '#B91C1C', textAlign: 'center' },
  ticket: { backgroundColor: '#fff', borderRadius: 14, padding: 12, borderWidth: 1, borderColor: Colors.border, marginBottom: 10 },
  ticketTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  ticketId: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  total: { fontSize: 14, fontWeight: '800' },
  ticketTitle: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginTop: 4 },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: 4, paddingHorizontal: 8, borderRadius: 999, borderWidth: 1 },
  chipText: { fontSize: 11.5, fontWeight: '700' },
});
