import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, TextInput } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { api, attendanceAPI, openAuthedUrl } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { BoardRow } from '../../components/attendance/BoardRow';
import Colors from '../../constants/Colors';
import { DownloadOnly } from '../../components/DownloadOnly';

import { TopBar } from '../../components/ui/TopBar';
// pt.505 — Staff Attendance board: everyone's punch in / out (machine or app), hours, late, not in yet / leave / weekly off
const TILES: [string, string, string, string[]][] = [
  ['in', 'Punched in', '#047857', ['late', 'on_time', 'present', 'worked_on_off']], ['late', 'Late', '#B45309', ['late']],
  ['not_in', 'Not in yet', '#B42318', ['not_in']], ['absent', 'Absent', '#B42318', ['absent']], ['no_punch_in', 'Out only', '#C2410C', ['no_punch_in']],
  ['on_leave', 'On leave', '#0369A1', ['on_leave']], ['weekly_off', 'Weekly off', '#475569', ['weekly_off', 'holiday']], ['not_due', 'Not started', '#475569', ['not_due']],
];
const uaeToday = () => new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 10);
const shift = (d: string, n: number) => { const x = new Date(d + 'T00:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const nice = (d: string) => { const x = new Date(d + 'T00:00:00Z'); return `${['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][x.getUTCDay()]} ${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}`; };

export default function StaffAttendanceBoard() {
  const user = useAuthStore((st) => st.user);
  const [date, setDate] = useState(uaeToday());
  const [store, setStore] = useState('');
  const [filter, setFilter] = useState('');
  const [q, setQ] = useState('');
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await attendanceAPI.getBoard(user.employee_id, date, store);
      setData(r.data); setError('');
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not load attendance');
    } finally { setLoading(false); setRefreshing(false); }
  }, [user?.employee_id, date, store]);

  useEffect(() => { setLoading(true); load(); }, [load]);
  useEffect(() => {
    if (!data?.is_today) return;
    const t = setInterval(load, 120000);
    return () => clearInterval(t);
  }, [data?.is_today, load]);

  const keys = TILES.find((t) => t[0] === filter)?.[3];
  const groups = useMemo(() => {
    const term = q.trim().toLowerCase();
    const out: Record<string, any[]> = {};
    (data?.rows || []).forEach((x: any) => {
      if (keys && !keys.includes(x.status)) return;
      if (term && !x.name.toLowerCase().includes(term) && !x.employee_id.includes(term)) return;
      (out[x.branch] = out[x.branch] || []).push(x);
    });
    return Object.entries(out);
  }, [data, keys, q]);
  const stats: Record<string, any> = Object.fromEntries((data?.stores || []).map((x: any) => [x.branch, x]));
  const count = (t: string[]) => t.reduce((n, k) => n + (data?.summary?.[k] || 0), 0);
  const excel = () => {
    const p = new URLSearchParams({ employee_id: user?.employee_id || '', date });
    if (store) p.append('branch', store);
    if (keys) p.append('status', keys.join(','));
    openAuthedUrl(`${api.defaults.baseURL}/attendance/board/export?${p.toString()}`);
  };
  const today = uaeToday();

  return (
    <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Staff Attendance" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><DownloadOnly allow={!!data?.excel}><TouchableOpacity onPress={excel} style={s.xl} testID="board-excel-btn">
          <Ionicons name="download-outline" size={16} color="#047857" />
          <Text style={s.xlText}>Excel</Text>
        </TouchableOpacity></DownloadOnly></View>} />
      <View style={s.dateRow}>
        <TouchableOpacity onPress={() => setDate(shift(date, -1))} style={s.arrow} testID="board-prev-day"><Ionicons name="chevron-back" size={18} color={Colors.primary} /></TouchableOpacity>
        <Text style={s.date} testID="board-date">{nice(date)}</Text>
        <TouchableOpacity disabled={date >= today} onPress={() => setDate(shift(date, 1))} style={[s.arrow, date >= today && { opacity: 0.3 }]} testID="board-next-day"><Ionicons name="chevron-forward" size={18} color={Colors.primary} /></TouchableOpacity>
        {date !== today ? <TouchableOpacity onPress={() => setDate(today)} style={s.todayBtn} testID="board-today"><Text style={s.todayText}>Today</Text></TouchableOpacity> : null}
      </View>
      {data ? (
        <Text style={s.asOf} testID="board-as-of">
          {data.is_today ? `Live · as of ${data.as_of} UAE` : 'Day view'} · machine last read {data.machine_sync?.at || 'never'}{data.holiday ? ` · ${data.holiday}` : ''}
        </Text>
      ) : null}
      <ScrollView style={{ flex: 1 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={Colors.primary} />}>
        {data?.branches?.length > 1 ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
            {['', ...data.branches].map((b: string) => (
              <TouchableOpacity key={b || 'all'} onPress={() => setStore(b)} style={[s.chip, store === b && s.chipOn]} testID={`board-store-${(b || 'all').replace(/[^A-Za-z0-9]/g, '')}`}>
                <Text style={[s.chipText, store === b && s.chipTextOn]}>{b || (data.view_all ? 'All stores' : 'All my stores')}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        ) : null}
        {data ? (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.tiles}>
            <TouchableOpacity onPress={() => setFilter('')} style={[s.tile, !filter && { borderColor: '#1E293B' }]} testID="board-tile-total">
              <Text style={[s.tileN, { color: '#1E293B' }]}>{data.summary.total}</Text><Text style={s.tileL}>Staff</Text>
            </TouchableOpacity>
            {TILES.filter((t) => count(t[3]) || ['in', 'late', data.is_today ? 'not_in' : 'absent'].includes(t[0])).map((t) => (
              <TouchableOpacity key={t[0]} onPress={() => setFilter(filter === t[0] ? '' : t[0])} style={[s.tile, filter === t[0] && { borderColor: t[2] }]} testID={`board-tile-${t[0]}`}>
                <Text style={[s.tileN, { color: t[2] }]} testID={`board-count-${t[0]}`}>{count(t[3])}</Text><Text style={s.tileL}>{t[1]}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        ) : null}
        <View style={s.searchBox}>
          <Ionicons name="search" size={15} color="#94A3B8" />
          <TextInput value={q} onChangeText={setQ} placeholder="Search name or ID" placeholderTextColor="#94A3B8" style={s.search} testID="board-search" />
        </View>
        {loading ? <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} /> : error ? (
          <Text style={s.error} testID="board-error">{error}</Text>
        ) : groups.length === 0 ? (
          <Text style={s.empty} testID="board-empty">Nobody matches this filter.</Text>
        ) : groups.map(([b, rows]) => (
          <View key={b} style={s.group} testID={`board-group-${b.replace(/[^A-Za-z0-9]/g, '')}`}>
            <Text style={s.groupTitle}>{b} <Text style={s.groupSub}>· {stats[b]?.in || 0} of {stats[b]?.total || rows.length} in{stats[b]?.late ? ` · ${stats[b].late} late` : ''}{stats[b]?.not_in ? ` · ${stats[b].not_in} not in yet` : ''}{stats[b]?.absent ? ` · ${stats[b].absent} absent` : ''}</Text></Text>
            {!stats[b]?.rostered && b !== 'HO' ? <Text style={s.noRoster}>No published duty roster for this day — lateness not checked</Text> : null}
            {rows.map((x: any) => <BoardRow key={x.employee_id} x={x} />)}
          </View>
        ))}
        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  xl: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, borderWidth: 1, borderColor: '#A7F3D0' },
  xlText: { fontSize: 12, fontWeight: '700', color: '#047857' },
  dateRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, paddingTop: 12 },
  arrow: { padding: 6, borderRadius: 8, backgroundColor: '#fff' },
  date: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, minWidth: 130, textAlign: 'center' },
  todayBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: Colors.primary },
  todayText: { color: '#fff', fontSize: 12, fontWeight: '700' },
  asOf: { textAlign: 'center', fontSize: 11, color: '#64748b', marginTop: 6 },
  chips: { gap: 8, paddingHorizontal: 16, paddingTop: 12 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  chipTextOn: { color: '#fff' },
  tiles: { gap: 8, paddingHorizontal: 16, paddingTop: 12 },
  tile: { minWidth: 82, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 12, backgroundColor: '#fff', borderWidth: 2, borderColor: '#E2E8F0' },
  tileN: { fontSize: 20, fontWeight: '800' },
  tileL: { fontSize: 11, color: '#64748b' },
  searchBox: { flexDirection: 'row', alignItems: 'center', gap: 6, marginHorizontal: 16, marginTop: 12, paddingHorizontal: 10, borderRadius: 10, backgroundColor: '#fff' },
  search: { flex: 1, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary },
  group: { paddingHorizontal: 16, marginTop: 16 },
  groupTitle: { fontSize: 14, fontWeight: '800', color: '#1E293B', marginBottom: 6 },
  groupSub: { fontSize: 12, fontWeight: '600', color: '#64748b' },
  noRoster: { fontSize: 11, color: '#92400E', backgroundColor: '#FFF7ED', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3, marginBottom: 8, alignSelf: 'flex-start' },
  error: { color: '#B42318', textAlign: 'center', marginTop: 40, paddingHorizontal: 24 },
  empty: { color: '#64748b', textAlign: 'center', marginTop: 40 },
});
