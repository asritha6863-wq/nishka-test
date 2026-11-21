// pt.572 — Weekly Approval Speed Report: how long every approval waited (working time only, 09:00–18:00 UAE, Mon–Sat).
// Javeed (007) and admins see everyone; everyone else sees only their own approvals.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Item = { module: string; module_label: string; ref: string; number: string; title: string; approver_id: string; approver_name: string; hours: number; action: string };
type Person = { employee_id: string; name: string; decided: number; avg_hours: number | null; within_day_pct: number | null; waiting_now: number; slowest: Item | null; oldest_waiting: Item | null };
type Data = { week: string; label: string; work_time: string; scope: string; person: string | null; can_see_all: boolean; prev_week: string; next_week: string | null;
  totals: { decided: number; avg_hours: number | null; waiting_now: number; within_day_pct: number | null } | null; people: Person[]; decisions: Item[]; waiting: Item[] };

export const fmtH = (h?: number | null) => (h === null || h === undefined ? '—' : h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : `${h.toFixed(1)} h`);
const tone = (h?: number | null) => (h === null || h === undefined ? Colors.textSecondary : h >= 18 ? '#B91C1C' : h >= 9 ? '#B45309' : '#0F766E');
const OPEN: Record<string, (ref: string) => string> = {
  helpdesk: (r) => `/tickets/${r}`, request: (r) => `/procurement/${r}`, po: () => '/procurement?tab=approvals', payment: () => '/procurement/payment-board',
};

function Stat({ label, value, id, color }: { label: string; value: string; id: string; color?: string }) {
  return (
    <View style={s.stat} testID={id}>
      <Text style={[s.statValue, color ? { color } : null]}>{value}</Text>
      <Text style={s.statLabel}>{label}</Text>
    </View>
  );
}

function PersonRow({ p, on, onPress }: { p: Person; on: boolean; onPress: () => void }) {
  return (
    <TouchableOpacity style={[s.person, on && s.personOn]} onPress={onPress} testID={`speed-person-${p.employee_id}`}>
      <View style={{ flex: 1 }}>
        <Text style={s.personName} numberOfLines={1}>{p.name}</Text>
        <Text style={s.meta} numberOfLines={1}>{p.decided} decided{p.within_day_pct !== null ? ` · ${p.within_day_pct}% within a working day` : ''}{p.waiting_now ? ` · ${p.waiting_now} waiting now` : ''}</Text>
      </View>
      <Text style={[s.avg, { color: tone(p.avg_hours) }]} testID={`speed-person-avg-${p.employee_id}`}>{fmtH(p.avg_hours)}</Text>
    </TouchableOpacity>
  );
}

function ItemRow({ it, i, kind, onPress }: { it: Item; i: number; kind: string; onPress: () => void }) {
  return (
    <TouchableOpacity style={s.item} onPress={onPress} testID={`speed-${kind}-${i}`}>
      <View style={s.itemTop}>
        <Text style={s.itemNo} numberOfLines={1}>{it.module_label} · {it.number}</Text>
        <Text style={[s.itemHours, { color: tone(it.hours) }]}>{fmtH(it.hours)}{kind === 'waiting' ? ' so far' : ''}</Text>
      </View>
      {!!it.title && <Text style={s.itemTitle} numberOfLines={1}>{it.title}</Text>}
      <Text style={s.meta} numberOfLines={1}>{kind === 'waiting' ? 'Waiting for' : it.action === 'paid' ? 'Paid by' : `${it.action[0].toUpperCase()}${it.action.slice(1)} by`} {it.approver_name}</Text>
    </TouchableOpacity>
  );
}

export default function ApprovalSpeedReport() {
  const router = useRouter();
  const params = useLocalSearchParams<{ week?: string }>();
  const [week, setWeek] = useState<string | undefined>(params.week);
  const [who, setWho] = useState<string | null>(null);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try { setData((await api.get('/approval-speed-report', { params: week ? { week } : {}, timeout: 90000 })).data); }
    catch (e: any) { setError(e?.response?.data?.detail || 'Could not load the report'); setData(null); }
    finally { setLoading(false); setRefreshing(false); }
  }, [week]);
  useEffect(() => { setLoading(true); load(); }, [load]);

  const mine = (it: Item) => !who || it.approver_id === who;
  const decisions = (data?.decisions || []).filter(mine);
  const waiting = (data?.waiting || []).filter(mine);
  const one = data && data.scope === 'person' ? data.people[0] : null;
  return (
    <SafeAreaView style={s.container} testID="speed-report-screen">
      <View style={s.header}>
        <BackButton />
        <Text style={s.headerTitle}>Approval speed report</Text>
        <View style={{ width: 40 }} />
      </View>
      {data && (
        <View style={s.weekBar}>
          <TouchableOpacity onPress={() => { setWho(null); setWeek(data.prev_week); }} style={s.weekBtn} testID="speed-prev-week"><Ionicons name="chevron-back" size={18} color={Colors.textPrimary} /></TouchableOpacity>
          <Text style={s.weekLabel} testID="speed-week-label">Week {data.label}</Text>
          <TouchableOpacity disabled={!data.next_week} onPress={() => { setWho(null); setWeek(data.next_week || undefined); }} style={[s.weekBtn, !data.next_week && { opacity: 0.3 }]} testID="speed-next-week"><Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} /></TouchableOpacity>
        </View>
      )}
      {loading ? <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} />
        : error ? <Text style={s.error} testID="speed-report-error">{error}</Text>
          : data ? (
            <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
              <Text style={s.lead} testID="speed-work-time">Only working time counts — {data.work_time}. Helpdesk approvals, purchase requests, PO sign-offs and payments marked paid by Accounts.</Text>
              {data.totals ? (
                <View style={s.stats}>
                  <Stat label="Decided" value={String(data.totals.decided)} id="speed-total-decided" />
                  <Stat label="Average" value={fmtH(data.totals.avg_hours)} id="speed-total-avg" color={tone(data.totals.avg_hours)} />
                  <Stat label="Within a day" value={data.totals.within_day_pct === null ? '—' : `${data.totals.within_day_pct}%`} id="speed-total-day" />
                  <Stat label="Waiting now" value={String(data.totals.waiting_now)} id="speed-total-waiting" />
                </View>
              ) : (
                <View style={s.stats}>
                  <Stat label="You decided" value={String(one?.decided || 0)} id="speed-my-decided" />
                  <Stat label="Your average" value={fmtH(one?.avg_hours)} id="speed-my-avg" color={tone(one?.avg_hours)} />
                  <Stat label="Waiting for you" value={String(one?.waiting_now || 0)} id="speed-my-waiting" />
                </View>
              )}
              {data.scope === 'all' && data.people.length > 0 && (
                <View style={s.card} testID="speed-people">
                  <Text style={s.cardTitle}>Approvers · slowest average first{who ? ' · tap again to show everyone' : ''}</Text>
                  {data.people.map((p) => <PersonRow key={p.employee_id} p={p} on={who === p.employee_id} onPress={() => setWho(who === p.employee_id ? null : p.employee_id)} />)}
                </View>
              )}
              {waiting.length > 0 && <Text style={s.sectionTitle}>Still waiting now</Text>}
              {waiting.map((it, i) => <ItemRow key={`w-${it.module}-${it.ref}-${it.approver_id}`} it={it} i={i} kind="waiting" onPress={() => router.push(OPEN[it.module](it.ref) as any)} />)}
              <Text style={s.sectionTitle}>Decided this week · slowest first</Text>
              {decisions.length === 0 ? <Text style={s.empty} testID="speed-report-empty">No approvals decided in this week.</Text>
                : decisions.map((it, i) => <ItemRow key={`d-${it.module}-${it.ref}-${i}`} it={it} i={i} kind="decided" onPress={() => router.push(OPEN[it.module](it.ref) as any)} />)}
            </ScrollView>
          ) : null}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: '#fff' },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  weekBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 12, paddingVertical: 8, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  weekBtn: { padding: 6, borderRadius: 8, borderWidth: 1, borderColor: Colors.border },
  weekLabel: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, minWidth: 170, textAlign: 'center' },
  lead: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 12, lineHeight: 18 },
  stats: { flexDirection: 'row', gap: 8, marginBottom: 14 },
  stat: { flex: 1, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, alignItems: 'center' },
  statValue: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  statLabel: { fontSize: 11, color: Colors.textSecondary, marginTop: 2, textAlign: 'center' },
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 14 },
  cardTitle: { fontSize: 12.5, fontWeight: '800', color: Colors.textSecondary, marginBottom: 6 },
  person: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  personOn: { backgroundColor: '#ECFDF5', borderRadius: 8, paddingHorizontal: 6 },
  personName: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  avg: { fontSize: 15, fontWeight: '800' },
  sectionTitle: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginTop: 6, marginBottom: 8 },
  item: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 11, marginBottom: 8 },
  itemTop: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  itemNo: { flex: 1, fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  itemHours: { fontSize: 13.5, fontWeight: '800' },
  itemTitle: { fontSize: 12.5, color: Colors.textPrimary, marginTop: 2 },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  empty: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 12 },
  error: { color: '#B91C1C', textAlign: 'center', marginTop: 40, paddingHorizontal: 20 },
});
