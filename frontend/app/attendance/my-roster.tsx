import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SwapModal } from '../../components/duty/SwapModal';
import { SwapList, Swap } from '../../components/duty/SwapList';
import { SwapHistory } from '../../components/duty/SwapHistory';
import { FairnessCard } from '../../components/duty/FairnessCard';
import { OwedOffsCard } from '../../components/duty/OwedOffsCard';
import { CoverList, Cover } from '../../components/duty/CoverList';
import { SickNoteCard, SickNote } from '../../components/duty/SickNoteCard';

// pt.414 — My Duty: the published day-by-day duty roster (this week + next). Falls back to a clear "not published yet".
type Day = { date: string; dow: string; is_today: boolean; code: string | null; label: string | null; slots: { start: string; end: string }[] | null; shift_name: string | null; branch: string | null; change_pending: boolean };

const fmt = (t: string) => { const [h, m] = t.split(':').map(Number); const p = h >= 12 ? 'PM' : 'AM'; const hh = h % 12 === 0 ? 12 : h % 12; return `${hh}:${String(m).padStart(2, '0')} ${p}`; };
const dateNum = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
const mondayOf = (d: Date) => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
const iso = (d: Date) => d.toISOString().slice(0, 10);

export default function MyDuty() {
  const user = useAuthStore((s) => s.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [start, setStart] = useState<Date>(mondayOf(new Date()));
  const [data, setData] = useState<{ days: Day[]; has_roster: boolean; branch?: string; can_swap?: boolean } | null>(null);
  const [denied, setDenied] = useState('');   // pt.634 — My Duty switched off in the Permission Center
  const [swaps, setSwaps] = useState<Swap[]>([]);
  const [swapDay, setSwapDay] = useState<Day | null>(null);
  const [swapTick, setSwapTick] = useState(0);   // pt.635 — the history list reloads with the open swaps
  const [covers, setCovers] = useState<Cover[]>([]);
  const [notes, setNotes] = useState<SickNote[]>([]);

  const loadSwaps = useCallback(async () => {
    if (!user?.employee_id) return;
    try { const r = await api.get('/duty-roster/swaps', { params: { employee_id: user.employee_id, status: 'pending', limit: 20 } }); setSwaps(r.data.swaps || []); } catch { setSwaps([]); }
    setSwapTick((n) => n + 1);   // open swaps above, decided ones in Swap history
    // pt.535 — shifts I am asked to cover + my sick notes (photo due within 48 h)
    try { setCovers((await api.get('/duty-roster/covers', { params: { employee_id: user.employee_id, status: 'open', limit: 20 } })).data.covers || []); } catch { setCovers([]); }
    try { setNotes(((await api.get('/duty-roster/sick-notes', { params: { employee_id: user.employee_id, limit: 10 } })).data.notes || []).filter((n: SickNote) => n.status !== 'uploaded' || Date.now() - new Date(n.due_at).getTime() < 7 * 864e5)); } catch { setNotes([]); }
  }, [user?.employee_id]);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get('/duty-roster/my-duty', { params: { employee_id: user.employee_id, date_from: iso(start), days: 14 } });
      setData(r.data); setDenied('');
    } catch (e: any) { setData(null); setDenied(e?.response?.status === 403 ? (e?.response?.data?.detail || 'My Duty is switched off for you.') : ''); } finally { setLoading(false); }
    loadSwaps();
  }, [user?.employee_id, start, loadSwaps]);
  useEffect(() => { load(); }, [load]);
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const shift = (days: number) => { const d = new Date(start); d.setDate(d.getDate() + days); setStart(d); setLoading(true); };

  const weeks = data ? [data.days.slice(0, 7), data.days.slice(7, 14)] : [];
  const todayIdx = data ? data.days.findIndex((d) => d.is_today) : -1;
  const today = todayIdx >= 0 ? data!.days[todayIdx] : null;
  const todayIso = iso(new Date());
  const dutyName = (d: Day) => d.code === 'OFF' ? 'Weekly off' : d.code === 'LEAVE' ? 'Leave' : (d.shift_name || d.code || '');

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton testID="roster-back-btn" />
        <Text style={styles.headerTitle}>My Duty</Text>
        <View style={{ width: 24 }} />
      </View>
      <View style={styles.nav}>
        <TouchableOpacity onPress={() => shift(-7)} testID="duty-prev-week" style={styles.navBtn}><Ionicons name="chevron-back" size={22} color={Colors.primary} /></TouchableOpacity>
        <Text style={styles.navLabel}>{dateNum(iso(start))} – {dateNum(iso(new Date(start.getTime() + 13 * 86400000)))}</Text>
        <TouchableOpacity onPress={() => shift(7)} testID="duty-next-week" style={styles.navBtn}><Ionicons name="chevron-forward" size={22} color={Colors.primary} /></TouchableOpacity>
      </View>
      {loading ? (
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : (
        <ScrollView style={{ flex: 1 }} contentContainerStyle={{ padding: 16, paddingBottom: 40 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
          {today && today.code && (
            <View style={[styles.todayCard, today.code === 'OFF' && { backgroundColor: '#FEE2E2', borderColor: '#FCA5A5' }]} testID="duty-today">
              <Text style={styles.todayLabel}>TODAY · {today.dow} {dateNum(today.date)}{today.branch ? ` · ${today.branch}` : ''}</Text>
              <Text style={styles.todayShift}>{today.code === 'OFF' ? 'Weekly off' : today.code === 'LEAVE' ? 'Leave' : today.shift_name}</Text>
              {today.slots && <Text style={styles.todaySlots}>{today.slots.map((s) => `${fmt(s.start)} – ${fmt(s.end)}`).join('  &  ')}</Text>}
            </View>
          )}
          {!!user?.employee_id && <SickNoteCard notes={notes} employeeId={user.employee_id} onChanged={loadSwaps} />}
          {!!user?.employee_id && <CoverList covers={covers} employeeId={user.employee_id} onChanged={load} title="Can you cover a shift?" />}
          {!!user?.employee_id && <FairnessCard employeeId={user.employee_id} />}
          {!!user?.employee_id && <OwedOffsCard employeeId={user.employee_id} />}
          {denied ? (
            <View style={styles.empty} testID="duty-denied">
              <Ionicons name="lock-closed-outline" size={48} color="#CBD5E1" />
              <Text style={styles.emptyTitle}>My Duty is switched off</Text>
              <Text style={styles.emptySub}>{denied}</Text>
            </View>
          ) : !data || !data.has_roster ? (
            <View style={styles.empty} testID="no-roster">
              <Ionicons name="calendar-outline" size={48} color="#CBD5E1" />
              <Text style={styles.emptyTitle}>No duty roster published</Text>
              <Text style={styles.emptySub}>Your store manager has not published a duty roster for these two weeks yet. You will get a WhatsApp as soon as it is approved.</Text>
            </View>
          ) : (
            <>
            <SwapList swaps={swaps} employeeId={user?.employee_id || ''} onChanged={load} />
            {/* pt.634 — how to swap a duty (or that swapping is switched off for this person) */}
            <View style={[styles.swapHint, data.can_swap === false && { backgroundColor: '#F8FAFC', borderColor: '#E2E8F0' }]} testID={data.can_swap === false ? 'duty-swap-off' : 'duty-swap-hint'}>
              <Ionicons name="swap-horizontal" size={16} color={data.can_swap === false ? '#64748B' : Colors.primary} />
              <Text style={[styles.swapHintText, data.can_swap === false && { color: '#64748B' }]}>{data.can_swap === false
                ? 'Duty swaps are switched off for you. Ask HR if you need one.'
                : 'Need another day? Tap Swap next to a duty and pick a colleague of your store. When they accept, your store manager approves it and both rosters change.'}</Text>
            </View>
            {weeks.map((w, wi) => (
              <View key={wi} style={styles.weekCard} testID={`duty-week-${wi}`}>
                <Text style={styles.weekTitle}>{wi === 0 ? 'This week' : 'Next week'} · {dateNum(w[0].date)} – {dateNum(w[w.length - 1].date)}</Text>
                {w.map((d) => {
                  const off = d.code === 'OFF'; const leave = d.code === 'LEAVE';
                  return (
                    <View key={d.date} style={[styles.dayRow, d.is_today && styles.dayRowToday]} testID={`duty-day-${d.date}`}>
                      <View style={styles.dayCol}><Text style={[styles.dayDow, d.is_today && { color: Colors.primary }]}>{d.dow}</Text><Text style={styles.dayNum}>{dateNum(d.date)}</Text></View>
                      <View style={{ flex: 1 }}>
                        {!d.code ? <Text style={styles.notPlanned}>Not planned</Text> : (
                          <>
                            <Text style={[styles.shiftName, off && { color: '#B91C1C' }, leave && { color: '#B45309' }]}>{off ? 'Weekly off' : leave ? 'Leave' : d.shift_name}</Text>
                            {d.slots && <Text style={styles.slots}>{d.slots.map((s) => `${fmt(s.start)} – ${fmt(s.end)}`).join('  &  ')}</Text>}
                          </>
                        )}
                      </View>
                      {d.change_pending && <View style={styles.pendingPill} testID={`duty-pending-${d.date}`}><Text style={styles.pendingText}>change pending</Text></View>}
                      {data.can_swap !== false && !!d.code && d.code !== 'LEAVE' && d.date >= todayIso && !d.change_pending && (
                        <TouchableOpacity onPress={() => setSwapDay(d)} style={styles.swapBtn} testID={`duty-swap-${d.date}`}>
                          <Ionicons name="swap-horizontal" size={14} color={Colors.primary} /><Text style={styles.swapText}>Swap</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                  );
                })}
              </View>
            ))}
            </>
          )}
          {!denied && !!user?.employee_id && <SwapHistory employeeId={user.employee_id} refresh={swapTick} />}
        </ScrollView>
      )}
      {swapDay && user?.employee_id && (
        <SwapModal visible={!!swapDay} onClose={() => setSwapDay(null)} employeeId={user.employee_id} myDate={swapDay.date} myDuty={dutyName(swapDay)} myCodes={Object.fromEntries((data?.days || []).filter((d) => d.code).map((d) => [d.date, d.code as string]))} rangeFrom={iso(start)} onDone={load} />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F8FAFC' },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#E2E8F0', backgroundColor: '#fff' },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  nav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 10, gap: 16 },
  navBtn: { padding: 6 },
  navLabel: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  todayCard: { backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0', borderRadius: 14, padding: 16, marginBottom: 14 },
  todayLabel: { fontSize: 11, fontWeight: '800', color: '#047857', letterSpacing: 0.6 },
  todayShift: { fontSize: 22, fontWeight: '800', color: '#064E3B', marginTop: 4 },
  todaySlots: { fontSize: 14, color: '#065F46', marginTop: 2, fontWeight: '600' },
  empty: { alignItems: 'center', padding: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: '#64748B', marginTop: 12 },
  emptySub: { fontSize: 13, color: '#94A3B8', marginTop: 6, textAlign: 'center', lineHeight: 19 },
  weekCard: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 14 },
  weekTitle: { fontSize: 13, fontWeight: '800', color: '#334155', marginBottom: 6 },
  dayRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 9, borderTopWidth: 1, borderTopColor: '#F1F5F9', gap: 12 },
  dayRowToday: { backgroundColor: '#F5F3FF', marginHorizontal: -12, paddingHorizontal: 12, borderRadius: 8 },
  dayCol: { width: 56 },
  dayDow: { fontSize: 13, fontWeight: '800', color: '#334155' },
  dayNum: { fontSize: 11, color: '#94A3B8' },
  shiftName: { fontSize: 14, fontWeight: '700', color: '#1E293B' },
  slots: { fontSize: 12, color: '#475569', marginTop: 1 },
  notPlanned: { fontSize: 13, color: '#CBD5E1', fontStyle: 'italic' },
  pendingPill: { backgroundColor: '#FEF3C7', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  pendingText: { fontSize: 10, fontWeight: '700', color: '#92400E' },
  swapBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, borderWidth: 1, borderColor: '#DDD6FE', backgroundColor: '#F5F3FF', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4 },
  swapText: { fontSize: 11, fontWeight: '800', color: Colors.primary },
  swapHint: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', backgroundColor: '#F5F3FF', borderWidth: 1, borderColor: '#DDD6FE', borderRadius: 12, padding: 10, marginBottom: 12 },
  swapHintText: { flex: 1, fontSize: 12.5, color: '#4338CA', lineHeight: 18 },
});
