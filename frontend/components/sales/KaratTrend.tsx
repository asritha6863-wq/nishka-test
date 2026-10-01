import React, { useEffect, useState } from 'react';
import { View, Text, ScrollView, ActivityIndicator } from 'react-native';
import Svg, { Polyline, Circle } from 'react-native-svg';
import { api } from '../../services/api';
import { formatNum } from './salesShared';
import { GOLD_GP_TIER_COLORS } from './SalesComponents';

// pt.304 — Karat Trend: Gold GP % + Net sales per karat for the last 6 months
// (store-scoped like the dashboard). Rendered under "Gold Profit by Karat".
type Point = { month: string; net: number; gp: number; gp_pct: number | null; tier: string | null };
type Karat = { purity: string; points: Point[]; latest_pct: number | null; prev_pct: number | null; delta_pct: number | null };
type Trend = { months: { key: string; label: string; partial?: boolean }[]; karats: Karat[]; branches: string[] | null; access?: string };

const KARAT_COL = 72, MONTH_COL = 60, DELTA_COL = 66;

function KaratSparkline({ points }: { points: Point[] }) {
  const vals = points.map(p => p.gp_pct);
  const known = vals.filter((v): v is number => v != null);
  if (known.length < 2) return null;
  const W = 56, H = 18;
  const min = Math.min(...known), max = Math.max(...known), span = (max - min) || 1;
  const step = W / (vals.length - 1);
  const coords = vals.map((v, i) => v == null ? null : ({ x: i * step, y: H - ((v - min) / span) * (H - 4) - 2 }));
  const poly = coords.filter(Boolean).map(c => `${c!.x.toFixed(1)},${c!.y.toFixed(1)}`).join(' ');
  const last = [...coords].reverse().find(Boolean);
  const lastTier = [...points].reverse().find(p => p.gp_pct != null)?.tier || '';
  const color = GOLD_GP_TIER_COLORS[lastTier]?.text || '#B7791F';
  return (
    <Svg width={W} height={H} data-testid="karat-trend-sparkline">
      <Polyline points={poly} stroke={color} strokeWidth={1.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      {last && <Circle cx={last.x} cy={last.y} r={2} fill={color} />}
    </Svg>
  );
}

function DeltaBadge({ delta, purity }: { delta: number | null; purity: string }) {
  if (delta == null) return <Text style={{ fontSize: 10, color: '#9CA3AF' }}>—</Text>;
  const up = delta > 0.005, down = delta < -0.005;
  const color = up ? '#15803D' : down ? '#B91C1C' : '#6B7280';
  return (
    <Text style={{ fontSize: 10, fontWeight: '700', color }} testID={`karat-trend-delta-${purity}`} data-testid={`karat-trend-delta-${purity}`}>
      {up ? '▲' : down ? '▼' : '▬'} {Math.abs(delta).toFixed(1)} pt
    </Text>
  );
}

export function KaratTrend({ filterParams }: { filterParams: any }) {
  const [data, setData] = useState<Trend | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const eid = filterParams?.employee_id;
  const period = filterParams?.period;
  const year = filterParams?.year;
  const month = period === 'month' ? filterParams?.month : undefined;
  const toDate = period === 'custom' ? filterParams?.to_date : undefined;
  const branch = filterParams?.branch && filterParams.branch !== 'all' ? filterParams.branch : undefined;
  const articleType = filterParams?.article_type || undefined;

  useEffect(() => {
    if (!eid) return;
    let alive = true;
    setLoading(true); setError(null);
    const qs = new URLSearchParams({ employee_id: String(eid), months: '6' });
    if (year) qs.set('year', String(year));
    if (month) qs.set('month', String(month));
    if (toDate) qs.set('to_date', String(toDate));
    if (branch) qs.set('branch', String(branch));
    if (articleType) qs.set('article_type', String(articleType));
    api.get(`/sales-dashboard/v2/karat-trend?${qs.toString()}`)
      .then(r => { if (alive) setData(r.data); })
      .catch(() => { if (alive) setError('Trend unavailable'); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [eid, year, month, toDate, branch, articleType]);

  if (loading) return <View style={{ marginLeft: 16, marginVertical: 8 }} testID="karat-trend-loading" data-testid="karat-trend-loading"><ActivityIndicator size="small" color="#B7791F" /></View>;
  if (error || !data || data.access === 'none' || !data.karats?.length) {
    return <Text style={{ marginLeft: 16, marginVertical: 6, fontSize: 10, color: '#9CA3AF' }} testID="karat-trend-empty" data-testid="karat-trend-empty">{error || 'No karat trend for this scope'}</Text>;
  }
  const months = data.months;
  const scope = data.branches ? Array.from(new Set(data.branches.map(b => b.replace(/^AL[ -]/, '')))).sort().join(', ') : 'all stores';

  return (
    <View style={{ marginLeft: 16, marginVertical: 6 }} testID="karat-trend" data-testid="karat-trend">
      <View style={{ flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 4 }}>
        <Text style={{ fontSize: 11, fontWeight: '800', color: '#B7791F' }} testID="karat-trend-title">Gold GP % Trend by Karat · last {months.length} months</Text>
        <Text style={{ fontSize: 9, color: '#9CA3AF' }} testID="karat-trend-scope" data-testid="karat-trend-scope">{scope}</Text>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View style={{ borderRadius: 8, borderWidth: 1, borderColor: '#E5E7EB', overflow: 'hidden' }}>
          <View style={{ flexDirection: 'row', backgroundColor: '#F8F9FB', paddingVertical: 6, paddingHorizontal: 6 }}>
            <Text style={{ width: KARAT_COL, fontSize: 10, fontWeight: '700', color: '#64748B' }}>Karat</Text>
            {months.map(m => (
              <Text key={m.key} style={{ width: MONTH_COL, fontSize: 10, fontWeight: '700', color: '#64748B', textAlign: 'right' }} testID={`karat-trend-month-${m.key}`} data-testid={`karat-trend-month-${m.key}`}>
                {m.label}{m.partial ? '*' : ''}
              </Text>
            ))}
            <Text style={{ width: DELTA_COL, fontSize: 10, fontWeight: '700', color: '#64748B', textAlign: 'right' }}>vs prev</Text>
          </View>
          {data.karats.map((k, i) => (
            <View key={k.purity} style={{ flexDirection: 'row', alignItems: 'center', paddingVertical: 6, paddingHorizontal: 6, borderTopWidth: 1, borderTopColor: '#F3F4F6', backgroundColor: i % 2 === 0 ? '#FFFFFF' : '#FFFBEB' }} testID={`karat-trend-row-${k.purity}`} data-testid={`karat-trend-row-${k.purity}`}>
              <View style={{ width: KARAT_COL }}>
                <Text style={{ fontSize: 11, fontWeight: '800', color: '#1A1A2E' }}>{k.purity}</Text>
                <KaratSparkline points={k.points} />
              </View>
              {k.points.map(p => {
                const tc = p.tier ? GOLD_GP_TIER_COLORS[p.tier] : null;
                return (
                  <View key={p.month} style={{ width: MONTH_COL, alignItems: 'flex-end' }} testID={`karat-trend-cell-${k.purity}-${p.month}`} data-testid={`karat-trend-cell-${k.purity}-${p.month}`}>
                    {p.gp_pct == null
                      ? <Text style={{ fontSize: 10, color: '#9CA3AF' }}>—</Text>
                      : <Text style={{ fontSize: 10, fontWeight: '700', paddingHorizontal: 4, paddingVertical: 1, borderRadius: 4, color: tc?.text || '#1A1A2E', backgroundColor: tc?.bg || 'transparent' }} {...({ dataSet: { tier: p.tier || 'none' } } as any)}>
                          {p.gp_pct.toFixed(1)}%
                        </Text>}
                    <Text style={{ fontSize: 8, color: '#6B7280', marginTop: 1 }}>{p.net > 0 ? formatNum(p.net) : ''}</Text>
                  </View>
                );
              })}
              <View style={{ width: DELTA_COL, alignItems: 'flex-end' }}>
                <DeltaBadge delta={k.delta_pct} purity={k.purity} />
              </View>
            </View>
          ))}
        </View>
      </ScrollView>
      <Text style={{ fontSize: 8, color: '#9CA3AF', marginTop: 3 }}>
        Gold GP % = (Making GP + Stone GP) ÷ Net sales · small figure = net sales · ▲/▼ = change vs previous month{months.some(m => m.partial) ? ' · * month to date' : ''}
      </Text>
    </View>
  );
}
