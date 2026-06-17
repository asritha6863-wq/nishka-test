import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { fmtDateTime } from '../../utils/dateFormat';

const MONTHS = ['All', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

type AuditEntry = {
  employee_name: string; branch: string; year: number; month: number;
  field_label: string; old_value: number; new_value: number; delta: number;
  changed_by_label: string; changed_at: string;
};

/**
 * Target Audit Log (read-only) — Directors see the full history of Sales / GP
 * target changes for the branches they lead (server-side scoped via viewer_id).
 * Admins / COO / HR see all branches.
 */
export default function TargetAuditPage() {
  const user = useAuthStore((state) => state.user);
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(0); // 0 = all
  const [search, setSearch] = useState('');
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [scope, setScope] = useState<string[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    setLoading(true);
    try {
      const params: any = { viewer_id: user.employee_id, year, meaningful_only: true, limit: 500 };
      if (month > 0) params.month = month;
      const r = await api.get('/sales-dashboard/targets/audit-log', { params });
      setEntries(r.data?.entries || []);
      setScope(r.data?.scope_branches ?? null);
    } catch (e) {
      setEntries([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, year, month]);

  useEffect(() => { load(); }, [load]);

  const q = search.trim().toUpperCase();
  const list = entries.filter((e) => {
    if (!q) return true;
    return ((e.employee_name || '') + ' ' + (e.changed_by_label || '') + ' ' + (e.branch || '')).toUpperCase().includes(q);
  });
  const people = new Set(list.map((e) => e.employee_name)).size;
  const fmtAed = (n: number) => (n === null || n === undefined) ? '—' : 'AED ' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1, marginLeft: 8 }}>
          <Text style={styles.title} data-testid="target-audit-title">Target Audit Log</Text>
          <Text style={styles.subtitle}>
            {scope === null ? 'All branches' : (scope.length ? scope.join(' · ') : 'No branches in your scope')}
          </Text>
        </View>
      </View>

      <View style={styles.filters}>
        <View style={styles.yearRow}>
          {[now.getFullYear(), now.getFullYear() - 1].map((y) => (
            <TouchableOpacity key={y} onPress={() => setYear(y)} style={[styles.chip, year === y && styles.chipActive]} data-testid={`ta-year-${y}`}>
              <Text style={[styles.chipTxt, year === y && styles.chipTxtActive]}>{y}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }} style={{ marginTop: 8 }}>
          {MONTHS.map((m, i) => (
            <TouchableOpacity key={m} onPress={() => setMonth(i)} style={[styles.chip, month === i && styles.chipActive]} data-testid={`ta-month-${i}`}>
              <Text style={[styles.chipTxt, month === i && styles.chipTxtActive]}>{m}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
        <TextInput
          value={search}
          onChangeText={setSearch}
          placeholder="Search salesperson / changed-by…"
          placeholderTextColor="#9CA3AF"
          style={styles.searchInput}
          data-testid="ta-search-input"
          autoCapitalize="characters"
        />
      </View>

      {loading ? (
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : (
        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: 14, paddingBottom: 40 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          <View style={styles.summaryRow}>
            <View style={[styles.summaryCard, { borderLeftColor: '#D4A017' }]}>
              <Text style={styles.summaryLabel}>CHANGES</Text><Text style={styles.summaryVal}>{list.length}</Text>
            </View>
            <View style={[styles.summaryCard, { borderLeftColor: '#4361ee' }]}>
              <Text style={styles.summaryLabel}>SALESPEOPLE</Text><Text style={styles.summaryVal}>{people}</Text>
            </View>
          </View>

          {list.length === 0 ? (
            <View style={styles.center} data-testid="ta-empty">
              <Ionicons name="receipt-outline" size={42} color="#CBD5E1" />
              <Text style={styles.emptyTxt}>No target changes for this period.</Text>
            </View>
          ) : (
            list.map((e, i) => {
              const up = (e.delta || 0) >= 0;
              const deltaColor = (e.delta || 0) === 0 ? '#94A3B8' : (up ? '#15803D' : '#B91C1C');
              const fieldColor = e.field_label === 'GP Target' ? '#7C3AED' : '#1565C0';
              return (
                <View key={i} style={styles.row} data-testid={`ta-row-${i}`}>
                  <View style={styles.rowTop}>
                    <Text style={styles.empName} numberOfLines={1}>{e.employee_name}</Text>
                    <Text style={[styles.fieldTag, { color: fieldColor }]}>{e.field_label}</Text>
                  </View>
                  <Text style={styles.meta}>{e.branch} · {fmtDateTime(e.changed_at)} · by {e.changed_by_label}</Text>
                  <View style={styles.rowBottom}>
                    <Text style={styles.oldVal}>{fmtAed(e.old_value)}</Text>
                    <Ionicons name="arrow-forward" size={13} color="#94A3B8" style={{ marginHorizontal: 6 }} />
                    <Text style={styles.newVal}>{fmtAed(e.new_value)}</Text>
                    <Text style={[styles.delta, { color: deltaColor }]}>
                      {(e.delta || 0) === 0 ? '·' : (up ? '▲ +' : '▼ ')}{e.delta === 0 ? '' : Number(e.delta).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                    </Text>
                  </View>
                </View>
              );
            })
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F5F5F0' },
  header: { flexDirection: 'row', alignItems: 'center', padding: 14, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  title: { fontSize: 18, fontWeight: '800', color: '#1A1A2E' },
  subtitle: { fontSize: 12, color: '#64748B', marginTop: 2 },
  filters: { padding: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  yearRow: { flexDirection: 'row', gap: 6 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 14, backgroundColor: '#F1F5F9', borderWidth: 1, borderColor: '#E5E7EB' },
  chipActive: { backgroundColor: '#1A1A2E', borderColor: '#1A1A2E' },
  chipTxt: { fontSize: 12, fontWeight: '700', color: '#475569' },
  chipTxtActive: { color: '#fff' },
  searchInput: { marginTop: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 9, fontSize: 13, color: '#1A1A2E' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 40 },
  emptyTxt: { color: '#94A3B8', fontSize: 13, marginTop: 10 },
  summaryRow: { flexDirection: 'row', gap: 10, marginBottom: 14 },
  summaryCard: { flex: 1, backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderLeftWidth: 4, borderRadius: 10, padding: 12 },
  summaryLabel: { fontSize: 10, fontWeight: '700', color: '#94A3B8', letterSpacing: 0.5 },
  summaryVal: { fontSize: 20, fontWeight: '800', color: '#1A1A2E', marginTop: 2 },
  row: { backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: '#F1F5F9' },
  rowTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  empName: { flex: 1, fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  fieldTag: { fontSize: 11, fontWeight: '700', marginLeft: 8 },
  meta: { fontSize: 11, color: '#64748B', marginTop: 3 },
  rowBottom: { flexDirection: 'row', alignItems: 'center', marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  oldVal: { fontSize: 12, color: '#94A3B8' },
  newVal: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  delta: { marginLeft: 'auto', fontSize: 12, fontWeight: '700' },
});
