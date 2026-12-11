// pt.639 — Workload: how many open tickets each person of a department holds, per issue type (HR / admins: every department;
// a department's Level 1, 2 and 3 people: their own). Numbers only — no ticket contents.
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Person = { employee_id: string; name: string; role: string; away_until?: string | null; open: number; not_started: number; types: { code: string; name: string; n: number }[] };
type Line = { code: string; name: string; open: number; goes_to: string; backup?: string | null; backup_hours?: number | null };
type Dept = { category: string; name: string; share_by: string; level_1: string[]; open: number; unassigned: number; people: Person[]; types: Line[] };

const SHARE: Record<string, string> = { fewest: 'whoever has the fewest open tickets', turns: 'strict turns, one after another' };
const tid = (v: string) => String(v).replace(/[^a-z0-9_]+/gi, '-');

function PersonRow({ p, dept, most }: { p: Person; dept: string; most: number }) {
  return (
    <View style={s.person} testID={`workload-${tid(dept)}-${p.employee_id}`}>
      <View style={s.personTop}>
        <View style={{ flex: 1 }}>
          <Text style={s.personName} numberOfLines={1}>{p.name}</Text>
          <Text style={s.personRole}>{p.role}{p.not_started ? ` · ${p.not_started} not started` : ''}</Text>
        </View>
        <Text style={s.personOpen} testID={`workload-${tid(dept)}-${p.employee_id}-open`}>{p.open}</Text>
      </View>
      <View style={s.barTrack}><View style={[s.barFill, { width: `${most ? Math.round((p.open / most) * 100) : 0}%` }]} /></View>
      {!!p.away_until && (
        <View style={s.away} testID={`workload-${tid(dept)}-${p.employee_id}-away`}>
          <Ionicons name="airplane-outline" size={12} color="#92400E" />
          <Text style={s.awayText}>On leave until {p.away_until} — new tickets go to the backup / Level 1</Text>
        </View>
      )}
      {p.types.length > 0 && <Text style={s.personTypes}>{p.types.map((t) => `${t.name} × ${t.n}`).join(' · ')}</Text>}
    </View>
  );
}

export default function WorkloadScreen() {
  const [depts, setDepts] = useState<Dept[] | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try {
      const r = await api.get('/ticket-workload');
      setDepts(r.data?.departments || []);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not load the workload');
      setDepts(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <SafeAreaView style={s.container} testID="workload-screen">
      <View style={s.header}>
        <BackButton />
        <Text style={s.headerTitle}>Workload</Text>
        <View style={{ width: 40 }} />
      </View>
      {loading ? (
        <ActivityIndicator style={{ marginTop: 40 }} color={Colors.primary} />
      ) : error ? (
        <Text style={s.error} testID="workload-error">{error}</Text>
      ) : (
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 80 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <Text style={s.lead}>Open tickets each person holds right now, by issue type.</Text>
          {(depts || []).map((d) => {
            const people = d.people.filter((p) => p.open > 0 || p.role === 'Level 1');
            const most = Math.max(1, ...people.map((p) => p.open));
            const lines = d.types.filter((t) => t.open > 0 || t.goes_to !== 'Level 1' || !!t.backup);
            return (
              <View key={d.category} style={s.card} testID={`workload-dept-${tid(d.category)}`}>
                <View style={s.deptTop}>
                  <Text style={s.deptName} numberOfLines={1}>{d.name}</Text>
                  <Text style={s.deptOpen} testID={`workload-dept-${tid(d.category)}-open`}>{d.open} open</Text>
                </View>
                {d.level_1.length > 1 && <Text style={s.share} testID={`workload-dept-${tid(d.category)}-share`}>{d.level_1.length} Level 1 people share the new tickets — {SHARE[d.share_by] || d.share_by}</Text>}
                {d.unassigned > 0 && <Text style={s.nobody} testID={`workload-dept-${tid(d.category)}-unassigned`}>{d.unassigned} with nobody yet</Text>}
                {people.length === 0 ? <Text style={s.empty}>No Level 1 person is set and no ticket is open.</Text>
                  : people.map((p) => <PersonRow key={p.employee_id} p={p} dept={d.category} most={most} />)}
                {lines.length > 0 && (
                  <View style={s.lines} testID={`workload-dept-${tid(d.category)}-lines`}>
                    <Text style={s.linesTitle}>Issue types</Text>
                    {lines.map((t) => (
                      <View key={t.code} style={s.line}>
                        <Text style={s.lineName} numberOfLines={2}>{t.name}</Text>
                        <Text style={s.lineWho} numberOfLines={3}>{t.goes_to}{t.backup ? ` · backup ${t.backup}${t.backup_hours ? ` after ${t.backup_hours} h` : ''}` : ''}</Text>
                        <Text style={s.lineOpen}>{t.open}</Text>
                      </View>
                    ))}
                  </View>
                )}
              </View>
            );
          })}
          {(depts || []).length === 0 && <Text style={s.empty}>No department to show.</Text>}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  lead: { fontSize: 13, color: Colors.textSecondary, marginBottom: 12 },
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: Colors.border, marginBottom: 14 },
  deptTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  deptName: { flex: 1, fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  deptOpen: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  share: { fontSize: 12, color: '#0F766E', marginTop: 4 },
  nobody: { fontSize: 12, fontWeight: '700', color: '#B91C1C', marginTop: 4 },
  person: { paddingTop: 12, marginTop: 12, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  personTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  personName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  personRole: { fontSize: 12, color: Colors.textSecondary, marginTop: 1 },
  personOpen: { fontSize: 22, fontWeight: '800', color: Colors.textPrimary, minWidth: 34, textAlign: 'right' },
  barTrack: { height: 6, borderRadius: 3, backgroundColor: '#F1F5F9', marginTop: 8, overflow: 'hidden' },
  barFill: { height: 6, borderRadius: 3, backgroundColor: Colors.primary },
  away: { flexDirection: 'row', alignItems: 'center', gap: 5, alignSelf: 'flex-start', backgroundColor: '#FEF3C7', borderRadius: 8, paddingVertical: 3, paddingHorizontal: 8, marginTop: 8 },
  awayText: { fontSize: 11.5, fontWeight: '600', color: '#92400E', flexShrink: 1 },
  personTypes: { fontSize: 12, color: '#334155', marginTop: 8, lineHeight: 17 },
  lines: { marginTop: 14, paddingTop: 12, borderTopWidth: 1, borderTopColor: '#E2E8F0' },
  linesTitle: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, marginBottom: 4 },
  line: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6 },
  lineName: { flex: 1.3, fontSize: 12.5, fontWeight: '600', color: Colors.textPrimary },
  lineWho: { flex: 1.2, fontSize: 12, color: Colors.textSecondary },
  lineOpen: { width: 28, fontSize: 13, fontWeight: '800', color: Colors.textPrimary, textAlign: 'right' },
  empty: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 14 },
  error: { margin: 24, fontSize: 14, color: '#B91C1C', textAlign: 'center' },
});
