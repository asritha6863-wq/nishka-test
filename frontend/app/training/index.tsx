// pt.628 — Training module (Home): every employee sees the trainings they are on; the training planner starts a training himself
// (no helpdesk request first); the planner, HR, admins and the people added in the Permission Center open the calendar and the report.
// pt.629 — a training someone attended carries their certificate (PDF). pt.630 — so does a training someone held; the WhatsApp sent
// when the attendance is marked lands here with ?certificate=<ticket> and offers that certificate at the top.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect, useLocalSearchParams } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { apiBase } from '../../components/assets/shared';
import { trainingDay } from '../../components/tickets/TrainingPanel';
import { TrainingPlanForm } from '../../components/tickets/TrainingPlanForm';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

type Row = { ticket_id: string; title?: string; date: string; time?: string; place?: string; note?: string; trainer_name: string; planner_name: string; role: 'trainer' | 'staff'; state: string; staff: number; rate: boolean; certificate?: boolean };
type Home = { calendar: boolean; start: boolean; planner_name: string; today: string; coming: Row[]; earlier: Row[] };

const STATE: Record<string, { label: string; color: string }> = {
  today: { label: 'Today', color: '#B91C1C' }, upcoming: { label: 'Coming up', color: '#B45309' }, to_mark: { label: 'Attendance not marked yet', color: '#64748B' },
  attended: { label: 'You attended', color: '#047857' }, missed: { label: 'You missed it', color: '#B91C1C' }, held: { label: 'You held it', color: '#047857' },
};

export default function TrainingHomeScreen() {
  const router = useRouter();
  const { certificate } = useLocalSearchParams<{ certificate?: string }>();
  const { user, isLoading } = useAuthStore();
  useEffect(() => {  // the WhatsApp link, signed out → sign in first, then straight back here
    if (!isLoading && !user?.employee_id && certificate) AsyncStorage.setItem('post_login_route', `/training?certificate=${certificate}`).finally(() => router.replace('/login' as any));
  }, [isLoading, user?.employee_id, certificate, router]);
  const [data, setData] = useState<Home | null>(null);
  const [error, setError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [form, setForm] = useState(false);
  const [done, setDone] = useState('');
  const load = useCallback(async () => {
    try { setData((await api.get('/tickets/training/home')).data); setError(''); }
    catch (e: any) { setError(e?.response?.data?.detail || 'Could not load your trainings'); }
    finally { setRefreshing(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const tool = (icon: any, title: string, sub: string, route: string, testID: string) => (
    <TouchableOpacity style={s.tool} onPress={() => router.push(route as any)} testID={testID}>
      <Ionicons name={icon} size={22} color="#B45309" />
      <View style={{ flex: 1 }}>
        <Text style={s.toolTitle}>{title}</Text>
        <Text style={s.toolSub}>{sub}</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
    </TouchableOpacity>
  );
  const row = (r: Row) => {
    const st = STATE[r.state] || STATE.upcoming;
    return (
      <TouchableOpacity key={r.ticket_id} style={s.item} onPress={() => router.push(`/tickets/${r.ticket_id}` as any)} testID={`training-mine-${r.ticket_id}`}>
        <View style={{ flex: 1 }}>
          <Text style={s.day}>{trainingDay(r.date)}{r.time ? ` · ${r.time}` : ''}</Text>
          <Text style={s.itemTitle} numberOfLines={2}>{r.title}</Text>
          {!!r.place && <Text style={s.place} testID={`training-mine-place-${r.ticket_id}`}>{r.place}</Text>}
          {!!r.note && <Text style={s.note} numberOfLines={2}>{r.note}</Text>}
          <View style={s.tags}>
            <Text style={[s.state, { color: st.color, borderColor: st.color + '55', backgroundColor: st.color + '12' }]} testID={`training-mine-state-${r.ticket_id}`}>{st.label}</Text>
            <Text style={s.tag}>{r.role === 'trainer' ? `You hold it · ${r.staff} staff` : `Trainer: ${r.trainer_name}`}</Text>
            {r.rate && <Text style={[s.tag, s.rate]} testID={`training-mine-rate-${r.ticket_id}`}>Tap to rate it</Text>}
            {!!r.certificate && (
              <TouchableOpacity style={s.cert} onPress={() => cert(r.ticket_id)} testID={`training-mine-certificate-${r.ticket_id}`}>
                <Ionicons name="ribbon-outline" size={13} color="#92400E" />
                <Text style={s.certTxt}>Certificate</Text>
              </TouchableOpacity>
            )}
          </View>
        </View>
        <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
    );
  };
  const none = data && !data.coming.length && !data.earlier.length;
  const cert = (id: string) => openAuthedUrl(`${apiBase()}/tickets/${id}/training/certificate.pdf`, true);
  const ready = certificate ? data?.earlier.find((r) => r.ticket_id === certificate && r.certificate) : undefined;

  return (
    <SafeAreaView style={s.safe} edges={['top']}>
      <View style={s.header}>
        <BackButton />
        <Text style={s.title}>Training</Text>
      </View>
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" testID="training-home"
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        {!data && !error && <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />}
        {!!error && <Text style={s.error} testID="training-home-error">{error}</Text>}
        {!!done && <Text style={s.done} testID="training-start-done">{done}</Text>}
        {!!ready && (
          <View style={s.ready} testID="training-certificate-ready">
            <Ionicons name="ribbon" size={26} color="#B45309" />
            <View style={{ flex: 1 }}>
              <Text style={s.readyTitle}>Your certificate is ready</Text>
              <Text style={s.toolSub} numberOfLines={2}>{ready.title} · {trainingDay(ready.date)}</Text>
            </View>
            <TouchableOpacity style={s.readyBtn} onPress={() => cert(ready.ticket_id)} testID="training-certificate-open">
              <Text style={s.startTxt}>Open</Text>
            </TouchableOpacity>
          </View>
        )}
        {!!data?.start && !form && (
          <TouchableOpacity style={s.start} onPress={() => { setDone(''); setForm(true); }} testID="training-start-btn">
            <Ionicons name="add-circle-outline" size={20} color="#fff" />
            <Text style={s.startTxt}>Start a training</Text>
          </TouchableOpacity>
        )}
        {!!data?.start && form && (
          <View style={s.card} testID="training-start-card">
            <Text style={s.cardTitle}>New training</Text>
            <Text style={s.toolSub}>No helpdesk request needed — the staff you add are told now and reminded the day before, in the app and by WhatsApp.</Text>
            <TrainingPlanForm ticketId="" start onCancel={() => setForm(false)}
              onSaved={(msg) => { setForm(false); setDone(msg || 'Training planned — the staff have been told'); load(); }} />
          </View>
        )}
        {!!data?.calendar && (
          <View testID="training-tools">
            <Text style={s.section}>Planning</Text>
            {tool('calendar-outline', 'Training calendar', 'Every planned training by date · requests waiting for a plan · attendance to mark', '/tickets/training-calendar', 'training-home-calendar')}
            {tool('bar-chart-outline', 'Attendance report', 'Who attended and who missed, month by month — Excel and PDF', '/tickets/training-report', 'training-home-report')}
            {!data.start && !!data.planner_name && (
              <Text style={s.hint} testID="training-start-hint">{data.planner_name} starts and plans the trainings. To ask for one, raise a Training request in Helpdesk.</Text>
            )}
          </View>
        )}
        {!!data && <Text style={s.section}>My trainings</Text>}
        {none && (
          <Text style={s.empty} testID="training-mine-empty">
            You are not on a training yet. When you are added to one it shows here with the day, time and place. To ask for a training, raise a Training request in Helpdesk.
          </Text>
        )}
        {!!data?.coming.length && <View testID="training-mine-coming">{data.coming.map(row)}</View>}
        {!!data?.earlier.length && <Text style={s.sub} testID="training-mine-earlier-title">Earlier · the last 6 months, and every training you attended or held</Text>}
        {data?.earlier.map(row)}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  body: { padding: 16, paddingBottom: 48 },
  section: { fontSize: 12, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 16, marginBottom: 8 },
  sub: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, marginTop: 12, marginBottom: 6 },
  start: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#B45309', borderRadius: 999, paddingVertical: 13 },
  startTxt: { color: '#fff', fontWeight: '800', fontSize: 14.5 },
  card: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 14, padding: 14 },
  cardTitle: { fontSize: 15, fontWeight: '800', color: '#78350F', marginBottom: 2 },
  tool: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: '#FDE68A', marginBottom: 8 },
  toolTitle: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary },
  toolSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2, lineHeight: 17 },
  hint: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, marginTop: 2 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, marginBottom: 6 },
  day: { fontSize: 12.5, fontWeight: '800', color: '#92400E' },
  itemTitle: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  place: { fontSize: 12.5, color: '#334155', fontWeight: '600', marginTop: 2 },
  note: { fontSize: 12.5, color: '#475569', lineHeight: 17, marginTop: 4 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 6 },
  tag: { fontSize: 11.5, fontWeight: '600', color: '#475569', backgroundColor: '#F1F5F9', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, overflow: 'hidden' },
  rate: { color: '#1D4ED8', backgroundColor: '#DBEAFE' },
  ready: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 14, padding: 14, marginBottom: 10 },
  readyTitle: { fontSize: 15, fontWeight: '800', color: '#78350F' },
  readyBtn: { backgroundColor: '#B45309', borderRadius: 999, paddingHorizontal: 18, paddingVertical: 10 },
  cert: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  certTxt: { fontSize: 11.5, fontWeight: '800', color: '#92400E' },
  state: { fontSize: 11.5, fontWeight: '800', borderWidth: 1, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: 'hidden' },
  error: { fontSize: 13.5, fontWeight: '700', color: '#B91C1C', marginTop: 30, textAlign: 'center' },
  done: { fontSize: 13, fontWeight: '700', color: '#065F46', backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0', borderRadius: 10, padding: 10, marginBottom: 10 },
  empty: { fontSize: 13.5, color: Colors.textSecondary, lineHeight: 20 },
});
