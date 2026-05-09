import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ActivityIndicator, TouchableOpacity, ScrollView, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../services/api';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';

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

export function BranchYearTargets({ year, month, focus = 'both' }: { year: number; month: number; focus?: 'mtd' | 'ytd' | 'both' }) {
  const user = useAuthStore((s) => s.user);
  const [data, setData] = useState<ComprehensiveData | null>(null);
  const [loading, setLoading] = useState(true);
  const [openCat, setOpenCat] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    (async () => {
      try {
        const eid = user?.employee_id ? `&employee_id=${encodeURIComponent(user.employee_id)}` : '';
        const res = await api.get(`/branch-targets/comprehensive?year=${year}&month=${month}${eid}`);
        if (mounted) setData(res.data);
      } catch (e) {
        console.log('BranchYearTargets load error', e);
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => { mounted = false; };
  }, [year, month, user]);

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
    window.open(`${base}/api/sales-dashboard/gp-reconciliation/export?${params.toString()}`, '_blank');
  };

  return (
    <View style={styles.card} data-testid="branch-year-targets">
      <View style={styles.headerRow}>
        <Text style={styles.titleSmall}>BRANCH TARGETS · MTD + YTD</Text>
        <View style={{ flex: 1 }} />
        {Platform.OS === 'web' && (
          <TouchableOpacity
            onPress={() => downloadGpReconciliation()}
            style={styles.gpAuditBtnAll}
            data-testid="bt-gp-audit-all"
          >
            <Ionicons name="download-outline" size={11} color="#fff" />
            <Text style={styles.gpAuditTextAll}>GP audit · all</Text>
          </TouchableOpacity>
        )}
        <Text style={styles.dateLabel}>YTD: {data.ytd_range.from} → {data.ytd_range.to}</Text>
      </View>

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
              data-testid={`bt-row-${b.branch}`}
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
                <TouchableOpacity
                  onPress={(e) => {
                    e.stopPropagation?.();
                    downloadGpReconciliation(b.branch);
                  }}
                  style={styles.gpAuditBtn}
                  data-testid={`bt-gp-audit-${b.branch}`}
                >
                  <Ionicons name="download-outline" size={11} color={Colors.primary} />
                  <Text style={styles.gpAuditText}>GP audit</Text>
                </TouchableOpacity>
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
                <Text style={styles.catTitle}>Category Breakdown ({MONTHS[data.month]} MTD)</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  <View>
                    <View style={[styles.catRow, styles.catHead]}>
                      <Text style={[styles.catCell, { width: 100 }]}>Category</Text>
                      <Text style={[styles.catCell, { width: 70, textAlign: 'right' }]}>Sales %</Text>
                      <Text style={[styles.catCell, { width: 70, textAlign: 'right' }]}>GP %</Text>
                      <Text style={[styles.catCell, { width: 110, textAlign: 'right' }]}>Sales (A/T)</Text>
                      <Text style={[styles.catCell, { width: 110, textAlign: 'right' }]}>GP (A/T)</Text>
                    </View>
                    {b.categories.map(c => (
                      <View key={c.category} style={styles.catRow}>
                        <Text style={[styles.catCell, { width: 100, fontWeight: '700' }]}>{c.category}</Text>
                        <Text style={[styles.catCell, { width: 70, textAlign: 'right', color: tierColor(c.sales.tier, c.sales.achievement_pct), fontWeight: '700' }]}>
                          {c.sales.achievement_pct}%
                        </Text>
                        <Text style={[styles.catCell, { width: 70, textAlign: 'right', color: tierColor(c.gp.tier, c.gp.achievement_pct), fontWeight: '700' }]}>
                          {c.gp.achievement_pct}%
                        </Text>
                        <Text style={[styles.catCell, { width: 110, textAlign: 'right', fontSize: 10 }]}>
                          {fmt(c.sales.actual)}/{fmt(c.sales.target)}
                        </Text>
                        <Text style={[styles.catCell, { width: 110, textAlign: 'right', fontSize: 10 }]}>
                          {fmt(c.gp.actual)}/{fmt(c.gp.target)}
                        </Text>
                      </View>
                    ))}
                  </View>
                </ScrollView>
              </View>
            )}
          </View>
        );
      })}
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
  catTitle: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 },
  catRow: { flexDirection: 'row', paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  catHead: { backgroundColor: '#F9FAFB' },
  catCell: { fontSize: 11, color: Colors.textPrimary, paddingHorizontal: 4 },
});
