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

interface GPRow {
  branch: string;
  year: number;
  purity: string;
  gp_percent: number;
  net_amount: number;
  gold_gp: number;
  making_profit: number;
  stone_profit: number;
  making_amt?: number;
  collected_making?: number;
  discount?: number;
  making_discount_pct?: number;
  net_discount_pct?: number;
}

interface NetRow {
  branch: string;
  year: number;
  net_amount: number;
}

interface Settings {
  floors: Record<string, number>;
  ceiling_pct: number;
}

export default function GoldSalesAnalysis() {
  const [gpRows, setGpRows] = useState<GPRow[]>([]);
  const [netRows, setNetRows] = useState<NetRow[]>([]);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [year, setYear] = useState<number | 'all'>('all');

  const load = useCallback(async () => {
    try {
      const [gpRes, netRes, setRes] = await Promise.all([
        api.get('/gold-sales/gp'),
        api.get('/gold-sales/net'),
        api.get('/gp-alerts/settings'),
      ]);
      setGpRows(gpRes.data?.rows || []);
      setNetRows(netRes.data?.rows || []);
      setSettings(setRes.data || null);
    } catch (e) {
      console.log('gold-analysis load error', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load])
  );

  const years = useMemo(() => {
    const set = new Set<number>();
    gpRows.forEach(r => set.add(r.year));
    netRows.forEach(r => set.add(r.year));
    return Array.from(set).sort((a, b) => b - a);
  }, [gpRows, netRows]);

  const filteredGP = year === 'all' ? gpRows : gpRows.filter(r => r.year === year);
  const filteredNet = year === 'all' ? netRows : netRows.filter(r => r.year === year);

  // Group by branch
  const byBranch: Record<string, { gp: GPRow[]; net: number }> = {};
  filteredGP.forEach(r => {
    if (!byBranch[r.branch]) byBranch[r.branch] = { gp: [], net: 0 };
    byBranch[r.branch].gp.push(r);
  });
  filteredNet.forEach(r => {
    if (!byBranch[r.branch]) byBranch[r.branch] = { gp: [], net: 0 };
    byBranch[r.branch].net += r.net_amount;
  });

  const branches = Object.keys(byBranch).sort();

  // KPIs
  const totalNet = filteredNet.reduce((s, r) => s + (r.net_amount || 0), 0);
  const totalGoldGP = filteredGP.reduce((s, r) => s + (r.gold_gp || 0), 0);
  const avgGP = totalNet > 0 ? (totalGoldGP / totalNet) * 100 : 0;
  const alertCount = filteredGP.filter(r => {
    const floor = settings?.floors?.[r.purity] ?? 0;
    return r.gp_percent < floor || r.gp_percent > (settings?.ceiling_pct ?? 60);
  }).length;

  const fmt = (n: number) =>
    new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

  const purityTone = (r: GPRow): 'success' | 'warning' | 'error' => {
    const floor = settings?.floors?.[r.purity] ?? 0;
    const ceil = settings?.ceiling_pct ?? 60;
    if (r.gp_percent < floor) return 'error';
    if (r.gp_percent > ceil) return 'warning';
    return 'success';
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Gold Sales Analysis</Text>
          <Text style={styles.headerSub}>GP% by branch × purity × year</Text>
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
              onRefresh={() => {
                setRefreshing(true);
                load();
              }}
            />
          }
        >
          {/* KPI strip */}
          <View style={styles.kpiStrip}>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Net Sale</Text>
              <Text style={styles.kpiVal}>AED {fmt(totalNet)}</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Gold GP</Text>
              <Text style={styles.kpiVal}>AED {fmt(totalGoldGP)}</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Avg GP%</Text>
              <Text style={[styles.kpiVal, { color: Colors.primary }]}>
                {avgGP.toFixed(2)}%
              </Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Alerts</Text>
              <Text
                style={[
                  styles.kpiVal,
                  { color: alertCount > 0 ? Colors.error : Colors.success },
                ]}
              >
                {alertCount}
              </Text>
            </View>
          </View>

          {/* Year filter */}
          {years.length > 0 && (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.yearRow}
            >
              <TouchableOpacity
                style={[styles.yearPill, year === 'all' && styles.yearPillActive]}
                onPress={() => setYear('all')}
                data-testid="gold-year-all"
              >
                <Text
                  style={[styles.yearPillText, year === 'all' && styles.yearPillTextActive]}
                >
                  All
                </Text>
              </TouchableOpacity>
              {years.map(y => (
                <TouchableOpacity
                  key={y}
                  style={[styles.yearPill, year === y && styles.yearPillActive]}
                  onPress={() => setYear(y)}
                  data-testid={`gold-year-${y}`}
                >
                  <Text
                    style={[styles.yearPillText, year === y && styles.yearPillTextActive]}
                  >
                    {y}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          )}

          {/* Formula card */}
          <View style={styles.formulaCard}>
            <Ionicons name="calculator-outline" size={18} color={Colors.primary} />
            <Text style={styles.formulaText}>
              GP = (Making Collected − Making Cost) + (Stone Charge − Stone Cost) / Net
            </Text>
          </View>

          {branches.length === 0 ? (
            <View style={styles.centerFill}>
              <Ionicons name="document-text-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyTitle}>No gold sales data yet</Text>
              <Text style={styles.emptySub}>
                Upload the Gold Sales Excel from the web portal to populate this view.
              </Text>
            </View>
          ) : (
            branches.map(b => {
              const block = byBranch[b];
              const branchGP = block.gp.reduce((s, r) => s + (r.gold_gp || 0), 0);
              const branchNet = block.gp.reduce((s, r) => s + (r.net_amount || 0), 0) || block.net;
              const branchGPPct = branchNet > 0 ? (branchGP / branchNet) * 100 : 0;
              return (
                <View key={b} style={styles.branchCard} data-testid={`gold-branch-${b}`}>
                  <View style={styles.branchHead}>
                    <Ionicons name="storefront-outline" size={18} color={Colors.primary} />
                    <Text style={styles.branchName}>{b}</Text>
                    <View style={styles.branchPct}>
                      <Text style={styles.branchPctLabel}>GP%</Text>
                      <Text style={styles.branchPctVal}>{branchGPPct.toFixed(2)}%</Text>
                    </View>
                  </View>

                  <View style={styles.branchMeta}>
                    <Text style={styles.metaText}>Net: AED {fmt(branchNet)}</Text>
                    <Text style={styles.metaDot}>•</Text>
                    <Text style={styles.metaText}>Gold GP: AED {fmt(branchGP)}</Text>
                  </View>
                  {(() => {
                    const mAmt = block.gp.reduce((s, r) => s + (r.making_amt || 0), 0);
                    const cMak = block.gp.reduce((s, r) => s + (r.collected_making || 0), 0);
                    const disc = block.gp.reduce((s, r) => s + (r.discount || 0), 0);
                    const mPct = mAmt ? ((mAmt - cMak) / mAmt) * 100 : 0;
                    const nPct = branchNet ? (disc / branchNet) * 100 : 0;
                    if (!mAmt && !disc) return null;
                    return (
                      <View style={styles.discRow}>
                        <View style={styles.discChip}>
                          <Text style={styles.discChipLabel}>Making Disc</Text>
                          <Text style={[styles.discChipVal, { color: mPct > 50 ? Colors.error : mPct > 30 ? Colors.warning : Colors.success }]}>{mPct.toFixed(1)}%</Text>
                        </View>
                        <View style={styles.discChip}>
                          <Text style={styles.discChipLabel}>Net Disc</Text>
                          <Text style={[styles.discChipVal, { color: nPct > 7 ? Colors.error : nPct > 4 ? Colors.warning : Colors.success }]}>{nPct.toFixed(2)}%</Text>
                        </View>
                        <View style={styles.discChip}>
                          <Text style={styles.discChipLabel}>Discount AED</Text>
                          <Text style={styles.discChipVal}>{fmt(disc)}</Text>
                        </View>
                      </View>
                    );
                  })()}

                  <View style={styles.purityTable}>
                    <View style={styles.thead}>
                      <Text style={[styles.th, { flex: 0.7 }]}>Purity</Text>
                      <Text style={[styles.th, { flex: 0.5 }]}>Yr</Text>
                      <Text style={[styles.th, { flex: 1, textAlign: 'right' }]}>Net</Text>
                      <Text style={[styles.th, { flex: 1, textAlign: 'right' }]}>GP</Text>
                      <Text style={[styles.th, { flex: 0.7, textAlign: 'right' }]}>GP%</Text>
                    </View>
                    {block.gp
                      .sort((a, c) =>
                        a.year === c.year ? a.purity.localeCompare(c.purity) : c.year - a.year
                      )
                      .map((r, i) => (
                        <View
                          key={`${r.branch}-${r.year}-${r.purity}-${i}`}
                          style={styles.trow}
                          data-testid={`gold-row-${b}-${r.year}-${r.purity}`}
                        >
                          <View style={{ flex: 0.7 }}>
                            <Chip
                              tone={purityTone(r)}
                              label={r.purity}
                              size="sm"
                            />
                          </View>
                          <Text style={[styles.td, { flex: 0.5 }]}>{r.year}</Text>
                          <Text style={[styles.td, { flex: 1, textAlign: 'right' }]}>
                            {fmt(r.net_amount)}
                          </Text>
                          <Text style={[styles.td, { flex: 1, textAlign: 'right' }]}>
                            {fmt(r.gold_gp)}
                          </Text>
                          <Text
                            style={[
                              styles.td,
                              {
                                flex: 0.7,
                                textAlign: 'right',
                                fontWeight: '700',
                                color:
                                  purityTone(r) === 'error'
                                    ? Colors.error
                                    : purityTone(r) === 'warning'
                                    ? Colors.warning
                                    : Colors.success,
                              },
                            ]}
                          >
                            {r.gp_percent.toFixed(2)}%
                          </Text>
                        </View>
                      ))}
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
  kpiStrip: {
    flexDirection: 'row',
    gap: 8,
    marginBottom: 12,
  },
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
  yearRow: { gap: 8, paddingRight: 8, marginBottom: 12 },
  yearPill: {
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 14,
    backgroundColor: '#F3F4F6',
  },
  yearPillActive: { backgroundColor: Colors.primary },
  yearPillText: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  yearPillTextActive: { color: '#fff' },
  formulaCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.primaryLighter + '40',
    borderRadius: 10,
    padding: 10,
    marginBottom: 14,
  },
  formulaText: { flex: 1, fontSize: 11, color: Colors.primaryDark, fontWeight: '500' },
  branchCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  branchHead: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 },
  branchName: {
    flex: 1,
    fontSize: 15,
    fontWeight: '700',
    color: Colors.textPrimary,
    letterSpacing: 0.5,
  },
  branchPct: {
    backgroundColor: Colors.primaryLighter + '60',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 10,
    alignItems: 'flex-end',
  },
  branchPctLabel: { fontSize: 9, color: Colors.textSecondary },
  branchPctVal: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  branchMeta: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 10 },
  discRow: { flexDirection: 'row', gap: 6, marginBottom: 10, flexWrap: 'wrap' },
  discChip: {
    flex: 1,
    minWidth: 80,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 6,
    backgroundColor: '#FAFAFA',
  },
  discChipLabel: { fontSize: 9, color: Colors.textSecondary, textTransform: 'uppercase', fontWeight: '700' },
  discChipVal: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  metaText: { fontSize: 11, color: Colors.textSecondary },
  metaDot: { color: Colors.textDisabled },
  purityTable: {
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    paddingTop: 6,
  },
  thead: {
    flexDirection: 'row',
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  th: {
    fontSize: 10,
    color: Colors.textSecondary,
    textTransform: 'uppercase',
    fontWeight: '700',
  },
  trow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: '#F3F4F6',
  },
  td: { fontSize: 12, color: Colors.textPrimary },
});
