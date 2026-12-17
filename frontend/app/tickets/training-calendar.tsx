// pt.613 — Training calendar: every planned training by date for the planner, HR and admins. A day with more than one training is
// marked as a clash; tickets still waiting for a plan and the last 30 days (attendance to mark / done) are listed too.
// pt.614 — time, place and trainer on every row; sessions clash only when their times overlap and they share the trainer or the place;
// rating and staff left to rebook on finished trainings; a link to the monthly attendance report.
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { trainingDay } from '../../components/tickets/TrainingPanel';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

import { TopBar } from '../../components/ui/TopBar';
type Item = { ticket_id: string; title?: string; requester?: string; store?: string; planner_name: string; mine: boolean; note?: string; staff?: number; state?: string; attended?: number | null; invited?: number | null;
  time?: string; place?: string; trainer_name?: string; clash?: { ticket_id: string; why: string }[]; rating?: number | null; answers?: number; to_rebook?: number };
type Day = { date: string; clash: boolean; items: Item[] };
type Data = { today: string; days: Day[]; earlier: Day[]; waiting: Item[] };

const STATE: Record<string, { label: string; color: string }> = {
  planned: { label: 'Planned', color: '#B45309' }, to_mark: { label: 'Attendance to mark', color: '#B91C1C' }, done: { label: 'Done', color: '#047857' }, closed: { label: 'Ticket closed', color: '#64748B' },
};
const nextDay = (iso: string) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };

export default function TrainingCalendarScreen() {
  const router = useRouter();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setData((await api.get('/tickets/training/calendar')).data); setError(''); }
    catch (e: any) { setError(e?.response?.data?.detail || 'Could not load the training calendar'); }
    finally { setRefreshing(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const row = (it: Item, extra?: React.ReactNode) => (
    <TouchableOpacity key={it.ticket_id} style={s.item} onPress={() => router.push(`/tickets/${it.ticket_id}` as any)} testID={`training-cal-item-${it.ticket_id}`}>
      <View style={{ flex: 1 }}>
        <Text style={s.itemTitle} numberOfLines={2}>{it.title}</Text>
        <Text style={s.meta} numberOfLines={1}>{it.requester}{it.store ? ` · ${it.store}` : ''} · {it.ticket_id}</Text>
        {!!(it.time || it.place) && <Text style={s.when} testID={`training-cal-when-${it.ticket_id}`}>{[it.time, it.place].filter(Boolean).join(' · ')}</Text>}
        {!!it.note && <Text style={s.note} numberOfLines={2}>{it.note}</Text>}
        <View style={s.tags}>
          {extra}
          {!!it.clash?.length && <Text style={[s.tag, s.alert]} testID={`training-cal-overlap-${it.ticket_id}`}>Overlaps — same {it.clash[0].why}</Text>}
          {!!it.staff && it.state !== 'done' && <Text style={s.tag}>{it.staff} staff</Text>}
          {it.rating != null && <Text style={s.tag} testID={`training-cal-rating-${it.ticket_id}`}>★ {it.rating} ({it.answers})</Text>}
          {!!it.to_rebook && <Text style={[s.tag, s.alert]} testID={`training-cal-missed-${it.ticket_id}`}>{it.to_rebook} to rebook</Text>}
          {!!it.trainer_name && it.trainer_name !== it.planner_name && <Text style={s.tag}>Trainer: {it.trainer_name.split(' ')[0]}</Text>}
          {!it.mine && <Text style={s.tag}>Planner: {it.planner_name.split(' ')[0]}</Text>}
        </View>
      </View>
      <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
    </TouchableOpacity>
  );
  const chip = (it: Item) => {
    const st = STATE[it.state || 'planned'];
    const label = it.state === 'done' && it.attended != null ? `${it.attended}${it.invited ? ` of ${it.invited}` : ''} attended` : st.label;
    return <Text style={[s.state, { color: st.color, borderColor: st.color + '55', backgroundColor: st.color + '12' }]} testID={`training-cal-state-${it.ticket_id}`}>{label}</Text>;
  };
  const day = (d: Day) => (
    <View key={d.date} style={s.day} testID={`training-cal-day-${d.date}`}>
      <View style={s.dayHead}>
        <Text style={s.dayTitle}>{trainingDay(d.date)}{d.date === data?.today ? ' · Today' : d.date === nextDay(data?.today || '') ? ' · Tomorrow' : ''}</Text>
        {d.clash && (
          <View style={s.clash} testID={`training-cal-clash-${d.date}`}>
            <Ionicons name="warning-outline" size={13} color="#B45309" /><Text style={s.clashTxt}>{d.items.filter((i) => i.clash?.length).length} sessions overlap</Text>
          </View>
        )}
      </View>
      {d.items.map((it) => row(it, chip(it)))}
    </View>
  );
  const empty = data && !data.days.length && !data.earlier.length && !data.waiting.length;

  return (
    <SafeAreaView style={s.safe} edges={['top']}>
      <TopBar compact title="Training calendar" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><TouchableOpacity style={s.report} onPress={() => router.push('/tickets/training-report' as any)} testID="training-report-link">
          <Ionicons name="bar-chart-outline" size={15} color={Colors.primary} /><Text style={s.reportTxt}>Attendance report</Text>
        </TouchableOpacity></View>} />
      <ScrollView contentContainerStyle={s.body} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />} testID="training-calendar">
        {!data && !error && <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />}
        {!!error && <Text style={s.error} testID="training-cal-error">{error}</Text>}
        {empty && <Text style={s.empty} testID="training-cal-empty">No training is planned yet. Trainings appear here once a training ticket has been escalated to the planner.</Text>}
        {!!data?.waiting.length && (
          <View testID="training-cal-waiting">
            <Text style={s.section}>Waiting for a date and plan ({data.waiting.length})</Text>
            {data.waiting.map((it) => row(it))}
          </View>
        )}
        {!!data?.days.length && <Text style={s.section}>Coming up</Text>}
        {data?.days.map(day)}
        {!!data?.earlier.length && <Text style={s.section}>Last 30 days</Text>}
        {data?.earlier.map(day)}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  report: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: Colors.border, borderRadius: 999, paddingVertical: 6, paddingHorizontal: 10 },
  reportTxt: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  when: { fontSize: 12.5, fontWeight: '800', color: '#92400E', marginTop: 3 },
  alert: { color: '#B91C1C', backgroundColor: '#FEE2E2' },
  body: { padding: 16, paddingBottom: 40 },
  section: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 14, marginBottom: 8 },
  day: { marginBottom: 12 },
  dayHead: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 6 },
  dayTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  clash: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  clashTxt: { fontSize: 11.5, fontWeight: '800', color: '#92400E' },
  item: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, marginBottom: 6 },
  itemTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  meta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  note: { fontSize: 12.5, color: '#334155', lineHeight: 17, marginTop: 4 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 6 },
  tag: { fontSize: 11.5, fontWeight: '600', color: '#475569', backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, overflow: 'hidden' },
  state: { fontSize: 11.5, fontWeight: '800', borderWidth: 1, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: 'hidden' },
  error: { fontSize: 13.5, fontWeight: '700', color: '#B91C1C', marginTop: 30, textAlign: 'center' },
  empty: { fontSize: 13.5, color: Colors.textSecondary, lineHeight: 20, marginTop: 30 },
});
