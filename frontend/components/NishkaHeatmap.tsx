import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, ScrollView, Modal, Pressable } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Svg, { Path } from 'react-native-svg';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { isoToDisplayDate } from '../utils/dateFormat';

type TrendPoint = { pct: number | null };
type TrendMap = Record<string, TrendPoint[]>;

type Granularity = 'monthly' | 'weekly' | 'daily' | 'weekday' | 'weekend';

interface ProductBreakdown {
  product: string;
  target: number;
  actual: number;
  achievement_pct: number;
  tier: 'green' | 'amber' | 'red';
}

interface BranchRow {
  branch: string;
  target: number;
  actual: number;
  achievement_pct: number;
  tier: 'green' | 'amber' | 'red';
  products: ProductBreakdown[];
}

const GRANULARITY_TABS: { key: Granularity; label: string }[] = [
  { key: 'monthly', label: 'Monthly' },
  { key: 'weekly', label: 'Weekly' },
  { key: 'daily', label: 'Daily avg' },
  { key: 'weekday', label: 'Weekday' },
  { key: 'weekend', label: 'Weekend' },
];

const TIER_STYLES: Record<'green' | 'amber' | 'red', { bg: string; border: string; text: string; pill: string }> = {
  green: { bg: '#DCFCE7', border: '#22C55E', text: '#166534', pill: '#16A34A' },
  amber: { bg: '#FEF3C7', border: '#F59E0B', text: '#92400E', pill: '#F59E0B' },
  red:   { bg: '#FEE2E2', border: '#DC2626', text: '#991B1B', pill: '#DC2626' },
};

const MONTH_NAMES = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const fmt = (n: number) => Math.round(n).toLocaleString();

/**
 * Nishka Branch Target Heatmap widget.
 *
 * Renders per-branch sales vs target tiles with colour-tier chips.
 * Granularity toggle lets leadership switch between monthly / weekly /
 * daily / weekday / weekend lenses. Tap a tile to expand gold/diamond
 * sub-breakdown.
 *
 * Driven by: GET /branch-targets/achievement
 */
export function NishkaHeatmap({ year, month, metric: metricProp = 'sales', dateFrom, dateTo, branchFilter = [] }: { year: number; month: number; metric?: 'sales' | 'gp'; dateFrom?: string; dateTo?: string; branchFilter?: string[] }) {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [granularity, setGranularity] = useState<Granularity>('monthly');
  const [metric, setMetric] = useState<'sales' | 'gp'>(metricProp);
  const [loading, setLoading] = useState(true);
  const [hasTargets, setHasTargets] = useState(false);
  const [branches, setBranches] = useState<BranchRow[]>([]);
  const [error, setError] = useState('');
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);
  const [trend, setTrend] = useState<TrendMap>({});
  const [showTrendInfo, setShowTrendInfo] = useState(false);

  const usingCustomRange = !!(dateFrom && dateTo);
  const branchKey = branchFilter.join(',');

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError('');
      const eid = user?.employee_id ? `&employee_id=${encodeURIComponent(user.employee_id)}` : '';
      const range = usingCustomRange ? `&date_from=${dateFrom}&date_to=${dateTo}` : '';
      const bq = branchKey ? `&branch=${encodeURIComponent(branchKey)}` : '';
      const res = await api.get(
        `/branch-targets/achievement?year=${year}&month=${month}&metric=${metric}&granularity=${granularity}${eid}${range}${bq}`
      );
      setHasTargets(!!res.data?.has_targets);
      setBranches(res.data?.branches || []);
    } catch (e: any) {
      setError(e?.message || 'Failed to load heatmap');
    } finally {
      setLoading(false);
    }
  }, [year, month, metric, granularity, user, dateFrom, dateTo, usingCustomRange, branchKey]);

  useEffect(() => { load(); }, [load]);

  // Fetch 6-month GP trend once for sparklines (no need to refetch on granularity/metric switches).
  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get('/gp-alerts/trend', { params: { months: 6 } });
        setTrend(data?.branches || {});
      } catch {
        setTrend({});
      }
    })();
  }, []);

  if (loading) {
    return (
      <View style={styles.loadingBox} data-testid="nishka-heatmap-loading">
        <ActivityIndicator size="small" color={Colors.primary} />
        <Text style={styles.loadingText}>Loading Nishka heatmap…</Text>
      </View>
    );
  }

  if (error) {
    return (
      <View style={styles.errorBox} data-testid="nishka-heatmap-error">
        <Ionicons name="alert-circle-outline" size={16} color="#991B1B" />
        <Text style={styles.errorText}>{error}</Text>
      </View>
    );
  }

  if (!hasTargets) {
    return (
      <View style={styles.emptyBox} data-testid="nishka-heatmap-empty">
        <Ionicons name="information-circle-outline" size={18} color={Colors.primary} />
        <Text style={styles.emptyText}>
          No Nishka targets loaded for {MONTH_NAMES[month]} {year}. Upload the "Target Branch Wise"
          Excel from the admin portal to enable this view.
        </Text>
      </View>
    );
  }

  return (
    <View style={styles.container} data-testid="nishka-heatmap">
      <View style={styles.header}>
        <View style={{ flex: 1 }}>
          <Text style={styles.kicker}>NISHKA BRANCH TARGET HEATMAP</Text>
          <Text style={styles.title}>
            {usingCustomRange
              ? `${isoToDisplayDate(dateFrom)} → ${isoToDisplayDate(dateTo)} · ${metric === 'gp' ? 'GP' : 'Sales'} (target pro-rated)`
              : `${MONTH_NAMES[month]} ${year} · ${metric === 'gp' ? 'GP' : 'Sales'} ${GRANULARITY_TABS.find(t => t.key === granularity)?.label} vs Actual`}
          </Text>
        </View>
        <View style={styles.legend}>
          <LegendDot color="#22C55E" label="≥95%" />
          <LegendDot color="#F59E0B" label="70-94%" />
          <LegendDot color="#DC2626" label="<70%" />
        </View>
      </View>

      {/* Trend explainer row */}
      <TouchableOpacity
        onPress={() => setShowTrendInfo(true)}
        style={styles.trendLegendRow}
        activeOpacity={0.7}
        data-testid="trend-info-btn"
      >
        <Svg width={28} height={10}>
          <Path d="M1,8 L7,3 L14,6 L21,1 L27,4" stroke={Colors.primary} strokeWidth={1.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
        <Text style={styles.trendLegendText}>6-month GP% trend per branch</Text>
        <Ionicons name="information-circle-outline" size={14} color={Colors.primary} />
      </TouchableOpacity>

      {/* Metric toggle: Sales vs GP */}
      <View style={styles.metricRow}>
        {(['sales', 'gp'] as const).map(m => {
          const active = metric === m;
          return (
            <TouchableOpacity
              key={m}
              onPress={() => setMetric(m)}
              style={[styles.metricBtn, active && styles.metricBtnActive]}
              data-testid={`nishka-metric-${m}`}
            >
              <Text style={[styles.metricLabel, active && styles.metricLabelActive]}>
                {m === 'sales' ? 'SALES' : 'GP'}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      {/* Granularity tabs */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabRow}>
        {GRANULARITY_TABS.map(t => {
          const active = granularity === t.key;
          return (
            <TouchableOpacity
              key={t.key}
              onPress={() => setGranularity(t.key)}
              style={[styles.tab, active && styles.tabActive]}
              data-testid={`nishka-gran-${t.key}`}
            >
              <Text style={[styles.tabLabel, active && styles.tabLabelActive]}>{t.label}</Text>
            </TouchableOpacity>
          );
        })}
      </ScrollView>

      {/* Branch tiles */}
      <View style={styles.grid}>
        {branches.map((b, idx) => {
          const ts = TIER_STYLES[b.tier];
          const expanded = expandedIdx === idx;
          return (
            <TouchableOpacity
              key={b.branch}
              activeOpacity={0.75}
              style={[styles.tile, { backgroundColor: ts.bg, borderColor: ts.border }]}
              onPress={() => setExpandedIdx(expanded ? null : idx)}
              data-testid={`nishka-branch-${b.branch}`}
            >
              <View style={styles.tileTopRow}>
                <Text style={[styles.tileBranch, { color: ts.text }]}>{b.branch.toUpperCase()}</Text>
                <Text style={[styles.tilePct, { color: ts.text }]}>{b.achievement_pct}%</Text>
              </View>
              <Text style={[styles.tileAed, { color: ts.text }]}>
                AED {fmt(b.actual)} / {fmt(b.target)}
              </Text>
              <Sparkline
                data={trend[b.branch.toUpperCase()] || null}
                color={ts.border}
                onPress={() => router.push({ pathname: '/leadership/gp-trend', params: { branch: b.branch.toUpperCase() } })}
              />
              {expanded && (
                <View style={[styles.divider, { borderTopColor: ts.border }]}>
                  {b.products.map(p => {
                    const pt = TIER_STYLES[p.tier];
                    // Tone the progress bar by achievement %: green/amber/red.
                    const barTone = p.achievement_pct >= 95 ? '#16A34A'
                                   : p.achievement_pct >= 70 ? '#F59E0B'
                                   : '#DC2626';
                    const fillPct = Math.min(Math.max(p.achievement_pct, 0), 100);
                    return (
                      <View key={p.product} style={styles.productBlock}>
                        <View style={styles.productRow}>
                          <Text style={[styles.productName, { color: pt.text }]}>{p.product}</Text>
                          <Text style={[styles.productValue, { color: pt.text }]}>
                            {p.achievement_pct}% · AED {fmt(p.actual)}
                            {p.target ? (
                              <Text style={[styles.productTarget, { color: pt.text }]}> / {fmt(p.target)}</Text>
                            ) : null}
                          </Text>
                        </View>
                        <View style={[styles.productBarBg, { backgroundColor: pt.text + '22' }]}>
                          <View style={[styles.productBarFill, { width: `${fillPct}%`, backgroundColor: barTone }]} />
                        </View>
                      </View>
                    );
                  })}
                </View>
              )}
            </TouchableOpacity>
          );
        })}
      </View>

      {/* Trend explanation modal */}
      <Modal visible={showTrendInfo} transparent animationType="fade" onRequestClose={() => setShowTrendInfo(false)}>
        <Pressable style={styles.modalBackdrop} onPress={() => setShowTrendInfo(false)}>
          <Pressable style={styles.modalCard} onPress={(e) => e.stopPropagation()} data-testid="trend-info-modal">
            <View style={styles.modalHeader}>
              <Ionicons name="trending-up" size={18} color={Colors.primary} />
              <Text style={styles.modalTitle}>What is this graph?</Text>
              <TouchableOpacity onPress={() => setShowTrendInfo(false)} hitSlop={10}>
                <Ionicons name="close" size={18} color="#6B7280" />
              </TouchableOpacity>
            </View>
            <Text style={styles.modalBody}>
              The small line on each branch tile is a <Text style={{ fontWeight: '800' }}>6-month Gross Profit % trend</Text>.
              {'\n\n'}
              • Each point = one month of sales{'\n'}
              • ▲ green arrow = improving GP%{'\n'}
              • ▼ red arrow = declining GP%{'\n'}
              • The number on the right = latest month's GP%
              {'\n\n'}
              Tap any branch's trend line to open the full 12-month GP breakdown by purity.
            </Text>
            <TouchableOpacity onPress={() => setShowTrendInfo(false)} style={styles.modalBtn} data-testid="trend-info-close">
              <Text style={styles.modalBtnText}>Got it</Text>
            </TouchableOpacity>
          </Pressable>
        </Pressable>
      </Modal>
    </View>
  );
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <View style={styles.legendItem}>
      <View style={[styles.legendSwatch, { backgroundColor: color }]} />
      <Text style={styles.legendText}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    marginHorizontal: 12,
    marginBottom: 14,
    padding: 14,
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: '#F3C3D0',
    borderRadius: 12,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: 10,
  },
  kicker: {
    fontSize: 10,
    letterSpacing: 1,
    fontWeight: '800',
    color: Colors.primary,
  },
  title: {
    fontSize: 14,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 2,
  },
  legend: {
    flexDirection: 'row',
    gap: 8,
    flexShrink: 1,
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
  },
  legendSwatch: {
    width: 10,
    height: 10,
    borderRadius: 2,
  },
  legendText: {
    fontSize: 10,
    color: '#6B7280',
  },
  tabRow: {
    paddingBottom: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#F3C3D0',
    borderStyle: 'dashed',
    marginBottom: 10,
  },
  metricRow: {
    flexDirection: 'row',
    borderWidth: 1,
    borderColor: Colors.primaryDark,
    borderRadius: 8,
    overflow: 'hidden',
    alignSelf: 'flex-start',
    marginBottom: 10,
  },
  metricBtn: {
    paddingVertical: 6,
    paddingHorizontal: 18,
    backgroundColor: '#fff',
  },
  metricBtnActive: {
    backgroundColor: Colors.primaryDark,
  },
  metricLabel: {
    fontSize: 11,
    fontWeight: '700',
    color: Colors.primaryDark,
    letterSpacing: 0.5,
  },
  metricLabelActive: {
    color: '#fff',
  },
  tab: {
    paddingVertical: 5,
    paddingHorizontal: 12,
    borderWidth: 1,
    borderColor: Colors.primary,
    borderRadius: 6,
    marginRight: 6,
    backgroundColor: '#fff',
  },
  tabActive: {
    backgroundColor: Colors.primary,
  },
  tabLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.primary,
  },
  tabLabelActive: {
    color: '#fff',
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  tile: {
    flexGrow: 1,
    flexBasis: '45%',
    minWidth: 150,
    padding: 10,
    borderWidth: 1,
    borderRadius: 8,
  },
  tileTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    marginBottom: 4,
  },
  tileBranch: {
    fontSize: 12,
    fontWeight: '700',
  },
  tilePct: {
    fontSize: 18,
    fontWeight: '800',
  },
  tileAed: {
    fontSize: 10,
    opacity: 0.8,
  },
  divider: {
    marginTop: 8,
    paddingTop: 8,
    borderTopWidth: 1,
    borderStyle: 'dashed',
  },
  productRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginVertical: 2,
  },
  productBlock: {
    marginTop: 4,
  },
  productBarBg: {
    height: 4,
    borderRadius: 2,
    overflow: 'hidden',
    marginTop: 4,
  },
  productBarFill: {
    height: 4,
    borderRadius: 2,
  },
  productName: {
    fontSize: 10.5,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  productValue: {
    fontSize: 10.5,
    fontWeight: '700',
  },
  productTarget: {
    fontSize: 10.5,
    fontWeight: '500',
    opacity: 0.7,
  },
  loadingBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginHorizontal: 12,
    marginBottom: 14,
    padding: 14,
    backgroundColor: '#FFF8F9',
    borderWidth: 1,
    borderColor: '#F3C3D0',
    borderRadius: 10,
  },
  loadingText: {
    fontSize: 12,
    color: '#8B1A3A',
  },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginHorizontal: 12,
    marginBottom: 14,
    padding: 12,
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FCA5A5',
    borderRadius: 10,
  },
  errorText: {
    fontSize: 12,
    color: '#991B1B',
    flex: 1,
  },
  emptyBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    marginHorizontal: 12,
    marginBottom: 14,
    padding: 12,
    backgroundColor: '#F8F9FB',
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderStyle: 'dashed',
    borderRadius: 10,
  },
  emptyText: {
    fontSize: 11,
    color: '#6B7280',
    flex: 1,
    lineHeight: 16,
  },
  trendLegendRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 8,
    paddingVertical: 4,
    marginBottom: 8,
    backgroundColor: '#FFF8F9',
    borderRadius: 6,
    alignSelf: 'flex-start',
    borderWidth: 1,
    borderColor: '#F3C3D0',
    borderStyle: 'dashed',
  },
  trendLegendText: {
    fontSize: 10.5,
    color: Colors.primary,
    fontWeight: '600',
  },
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.45)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 20,
  },
  modalCard: {
    backgroundColor: '#fff',
    borderRadius: 14,
    padding: 18,
    maxWidth: 380,
    width: '100%',
    borderWidth: 1,
    borderColor: '#F3C3D0',
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  modalTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: '800',
    color: Colors.textPrimary,
  },
  modalBody: {
    fontSize: 13,
    color: '#374151',
    lineHeight: 20,
    marginBottom: 14,
  },
  modalBtn: {
    backgroundColor: Colors.primary,
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  modalBtnText: {
    color: '#fff',
    fontWeight: '700',
    fontSize: 13,
  },
});

export default NishkaHeatmap;

// ==================== Sparkline subcomponent ====================
function Sparkline({ data, color, onPress }: { data: TrendPoint[] | null; color: string; onPress?: () => void }) {
  if (!data || data.length < 2) {
    return (
      <TouchableOpacity onPress={onPress} style={sparkStyles.row} activeOpacity={0.7} data-testid="sparkline-empty">
        <Text style={sparkStyles.fallback}>Trend: data loading…</Text>
      </TouchableOpacity>
    );
  }
  const vals = data.map(d => (d && d.pct !== null && d.pct !== undefined ? d.pct : null));
  const nums = vals.filter((v): v is number => v !== null);
  if (nums.length < 2) {
    return (
      <TouchableOpacity onPress={onPress} style={sparkStyles.row} activeOpacity={0.7} data-testid="sparkline-empty">
        <Text style={sparkStyles.fallback}>Trend: needs 2+ months</Text>
      </TouchableOpacity>
    );
  }
  const min = Math.min(...nums);
  const max = Math.max(...nums);
  const span = max - min || 1;
  const W = 80, H = 22;
  const step = data.length > 1 ? W / (data.length - 1) : 0;
  let path = '';
  let pen = false;
  vals.forEach((v, i) => {
    if (v === null) { pen = false; return; }
    const x = i * step;
    const y = H - ((v - min) / span) * (H - 4) - 2;
    path += pen ? ` L${x.toFixed(1)},${y.toFixed(1)}` : `M${x.toFixed(1)},${y.toFixed(1)}`;
    pen = true;
  });
  const first = nums[0];
  const last = nums[nums.length - 1];
  const delta = last - first;
  const arrow = delta > 0.5 ? '▲' : delta < -0.5 ? '▼' : '▬';
  const arrowColor = delta > 0.5 ? '#16A34A' : delta < -0.5 ? '#DC2626' : '#9CA3AF';
  return (
    <TouchableOpacity onPress={onPress} style={sparkStyles.row} activeOpacity={0.7} data-testid="sparkline">
      <Svg width={W} height={H}>
        <Path d={path} stroke={color} strokeWidth={1.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </Svg>
      <Text style={[sparkStyles.arrow, { color: arrowColor }]}>{arrow} {last.toFixed(1)}%</Text>
    </TouchableOpacity>
  );
}

const sparkStyles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 4 },
  arrow: { fontSize: 9, fontWeight: '700' },
  fallback: { fontSize: 9, fontWeight: '600', color: '#9CA3AF', fontStyle: 'italic' },
});

