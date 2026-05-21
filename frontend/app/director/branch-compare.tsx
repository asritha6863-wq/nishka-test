/**
 * Branch Compare — two-column head-to-head view.
 *
 * Powers the "Compare Branches" tile on the Director home. Lets leadership
 * pick any two branches for the same window and see Sales / GP / Schemes /
 * Net Earned side-by-side, with delta arrows. Reuses the existing
 * /api/scheme-incentives/branch-performance/{branch_id} endpoint twice in
 * parallel — no new backend work.
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api, branchAPI } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { DirhamSymbol } from '../../components/DirhamSymbol';

const MONTHS = [
  { label: 'All Year', value: 0 }, { label: 'Jan', value: 1 }, { label: 'Feb', value: 2 },
  { label: 'Mar', value: 3 }, { label: 'Apr', value: 4 }, { label: 'May', value: 5 },
  { label: 'Jun', value: 6 }, { label: 'Jul', value: 7 }, { label: 'Aug', value: 8 },
  { label: 'Sep', value: 9 }, { label: 'Oct', value: 10 }, { label: 'Nov', value: 11 }, { label: 'Dec', value: 12 },
];

type Totals = {
  total_sales: number; total_gp: number; gp_pct: number;
  total_schemes: number; gross_incentive: number;
  eligible: number; net_earned: number;
};

const emptyTotals: Totals = {
  total_sales: 0, total_gp: 0, gp_pct: 0,
  total_schemes: 0, gross_incentive: 0, eligible: 0, net_earned: 0,
};

export default function BranchComparePage() {
  const router = useRouter();
  const now = new Date();

  const [branches, setBranches] = useState<any[]>([]);
  const [leftBranch, setLeftBranch] = useState<string>('');
  const [rightBranch, setRightBranch] = useState<string>('');
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [leftData, setLeftData] = useState<Totals>(emptyTotals);
  const [rightData, setRightData] = useState<Totals>(emptyTotals);
  const [leftRoster, setLeftRoster] = useState(0);
  const [rightRoster, setRightRoster] = useState(0);

  useEffect(() => {
    (async () => {
      try {
        const r = await branchAPI.getAllBranches();
        const bs = (r.data || []).filter((b: any) => {
          const id = String(b.branch_id || '').toUpperCase().replace(/[^A-Z]/g, '');
          return id !== 'HO' && id !== 'HEADOFFICE';
        });
        setBranches(bs);
        if (bs.length >= 2) {
          setLeftBranch(bs[0].branch_id);
          setRightBranch(bs[1].branch_id);
        }
      } catch (e) { console.error('load branches', e); }
    })();
  }, []);

  const buildDateParams = () => {
    if (month > 0) {
      const sd = new Date(year, month - 1, 1).toISOString().slice(0, 10);
      const ed = new Date(year, month, 0).toISOString().slice(0, 10);
      return { start_date: sd, end_date: ed };
    }
    return { start_date: `${year}-01-01`, end_date: `${year}-12-31` };
  };

  const fetchOne = async (br: string): Promise<{ totals: Totals; roster: number }> => {
    if (!br) return { totals: emptyTotals, roster: 0 };
    const params = buildDateParams();
    const r = await api.get(`/scheme-incentives/branch-performance/${encodeURIComponent(br)}`, { params });
    const t = r.data?.totals || {};
    return {
      totals: {
        total_sales: t.total_sales || 0,
        total_gp: t.total_gp || 0,
        gp_pct: t.gp_pct || 0,
        total_schemes: t.total_schemes || 0,
        gross_incentive: t.gross_incentive || 0,
        eligible: t.eligible || 0,
        net_earned: t.net_earned || 0,
      },
      roster: (r.data?.employees || []).filter((e: any) => (e.total_sales || 0) > 0).length,
    };
  };

  const load = useCallback(async () => {
    if (!leftBranch || !rightBranch) return;
    setLoading(true);
    try {
      const [l, r] = await Promise.all([fetchOne(leftBranch), fetchOne(rightBranch)]);
      setLeftData(l.totals); setLeftRoster(l.roster);
      setRightData(r.totals); setRightRoster(r.roster);
    } catch (e) {
      console.error('compare load', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [leftBranch, rightBranch, year, month]);

  useEffect(() => { load(); }, [load]);

  // ---- Render helpers ----
  const deltaArrow = (lhs: number, rhs: number) => {
    const diff = lhs - rhs;
    if (Math.abs(diff) < 0.01 || (lhs === 0 && rhs === 0)) {
      return { dir: 'flat', pct: 0, color: '#9CA3AF', icon: 'remove' as const };
    }
    const base = rhs || lhs || 1;
    const pct = Math.round((diff / Math.abs(base)) * 100);
    return diff > 0
      ? { dir: 'up', pct, color: '#10B981', icon: 'arrow-up' as const }
      : { dir: 'down', pct, color: '#EF4444', icon: 'arrow-down' as const };
  };

  const branchName = (id: string) =>
    branches.find(b => b.branch_id === id)?.name || id || '—';

  const Row = ({
    label, leftVal, rightVal, format = 'num', testIdKey,
  }: { label: string; leftVal: number; rightVal: number;
       format?: 'num' | 'aed' | 'pct'; testIdKey: string }) => {
    const d = deltaArrow(leftVal, rightVal);
    const fmt = (v: number) =>
      format === 'aed' ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) :
      format === 'pct' ? `${v.toFixed(1)}%` :
      v.toLocaleString();
    return (
      <View style={styles.row} testID={`compare-row-${testIdKey}`}>
        <View style={styles.cell}>
          {format === 'aed' ? (
            <View style={styles.amountRow}>
              <DirhamSymbol size={12} color={Colors.textPrimary} />
              <Text style={styles.cellVal} testID={`compare-${testIdKey}-left`}>{fmt(leftVal)}</Text>
            </View>
          ) : (
            <Text style={styles.cellVal} testID={`compare-${testIdKey}-left`}>{fmt(leftVal)}</Text>
          )}
        </View>
        <View style={styles.labelBlock}>
          <Text style={styles.rowLabel}>{label}</Text>
          <View style={[styles.deltaPill, { backgroundColor: d.color + '20' }]}>
            <Ionicons name={d.icon} size={11} color={d.color} />
            {d.dir !== 'flat' ? (
              <Text style={[styles.deltaText, { color: d.color }]}>{Math.abs(d.pct)}%</Text>
            ) : (
              <Text style={[styles.deltaText, { color: d.color }]}>=</Text>
            )}
          </View>
        </View>
        <View style={[styles.cell, { alignItems: 'flex-end' }]}>
          {format === 'aed' ? (
            <View style={styles.amountRow}>
              <DirhamSymbol size={12} color={Colors.textPrimary} />
              <Text style={styles.cellVal} testID={`compare-${testIdKey}-right`}>{fmt(rightVal)}</Text>
            </View>
          ) : (
            <Text style={styles.cellVal} testID={`compare-${testIdKey}-right`}>{fmt(rightVal)}</Text>
          )}
        </View>
      </View>
    );
  };

  return (
    <SafeAreaView style={styles.container} testID="branch-compare-page">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.title}>Compare Branches</Text>
        <View style={{ width: 36 }} />
      </View>

      <ScrollView
        style={{ flex: 1 }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        contentContainerStyle={{ padding: 12, paddingBottom: 80 }}
      >
        {/* Month + year picker */}
        <View style={styles.pickerCard}>
          <Text style={styles.pickerLabel}>Period</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <View style={{ flexDirection: 'row', gap: 6 }}>
              {MONTHS.map(m => (
                <TouchableOpacity
                  key={m.value}
                  onPress={() => setMonth(m.value)}
                  style={[styles.chip, month === m.value && styles.chipActive]}
                  testID={`compare-month-${m.value}`}
                >
                  <Text style={[styles.chipText, month === m.value && styles.chipTextActive]}>{m.label}</Text>
                </TouchableOpacity>
              ))}
            </View>
          </ScrollView>
          <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
            {[year - 1, year, year + 1].map(y => (
              <TouchableOpacity
                key={y}
                onPress={() => setYear(y)}
                style={[styles.chip, year === y && styles.chipActive]}
              >
                <Text style={[styles.chipText, year === y && styles.chipTextActive]}>{y}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>

        {/* Branch pickers — two columns */}
        <View style={styles.branchPickers}>
          <View style={styles.branchCol}>
            <Text style={styles.branchLabel}>Branch A</Text>
            <ScrollView style={{ maxHeight: 130 }}>
              {branches.map(b => (
                <TouchableOpacity
                  key={b.branch_id}
                  onPress={() => setLeftBranch(b.branch_id)}
                  style={[styles.branchChip, leftBranch === b.branch_id && styles.branchChipLeft]}
                  testID={`compare-left-${b.branch_id}`}
                >
                  <Text style={[styles.branchChipText, leftBranch === b.branch_id && { color: '#FFF' }]}>{b.name}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
          <View style={styles.vs}><Text style={styles.vsText}>VS</Text></View>
          <View style={styles.branchCol}>
            <Text style={[styles.branchLabel, { textAlign: 'right' }]}>Branch B</Text>
            <ScrollView style={{ maxHeight: 130 }}>
              {branches.map(b => (
                <TouchableOpacity
                  key={b.branch_id}
                  onPress={() => setRightBranch(b.branch_id)}
                  style={[styles.branchChip, rightBranch === b.branch_id && styles.branchChipRight]}
                  testID={`compare-right-${b.branch_id}`}
                >
                  <Text style={[styles.branchChipText, rightBranch === b.branch_id && { color: '#FFF' }]}>{b.name}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        </View>

        {/* Headline row */}
        <View style={styles.headlineRow}>
          <View style={[styles.headlineCell, { backgroundColor: '#EFF6FF' }]}>
            <Text style={styles.headlineBranch} numberOfLines={1}>{branchName(leftBranch)}</Text>
            <Text style={styles.headlineRoster}>{leftRoster} active sellers</Text>
          </View>
          <View style={[styles.headlineCell, { backgroundColor: '#FEF2F2' }]}>
            <Text style={[styles.headlineBranch, { textAlign: 'right' }]} numberOfLines={1}>{branchName(rightBranch)}</Text>
            <Text style={[styles.headlineRoster, { textAlign: 'right' }]}>{rightRoster} active sellers</Text>
          </View>
        </View>

        {loading ? (
          <View style={{ padding: 40, alignItems: 'center' }}>
            <ActivityIndicator size="large" color={Colors.primary} />
          </View>
        ) : (
          <View style={styles.compareCard}>
            <Row testIdKey="sales" label="Sales" format="aed" leftVal={leftData.total_sales} rightVal={rightData.total_sales} />
            <Row testIdKey="gp" label="GP" format="aed" leftVal={leftData.total_gp} rightVal={rightData.total_gp} />
            <Row testIdKey="gp-pct" label="GP %" format="pct" leftVal={leftData.gp_pct} rightVal={rightData.gp_pct} />
            <Row testIdKey="schemes" label="Schemes" leftVal={leftData.total_schemes} rightVal={rightData.total_schemes} />
            <Row testIdKey="scheme-gross" label="Scheme Gross" format="aed" leftVal={leftData.gross_incentive} rightVal={rightData.gross_incentive} />
            <Row testIdKey="scheme-net" label="Scheme Net" format="aed" leftVal={leftData.net_earned} rightVal={rightData.net_earned} />
          </View>
        )}

        <View style={styles.footnote}>
          <Ionicons name="information-circle" size={14} color="#9CA3AF" />
          <Text style={styles.footnoteText}>
            Delta % is calculated as (Branch A − Branch B) ÷ Branch B. Green = A ahead, Red = B ahead.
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

  pickerCard: { backgroundColor: '#FFF', borderRadius: 12, padding: 12, marginBottom: 12 },
  pickerLabel: { fontSize: 12, fontWeight: '700', color: '#6B7280', marginBottom: 6 },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 16, backgroundColor: '#F3F4F6' },
  chipActive: { backgroundColor: Colors.primary },
  chipText: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  chipTextActive: { color: '#FFF' },

  branchPickers: { flexDirection: 'row', gap: 8, marginBottom: 12, alignItems: 'stretch' },
  branchCol: { flex: 1, backgroundColor: '#FFF', borderRadius: 12, padding: 10 },
  vs: { width: 32, alignItems: 'center', justifyContent: 'center' },
  vsText: { fontSize: 14, fontWeight: '800', color: '#6366F1' },
  branchLabel: { fontSize: 11, fontWeight: '700', color: '#6B7280', marginBottom: 6, textTransform: 'uppercase' },
  branchChip: { paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8, marginBottom: 4, backgroundColor: '#F3F4F6' },
  branchChipLeft: { backgroundColor: '#3B82F6' },
  branchChipRight: { backgroundColor: '#EF4444' },
  branchChipText: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },

  headlineRow: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  headlineCell: { flex: 1, padding: 12, borderRadius: 12 },
  headlineBranch: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  headlineRoster: { fontSize: 11, color: '#6B7280', marginTop: 2 },

  compareCard: { backgroundColor: '#FFF', borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  cell: { flex: 1 },
  cellVal: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  amountRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  labelBlock: { width: 110, alignItems: 'center' },
  rowLabel: { fontSize: 11, color: '#6B7280', fontWeight: '600', textTransform: 'uppercase' },
  deltaPill: { flexDirection: 'row', alignItems: 'center', gap: 2, marginTop: 4, paddingHorizontal: 6, paddingVertical: 2, borderRadius: 10 },
  deltaText: { fontSize: 11, fontWeight: '800' },

  footnote: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 12, padding: 8, backgroundColor: '#F9FAFB', borderRadius: 8 },
  footnoteText: { fontSize: 11, color: '#6B7280', flex: 1 },
});
