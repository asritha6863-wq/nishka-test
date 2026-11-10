/**
 * Top Salespeople — cross-branch leaderboard.
 *
 * Powers the "Top Salespeople" tile on the Director home. Calls the new
 * /api/sales-dashboard/top-salespeople endpoint and renders the top N
 * rows with rank, name, branch, sales, GP, pieces.
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { PdfDownloadButton } from '../../components/PdfDownloadButton';
import { useAuthStore } from '../../store/authStore';
import { isoToDisplayDate } from '../../utils/dateFormat';

const MONTHS = [
  { label: 'All Year', value: 0 }, { label: 'Jan', value: 1 }, { label: 'Feb', value: 2 },
  { label: 'Mar', value: 3 }, { label: 'Apr', value: 4 }, { label: 'May', value: 5 },
  { label: 'Jun', value: 6 }, { label: 'Jul', value: 7 }, { label: 'Aug', value: 8 },
  { label: 'Sep', value: 9 }, { label: 'Oct', value: 10 }, { label: 'Nov', value: 11 }, { label: 'Dec', value: 12 },
];

type SortKey = 'sales' | 'gp' | 'pieces' | 'bills' | 'schemes';

type Row = {
  rank: number;
  employee_id: string;
  name: string;
  designation?: string;
  primary_branch: string;
  branches: string[];
  total_sales: number;
  total_gp: number;
  gp_pct: number;
  total_pieces: number;
  total_bills: number;
};

const MEDAL_COLORS = ['#F59E0B', '#9CA3AF', '#B45309'];  // gold, silver, bronze

export default function TopSalespeoplePage() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [sortBy, setSortBy] = useState<SortKey>('gp');
  const [limit, setLimit] = useState(10);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [rows, setRows] = useState<Row[]>([]);
  const [window, setWindow] = useState<{ from: string; to: string } | null>(null);
  const [scheme, setScheme] = useState<Record<string, any>>({});  // pt.381
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id;

  const buildDateParams = () => {
    if (month > 0) {
      const sd = new Date(year, month - 1, 1).toISOString().slice(0, 10);
      const ed = new Date(year, month, 0).toISOString().slice(0, 10);
      return { start_date: sd, end_date: ed };
    }
    return { start_date: `${year}-01-01`, end_date: `${year}-12-31` };
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [r, sch] = await Promise.all([
        api.get('/sales-dashboard/top-salespeople', { params: { ...buildDateParams(), sort_by: sortBy === 'schemes' ? 'gp' : sortBy, limit: sortBy === 'schemes' ? 50 : limit, employee_id: eid } }),
        // pt.381 — scheme AED vs target for the month view (year view: current month)
        api.get('/scheme-targets/month', { params: { year, month: month > 0 ? month : (now.getMonth() + 1), employee_id: eid } }).catch(() => ({ data: { rows: [] } })),
      ]);
      const sm: Record<string, any> = {};
      (sch.data?.rows || []).forEach((x: any) => { if (x.employee_id) sm[x.employee_id] = x; sm['N:' + (x.name || '').toUpperCase()] = x; });
      setScheme(sm);
      let results: Row[] = r.data?.results || [];
      if (sortBy === 'schemes') {
        const val = (x: Row) => (sm[x.employee_id] || sm['N:' + (x.name || '').toUpperCase()])?.actual || 0;
        results = [...results].sort((a, b) => val(b) - val(a)).slice(0, limit).map((x, i) => ({ ...x, rank: i + 1 }));
      }
      setRows(results);
      setWindow({ from: r.data?.date_from || '', to: r.data?.date_to || '' });
    } catch (e) {
      console.error('leaderboard load', e);
      setRows([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [year, month, sortBy, limit, eid]);

  useEffect(() => { load(); }, [load]);

  const sortLabel = (k: SortKey) => ({ sales: 'Sales', gp: 'GP', pieces: 'Pieces', bills: 'Bills', schemes: 'Schemes' }[k]);

  return (
    <SafeAreaView style={styles.container} testID="top-salespeople-page">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.title}>Top Salespeople</Text>
        <PdfDownloadButton
          endpoint="/sales-dashboard/top-salespeople-pdf"
          params={{
            ...(month > 0
              ? { start_date: `${year}-${String(month).padStart(2,'0')}-01`,
                  end_date:   `${year}-${String(month).padStart(2,'0')}-31` }
              : { start_date: `${year}-01-01`, end_date: `${year}-12-31` }),
            sort_by: sortBy, limit: limit, employee_id: eid,
          }}
          label="PDF"
          testID="top-pdf-btn"
        />
      </View>

      <ScrollView
        style={{ flex: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        contentContainerStyle={{ padding: 12, paddingBottom: 80 }}
      >
        {/* Period */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Period</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              {MONTHS.map(m => (
                <TouchableOpacity
                  key={m.value}
                  onPress={() => setMonth(m.value)}
                  style={[styles.chip, month === m.value && styles.chipActive]}
                  testID={`top-month-${m.value}`}
                >
                  <Text style={[styles.chipText, month === m.value && styles.chipTextActive]}>{m.label}</Text>
                </TouchableOpacity>
              ))}
            </View>
          </ScrollView>
          <View style={{ flexDirection: 'row', gap: 6, marginTop: 6 }}>
            {[year - 1, year, year + 1].map(y => (
              <TouchableOpacity
                key={y} onPress={() => setYear(y)}
                style={[styles.chip, year === y && styles.chipActive]}
              >
                <Text style={[styles.chipText, year === y && styles.chipTextActive]}>{y}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>

        {/* Sort + limit */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Rank by</Text>
          <View style={{ flexDirection: 'row', gap: 6, marginTop: 4 }}>
            {(['sales', 'gp', 'pieces', 'bills', 'schemes'] as SortKey[]).map(k => (
              <TouchableOpacity
                key={k} onPress={() => setSortBy(k)}
                style={[styles.chip, sortBy === k && styles.chipActive]}
                testID={`top-sort-${k}`}
              >
                <Text style={[styles.chipText, sortBy === k && styles.chipTextActive]}>{sortLabel(k)}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 6, marginTop: 6 }}>
            {[10, 25, 50].map(n => (
              <TouchableOpacity
                key={n} onPress={() => setLimit(n)}
                style={[styles.chip, limit === n && styles.chipActive]}
              >
                <Text style={[styles.chipText, limit === n && styles.chipTextActive]}>Top {n}</Text>
              </TouchableOpacity>
            ))}
          </View>
          {window ? (
            <Text style={styles.windowText} testID="top-window-text">
              Window: {isoToDisplayDate(window.from)} → {isoToDisplayDate(window.to)}
            </Text>
          ) : null}
        </View>

        {/* Leaderboard */}
        {loading ? (
          <View style={{ padding: 40, alignItems: 'center' }}>
            <ActivityIndicator size="large" color={Colors.primary} />
          </View>
        ) : rows.length === 0 ? (
          <View style={styles.card}>
            <Text style={{ textAlign: 'center', color: '#6B7280', padding: 20 }}>
              No salespeople matched this window. Try expanding the period.
            </Text>
          </View>
        ) : (
          rows.map((r) => {
            const medalColor = r.rank <= 3 ? MEDAL_COLORS[r.rank - 1] : '#E5E7EB';
            return (
              <View key={r.rank + (r.employee_id || r.name)} style={styles.rowCard} testID={`top-row-${r.rank}`}>
                <View style={[styles.rankBadge, { backgroundColor: medalColor }]}>
                  <Text style={[styles.rankText, { color: r.rank <= 3 ? '#FFF' : '#374151' }]}>
                    {r.rank}
                  </Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                    <Text style={styles.rowName} numberOfLines={1}>{r.name}</Text>
                    {r.employee_id ? (
                      <Text style={styles.rowEid}>· {r.employee_id}</Text>
                    ) : null}
                  </View>
                  <Text style={styles.rowMeta}>
                    {r.primary_branch || '—'}
                    {r.designation ? ` · ${r.designation}` : ''}
                  </Text>
                  <View style={{ flexDirection: 'row', gap: 14, marginTop: 6, flexWrap: 'wrap' }}>
                    <View style={styles.metric}>
                      <View style={styles.amountRow}>
                        <DirhamSymbol size={13} color="#0F766E" />
                        <Text style={[styles.metricVal, { color: '#0F766E' }]}>
                          {Math.round(r.total_sales).toLocaleString()}
                        </Text>
                      </View>
                      <Text style={styles.metricLabel}>Sales</Text>
                    </View>
                    <View style={styles.metric}>
                      <View style={styles.amountRow}>
                        <DirhamSymbol size={13} color="#9D174D" />
                        <Text style={[styles.metricVal, { color: '#9D174D' }]}>
                          {Math.round(r.total_gp).toLocaleString()}
                        </Text>
                      </View>
                      <Text style={styles.metricLabel}>GP · {r.gp_pct}%</Text>
                    </View>
                    <View style={styles.metric}>
                      <Text style={styles.metricVal}>{r.total_pieces}</Text>
                      <Text style={styles.metricLabel}>Pieces</Text>
                    </View>
                    {(() => {
                      const sr = scheme[r.employee_id] || scheme['N:' + (r.name || '').toUpperCase()];
                      if (!sr || (!sr.actual && !sr.target)) return null;
                      const pct = sr.target > 0 ? Math.round((sr.actual / sr.target) * 100) : null;
                      return (
                        <View style={styles.metric} testID={`top-scheme-${r.employee_id || r.rank}`}>
                          <View style={styles.amountRow}>
                            <DirhamSymbol size={13} color="#BE185D" />
                            <Text style={[styles.metricVal, { color: '#BE185D' }]}>{Math.round(sr.actual).toLocaleString()}</Text>
                          </View>
                          <Text style={styles.metricLabel}>Schemes · {sr.count}{pct !== null ? ` · ${pct}% of target` : ''}</Text>
                        </View>
                      );
                    })()}
                  </View>
                </View>
              </View>
            );
          })
        )}

        <View style={styles.footnote}>
          <Ionicons name="information-circle" size={14} color="#9CA3AF" />
          <Text style={styles.footnoteText}>
            Ranking is across all branches. Primary branch shown is where the
            salesperson logged the most invoices in the window.
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 17, fontWeight: '800', color: Colors.textPrimary, textAlign: 'center' },

  card: { backgroundColor: '#FFF', borderRadius: 12, padding: 10, marginBottom: 10 },
  cardTitle: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginBottom: 6, textTransform: 'uppercase' },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 16, backgroundColor: '#F3F4F6' },
  chipActive: { backgroundColor: Colors.primary },
  chipText: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  chipTextActive: { color: '#FFF' },
  windowText: { fontSize: 11, color: '#9CA3AF', marginTop: 8, fontStyle: 'italic' },

  rowCard: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, backgroundColor: '#FFF', padding: 12, borderRadius: 12, marginBottom: 8 },
  rankBadge: { width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center' },
  rankText: { fontSize: 14, fontWeight: '800' },
  rowName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  rowEid: { fontSize: 11, color: '#6B7280' },
  rowMeta: { fontSize: 11, color: '#6B7280', marginTop: 2 },
  metric: { },
  metricVal: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  metricLabel: { fontSize: 10, color: '#6B7280', marginTop: 1 },
  amountRow: { flexDirection: 'row', alignItems: 'baseline', gap: 3 },

  footnote: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 12, padding: 8, backgroundColor: '#F9FAFB', borderRadius: 8 },
  footnoteText: { fontSize: 11, color: '#6B7280', flex: 1 },
});
