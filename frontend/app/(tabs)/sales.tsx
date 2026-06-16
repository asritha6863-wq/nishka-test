import React, { useState, useEffect, useCallback, useRef } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, TextInput, Image, Platform, Alert, Share } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { NishkaHeatmap } from '../../components/NishkaHeatmap';
import { BranchYearTargets } from '../../components/BranchYearTargets';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';

import { s } from '../../components/sales/sales.styles';
import { formatNum, DhValue, SummaryCard, MiniSparkline } from '../../components/sales/salesShared';
import { KpiCard, MiniMetric, TargetProgressRow, IncentiveForecast, TrendChart, TargetCard, TargetPersonView, BranchCard, RankRow, MultiPicker, CalendarPicker } from '../../components/sales/SalesComponents';
import { BreakdownModal } from '../../components/sales/BreakdownModal';

const MONTH_NAMES = ['','January','February','March','April','May','June','July','August','September','October','November','December'];

type PeriodType = 'custom' | 'month' | 'year';

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
}
function toDisplay(iso: string) { return iso ? iso.split('-').reverse().join('/') : ''; }

export default function SalesTab() {
  const user = useAuthStore((s) => s.user);
  // RBAC: Sales download (PDF/Excel) buttons respect the Permission Center
  // 'export' toggle. Directors with export turned off see no download buttons.
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canExport = hasPermission('sales_dashboard', 'export');
  const router = useRouter();
  const [salesAllowed, setSalesAllowed] = useState<boolean | null>(null);
  const [period, setPeriod] = useState<PeriodType>('custom');
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [fromDate, setFromDate] = useState(todayStr());
  const [toDate, setToDate] = useState(todayStr());
  const [selectedBranches, setSelectedBranches] = useState<string[]>([]);
  const [selectedArticles, setSelectedArticles] = useState<string[]>([]);
  // v213.66 — Purity multi-select filter (14kt / 18kt / 22kt / 24kt).
  // Same mechanic as branches & articles. Values map to storage keys
  // 14K, 18K, 22K, 24K.
  const [selectedPurities, setSelectedPurities] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [data, setData] = useState<any>(null);
  const [targets, setTargets] = useState<any>(null);
  const [trendData, setTrendData] = useState<any>(null);
  // v213.60 — Data-coverage banner state. Loaded once on mount; user can dismiss per session.
  const [coverageWarning, setCoverageWarning] = useState<any>(null);
  const [coverageDismissed, setCoverageDismissed] = useState(false);
  const [error, setError] = useState('');
  const [expandedSection, setExpandedSection] = useState<string|null>(null);
  const [showBranchPicker, setShowBranchPicker] = useState(false);
  const [showArticlePicker, setShowArticlePicker] = useState(false);
  const [showPurityPicker, setShowPurityPicker] = useState(false);
  const [targetView, setTargetView] = useState<'branch'|'salesperson'>('branch');
  const [initialized, setInitialized] = useState(false);
  // v213.17 (19/05/2026): Dashboard Pivot Modal state — moved to SalesTab
  // scope (originally placed in BreakdownModal scope which TS2304 caught
  // via `yarn check:undef` before deploy. Always good to lean on guard
  // rails). filterParams is built later in this component and passed via
  // the `filterParams={...}` prop in JSX.
  const [showPivotModal, setShowPivotModal] = useState(false);
  const [pivotDim, setPivotDim] = useState<'product'|'supplier_name'|'sub_brand'|'collection'|'gender'|'category'|'sub_category'|'metal_color'|'purity'|'branch'|'article_type'|'employee'>('supplier_name');
  const [pivotData, setPivotData] = useState<{rows:any[], totals:any} | null>(null);
  const [pivotLoading, setPivotLoading] = useState(false);
  const [pivotSort, setPivotSort] = useState<'amount'|'weight'|'items'|'name'>('amount');
  const [pivotSortDir, setPivotSortDir] = useState<'asc'|'desc'>('desc');
  const [pivotSearch, setPivotSearch] = useState('');
  // SalesTab-scoped download state for the Pivot Modal (the
  // BreakdownModal has its own — they're independent). Tracks the
  // elapsed seconds in the spinner so the user sees progress while
  // ReportLab/openpyxl builds the file (typically 1-5s on Standard tier).
  const [pivotDownloading, setPivotDownloading] = useState<'pdf'|'excel'|null>(null);
  const [pivotElapsed, setPivotElapsed] = useState(0);
  React.useEffect(() => {
    if (!pivotDownloading) { setPivotElapsed(0); return; }
    const t0 = Date.now();
    const id = setInterval(() => setPivotElapsed(Math.floor((Date.now() - t0) / 1000)), 1000);
    const safety = setTimeout(() => setPivotDownloading(null), 5 * 60 * 1000);
    return () => { clearInterval(id); clearTimeout(safety); };
  }, [pivotDownloading]);
  // v213.60 — Fetch gold/diamond data-coverage on mount. If one type lags
  // behind the other, set `coverageWarning` so the dashboard renders a
  // yellow banner with the gap message. Silent failure — banner just
  // doesn't appear if the endpoint is unreachable.
  React.useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await api.get('/excel-upload/data-coverage');
        if (!cancelled && r?.data?.gap_warning) {
          setCoverageWarning(r.data.gap_warning);
        }
      } catch (e) {
        // ignore — banner is opportunistic, not blocking
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // Reset search/sort on each modal open.
  React.useEffect(() => {
    if (showPivotModal) {
      setPivotSearch('');
      setPivotSort('amount');
      setPivotSortDir('desc');
    }
  }, [showPivotModal]);
  // Fetch pivot data when the modal opens, dimension changes, or any
  // filter changes. Uses SalesTab's own state directly so we don't have
  // to recompute `filterParams` here.
  React.useEffect(() => {
    if (!showPivotModal || !user?.employee_id) return;
    let cancelled = false;
    (async () => {
      try {
        setPivotLoading(true);
        let url = `/sales-dashboard/v2/dashboard-pivot?employee_id=${user.employee_id}&dimension=${pivotDim}&period=${period}&year=${year}`;
        if (period === 'month' && month) url += `&month=${month}`;
        if (period === 'custom' && fromDate) url += `&from_date=${fromDate}`;
        if (period === 'custom' && toDate) url += `&to_date=${toDate}`;
        if (selectedBranches.length) url += `&branch=${encodeURIComponent(selectedBranches.join(','))}`;
        if (selectedArticles.length) url += `&article_type=${encodeURIComponent(selectedArticles.join(','))}`;
        const res = await api.get(url);
        if (!cancelled) setPivotData(res.data || {rows: [], totals: {}});
      } catch {}
      if (!cancelled) setPivotLoading(false);
    })();
    return () => { cancelled = true; };
  }, [showPivotModal, pivotDim, period, year, month, fromDate, toDate, selectedBranches.join(','), selectedArticles.join(',')]);
  // Pivot download handler (same robust fetch+blob+toast flow used everywhere).
  const handlePivotDownload = async (format: 'pdf' | 'excel') => {
    if (!user?.employee_id) return;
    setPivotDownloading(format);
    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
      ? 'https://nishka-backend.onrender.com/api'
      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
    const params = new URLSearchParams({
      employee_id: user.employee_id,
      dimension: pivotDim,
      period,
      year: String(year),
      format: format === 'pdf' ? 'pdf' : 'xlsx',
      sort: pivotSort,
      sort_dir: pivotSortDir,
    });
    if (period === 'month' && month) params.set('month', String(month));
    if (period === 'custom' && fromDate) params.set('from_date', fromDate);
    if (period === 'custom' && toDate) params.set('to_date', toDate);
    if (selectedBranches.length) params.set('branch', selectedBranches.join(','));
    if (selectedArticles.length) params.set('article_type', selectedArticles.join(','));
    if (pivotSearch.trim()) params.set('search', pivotSearch.trim());
    const url = `${baseUrl}/sales-dashboard/v2/dashboard-pivot-export?${params.toString()}`;
    try {
      if (Platform.OS === 'web' && typeof window !== 'undefined') {
        const ctrl = new AbortController();
        const ht = setTimeout(() => ctrl.abort(), 90 * 1000);
        try {
          const res = await fetch(url, { signal: ctrl.signal });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const blob = await res.blob();
          const cd = res.headers.get('content-disposition') || '';
          const fn = cd.match(/filename="([^"]+)"/)?.[1] || `Pivot.${format === 'pdf' ? 'pdf' : 'xlsx'}`;
          const bu = URL.createObjectURL(blob);
          const a = document.createElement('a'); a.href = bu; a.download = fn;
          document.body.appendChild(a); a.click(); document.body.removeChild(a);
          setTimeout(() => URL.revokeObjectURL(bu), 5000);
        } finally { clearTimeout(ht); }
      } else {
        const { Linking } = require('react-native');
        await Linking.openURL(url);
      }
    } catch (e: any) {
      if (typeof window !== 'undefined') window.alert(`${format.toUpperCase()} failed: ${e?.message || 'unknown'}`);
    } finally {
      setPivotDownloading(null);
    }
  };
  const [showFromCal, setShowFromCal] = useState(false);
  const [showToCal, setShowToCal] = useState(false);
  const [rankingsLimit, setRankingsLimit] = useState(5);

  // Route-level guard — block direct URL navigation. The Sales tab is hidden
  // from the bottom-nav for regular employees, but typing /sales as a URL
  // would otherwise still load the full company-wide dashboard. Redirect to
  // /incentives so they see their personal page instead.
  useEffect(() => {
    if (!user?.employee_id) return;
    (async () => {
      try {
        const r = await api.get(`/my-modules/${user.employee_id}`);
        const ok = !!r.data?.modules?.sales;
        setSalesAllowed(ok);
        if (!ok) router.replace('/incentives');
      } catch {
        // On failure fall back to allowing — better than 403-ing a director
        // by accident. The bottom-nav still hides the tab where needed.
        setSalesAllowed(true);
      }
    })();
  }, [user?.employee_id, router]);

  // On mount, fetch the latest data date and set defaults accordingly
  useEffect(() => {
    (async () => {
      try {
        const res = await api.get('/sales-dashboard/v2/latest-date');
        const lastDate = res.data?.last_data_date;
        if (lastDate) {
          const [ly, lm, ld] = lastDate.split('-').map(Number);
          // Default the WHOLE Sales screen to the latest MONTH that has data
          // (full month) instead of a single latest day / the empty current
          // month. This lands every card (KPI tiles, heatmap, branch targets)
          // on consistent, meaningful figures. (v213.100)
          setYear(ly);
          setMonth(lm);
          setPeriod('month' as any);
          // Keep the custom-range dates aligned to that month, so switching to
          // the Custom tab starts from the same latest month.
          setFromDate(`${ly}-${String(lm).padStart(2, '0')}-01`);
          setToDate(lastDate);
        }
      } catch {}
      setInitialized(true);
    })();
  }, []);

  const [activeBreakdown, setActiveBreakdown] = useState<string|null>(null);
  // v212.3 (18/05/2026): Stock Velocity Radar — 3-tab modal (fading/slow/gem).
  // Data fetched lazily on first open so the dashboard load isn't slowed
  // by an extra aggregation when the user never asks for it.
  const [showVelocityRadar, setShowVelocityRadar] = useState(false);
  const [radarTab, setRadarTab] = useState<'fading'|'slow'|'gem'>('fading');
  const [radarData, setRadarData] = useState<any>(null);
  const [radarLoading, setRadarLoading] = useState(false);
  // v213.35 (19/05/2026): Velocity-radar drill — tap a supplier row to see
  // its sales breakdown.
  // v213.37 (20/05/2026): drill is now hierarchical — Product → Category →
  // Sub-Category → Collection. The `radarDrillStack` holds the breadcrumb
  // path: each entry is `{breakdown_by, label, secondary_label}` describing
  // what the user tapped. Length 0 means we're at Level-1 (products).
  // Length 3 means we're at Level-4 (collections) and the next tap is a
  // leaf (no deeper drill).
  const [radarDrill, setRadarDrill] = useState<any>(null);            // parent row
  const [radarDrillData, setRadarDrillData] = useState<any>(null);    // current level payload
  const [radarDrillLoading, setRadarDrillLoading] = useState(false);
  const [radarDrillStack, setRadarDrillStack] = useState<Array<{breakdown_by: string; label: string}>>([]);

  // v213.87 — "💾 Save this view" — bookmark the current radar filter combo
  // as a named view. Loaded on first modal open, refreshed after save/delete.
  const [savedViews, setSavedViews] = useState<any[]>([]);
  const [showSaveDialog, setShowSaveDialog] = useState(false);
  const [saveViewName, setSaveViewName] = useState('');

  const reloadSavedViews = async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get(`/sales-dashboard/v2/stock-velocity-radar/views?employee_id=${user.employee_id}`);
      setSavedViews(r.data?.views || []);
    } catch (e) {
      // non-fatal — radar still works without saved views
    }
  };

  const saveCurrentView = async () => {
    const name = (saveViewName || '').trim();
    if (!name || !user?.employee_id) {
      Alert.alert('Name required', 'Please enter a name for this view.');
      return;
    }
    try {
      await api.post('/sales-dashboard/v2/stock-velocity-radar/views', {
        employee_id: user.employee_id,
        name,
        filters: {
          branches: selectedBranches,
          articles: selectedArticles,
          purities: selectedPurities,
          months: 6,
          from_date: period === 'custom' ? fromDate : null,
          to_date:   period === 'custom' ? toDate   : null,
        },
      });
      setShowSaveDialog(false);
      setSaveViewName('');
      await reloadSavedViews();
    } catch (e: any) {
      Alert.alert('Save failed', e?.response?.data?.detail || 'Could not save view.');
    }
  };

  const applySavedView = (v: any) => {
    const f = v?.filters || {};
    setSelectedBranches(Array.isArray(f.branches) ? f.branches : []);
    setSelectedArticles(Array.isArray(f.articles) ? f.articles : []);
    setSelectedPurities(Array.isArray(f.purities) ? f.purities : []);
    if (f.from_date && f.to_date) {
      setPeriod('custom' as any);
      setFromDate(f.from_date);
      setToDate(f.to_date);
    }
    // The cache-invalidation useEffect above will null radarData → re-fetch
    // happens automatically when the modal stays open.
  };

  const deleteSavedView = async (vid: string) => {
    if (!user?.employee_id) return;
    try {
      await api.delete(`/sales-dashboard/v2/stock-velocity-radar/views/${vid}?employee_id=${user.employee_id}`);
      await reloadSavedViews();
    } catch (e: any) {
      Alert.alert('Delete failed', e?.response?.data?.detail || 'Could not delete view.');
    }
  };

  // v213.88 — "📤 Share view" — build a shareable URL that pre-applies
  // the filter combo when opened by anyone (recipient's RBAC still gates
  // actual data). Uses the view's id as the public share token.
  const shareSavedView = async (v: any) => {
    try {
      const baseUrl = (process.env.EXPO_PUBLIC_BACKEND_URL || process.env.REACT_APP_BACKEND_URL || '').replace(/\/+$/, '');
      const link = `${baseUrl}/sales?radar_view=${v.id}`;
      const msg = `📊 *${v.name || 'Stock Velocity Radar view'}*\n\nOpen this filter combo in Nishka One:\n${link}`;
      // React Native Share API also works on web (falls back to Web Share API)
      await Share.share({ message: msg, url: link, title: v.name || 'Radar view' });
    } catch (e: any) {
      // User cancelling the share sheet is normal — only alert on hard errors.
      if (e && e.message && !/cancel/i.test(e.message)) {
        Alert.alert('Share failed', e.message);
      }
    }
  };

  // v213.88 — Open the radar with a pre-applied filter combo when the
  // URL carries `?radar_view={token}` (set by a shared link).
  const searchParams = useLocalSearchParams<{radar_view?: string}>();
  useEffect(() => {
    const token = (searchParams?.radar_view || '').toString().trim();
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        const r = await api.get(`/sales-dashboard/v2/stock-velocity-radar/views/by-token/${token}`);
        if (cancelled) return;
        if (!r.data?.ok) {
          Alert.alert('Invalid link', 'The shared radar view no longer exists or the link is broken.');
          return;
        }
        const f = r.data.filters || {};
        setSelectedBranches(Array.isArray(f.branches) ? f.branches : []);
        setSelectedArticles(Array.isArray(f.articles) ? f.articles : []);
        setSelectedPurities(Array.isArray(f.purities) ? f.purities : []);
        if (f.from_date && f.to_date) {
          setPeriod('custom' as any);
          setFromDate(f.from_date);
          setToDate(f.to_date);
        }
        setShowVelocityRadar(true);
      } catch (e) {
        if (!cancelled) Alert.alert('Could not load shared view', 'Please try again.');
      }
    })();
    return () => { cancelled = true; };
  }, [searchParams?.radar_view]);

  // Load saved views on first modal open.
  useEffect(() => {
    if (showVelocityRadar && savedViews.length === 0) {
      reloadSavedViews();
    }
  }, [showVelocityRadar]);

  // v213.85 — Invalidate the cached radar data whenever the dashboard's
  // branch / article / purity / date filter changes, so the next open
  // re-fetches with the new scope.
  useEffect(() => {
    setRadarData(null);
    setRadarDrillData(null);
    setRadarDrillStack([]);
  }, [selectedBranches.join(','), selectedArticles.join(','), selectedPurities.join(','), period, fromDate, toDate, year, month]);

  useEffect(() => {
    if (!showVelocityRadar || radarData || radarLoading) return;
    setRadarLoading(true);
    // v213.85/86 — Pipe the FULL active dashboard filter through to the
    // radar (branches + articles + purities + custom date range) so it
    // respects the user's scope (user-asked: "i hope velocity bar works
    // for brach wise" + "stock velocity radar is not working for article
    // and purity level").
    const params = new URLSearchParams({
      employee_id: user?.employee_id || '',
      months: '6',
    });
    if (selectedBranches.length) params.set('branches', selectedBranches.join(','));
    if (selectedArticles.length) params.set('article_type', selectedArticles.join(','));
    if (selectedPurities.length) params.set('purities', selectedPurities.join(','));
    if (period === 'custom' && fromDate) params.set('from_date', fromDate);
    if (period === 'custom' && toDate) params.set('to_date', toDate);
    api.get(`/sales-dashboard/v2/stock-velocity-radar?${params.toString()}`)
      .then(r => setRadarData(r.data))
      .catch(() => setRadarData({error: 'Failed to load radar'}))
      .finally(() => setRadarLoading(false));
  }, [showVelocityRadar]);

  // v213.37: fetch the appropriate level whenever the drill OR the stack
  // changes. The stack determines:
  //   - which `breakdown_by` to request next (next level in the chain)
  //   - which filters to send (one per stack entry)
  // The chain is fixed: product → category → sub_category → collection_drill.
  //
  // v213.37.1 (20/05/2026) — bugfix: guard the "modal closed" branch with
  // a length check on the stack before calling `setRadarDrillStack([])`.
  // Without this guard, every render where `radarDrill` is null calls the
  // setter with a fresh array literal `[]`, React sees a new reference,
  // re-renders, the effect re-fires, infinite loop → "Maximum update
  // depth exceeded" console spam (caught by testing_agent iter_181).
  useEffect(() => {
    if (!radarDrill) {
      if (radarDrillData !== null) setRadarDrillData(null);
      if (radarDrillStack.length !== 0) setRadarDrillStack([]);
      return;
    }
    const chain = ['product', 'category', 'sub_category', 'collection_drill'];
    const breakdown_by = chain[radarDrillStack.length] || 'collection_drill';
    const filters: Record<string, string> = {};
    radarDrillStack.forEach((s) => {
      // `breakdown_by` of the stack entry tells us which filter key to set;
      // we strip the "_drill" suffix from collection_drill because the API
      // expects the bare field name as the filter key.
      const key = s.breakdown_by.replace('_drill', '');
      filters[key] = s.label;
    });
    setRadarDrillLoading(true);
    setRadarDrillData(null);
    const qs = new URLSearchParams({
      employee_id: user?.employee_id || '',
      supplier: radarDrill.supplier,
      sub_brand: radarDrill.sub_brand || '',
      collection: radarDrill.collection || '',
      months: '6',
      breakdown_by,
      ...filters,
    });
    // v213.85/86 — Mirror the parent radar's active filter so drill
    // totals reconcile with the parent counts.
    if (selectedBranches.length) qs.set('branches', selectedBranches.join(','));
    if (selectedArticles.length) qs.set('article_type', selectedArticles.join(','));
    if (selectedPurities.length) qs.set('purities', selectedPurities.join(','));
    if (period === 'custom' && fromDate) qs.set('from_date', fromDate);
    if (period === 'custom' && toDate) qs.set('to_date', toDate);
    api.get(`/sales-dashboard/v2/stock-velocity-radar/detail?${qs.toString()}`)
      .then(r => setRadarDrillData(r.data))
      .catch(() => setRadarDrillData({error: 'Failed to load drill-down'}))
      .finally(() => setRadarDrillLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [radarDrill, radarDrillStack]);

  const loadData = useCallback(async () => {
    if (!initialized) return;
    if (!user?.employee_id) {
      setLoading(false);
      return;
    }
    // Don't fetch company-wide data for users who aren't allowed to see it.
    // The route guard above will redirect them to /incentives; refusing the
    // fetch here prevents any accidental leak of turnover figures even if
    // the redirect is briefly delayed.
    if (salesAllowed === false) {
      setLoading(false);
      return;
    }
    try {
      setError('');
      let url = `/sales-dashboard/v2/dashboard?employee_id=${user?.employee_id}&period=${period}&year=${year}`;
      if (period === 'month') url += `&month=${month}`;
      if (period === 'custom' && fromDate && toDate) url += `&from_date=${fromDate}&to_date=${toDate}`;
      if (selectedBranches.length) url += `&branch=${encodeURIComponent(selectedBranches.join(','))}`;
      if (selectedArticles.length) url += `&article_type=${encodeURIComponent(selectedArticles.join(','))}`;
      if (selectedPurities.length) url += `&purity=${encodeURIComponent(selectedPurities.join(','))}`;
      const res = await api.get(url);
      setData(res.data);
      // Load targets — pass branch filter so the salesperson list narrows to
      // the user-selected branch (highest achievement first; directors / HO
      // employees stripped server-side). Pass period+from/to so a custom
      // date range pro-rates monthly targets instead of comparing full-month
      // targets against partial-range actuals (the "200% over" bug).
      try {
        const tBranchQs = selectedBranches.length
          ? `&branch=${encodeURIComponent(selectedBranches.join(','))}`
          : '';
        let tDateQs = '';
        if (period === 'custom' && fromDate && toDate) {
          tDateQs = `&period=custom&from_date=${fromDate}&to_date=${toDate}`;
        } else if (period === 'month') {
          tDateQs = `&period=month`;
        } else {
          tDateQs = `&period=year`;
        }
        const tRes = await api.get(`/sales-dashboard/v2/targets?employee_id=${user?.employee_id}&year=${year}&month=${period==='month'?month:0}${tDateQs}${tBranchQs}`);
        setTargets(tRes.data);
      } catch {}
      // Load trend
      try {
        const dRes = await api.get(`/sales-dashboard/v2/trend?employee_id=${user?.employee_id}&period=${period}&year=${year}&month=${period==='month'?month:0}&from_date=${fromDate||''}&to_date=${toDate||''}`);
        setTrendData(dRes.data);
      } catch {}
    } catch (e: any) {
      setError(e?.message || 'Failed to load data');
    } finally {
      setLoading(false); setRefreshing(false);
    }
  }, [period, year, month, fromDate, toDate, selectedBranches, selectedArticles, selectedPurities, user, initialized, salesAllowed]);

  useEffect(() => { if (initialized) { setLoading(true); loadData(); } }, [loadData, initialized]);
  // Web: refetch when the user returns to this browser tab (e.g. after uploading
  // sales in the admin tool) so the dashboard reflects new data without a manual
  // reload. Throttled so rapid tab-switching doesn't hammer the API.
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    let last = 0;
    const onVis = () => {
      if (document.visibilityState === 'visible' && initialized && salesAllowed !== false) {
        const now = Date.now();
        if (now - last > 4000) { last = now; loadData(); }
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, [loadData, initialized, salesAllowed]);
  const onRefresh = () => { setRefreshing(true); loadData(); };

  if (loading) return <SafeAreaView style={s.container}><View style={s.center}><ActivityIndicator size="large" color={Colors.primary}/></View></SafeAreaView>;
  if (data?.access === 'none') return <SafeAreaView style={s.container}><View style={s.center}><Text style={s.emptyTitle}>No Access</Text><Text style={s.emptyText}>{data.reason}</Text></View></SafeAreaView>;
  // Block render until we know whether this user is allowed to see the
  // company-wide Sales tab. Prevents a flash of company turnover for
  // employees who land on /sales via a direct URL while the redirect to
  // /incentives is mid-flight.
  if (salesAllowed === false) return <SafeAreaView style={s.container}><View style={s.center}><Text style={s.emptyTitle}>Redirecting…</Text><Text style={s.emptyText}>Loading your personal Incentives page.</Text></View></SafeAreaView>;
  if (salesAllowed === null) return <SafeAreaView style={s.container}><View style={s.center}><ActivityIndicator size="large" color={Colors.primary}/></View></SafeAreaView>;

  const kpi = data?.kpi || {};
  const lastDateFmt = data?.last_data_date ? data.last_data_date.split('-').reverse().join('/') : null;
  const canDrillDown = data?.access !== 'employee';

  return (
    <SafeAreaView style={s.container}>
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary}/>}>
        {/* v213.60 — Data coverage banner. Surfaces a yellow alert when
            gold and diamond data have diverged (e.g. user uploaded the
            latest Gold Excel but forgot Diamond). Dismissable; auto-
            re-appears next session if the gap persists. */}
        {coverageWarning && !coverageDismissed && (
          <View
            style={{
              marginHorizontal: 12, marginTop: 8,
              backgroundColor: '#FEF3C7', borderColor: '#F59E0B', borderWidth: 1,
              borderRadius: 10, padding: 10,
              flexDirection: 'row', alignItems: 'center', gap: 8,
            }}
            data-testid="coverage-gap-banner"
          >
            <Ionicons name="warning-outline" size={18} color="#92400E" />
            <View style={{ flex: 1 }}>
              <Text style={{ color: '#78350F', fontWeight: '700', fontSize: 12 }}>
                Data coverage gap
              </Text>
              <Text style={{ color: '#78350F', fontSize: 11, marginTop: 2 }}>
                {coverageWarning.message}
              </Text>
            </View>
            <TouchableOpacity
              onPress={() => setCoverageDismissed(true)}
              data-testid="coverage-gap-dismiss"
              style={{ padding: 4 }}
            >
              <Ionicons name="close" size={16} color="#92400E" />
            </TouchableOpacity>
          </View>
        )}

        {/* Header */}
        <View style={s.header} data-testid="sales-header">
          <View style={s.headerRow}>
            <View>
              <Text style={s.headerTitle}>Sales Dashboard</Text>
              <Text style={s.headerSub}>{user?.display_name || user?.name}</Text>
            </View>
            {lastDateFmt && (
              <TouchableOpacity
                onPress={onRefresh}
                disabled={refreshing}
                style={[s.lastDateBadge, { flexDirection: 'row', alignItems: 'center' }]}
                data-testid="sales-refresh-btn"
                testID="sales-refresh-btn"
              >
                <Ionicons name={refreshing ? 'sync' : 'refresh'} size={12} color="#C04365" style={{ marginRight: 4 }} />
                <Text style={s.lastDateText}>{refreshing ? 'Refreshing…' : `Data till ${lastDateFmt}`}</Text>
              </TouchableOpacity>
            )}
            {/* v213.17 (19/05/2026): Dashboard-level Pivot View trigger.
                Opens a modal that re-aggregates ALL sales matching the
                current period+branch+article-type filters by any of 12
                dimensions (supplier, collection, gender, etc.) — answers
                'which supplier is killing this month' without the
                director having to drill into each purity. */}
            <TouchableOpacity
              onPress={() => setShowPivotModal(true)}
              style={{marginLeft:8,backgroundColor:'#7C3AED',paddingHorizontal:10,paddingVertical:6,borderRadius:14,flexDirection:'row',alignItems:'center',gap:4}}
              data-testid="open-pivot-modal-btn"
            >
              <Text style={{fontSize:10,color:'#fff',fontWeight:'700'}}>📊 Pivot</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Period: Custom | Month | Year */}
        <View style={s.periodRow} data-testid="period-selector">
          {(['custom','month','year'] as PeriodType[]).map(p => (
            <TouchableOpacity key={p} onPress={() => setPeriod(p)} style={[s.periodBtn, period===p && s.periodBtnActive]}>
              <Text style={[s.periodBtnText, period===p && s.periodBtnTextActive]}>
                {p==='custom'?'Custom':p==='month'?'Month':'Year'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Date Navigation */}
        {period === 'custom' && (
          <View style={s.customDateRow} data-testid="custom-date">
            <TouchableOpacity style={s.datePickerBtn} onPress={() => setShowFromCal(true)}>
              <Text style={s.dateInputLabel}>From</Text>
              <Text style={s.datePickerValue}>{toDisplay(fromDate) || 'Select date'}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={s.datePickerBtn} onPress={() => setShowToCal(true)}>
              <Text style={s.dateInputLabel}>To</Text>
              <Text style={s.datePickerValue}>{toDisplay(toDate) || 'Select date'}</Text>
            </TouchableOpacity>
          </View>
        )}
        {period === 'month' && (
          <View style={s.dateNav} data-testid="month-nav">
            <TouchableOpacity onPress={() => { if(month===1){setMonth(12);setYear(y=>y-1);}else setMonth(m=>m-1); }} style={s.navBtn}><Text style={s.navBtnText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.navLabel}>{MONTH_NAMES[month]} {year}</Text>
            <TouchableOpacity onPress={() => { if(month===12){setMonth(1);setYear(y=>y+1);}else setMonth(m=>m+1); }} style={s.navBtn}><Text style={s.navBtnText}>{'>'}</Text></TouchableOpacity>
          </View>
        )}
        {period === 'year' && (
          <View style={s.dateNav} data-testid="year-nav">
            <TouchableOpacity onPress={() => setYear(y=>y-1)} style={s.navBtn}><Text style={s.navBtnText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.navLabel}>{year}</Text>
            <TouchableOpacity onPress={() => setYear(y=>y+1)} style={s.navBtn}><Text style={s.navBtnText}>{'>'}</Text></TouchableOpacity>
          </View>
        )}

        {/* Multi-Select Filters */}
        <View style={s.filtersRow} data-testid="filters-row">
          <TouchableOpacity onPress={() => setShowBranchPicker(true)} style={s.filterChip}>
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedBranches.length ? `${selectedBranches.length} Branch${selectedBranches.length>1?'es':''}` : 'All Branches'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setShowArticlePicker(true)} style={s.filterChip}>
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedArticles.length ? `${selectedArticles.length} Article${selectedArticles.length>1?'s':''}` : 'All Articles'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setShowPurityPicker(true)} style={s.filterChip} data-testid="filter-chip-purity">
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedPurities.length
                ? selectedPurities.map(p => p.replace('K', 'kt')).join(', ')
                : 'All Purity'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          {(selectedBranches.length>0 || selectedArticles.length>0 || selectedPurities.length>0) && (
            <TouchableOpacity onPress={() => { setSelectedBranches([]); setSelectedArticles([]); setSelectedPurities([]); }} style={s.clearBtn}><Text style={s.clearBtnText}>Clear</Text></TouchableOpacity>
          )}
        </View>

        {error ? <Text style={s.errorText}>{error}</Text> : null}

        {/* Nishka Branch Target Heatmap — monthly/weekly/daily/weekday/weekend toggle */}
        <NishkaHeatmap
          year={year}
          month={period === 'month' ? month : (new Date().getMonth() + 1)}
          dateFrom={period === 'custom' ? fromDate : undefined}
          dateTo={period === 'custom' ? toDate : undefined}
        />

        {/* Yearly + MTD branch targets — Sales & GP achievement (matches user's "Year" tab intent) */}
        <BranchYearTargets
          year={year}
          month={period === 'month' ? month : (new Date().getMonth() + 1)}
          focus={period === 'year' ? 'ytd' : 'both'}
          dateFrom={period === 'custom' ? fromDate : undefined}
          dateTo={period === 'custom' ? toDate : undefined}
        />

        {/* KPI Row 1: Turnover */}
        <View style={s.kpiGrid} data-testid="kpi-row-turnover">
          <TouchableOpacity onPress={() => setActiveBreakdown('turnover')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-turnover">
            <KpiCard label="Turnover (Net)" value={`AED ${formatNum(kpi.turnover_net||0)}`} color="#2ecc71" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_turnover')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-avg-turnover">
            <KpiCard label="Avg Turnover" value={`AED ${formatNum(kpi.avg_turnover||0)}`} color="#2ecc71" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 2: Gold Weight */}
        <View style={s.kpiGrid} data-testid="kpi-row-gold">
          <TouchableOpacity onPress={() => setActiveBreakdown('gold_wt')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-gold-wt">
            <KpiCard label="Gold Gross Wt" value={`${kpi.total_gold_weight?.toFixed(3)||'0.000'} gm`} color="#D4A017" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_gold_wt')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-avg-gold-wt">
            <KpiCard label="Avg Gold Wt" value={`${(kpi.avg_weight||0).toFixed(1)} gm/day`} color="#D4A017" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 3: Studded */}
        <View style={s.kpiGrid} data-testid="kpi-row-studded">
          <TouchableOpacity onPress={() => setActiveBreakdown('studded')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-studded">
            <KpiCard label="Studded" value={`AED ${formatNum(kpi.diamond_silver_value||0)}`} color="#90CAF9" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_studded')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-avg-studded">
            <KpiCard label="Avg Studded" value={`AED ${formatNum(kpi.avg_studded||0)}`} color="#90CAF9" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 4: Profit */}
        <View style={s.kpiGrid} data-testid="kpi-row-profit">
          <TouchableOpacity onPress={() => setActiveBreakdown('profit')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-gross-profit">
            <KpiCard label="Gross Profit" value={`AED ${formatNum(kpi.gross_profit)}`} color={kpi.gross_profit>=0?'#2d6a4f':'#DC2626'} sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('profit_margin')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-profit-margin">
            <KpiCard label="Gross Margin" value={`${kpi.total_sales > 0 ? ((kpi.gross_profit/(kpi.total_sales||kpi.total_turnover))*100).toFixed(1) : '0.0'}%`} color="#a29bfe" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 5: Bills */}
        <View style={s.kpiGrid} data-testid="kpi-row-bills">
          <TouchableOpacity onPress={() => setActiveBreakdown('bills')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-total-bills">
            <KpiCard label="Total Bills" value={`${kpi.total_bills||0}`} color="#374151" sub={kpi.total_returns ? `${kpi.total_returns} returns excluded · Tap for breakdown` : 'Net of returns · Tap for breakdown'} fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_bills')} activeOpacity={0.7} style={{width:'48%' as any}} data-testid="kpi-avg-bills">
            <KpiCard label="Avg Bills" value={`${formatNum(kpi.avg_bills||0)}/day`} color="#374151" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* v212.0 (16/05/2026): Gold Making Discount tile + threshold alert banner.
            Shows the % of "Making Amt." waived from the price tag for GJW+GCGB
            combined. Tier-coloured: green ≤30%, amber 30-50%, red ≥50% (alert).
            Hidden entirely when the metric is not available for the period
            (i.e. data ingested before v212.0 importer change). */}
        {kpi?.gold_making_discount?.available && (
          <>
            {/* Threshold alert banner — only when the combined number breaches 50% */}
            {kpi.gold_making_discount.combined?.tier === 'red' && (
              <View style={s.gmdAlertBanner} data-testid="gmd-alert-banner">
                <Text style={s.gmdAlertText}>
                  ⚠ Gold Making Discount {kpi.gold_making_discount.combined?.discount_pct?.toFixed(1)}% — above 50% alert threshold
                </Text>
              </View>
            )}
            <View style={s.kpiGrid} data-testid="kpi-row-gold-discount">
              <TouchableOpacity
                onPress={() => setActiveBreakdown('gold_discount')}
                activeOpacity={0.7}
                style={{width:'100%' as any}}
                data-testid="kpi-gold-discount"
              >
                <KpiCard
                  label={`Gold Making Discount${kpi.gold_making_discount.combined?.tier === 'red' ? ' ⚠' : ''}`}
                  value={`${kpi.gold_making_discount.combined?.discount_pct?.toFixed(1) ?? '—'}%`}
                  color={
                    kpi.gold_making_discount.combined?.tier === 'red' ? '#B91C1C'
                    : kpi.gold_making_discount.combined?.tier === 'amber' ? '#B45309'
                    : '#15803D'
                  }
                  sub={`AED ${formatNum(kpi.gold_making_discount.combined?.discount_aed||0)} · Tap for branch + GJW/GCGB split`}
                  fullWidth
                />
              </TouchableOpacity>
            </View>
          </>
        )}

        {/* Daily Trend Chart */}
        {trendData?.daily?.length > 0 && (
          <View style={s.section}>
            <Text style={s.sectionTitle}>Daily Sales Trend</Text>
            <TrendChart data={trendData.daily}/>
          </View>
        )}

        {/* v212.3 (18/05/2026): Stock Velocity Radar entry-point tile.
            Tap → opens a 3-tab modal (Fading / Slow / Gems). Built without
            inventory data — pure sales-velocity analysis per supplier ×
            sub-brand × collection over the last 6 months. */}
        <View style={s.section}>
          <TouchableOpacity
            onPress={() => setShowVelocityRadar(true)}
            activeOpacity={0.85}
            style={{backgroundColor:'#1A1A2E',borderRadius:14,padding:16,flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}
            data-testid="open-velocity-radar"
          >
            <View style={{flex:1}}>
              <Text style={{color:'#F4E5A1',fontSize:11,fontWeight:'700',letterSpacing:0.8}}>STOCK VELOCITY RADAR</Text>
              <Text style={{color:'#FFFFFF',fontSize:14,fontWeight:'700',marginTop:4}}>Fading · Slow · Gems</Text>
              <Text style={{color:'#94A3B8',fontSize:11,marginTop:4}}>Supplier × Sub-Brand × Collection · 6-month trend</Text>
            </View>
            <Text style={{color:'#F4E5A1',fontSize:22,fontWeight:'700'}}>›</Text>
          </TouchableOpacity>
        </View>

        {/* Target vs Actual */}
        {targets?.items?.length > 0 && (
          <View style={s.section}>
            <View style={s.sectionHeader}>
              <Text style={s.sectionTitle}>Target vs Actual</Text>
              <View style={{flexDirection:'row',gap:4}}>
                <TouchableOpacity onPress={() => setTargetView('branch')} style={[s.tglBtn, targetView==='branch'&&s.tglBtnActive]} testID="target-view-branch-btn">
                  <Text style={[s.tglBtnText, targetView==='branch'&&s.tglBtnTextActive]}>Branch</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => setTargetView('salesperson')} style={[s.tglBtn, targetView==='salesperson'&&s.tglBtnActive]} testID="target-view-person-btn">
                  <Text style={[s.tglBtnText, targetView==='salesperson'&&s.tglBtnTextActive]}>Person</Text>
                </TouchableOpacity>
              </View>
            </View>
            {/* Branch view — flat ranked list (already grouped by branch by nature) */}
            {targetView === 'branch' && (
              <>
                {targets.items.filter((t:any) => t.type==='branch').map((t:any, i:number) => (
                  <TargetCard key={i} data={t} />
                ))}
                {targets.items.filter((t:any) => t.type==='branch').length === 0 && (
                  <Text style={s.tapHint}>No branch targets set for this period</Text>
                )}
              </>
            )}

            {/* Person view — branch filter chips + collapsible per-branch groups (v213.101) */}
            {targetView === 'salesperson' && (() => {
              const persons = targets.items.filter((t:any) => t.type==='salesperson');
              if (persons.length === 0) {
                return <Text style={s.tapHint}>No salesperson targets set for this period</Text>;
              }
              return (
                <TargetPersonView
                  persons={persons}
                  year={year}
                  month={period==='month' ? month : (new Date().getMonth() + 1)}
                  period={period}
                />
              );
            })()}
          </View>
        )}

        {/* My Performance */}
        {data?.my_data && (
          <View style={s.section}>
            <Text style={s.sectionTitle}>My Performance</Text>
            <View style={s.myCard} data-testid="my-performance">
              <View style={s.myCardHeader}>
                <Text style={s.myCardName}>{data.my_data.sales_person}</Text>
                <View style={s.rankBadge}><Text style={s.rankNum}>#{data.my_data.rank}</Text><Text style={s.rankOf}>of {data.total_salespeople}</Text></View>
              </View>
              <View style={s.myMetrics}>
                <MiniMetric label="Sales" value={`AED ${formatNum(data.my_data.total_sales)}`} color={Colors.primary}/>
                <MiniMetric label="Gross Profit" value={`AED ${formatNum(data.my_data.total_profit)}`} color="#2d6a4f"/>
                <MiniMetric label="Weight" value={`${data.my_data.total_gross_wt?.toFixed(1)} gm`} color="#D4A017"/>
                <MiniMetric label="Bills" value={`${data.my_data.total_bills}`} color="#374151"/>
              </View>

              {/* GP Target progress — the team is on GP-driven targets now,
                  so show the GP target with its achievement bar. Sales target
                  is included only when it is actually set (>0). */}
              {((data.my_data.gp_target_amount || 0) > 0 || (data.my_data.target_amount || 0) > 0) && (
                <View style={s.targetBlock} data-testid="my-target-block">
                  <Text style={s.targetBlockTitle}>
                    {MONTH_NAMES[data.my_data.target_month || month]} Target
                  </Text>
                  {(data.my_data.gp_target_amount || 0) > 0 && (
                    <TargetProgressRow
                      label="GP"
                      actual={data.my_data.total_profit || 0}
                      target={data.my_data.gp_target_amount || 0}
                      pct={data.my_data.gp_achievement_pct || 0}
                    />
                  )}
                  {(data.my_data.target_amount || 0) > 0 && (
                    <TargetProgressRow
                      label="Sales"
                      actual={data.my_data.total_sales || 0}
                      target={data.my_data.target_amount || 0}
                      pct={data.my_data.achievement_pct || 0}
                    />
                  )}
                </View>
              )}
              {(data.my_data.gp_target_amount || 0) === 0 && (data.my_data.target_amount || 0) === 0 && (
                <View style={s.targetEmpty} data-testid="my-target-empty">
                  <Text style={s.targetEmptyText}>
                    No target set for {MONTH_NAMES[data.my_data.target_month || month]} yet. Ask your director to set your GP target.
                  </Text>
                </View>
              )}

              {/* Incentive earned this period */}
              {data.my_data.incentive && (
                <View style={s.incentiveBlock} data-testid="my-incentive-block">
                  <View style={s.incentiveHeader}>
                    <Text style={s.incentiveTitle}>Incentive Earned</Text>
                    <DhValue
                      value={`AED ${formatNum(data.my_data.incentive.total_incentive || 0)}`}
                      style={s.incentiveTotal}
                    />
                  </View>
                  <View style={s.incentiveSlabRow}>
                    <Text style={s.incentiveSlabLabel}>Slab</Text>
                    <Text style={s.incentiveSlabValue}>
                      {(() => {
                        const slab = data.my_data.incentive.slab_applied || {};
                        const lo = slab.min_achievement ?? 0;
                        const hi = slab.max_achievement;
                        return hi == null ? `${lo}%+` : `${lo}%–${hi}%`;
                      })()}
                    </Text>
                    <Text style={s.incentiveSlabHint}>
                      ({(data.my_data.incentive.slab_applied?.gold_fills_per_gm ?? data.my_data.incentive.slab_applied?.gold_per_gm ?? 0)} AED/gm gold)
                    </Text>
                  </View>
                  <View style={s.incentiveBreak}>
                    {(data.my_data.incentive.gold_incentive || 0) > 0 && (
                      <Text style={s.incentiveBreakItem}>Gold: AED {formatNum(data.my_data.incentive.gold_incentive)}</Text>
                    )}
                    {(data.my_data.incentive.diamond_incentive || 0) > 0 && (
                      <Text style={s.incentiveBreakItem}>Diamond: AED {formatNum(data.my_data.incentive.diamond_incentive)}</Text>
                    )}
                    {(data.my_data.incentive.precious_incentive || 0) > 0 && (
                      <Text style={s.incentiveBreakItem}>Precious: AED {formatNum(data.my_data.incentive.precious_incentive)}</Text>
                    )}
                    {(data.my_data.incentive.uncut_incentive || 0) > 0 && (
                      <Text style={s.incentiveBreakItem}>Uncut: AED {formatNum(data.my_data.incentive.uncut_incentive)}</Text>
                    )}
                    {(data.my_data.incentive.bills_incentive || 0) > 0 && (
                      <Text style={s.incentiveBreakItem}>Bills: AED {formatNum(data.my_data.incentive.bills_incentive)}</Text>
                    )}
                  </View>
                </View>
              )}

              {/* Incentive forecast — friendly nudge showing the GP/sales
                  required to unlock the next slab. Hides when the user is
                  already at the top tier or when the next slab does not
                  improve their gold rate. */}
              {data.my_data.next_slab && (() => {
                const next = data.my_data.next_slab;
                const nextRate = next.gold_per_gm ?? next.gold_fills_per_gm ?? 0;
                const currRate = data.my_data.incentive?.slab_applied?.gold_per_gm
                  ?? data.my_data.incentive?.slab_applied?.gold_fills_per_gm
                  ?? 0;
                if (nextRate <= currRate) return null;
                return (
                  <IncentiveForecast my={data.my_data} avgBill={
                    (data.my_data.total_sales && data.my_data.total_bills)
                      ? (data.my_data.total_sales / data.my_data.total_bills)
                      : 0
                  } />
                );
              })()}
            </View>
          </View>
        )}

        {/* Article Breakdown */}
        {data?.article_breakdown?.length > 0 && (
          <View style={s.section}>
            <TouchableOpacity onPress={() => setExpandedSection(expandedSection==='articles'?null:'articles')}>
              <View style={s.sectionHeader}><Text style={s.sectionTitle}>By Article Type</Text><Text style={s.expandArrow}>{expandedSection==='articles'?'\u25B2':'\u25BC'}</Text></View>
            </TouchableOpacity>
            {expandedSection==='articles' ? data.article_breakdown.map((a:any) => (
              <View key={a.article_type} style={[s.breakdownRow, a.is_gold&&s.breakdownRowGold]}>
                <View style={{flex:1}}><Text style={s.breakdownLabel}>{a.label}</Text><Text style={s.breakdownSub}>{a.bills} bills | {a.gross_wt.toFixed(1)} gm</Text></View>
                <View style={{alignItems:'flex-end'}}><DhValue value={`AED ${formatNum(a.sales_amount)}`} style={s.breakdownValue} /><Text style={[s.breakdownProfit,{color:a.profit>=0?'#2d6a4f':'#DC2626'}]}>GP: {formatNum(a.profit)}</Text></View>
              </View>
            )) : <Text style={s.tapHint}>{data.article_breakdown.length} article types - Tap to expand</Text>}
          </View>
        )}

        {/* Branch Breakdown */}
        {canDrillDown && data?.branch_breakdown?.length > 0 && (
          <View style={s.section}>
            <Text style={s.sectionTitle}>{data.access==='full'?'All Branches':data.access==='director'?'Your Stores':'Your Branch'}</Text>
            {data.branch_breakdown.map((b:any) => <BranchCard key={b.branch} data={b}/>)}
          </View>
        )}

        {/* Salesperson Rankings */}
        {canDrillDown && data?.salespeople?.length > 0 && (
          <View style={s.section}>
            <View style={s.sectionHeader}><Text style={s.sectionTitle}>Top Performers</Text></View>
            {data.salespeople.slice(0, rankingsLimit).map((sp:any) => (
              <RankRow key={sp.sales_person} data={sp} isMe={sp.sales_person===data?.my_data?.sales_person}/>
            ))}
            {rankingsLimit < data.salespeople.length && (
              <TouchableOpacity onPress={() => setRankingsLimit(prev => Math.min(prev + 10, data.salespeople.length))} style={s.loadMoreBtn}>
                <Text style={s.loadMoreText}>+{data.salespeople.length - rankingsLimit} more - Tap to load more</Text>
              </TouchableOpacity>
            )}
            {rankingsLimit > 5 && (
              <TouchableOpacity onPress={() => setRankingsLimit(5)} style={s.loadMoreBtn}>
                <Text style={[s.loadMoreText, {color: '#888'}]}>Show less</Text>
              </TouchableOpacity>
            )}
          </View>
        )}

        {/* Empty State */}
        {!data?.article_breakdown?.length && !data?.my_data && !error && (
          <View style={s.emptyCard} data-testid="no-data">
            <Text style={s.emptyTitle}>No Sales Data</Text>
            <Text style={s.emptyText}>No sales data available for the selected period. Data is uploaded via the Admin Portal.</Text>
          </View>
        )}

        <View style={{height:40}}/>
      </ScrollView>

      {/* Generic Breakdown Modal */}
      {(() => {
        // Compute correct date_to for month period:
        //   = min(last_data_date, last_day_of_month) for current month
        //   = last_day_of_month for past months
        const lastDataDate: string = data?.last_data_date || '';
        const computeMonthEnd = (y: number, m: number): string => {
          const lastDay = new Date(y, m, 0).getDate();   // m is 1-12, Date(y,m,0) gives last day
          const monthEnd = `${y}-${String(m).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`;
          if (lastDataDate && lastDataDate < monthEnd) return lastDataDate;
          return monthEnd;
        };
        const monthDateTo = period === 'month' ? computeMonthEnd(year, month) : undefined;
        return (
          <BreakdownModal
            activeType={activeBreakdown}
            kpi={kpi}
            onClose={() => setActiveBreakdown(null)}
            filterParams={{
              employee_id: user?.employee_id,
              period,
              year,
              month: period === 'month' ? month : undefined,
              from_date: period === 'custom' ? fromDate : undefined,
              to_date: period === 'custom' ? toDate : undefined,
              branch: selectedBranches.length ? selectedBranches.join(',') : undefined,
              // v211.6 (16/05/2026): propagate the article filter into the modal so
              // breakdown drill-downs AND the PDF export honour it. Was previously
              // missing — selecting an article narrowed the on-screen totals but
              // the downloaded PDF still showed ALL articles (P0 privacy/accuracy bug).
              article_type: selectedArticles.length ? selectedArticles.join(',') : undefined,
              // v213.66 — propagate purity filter to breakdown modal + PDF export
              purity: selectedPurities.length ? selectedPurities.join(',') : undefined,
            }}
            periodInfo={{
              label: period === 'month' ? `${MONTH_NAMES[month]} ${year}` : period === 'year' ? `${year}` : 'Custom',
              date_from: period === 'custom' ? fromDate : period === 'month' ? `${year}-${String(month).padStart(2, '0')}-01` : period === 'year' ? `${year}-01-01` : undefined,
              date_to: period === 'custom' ? toDate : period === 'month' ? monthDateTo : period === 'year' ? `${year}-12-31` : undefined,
            }}
            dashboardData={data}
          />
        );
      })()}

      {/* v212.3 (18/05/2026): Stock Velocity Radar modal — 3 tabs powered
          by /v2/stock-velocity-radar. Renders zero-state when a tier is
          empty so empty months don't read as "broken". */}
      <Modal visible={showVelocityRadar} animationType="slide" onRequestClose={() => setShowVelocityRadar(false)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="velocity-radar-modal">
          <View style={{paddingTop:Platform.OS==='ios'?50:24,paddingHorizontal:16,paddingBottom:10,borderBottomWidth:1,borderBottomColor:'#F1F5F9'}}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <View style={{flex:1}}>
                <Text style={{color:'#F4E5A1',fontSize:11,fontWeight:'700',letterSpacing:0.8,color:'#7E1B27'}}>STOCK VELOCITY RADAR</Text>
                <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700',marginTop:2}}>
                  {radarData?.window?.from || ''} → {radarData?.window?.to || ''}
                </Text>
                {/* v213.85/86 — Surface the active branch / article / purity
                    filter so leadership knows the radar is scoped to their
                    dashboard selection. */}
                {(
                  (Array.isArray(radarData?.branches) && radarData.branches.length > 0) ||
                  (Array.isArray(radarData?.purities) && radarData.purities.length > 0) ||
                  (Array.isArray(radarData?.article_types) && radarData.article_types.length > 0 &&
                   selectedArticles.length > 0)
                ) && (
                  <Text
                    style={{color:'#7E1B27',fontSize:11,fontWeight:'600',marginTop:2}}
                    data-testid="velocity-radar-branch-scope"
                  >
                    {Array.isArray(radarData?.branches) && radarData.branches.length > 0 ? `📍 ${radarData.branches.join(' · ')}` : ''}
                    {selectedArticles.length > 0 ? `${(radarData?.branches?.length || 0) ? ' · ' : ''}🏷 ${selectedArticles.join(' · ')}` : ''}
                    {Array.isArray(radarData?.purities) && radarData.purities.length > 0 ? ` · 💎 ${radarData.purities.join(' · ')}` : ''}
                  </Text>
                )}
              </View>
              <View style={{flexDirection:'row',alignItems:'center',gap:8}}>
                {/* v213.87 — Save current filter combo as a named view */}
                <TouchableOpacity
                  onPress={() => setShowSaveDialog(true)}
                  style={{paddingHorizontal:10,paddingVertical:6,borderRadius:14,backgroundColor:'#F4E5A1',borderWidth:1,borderColor:'#C9A227'}}
                  data-testid="velocity-radar-save-view"
                >
                  <Text style={{color:'#7E1B27',fontSize:12,fontWeight:'700'}}>💾 Save</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => setShowVelocityRadar(false)} data-testid="velocity-radar-close">
                  <Text style={{color:'#7E1B27',fontSize:14,fontWeight:'700'}}>Close</Text>
                </TouchableOpacity>
              </View>
            </View>
            {/* v213.87 — Saved-view chip strip. One-tap restore. */}
            {savedViews.length > 0 && (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                style={{marginTop:10}}
                contentContainerStyle={{gap:6,paddingRight:10}}
                data-testid="velocity-radar-saved-views"
              >
                {savedViews.map((v: any) => (
                  <View
                    key={v.id}
                    style={{flexDirection:'row',alignItems:'center',paddingHorizontal:10,paddingVertical:5,borderRadius:14,backgroundColor:'#FFF',borderWidth:1,borderColor:'#E5E7EB'}}
                  >
                    <TouchableOpacity
                      onPress={() => applySavedView(v)}
                      data-testid={`velocity-radar-saved-view-${v.id}`}
                    >
                      <Text style={{color:'#1F2937',fontSize:12,fontWeight:'600'}}>📌 {v.name}</Text>
                    </TouchableOpacity>
                    {/* v213.88 — Share-view action */}
                    <TouchableOpacity
                      onPress={() => shareSavedView(v)}
                      style={{marginLeft:6}}
                      data-testid={`velocity-radar-share-view-${v.id}`}
                    >
                      <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>📤</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      onPress={() => Alert.alert('Delete view?', `Remove "${v.name}"?`, [
                        {text:'Cancel', style:'cancel'},
                        {text:'Delete', style:'destructive', onPress: () => deleteSavedView(v.id)},
                      ])}
                      style={{marginLeft:6}}
                    >
                      <Text style={{color:'#9CA3AF',fontSize:11,fontWeight:'700'}}>✕</Text>
                    </TouchableOpacity>
                  </View>
                ))}
              </ScrollView>
            )}
            {/* Tab strip */}
            <View style={{flexDirection:'row',marginTop:12,gap:8}}>
              {(['fading','slow','gem'] as const).map(t => {
                const active = radarTab === t;
                const count = radarData?.[t]?.length || 0;
                const colors = {fading:'#B91C1C',slow:'#B45309',gem:'#15803D'};
                const labels = {fading:'🔴 Fading',slow:'🟡 Slow',gem:'🟢 Gems'};
                return (
                  <TouchableOpacity
                    key={t}
                    onPress={() => setRadarTab(t)}
                    style={{
                      flex:1, paddingVertical:10, alignItems:'center',
                      borderRadius:8,
                      backgroundColor: active ? colors[t] : '#F1F5F9',
                    }}
                    data-testid={`velocity-tab-${t}`}
                  >
                    <Text style={{fontSize:12,fontWeight:'700',color: active ? '#FFFFFF' : '#475569'}}>{labels[t]} ({count})</Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            {/* Tier explainer — one line under the tabs */}
            <Text style={{fontSize:11,color:'#6B7280',marginTop:8,lineHeight:14}}>
              {radarTab === 'fading'  && '🔴 Was selling well (≥20 pcs/mo) but recent 3-mo dropped to <50% of prior avg — possible re-order pause candidate.'}
              {radarTab === 'slow'    && '🟡 Never broke through (max single-month pcs <10) — return / exchange negotiation candidates.'}
              {radarTab === 'gem'     && '🟢 Rising star — recent 3-mo avg ≥1.5× prior avg — worth re-ordering more aggressively.'}
            </Text>
          </View>
          {radarLoading ? (
            <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
              <ActivityIndicator size="large" color="#7E1B27" />
              <Text style={{marginTop:10,color:'#64748B'}}>Computing velocity…</Text>
            </View>
          ) : radarData?.error ? (
            <Text style={{textAlign:'center',color:'#B91C1C',marginTop:20}}>{radarData.error}</Text>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:10}}>
              {(radarData?.[radarTab] || []).map((r: any, i: number) => {
                const tierColor = radarTab === 'fading' ? '#B91C1C' : radarTab === 'slow' ? '#B45309' : '#15803D';
                const arrow = radarTab === 'fading' ? '▼' : radarTab === 'gem' ? '▲' : '·';
                return (
                  <TouchableOpacity
                    key={i}
                    onPress={() => setRadarDrill(r)}
                    activeOpacity={0.7}
                    style={{backgroundColor:'#FFFFFF',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6',borderLeftWidth:4,borderLeftColor:tierColor}}
                    data-testid={`velocity-row-${radarTab}-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <View style={{flex:1}}>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}} numberOfLines={2}>{r.supplier}</Text>
                        <Text style={{fontSize:11,color:'#64748B',marginTop:2}}>
                          {r.sub_brand} · {r.collection}
                        </Text>
                      </View>
                      <View style={{alignItems:'flex-end',marginLeft:10}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:tierColor}}>
                          {arrow} {r.trend_pct >= 0 ? '+' : ''}{r.trend_pct.toFixed(0)}%
                        </Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:2}}>Tap for categories ›</Text>
                      </View>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8,paddingTop:8,borderTopWidth:1,borderTopColor:'#F1F5F9'}}>
                      <View>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>Prior 3-mo avg</Text>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',marginTop:1}}>{r.prior_avg_pcs.toFixed(1)} pcs/mo</Text>
                      </View>
                      <View style={{alignItems:'center'}}>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>Recent 3-mo avg</Text>
                        <Text style={{fontSize:12,fontWeight:'700',color:tierColor,marginTop:1}}>{r.recent_avg_pcs.toFixed(1)} pcs/mo</Text>
                      </View>
                      <View style={{alignItems:'flex-end'}}>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>6-mo total</Text>
                        <DhValue value={`${r.total_pcs} pcs · AED ${formatNum(r.total_amount)}`} style={{fontSize:11,fontWeight:'700',color:'#1565C0',marginTop:1}} />
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {(radarData?.[radarTab] || []).length === 0 && (
                <View style={{padding:30,alignItems:'center'}}>
                  <Text style={{fontSize:36,marginBottom:10}}>🔍</Text>
                  <Text style={{fontSize:13,fontWeight:'700',color:'#475569',textAlign:'center'}}>
                    No {radarTab === 'fading' ? 'fading combos' : radarTab === 'gem' ? 'rising stars' : 'slow movers'} found.
                  </Text>
                  <Text style={{fontSize:11,color:'#94A3B8',marginTop:6,textAlign:'center',lineHeight:16}}>
                    {radarTab !== 'slow'
                      ? "Needs ≥3 months of supplier-tagged sales history.\nRun the backfill script for older months to populate trend data."
                      : "No combinations matched the slow-mover criteria for this period."}
                  </Text>
                </View>
              )}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>

      {/* v213.87 — Save-view dialog. Lets the user name the current
          filter combo and persist it as a one-tap restore chip. */}
      <Modal visible={showSaveDialog} animationType="fade" transparent onRequestClose={() => setShowSaveDialog(false)}>
        <TouchableOpacity
          activeOpacity={1}
          onPress={() => setShowSaveDialog(false)}
          style={{flex:1,backgroundColor:'rgba(0,0,0,0.45)',justifyContent:'center',alignItems:'center',padding:20}}
        >
          <TouchableOpacity
            activeOpacity={1}
            style={{backgroundColor:'#FFF',borderRadius:14,padding:18,width:'100%',maxWidth:380,gap:12}}
            data-testid="velocity-radar-save-dialog"
          >
            <Text style={{color:'#1A1A2E',fontSize:16,fontWeight:'700'}}>💾 Save this view</Text>
            <Text style={{color:'#6B7280',fontSize:12}}>
              Give this filter combo a name so you can one-tap restore it later.
            </Text>
            <View style={{padding:10,borderRadius:8,backgroundColor:'#F9FAFB',borderWidth:1,borderColor:'#E5E7EB',gap:4}}>
              {selectedBranches.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>📍 {selectedBranches.join(', ')}</Text>}
              {selectedArticles.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>🏷 {selectedArticles.join(', ')}</Text>}
              {selectedPurities.length > 0 && <Text style={{fontSize:11,color:'#374151'}}>💎 {selectedPurities.join(', ')}</Text>}
              {period === 'custom' && fromDate && toDate && (
                <Text style={{fontSize:11,color:'#374151'}}>🗓 {fromDate} → {toDate}</Text>
              )}
              {(selectedBranches.length+selectedArticles.length+selectedPurities.length===0 && period !== 'custom') && (
                <Text style={{fontSize:11,color:'#9CA3AF',fontStyle:'italic'}}>No filters active — will save the default view.</Text>
              )}
            </View>
            <TextInput
              value={saveViewName}
              onChangeText={setSaveViewName}
              placeholder='e.g. "Karama 22K Gold Jewellery"'
              placeholderTextColor="#9CA3AF"
              style={{borderWidth:1,borderColor:'#D1D5DB',borderRadius:8,padding:10,fontSize:14,color:'#1F2937'}}
              maxLength={80}
              data-testid="velocity-radar-save-name-input"
              autoFocus
            />
            <View style={{flexDirection:'row',justifyContent:'flex-end',gap:8}}>
              <TouchableOpacity
                onPress={() => { setShowSaveDialog(false); setSaveViewName(''); }}
                style={{paddingHorizontal:14,paddingVertical:8,borderRadius:8}}
                data-testid="velocity-radar-save-cancel"
              >
                <Text style={{color:'#6B7280',fontSize:14,fontWeight:'600'}}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={saveCurrentView}
                style={{paddingHorizontal:14,paddingVertical:8,borderRadius:8,backgroundColor:'#7E1B27'}}
                data-testid="velocity-radar-save-confirm"
              >
                <Text style={{color:'#FFF',fontSize:14,fontWeight:'700'}}>Save</Text>
              </TouchableOpacity>
            </View>
          </TouchableOpacity>
        </TouchableOpacity>
      </Modal>

      {/*
        v213.35 (19/05/2026) — Velocity Radar drill modal.
        v213.37 (20/05/2026) — Now HIERARCHICAL. The user starts at
        Product-level (which products did this fading supplier sell?),
        and each tap drills one level deeper:
          Level-1 Products → Level-2 Category → Level-3 Sub-Category
                          → Level-4 Collection (leaf, no further tap).
        A breadcrumb at the top of the modal shows the drill path and
        the back chevron pops one level (it only dismisses the modal
        when the stack is empty). Each row carries its own sparkline so
        the same fade pattern is visible at every level.
      */}
      <Modal visible={!!radarDrill} animationType="slide" onRequestClose={() => setRadarDrill(null)} transparent={false}>
        {(() => {
          const r = radarDrill || {};
          const tierColor = r.tier === 'fading' ? '#B91C1C' : r.tier === 'slow' ? '#B45309' : '#15803D';
          const arrow = r.tier === 'fading' ? '▼' : r.tier === 'gem' ? '▲' : '·';
          const d = radarDrillData;
          // Heading + section label per drill depth
          const LEVEL_LABELS: Record<string, string> = {
            product: 'Products sold',
            category: 'Categories',
            sub_category: 'Sub-categories',
            collection_drill: 'Collections',
          };
          const sectionLabel = LEVEL_LABELS[d?.breakdown_by || 'product'] || 'Products sold';
          const isLeaf = (d?.breakdown_by === 'collection_drill');
          // Back chevron either pops a stack frame or — at root — dismisses the modal
          const goBack = () => {
            if (radarDrillStack.length > 0) {
              setRadarDrillStack(prev => prev.slice(0, -1));
            } else {
              setRadarDrill(null);
            }
          };
          const closeAll = () => setRadarDrill(null);
          // Drill one level deeper when a row is tapped (no-op at the leaf)
          const drillInto = (g: any) => {
            if (isLeaf) return;
            setRadarDrillStack(prev => [
              ...prev,
              {breakdown_by: d.breakdown_by, label: g.label},
            ]);
          };
          // Breadcrumb text: supplier › 22 KARAT CHAIN › GOLD JEWELLERY › ...
          const breadcrumbs = [r.supplier, ...radarDrillStack.map(s => s.label)];
          return (
            <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="velocity-drill-modal">
              <View style={{paddingTop:Platform.OS==='ios'?50:24,paddingHorizontal:16,paddingBottom:12,backgroundColor:'#FAF7F2',borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
                <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
                  <TouchableOpacity onPress={goBack} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid="velocity-drill-back">
                    <Text style={{color:'#1565C0',fontSize:24,marginRight:6}}>‹</Text>
                    <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700',flex:1}} numberOfLines={1}>
                      {radarDrillStack.length === 0
                        ? r.supplier
                        : (radarDrillStack[radarDrillStack.length - 1]?.label || r.supplier)}
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity onPress={closeAll} data-testid="velocity-drill-close">
                    <Text style={{color:'#7E1B27',fontSize:13,fontWeight:'700'}}>Close</Text>
                  </TouchableOpacity>
                </View>
                {/* Breadcrumb trail — supplier › product › category › ...
                    so the user always knows exactly where in the drill they are. */}
                <Text style={{fontSize:11,color:'#64748B',marginTop:4,marginLeft:30}} numberOfLines={2}>
                  {breadcrumbs.join(' › ')}
                </Text>
                {radarDrillStack.length === 0 && (
                  // Tier strip only at root — once the user has drilled into
                  // a product, the parent's trend % no longer applies to the
                  // narrower slice they're now looking at.
                  <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginTop:10,paddingTop:10,borderTopWidth:1,borderTopColor:'#E5E7EB'}}>
                    <View>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Prior 3-mo</Text>
                      <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E'}}>{(r.prior_avg_pcs||0).toFixed(1)} pcs/mo</Text>
                    </View>
                    <View style={{alignItems:'center'}}>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Trend</Text>
                      <Text style={{fontSize:14,fontWeight:'800',color:tierColor}}>{arrow} {(r.trend_pct||0) >= 0 ? '+' : ''}{(r.trend_pct||0).toFixed(0)}%</Text>
                    </View>
                    <View style={{alignItems:'flex-end'}}>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Recent 3-mo</Text>
                      <Text style={{fontSize:13,fontWeight:'700',color:tierColor}}>{(r.recent_avg_pcs||0).toFixed(1)} pcs/mo</Text>
                    </View>
                  </View>
                )}
              </View>

              {radarDrillLoading ? (
                <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
                  <ActivityIndicator size="large" color="#7E1B27" />
                  <Text style={{marginTop:10,color:'#64748B',fontSize:12}}>Loading {sectionLabel.toLowerCase()}…</Text>
                </View>
              ) : d?.error ? (
                <View style={{padding:30,alignItems:'center'}}>
                  <Text style={{fontSize:13,color:'#B91C1C',textAlign:'center'}}>{d.error}</Text>
                </View>
              ) : !d ? null : (
                <ScrollView style={{flex:1}} contentContainerStyle={{padding:12}}>
                  {/* Totals strip — scoped to whatever filters are currently
                      applied, so the numbers shrink as the user drills. */}
                  <View style={{flexDirection:'row',gap:8,marginBottom:12}}>
                    <SummaryCard color="#2E7D32" label="ITEMS" value={(d.totals?.items||0).toLocaleString()} />
                    <SummaryCard color="#1A1A2E" label="PIECES" value={(d.totals?.pcs||0).toLocaleString()} />
                    <SummaryCard color="#1565C0" label="AMOUNT (AED)" value={formatNum(d.totals?.amount||0)} />
                    <SummaryCard color="#7E1B27" label={sectionLabel.split(' ')[0].toUpperCase()} value={String(d.totals?.group_count||0)} />
                  </View>

                  {/* Window label */}
                  <Text style={{fontSize:11,color:'#64748B',marginBottom:8,marginLeft:2}}>
                    Window: {d.window?.from} → {d.window?.to}
                  </Text>

                  {/* Section heading + drill-down hint */}
                  <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'baseline',marginBottom:8,marginLeft:2}}>
                    <Text style={{fontSize:13,fontWeight:'800',color:'#1A1A2E'}}>{sectionLabel}</Text>
                    {!isLeaf && (
                      <Text style={{fontSize:10,color:'#94A3B8'}}>Tap a row to drill deeper ›</Text>
                    )}
                  </View>

                  {(d.groups||[]).length === 0 ? (
                    <View style={{padding:20,alignItems:'center'}}>
                      <Text style={{fontSize:12,color:'#94A3B8'}}>No {sectionLabel.toLowerCase()} for this scope.</Text>
                    </View>
                  ) : (
                    (d.groups||[]).map((g: any, i: number) => {
                      // Each row uses a TouchableOpacity except at the leaf
                      // (collection level) where there's nothing deeper to
                      // drill into — passive View avoids the misleading
                      // tap-affordance shadow.
                      const RowComp: any = isLeaf ? View : TouchableOpacity;
                      const rowProps = isLeaf ? {} : {onPress: () => drillInto(g), activeOpacity: 0.7};
                      return (
                        <RowComp
                          key={`${d.breakdown_by}-${g.label}-${i}`}
                          {...rowProps}
                          style={{backgroundColor:'#FFFFFF',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6',borderLeftWidth:3,borderLeftColor:'#1565C0'}}
                          data-testid={`velocity-drill-row-${i}`}
                        >
                          <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                            <View style={{flex:1,marginRight:8}}>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}} numberOfLines={1}>{g.label}</Text>
                              {g.secondary_label && (
                                <Text style={{fontSize:11,color:'#64748B',marginTop:1}} numberOfLines={1}>{g.secondary_label}</Text>
                              )}
                            </View>
                            {/* Per-row 6-mo pcs sparkline — same tier colour as
                                the parent supplier so the fade pattern stays
                                visible at every drill level. */}
                            <View style={{marginRight:8,justifyContent:'center'}}>
                              <MiniSparkline series={g.monthly} color={tierColor} />
                            </View>
                            <View style={{alignItems:'flex-end'}}>
                              <Text style={{fontSize:13,fontWeight:'800',color:'#1565C0'}}>{g.share_pct.toFixed(1)}%</Text>
                              <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>of total {isLeaf ? 'sales' : 'pieces'}</Text>
                            </View>
                          </View>
                          <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8,paddingTop:8,borderTopWidth:1,borderTopColor:'#F1F5F9'}}>
                            <View>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Items</Text>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}}>{g.items.toLocaleString()}</Text>
                            </View>
                            <View style={{alignItems:'center'}}>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Pieces</Text>
                              <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E'}}>{g.pcs.toLocaleString()}</Text>
                            </View>
                            <View style={{alignItems:'flex-end'}}>
                              <Text style={{fontSize:10,color:'#94A3B8'}}>Amount</Text>
                              <DhValue value={formatNum(g.amount)} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                            </View>
                          </View>
                        </RowComp>
                      );
                    })
                  )}
                  <View style={{height:40}}/>
                </ScrollView>
              )}
            </View>
          );
        })()}
      </Modal>

      {/* Multi-Select Branch Picker */}
      <MultiPicker
        visible={showBranchPicker}
        onClose={() => setShowBranchPicker(false)}
        title="Select Branches"
        options={(data?.available_branches||[]).map((b:string) => ({key:b, label:b}))}
        selected={selectedBranches}
        onDone={(v) => { setSelectedBranches(v); setShowBranchPicker(false); }}
      />

      {/* Multi-Select Article Picker */}
      <MultiPicker
        visible={showArticlePicker}
        onClose={() => setShowArticlePicker(false)}
        title="Select Article Types"
        options={(data?.available_articles||[]).map((a:any) => ({key:a.key, label:a.label}))}
        selected={selectedArticles}
        onDone={(v) => { setSelectedArticles(v); setShowArticlePicker(false); }}
      />

      {/* v213.66 — Multi-Select Purity Picker (14kt / 18kt / 22kt / 24kt).
          Static option list — purity is a fixed karat ladder, not driven
          by uploaded data. */}
      <MultiPicker
        visible={showPurityPicker}
        onClose={() => setShowPurityPicker(false)}
        title="Select Purity"
        options={[
          { key: '14K', label: '14kt' },
          { key: '18K', label: '18kt' },
          { key: '22K', label: '22kt' },
          { key: '24K', label: '24kt' },
        ]}
        selected={selectedPurities}
        onDone={(v) => { setSelectedPurities(v); setShowPurityPicker(false); }}
      />

      {/* Calendar Picker - From */}
      <CalendarPicker
        visible={showFromCal}
        onClose={() => setShowFromCal(false)}
        title="Select From Date"
        selectedDate={fromDate}
        onSelect={(d) => { setFromDate(d); setShowFromCal(false); }}
      />

      {/* Calendar Picker - To */}
      <CalendarPicker
        visible={showToCal}
        onClose={() => setShowToCal(false)}
        title="Select To Date"
        selectedDate={toDate}
        onSelect={(d) => { setToDate(d); setShowToCal(false); }}
      />
      {/* v213.17 (19/05/2026): Dashboard-level Pivot View modal. */}
      <Modal visible={showPivotModal} animationType="slide" onRequestClose={() => setShowPivotModal(false)} transparent={false}>
        <SafeAreaView style={{flex:1,backgroundColor:'#F5F5F0'}}>
          {/* Header */}
          <View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between',padding:14,backgroundColor:'#7C3AED'}}>
            <Text style={{fontSize:16,fontWeight:'700',color:'#fff'}} data-testid="pivot-modal-title">📊 Pivot View</Text>
            <TouchableOpacity onPress={() => setShowPivotModal(false)} data-testid="pivot-modal-close" hitSlop={{top:8,bottom:8,left:8,right:8}}>
              <Text style={{fontSize:20,color:'#fff',fontWeight:'700'}}>×</Text>
            </TouchableOpacity>
          </View>

          {/* Toolkit row 1 — Dimension selector */}
          <View style={{padding:12,backgroundColor:'#fff',borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
            <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginBottom:6}}>GROUP BY</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{gap:6}}>
              {([
                ['supplier_name','Supplier'],
                ['collection','Collection'],
                ['sub_brand','Sub-Brand'],
                ['category','Category'],
                ['sub_category','Sub-Category'],
                ['gender','Gender'],
                ['metal_color','Metal Color'],
                ['purity','Purity'],
                ['branch','Branch'],
                ['article_type','Article Type'],
                ['employee','Employee'],
                ['product','Product'],
              ] as const).map(([key, label]) => {
                const isActive = pivotDim === key;
                return (
                  <TouchableOpacity
                    key={key}
                    onPress={() => setPivotDim(key)}
                    style={{
                      paddingHorizontal:12,paddingVertical:6,borderRadius:14,
                      backgroundColor:isActive?'#7C3AED':'#F1F5F9',
                      borderWidth:1,borderColor:isActive?'#7C3AED':'#E5E7EB',
                    }}
                    data-testid={`pivot-dim-${key}`}
                  >
                    <Text style={{fontSize:11,fontWeight:'700',color:isActive?'#fff':'#475569'}}>{label}</Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>
          </View>

          {/* Toolkit row 2 — Search + Sort + Download */}
          <View style={{padding:10,backgroundColor:'#fff',borderBottomWidth:1,borderBottomColor:'#E5E7EB',gap:8}}>
            {canExport && (
            <View style={{flexDirection:'row',gap:6}}>
              <TouchableOpacity
                onPress={() => handlePivotDownload('pdf')}
                disabled={!!pivotDownloading}
                style={{flex:1,backgroundColor:pivotDownloading==='pdf'?'#94A3B8':'#C04365',paddingVertical:9,borderRadius:8,alignItems:'center'}}
                data-testid="pivot-export-pdf-btn"
              >
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {pivotDownloading==='pdf' ? `Generating... ${pivotElapsed}s` : '↓ Download PDF'}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => handlePivotDownload('excel')}
                disabled={!!pivotDownloading}
                style={{flex:1,backgroundColor:pivotDownloading==='excel'?'#94A3B8':'#15803D',paddingVertical:9,borderRadius:8,alignItems:'center'}}
                data-testid="pivot-export-excel-btn"
              >
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {pivotDownloading==='excel' ? `Generating... ${pivotElapsed}s` : '↓ Download Excel'}
                </Text>
              </TouchableOpacity>
            </View>
            )}
            <TextInput
              value={pivotSearch}
              onChangeText={setPivotSearch}
              placeholder="🔍 Filter rows by name…"
              placeholderTextColor="#94A3B8"
              style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
              data-testid="pivot-search-input"
              autoCorrect={false}
              autoCapitalize="characters"
            />
            <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
              <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
              {([
                ['amount', 'Amount'],
                ['weight', 'Weight'],
                ['items', 'Items'],
                ['name', 'Name'],
              ] as const).map(([key, label]) => {
                const isActive = pivotSort === key;
                return (
                  <TouchableOpacity
                    key={key}
                    onPress={() => {
                      if (isActive) {
                        setPivotSortDir(d => d === 'desc' ? 'asc' : 'desc');
                      } else {
                        setPivotSort(key);
                        setPivotSortDir(key === 'name' ? 'asc' : 'desc');
                      }
                    }}
                    style={{
                      paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                      backgroundColor:isActive?'#1A1A2E':'#fff',
                      borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                    }}
                    data-testid={`pivot-sort-${key}`}
                  >
                    <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                      {label}{isActive ? (pivotSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          </View>

          {/* Pivot data list */}
          {pivotLoading ? (
            <ActivityIndicator size="large" color="#7C3AED" style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1}} contentContainerStyle={{padding:12}}>
              {(() => {
                const rows = (pivotData?.rows || []).slice();
                const q = pivotSearch.trim().toUpperCase();
                let list = q ? rows.filter((r:any) => String(r.key||'').toUpperCase().includes(q)) : rows;
                const sortKey = {amount:'net_amount', weight:'gross_wt', items:'items', name:'key'}[pivotSort] || 'net_amount';
                list = list.sort((a:any, b:any) => {
                  const va = a[sortKey], vb = b[sortKey];
                  if (typeof va === 'string' || typeof vb === 'string') return (pivotSortDir==='asc'?1:-1) * String(va||'').localeCompare(String(vb||''));
                  return (pivotSortDir==='asc'?1:-1) * (((vb||0) - (va||0)));
                });
                if (!list.length) return <Text style={{textAlign:'center',color:'#94A3B8',marginTop:30,fontSize:12}}>{q ? `No rows match "${pivotSearch}"` : 'No data for this pivot.'}</Text>;
                const totals = pivotData?.totals || {};
                return (
                  <>
                    {/* Totals strip */}
                    <View style={{flexDirection:'row',justifyContent:'space-around',backgroundColor:'#fff',padding:12,borderRadius:10,marginBottom:10,borderWidth:1,borderColor:'#E5E7EB'}}>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Rows</Text><Text style={{fontSize:14,fontWeight:'700',color:'#7C3AED'}}>{list.length}</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Items</Text><Text style={{fontSize:14,fontWeight:'700',color:'#2E7D32'}}>{(totals.items||0).toLocaleString()}</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Weight</Text><Text style={{fontSize:14,fontWeight:'700',color:'#D4A017'}}>{(totals.gross_wt||0).toLocaleString(undefined,{maximumFractionDigits:3})} g</Text></View>
                      <View><Text style={{fontSize:10,color:'#64748B'}}>Amount</Text><Text style={{fontSize:14,fontWeight:'700',color:'#1565C0'}}>AED {(totals.net_amount||0).toLocaleString(undefined,{maximumFractionDigits:0})}</Text></View>
                    </View>
                    {/* Rows */}
                    {list.map((r:any, i:number) => (
                      <View key={i} style={{backgroundColor:'#fff',borderRadius:8,padding:12,marginBottom:6,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`pivot-row-${i}`}>
                        <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={1}>{i+1}. {r.key}</Text>
                          <Text style={{fontSize:10,color:'#64748B',marginLeft:6}}>{r.items} items</Text>
                        </View>
                        <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:6}}>
                          <Text style={{fontSize:11,color:'#D4A017',fontWeight:'600'}}>{(r.gross_wt||0).toFixed(3)} g</Text>
                          <Text style={{fontSize:11,color:'#1565C0',fontWeight:'700'}}>AED {(r.net_amount||0).toLocaleString(undefined,{maximumFractionDigits:0})}</Text>
                          <Text style={{fontSize:10,color:'#64748B'}}>{(r.share_pct||0).toFixed(1)}%</Text>
                        </View>
                      </View>
                    ))}
                  </>
                );
              })()}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}
