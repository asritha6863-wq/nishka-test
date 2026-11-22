import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ActivityIndicator, TouchableOpacity, ScrollView, Platform, Modal, Pressable } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api, authedUrl } from '../services/api';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { isoToDisplayDate } from '../utils/dateFormat';
import { DownloadOnly } from './DownloadOnly';

interface MetricRow {
  actual: number;
  target: number;
  achievement_pct: number;
  tier: string;
}

interface CategoryRow {
  category: string;
  sales: MetricRow;
  gp: MetricRow;
  prev_gp_pct?: number | null;
  gp_pct_change?: number | null;
}

interface BranchRow {
  branch: string;
  mtd: { sales: MetricRow; gp: MetricRow };
  ytd: { sales: MetricRow; gp: MetricRow };
  categories: CategoryRow[];
}

interface ComprehensiveData {
  year: number;
  month: number;
  mtd_fallback?: boolean;
  mtd_month_label?: string;
  has_targets: boolean;
  branches: BranchRow[];
  totals: { mtd: { sales: MetricRow; gp: MetricRow }; ytd: { sales: MetricRow; gp: MetricRow } };
  ytd_range: { from: string; to: string };
}

const tierColor = (tier: string, pct: number) => {
  if (tier === 'green' || pct >= 95) return '#16A34A';
  if (tier === 'amber' || pct >= 70) return '#F59E0B';
  return '#DC2626';
};

const fmt = (n: number) =>
  new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

export function BranchYearTargets({ year, month, focus = 'both', dateFrom, dateTo, branches = [] }: { year: number; month: number; focus?: 'mtd' | 'ytd' | 'both'; dateFrom?: string; dateTo?: string; branches?: string[] }) {
  const user = useAuthStore((s) => s.user);
  const [data, setData] = useState<ComprehensiveData | null>(null);
  const [loading, setLoading] = useState(true);
  const [openCat, setOpenCat] = useState<string | null>(null);

  const usingCustomRange = !!(dateFrom && dateTo);
  const [mathOpen, setMathOpen] = useState(false);
  const [dayFilter, setDayFilter] = useState<'all' | 'weekends' | 'weekdays'>('all');
  const branchKey = branches.join(',');

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    (async () => {
      try {
        const eid = user?.employee_id ? `&employee_id=${encodeURIComponent(user.employee_id)}` : '';
        const range = usingCustomRange ? `&date_from=${dateFrom}&date_to=${dateTo}` : '';
        const dfp = dayFilter !== 'all' ? `&day_filter=${dayFilter}` : '';
        const bq = branchKey ? `&branch=${encodeURIComponent(branchKey)}` : '';
        const res = await api.get(`/branch-targets/comprehensive?year=${year}&month=${month}${eid}${range}${dfp}${bq}`);
        if (mounted) setData(res.data);
      } catch (e) {
        console.log('BranchYearTargets load error', e);
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => { mounted = false; };
  }, [year, month, user, dateFrom, dateTo, usingCustomRange, dayFilter, branchKey]);

  if (loading) {
    return (
      <View style={[styles.card, { alignItems: 'center', justifyContent: 'center', minHeight: 100 }]}>
        <ActivityIndicator color={Colors.primary} />
      </View>
    );
  }
  if (!data?.has_targets) {
    return (
      <View style={styles.card}>
        <Text style={styles.title}>Yearly Targets</Text>
        <Text style={styles.empty}>No targets uploaded for {year}. Upload "Target Branch Wise" Excel from Admin.</Text>
      </View>
    );
  }

  const showMtd = focus === 'mtd' || focus === 'both';
  const showYtd = focus === 'ytd' || focus === 'both';

  const downloadGpReconciliation = (branch?: string) => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const params = new URLSearchParams({
      year: String(year),
      month: String(month),
      format: 'xlsx',
    });
    if (branch) params.append('branch', branch);
    if (user?.employee_id) params.append('employee_id', user.employee_id);
    const base = (process.env.EXPO_PUBLIC_BACKEND_URL || process.env.REACT_APP_BACKEND_URL || '').replace(/\/$/, '');
    window.open(authedUrl(`${base}/api/sales-dashboard/gp-reconciliation/export?${params.toString()}`), '_blank');
  };

  return (
    <View style={styles.card} testID="branch-year-targets">
      <View style={styles.headerRow}>
        <Text style={styles.titleSmall}>BRANCH TARGETS · MTD + YTD</Text>
        {usingCustomRange && !data?.mtd_fallback && (() => {
          // Days in range, inclusive
          let days = 1;
          try {
            const d1 = new Date(dateFrom!);
            const d2 = new Date(dateTo!);
            days = Math.max(1, Math.round((d2.getTime() - d1.getTime()) / 86400000) + 1);
          } catch { /* ignore */ }
          return (
            <TouchableOpacity
              onPress={() => setMathOpen(true)}
              style={styles.proRatedBadge}
              testID="bt-prorated-badge"
              activeOpacity={0.7}
            >
              <Ionicons name="time-outline" size={10} color="#92400E" />
              <Text style={styles.proRatedText}>Target pro-rated for {days} day{days === 1 ? '' : 's'}</Text>
              <Ionicons name="information-circle-outline" size={11} color="#92400E" />
            </TouchableOpacity>
          );
        })()}
        <View style={{ flex: 1 }} />

        {/* Day-of-week filter toggle */}
        <View style={styles.dayFilterRow} testID="bt-day-filter">
          {(['all', 'weekends', 'weekdays'] as const).map(opt => (
            <TouchableOpacity
              key={opt}
              onPress={() => setDayFilter(opt)}
              style={[styles.dayFilterChip, dayFilter === opt && styles.dayFilterChipActive]}
              testID={`bt-dayfilter-${opt}`}
            >
              <Text style={[styles.dayFilterText, dayFilter === opt && styles.dayFilterTextActive]}>
                {opt === 'all' ? 'All days' : opt === 'weekends' ? 'Fri–Sun' : 'Mon–Thu'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {Platform.OS === 'web' && (
          <DownloadOnly><TouchableOpacity
            onPress={() => downloadGpReconciliation()}
            style={styles.gpAuditBtnAll}
            testID="bt-gp-audit-all"
          >
            <Ionicons name="download-outline" size={11} color="#fff" />
            <Text style={styles.gpAuditTextAll}>GP audit · all</Text>
          </TouchableOpacity></DownloadOnly>
        )}
        <Text style={styles.dateLabel}>YTD: {isoToDisplayDate(data.ytd_range.from)} → {isoToDisplayDate(data.ytd_range.to)}</Text>
      </View>

      {showMtd && data.mtd_fallback && data.mtd_month_label && (
        <View
          style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#EFF6FF', borderWidth: 1, borderColor: '#BFDBFE', borderRadius: 8, paddingVertical: 6, paddingHorizontal: 10, marginBottom: 8 }}
          testID="bt-mtd-fallback-note"
        >
          <Ionicons name="information-circle-outline" size={12} color="#1E40AF" />
          <Text style={{ flex: 1, fontSize: 11, color: '#1E40AF', lineHeight: 15 }}>
            MTD is showing <Text style={{ fontWeight: '800' }}>{data.mtd_month_label}</Text> (latest month with data) — the current month has no sales uploaded yet.
          </Text>
        </View>
      )}

      {/* KPI Strip — top-level totals */}
      <View style={styles.kpiStrip}>
        {showMtd && <Kpi label="Sales · MTD" row={data.totals.mtd.sales} />}
        {showYtd && <Kpi label="Sales · YTD" row={data.totals.ytd.sales} />}
        {showMtd && <Kpi label="GP · MTD" row={data.totals.mtd.gp} />}
        {showYtd && <Kpi label="GP · YTD" row={data.totals.ytd.gp} />}
      </View>

      {/* Per-branch rows */}
      {data.branches.map(b => {
        const isOpen = openCat === b.branch;
        return (
          <View key={b.branch} style={styles.branchBlock}>
            <TouchableOpacity
              onPress={() => setOpenCat(isOpen ? null : b.branch)}
              activeOpacity={0.7}
              style={styles.branchHead}
              testID={`bt-row-${b.branch}`}
            >
              <Ionicons
                name={isOpen ? 'chevron-down' : 'chevron-forward'}
                size={14}
                color={Colors.textSecondary}
                style={{ marginRight: 6 }}
              />
              <Text style={styles.branchName}>{b.branch.toUpperCase()}</Text>
              <View style={{ flex: 1 }} />
              {Platform.OS === 'web' && (
                <DownloadOnly><TouchableOpacity
                  onPress={(e) => {
                    e.stopPropagation?.();
                    downloadGpReconciliation(b.branch);
                  }}
                  style={styles.gpAuditBtn}
                  testID={`bt-gp-audit-${b.branch}`}
                >
                  <Ionicons name="download-outline" size={11} color={Colors.primary} />
                  <Text style={styles.gpAuditText}>GP audit</Text>
                </TouchableOpacity></DownloadOnly>
              )}
            </TouchableOpacity>

            <View style={styles.metricGrid}>
              {showMtd && <MetricCell label="Sales MTD" row={b.mtd.sales} />}
              {showYtd && <MetricCell label="Sales YTD" row={b.ytd.sales} />}
              {showMtd && <MetricCell label="GP MTD" row={b.mtd.gp} />}
              {showYtd && <MetricCell label="GP YTD" row={b.ytd.gp} />}
            </View>

            {isOpen && b.categories.length > 0 && (
              <View style={styles.catBox}>
                <Text style={styles.catTitle}>GP Margin Health · {MONTHS[data.month]} MTD</Text>
                <Text style={styles.catSubtitle}>Bar width = sales share · Color = actual GP%</Text>
                {(() => {
                  // Hide empty categories (e.g. 24K Jewellery / Platinum with no
                  // actual sales) so the Margin Health view only shows real activity.
                  const visible = b.categories.filter(c => (c.sales?.actual || 0) !== 0 || (c.gp?.actual || 0) !== 0);
                  const totalSales = visible.reduce((acc, c) => acc + c.sales.actual, 0);
                  const sorted = [...visible].sort((a, c) => c.sales.actual - a.sales.actual);
                  return sorted.map(c => {
                    const sales = c.sales.actual;
                    const gp = c.gp.actual;
                    const gpPct = sales > 0 ? (gp / sales) * 100 : 0;
                    const sharePct = totalSales > 0 ? (sales / totalSales) * 100 : 0;
                    let barColor = '#9CA3AF';  // neutral
                    if (gp < 0) barColor = '#DC2626';
                    else if (gpPct < 3) barColor = '#F59E0B';
                    else if (gpPct > 8) barColor = '#16A34A';

                    const delta = c.gp_pct_change;
                    let trendIcon: 'arrow-up' | 'arrow-down' | 'remove' = 'remove';
                    let trendColor = '#9CA3AF';
                    if (delta != null) {
                      if (delta > 0.5) { trendIcon = 'arrow-up'; trendColor = '#16A34A'; }
                      else if (delta < -0.5) { trendIcon = 'arrow-down'; trendColor = '#DC2626'; }
                    }

                    return (
                      <View key={c.category} style={styles.gpBarRow}>
                        <Text style={styles.gpBarCategory} numberOfLines={1}>{c.category}</Text>
                        <View style={styles.gpBarTrack}>
                          <View style={[styles.gpBarFill, {
                            width: `${Math.max(2, Math.min(sharePct, 100))}%`,
                            backgroundColor: barColor,
                          }]} />
                          <Text style={styles.gpBarShareTxt}>{sharePct.toFixed(0)}% share</Text>
                        </View>
                        <View style={styles.gpBarMetrics}>
                          <View style={styles.gpBarPctRow}>
                            <Text style={[styles.gpBarPct, { color: barColor }]}>{gpPct.toFixed(1)}%</Text>
                            {delta != null && (
                              <View style={styles.gpTrendChip}>
                                <Ionicons name={trendIcon} size={9} color={trendColor} />
                                <Text style={[styles.gpTrendText, { color: trendColor }]}>
                                  {delta > 0 ? '+' : ''}{delta.toFixed(1)}pp
                                </Text>
                              </View>
                            )}
                          </View>
                          <Text style={styles.gpBarGp}>AED {fmt(gp)}</Text>
                        </View>
                      </View>
                    );
                  });
                })()}
              </View>
            )}
          </View>
        );
      })}

      {/* Math tooltip when user taps the pro-rated badge */}
      {usingCustomRange && (() => {
        let days = 1;
        try {
          const d1 = new Date(dateFrom!);
          const d2 = new Date(dateTo!);
          days = Math.max(1, Math.round((d2.getTime() - d1.getTime()) / 86400000) + 1);
        } catch { /* ignore */ }
        // Days in month from data.month (1..12)
        const monthIdx = data.month;
        const yr = data.year;
        const daysInMonth = new Date(yr, monthIdx, 0).getDate();
        const ratio = days / daysInMonth;
        const monthlySales = data.totals.mtd.sales.target / ratio;
        const monthlyGp = data.totals.mtd.gp.target / ratio;
        return (
          <Modal visible={mathOpen} transparent animationType="fade" onRequestClose={() => setMathOpen(false)}>
            <Pressable style={styles.mathBackdrop} onPress={() => setMathOpen(false)}>
              <Pressable style={styles.mathCard} onPress={() => {}}>
                <View style={styles.mathHead}>
                  <Ionicons name="calculator-outline" size={16} color={Colors.primary} />
                  <Text style={styles.mathTitle}>How the target is pro-rated</Text>
                  <View style={{ flex: 1 }} />
                  <TouchableOpacity onPress={() => setMathOpen(false)}>
                    <Ionicons name="close" size={18} color={Colors.textSecondary} />
                  </TouchableOpacity>
                </View>

                <View style={styles.mathBody}>
                  <Text style={styles.mathLine}>
                    Selected window: <Text style={styles.mathStrong}>{isoToDisplayDate(dateFrom)} → {isoToDisplayDate(dateTo)}</Text>
                  </Text>
                  <Text style={styles.mathLine}>
                    Days in window: <Text style={styles.mathStrong}>{days}</Text>
                    <Text style={styles.mathDim}> · {MONTHS[monthIdx]} has {daysInMonth} days</Text>
                  </Text>
                  <Text style={styles.mathLine}>
                    Pro-ration ratio: <Text style={styles.mathStrong}>{days} / {daysInMonth} = {(ratio * 100).toFixed(1)}%</Text>
                  </Text>

                  <View style={styles.mathDivider} />

                  <Text style={styles.mathSubhead}>Sales</Text>
                  <Text style={styles.mathLine}>
                    Monthly target: <Text style={styles.mathStrong}>AED {fmt(monthlySales)}</Text>
                  </Text>
                  <Text style={styles.mathLine}>
                    × {(ratio * 100).toFixed(1)}% = <Text style={styles.mathStrong}>AED {fmt(data.totals.mtd.sales.target)}</Text>
                  </Text>

                  <View style={styles.mathDivider} />

                  <Text style={styles.mathSubhead}>GP</Text>
                  <Text style={styles.mathLine}>
                    Monthly target: <Text style={styles.mathStrong}>AED {fmt(monthlyGp)}</Text>
                  </Text>
                  <Text style={styles.mathLine}>
                    × {(ratio * 100).toFixed(1)}% = <Text style={styles.mathStrong}>AED {fmt(data.totals.mtd.gp.target)}</Text>
                  </Text>
                </View>
              </Pressable>
            </Pressable>
          </Modal>
        );
      })()}
    </View>
  );
}

const MONTHS = ['','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

function Kpi({ label, row }: { label: string; row: MetricRow }) {
  const color = tierColor(row.tier, row.achievement_pct);
  return (
    <View style={[styles.kpi, { borderLeftColor: color }]}>
      <Text style={styles.kpiLabel}>{label}</Text>
      <Text style={styles.kpiValue}>AED {fmt(row.actual)}</Text>
      <Text style={styles.kpiTarget}>of {fmt(row.target)}</Text>
      <View style={styles.kpiBarBg}>
        <View style={[styles.kpiBar, { width: `${Math.min(row.achievement_pct, 100)}%`, backgroundColor: color }]} />
      </View>
      <Text style={[styles.kpiPct, { color }]}>{row.achievement_pct}%</Text>
    </View>
  );
}

function MetricCell({ label, row }: { label: string; row: MetricRow }) {
  const color = tierColor(row.tier, row.achievement_pct);
  return (
    <View style={styles.metricCell}>
      <Text style={styles.metricLabel}>{label}</Text>
      <Text style={styles.metricActual}>AED {fmt(row.actual)}</Text>
      <Text style={styles.metricTarget}>/ {fmt(row.target)}</Text>
      <Text style={[styles.metricPct, { color }]}>{row.achievement_pct}%</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginVertical: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  title: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  titleSmall: { fontSize: 11, fontWeight: '700', color: Colors.primary, letterSpacing: 1, textTransform: 'uppercase' },
  headerRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap' },
  dateLabel: { fontSize: 10, color: Colors.textSecondary },
  empty: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic' },

  kpiStrip: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginBottom: 10,
  },
  kpi: {
    flex: 1,
    minWidth: 130,
    backgroundColor: '#F9FAFB',
    borderRadius: 8,
    padding: 8,
    borderLeftWidth: 3,
  },
  kpiLabel: { fontSize: 9, color: Colors.textSecondary, textTransform: 'uppercase', fontWeight: '700', letterSpacing: 0.5 },
  kpiValue: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginTop: 2 },
  kpiTarget: { fontSize: 10, color: Colors.textSecondary },
  kpiBarBg: { height: 4, backgroundColor: '#E5E7EB', borderRadius: 2, marginTop: 4, overflow: 'hidden' },
  kpiBar: { height: 4 },
  kpiPct: { fontSize: 11, fontWeight: '800', textAlign: 'right', marginTop: 2 },

  branchBlock: {
    borderWidth: 1,
    borderColor: '#F3F4F6',
    borderRadius: 8,
    padding: 8,
    marginBottom: 6,
    backgroundColor: '#FAFAFA',
  },
  branchHead: { flexDirection: 'row', alignItems: 'center', paddingVertical: 4 },
  branchName: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary, letterSpacing: 0.5 },

  gpAuditBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 4,
    backgroundColor: '#FDF2F4', borderWidth: 1, borderColor: '#F0D4DB',
  },
  gpAuditText: { fontSize: 9, fontWeight: '700', color: Colors.primary, letterSpacing: 0.3 },
  gpAuditBtnAll: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 10, paddingVertical: 5, borderRadius: 5,
    backgroundColor: Colors.primary, marginRight: 8,
  },
  gpAuditTextAll: { fontSize: 10, fontWeight: '700', color: '#fff', letterSpacing: 0.3 },

  proRatedBadge: {
    flexDirection: 'row', alignItems: 'center', gap: 3,
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 4,
    backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FCD34D',
    marginLeft: 8,
  },
  proRatedText: { fontSize: 9, fontWeight: '700', color: '#92400E', letterSpacing: 0.2 },

  dayFilterRow: { flexDirection: 'row', gap: 4, marginRight: 8 },
  dayFilterChip: {
    paddingHorizontal: 8, paddingVertical: 4, borderRadius: 4,
    backgroundColor: '#F3F4F6', borderWidth: 1, borderColor: '#E5E7EB',
  },
  dayFilterChipActive: { backgroundColor: '#1F2937', borderColor: '#1F2937' },
  dayFilterText: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, letterSpacing: 0.3 },
  dayFilterTextActive: { color: '#fff' },

  // Math tooltip modal
  mathBackdrop: {
    flex: 1, backgroundColor: 'rgba(0,0,0,0.45)',
    justifyContent: 'center', alignItems: 'center', padding: 20,
  },
  mathCard: {
    backgroundColor: '#fff', borderRadius: 10, padding: 16,
    width: '100%', maxWidth: 380,
    shadowColor: '#000', shadowOpacity: 0.15, shadowOffset: { width: 0, height: 4 }, shadowRadius: 12,
    elevation: 6,
  },
  mathHead: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 12 },
  mathTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  mathBody: { gap: 6 },
  mathLine: { fontSize: 12, color: Colors.textSecondary, lineHeight: 18 },
  mathStrong: { fontWeight: '700', color: Colors.textPrimary },
  mathDim: { fontSize: 11, color: Colors.textSecondary, opacity: 0.7 },
  mathDivider: { height: 1, backgroundColor: '#E5E7EB', marginVertical: 8 },
  mathSubhead: { fontSize: 10, fontWeight: '700', color: Colors.primary, letterSpacing: 0.5, textTransform: 'uppercase', marginBottom: 2 },

  metricGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 4, marginTop: 6 },
  metricCell: {
    flex: 1,
    minWidth: 110,
    backgroundColor: '#fff',
    borderRadius: 6,
    padding: 6,
    borderWidth: 1,
    borderColor: '#F3F4F6',
  },
  metricLabel: { fontSize: 9, color: Colors.textSecondary, fontWeight: '700' },
  metricActual: { fontSize: 11, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  metricTarget: { fontSize: 9, color: Colors.textSecondary },
  metricPct: { fontSize: 11, fontWeight: '800', marginTop: 2 },

  catBox: { marginTop: 8, padding: 8, backgroundColor: '#fff', borderRadius: 6, borderWidth: 1, borderColor: '#F3F4F6' },
  catTitle: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 2, textTransform: 'uppercase', letterSpacing: 0.5 },
  catSubtitle: { fontSize: 9, color: Colors.textSecondary, marginBottom: 8, fontStyle: 'italic' },

  gpBarRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  gpBarCategory: { width: 100, fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  gpBarTrack: {
    flex: 1, height: 18, backgroundColor: '#F3F4F6', borderRadius: 9,
    justifyContent: 'center', overflow: 'hidden', position: 'relative',
  },
  gpBarFill: {
    position: 'absolute', left: 0, top: 0, bottom: 0,
    borderRadius: 9, opacity: 0.85,
  },
  gpBarShareTxt: {
    position: 'absolute', left: 8, fontSize: 9, fontWeight: '700',
    color: Colors.textPrimary, letterSpacing: 0.3,
  },
  gpBarMetrics: { width: 110, alignItems: 'flex-end' },
  gpBarPctRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  gpBarPct: { fontSize: 12, fontWeight: '800' },
  gpTrendChip: {
    flexDirection: 'row', alignItems: 'center', gap: 1,
    paddingHorizontal: 4, paddingVertical: 1, borderRadius: 3,
    backgroundColor: '#F9FAFB',
  },
  gpTrendText: { fontSize: 9, fontWeight: '700', letterSpacing: 0.2 },
  gpBarGp: { fontSize: 9, color: Colors.textSecondary, marginTop: 1 },

  catRow: { flexDirection: 'row', paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  catHead: { backgroundColor: '#F9FAFB' },
  catCell: { fontSize: 11, color: Colors.textPrimary, paddingHorizontal: 4 },
});
