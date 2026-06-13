import React, { useCallback, useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';

interface CatRow { category: string; sales: number; gp: number; gp_pct: number; }
interface ReviewRow {
  salesperson: string;
  branch: string;
  hr_branch?: string;
  branch_mismatch?: boolean;
  sales: number;
  gp_target: number;
  gap: number;
  achievement_pct: number | null;
  gp: number;
  gp_pct: number;
  bill_count: number;
  status: 'hit' | 'nearly' | 'missed' | 'no_target';
  categories: CatRow[];
}
interface Summary {
  salesperson_count: number;
  hit_count: number;
  nearly_count: number;
  missed_count: number;
  no_target_count: number;
  total_sales: number;
  total_gp_target: number;
  total_achievement_pct: number | null;
  total_gp: number;
  total_gp_pct: number;
}
interface UnmatchedTarget { employee_name: string; branch: string; gp_target: number; }
interface TillFlow { branch: string; gp: number; bills: number; }
interface TransferRow {
  salesperson: string;
  home_branch: string;
  home_gp: number;
  moved_gp: number;
  total_gp: number;
  moved_pct: number;
  till_branches: TillFlow[];
}

const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const MONTHS_FULL = ['January','February','March','April','May','June','July','August','September','October','November','December'];

const STATUS_COLORS: Record<string, string> = {
  hit: '#16A34A', nearly: '#F59E0B', missed: '#DC2626', no_target: '#6B7280',
};
const STATUS_LABELS: Record<string, string> = {
  hit: '✓ Hit', nearly: 'Nearly', missed: 'Missed', no_target: 'No target',
};

type StatusFilter = 'all' | 'hit' | 'nearly' | 'missed' | 'no_target';

export default function PerformanceReview() {
  const user = useAuthStore(s => s.user);
  // Read `focus_sp`, `year`, `month` query params so we can deep-link from
  // the Sales tab's TargetCard ("tap salesperson → open their performance
  // review with their row pre-expanded").
  const params = useLocalSearchParams<{ focus_sp?: string; year?: string; month?: string }>();
  const today = new Date();
  const lastMonth = today.getMonth() === 0 ? 12 : today.getMonth();
  const lastMonthYear = today.getMonth() === 0 ? today.getFullYear() - 1 : today.getFullYear();

  const initialYear = params.year ? parseInt(params.year, 10) || lastMonthYear : lastMonthYear;
  const initialMonth = params.month ? parseInt(params.month, 10) || lastMonth : lastMonth;
  const [year, setYear] = useState(initialYear);
  const [month, setMonth] = useState(initialMonth);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [rows, setRows] = useState<ReviewRow[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [openSp, setOpenSp] = useState<string | null>(params.focus_sp || null);
  const [filter, setFilter] = useState<StatusFilter>('all');
  const [branchFilter, setBranchFilter] = useState<string>('all');
  const [unmatchedTargets, setUnmatchedTargets] = useState<UnmatchedTarget[]>([]);
  const [showUnmatched, setShowUnmatched] = useState(false);
  const [transfers, setTransfers] = useState<TransferRow[]>([]);
  const [showTransfers, setShowTransfers] = useState(false);

  const load = useCallback(async () => {
    try {
      const eid = user?.employee_id || '';
      const [res, tRes] = await Promise.all([
        api.get(`/sales-dashboard/targets/performance-review?year=${year}&month=${month}&employee_id=${eid}`),
        api.get(`/sales-dashboard/targets/branch-transfer-insight?year=${year}&month=${month}&employee_id=${eid}`),
      ]);
      setRows(res.data?.rows || []);
      setSummary(res.data?.summary || null);
      setUnmatchedTargets(res.data?.unmatched_targets || []);
      setTransfers(tRes.data?.rows || []);
    } catch (e) {
      console.log('performance-review error', e);
    } finally {
      setLoading(false); setRefreshing(false);
    }
  }, [year, month, user]);

  useEffect(() => { setLoading(true); load(); }, [load]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const fmt = (n: number) =>
    new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);

  const branches = Array.from(new Set(rows.map(r => (r.branch || '').toUpperCase()))).filter(Boolean).sort();
  const filtered = rows.filter(r =>
    (filter === 'all' || r.status === filter) &&
    (branchFilter === 'all' || (r.branch || '').toUpperCase() === branchFilter)
  );

  // Branch Transfer Insight (v213.169): quick lookup so each grid row can flag a
  // seller who rang bills at another till, plus a scoped list for the card.
  const transferBySp = React.useMemo(() => {
    const m: Record<string, TransferRow> = {};
    transfers.forEach(t => { m[t.salesperson] = t; });
    return m;
  }, [transfers]);
  const visibleTransfers = transfers.filter(t =>
    branchFilter === 'all' || (t.home_branch || '').toUpperCase() === branchFilter
  );
  const visibleMovedGp = visibleTransfers.reduce((s, t) => s + (t.moved_gp || 0), 0);

  // v213.45 (20/05/2026): when a branch chip or status chip is active, the
  // headline KPIs / "TOTAL GP vs GP TARGET" must reflect the FILTERED rows.
  // Before this fix the headline always showed the group-wide totals from
  // the API's `summary` block, which surfaced as the user-reported bug:
  // "see karama has more than 700000 gp target which has been uploaded in
  // backend in data upload here only 3,378,108 only showing" — the 3.38M
  // was the all-branches total, not the KARAMA-only total the user was
  // expecting (~1.16M from their Excel upload).
  //
  // Falls back to the API `summary` only when nothing is filtered (so the
  // group-wide totals still show on first load). Costs nothing — these
  // are pure reductions over the already-filtered array.
  const isFiltered = filter !== 'all' || branchFilter !== 'all';
  const computedSummary = React.useMemo(() => {
    if (!isFiltered || !summary) return summary; // pass-through when nothing's narrowed
    const total_sales = filtered.reduce((s, r) => s + (r.sales || 0), 0);
    const total_gp = filtered.reduce((s, r) => s + (r.gp || 0), 0);
    const total_gp_target = filtered.reduce((s, r) => s + (r.gp_target || 0), 0);
    return {
      ...summary,
      salesperson_count: filtered.length,
      hit_count: filtered.filter(r => r.status === 'hit').length,
      nearly_count: filtered.filter(r => r.status === 'nearly').length,
      missed_count: filtered.filter(r => r.status === 'missed').length,
      no_target_count: filtered.filter(r => r.status === 'no_target').length,
      total_sales: Math.round(total_sales * 100) / 100,
      total_gp: Math.round(total_gp * 100) / 100,
      total_gp_target: Math.round(total_gp_target * 100) / 100,
      total_achievement_pct: total_gp_target > 0 ? Math.round((total_gp / total_gp_target) * 1000) / 10 : null,
      total_gp_pct: total_sales > 0 ? Math.round((total_gp / total_sales) * 10000) / 100 : 0,
    };
  }, [isFiltered, summary, filtered]);

  const exportCsv = () => {
    if (filtered.length === 0) return;
    const headers = ['Salesperson', 'Branch', 'Status', 'GP Actual (AED)', 'GP Target (AED)', 'GP Gap (AED)', 'Achievement %', 'GP %', 'Bills', 'Sales (AED)'];
    const rowsCsv = filtered.map(r => [
      `"${r.salesperson.replace(/"/g, '""')}"`,
      `"${r.branch || ''}"`,
      r.status,
      r.gp.toFixed(2),
      r.gp_target.toFixed(2),
      r.gap.toFixed(2),
      r.achievement_pct === null ? '' : r.achievement_pct.toFixed(1),
      r.gp_pct.toFixed(2),
      r.bill_count,
      r.sales.toFixed(2),
    ].join(','));
    const csv = [headers.join(','), ...rowsCsv].join('\n');
    const filename = `performance-review_${year}-${String(month).padStart(2,'0')}_${branchFilter}_${filter}.csv`;

    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', filename);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    } else {
      console.log('CSV export only supported on web in this build:', filename);
    }
  };

  // v213.50 — Header subtitle now reflects the user's effective scope:
  // global-view roles (HR/COO/MD/Chairman/SuperAdmin) see "all-branches";
  // everyone else sees "branch-scoped". Without this, an HR who was
  // bumped from branch-scoped to global view in v213.50 saw a misleading
  // "branch-scoped" tag despite seeing all five branches.
  const isGlobalView = ['superadmin', 'coo', 'chairman', 'md', 'ceo', 'hr'].includes(
    (user?.role || '').toLowerCase()
  );
  const scopeLabel = isGlobalView ? 'all-branches' : 'branch-scoped';

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Performance Review</Text>
          <Text style={styles.headerSub} data-testid="pr-scope-label">{MONTHS_FULL[month-1]} {year} · {scopeLabel}</Text>
        </View>
      </View>

      {loading ? (
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 14, paddingBottom: 40 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          {/* Year + month pills */}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pillRow}>
            {[year-1, year, year+1].map(y => (
              <TouchableOpacity key={y} style={[styles.pill, year === y && styles.pillActive]} onPress={() => setYear(y)} data-testid={`pr-year-${y}`}>
                <Text style={[styles.pillText, year === y && styles.pillTextActive]}>{y}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pillRow}>
            {MONTHS.map((m, i) => (
              <TouchableOpacity key={m} style={[styles.pill, month === i+1 && styles.pillActive]} onPress={() => setMonth(i+1)} data-testid={`pr-month-${i+1}`}>
                <Text style={[styles.pillText, month === i+1 && styles.pillTextActive]}>{m}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>

          {/* Summary KPI strip */}
          {computedSummary && (
            <View style={styles.kpiStrip}>
              <View style={[styles.kpi, { borderLeftColor: '#16A34A' }]}>
                <Text style={styles.kpiLabel}>HIT</Text>
                <Text style={[styles.kpiVal, { color: '#16A34A' }]}>{computedSummary.hit_count}</Text>
              </View>
              <View style={[styles.kpi, { borderLeftColor: '#F59E0B' }]}>
                <Text style={styles.kpiLabel}>NEARLY</Text>
                <Text style={[styles.kpiVal, { color: '#F59E0B' }]}>{computedSummary.nearly_count}</Text>
              </View>
              <View style={[styles.kpi, { borderLeftColor: '#DC2626' }]}>
                <Text style={styles.kpiLabel}>MISSED</Text>
                <Text style={[styles.kpiVal, { color: '#DC2626' }]}>{computedSummary.missed_count}</Text>
              </View>
              <View style={[styles.kpi, { borderLeftColor: '#6B7280' }]}>
                <Text style={styles.kpiLabel}>NO TARGET</Text>
                <Text style={[styles.kpiVal, { color: '#6B7280' }]}>{computedSummary.no_target_count}</Text>
              </View>
            </View>
          )}

          {computedSummary && (
            <View style={styles.totalsBar}>
              <View style={{ flex: 1 }}>
                <Text style={styles.totalsLabel}>
                  TOTAL GP vs GP TARGET{isFiltered ? ' (filtered)' : ''}
                </Text>
                <Text style={styles.totalsVal}>
                  AED {fmt(computedSummary.total_gp)} / {fmt(computedSummary.total_gp_target)}
                </Text>
              </View>
              {computedSummary.total_achievement_pct !== null && (
                <View style={[styles.achievementChip, { backgroundColor:
                  computedSummary.total_achievement_pct >= 95 ? '#DCFCE7'
                  : computedSummary.total_achievement_pct >= 70 ? '#FEF3C7'
                  : '#FEE2E2'
                }]}>
                  <Text style={[styles.achievementChipText, { color:
                    computedSummary.total_achievement_pct >= 95 ? '#16A34A'
                    : computedSummary.total_achievement_pct >= 70 ? '#92400E'
                    : '#DC2626'
                  }]}>{computedSummary.total_achievement_pct}%</Text>
                </View>
              )}
              <View style={[styles.gpChip]}>
                <Text style={styles.gpChipLabel}>GP%</Text>
                <Text style={styles.gpChipVal}>{computedSummary.total_gp_pct}%</Text>
              </View>
            </View>
          )}

          {/* Branch Transfer Insight — cross-till GP re-attribution (v213.169) */}
          {visibleTransfers.length > 0 && (
            <View style={styles.transferBox} testID="pr-transfer-box" data-testid="pr-transfer-box">
              <TouchableOpacity
                style={styles.transferHeader}
                onPress={() => setShowTransfers(v => !v)}
                activeOpacity={0.7}
                testID="pr-transfer-toggle"
                data-testid="pr-transfer-toggle"
              >
                <Ionicons name="swap-horizontal" size={16} color="#1D4ED8" />
                <Text style={styles.transferTitle}>
                  {visibleTransfers.length} cross-branch seller{visibleTransfers.length === 1 ? '' : 's'} · AED {fmt(visibleMovedGp)} GP re-attributed
                </Text>
                <Ionicons name={showTransfers ? 'chevron-up' : 'chevron-down'} size={16} color="#1D4ED8" />
              </TouchableOpacity>
              {showTransfers && (
                <View style={styles.transferBody}>
                  <Text style={styles.transferHint}>
                    These staff rang bills at a store other than their Employee-Management branch. Their GP counts under their HOME branch (left) — this shows how much was earned at another till.
                  </Text>
                  {visibleTransfers.map((t, i) => (
                    <View key={`${t.salesperson}-${i}`} style={styles.transferRow} testID={`pr-transfer-row-${i}`} data-testid={`pr-transfer-row-${i}`}>
                      <View style={{ flex: 1.4, minWidth: 0 }}>
                        <Text style={styles.transferName} numberOfLines={1}>{t.salesperson.split(/\s+/).slice(0, 2).join(' ')}</Text>
                        <Text style={styles.transferHome} numberOfLines={1}>home · {t.home_branch}</Text>
                      </View>
                      <View style={{ flex: 1.5, minWidth: 0 }}>
                        {t.till_branches.map(tb => (
                          <Text key={tb.branch} style={styles.transferTill} numberOfLines={1}>
                            ← {tb.branch} AED {fmt(tb.gp)}
                          </Text>
                        ))}
                      </View>
                      <View style={styles.transferMovedCol}>
                        <Text style={styles.transferMovedVal}>AED {fmt(t.moved_gp)}</Text>
                        <Text style={styles.transferPct}>{t.moved_pct}% of GP</Text>
                      </View>
                    </View>
                  ))}
                </View>
              )}
            </View>
          )}

          {/* Unmatched GP targets — name-spelling mismatches (fix via Salesperson Linking) */}
          {unmatchedTargets.length > 0 && (
            <View style={styles.unmatchedBox} testID="pr-unmatched-box" data-testid="pr-unmatched-box">
              <TouchableOpacity
                style={styles.unmatchedHeader}
                onPress={() => setShowUnmatched(v => !v)}
                activeOpacity={0.7}
                testID="pr-unmatched-toggle"
                data-testid="pr-unmatched-toggle"
              >
                <Ionicons name="alert-circle-outline" size={16} color="#92400E" />
                <Text style={styles.unmatchedTitle}>
                  {unmatchedTargets.length} GP target{unmatchedTargets.length === 1 ? '' : 's'} not matched to a salesperson
                </Text>
                <Ionicons name={showUnmatched ? 'chevron-up' : 'chevron-down'} size={16} color="#92400E" />
              </TouchableOpacity>
              {showUnmatched && (
                <View style={styles.unmatchedBody}>
                  <Text style={styles.unmatchedHint}>
                    These GP targets don&apos;t match any salesperson in this month&apos;s sales — usually a name-spelling difference. Fix the spelling in the Salesperson Linking tool (Portal) so they appear here.
                  </Text>
                  {unmatchedTargets.map((u, i) => (
                    <View key={`${u.employee_name}-${i}`} style={styles.unmatchedRow} testID={`pr-unmatched-row-${i}`} data-testid={`pr-unmatched-row-${i}`}>
                      <Text style={styles.unmatchedName} numberOfLines={1}>{u.employee_name}</Text>
                      <Text style={styles.unmatchedBranch} numberOfLines={1}>{u.branch || '—'}</Text>
                      <Text style={styles.unmatchedGp}>GP {fmt(u.gp_target)}</Text>
                    </View>
                  ))}
                </View>
              )}
            </View>
          )}

          {/* Status filter pills */}
          <View style={styles.filterRow}>
            {(['all','hit','nearly','missed','no_target'] as StatusFilter[]).map(f => (
              <TouchableOpacity
                key={f}
                style={[styles.filterPill, filter === f && styles.filterPillActive]}
                onPress={() => setFilter(f)}
                data-testid={`pr-filter-${f}`}
              >
                <Text style={[styles.filterText, filter === f && styles.filterTextActive]}>
                  {f === 'all' ? 'All' : STATUS_LABELS[f]}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {/* Branch filter chips + Export */}
          {branches.length > 1 && (
            <View style={styles.branchBar}>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.branchChipsRow}>
                <TouchableOpacity
                  onPress={() => setBranchFilter('all')}
                  style={[styles.branchChip, branchFilter === 'all' && styles.branchChipActive]}
                  data-testid="pr-branch-all"
                >
                  <Text style={[styles.branchChipText, branchFilter === 'all' && styles.branchChipTextActive]}>
                    All branches · {rows.length}
                  </Text>
                </TouchableOpacity>
                {branches.map(b => {
                  const c = rows.filter(r => (r.branch || '').toUpperCase() === b).length;
                  const active = branchFilter === b;
                  return (
                    <TouchableOpacity
                      key={b}
                      onPress={() => setBranchFilter(b)}
                      style={[styles.branchChip, active && styles.branchChipActive]}
                      data-testid={`pr-branch-${b}`}
                    >
                      <Text style={[styles.branchChipText, active && styles.branchChipTextActive]}>
                        {b} · {c}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            </View>
          )}

          {/* Result meta + CSV export */}
          <View style={styles.resultMeta}>
            <Text style={styles.resultMetaText}>
              {filtered.length} salesperson{filtered.length === 1 ? '' : 's'}
              {filter !== 'all' && ` · ${STATUS_LABELS[filter]}`}
              {branchFilter !== 'all' && ` · ${branchFilter}`}
            </Text>
            {Platform.OS === 'web' && filtered.length > 0 && (
              <TouchableOpacity onPress={exportCsv} style={styles.exportBtn} data-testid="pr-export-csv">
                <Ionicons name="download-outline" size={14} color="#fff" />
                <Text style={styles.exportBtnText}>Export CSV</Text>
              </TouchableOpacity>
            )}
          </View>

          {/* Rows */}
          {filtered.length === 0 ? (
            <View style={styles.emptyBox}>
              <Ionicons name="bar-chart-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyText}>No salespeople match this filter for {MONTHS_FULL[month-1]} {year}.</Text>
            </View>
          ) : (
            filtered.map(r => {
              const isOpen = openSp === r.salesperson;
              const ach = r.achievement_pct;
              const tone = ach === null ? '#6B7280' : ach >= 95 ? '#16A34A' : ach >= 70 ? '#F59E0B' : '#DC2626';
              const gpBad = r.gp_pct < 3;
              return (
                <View key={r.salesperson} style={styles.row} data-testid={`pr-row-${r.salesperson}`}>
                  <TouchableOpacity onPress={() => setOpenSp(isOpen ? null : r.salesperson)} activeOpacity={0.7}>
                    <View style={styles.rowMain}>
                      <View style={[styles.statusDot, { backgroundColor: STATUS_COLORS[r.status] }]} />
                      <View style={{ flex: 1.6, minWidth: 0 }}>
                        <Text style={styles.rowName} numberOfLines={1}>{(r.salesperson || '').split(/\s+/).slice(0, 2).join(' ')}</Text>
                        <View style={styles.branchLine}>
                          <Text style={styles.rowBranch} numberOfLines={1}>{r.branch}</Text>
                          {!!transferBySp[r.salesperson] && (
                            <View style={styles.mismatchBadge} testID={`pr-transfer-badge-${r.salesperson}`} data-testid={`pr-transfer-badge-${r.salesperson}`}>
                              <Ionicons name="swap-horizontal" size={9} color="#1D4ED8" />
                              <Text style={styles.mismatchText} numberOfLines={1}>← {transferBySp[r.salesperson].till_branches[0]?.branch}</Text>
                            </View>
                          )}
                        </View>
                      </View>
                      <View style={styles.numCol}>
                        <Text style={styles.numActual}>GP {fmt(r.gp)}</Text>
                        <Text style={styles.numTarget}>/ {fmt(r.gp_target)}</Text>
                      </View>
                      <View style={styles.achCol}>
                        {ach !== null ? (
                          <Text style={[styles.achPct, { color: tone }]}>{ach}%</Text>
                        ) : (
                          <Text style={[styles.achPct, { color: '#6B7280', fontSize: 11 }]}>no target</Text>
                        )}
                        <Text style={[styles.gpInline, { color: gpBad ? '#DC2626' : '#16A34A' }]}>
                          GP% {r.gp_pct}%
                        </Text>
                      </View>
                      <Ionicons
                        name={isOpen ? 'chevron-up' : 'chevron-down'}
                        size={14}
                        color={Colors.textSecondary}
                      />
                    </View>
                    {ach !== null && (
                      <View style={styles.progBg}>
                        <View style={[styles.progFill, { width: `${Math.min(ach, 100)}%`, backgroundColor: tone }]} />
                      </View>
                    )}
                  </TouchableOpacity>

                  {isOpen && (
                    <View style={styles.detail}>
                      <View style={styles.detailMeta}>
                        <Text style={styles.detailMetaItem}>📑 {r.bill_count} bills</Text>
                        <Text style={styles.detailMetaItem}>💵 Sales: AED {fmt(r.sales)}</Text>
                        <Text style={styles.detailMetaItem}>🎯 GP Gap: <Text style={{ color: r.gap >= 0 ? '#16A34A' : '#DC2626', fontWeight: '700' }}>AED {fmt(Math.abs(r.gap))}{r.gap >= 0 ? ' over' : ' short'}</Text></Text>
                      </View>
                      <Text style={styles.detailHead}>By Category</Text>
                      {r.categories.map(c => (
                        <View key={c.category} style={styles.catRow}>
                          <Text style={styles.catName}>{c.category.toUpperCase()}</Text>
                          <Text style={styles.catSales}>AED {fmt(c.sales)}</Text>
                          <Text style={[styles.catGp, { color: c.gp_pct < 0 ? '#DC2626' : c.gp_pct < 3 ? '#F59E0B' : '#16A34A' }]}>
                            GP {c.gp_pct}%
                          </Text>
                        </View>
                      ))}
                    </View>
                  )}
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
    flexDirection: 'row', alignItems: 'center', gap: 12,
    paddingHorizontal: 14, paddingVertical: 12,
    backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },

  pillRow: { gap: 6, paddingRight: 10, marginBottom: 6 },
  pill: { paddingHorizontal: 12, paddingVertical: 5, borderRadius: 14, backgroundColor: '#F3F4F6' },
  pillActive: { backgroundColor: Colors.primary },
  pillText: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary },
  pillTextActive: { color: '#fff' },

  kpiStrip: { flexDirection: 'row', gap: 6, marginVertical: 8 },
  kpi: { flex: 1, backgroundColor: Colors.cardBackground, borderRadius: 8, padding: 8, borderLeftWidth: 3, borderWidth: 1, borderColor: Colors.border },
  kpiLabel: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary, letterSpacing: 0.5 },
  kpiVal: { fontSize: 20, fontWeight: '800', marginTop: 2 },

  totalsBar: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    backgroundColor: '#FDF2F4', borderRadius: 8, padding: 10, marginBottom: 10,
    borderWidth: 1, borderColor: '#F0D4DB',
  },
  totalsLabel: { fontSize: 9, fontWeight: '700', color: '#8B1A3A', letterSpacing: 0.5 },
  totalsVal: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary, marginTop: 2 },
  achievementChip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 12 },
  achievementChipText: { fontSize: 13, fontWeight: '800' },
  gpChip: { backgroundColor: '#fff', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 8, alignItems: 'center', borderWidth: 1, borderColor: '#F0D4DB' },
  gpChipLabel: { fontSize: 8, fontWeight: '700', color: Colors.textSecondary },
  gpChipVal: { fontSize: 11, fontWeight: '800', color: Colors.textPrimary },

  unmatchedBox: { backgroundColor: '#FFFBEB', borderRadius: 8, borderWidth: 1, borderColor: '#FDE68A', marginBottom: 10, overflow: 'hidden' },
  unmatchedHeader: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 8 },
  unmatchedTitle: { flex: 1, fontSize: 12, fontWeight: '700', color: '#92400E' },
  unmatchedBody: { paddingHorizontal: 10, paddingBottom: 8, gap: 4 },
  unmatchedHint: { fontSize: 11, color: '#92400E', marginBottom: 4, lineHeight: 15 },
  unmatchedRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4, borderTopWidth: 1, borderTopColor: '#FDE68A' },
  unmatchedName: { flex: 1.6, fontSize: 12, fontWeight: '600', color: Colors.textPrimary },
  unmatchedBranch: { flex: 1, fontSize: 10, color: Colors.textSecondary },
  unmatchedGp: { fontSize: 11, fontWeight: '700', color: '#92400E' },


  filterRow: { flexDirection: 'row', gap: 6, flexWrap: 'wrap', marginBottom: 8 },
  filterPill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  filterPillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterText: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary },
  filterTextActive: { color: '#fff' },

  branchBar: { marginBottom: 6 },
  branchChipsRow: { gap: 6, paddingRight: 10 },
  branchChip: {
    paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12,
    backgroundColor: '#FDF2F4', borderWidth: 1, borderColor: '#F0D4DB',
  },
  branchChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  branchChipText: { fontSize: 10, fontWeight: '700', color: '#8B1A3A', letterSpacing: 0.3 },
  branchChipTextActive: { color: '#fff' },

  resultMeta: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    marginBottom: 8, paddingHorizontal: 2,
  },
  resultMetaText: { fontSize: 11, fontWeight: '600', color: Colors.textSecondary },
  exportBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: Colors.primary, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 6,
  },
  exportBtnText: { color: '#fff', fontSize: 11, fontWeight: '700' },

  emptyBox: { alignItems: 'center', padding: 30, gap: 8 },
  emptyText: { fontSize: 12, color: Colors.textSecondary, textAlign: 'center' },

  row: { backgroundColor: Colors.cardBackground, borderRadius: 8, padding: 10, marginBottom: 6, borderWidth: 1, borderColor: Colors.border },
  rowMain: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  statusDot: { width: 8, height: 8, borderRadius: 4 },
  rowName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  rowBranch: { fontSize: 10, color: Colors.textSecondary, textTransform: 'uppercase' },
  branchLine: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 4 },
  mismatchBadge: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: '#DBEAFE', borderRadius: 4, paddingHorizontal: 4, paddingVertical: 1 },
  mismatchText: { fontSize: 9, fontWeight: '700', color: '#1D4ED8', textTransform: 'uppercase' },

  transferBox: { backgroundColor: '#EFF6FF', borderRadius: 8, borderWidth: 1, borderColor: '#BFDBFE', marginBottom: 10, overflow: 'hidden' },
  transferHeader: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 8 },
  transferTitle: { flex: 1, fontSize: 12, fontWeight: '700', color: '#1D4ED8' },
  transferBody: { paddingHorizontal: 10, paddingBottom: 8, gap: 4 },
  transferHint: { fontSize: 11, color: '#1E40AF', marginBottom: 4, lineHeight: 15 },
  transferRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 5, borderTopWidth: 1, borderTopColor: '#BFDBFE' },
  transferName: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  transferHome: { fontSize: 9, fontWeight: '600', color: Colors.textSecondary, textTransform: 'uppercase', marginTop: 1 },
  transferTill: { fontSize: 10, fontWeight: '600', color: '#1D4ED8' },
  transferMovedCol: { width: 92, alignItems: 'flex-end' },
  transferMovedVal: { fontSize: 12, fontWeight: '800', color: '#1D4ED8' },
  transferPct: { fontSize: 9, fontWeight: '600', color: Colors.textSecondary, marginTop: 1 },
  numCol: { flex: 1, alignItems: 'flex-end' },
  numActual: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary },
  numTarget: { fontSize: 9, color: Colors.textSecondary },
  achCol: { width: 60, alignItems: 'flex-end' },
  achPct: { fontSize: 14, fontWeight: '800' },
  gpInline: { fontSize: 9, fontWeight: '700', marginTop: 1 },
  progBg: { height: 4, backgroundColor: '#F3F4F6', borderRadius: 2, marginTop: 6, overflow: 'hidden' },
  progFill: { height: 4 },

  detail: { marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  detailMeta: { flexDirection: 'row', gap: 12, flexWrap: 'wrap', marginBottom: 6 },
  detailMetaItem: { fontSize: 11, color: Colors.textSecondary },
  detailHead: { fontSize: 9, fontWeight: '700', color: Colors.primary, letterSpacing: 1, marginBottom: 4, textTransform: 'uppercase' },
  catRow: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 3 },
  catName: { width: 70, fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  catSales: { flex: 1, fontSize: 11, color: Colors.textSecondary, textAlign: 'right' },
  catGp: { width: 70, fontSize: 11, fontWeight: '700', textAlign: 'right' },
});
