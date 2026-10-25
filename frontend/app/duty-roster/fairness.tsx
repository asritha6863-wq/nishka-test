import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';

// pt.422 — store fairness leaderboard: who carries the most evening shifts (vs the store average) before the manager plans the next week
type Row = { employee_id: string; name: string; designation?: string; duty_days: number; off: number; leave: number; evening: number; morning: number; full: number; evening_share: number; morning_share: number; full_share: number; evening_diff: number; flag: 'high' | 'above' | null };
type Board = { branch: string; period: string; rosters: { roster_id: string; status: string; date_from: string }[]; includes_draft: boolean; shifts: { shift_id: string; name: string; kind: string }[]; avg: { evening: number; morning: number; full: number }; rows: Row[]; flagged: number; above: number; high_from: number };
const PERIODS: [string, string, string][] = [['4w', 'Last 4 weeks + draft', 'last 4 published weeks plus the current draft'], ['month', 'This month', 'published rosters in this calendar month'], ['8w', 'Last 8 weeks', 'last 8 published weeks']];
const pct = (x: number) => `${Math.round(x * 100)}%`;
const pts = (x: number) => `${x > 0 ? '+' : ''}${Math.round(x * 100)}`;

export default function FairnessBoard() {
  const { branch } = useLocalSearchParams<{ branch: string }>();
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id || '';
  const [period, setPeriod] = useState('4w');
  const [data, setData] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    if (!eid || !branch) return;
    try { setData((await api.get('/duty-roster/fairness', { params: { employee_id: eid, branch, period } })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); }
  }, [eid, branch, period]);
  useEffect(() => { setData(null); load(); }, [load]);
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const withDuty = data ? data.rows.filter((r) => r.duty_days > 0) : [];

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="dr-fair-back" />
        <View style={{ flex: 1, alignItems: 'center' }}><Text style={styles.headerTitle}>Fairness · {branch}</Text><Text style={styles.headerSub}>evening share per person vs the store</Text></View>
        <View style={{ width: 26 }} />
      </View>
      {err ? <View style={styles.center} testID="dr-fair-denied"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={styles.emptyTitle}>{err}</Text></View> : (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
          <View style={styles.chips}>{PERIODS.map(([k, lbl]) => <TouchableOpacity key={k} onPress={() => setPeriod(k)} style={[styles.chip, period === k && styles.chipOn]} testID={`dr-fair-period-${k}`}><Text style={[styles.chipText, period === k && { color: '#fff' }]}>{lbl}</Text></TouchableOpacity>)}</View>
          {!data ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 24 }} /> : (
            <>
              <View style={styles.card} testID="dr-fair-summary">
                <Text style={styles.info}>{data.rosters.length ? `${data.rosters.length} roster${data.rosters.length === 1 ? '' : 's'} (${PERIODS.find((p) => p[0] === period)?.[2]}${data.includes_draft ? ', draft included' : ''})` : `No roster in this period yet (${PERIODS.find((p) => p[0] === period)?.[2]}).`}</Text>
                {data.rosters.length > 0 && (
                  <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
                    <View style={styles.stat}><Text style={[styles.big, { color: '#1E293B' }]} testID="dr-fair-avg">{pct(data.avg.evening)}</Text><Text style={styles.sub}>store evening share</Text></View>
                    <View style={styles.stat}><Text style={[styles.big, { color: data.flagged ? '#B91C1C' : '#047857' }]} testID="dr-fair-flagged">{data.flagged}</Text><Text style={styles.sub}>{Math.round(data.high_from * 100)}+ pts above</Text></View>
                    <View style={styles.stat}><Text style={[styles.big, { color: data.above ? '#B45309' : '#047857' }]} testID="dr-fair-above">{data.above}</Text><Text style={styles.sub}>above average</Text></View>
                  </View>
                )}
              </View>
              {withDuty.map((r, i) => (
                <View key={r.employee_id} style={[styles.card, r.flag === 'high' && styles.cardHigh, r.flag === 'above' && styles.cardAbove]} testID={`dr-fair-row-${r.employee_id}`}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <Text style={styles.rank}>{i + 1}</Text>
                    <View style={{ flex: 1 }}><Text style={styles.name}>{r.name}</Text><Text style={styles.sub}>{r.duty_days} duties · {r.evening} evening · {r.morning} morning{r.full ? ` · ${r.full} full day` : ''} · {r.off} off{r.leave ? ` · ${r.leave} leave` : ''}</Text></View>
                    <View style={{ alignItems: 'flex-end' }}>
                      <Text style={[styles.big, { color: r.flag === 'high' ? '#B91C1C' : r.flag === 'above' ? '#B45309' : '#047857' }]} testID={`dr-fair-share-${r.employee_id}`}>{pct(r.evening_share)}</Text>
                      <Text style={[styles.sub, { fontWeight: '800', color: r.flag ? (r.flag === 'high' ? '#B91C1C' : '#B45309') : '#64748B' }]} testID={`dr-fair-flag-${r.employee_id}`}>{r.flag === 'high' ? `${pts(r.evening_diff)} pts · too many evenings` : r.flag === 'above' ? `${pts(r.evening_diff)} pts above avg` : r.evening_diff < -0.005 ? `${pts(r.evening_diff)} pts` : 'on average'}</Text>
                    </View>
                  </View>
                  <View style={styles.track}><View style={[styles.fill, { width: `${Math.round(r.evening_share * 100)}%`, backgroundColor: r.flag === 'high' ? '#DC2626' : r.flag === 'above' ? '#F59E0B' : '#2563EB' }]} /><View style={[styles.marker, { left: `${Math.round(data.avg.evening * 100)}%` }]} /></View>
                </View>
              ))}
              {data.rosters.length > 0 && withDuty.length === 0 && <Text style={styles.sub}>Nobody has a duty in this period yet.</Text>}
              {data.rows.length > withDuty.length && <Text style={[styles.sub, { marginTop: 8 }]} testID="dr-fair-noduty">{data.rows.length - withDuty.length} staff without any duty in this period are not ranked.</Text>}
              <Text style={styles.legend}>Evening = shifts starting 13:00 or later ({data.shifts.filter((s) => s.kind === 'evening').map((s) => s.name).join(', ') || '—'}). Bar = share of the person's duties · line = store average. Red from {Math.round(data.high_from * 100)} points above the average, amber for anyone above it. Use "Suggest a plan" in the draft to even it out.</Text>
            </>
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: '#64748B', marginTop: 1 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  emptyTitle: { fontSize: 15, fontWeight: '700', color: '#334155', marginTop: 10, textAlign: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 12 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 8 },
  cardHigh: { backgroundColor: '#FEF2F2', borderColor: '#FECACA' },
  cardAbove: { backgroundColor: '#FFFBEB', borderColor: '#FDE68A' },
  stat: { flex: 1, alignItems: 'center' },
  info: { fontSize: 12.5, color: '#475569', lineHeight: 18 },
  rank: { width: 22, fontSize: 13, fontWeight: '800', color: '#94A3B8' },
  name: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 11.5, color: '#64748B', marginTop: 2 },
  big: { fontSize: 20, fontWeight: '800' },
  track: { height: 8, borderRadius: 4, backgroundColor: '#F1F5F9', marginTop: 10, overflow: 'visible' },
  fill: { height: 8, borderRadius: 4 },
  marker: { position: 'absolute', top: -3, width: 2, height: 14, backgroundColor: '#1E293B', borderRadius: 1 },
  legend: { fontSize: 10.5, color: '#94A3B8', marginTop: 10, lineHeight: 14 },
});
