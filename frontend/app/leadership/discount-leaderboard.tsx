import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';

interface Row {
  salesperson: string;
  branches: string[];
  net_amount: number;
  making_amt: number;
  collected_making: number;
  discount: number;
  gold_gp: number;
  gp_percent: number;
  making_discount_pct: number;
  net_discount_pct: number;
  invoice_count: number;
  months_active: number;
}

interface Summary {
  total_discount: number;
  total_net_amount: number;
  weighted_making_discount_pct: number;
  weighted_net_discount_pct: number;
  salesperson_count: number;
}

type SortKey =
  | 'discount'
  | 'making_disc_pct'
  | 'net_disc_pct'
  | 'net_amount'
  | 'gp_percent';

const SORTS: { key: SortKey; label: string }[] = [
  { key: 'discount', label: 'Discount AED' },
  { key: 'making_disc_pct', label: 'Making Disc %' },
  { key: 'net_disc_pct', label: 'Net Disc %' },
  { key: 'net_amount', label: 'Net Sale' },
  { key: 'gp_percent', label: 'GP % (Worst)' },
];

const MONTHS = [
  'All', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

export default function DiscountLeaderboard() {
  const [rows, setRows] = useState<Row[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [years, setYears] = useState<number[]>([]);
  const [year, setYear] = useState<number | 'all'>('all');
  const [month, setMonth] = useState<number | 'all'>('all');
  const [sortBy, setSortBy] = useState<SortKey>('discount');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const params: any = { sort_by: sortBy, limit: 50 };
      if (year !== 'all') params.year = year;
      if (month !== 'all') params.month = month;
      const [board, gpRes] = await Promise.all([
        api.get('/reports/salesperson-discounts', { params }),
        api.get('/gold-sales/gp'),
      ]);
      setRows(board.data?.rows || []);
      setSummary(board.data?.summary || null);
      const yset = new Set<number>();
      (gpRes.data?.rows || []).forEach((r: any) => yset.add(r.year));
      setYears(Array.from(yset).sort((a, b) => b - a));
    } catch (e) {
      console.log('discount-leaderboard load error', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [sortBy, year, month]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const fmt = (n: number) =>
    new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

  const discTone = (pct: number, kind: 'making' | 'net'): 'success' | 'warning' | 'error' => {
    if (kind === 'making') {
      if (pct > 50) return 'error';
      if (pct > 30) return 'warning';
      return 'success';
    }
    if (pct > 7) return 'error';
    if (pct > 4) return 'warning';
    return 'success';
  };

  const topDiscounter = useMemo(() => rows[0] || null, [rows]);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Discount Leaderboard</Text>
          <Text style={styles.headerSub}>Top discounters from gold sales</Text>
        </View>
      </View>

      {loading ? (
        <View style={styles.centerFill}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => { setRefreshing(true); load(); }}
            />
          }
        >
          {/* KPI strip */}
          <View style={styles.kpiStrip}>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Discount</Text>
              <Text style={styles.kpiVal}>AED {fmt(summary?.total_discount || 0)}</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Net Sale</Text>
              <Text style={styles.kpiVal}>AED {fmt(summary?.total_net_amount || 0)}</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Avg Mk Disc%</Text>
              <Text style={[styles.kpiVal, { color: Colors.warning }]}>
                {(summary?.weighted_making_discount_pct || 0).toFixed(1)}%
              </Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>People</Text>
              <Text style={styles.kpiVal}>{summary?.salesperson_count || 0}</Text>
            </View>
          </View>

          {/* Year filter */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.pillRow}
          >
            <TouchableOpacity
              style={[styles.pill, year === 'all' && styles.pillActive]}
              onPress={() => setYear('all')}
              data-testid="lb-year-all"
            >
              <Text style={[styles.pillText, year === 'all' && styles.pillTextActive]}>All Years</Text>
            </TouchableOpacity>
            {years.map(y => (
              <TouchableOpacity
                key={y}
                style={[styles.pill, year === y && styles.pillActive]}
                onPress={() => setYear(y)}
                data-testid={`lb-year-${y}`}
              >
                <Text style={[styles.pillText, year === y && styles.pillTextActive]}>{y}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>

          {/* Month filter (only when a year is selected) */}
          {year !== 'all' && (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.pillRow}
            >
              {MONTHS.map((m, idx) => (
                <TouchableOpacity
                  key={m}
                  style={[styles.pill, (idx === 0 ? month === 'all' : month === idx) && styles.pillActive]}
                  onPress={() => setMonth(idx === 0 ? 'all' : idx)}
                  data-testid={`lb-month-${idx}`}
                >
                  <Text style={[styles.pillText, (idx === 0 ? month === 'all' : month === idx) && styles.pillTextActive]}>{m}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          )}

          {/* Sort filter */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.pillRow}
          >
            {SORTS.map(s => (
              <TouchableOpacity
                key={s.key}
                style={[styles.pill, sortBy === s.key && styles.pillSortActive]}
                onPress={() => setSortBy(s.key)}
                data-testid={`lb-sort-${s.key}`}
              >
                <Ionicons
                  name="swap-vertical"
                  size={11}
                  color={sortBy === s.key ? '#fff' : Colors.textSecondary}
                  style={{ marginRight: 4 }}
                />
                <Text style={[styles.pillText, sortBy === s.key && styles.pillTextActive]}>{s.label}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>

          {/* Top discounter spotlight */}
          {topDiscounter && sortBy === 'discount' && (
            <View style={styles.spotlight} data-testid="lb-spotlight">
              <View style={styles.spotlightHead}>
                <Ionicons name="trophy" size={18} color="#B45309" />
                <Text style={styles.spotlightLabel}>Top Discounter</Text>
              </View>
              <Text style={styles.spotlightName}>{topDiscounter.salesperson}</Text>
              <Text style={styles.spotlightSub}>
                AED {fmt(topDiscounter.discount)} given across {topDiscounter.invoice_count} invoices
              </Text>
            </View>
          )}

          {/* Leaderboard list */}
          {rows.length === 0 ? (
            <View style={styles.centerFill}>
              <Ionicons name="podium-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyTitle}>No salesperson data yet</Text>
              <Text style={styles.emptySub}>
                Re-upload the Gold Sales Excel to populate the leaderboard.
              </Text>
            </View>
          ) : (
            rows.map((r, i) => (
              <View
                key={r.salesperson}
                style={styles.row}
                data-testid={`lb-row-${r.salesperson}`}
              >
                <View style={styles.rank}>
                  <Text style={[styles.rankText, i < 3 && { color: Colors.primary }]}>
                    #{i + 1}
                  </Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={styles.rowHead}>
                    <Text style={styles.rowName}>{r.salesperson}</Text>
                    <Text style={styles.rowDisc}>AED {fmt(r.discount)}</Text>
                  </View>
                  <View style={styles.rowMeta}>
                    <Text style={styles.metaText}>
                      Net AED {fmt(r.net_amount)}
                    </Text>
                    <Text style={styles.metaDot}>•</Text>
                    <Text style={styles.metaText}>{r.invoice_count} inv</Text>
                    <Text style={styles.metaDot}>•</Text>
                    <Text style={styles.metaText}>{r.branches.join(', ')}</Text>
                  </View>
                  <View style={styles.chipRow}>
                    <Chip
                      tone={discTone(r.making_discount_pct, 'making')}
                      label={`Mk ${r.making_discount_pct.toFixed(1)}%`}
                      size="sm"
                    />
                    <Chip
                      tone={discTone(r.net_discount_pct, 'net')}
                      label={`Net ${r.net_discount_pct.toFixed(2)}%`}
                      size="sm"
                    />
                    <Chip
                      tone={r.gp_percent < 2 ? 'error' : r.gp_percent < 5 ? 'warning' : 'success'}
                      label={`GP ${r.gp_percent.toFixed(2)}%`}
                      size="sm"
                    />
                  </View>
                </View>
              </View>
            ))
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32, gap: 10 },
  emptyTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginTop: 8 },
  emptySub: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
  kpiStrip: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  kpi: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  kpiLabel: { fontSize: 10, color: Colors.textSecondary, textTransform: 'uppercase' },
  kpiVal: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  pillRow: { gap: 8, paddingRight: 8, marginBottom: 10 },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 14,
    backgroundColor: '#F3F4F6',
  },
  pillActive: { backgroundColor: Colors.primary },
  pillSortActive: { backgroundColor: Colors.primaryDark },
  pillText: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  pillTextActive: { color: '#fff' },
  spotlight: {
    backgroundColor: '#FEF3C7',
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#FCD34D',
  },
  spotlightHead: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 6 },
  spotlightLabel: { fontSize: 11, fontWeight: '700', color: '#92400E', textTransform: 'uppercase' },
  spotlightName: { fontSize: 18, fontWeight: '700', color: '#92400E' },
  spotlightSub: { fontSize: 12, color: '#92400E', marginTop: 2 },
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  rank: {
    width: 36,
    alignItems: 'center',
    paddingTop: 4,
  },
  rankText: { fontSize: 13, fontWeight: '800', color: Colors.textSecondary },
  rowHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 },
  rowName: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  rowDisc: { fontSize: 14, fontWeight: '700', color: Colors.error },
  rowMeta: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 2, flexWrap: 'wrap' },
  metaText: { fontSize: 11, color: Colors.textSecondary },
  metaDot: { color: Colors.textDisabled },
  chipRow: { flexDirection: 'row', gap: 6, marginTop: 8, flexWrap: 'wrap' },
});
