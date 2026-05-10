import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Svg, { Path } from 'react-native-svg';
import { useRouter } from 'expo-router';
import Colors from '../constants/Colors';
import { api } from '../services/api';
import { useAuthStore } from '../store/authStore';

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
export function NishkaHeatmap({ year, month, metric: metricProp = 'sales', dateFrom, dateTo }: { year: number; month: number; metric?: 'sales' | 'gp'; dateFrom?: string; dateTo?: string }) {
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

  const usingCustomRange = !!(dateFrom && dateTo);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError('');
      const eid = user?.employee_id ? `&employee_id=${encodeURIComponent(user.employee_id)}` : '';
      const range = usingCustomRange ? `&date_from=${dateFrom}&date_to=${dateTo}` : '';
      const res = await api.get(
        `/branch-targets/achievement?year=${year}&month=${month}&metric=${metric}&granularity=${granularity}${eid}${range}`
      );
      setHasTargets(!!res.data?.has_targets);
      setBranches(res.data?.branches || []);
    } catch (e: any) {
      setError(e?.message || 'Failed to load heatmap');
    } finally {
      setLoading(false);
    }
  }, [year, month, metric, granularity, user, dateFrom, dateTo, usingCustomRange]);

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
              ? `${dateFrom} → ${dateTo} · ${metric === 'gp' ? 'GP' : 'Sales'} (target pro-rated)`
              : `${MONTH_NAMES[month]} ${year} · ${metric === 'gp' ? 'GP' : 'Sales'} ${GRANULARITY_TABS.find(t => t.key === granularity)?.label} vs Actual`}
          </Text>
        </View>
        <View style={styles.legend}>
          <LegendDot color="#22C55E" label="≥95%" />
          <LegendDot color="#F59E0B" label="70-94%" />
          <LegendDot color="#DC2626" label="<70%" />
        </View>
      </View>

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
                    return (
                      <View key={p.product} style={styles.productRow}>
                        <Text style={[styles.productName, { color: pt.text }]}>{p.product}</Text>
                        <Text style={[styles.productValue, { color: pt.text }]}>
                          {p.achievement_pct}% · AED {fmt(p.actual)}
                        </Text>
                      </View>
                    );
                  })}
                </View>
              )}
            </TouchableOpacity>
          );
        })}
      </View>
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
  productName: {
    fontSize: 10.5,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  productValue: {
    fontSize: 10.5,
    fontWeight: '700',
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
});

export default NishkaHeatmap;

// ==================== Sparkline subcomponent ====================
function Sparkline({ data, color, onPress }: { data: TrendPoint[] | null; color: string; onPress?: () => void }) {
  if (!data || data.length < 2) return null;
  const vals = data.map(d => (d && d.pct !== null && d.pct !== undefined ? d.pct : null));
  const nums = vals.filter((v): v is number => v !== null);
  if (nums.length < 2) return null;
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
});

