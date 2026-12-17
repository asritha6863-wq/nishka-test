// pt.526 — staff's own month: same day codes HR uses for salary (present / absent / week off / half day / leave), punch times, lates.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { MonthGrid, DayDetail, CODE_STYLE } from '../../components/attendance/MonthGrid';
import { LateCard } from '../../components/attendance/LateCard';

import { TopBar } from '../../components/ui/TopBar';
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split('-').map(Number); const d = new Date(y, mo - 1 + by, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function MyMonth() {
  const [month, setMonth] = useState(thisMonth());
  const [data, setData] = useState<any>(null);
  const [picked, setPicked] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const r = await api.get('/attendance-sheet/me', { params: { month } });
      setData(r.data);
    } catch (e: any) { setError(e?.response?.data?.detail || 'Could not load your attendance'); } finally { setLoading(false); }
  }, [month]);
  useEffect(() => { setLoading(true); setPicked(null); load(); }, [load]);

  const t = data?.totals || {};
  const [y, m] = month.split('-').map(Number);
  const chips = [['P', 'Present', t.P], ['A', 'Absent', t.A], ['HD', 'Half day', t.HD], ['WO', 'Week off', t.WO],
    ['AL', 'Leave', (t.AL || 0) + (t.SL || 0) + (t.OL || 0) + (t.UL || 0)], ['H', 'Holiday', t.H]] as const;

  return (
    <SafeAreaView style={s.container} testID="my-month-screen" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="My Month" />
      <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 50 }} refreshControl={<RefreshControl refreshing={false} onRefresh={load} />}>
        <View style={s.nav}>
          <TouchableOpacity onPress={() => setMonth(shift(month, -1))} style={s.navBtn} testID="my-month-prev"><Ionicons name="chevron-back" size={20} color={Colors.primary} /></TouchableOpacity>
          <Text style={s.navTxt} testID="my-month-label">{MONTHS[m - 1]} {y}</Text>
          <TouchableOpacity onPress={() => setMonth(shift(month, 1))} disabled={month >= thisMonth()} style={[s.navBtn, month >= thisMonth() && { opacity: 0.3 }]} testID="my-month-next"><Ionicons name="chevron-forward" size={20} color={Colors.primary} /></TouchableOpacity>
        </View>
        {loading ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : error ? (
          <Text style={s.err} testID="my-month-error">{error}</Text>
        ) : data && (
          <>
            <View style={s.chips} testID="my-month-totals">
              {chips.map(([code, label, n]) => (
                <View key={code} style={[s.chip, { backgroundColor: CODE_STYLE[code].bg }]} testID={`my-month-total-${code}`}>
                  <Text style={[s.chipN, { color: CODE_STYLE[code].fg }]}>{n || 0}</Text><Text style={s.chipL}>{label}</Text>
                </View>
              ))}
            </View>
            {data.exempt ? <Text style={s.note} testID="my-month-exempt">No punch needed for you — working days count as present.</Text> : <LateCard data={data} />}
            <MonthGrid days={data.days} picked={picked?.date} onPick={setPicked} />
            {picked && <DayDetail day={picked} />}
            <Text style={s.foot}>Punches from the fingerprint machine reach the app within about an hour. {data.late_rule?.period_from ? `This month's salary counts ${data.late_rule.period_from.slice(8, 10)}/${data.late_rule.period_from.slice(5, 7)} to ${data.late_rule.period_to.slice(8, 10)}/${data.late_rule.period_to.slice(5, 7)}; later days are paid as present (approved unpaid leave on them is cut next month). ` : ''} {data.locked ? 'HR has locked this month for salary.' : 'HR can still correct days until the month is locked for salary.'} Something wrong? Tell HR.</Text>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  nav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', backgroundColor: Colors.cardBackground, borderRadius: 14, padding: 8, borderWidth: 1, borderColor: Colors.border },
  navBtn: { padding: 8 },
  navTxt: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { flexGrow: 1, minWidth: '30%', borderRadius: 12, paddingVertical: 10, alignItems: 'center' },
  chipN: { fontSize: 20, fontWeight: '800' },
  chipL: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  note: { fontSize: 13, color: '#6D28D9', backgroundColor: '#F5F3FF', borderRadius: 12, padding: 12 },
  err: { color: Colors.error, textAlign: 'center', marginTop: 30 },
  foot: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 17 },
});
