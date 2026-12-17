import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, Dimensions, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams } from 'expo-router';
import Svg, { Path, Line, Circle, Text as SvgText } from 'react-native-svg';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface TrendPoint { label: string; year: number; month: number; pct: number | null; net?: number; gp?: number; }
interface TrendData {
  branch: string;
  window: { label: string; year: number; month: number }[];
  overall: TrendPoint[];
  purities: Record<string, TrendPoint[]>;
  floors: Record<string, number>;
  ceiling: number;
}

const PURITY_COLORS: Record<string, string> = {
  '22K': '#C04365',
  '24K': '#D97706',
  '18K': '#2563EB',
  '21K': '#7C3AED',
  '14K': '#059669',
  'ALL': '#111827',
};

export default function GPTrendScreen() {
  const { branch } = useLocalSearchParams<{ branch: string }>();
  const [data, setData] = useState<TrendData | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get(`/gp-alerts/trend/branch/${branch}`, { params: { months: 12 } });
      setData(res.data);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [branch]);

  const onRefresh = useCallback(() => { setRefreshing(true); load(); }, [load]);

  useEffect(() => { load(); }, [load]);

  const screenW = Dimensions.get('window').width;
  const W = Math.min(screenW - 32, 720);
  const H = 260;
  const pad = { l: 36, r: 18, t: 16, b: 28 };

  const renderChart = () => {
    if (!data) return null;
    const overall = data.overall || [];
    const purities = data.purities || {};
    const allPts = [
      ...overall.map(p => p.pct),
      ...Object.values(purities).flat().map(p => p.pct),
    ].filter((v): v is number => v !== null && v !== undefined);
    if (!allPts.length) return (
      <View style={styles.emptyChart}>
        <Text style={styles.emptyText}>No Gold Sales GP history yet.{'\n'}Upload the Gold Sales Excel to populate this trend.</Text>
      </View>
    );
    // Auto-scale Y axis based on ACTUAL data only, with a small padding band.
    // Previously we forced the axis to include `data.ceiling` and the per-
    // purity floors which could be 50-60% — so when the real GP data sat at
    // 1-3%, the lines were squished against the bottom and unreadable. The
    // floors / ceiling are still drawn as dashed reference lines, but they
    // no longer dictate the visible range.
    const dataMin = Math.min(...allPts);
    const dataMax = Math.max(...allPts);
    const range = Math.max(dataMax - dataMin, 0.5);
    const padBand = Math.max(range * 0.15, 0.5);
    let yMin = Math.floor((dataMin - padBand) * 10) / 10;
    let yMax = Math.ceil((dataMax + padBand) * 10) / 10;
    // Only fold in floors/ceiling that are close enough to the data band to
    // stay informative (within 1.5× the data range). A 60% ceiling against
    // 2% data is just noise — drop it.
    const visibleFloors = Object.values(data.floors || {}).filter(
      (v: number) => v !== null && v !== undefined && Math.abs(v - dataMax) <= range * 1.5,
    );
    if (visibleFloors.length) {
      yMin = Math.min(yMin, Math.floor((Math.min(...visibleFloors) - padBand) * 10) / 10);
      yMax = Math.max(yMax, Math.ceil((Math.max(...visibleFloors) + padBand) * 10) / 10);
    }
    if (data.ceiling != null && Math.abs(data.ceiling - dataMax) <= range * 1.5) {
      yMax = Math.max(yMax, Math.ceil((data.ceiling + padBand) * 10) / 10);
    }
    const span = yMax - yMin || 1;
    const n = (data.window || []).length;
    const xStep = n > 1 ? (W - pad.l - pad.r) / (n - 1) : 0;
    const toY = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - (v - yMin) / span);
    const toX = (i: number) => pad.l + i * xStep;

    // Overall path
    const overallPath = overall
      .map((p, i) => p.pct === null ? null : `${i === 0 ? 'M' : 'L'}${toX(i).toFixed(1)},${toY(p.pct).toFixed(1)}`)
      .filter(Boolean)
      .join(' ');

    // 5 tick marks, rounded to 1 decimal so we don't get noisy 2.937% labels.
    const tickStep = span / 4;
    const yTicks = Array.from({ length: 5 }, (_, i) => Math.round((yMin + tickStep * i) * 10) / 10);

    return (
      <View style={styles.chartWrap}>
        <Svg width={W} height={H}>
          {/* Y-axis grid + labels */}
          {yTicks.map(v => (
            <React.Fragment key={v}>
              <Line x1={pad.l} y1={toY(v)} x2={W - pad.r} y2={toY(v)} stroke="#F3F4F6" strokeWidth={1} />
              <SvgText x={pad.l - 4} y={toY(v) + 3} fill="#6B7280" fontSize={9} textAnchor="end">{v}%</SvgText>
            </React.Fragment>
          ))}
          {/* Floor reference lines */}
          {Object.entries(data.floors || {}).map(([p, v]) => (
            <React.Fragment key={p}>
              <Line x1={pad.l} y1={toY(v)} x2={W - pad.r} y2={toY(v)} stroke={PURITY_COLORS[p] || '#9CA3AF'} strokeWidth={1} strokeDasharray="4 4" opacity={0.35} />
              <SvgText x={W - pad.r - 4} y={toY(v) - 3} fill={PURITY_COLORS[p] || '#9CA3AF'} fontSize={8} textAnchor="end">{p} floor {v}%</SvgText>
            </React.Fragment>
          ))}
          {/* Overall line + dots + labels */}
          {overallPath ? <Path d={overallPath} stroke="#111827" strokeWidth={2.5} fill="none" /> : null}
          {overall.map((pt, i) =>
            pt.pct !== null && pt.pct !== undefined ? (
              <React.Fragment key={`ov-${i}`}>
                <Circle cx={toX(i)} cy={toY(pt.pct)} r={5} fill="#111827" />
                <SvgText x={toX(i)} y={toY(pt.pct) - 10} fill="#111827" fontSize={10} fontWeight="700" textAnchor="middle">{pt.pct.toFixed(1)}%</SvgText>
              </React.Fragment>
            ) : null
          )}
          {/* Purity lines + dots */}
          {Object.entries(purities).map(([p, series]) => {
            let path = '';
            let pen = false;
            series.forEach((pt, i) => {
              if (pt.pct === null || pt.pct === undefined) { pen = false; return; }
              path += pen ? ` L${toX(i).toFixed(1)},${toY(pt.pct).toFixed(1)}` : `M${toX(i).toFixed(1)},${toY(pt.pct).toFixed(1)}`;
              pen = true;
            });
            const color = PURITY_COLORS[p] || '#6B7280';
            return (
              <React.Fragment key={p}>
                <Path d={path} stroke={color} strokeWidth={2} fill="none" />
                {series.map((pt, i) =>
                  pt.pct !== null && pt.pct !== undefined ? (
                    <Circle key={i} cx={toX(i)} cy={toY(pt.pct)} r={4.5} fill={color} stroke="#fff" strokeWidth={1.5} />
                  ) : null
                )}
              </React.Fragment>
            );
          })}
          {/* X-axis labels */}
          {(data.window || []).map((w, i) => (
            <SvgText key={i} x={toX(i)} y={H - 10} fill="#6B7280" fontSize={9} textAnchor="middle">{w.label}</SvgText>
          ))}
        </Svg>
      </View>
    );
  };

  const overallSeries = data?.overall?.filter(p => p.pct !== null) || [];
  const last = overallSeries.slice(-1)[0];
  const first = overallSeries[0];
  const delta = last && first ? (last.pct! - first.pct!) : null;

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="GP% Trend · 12 Months" sub={<>{branch}</>} right={<HeaderActions><View style={{ flex: 1 }}>
          
          
          <Text style={styles.formula}>
            GP% = (Gross Profit ÷ Sales) × 100 · per-month, computed from sales_invoices
          </Text>
        </View></HeaderActions>} />

      {loading ? (
        <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : !data ? (
        <View style={styles.centerFill}><Text>Failed to load trend.</Text></View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} colors={[Colors.primary]} />}
        >
          {/* Summary chips */}
          <View style={styles.kpiRow}>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Latest</Text>
              <Text style={[styles.kpiVal, { color: Colors.primary }]}>{last ? `${last.pct!.toFixed(2)}%` : '—'}</Text>
              <Text style={styles.kpiMeta}>{last?.label || ''}</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Delta</Text>
              <Text style={[styles.kpiVal, { color: delta === null ? Colors.textSecondary : delta > 0 ? Colors.success : delta < 0 ? Colors.error : Colors.textSecondary }]}>
                {delta === null ? '—' : `${delta > 0 ? '▲' : delta < 0 ? '▼' : '▬'} ${delta > 0 ? '+' : ''}${delta.toFixed(2)} pts`}
              </Text>
              <Text style={styles.kpiMeta}>over window</Text>
            </View>
            <View style={styles.kpi}>
              <Text style={styles.kpiLabel}>Purities</Text>
              <Text style={styles.kpiVal}>{Object.keys(data.purities || {}).length}</Text>
              <Text style={styles.kpiMeta}>tracked</Text>
            </View>
          </View>

          {renderChart()}

          {/* Legend */}
          <View style={styles.legend}>
            <LegendItem color="#111827" label="Overall" />
            {Object.keys(data.purities || {}).map(p => (
              <LegendItem key={p} color={PURITY_COLORS[p] || '#6B7280'} label={p} />
            ))}
          </View>

          {/* Floors list */}
          {Object.keys(data.floors || {}).length > 0 && (
            <View style={styles.floorsCard}>
              <Text style={styles.floorsTitle}>Configured Thresholds</Text>
              <View style={styles.floorsRow}>
                {Object.entries(data.floors).map(([p, v]) => (
                  <Chip key={p} tone="warning" label={`${p} floor ${v}%`} size="sm" />
                ))}
                <Chip tone="error" label={`Ceiling ${data.ceiling}%`} size="sm" />
              </View>
            </View>
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

function LegendItem({ color, label }: { color: string; label: string }) {
  return (
    <View style={styles.legendItem}>
      <View style={[styles.legendDot, { backgroundColor: color }]} />
      <Text style={[styles.legendLabel, { color }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 12,
    paddingHorizontal: 16, paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  title: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2, letterSpacing: 0.5 },
  formula: { fontSize: 10, color: Colors.textSecondary, marginTop: 4, fontStyle: 'italic', opacity: 0.75 },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 },
  kpiRow: { flexDirection: 'row', gap: 8, marginBottom: 14 },
  kpi: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1, borderColor: Colors.border,
    borderRadius: 10,
    padding: 10,
  },
  kpiLabel: { fontSize: 10, color: Colors.textSecondary, textTransform: 'uppercase', fontWeight: '700' },
  kpiVal: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginTop: 3 },
  kpiMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },
  chartWrap: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1, borderColor: Colors.border,
    borderRadius: 10, padding: 10,
    alignItems: 'center',
  },
  emptyChart: { padding: 40, alignItems: 'center' },
  emptyText: { color: Colors.textSecondary, textAlign: 'center', fontSize: 12 },
  legend: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 12 },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  legendDot: { width: 18, height: 2 },
  legendLabel: { fontSize: 11, fontWeight: '600' },
  floorsCard: {
    marginTop: 14,
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 12,
    borderWidth: 1, borderColor: Colors.border,
  },
  floorsTitle: { fontSize: 11, color: Colors.textSecondary, textTransform: 'uppercase', fontWeight: '700', marginBottom: 8 },
  floorsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
});
