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
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { DhText } from '../../components/Dirham';
import { DownloadOnly } from '../../components/DownloadOnly';

interface CatRow { category: string; sales: number; net?: number; gross?: number; gp: number; gp_pct: number; bills?: number; pieces?: number; gross_wt?: number; }
interface ReviewRow {
  salesperson: string;
  branch: string;
  hr_branch?: string;
  branch_mismatch?: boolean;
  is_primary?: boolean;
  per_branch?: PerBranch[];
  sales: number;
  net_sales?: number;
  pieces?: number;
  gp_target: number;
  gap: number;
  achievement_pct: number | null;
  gp: number;
  gp_pct: number;
  promo_adjustment?: number;
  true_gp?: number;
  bill_count: number;
  return_count?: number;
  sale_bill_count?: number;
  full_return_count?: number;
  prev_month?: { year: number; month: number };
  prev_bill_count?: number | null;
  prev_return_count?: number | null;
  prev_gp_pct?: number | null;
  prev_gp?: number | null;
  history?: { year: number; month: number; bills: number; gp_pct: number }[];
  status: 'hit' | 'nearly' | 'missed' | 'no_target';
  categories: CatRow[];
  incentive?: {
    gross_incentive: number;
    total_incentive: number;        // 75% take-home
    store_pool_contribution: number; // 20%
    ho_pool_contribution: number;    // 5%
    store_pool_pct?: number;
    ho_pool_pct?: number;
    min_eligibility_pct?: number;
    eligible: boolean;
    components?: {
      gold: number; gold_gp_part: number; gold_weight_part: number;
      diamond: number; precious: number; uncut: number;
      bills: number; pieces: number;
    };
  };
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
interface PerBranch { branch: string; gp: number; sales: number; bills: number; }

const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const MONTHS_FULL = ['January','February','March','April','May','June','July','August','September','October','November','December'];

const STATUS_COLORS: Record<string, string> = {
  hit: '#16A34A', nearly: '#F59E0B', missed: '#DC2626', no_target: '#6B7280',
};
const STATUS_LABELS: Record<string, string> = {
  hit: '✓ Hit', nearly: 'Nearly', missed: 'Missed', no_target: 'No target',
};

type StatusFilter = 'all' | 'hit' | 'nearly' | 'missed' | 'no_target';

// Small month-over-month trend chip: ▲ up (green) / ▼ down (red) / – flat (grey).
// `higherIsBetter=false` flips the colour meaning (used for returns).
// Tiny 3-bar sparkline (net bills / GP%). Bars normalised to the window max;
// the newest month is solid, earlier months are faded. Negative values (a
// loss-making GP%) render as a small red stub so the shape still reads.
const MiniBars = ({ values, color }: { values: number[]; color: string }) => {
  const max = Math.max(...values.map(v => Math.abs(v)), 1);
  return (
    <View style={styles.sparkBars}>
      {values.map((v, i) => {
        const h = Math.max(3, Math.round((Math.abs(v) / max) * 24));
        const isLast = i === values.length - 1;
        const neg = v < 0;
        return (
          <View
            key={i}
            style={[styles.sparkBar, {
              height: h,
              backgroundColor: neg ? '#DC2626' : color,
              opacity: isLast ? 1 : 0.4,
            }]}
          />
        );
      })}
    </View>
  );
};

// Bigger bar chart for the 6-month history modal (tap a sparkline).
const HistoryChart = ({ data, field, color, suffix = '' }:
  { data: { year: number; month: number; bills: number; gp_pct: number }[]; field: 'bills' | 'gp_pct'; color: string; suffix?: string }) => {
  const vals = data.map(d => d[field]);
  const max = Math.max(...vals.map(v => Math.abs(v)), 1);
  return (
    <View style={styles.histChart}>
      {data.map((d, i) => {
        const v = d[field];
        const h = Math.max(4, Math.round((Math.abs(v) / max) * 92));
        const isLast = i === data.length - 1;
        return (
          <View key={i} style={styles.histCol}>
            <Text style={styles.histVal}>{v}{suffix}</Text>
            <View style={[styles.histBar, { height: h, backgroundColor: v < 0 ? '#DC2626' : color, opacity: isLast ? 1 : 0.5 }]} />
            <Text style={[styles.histMonth, isLast && { color: '#0F172A', fontWeight: '800' }]}>{MONTHS[(d.month - 1 + 12) % 12]}</Text>
          </View>
        );
      })}
    </View>
  );
};

const TrendDelta = ({ cur, prev, decimals = 0, suffix = '', higherIsBetter = true }:
  { cur: number; prev: number | null | undefined; decimals?: number; suffix?: string; higherIsBetter?: boolean }) => {
  if (prev === null || prev === undefined) {
    return <Text style={styles.trendNew}>new</Text>;
  }
  const d = cur - prev;
  const flat = Math.abs(d) < (decimals ? Math.pow(10, -decimals) / 2 : 0.5);
  const up = d > 0;
  const good = flat ? null : (higherIsBetter ? up : !up);
  const color = good === null ? '#9CA3AF' : good ? '#16A34A' : '#DC2626';
  const sym = flat ? '–' : up ? '▲' : '▼';
  const val = flat ? '' : ` ${Math.abs(d).toFixed(decimals)}${suffix}`;
  return <Text style={[styles.trendDelta, { color }]}>{sym}{val}</Text>;
};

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
  const [storeCards, setStoreCards] = useState<Record<string, { gp: number; sales: number; bills: number }>>({});
  const [whyKey, setWhyKey] = useState<string | null>(null);
  const [promoByBranch, setPromoByBranch] = useState<{ branch: string; promo: number; count: number }[]>([]);
  // pt.380 — scheme actual / target per salesperson (UPPER name key) from /scheme-targets/month
  const [schemeRows, setSchemeRows] = useState<Record<string, any>>({});
  const [schemeTotals, setSchemeTotals] = useState<any>(null);
  // pt.486 — the latest scheme upload; `filtered_export` = Overdue-only POS list, so actuals / joined are incomplete
  const [schemeUpload, setSchemeUpload] = useState<any>(null);
  const [returnsModal, setReturnsModal] = useState<{ sp: string; branch: string } | null>(null);
  const [returnsData, setReturnsData] = useState<any>(null);
  const [returnsLoading, setReturnsLoading] = useState(false);
  const [historyModal, setHistoryModal] = useState<{ sp: string } | null>(null);
  const [historyData, setHistoryData] = useState<any>(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  const dmy = (d?: string) => {
    if (!d) return '';
    const [y, m, dd] = d.slice(0, 10).split('-');
    return dd && m && y ? `${dd}/${m}/${y}` : d;
  };

  const openReturns = async (r: ReviewRow) => {
    setReturnsModal({ sp: r.salesperson, branch: r.branch }); setReturnsData(null); setReturnsLoading(true);
    try {
      const eid = user?.employee_id || '';
      const res = await api.get(`/sales-dashboard/targets/returns?year=${year}&month=${month}&salesperson=${encodeURIComponent(r.salesperson)}&employee_id=${eid}`);
      setReturnsData(res.data);
    } catch (e) { setReturnsData({ error: true }); }
    finally { setReturnsLoading(false); }
  };

  const openHistory = async (r: ReviewRow) => {
    setHistoryModal({ sp: r.salesperson }); setHistoryData(null); setHistoryLoading(true);
    try {
      const eid = user?.employee_id || '';
      const res = await api.get(`/sales-dashboard/targets/salesperson-history?year=${year}&month=${month}&salesperson=${encodeURIComponent(r.salesperson)}&months=6&employee_id=${eid}`);
      setHistoryData(res.data);
    } catch (e) { setHistoryData({ error: true }); }
    finally { setHistoryLoading(false); }
  };

  const [promoDrill, setPromoDrill] = useState<{ branch: string } | null>(null);
  const [promoDrillData, setPromoDrillData] = useState<any>(null);
  const [promoDrillLoading, setPromoDrillLoading] = useState(false);
  const openPromoDrill = async (branch: string) => {
    setPromoDrill({ branch }); setPromoDrillData(null); setPromoDrillLoading(true);
    try {
      const eid = user?.employee_id || '';
      const res = await api.get(`/sales-dashboard/targets/promo-pieces?year=${year}&month=${month}&branch=${encodeURIComponent(branch)}&employee_id=${eid}`);
      setPromoDrillData(res.data);
    } catch (e) { setPromoDrillData({ error: true }); }
    finally { setPromoDrillLoading(false); }
  };

  const exportHistoryCsv = () => {
    if (!historyData?.history?.length || !historyModal) return;
    const headers = ['Month', 'Net Bills', 'Returns', 'GP % (net)'];
    const rowsCsv = historyData.history.map((h: any) =>
      [`${MONTHS[(h.month - 1 + 12) % 12]}-${h.year}`, h.bills, h.returns ?? '', h.gp_pct].join(','));
    const csv = [headers.join(','), ...rowsCsv].join('\n');
    const filename = `trend_${historyModal.sp.replace(/\s+/g, '-')}_${historyData.months}mo.csv`;
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url; link.setAttribute('download', filename);
      document.body.appendChild(link); link.click(); document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    }
  };

  const exportPromoCsv = () => {
    const pieces = promoDrillData?.pieces || [];
    if (!pieces.length || !promoDrill) return;
    const q = (v: any) => `"${String(v == null ? '' : v).replace(/"/g, '""')}"`;
    const headers = ['Barcode', 'Product', 'Article Type', 'Salesperson', 'Date',
      'Making Disc %', 'Source', 'Net Amount', 'Making Cost', 'Stone Cost', 'Pieces', 'Promo Added Back (AED)'];
    const rowsCsv = pieces.map((pc: any) => [
      q(pc.barcode), q(pc.product || pc.article_type), q(pc.article_type), q(pc.sales_person),
      q(pc.date), pc.making_discount_pct ?? '', pc.source === 'auto' ? 'auto' : 'manual',
      pc.net_amount ?? '', pc.making_cost ?? '', pc.stone_cost ?? '', pc.pcs ?? '', pc.promo ?? 0,
    ].join(','));
    const csv = [headers.join(','), ...rowsCsv].join('\n');
    const filename = `promo_pieces_${promoDrill.branch.replace(/\s+/g, '-')}_${year}-${String(month).padStart(2, '0')}.csv`;
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url; link.setAttribute('download', filename);
      document.body.appendChild(link); link.click(); document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    }
  };

  const load = useCallback(async () => {
    try {
      const eid = user?.employee_id || '';
      const [res, schemeRes] = await Promise.all([
        api.get(`/sales-dashboard/targets/performance-review?year=${year}&month=${month}&employee_id=${eid}`),
        api.get(`/scheme-targets/month?year=${year}&month=${month}&employee_id=${eid}`).catch(() => ({ data: { rows: [] } })),
      ]);
      setRows(res.data?.rows || []);
      setSummary(res.data?.summary || null);
      setStoreCards(res.data?.store_cards || {});
      setUnmatchedTargets(res.data?.unmatched_targets || []);
      setPromoByBranch(res.data?.promo_by_branch || []);
      const sm: Record<string, any> = {};
      (schemeRes.data?.rows || []).forEach((r: any) => { sm[(r.name || '').toUpperCase()] = r; });
      setSchemeRows(sm);
      setSchemeTotals(schemeRes.data?.totals || null);
      setSchemeUpload(schemeRes.data?.last_upload || null);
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
  const wt = (n: number) =>
    new Intl.NumberFormat('en-AE', { minimumFractionDigits: 3, maximumFractionDigits: 3 }).format(n || 0);

  const branches = Array.from(new Set(rows.map(r => (r.branch || '').toUpperCase()))).filter(Boolean).sort();
  const filtered = rows.filter(r =>
    (filter === 'all' || r.status === filter) &&
    (branchFilter === 'all' || (r.branch || '').toUpperCase() === branchFilter)
  );

  // (v213.176) Branch Transfer Insight removed — sale-location attribution now
  // lists each cross-branch seller under every branch they sold at (per_branch).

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
    // v213.177 — when ONLY a store is selected (no status filter), the headline GP /
    // Sales show that store's SHOWROOM total (sale location, matches Sales Turnover),
    // NOT the sum of the team's personal totals (which include GP a recently-
    // transferred seller earned at their previous store before moving in).
    const sc = (filter === 'all' && branchFilter !== 'all') ? storeCards[branchFilter] : null;
    const show_gp = sc ? sc.gp : Math.round(total_gp * 100) / 100;
    const show_sales = sc ? sc.sales : Math.round(total_sales * 100) / 100;
    return {
      ...summary,
      salesperson_count: filtered.length,
      hit_count: filtered.filter(r => r.status === 'hit').length,
      nearly_count: filtered.filter(r => r.status === 'nearly').length,
      missed_count: filtered.filter(r => r.status === 'missed').length,
      no_target_count: filtered.filter(r => r.status === 'no_target').length,
      total_sales: show_sales,
      total_gp: show_gp,
      total_gp_target: Math.round(total_gp_target * 100) / 100,
      total_achievement_pct: total_gp_target > 0 ? Math.round((show_gp / total_gp_target) * 1000) / 10 : null,
      total_gp_pct: show_sales > 0 ? Math.round((show_gp / show_sales) * 10000) / 100 : 0,
      showroom: !!sc,
    };
  }, [isFiltered, summary, filtered, storeCards, filter, branchFilter]);

  // Incentive roll-up for the CURRENTLY filtered rows (respects branch/status
  // chips), so the headline matches the visible list.
  const incTotals = React.useMemo(() => {
    return filtered.reduce((a, r) => {
      const i = r.incentive || ({} as NonNullable<ReviewRow['incentive']>);
      a.take += i.total_incentive || 0;
      a.store += i.store_pool_contribution || 0;
      a.ho += i.ho_pool_contribution || 0;
      a.gross += i.gross_incentive || 0;
      a.promo += r.promo_adjustment || 0;
      return a;
    }, { take: 0, store: 0, ho: 0, gross: 0, promo: 0 });
  }, [filtered]);

  // Feature: High-Returns sort — bring salespeople with the most sales returns
  // to the top so directors jump straight to them. Pure reorder (totals unchanged).
  const [returnsFirst, setReturnsFirst] = useState(false);
  const displayed = React.useMemo(() => {
    if (!returnsFirst) return filtered;
    return [...filtered].sort((a, b) => (b.return_count || 0) - (a.return_count || 0));
  }, [filtered, returnsFirst]);

  const exportCsv = () => {
    if (filtered.length === 0) return;
    const headers = ['Salesperson', 'Branch', 'Status', 'GP Actual (AED)', 'Promo Added Back (AED)', 'True GP (AED)', 'GP Target (AED)', 'GP Gap (AED)', 'Achievement %', 'GP % (net)', 'Sale Bills', 'Full Returns', 'Net Bills', 'Returns', 'Pieces', 'Sales incl VAT (AED)', 'Net Sales (AED)', 'Incentive Take-home 75% (AED)',
      ...(isGlobalView ? ['Store Pool 20% (AED)', 'HO Pool 5% (AED)', 'Gross Incentive (AED)'] : [])];
    const rowsCsv = filtered.map(r => {
      const base = [
        `"${r.salesperson.replace(/"/g, '""')}"`,
        `"${r.branch || ''}"`,
        r.status,
        r.gp.toFixed(2),
        (r.promo_adjustment ?? 0).toFixed(2),
        (r.true_gp ?? r.gp).toFixed(2),
        r.gp_target.toFixed(2),
        r.gap.toFixed(2),
        r.achievement_pct === null ? '' : r.achievement_pct.toFixed(1),
        r.gp_pct.toFixed(2),
        r.sale_bill_count ?? r.bill_count,
        r.full_return_count ?? 0,
        r.bill_count,
        r.return_count ?? 0,
        r.pieces ?? 0,
        r.sales.toFixed(2),
        (r.net_sales ?? r.sales).toFixed(2),
        (r.incentive?.total_incentive ?? 0).toFixed(2),
      ];
      if (isGlobalView) {
        base.push(
          (r.incentive?.store_pool_contribution ?? 0).toFixed(2),
          (r.incentive?.ho_pool_contribution ?? 0).toFixed(2),
          (r.incentive?.gross_incentive ?? 0).toFixed(2),
        );
      }
      return base.join(',');
    });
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

  // pt.488 — a multi-store director opens on their MAIN store; "All my stores" and every other store stay one tap away
  const didDefaultBranch = React.useRef(false);
  useEffect(() => {
    if (didDefaultBranch.current || isGlobalView || rows.length === 0) return;
    didDefaultBranch.current = true;
    const key = (s: string) => String(s || '').toUpperCase().replace(/[^A-Z]/g, '').replace(/^AL/, '');
    const own = branches.find(b => key(b) === key(user?.branch_id || ''));
    if (branches.length > 1 && own) setBranchFilter(own);
  }, [rows, isGlobalView]);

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
              <TouchableOpacity key={y} style={[styles.pill, year === y && styles.pillActive]} onPress={() => setYear(y)} testID={`pr-year-${y}`} data-testid={`pr-year-${y}`}>
                <Text style={[styles.pillText, year === y && styles.pillTextActive]}>{y}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.pillRow}>
            {MONTHS.map((m, i) => (
              <TouchableOpacity key={m} style={[styles.pill, month === i+1 && styles.pillActive]} onPress={() => setMonth(i+1)} testID={`pr-month-${i+1}`} data-testid={`pr-month-${i+1}`}>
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
                <DhText style={styles.totalsVal} testID="pr-total-gp" text={`AED ${fmt(computedSummary.total_gp)} / ${fmt(computedSummary.total_gp_target)}`} />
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

          {/* pt.380 — Scheme totals (AED of new monthly instalment value vs scheme targets) for the visible rows */}
          {schemeUpload?.filtered_export && (
            <View style={styles.schemeWarn} testID="pr-scheme-upload-warning" data-testid="pr-scheme-upload-warning">
              <Ionicons name="alert-circle" size={14} color="#B45309" />
              <Text style={styles.schemeWarnText}>
                Scheme figures are incomplete: the last Installment Report ({schemeUpload.filename || 'POS export'}
                {schemeUpload.uploaded_at ? `, ${new Date(schemeUpload.uploaded_at).toLocaleDateString('en-GB')}` : ''}) lists only overdue customers — new and active schemes are not in it. Upload the full Installment Report (all statuses) to refresh these numbers.
              </Text>
            </View>
          )}
          {schemeTotals && (() => {
            const vis = filtered.map(r => schemeRows[(r.salesperson || '').toUpperCase()]).filter(Boolean);
            const act = vis.reduce((s, x) => s + (x.actual || 0), 0);
            const tgt = vis.reduce((s, x) => s + (x.target || 0), 0);
            const actWithTgt = vis.reduce((s, x) => s + ((x.target || 0) > 0 ? (x.actual || 0) : 0), 0);
            const cnt = vis.reduce((s, x) => s + (x.count || 0), 0);
            const pend = vis.reduce((s, x) => s + (x.pending_count || 0), 0);
            const pct = tgt > 0 ? Math.round((actWithTgt / tgt) * 1000) / 10 : null;
            if (!act && !tgt) return null;
            return (
              <View style={styles.schemeBar} testID="pr-scheme-totals" data-testid="pr-scheme-totals">
                <View style={{ flex: 1 }}>
                  <Text style={styles.schemeBarLabel}>SCHEMES vs SCHEME TARGET{isFiltered ? ' (filtered)' : ''}</Text>
                  <Text style={styles.schemeBarVal}><DhText style={styles.schemeBarVal} text={`AED ${fmt(act)}${tgt > 0 ? ` / ${fmt(tgt)}` : ''} `} /><Text style={styles.schemeBarSub}>· {cnt} joined{pend ? ` · ${pend} pending` : ''}</Text></Text>
                </View>
                {pct !== null && (
                  <View style={[styles.achievementChip, { backgroundColor: pct >= 95 ? '#DCFCE7' : pct >= 70 ? '#FEF3C7' : '#FEE2E2' }]}>
                    <Text style={[styles.achievementChipText, { color: pct >= 95 ? '#16A34A' : pct >= 70 ? '#92400E' : '#DC2626' }]}>{pct}%</Text>
                  </View>
                )}
              </View>
            );
          })()}

          {/* Incentive totals — directors see only Take-home (75%); global
              roles (HR/COO/MD/Chairman/SuperAdmin) also see the 20/5 pools. */}
          {computedSummary && (
            <View style={styles.incCard} testID="pr-incentive-totals" data-testid="pr-incentive-totals">
              <Text style={styles.incCardLabel}>
                TOTAL INCENTIVE{isFiltered ? ' (filtered)' : ''}{branchFilter !== 'all' ? ` · ${branchFilter}` : ''}
              </Text>
              <View style={styles.incRow}>
                <View style={[styles.incPill, { borderLeftColor: '#16A34A' }]}>
                  <Text style={styles.incPillLabel}>Take-home (75%)</Text>
                  <DhText style={[styles.incPillVal, { color: '#16A34A' }]} testID="pr-inc-total-takehome" text={`AED ${fmt(incTotals.take)}`} />
                </View>
                {isGlobalView && (
                  <>
                    <View style={[styles.incPill, { borderLeftColor: '#2563EB' }]}>
                      <Text style={styles.incPillLabel}>Store Pool (20%)</Text>
                      <DhText style={styles.incPillVal} testID="pr-inc-total-store" text={`AED ${fmt(incTotals.store)}`} />
                    </View>
                    <View style={[styles.incPill, { borderLeftColor: '#9333EA' }]}>
                      <Text style={styles.incPillLabel}>HO Pool (5%)</Text>
                      <DhText style={styles.incPillVal} testID="pr-inc-total-ho" text={`AED ${fmt(incTotals.ho)}`} />
                    </View>
                    <View style={[styles.incPill, { borderLeftColor: '#6B7280' }]}>
                      <Text style={styles.incPillLabel}>Gross (100%)</Text>
                      <DhText style={styles.incPillVal} testID="pr-inc-total-gross" text={`AED ${fmt(incTotals.gross)}`} />
                    </View>
                  </>
                )}
                {incTotals.promo > 0 && (
                  <View style={[styles.incPill, { borderLeftColor: '#D97706', backgroundColor: '#FFFBEB' }]} testID="pr-promo-rollup" data-testid="pr-promo-rollup">
                    <Text style={styles.incPillLabel}>Promo added back</Text>
                    <DhText style={[styles.incPillVal, { color: '#B45309' }]} testID="pr-promo-rollup-val" text={`AED ${incTotals.promo.toFixed(2)}`} />
                  </View>
                )}
              </View>
            </View>
          )}

          {/* (v213.176) Branch Transfer Insight removed — sale-location split now
              lists each seller under every branch they sold at (see per-row chip). */}

          {/* Promo Cost by Store — leadership rollup of incentive give-away per store */}
          {promoByBranch.length > 0 && (isGlobalView || promoByBranch.length > 1) && (
            <View style={styles.promoRollupCard} testID="pr-promo-by-store" data-testid="pr-promo-by-store">
              <Text style={styles.promoRollupHead}>💸 Promo added back by store — biggest give-away first</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.promoRollupRow}>
                {promoByBranch.map((p, i) => (
                  <TouchableOpacity
                    key={p.branch}
                    style={[styles.promoStoreCard, i === 0 && styles.promoStoreCardTop]}
                    onPress={() => openPromoDrill(p.branch)}
                    activeOpacity={0.7}
                    testID={`pr-promo-store-${p.branch}`}
                    data-testid={`pr-promo-store-${p.branch}`}
                  >
                    <Text style={styles.promoStoreName} numberOfLines={1}>{p.branch}</Text>
                    <DhText style={[styles.promoStoreVal, i === 0 && { color: '#B45309' }]} text={`AED ${fmt(p.promo)}`} />
                    <Text style={styles.promoStoreMeta}>{p.count} piece{p.count === 1 ? '' : 's'} · tap ›</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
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
                testID={`pr-filter-${f}`}
                data-testid={`pr-filter-${f}`}
              >
                <Text style={[styles.filterText, filter === f && styles.filterTextActive]}>
                  {f === 'all' ? 'All' : STATUS_LABELS[f]}
                </Text>
              </TouchableOpacity>
            ))}
            <TouchableOpacity
              style={[styles.filterPill, returnsFirst && styles.returnsPillActive]}
              onPress={() => setReturnsFirst(v => !v)}
              testID="pr-sort-returns"
              data-testid="pr-sort-returns"
            >
              <Ionicons name="arrow-undo" size={11} color={returnsFirst ? '#fff' : '#B91C1C'} />
              <Text style={[styles.filterText, { marginLeft: 4, color: returnsFirst ? '#fff' : '#B91C1C' }]}>
                Most returns
              </Text>
            </TouchableOpacity>
          </View>

          {/* Branch filter chips + Export */}
          {branches.length > 1 && (
            <View style={styles.branchBar}>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.branchChipsRow}>
                <TouchableOpacity
                  onPress={() => setBranchFilter('all')}
                  style={[styles.branchChip, branchFilter === 'all' && styles.branchChipActive]}
                  testID="pr-branch-all"
                  data-testid="pr-branch-all"
                >
                  <Text style={[styles.branchChipText, branchFilter === 'all' && styles.branchChipTextActive]}>
                    {isGlobalView ? 'All branches' : 'All my stores'} · {rows.length}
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
                      testID={`pr-branch-${b}`}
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
              {branchFilter !== 'all' && ` · ${branchFilter} (showroom GP = sale location)`}
            </Text>
            {Platform.OS === 'web' && filtered.length > 0 && (
              <DownloadOnly><TouchableOpacity onPress={exportCsv} style={styles.exportBtn} testID="pr-export-csv" data-testid="pr-export-csv">
                <Ionicons name="download-outline" size={14} color="#fff" />
                <Text style={styles.exportBtnText}>Export CSV</Text>
              </TouchableOpacity></DownloadOnly>
            )}
          </View>

          {/* Rows */}
          {displayed.length === 0 ? (
            <View style={styles.emptyBox}>
              <Ionicons name="bar-chart-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyText}>No salespeople match this filter for {MONTHS_FULL[month-1]} {year}.</Text>
            </View>
          ) : (
            displayed.map(r => {
              const rowKey = `${r.salesperson}|${r.branch}`;
              const isOpen = openSp === rowKey || openSp === r.salesperson;
              const ach = r.achievement_pct;
              const tone = ach === null ? '#6B7280' : ach >= 95 ? '#16A34A' : ach >= 70 ? '#F59E0B' : '#DC2626';
              const gpBad = r.gp_pct < 3;
              const retJump = (r.return_count || 0) - (r.prev_return_count || 0);
              const returnsAlert = (r.prev_return_count !== null && r.prev_return_count !== undefined) && retJump >= 2 && (r.return_count || 0) >= 2;
              return (
                <View key={rowKey} style={styles.row} testID={`pr-row-${r.salesperson}-${r.branch}`} data-testid={`pr-row-${r.salesperson}-${r.branch}`}>
                  <TouchableOpacity onPress={() => setOpenSp(isOpen ? null : rowKey)} activeOpacity={0.7}>
                    <View style={styles.rowMain}>
                      <View style={[styles.statusDot, { backgroundColor: STATUS_COLORS[r.status] }]} />
                      <View style={{ flex: 1.6, minWidth: 0 }}>
                        <Text style={styles.rowName} numberOfLines={1}>{r.salesperson}</Text>
                        <View style={styles.branchLine}>
                          <Text style={styles.rowBranch} numberOfLines={1}>{r.branch}</Text>
                          {(r.per_branch?.length || 0) > 1 && (
                            <View style={styles.mismatchBadge} testID={`pr-split-badge-${r.salesperson}-${r.branch}`} data-testid={`pr-split-badge-${r.salesperson}-${r.branch}`}>
                              <Ionicons name="git-branch-outline" size={9} color="#1D4ED8" />
                              <Text style={styles.mismatchText} numberOfLines={1}>
                                {(r.per_branch || []).map(pb => `${pb.branch} ${fmt(pb.gp)}`).join(' · ')}
                              </Text>
                            </View>
                          )}
                        </View>
                        {r.incentive && (
                          <Text style={styles.rowInc} testID={`pr-inc-${r.salesperson}-${r.branch}`} data-testid={`pr-inc-${r.salesperson}-${r.branch}`}>
                            <DhText style={styles.rowInc} text={`💰 Incentive AED ${fmt(r.incentive.total_incentive)} `} /><Text style={styles.rowIncPct}>(75%)</Text>
                          </Text>
                        )}
                        {(r.promo_adjustment || 0) > 0 && (
                          <View style={styles.promoBadge} testID={`pr-promo-${r.salesperson}-${r.branch}`} data-testid={`pr-promo-${r.salesperson}-${r.branch}`}>
                            <Ionicons name="pricetag" size={9} color="#0F766E" />
                            <DhText style={styles.promoText} numberOfLines={1}
                              text={`+AED ${(r.promo_adjustment || 0).toFixed(2)} promo added back · true GP ${fmt(r.true_gp || 0)}`} />
                          </View>
                        )}
                        <View style={styles.billNoteRow} testID={`pr-bills-${r.salesperson}-${r.branch}`} data-testid={`pr-bills-${r.salesperson}-${r.branch}`}>
                          <Ionicons name="receipt-outline" size={9} color="#64748B" />
                          <Text style={styles.billNote} numberOfLines={1}>
                            {(r.full_return_count || 0) > 0
                              ? `${r.sale_bill_count ?? r.bill_count} sold − ${r.full_return_count} fully returned = ${r.bill_count} net bills`
                              : `${r.bill_count} bill${r.bill_count === 1 ? '' : 's'}`}
                          </Text>
                        </View>
                        {(r.return_count || 0) > 0 && (
                          <TouchableOpacity
                            style={styles.returnBadge}
                            onPress={() => openReturns(r)}
                            testID={`pr-returns-${r.salesperson}-${r.branch}`}
                            data-testid={`pr-returns-${r.salesperson}-${r.branch}`}
                            activeOpacity={0.7}
                          >
                            <Ionicons name="arrow-undo" size={9} color="#B91C1C" />
                            <Text style={styles.returnText} numberOfLines={1}>
                              {r.return_count} return{(r.return_count || 0) > 1 ? 's' : ''}{(r.full_return_count || 0) > 0 ? ` (${r.full_return_count} full)` : ' (partial)'} · tap for detail
                            </Text>
                            <Ionicons name="chevron-forward" size={9} color="#B91C1C" />
                          </TouchableOpacity>
                        )}
                        {returnsAlert && (
                          <View style={styles.retAlertBadge} testID={`pr-returns-alert-${r.salesperson}-${r.branch}`} data-testid={`pr-returns-alert-${r.salesperson}-${r.branch}`}>
                            <Ionicons name="warning" size={9} color="#fff" />
                            <Text style={styles.retAlertText} numberOfLines={1}>
                              Returns up +{retJump} vs {r.prev_month ? MONTHS[(r.prev_month.month - 1 + 12) % 12] : 'last mo'} ({r.prev_return_count}→{r.return_count})
                            </Text>
                          </View>
                        )}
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
                          GP% {r.gp_pct}% <Text style={styles.gpNetTag}>net</Text>
                          {r.prev_gp_pct !== null && r.prev_gp_pct !== undefined && (
                            <Text> <TrendDelta cur={r.gp_pct} prev={r.prev_gp_pct} decimals={1} suffix="%" /></Text>
                          )}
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
                    {(() => {
                      const sr = schemeRows[(r.salesperson || '').toUpperCase()];
                      if (!sr || (!sr.actual && !sr.target)) return null;
                      const sp = sr.target > 0 ? Math.round((sr.actual / sr.target) * 100) : null;
                      const stone = sp === null ? '#9D174D' : sp >= 95 ? '#16A34A' : sp >= 70 ? '#B45309' : '#DC2626';
                      return (
                        <View style={styles.schemePill} testID={`pr-scheme-${r.salesperson}-${r.branch}`} data-testid={`pr-scheme-${r.salesperson}-${r.branch}`}>
                          <Ionicons name="wallet-outline" size={10} color="#9D174D" />
                          <DhText style={styles.schemePillText} numberOfLines={1}
                            text={`Schemes AED ${fmt(sr.actual)}${sr.target > 0 ? ` / ${fmt(sr.target)}` : ''} · ${sr.count} joined${sr.pending_count ? ` · ${sr.pending_count} pending` : ''}`} />
                          {sp !== null ? <Text style={[styles.schemePillPct, { color: stone }]}>{sp}%</Text> : <Text style={[styles.schemePillPct, { color: '#9F7A8C' }]}>no target</Text>}
                        </View>
                      );
                    })()}
                  </TouchableOpacity>

                  {isOpen && (
                    <View style={styles.detail}>
                      <View style={styles.detailMeta}>
                        <Text style={styles.detailMetaItem}>📑 {r.bill_count} net bills{(r.return_count || 0) > 0 ? ` (${r.sale_bill_count ?? r.bill_count} sale − ${r.return_count} return)` : ''} · {fmt(r.pieces ?? 0)} pcs</Text>
                        <Text style={styles.detailMetaItem}><DhText style={styles.detailMetaItem} text={`💵 Sales (net): AED ${fmt(r.net_sales ?? r.sales)} `} /><Text style={styles.vatHint}>(incl VAT {fmt(r.sales)})</Text></Text>
                        <Text style={styles.detailMetaItem}>🎯 GP Gap: <DhText style={[styles.detailMetaItem, { color: r.gap >= 0 ? '#16A34A' : '#DC2626', fontWeight: '700' }]} text={`AED ${fmt(Math.abs(r.gap))}${r.gap >= 0 ? ' over' : ' short'}`} /></Text>
                      </View>
                      {(r.history && r.history.length >= 2) ? (
                        <TouchableOpacity
                          style={styles.trendBox}
                          onPress={() => openHistory(r)}
                          activeOpacity={0.7}
                          testID={`pr-trend-${r.salesperson}-${r.branch}`}
                          data-testid={`pr-trend-${r.salesperson}-${r.branch}`}
                        >
                          <View style={styles.trendHeadRow}>
                            <Text style={styles.trendHead}>
                              📊 3-month trend {r.prev_month ? `(vs ${MONTHS[(r.prev_month.month - 1 + 12) % 12]} ${r.prev_month.year})` : ''}
                            </Text>
                            <Text style={styles.trendTapHint}>tap · 6-mo ›</Text>
                          </View>
                          <View style={styles.sparkGrid}>
                            <View style={styles.sparkCell}>
                              <Text style={styles.sparkLabel}>Net bills</Text>
                              <MiniBars values={r.history.map(h => h.bills)} color="#2563EB" />
                              <Text style={styles.sparkMonths}>{r.history.map(h => MONTHS[(h.month - 1 + 12) % 12]).join(' · ')}</Text>
                              <Text style={styles.sparkVal}>
                                <Text style={styles.trendCur}>{r.bill_count}</Text>
                                <Text style={styles.trendPrev}> (was {r.prev_bill_count ?? '—'}) </Text>
                                <TrendDelta cur={r.bill_count} prev={r.prev_bill_count} />
                              </Text>
                            </View>
                            <View style={styles.sparkCell}>
                              <Text style={styles.sparkLabel}>GP% (net)</Text>
                              <MiniBars values={r.history.map(h => h.gp_pct)} color="#16A34A" />
                              <Text style={styles.sparkMonths}>{r.history.map(h => MONTHS[(h.month - 1 + 12) % 12]).join(' · ')}</Text>
                              <Text style={styles.sparkVal}>
                                <Text style={styles.trendCur}>{r.gp_pct}%</Text>
                                <Text style={styles.trendPrev}> (was {r.prev_gp_pct ?? '—'}%) </Text>
                                <TrendDelta cur={r.gp_pct} prev={r.prev_gp_pct} decimals={1} suffix="%" />
                              </Text>
                            </View>
                          </View>
                        </TouchableOpacity>
                      ) : null}
                      {r.incentive && (
                        <View style={styles.incDetail} data-testid={`pr-inc-detail-${r.salesperson}-${r.branch}`}>
                          <Text style={styles.detailHead}>Incentive</Text>
                          <Text style={styles.incDetailMain}>
                            Take-home (75%): <DhText style={[styles.incDetailMain, { color: '#16A34A', fontWeight: '800' }]} text={`AED ${fmt(r.incentive.total_incentive)}`} />
                            {!r.incentive.eligible && <Text style={styles.incIneligible}>  · below eligibility floor</Text>}
                          </Text>
                          {isGlobalView && (
                            <DhText style={styles.incDetailSub}
                              text={`Gross AED ${fmt(r.incentive.gross_incentive)} · Store pool (20%) AED ${fmt(r.incentive.store_pool_contribution)} · HO pool (5%) AED ${fmt(r.incentive.ho_pool_contribution)}`} />
                          )}
                          <TouchableOpacity
                            onPress={() => setWhyKey(whyKey === (r.salesperson + '::' + r.branch) ? null : (r.salesperson + '::' + r.branch))}
                            activeOpacity={0.7}
                            testID={`pr-why-toggle-${r.salesperson}-${r.branch}`}
                          >
                            <Text style={styles.whyToggle}>
                              {whyKey === (r.salesperson + '::' + r.branch) ? '▾ Hide breakdown' : '▸ Why this incentive?'}
                            </Text>
                          </TouchableOpacity>
                          {whyKey === (r.salesperson + '::' + r.branch) && r.incentive.components && (
                            <View style={styles.whyBox} testID={`pr-why-box-${r.salesperson}-${r.branch}`}>
                              {([
                                ['Gold — GP share', r.incentive.components.gold_gp_part],
                                ['Gold — weight share', r.incentive.components.gold_weight_part],
                                ['Diamond', r.incentive.components.diamond],
                                ['Precious', r.incentive.components.precious],
                                ['Uncut', r.incentive.components.uncut],
                                [`Bills (${r.bill_count})`, r.incentive.components.bills],
                                [`Pieces (${fmt(r.pieces ?? 0)})`, r.incentive.components.pieces],
                              ] as [string, number][]).filter(([, v]) => (v || 0) !== 0).map(([label, v]) => (
                                <View key={label} style={styles.whyRow}>
                                  <Text style={styles.whyLabel}>{label}</Text>
                                  <DhText style={styles.whyVal} text={`AED ${fmt(v)}`} />
                                </View>
                              ))}
                              <View style={[styles.whyRow, styles.whyTotalRow]}>
                                <Text style={styles.whyTotalLabel}>= Gross incentive</Text>
                                <DhText style={styles.whyTotalVal} text={`AED ${fmt(r.incentive.gross_incentive)}`} />
                              </View>
                              {(r.incentive.store_pool_contribution > 0 || r.incentive.ho_pool_contribution > 0) && (
                                <DhText style={styles.whyPoolNote}
                                  text={`− Store pool (${r.incentive.store_pool_pct ?? 20}%) AED ${fmt(r.incentive.store_pool_contribution)}  ·  − HO pool (${r.incentive.ho_pool_pct ?? 5}%) AED ${fmt(r.incentive.ho_pool_contribution)}`} />
                              )}
                              <View style={[styles.whyRow, styles.whyTotalRow]}>
                                <Text style={styles.whyTotalLabel}>→ Take-home (75%)</Text>
                                <DhText style={[styles.whyTotalVal, { color: '#16A34A' }]} text={`AED ${fmt(r.incentive.total_incentive)}`} />
                              </View>
                              {!r.incentive.eligible && (
                                <Text style={styles.incIneligible}>Below eligibility floor{r.incentive.min_eligibility_pct ? ` (min ${r.incentive.min_eligibility_pct}% achievement)` : ''} — shown for reference.</Text>
                              )}
                            </View>
                          )}
                        </View>
                      )}
                      {(r.per_branch?.length || 0) > 1 && (
                        <>
                          <Text style={styles.detailHead}>GP by store (sale location)</Text>
                          {(r.per_branch || []).map(pb => (
                            <View key={pb.branch} style={styles.catRow} data-testid={`pr-perbranch-${r.salesperson}-${pb.branch}`}>
                              <Text style={styles.catName}>{(pb.branch || '').toUpperCase()}</Text>
                              <DhText style={styles.catSales} text={`AED ${fmt(pb.sales)}`} />
                              <Text style={[styles.catGp, { color: '#16A34A' }]}>GP {fmt(pb.gp)}</Text>
                            </View>
                          ))}
                        </>
                      )}
                      <Text style={styles.detailHead}>By Category</Text>
                      {r.categories.map(c => {
                        const bills = c.bills || 0;
                        const net = c.net ?? c.sales ?? 0;
                        return (
                        <View key={c.category} style={styles.catRow} testID={`pr-cat-${r.salesperson}-${c.category}`}>
                          <Text style={styles.catName}>{c.category.toUpperCase()}</Text>
                          <View style={styles.catMid}>
                            <DhText style={styles.catSalesNet} text={`AED ${fmt(net)}`} />
                            <Text style={styles.catSubHint}>
                              incl VAT {fmt(c.gross ?? c.sales)}
                              {typeof c.bills === 'number' ? ` · ${c.bills} bill${c.bills === 1 ? '' : 's'}` : ''}
                              {typeof c.pieces === 'number' ? ` · ${fmt(c.pieces)} pcs` : ''}
                              {(c.category === 'gold' || c.category === 'coins') && c.gross_wt ? ` · ${wt(c.gross_wt)} g` : ''}
                            </Text>
                            {bills > 0 && (
                              <DhText style={styles.catSubHint} text={`avg/bill AED ${fmt(net / bills)}`} />
                            )}
                          </View>
                          <Text style={[styles.catGp, { color: c.gp_pct < 0 ? '#DC2626' : c.gp_pct < 3 ? '#F59E0B' : '#16A34A' }]}>
                            GP {c.gp_pct}% <Text style={styles.gpNetTag}>net</Text>
                          </Text>
                        </View>
                        );
                      })}
                    </View>
                  )}
                </View>
              );
            })
          )}
        </ScrollView>
      )}

      {/* Returns Reason Peek modal */}
      <Modal visible={!!returnsModal} transparent animationType="fade" onRequestClose={() => setReturnsModal(null)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHead}>
              <Text style={styles.modalTitle} numberOfLines={1}>↩ Returns · {returnsModal?.sp}</Text>
              <TouchableOpacity onPress={() => setReturnsModal(null)} testID="pr-returns-modal-close" data-testid="pr-returns-modal-close">
                <Ionicons name="close" size={22} color="#334155" />
              </TouchableOpacity>
            </View>
            {returnsLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ margin: 28 }} />
            ) : returnsData?.error ? (
              <Text style={styles.modalErr}>Couldn&apos;t load returns. Please try again.</Text>
            ) : (
              <ScrollView style={{ maxHeight: 440 }}>
                <DhText style={styles.modalSub}
                  text={`${returnsData?.return_count || 0} returned bill${(returnsData?.return_count || 0) === 1 ? '' : 's'} · AED ${fmt(Math.abs(returnsData?.total_amount || 0))} · ${MONTHS_FULL[month - 1]} ${year}`} />
                {(returnsData?.returns || []).map((rt: any, i: number) => (
                  <View key={i} style={styles.retCard} testID={`pr-return-bill-${i}`} data-testid={`pr-return-bill-${i}`}>
                    <View style={styles.retHead}>
                      <Text style={styles.retInv} numberOfLines={1}>{rt.invoice_no}</Text>
                      <DhText style={styles.retAmt} text={`AED ${fmt(Math.abs(rt.amount))}`} />
                    </View>
                    <Text style={styles.retMeta}>{dmy(rt.date)} · {rt.branch} · {Math.abs(rt.pieces)} pc</Text>
                    {(rt.items || []).map((it: any, j: number) => (
                      <Text key={j} style={styles.retItem}>
                        • {it.product || it.article_type} <Text style={{ color: '#94A3B8' }}>({it.article_type})</Text><DhText style={styles.retItem} text={` — AED ${fmt(Math.abs(it.amount))}`} />
                      </Text>
                    ))}
                  </View>
                ))}
                {(!returnsData?.returns || returnsData.returns.length === 0) && (
                  <Text style={styles.modalSub}>No returns found for this month.</Text>
                )}
              </ScrollView>
            )}
          </View>
        </View>
      </Modal>

      {/* 6-month history modal (tap a sparkline) */}
      <Modal visible={!!historyModal} transparent animationType="fade" onRequestClose={() => setHistoryModal(null)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHead}>
              <Text style={styles.modalTitle} numberOfLines={1}>📈 6-month trend · {historyModal?.sp}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
                {Platform.OS === 'web' && historyData?.history?.length ? (
                  <DownloadOnly><TouchableOpacity onPress={exportHistoryCsv} testID="pr-history-export" data-testid="pr-history-export" style={styles.historyExportBtn}>
                    <Ionicons name="download-outline" size={13} color="#fff" />
                    <Text style={styles.historyExportText}>CSV</Text>
                  </TouchableOpacity></DownloadOnly>
                ) : null}
                <TouchableOpacity onPress={() => setHistoryModal(null)} testID="pr-history-modal-close" data-testid="pr-history-modal-close">
                  <Ionicons name="close" size={22} color="#334155" />
                </TouchableOpacity>
              </View>
            </View>
            {historyLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ margin: 28 }} />
            ) : historyData?.error ? (
              <Text style={styles.modalErr}>Couldn&apos;t load history. Please try again.</Text>
            ) : (historyData?.history?.length ? (
              <ScrollView style={{ maxHeight: 480 }}>
                <Text style={styles.modalSub}>Net bills (distinct sale − return) per month</Text>
                <HistoryChart data={historyData.history} field="bills" color="#2563EB" />
                <Text style={[styles.modalSub, { marginTop: 16 }]}>GP% (net, before VAT) per month</Text>
                <HistoryChart data={historyData.history} field="gp_pct" color="#16A34A" suffix="%" />
              </ScrollView>
            ) : (
              <Text style={styles.modalSub}>No history available.</Text>
            ))}
          </View>
        </View>
      </Modal>

      {/* Promo Store Drilldown modal */}
      <Modal visible={!!promoDrill} transparent animationType="fade" onRequestClose={() => setPromoDrill(null)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHead}>
              <Text style={styles.modalTitle} numberOfLines={1}>💸 Promo given · {promoDrill?.branch}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
                {Platform.OS === 'web' && (promoDrillData?.pieces || []).length > 0 ? (
                  <DownloadOnly><TouchableOpacity onPress={exportPromoCsv} testID="pr-promo-drill-export" data-testid="pr-promo-drill-export" style={styles.historyExportBtn}>
                    <Ionicons name="download-outline" size={13} color="#fff" />
                    <Text style={styles.historyExportText}>CSV</Text>
                  </TouchableOpacity></DownloadOnly>
                ) : null}
                <TouchableOpacity onPress={() => setPromoDrill(null)} testID="pr-promo-drill-close" data-testid="pr-promo-drill-close">
                  <Ionicons name="close" size={22} color="#334155" />
                </TouchableOpacity>
              </View>
            </View>
            {promoDrillLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ margin: 28 }} />
            ) : promoDrillData?.error ? (
              <Text style={styles.modalErr}>Couldn&apos;t load pieces. Please try again.</Text>
            ) : (
              <ScrollView style={{ maxHeight: 460 }}>
                <DhText style={styles.modalSub}
                  text={`${promoDrillData?.count || 0} zero-making piece${(promoDrillData?.count || 0) === 1 ? '' : 's'} · AED ${fmt(promoDrillData?.total_promo || 0)} added back · ${MONTHS_FULL[month - 1]} ${year}`} />
                {(promoDrillData?.pieces || []).map((pc: any, i: number) => (
                  <View key={i} style={styles.promoPieceCard} testID={`pr-promo-piece-${i}`} data-testid={`pr-promo-piece-${i}`}>
                    <View style={styles.retHead}>
                      <Text style={styles.retInv} numberOfLines={1}>{pc.product || pc.article_type} <Text style={{ color: '#94A3B8', fontWeight: '600' }}>({pc.article_type})</Text></Text>
                      <DhText style={styles.promoPieceAmt} text={`+AED ${fmt(pc.promo)}`} />
                    </View>
                    <Text style={styles.retMeta}>
                      {pc.barcode} · {pc.sales_person} · {dmy(pc.date)}
                      {pc.making_discount_pct != null ? ` · ${pc.making_discount_pct}% making disc` : ''}
                      {pc.source === 'auto' ? ' · auto ≥90%' : ' · manual'}
                    </Text>
                    {pc.true_gp != null && (
                      <Text style={[styles.retMeta, { color: Number(pc.true_gp) < 0 ? '#B91C1C' : '#64748B' }]} testID={`pr-promo-piece-gp-${i}`} data-testid={`pr-promo-piece-gp-${i}`}>
                        true GP {Number(pc.true_gp) < 0 ? '−' : ''}{fmt(Math.abs(Number(pc.true_gp)))} · incentive GP {fmt(pc.incentive_gp)}{pc.invoice_no ? ` · ${pc.invoice_no}` : ''}
                      </Text>
                    )}
                  </View>
                ))}
                {(!promoDrillData?.pieces || promoDrillData.pieces.length === 0) && (
                  <Text style={styles.modalSub}>No zero-making pieces found.</Text>
                )}
              </ScrollView>
            )}
          </View>
        </View>
      </Modal>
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
  schemeBar: { flexDirection: 'row', alignItems: 'center', gap: 10, marginHorizontal: 12, marginTop: 8, padding: 10, borderRadius: 10, backgroundColor: '#FDF2F8', borderWidth: 1, borderColor: '#FBCFE8' },
  schemeBarLabel: { fontSize: 9, fontWeight: '800', color: '#9D174D', letterSpacing: 0.6 },
  schemeWarn: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, marginHorizontal: 12, marginTop: 8, padding: 10, borderRadius: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D' },
  schemeWarnText: { flex: 1, fontSize: 11.5, lineHeight: 16, fontWeight: '600', color: '#92400E' },
  schemeBarVal: { fontSize: 14, fontWeight: '800', color: '#831843', marginTop: 2 },
  schemeBarSub: { fontSize: 11, fontWeight: '600', color: '#9F7A8C' },
  schemePill: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 6, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 8, backgroundColor: '#FDF2F8', alignSelf: 'stretch' },
  schemePillText: { flex: 1, fontSize: 10.5, fontWeight: '600', color: '#831843' },
  schemePillPct: { fontSize: 11, fontWeight: '800' },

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
  filterPill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, flexDirection: 'row', alignItems: 'center' },
  filterPillActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  returnsPillActive: { backgroundColor: '#B91C1C', borderColor: '#B91C1C' },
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
  promoBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#CCFBF1', borderRadius: 4, paddingHorizontal: 5, paddingVertical: 1, marginTop: 3, alignSelf: 'flex-start' },
  promoText: { fontSize: 9.5, fontWeight: '700', color: '#0F766E' },
  returnBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEE2E2', borderRadius: 4, paddingHorizontal: 5, paddingVertical: 1, marginTop: 3, alignSelf: 'flex-start' },
  returnText: { fontSize: 9.5, fontWeight: '700', color: '#B91C1C' },
  billNoteRow: { flexDirection: 'row', alignItems: 'center', gap: 3, marginTop: 3, alignSelf: 'flex-start' },
  billNote: { fontSize: 9.5, fontWeight: '600', color: '#64748B' },
  retAlertBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#DC2626', borderRadius: 4, paddingHorizontal: 5, paddingVertical: 2, marginTop: 3, alignSelf: 'flex-start' },
  retAlertText: { fontSize: 9.5, fontWeight: '800', color: '#fff' },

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
  gpNetTag: { fontSize: 7.5, fontWeight: '700', color: '#9CA3AF', textTransform: 'uppercase' },
  trendDelta: { fontSize: 8.5, fontWeight: '800' },
  trendNew: { fontSize: 8, fontWeight: '800', color: '#2563EB' },
  trendBox: { marginTop: 6, backgroundColor: '#F1F5F9', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, borderLeftWidth: 3, borderLeftColor: '#64748B' },
  trendHeadRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  trendTapHint: { fontSize: 9, fontWeight: '800', color: '#2563EB' },
  trendHead: { fontSize: 10.5, fontWeight: '800', color: '#334155', marginBottom: 6 },
  trendRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 14 },
  sparkGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 20 },
  sparkCell: { minWidth: 130 },
  sparkLabel: { fontSize: 9.5, fontWeight: '800', color: '#64748B', textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 4 },
  sparkBars: { flexDirection: 'row', alignItems: 'flex-end', gap: 6, height: 28 },
  sparkBar: { width: 14, borderRadius: 2 },
  sparkMonths: { fontSize: 8.5, color: '#94A3B8', fontWeight: '600', marginTop: 3, letterSpacing: 2 },
  sparkVal: { fontSize: 11, fontWeight: '600', color: '#475569', marginTop: 3 },
  trendItem: { fontSize: 11, fontWeight: '600', color: '#475569' },
  trendCur: { fontWeight: '800', color: '#0F172A' },
  trendPrev: { fontSize: 10, color: '#94A3B8', fontWeight: '600' },
  progBg: { height: 4, backgroundColor: '#F3F4F6', borderRadius: 2, marginTop: 6, overflow: 'hidden' },
  progFill: { height: 4 },

  detail: { marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: '#F3F4F6' },
  detailMeta: { flexDirection: 'row', gap: 12, flexWrap: 'wrap', marginBottom: 6 },
  detailMetaItem: { fontSize: 11, color: Colors.textSecondary },
  detailHead: { fontSize: 9, fontWeight: '700', color: Colors.primary, letterSpacing: 1, marginBottom: 4, textTransform: 'uppercase' },
  catRow: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 3 },
  catName: { width: 70, fontSize: 11, fontWeight: '700', color: Colors.textPrimary },
  catSales: { flex: 1, fontSize: 11, color: Colors.textSecondary, textAlign: 'right' },
  catMid: { flex: 1, alignItems: 'flex-end' },
  catSalesNet: { fontSize: 11, color: Colors.textSecondary, textAlign: 'right', fontWeight: '600' },
  catSubHint: { fontSize: 9, color: Colors.textSecondary, opacity: 0.7, textAlign: 'right', marginTop: 1 },
  vatHint: { fontSize: 9, color: Colors.textSecondary, opacity: 0.7 },
  whyToggle: { fontSize: 11, color: '#2563EB', fontWeight: '700', marginTop: 6 },
  whyBox: { marginTop: 6, backgroundColor: 'rgba(0,0,0,0.03)', borderRadius: 8, padding: 8 },
  whyRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 2 },
  whyLabel: { fontSize: 11, color: Colors.textSecondary },
  whyVal: { fontSize: 11, color: '#1F2937', fontWeight: '600' },
  whyTotalRow: { borderTopWidth: 1, borderTopColor: 'rgba(0,0,0,0.08)', marginTop: 4, paddingTop: 4 },
  whyTotalLabel: { fontSize: 11, color: '#1F2937', fontWeight: '700' },
  whyTotalVal: { fontSize: 11, color: '#1F2937', fontWeight: '800' },
  whyPoolNote: { fontSize: 9, color: Colors.textSecondary, opacity: 0.8, marginTop: 3 },
  catGp: { width: 70, fontSize: 11, fontWeight: '700', textAlign: 'right' },

  rowInc: { fontSize: 11, fontWeight: '700', color: '#16A34A', marginTop: 3 },
  rowIncPct: { fontSize: 9, fontWeight: '600', color: Colors.textSecondary },

  incCard: {
    backgroundColor: '#F0FDF4', borderRadius: 8, padding: 10, marginBottom: 10,
    borderWidth: 1, borderColor: '#BBF7D0',
  },
  incCardLabel: { fontSize: 9, fontWeight: '700', color: '#166534', letterSpacing: 0.5, marginBottom: 6 },
  incRow: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  incPill: {
    flex: 1, minWidth: 120, backgroundColor: '#fff', borderRadius: 8, padding: 8,
    borderLeftWidth: 3, borderWidth: 1, borderColor: Colors.border,
  },
  incPillLabel: { fontSize: 9, fontWeight: '700', color: Colors.textSecondary },
  incPillVal: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary, marginTop: 2 },

  incDetail: { marginBottom: 6 },
  incDetailMain: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  incDetailSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  incIneligible: { fontSize: 10, color: '#B45309', fontWeight: '600' },

  // Promo Cost by Store rollup
  promoRollupCard: { backgroundColor: '#FFFBEB', borderRadius: 12, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: '#FDE68A' },
  promoRollupHead: { fontSize: 11.5, fontWeight: '800', color: '#92400E', marginBottom: 8 },
  promoRollupRow: { gap: 10, paddingRight: 4 },
  promoStoreCard: { backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, minWidth: 120, borderWidth: 1, borderColor: '#FCD34D' },
  promoStoreCardTop: { borderColor: '#D97706', borderWidth: 2, backgroundColor: '#FEF3C7' },
  promoStoreName: { fontSize: 11, fontWeight: '800', color: '#334155' },
  promoStoreVal: { fontSize: 15, fontWeight: '800', color: '#334155', marginTop: 3 },
  promoStoreMeta: { fontSize: 9.5, fontWeight: '600', color: '#94A3B8', marginTop: 1 },

  // Modals (returns peek + 6-month history)
  modalOverlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.55)', justifyContent: 'center', alignItems: 'center', padding: 18 },
  modalCard: { backgroundColor: '#fff', borderRadius: 16, padding: 16, width: '100%', maxWidth: 560 },
  modalHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  modalTitle: { fontSize: 15, fontWeight: '800', color: '#0F172A', flex: 1, marginRight: 10 },
  modalSub: { fontSize: 12, fontWeight: '700', color: '#64748B', marginBottom: 8 },
  modalErr: { fontSize: 13, color: '#DC2626', fontWeight: '600', margin: 20, textAlign: 'center' },
  retCard: { backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, marginBottom: 8, borderLeftWidth: 3, borderLeftColor: '#DC2626' },
  retHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  retInv: { fontSize: 12.5, fontWeight: '800', color: '#0F172A', flex: 1 },
  retAmt: { fontSize: 13, fontWeight: '800', color: '#DC2626' },
  retMeta: { fontSize: 10.5, color: '#94A3B8', fontWeight: '600', marginTop: 2, marginBottom: 4 },
  retItem: { fontSize: 12, color: '#475569', marginTop: 2 },
  histChart: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-around', height: 128, backgroundColor: '#F8FAFC', borderRadius: 10, paddingTop: 8, paddingBottom: 4, paddingHorizontal: 6 },
  histCol: { alignItems: 'center', flex: 1 },
  histVal: { fontSize: 10, fontWeight: '800', color: '#334155', marginBottom: 3 },
  histBar: { width: 22, borderRadius: 3 },
  histMonth: { fontSize: 9.5, color: '#94A3B8', fontWeight: '700', marginTop: 4 },
  historyExportBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 5 },
  historyExportText: { fontSize: 11, fontWeight: '800', color: '#fff' },
  promoPieceCard: { backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, marginBottom: 8, borderLeftWidth: 3, borderLeftColor: '#D97706' },
  promoPieceAmt: { fontSize: 13, fontWeight: '800', color: '#B45309' },
});
