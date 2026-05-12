import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { Aed } from '../../components/Aed';
import { DirhamSymbol } from '../../components/DirhamSymbol';

const MONTHS = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December',
];

type AuditRow = {
  employee_id: string | null;
  name: string;
  branch: string;
  total_sales: number;
  total_gp: number;
  achievement_pct: number;
  total_pieces: number;
  total_bills: number;
  pieces_incentive: number;
  direct_now: number;
  direct_before_fix: number;
  topup_owed: number;
};

/**
 * Incentive Audit — surfaces retroactive top-ups owed because the
 * `pcs` field was being read as `pieces` until the 12/05/2026 fix, so
 * `pieces_incentive` silently returned AED 0 for every salesperson
 * since the 08/05 policy launched.
 *
 * Director/Admin only. Sorts by largest top-up owed so HR can prioritise
 * the biggest gaps first.
 */
export default function IncentiveAuditPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [branch, setBranch] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<{
    summary: any;
    salespeople: AuditRow[];
    pool_pct: number;
    direct_share_pct: number;
  } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params: any = { year, month, min_topup_aed: 0.5 };
      if (branch) params.branch = branch;
      const r = await api.get('/sales-dashboard/incentive-audit', { params });
      setData(r.data);
    } catch (e) {
      console.error('Audit load failed', e);
      setData(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [year, month, branch]);

  useEffect(() => { load(); }, [load]);

  const adjustMonth = (delta: number) => {
    let m = month + delta;
    let y = year;
    if (m < 1) { m = 12; y -= 1; }
    if (m > 12) { m = 1; y += 1; }
    setMonth(m); setYear(y);
  };

  const exportCSV = () => {
    if (!data?.salespeople?.length) return;
    const header = [
      'Employee ID','Name','Branch','Sales (AED)','GP (AED)','Achievement %',
      'Pieces','Bills','Pieces Incentive (AED)',
      'Direct (corrected)','Direct (buggy)','Top-up Owed (AED)',
    ];
    const rows = data.salespeople.map(p => [
      p.employee_id || '',
      `"${p.name.replace(/"/g, '""')}"`,
      p.branch || '',
      p.total_sales, p.total_gp, p.achievement_pct,
      p.total_pieces, p.total_bills, p.pieces_incentive,
      p.direct_now, p.direct_before_fix, p.topup_owed,
    ]);
    const csv = [header, ...rows].map(r => r.join(',')).join('\n');
    if (Platform.OS === 'web') {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `incentive-audit-${year}-${String(month).padStart(2,'0')}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  const branches = ['', 'AL Karama', 'Hamdan', 'Barsha', 'Musaffah'];
  const isSuperAdmin = user?.role === 'superadmin';

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <BackButton onPress={() => router.back()} />
        <View style={{ flex: 1 }}>
          <Text style={styles.title} testID="audit-title">Incentive Audit</Text>
          <Text style={styles.subtitle}>Retroactive top-up identifier (pieces incentive fix)</Text>
        </View>
        <TouchableOpacity
          style={[styles.exportBtn, !data?.salespeople?.length && { opacity: 0.4 }]}
          onPress={exportCSV}
          disabled={!data?.salespeople?.length}
          testID="audit-export-csv"
        >
          <Ionicons name="download-outline" size={16} color="#FFF" />
          <Text style={styles.exportBtnText}>CSV</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.filterRow}>
        <TouchableOpacity onPress={() => adjustMonth(-1)} style={styles.navBtn} testID="audit-prev-month">
          <Ionicons name="chevron-back" size={18} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.monthLabel}>{MONTHS[month - 1]} {year}</Text>
        <TouchableOpacity onPress={() => adjustMonth(1)} style={styles.navBtn} testID="audit-next-month">
          <Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} />
        </TouchableOpacity>
      </View>

      {isSuperAdmin && (
        <View style={styles.branchChipRow}>
          {branches.map(b => (
            <TouchableOpacity
              key={b || 'ALL'}
              onPress={() => setBranch(b)}
              style={[styles.branchChip, branch === b && styles.branchChipActive]}
              testID={`audit-branch-${b || 'all'}`}
            >
              <Text style={[styles.branchChipText, branch === b && styles.branchChipTextActive]}>
                {b || 'All branches'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>
      )}

      <ScrollView
        style={{ flex: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
      >
        {loading ? (
          <View style={styles.centerStatus}>
            <ActivityIndicator size="large" color={Colors.primary} />
            <Text style={styles.loadingText}>Recomputing incentives…</Text>
          </View>
        ) : !data || !data.salespeople?.length ? (
          <View style={styles.centerStatus}>
            <Ionicons name="checkmark-circle" size={48} color="#10B981" />
            <Text style={styles.emptyText}>No top-up owed for {MONTHS[month - 1]} {year}</Text>
            <Text style={styles.emptySubtext}>All salespeople already credited correctly</Text>
          </View>
        ) : (
          <>
            <View style={styles.summaryRow}>
              <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7', borderColor: '#FDE68A' }]}>
                <Text style={styles.summaryLabel}>Total top-up owed</Text>
                <Aed amount={data.summary.total_topup_owed} size={22} bold color="#92400E" />
                <Text style={styles.summaryHint}>{data.direct_share_pct}% direct share applied</Text>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE', borderColor: '#BFDBFE' }]}>
                <Text style={styles.summaryLabel}>Salespeople affected</Text>
                <Text style={[styles.summaryValue, { color: '#1E40AF' }]}>{data.summary.salespeople_count}</Text>
                <Text style={styles.summaryHint}>need retroactive credit</Text>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5', borderColor: '#A7F3D0' }]}>
                <Text style={styles.summaryLabel}>Pieces uncredited</Text>
                <Text style={[styles.summaryValue, { color: '#065F46' }]}>{data.summary.total_pieces_credited}</Text>
                <Text style={styles.summaryHint}>× AED 1/pc slab rate</Text>
              </View>
            </View>

            <View style={styles.bannerCard} testID="audit-banner">
              <Ionicons name="information-circle" size={18} color="#1E3A8A" />
              <Text style={styles.bannerText}>
                The pieces incentive field was reading the wrong Mongo column (`pieces` instead of `pcs`)
                from 08/05 onwards. The values below show the gap between the
                buggy 75% direct take vs the corrected math. Pass this CSV to HR for payroll top-up.
              </Text>
            </View>

            <View style={styles.tableHeader}>
              <Text style={[styles.th, { flex: 1.6 }]}>Salesperson</Text>
              <Text style={[styles.th, { width: 50, textAlign: 'right' }]}>Pcs</Text>
              <Text style={[styles.th, { flex: 1, textAlign: 'right' }]}>Now</Text>
              <Text style={[styles.th, { flex: 1, textAlign: 'right', color: '#B91C1C' }]}>Top-up</Text>
            </View>

            {data.salespeople.map((p, idx) => (
              <View key={`${p.name}-${idx}`} style={styles.row} testID={`audit-row-${idx}`}>
                <View style={{ flex: 1.6 }}>
                  <Text style={styles.rowName} numberOfLines={1}>{p.name}</Text>
                  <Text style={styles.rowMeta}>
                    {p.employee_id || '—'} · {p.branch} · {p.achievement_pct}%
                  </Text>
                </View>
                <Text style={[styles.cell, { width: 50, textAlign: 'right' }]}>{p.total_pieces}</Text>
                <View style={{ flex: 1, alignItems: 'flex-end' }}>
                  <Aed amount={p.direct_now} size={11} color={Colors.textPrimary} bold />
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <Text style={styles.beforeLbl}>was </Text>
                    <Aed amount={p.direct_before_fix} size={9} color={Colors.textSecondary} />
                  </View>
                </View>
                <View style={{ flex: 1, alignItems: 'flex-end' }}>
                  <Aed amount={p.topup_owed} size={13} color="#B91C1C" bold />
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <Text style={styles.beforeLbl}>+ </Text>
                    <DirhamSymbol size={8} color={Colors.textSecondary} />
                    <Text style={styles.beforeLbl}> {p.pieces_incentive.toFixed(2)} pcs</Text>
                  </View>
                </View>
              </View>
            ))}

            <View style={styles.footerSpacer} />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  subtitle: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  exportBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: Colors.primary, paddingHorizontal: 12, paddingVertical: 7,
    borderRadius: 8,
  },
  exportBtnText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  filterRow: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
    gap: 16, paddingVertical: 12, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  navBtn: { padding: 6, borderRadius: 6, backgroundColor: '#F3F4F6' },
  monthLabel: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, minWidth: 130, textAlign: 'center' },
  branchChipRow: {
    flexDirection: 'row', flexWrap: 'wrap', gap: 6, paddingHorizontal: 16,
    paddingVertical: 8, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#E5E7EB',
  },
  branchChip: {
    paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999,
    backgroundColor: '#F3F4F6',
  },
  branchChipActive: { backgroundColor: Colors.primary },
  branchChipText: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  branchChipTextActive: { color: '#FFF' },
  centerStatus: { alignItems: 'center', justifyContent: 'center', padding: 48, gap: 8 },
  loadingText: { fontSize: 12, color: Colors.textSecondary, marginTop: 8 },
  emptyText: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginTop: 8 },
  emptySubtext: { fontSize: 11, color: Colors.textSecondary },
  summaryRow: {
    flexDirection: 'row', gap: 8, paddingHorizontal: 12, paddingTop: 12,
  },
  summaryCard: {
    flex: 1, padding: 10, borderRadius: 10, borderWidth: 1,
  },
  summaryLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  summaryValue: { fontSize: 22, fontWeight: '800', marginTop: 2 },
  summaryHint: { fontSize: 9, color: Colors.textSecondary, marginTop: 2 },
  bannerCard: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 8,
    backgroundColor: '#EFF6FF', borderColor: '#BFDBFE', borderWidth: 1,
    margin: 12, padding: 10, borderRadius: 10,
  },
  bannerText: { flex: 1, fontSize: 11, color: '#1E3A8A', lineHeight: 16 },
  tableHeader: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 12, paddingVertical: 8,
    backgroundColor: '#F9FAFB',
    borderTopWidth: 1, borderBottomWidth: 1, borderColor: '#E5E7EB',
  },
  th: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.3 },
  row: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#FFF',
    borderBottomWidth: 1, borderBottomColor: '#F3F4F6',
  },
  rowName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  rowMeta: { fontSize: 10, color: Colors.textSecondary, marginTop: 1 },
  cell: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  beforeLbl: { fontSize: 9, color: Colors.textSecondary, fontWeight: '500' },
  footerSpacer: { height: 40 },
});
