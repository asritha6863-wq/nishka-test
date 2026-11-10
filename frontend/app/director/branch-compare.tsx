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
import { useAuthStore } from '../../store/authStore';
import { canCompareBranches } from '../../utils/privacy';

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
  // pt.288 — allow-list only (007, Tharique 107, Chairman, SuperAdmin).
  const authUser = useAuthStore((s) => s.user);
  const allowed = canCompareBranches(authUser);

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
  // v213.64 — When a branch shows zero sales, show a diagnostic banner so
  // the user can see whether the branch is missing from the uploaded Excel
  // or has a different stored name (e.g. "AL BARSHA" vs "BARSHA").
  const [coverage, setCoverage] = useState<any[]>([]);
  // v213.65 — Branch staleness map: branchId (canon) → days_since
  const [staleness, setStaleness] = useState<Record<string, { days: number | null; lastDdmm: string }>>({});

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

    // v213.65 — Cross-time staleness for every branch (independent of the
    // selected period). Renders as a chip next to each branch in both
    // dropdowns so directors can spot stale-data branches before running
    // a comparison.
    (async () => {
      try {
        const s = await api.get('/excel-upload/branch-staleness');
        const m: Record<string, { days: number | null; lastDdmm: string }> = {};
        (s.data?.branches || []).forEach((b: any) => {
          const canon = String(b.branch || '').toUpperCase().replace(/[^A-Z]/g, '');
          m[canon] = { days: b.days_since, lastDdmm: b.max_date_ddmm || '' };
        });
        setStaleness(m);
      } catch { /* non-fatal */ }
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

      // If either side is empty, fetch per-branch coverage so we can tell
      // the user *why* (missing upload vs branch-name mismatch).
      if ((l.totals.total_sales || 0) === 0 || (r.totals.total_sales || 0) === 0) {
        try {
          const cov = await api.get('/excel-upload/per-branch-coverage', {
            params: { year, month: month > 0 ? month : new Date().getMonth() + 1 },
          });
          setCoverage(cov.data?.branches || []);
        } catch { /* non-fatal */ }
      } else {
        setCoverage([]);
      }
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
              <DirhamSymbol size={14} color={Colors.textPrimary} />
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
              <DirhamSymbol size={14} color={Colors.textPrimary} />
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

      {!allowed ? (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 }} testID="branch-compare-restricted" data-testid="branch-compare-restricted">
          <Ionicons name="lock-closed-outline" size={40} color="#CBD5E1" />
          <Text style={{ fontSize: 15, fontWeight: '800', color: Colors.textPrimary, marginTop: 12, textAlign: 'center' }}>Compare Branches is restricted</Text>
          <Text style={{ fontSize: 12.5, color: '#6B7280', marginTop: 6, textAlign: 'center', lineHeight: 18 }}>Head-to-head store comparison is available to leadership only. Use Branch Performance for your own store(s).</Text>
        </View>
      ) : (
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
              {branches.map(b => {
                const k = String(b.branch_id || '').toUpperCase().replace(/[^A-Z]/g, '');
                const st = staleness[k] || staleness['AL' + k] || staleness[k.replace('AL', '')];
                return (
                  <TouchableOpacity
                    key={b.branch_id}
                    onPress={() => setLeftBranch(b.branch_id)}
                    style={[styles.branchChip, leftBranch === b.branch_id && styles.branchChipLeft]}
                    testID={`compare-left-${b.branch_id}`}
                  >
                    <Text style={[styles.branchChipText, leftBranch === b.branch_id && { color: '#FFF' }]}>{b.name}</Text>
                    {st && st.days != null && (
                      <View style={[
                        styles.staleChip,
                        st.days <= 2 ? styles.staleFresh : st.days <= 7 ? styles.staleAging : styles.staleStale,
                        leftBranch === b.branch_id && styles.staleChipOnActive,
                      ]} testID={`stale-left-${b.branch_id}`}>
                        <Text style={[styles.staleChipText, leftBranch === b.branch_id && { color: '#FFF' }]}>
                          {st.days === 0 ? 'today' : st.days === 1 ? '1d ago' : `${st.days}d ago`}
                        </Text>
                      </View>
                    )}
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
          </View>
          <View style={styles.vs}><Text style={styles.vsText}>VS</Text></View>
          <View style={styles.branchCol}>
            <Text style={[styles.branchLabel, { textAlign: 'right' }]}>Branch B</Text>
            <ScrollView style={{ maxHeight: 130 }}>
              {branches.map(b => {
                const k = String(b.branch_id || '').toUpperCase().replace(/[^A-Z]/g, '');
                const st = staleness[k] || staleness['AL' + k] || staleness[k.replace('AL', '')];
                return (
                  <TouchableOpacity
                    key={b.branch_id}
                    onPress={() => setRightBranch(b.branch_id)}
                    style={[styles.branchChip, rightBranch === b.branch_id && styles.branchChipRight]}
                    testID={`compare-right-${b.branch_id}`}
                  >
                    <Text style={[styles.branchChipText, rightBranch === b.branch_id && { color: '#FFF' }]}>{b.name}</Text>
                    {st && st.days != null && (
                      <View style={[
                        styles.staleChip,
                        st.days <= 2 ? styles.staleFresh : st.days <= 7 ? styles.staleAging : styles.staleStale,
                        rightBranch === b.branch_id && styles.staleChipOnActive,
                      ]} testID={`stale-right-${b.branch_id}`}>
                        <Text style={[styles.staleChipText, rightBranch === b.branch_id && { color: '#FFF' }]}>
                          {st.days === 0 ? 'today' : st.days === 1 ? '1d ago' : `${st.days}d ago`}
                        </Text>
                      </View>
                    )}
                  </TouchableOpacity>
                );
              })}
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

        {/* v213.64 — Diagnostic banner when a side is empty */}
        {(() => {
          const leftZero = (leftData.total_sales || 0) === 0 && !!leftBranch;
          const rightZero = (rightData.total_sales || 0) === 0 && !!rightBranch;
          if ((!leftZero && !rightZero) || coverage.length === 0) return null;

          const canon = (s: string) => String(s || '').toUpperCase().replace(/[^A-Z]/g, '');
          const findCov = (br: string) => coverage.find((c: any) => {
            const a = canon(c.branch);
            const b = canon(br);
            return a === b || a === 'AL' + b || a.replace('AL', '') === b;
          });
          const explain = (br: string) => {
            const cov = findCov(br);
            if (!cov) {
              const others = coverage.map((c: any) => c.branch).filter(Boolean).slice(0, 5).join(', ');
              return `No invoices uploaded for ${branchName(br)} in this period. Other branches with data: ${others || '(none)'}. Upload the matching Excel to fix this.`;
            }
            if (cov.rows > 0 && (cov.total_amount || 0) === 0) {
              return `${cov.rows} invoices found for ${branchName(br)} but with zero amount (data may have been sanitized). Re-upload the Excel.`;
            }
            return `Found ${cov.rows} rows (${cov.min_date_ddmm}–${cov.max_date_ddmm}) in raw data but the dashboard query returned zero. Stored as "${cov.branch}" — check branch-name spelling match.`;
          };

          return (
            <View testID="empty-data-diagnostic" style={styles.diagnostic}>
              <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}>
                <Ionicons name="information-circle" size={18} color="#92400E" />
                <Text style={styles.diagnosticTitle}>  Why is this empty?</Text>
              </View>
              {leftZero && (
                <Text style={styles.diagnosticBody}>
                  <Text style={{ fontWeight: '700' }}>{branchName(leftBranch)}: </Text>{explain(leftBranch)}
                </Text>
              )}
              {rightZero && (
                <Text style={styles.diagnosticBody}>
                  <Text style={{ fontWeight: '700' }}>{branchName(rightBranch)}: </Text>{explain(rightBranch)}
                </Text>
              )}
            </View>
          );
        })()}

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
      )}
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
  branchChip: { paddingHorizontal: 10, paddingVertical: 7, borderRadius: 8, marginBottom: 4, backgroundColor: '#F3F4F6', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  branchChipLeft: { backgroundColor: '#3B82F6' },
  branchChipRight: { backgroundColor: '#EF4444' },
  branchChipText: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },

  // v213.65 — Staleness chip on each branch row
  staleChip: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 8, marginLeft: 8 },
  staleFresh: { backgroundColor: '#D1FAE5' },
  staleAging: { backgroundColor: '#FEF3C7' },
  staleStale: { backgroundColor: '#FEE2E2' },
  staleChipOnActive: { backgroundColor: 'rgba(255,255,255,0.25)' },
  staleChipText: { fontSize: 10, fontWeight: '700', color: '#1F2937' },

  headlineRow: { flexDirection: 'row', gap: 8, marginBottom: 8 },
  headlineCell: { flex: 1, padding: 12, borderRadius: 12 },
  headlineBranch: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  headlineRoster: { fontSize: 11, color: '#6B7280', marginTop: 2 },

  // v213.64 — "Why is this empty?" diagnostic banner
  diagnostic: { backgroundColor: '#FFFBEB', borderRadius: 10, padding: 12, marginBottom: 10, borderLeftWidth: 4, borderLeftColor: '#F59E0B' },
  diagnosticTitle: { fontSize: 13, fontWeight: '800', color: '#92400E' },
  diagnosticBody: { fontSize: 12, color: '#78350F', lineHeight: 17, marginTop: 4 },

  compareCard: { backgroundColor: '#FFF', borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  cell: { flex: 1 },
  cellVal: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  amountRow: { flexDirection: 'row', alignItems: 'baseline', gap: 4 },
  labelBlock: { width: 110, alignItems: 'center' },
  rowLabel: { fontSize: 11, color: '#6B7280', fontWeight: '600', textTransform: 'uppercase' },
  deltaPill: { flexDirection: 'row', alignItems: 'center', gap: 2, marginTop: 4, paddingHorizontal: 6, paddingVertical: 2, borderRadius: 10 },
  deltaText: { fontSize: 11, fontWeight: '800' },

  footnote: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 12, padding: 8, backgroundColor: '#F9FAFB', borderRadius: 8 },
  footnoteText: { fontSize: 11, color: '#6B7280', flex: 1 },
});
