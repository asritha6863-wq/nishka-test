import React, { useState, useEffect, useCallback, useRef } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, TextInput, Image, Platform, Alert, Share } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { useModulesStore } from '../../store/modulesStore';
import { api, authedUrl, openAuthedUrl } from '../../services/api';
import { NishkaHeatmap } from '../../components/NishkaHeatmap';
import { BranchYearTargets } from '../../components/BranchYearTargets';
import { formatDateDDMMYYYY, isoToDisplayDate } from '../../utils/dateFormat';

import { s } from '../../components/sales/sales.styles';
import { formatNum, DhValue, SummaryCard, MiniSparkline } from '../../components/sales/salesShared';
import { KpiCard, MiniMetric, TargetProgressRow, IncentiveForecast, TrendChart, TargetCard, TargetPersonView, BranchCard, RankRow, MultiPicker, CalendarPicker } from '../../components/sales/SalesComponents';
import { BreakdownModal } from '../../components/sales/BreakdownModal';
import { VelocityRadarModal, SaveViewDialog, RadarDrillModal, PivotModal } from '../../components/sales/SalesModals';
import { UploadChecklistCard } from '../../components/sales/UploadChecklistCard';
import { CustomRangeApply } from '../../components/sales/CustomRangeApply';
import { TopBar } from '../../components/ui/TopBar';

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
  // pt.404 — Export on the parent Sales Dashboard row OR the Sales & Turnover sub-row unlocks downloads
  const canExport = hasPermission('sales_dashboard', 'export') || hasPermission('sales_turnover', 'export');
  const router = useRouter();
  const [salesAllowed, setSalesAllowed] = useState<boolean | null>(null);
  const [period, setPeriod] = useState<PeriodType>('custom');
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [fromDate, setFromDate] = useState(todayStr());
  const [toDate, setToDate] = useState(todayStr());
  // pt.525 — custom range: pick both dates first, data loads once on Apply
  const [draftFrom, setDraftFrom] = useState(todayStr());
  const [draftTo, setDraftTo] = useState(todayStr());
  useEffect(() => { setDraftFrom(fromDate); setDraftTo(toDate); }, [fromDate, toDate]);
  // pt.525 — the upload checklist / data-gap warning is only for 007 and Super Admin
  const canSeeUploadStatus = user?.employee_id === '007' || (user?.role || '').toLowerCase() === 'superadmin';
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
  const [promoExp, setPromoExp] = useState<any>(null);
  // pt.380 — my scheme enrolments vs scheme target (from /scheme-targets/my)
  const [myScheme, setMyScheme] = useState<any>(null);
  const [showPromoModal, setShowPromoModal] = useState(false);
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
    if (!canSeeUploadStatus) return;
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
  }, [canSeeUploadStatus]);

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
        await Linking.openURL(authedUrl(url));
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
        // pt.263 — shared, cached modules store (deduped with Home + tabs)
        await useModulesStore.getState().load(user.employee_id);
        const st = useModulesStore.getState();
        const ok = st.loaded ? !!st.modules?.sales : true;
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
  const [radarSort, setRadarSort] = useState<'pcs'|'trend'>('pcs');   // pt.515 — units sold | trend (fast → slow)

  // pt.515 — the radar filter as query params (radar, drill and the tree download all use the same scope)
  const radarScope = (qs: URLSearchParams) => {
    if (selectedBranches.length) qs.set('branches', selectedBranches.join(','));
    if (selectedArticles.length) qs.set('article_type', selectedArticles.join(','));
    if (selectedPurities.length) qs.set('purities', selectedPurities.join(','));
    if (period === 'custom' && fromDate) qs.set('from_date', fromDate);
    if (period === 'custom' && toDate) qs.set('to_date', toDate);
    return qs;
  };
  const downloadRadarTree = (format: string, supplier?: string) => {
    const qs = radarScope(new URLSearchParams({ employee_id: user?.employee_id || '', months: '6', format, sort: radarSort }));
    if (supplier) qs.set('supplier', supplier);
    const base = ((api.defaults as any).baseURL || '').replace(/\/$/, '');
    openAuthedUrl(`${base}/sales-dashboard/v2/stock-velocity-radar/tree-export?${qs.toString()}`);
  };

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
    // pt.515 — Supplier › Product › Category › Sub-category › Collection › Make (sub-brand); the radar row only picks the supplier
    const chain = ['product', 'category', 'sub_category', 'collection_drill', 'make'];
    const breakdown_by = chain[radarDrillStack.length] || 'make';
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
    const qs = radarScope(new URLSearchParams({
      employee_id: user?.employee_id || '',
      supplier: radarDrill.supplier,
      months: '6',
      breakdown_by,
      ...filters,
    }));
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
      // v213.243 — Promotion Expense (GP absorbed on zero-making exempt barcodes).
      // Hidden for users without the incentive_exemptions permission (403 → null).
      try {
        let pUrl = `/incentive-exemptions/promotion-expenses?employee_id=${user?.employee_id}`;
        if (period === 'month') pUrl += `&year=${year}&month=${month}`;
        else if (period === 'year') pUrl += `&year=${year}`;
        else if (period === 'custom' && fromDate && toDate) pUrl += `&date_from=${fromDate}&date_to=${toDate}`;
        if (selectedBranches.length) pUrl += `&branch=${encodeURIComponent(selectedBranches.join(','))}`;
        const pRes = await api.get(pUrl);
        setPromoExp(pRes.data);
      } catch { setPromoExp(null); }
      // pt.380 — my scheme enrolments vs scheme target (month view only)
      try {
        if (period === 'month' && user?.employee_id) {
          const sRes = await api.get(`/scheme-targets/my?employee_id=${user.employee_id}&year=${year}&month=${month}`);
          setMyScheme(sRes.data);
        } else setMyScheme(null);
      } catch { setMyScheme(null); }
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

  if (loading) return <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}><View style={s.center}><ActivityIndicator size="large" color={Colors.primary}/></View></SafeAreaView>;
  if (data?.access === 'none') return <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}><View style={s.center}><Text style={s.emptyTitle}>No Access</Text><Text style={s.emptyText}>{data.reason}</Text></View></SafeAreaView>;
  // Block render until we know whether this user is allowed to see the
  // company-wide Sales tab. Prevents a flash of company turnover for
  // employees who land on /sales via a direct URL while the redirect to
  // /incentives is mid-flight.
  if (salesAllowed === false) return <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}><View style={s.center}><Text style={s.emptyTitle}>Redirecting…</Text><Text style={s.emptyText}>Loading your personal Incentives page.</Text></View></SafeAreaView>;
  if (salesAllowed === null) return <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}><View style={s.center}><ActivityIndicator size="large" color={Colors.primary}/></View></SafeAreaView>;

  const kpi = data?.kpi || {};
  const lastDateFmt = data?.last_data_date ? data.last_data_date.split('-').reverse().join('/') : null;
  const canDrillDown = data?.access !== 'employee';

  return (
    <SafeAreaView style={s.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Sales" />
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary}/>}>
        {/* v213.60 — Data coverage banner. Surfaces a yellow alert when
            gold and diamond data have diverged (e.g. user uploaded the
            latest Gold Excel but forgot Diamond). Dismissable; auto-
            re-appears next session if the gap persists. */}
        {canSeeUploadStatus && coverageWarning && !coverageDismissed && (
          <View
            style={{
              marginHorizontal: 12, marginTop: 8,
              backgroundColor: '#FEF3C7', borderColor: '#F59E0B', borderWidth: 1,
              borderRadius: 10, padding: 10,
              flexDirection: 'row', alignItems: 'center', gap: 8,
            }}
            testID="coverage-gap-banner"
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
              testID="coverage-gap-dismiss"
              style={{ padding: 4 }}
            >
              <Ionicons name="close" size={16} color="#92400E" />
            </TouchableOpacity>
          </View>
        )}

        {/* Header */}
        <TopBar compact title="Sales Dashboard" sub={<>{user?.display_name || user?.name}</>} back={false} right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><View style={s.headerRow}>
            <View>
              
              
            </View>
            {lastDateFmt && (
              <TouchableOpacity
                onPress={onRefresh}
                disabled={refreshing}
                style={[s.lastDateBadge, { flexDirection: 'row', alignItems: 'center' }]}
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
              testID="open-pivot-modal-btn"
            >
              <Text style={{fontSize:10,color:'#fff',fontWeight:'700'}}>📊 Pivot</Text>
            </TouchableOpacity>
          </View></View>} />

        {/* Period: Custom | Month | Year */}
        <View style={s.periodRow} testID="period-selector">
          {(['custom','month','year'] as PeriodType[]).map(p => (
            <TouchableOpacity key={p} onPress={() => setPeriod(p)} style={[s.periodBtn, period===p && s.periodBtnActive]} testID={`period-${p}`}>
              <Text style={[s.periodBtnText, period===p && s.periodBtnTextActive]}>
                {p==='custom'?'Custom':p==='month'?'Month':'Year'}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Date Navigation */}
        {period === 'custom' && (
          <View testID="custom-date">
            <View style={s.customDateRow}>
              <TouchableOpacity style={s.datePickerBtn} onPress={() => setShowFromCal(true)} testID="custom-from-btn">
                <Text style={s.dateInputLabel}>From</Text>
                <Text style={s.datePickerValue}>{toDisplay(draftFrom) || 'Select date'}</Text>
              </TouchableOpacity>
              <TouchableOpacity style={s.datePickerBtn} onPress={() => setShowToCal(true)} testID="custom-to-btn">
                <Text style={s.dateInputLabel}>To</Text>
                <Text style={s.datePickerValue}>{toDisplay(draftTo) || 'Select date'}</Text>
              </TouchableOpacity>
            </View>
            <CustomRangeApply
              dirty={draftFrom !== fromDate || draftTo !== toDate}
              invalid={!draftFrom || !draftTo || draftFrom > draftTo}
              onApply={() => { setFromDate(draftFrom); setToDate(draftTo); }}
            />
          </View>
        )}
        {period === 'month' && (
          <View style={s.dateNav} testID="month-nav">
            <TouchableOpacity onPress={() => { if(month===1){setMonth(12);setYear(y=>y-1);}else setMonth(m=>m-1); }} style={s.navBtn}><Text style={s.navBtnText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.navLabel}>{MONTH_NAMES[month]} {year}</Text>
            <TouchableOpacity onPress={() => { if(month===12){setMonth(1);setYear(y=>y+1);}else setMonth(m=>m+1); }} style={s.navBtn}><Text style={s.navBtnText}>{'>'}</Text></TouchableOpacity>
          </View>
        )}
        {period === 'year' && (
          <View style={s.dateNav} testID="year-nav">
            <TouchableOpacity onPress={() => setYear(y=>y-1)} style={s.navBtn}><Text style={s.navBtnText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.navLabel}>{year}</Text>
            <TouchableOpacity onPress={() => setYear(y=>y+1)} style={s.navBtn}><Text style={s.navBtnText}>{'>'}</Text></TouchableOpacity>
          </View>
        )}

        {/* Multi-Select Filters */}
        <View style={s.filtersRow} testID="filters-row">
          <TouchableOpacity onPress={() => setShowBranchPicker(true)} style={s.filterChip} testID="filter-chip-branch">
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedBranches.length ? `${selectedBranches.length} Branch${selectedBranches.length>1?'es':''}` : 'All Branches'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setShowArticlePicker(true)} style={s.filterChip} testID="filter-chip-article">
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedArticles.length ? `${selectedArticles.length} Article${selectedArticles.length>1?'s':''}` : 'All Articles'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setShowPurityPicker(true)} style={s.filterChip} testID="filter-chip-purity">
            <Text style={s.filterChipText} numberOfLines={1}>
              {selectedPurities.length
                ? selectedPurities.map(p => p.replace('K', 'kt')).join(', ')
                : 'All Purity'}
            </Text>
            <Text style={s.filterChipArrow}>{'\u25BC'}</Text>
          </TouchableOpacity>
          {(selectedBranches.length>0 || selectedArticles.length>0 || selectedPurities.length>0) && (
            <TouchableOpacity onPress={() => { setSelectedBranches([]); setSelectedArticles([]); setSelectedPurities([]); }} style={s.clearBtn} testID="filters-clear-btn"><Text style={s.clearBtnText}>Clear</Text></TouchableOpacity>
          )}
        </View>

        {error ? <Text style={s.errorText}>{error}</Text> : null}

        {/* pt.488 — monthly upload checklist (sales · stock · scheme · targets); pt.525 — 007 and Super Admin only */}
        {canSeeUploadStatus && !!user?.employee_id && (
          <UploadChecklistCard
            employeeId={user.employee_id}
            year={year}
            month={period === 'month' ? month : (new Date().getMonth() + 1)}
          />
        )}

        {/* Nishka Branch Target Heatmap — monthly/weekly/daily/weekday/weekend toggle */}
        <NishkaHeatmap
          year={year}
          month={period === 'month' ? month : (new Date().getMonth() + 1)}
          dateFrom={period === 'custom' ? fromDate : undefined}
          dateTo={period === 'custom' ? toDate : undefined}
          branchFilter={selectedBranches}
        />

        {/* Yearly + MTD branch targets — Sales & GP achievement (matches user's "Year" tab intent) */}
        <BranchYearTargets
          year={year}
          month={period === 'month' ? month : (new Date().getMonth() + 1)}
          focus={period === 'year' ? 'ytd' : 'both'}
          dateFrom={period === 'custom' ? fromDate : undefined}
          dateTo={period === 'custom' ? toDate : undefined}
          branches={selectedBranches}
        />

        {/* KPI Row 1: Turnover */}
        <View style={s.kpiGrid} testID="kpi-row-turnover">
          <TouchableOpacity onPress={() => setActiveBreakdown('turnover')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-turnover">
            <KpiCard label="Turnover (Net)" value={`AED ${formatNum(kpi.turnover_net||0)}`} color="#2ecc71" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_turnover')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-avg-turnover">
            <KpiCard label="Avg Turnover" value={`AED ${formatNum(kpi.avg_turnover||0)}`} color="#2ecc71" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 2: Gold Wt | Silver Wt — pt.277 headline weight split (silver always shown) */}
        <View style={s.kpiGrid} testID="kpi-row-gold">
          <TouchableOpacity onPress={() => setActiveBreakdown('gold_wt')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-gold-wt">
            <KpiCard label="Gold Gross Wt" value={`${kpi.total_gold_weight?.toFixed(3)||'0.000'} gm`} color="#D4A017" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('silver')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-silver-wt">
            <KpiCard label="Silver Weight" value={`${(kpi.silver_weight||0).toFixed(3)} gm`} color="#8E9AAF" sub={(kpi.silver_weight||0) > 0 ? 'Tap for Silver vs Gold' : 'No silver in this period'} fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 2b: Avg Gold Wt | Silver Turnover */}
        <View style={s.kpiGrid} testID="kpi-row-gold-avg">
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_gold_wt')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-avg-gold-wt">
            <KpiCard label="Avg Gold Wt" value={`${(kpi.avg_weight||0).toFixed(1)} gm/day`} color="#D4A017" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('silver')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-silver-turnover">
            <KpiCard label="Silver Turnover" value={`AED ${formatNum(kpi.silver_turnover||0)}`} color="#8E9AAF" sub={`${kpi.silver_bills||0} bills · GP AED ${formatNum(kpi.silver_profit||0)}`} fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 3: Studded */}
        <View style={s.kpiGrid} testID="kpi-row-studded">
          <TouchableOpacity onPress={() => setActiveBreakdown('studded')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-studded">
            <KpiCard label="Studded" value={`AED ${formatNum(kpi.diamond_silver_value||0)}`} color="#90CAF9" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_studded')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-avg-studded">
            <KpiCard label="Avg Studded" value={`AED ${formatNum(kpi.avg_studded||0)}`} color="#90CAF9" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 4: Profit */}
        <View style={s.kpiGrid} testID="kpi-row-profit">
          <TouchableOpacity onPress={() => setActiveBreakdown('profit')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-gross-profit">
            <KpiCard label="Gross Profit" value={`AED ${formatNum(kpi.gross_profit)}`} color={kpi.gross_profit>=0?'#2d6a4f':'#DC2626'} sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('profit_margin')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-profit-margin">
            <KpiCard label="Gross Margin" value={`${kpi.total_sales > 0 ? ((kpi.gross_profit/(kpi.total_sales||kpi.total_turnover))*100).toFixed(1) : '0.0'}%`} color="#a29bfe" sub="Tap for breakdown" fullWidth/>
          </TouchableOpacity>
        </View>

        {/* KPI Row 5: Bills */}
        <View style={s.kpiGrid} testID="kpi-row-bills">
          <TouchableOpacity onPress={() => setActiveBreakdown('bills')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-total-bills">
            <KpiCard label="Total Bills" value={`${kpi.total_bills||0}`} color="#374151" sub={kpi.total_returns ? `${kpi.total_returns} returns excluded · Tap for breakdown` : 'Net of returns · Tap for breakdown'} fullWidth/>
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setActiveBreakdown('avg_bills')} activeOpacity={0.7} style={{width:'48%' as any}} testID="kpi-avg-bills">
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
              <View style={s.gmdAlertBanner} testID="gmd-alert-banner">
                <Text style={s.gmdAlertText}>
                  ⚠ Gold Making Discount {kpi.gold_making_discount.combined?.discount_pct?.toFixed(1)}% — above 50% alert threshold
                </Text>
              </View>
            )}
            <View style={s.kpiGrid} testID="kpi-row-gold-discount">
              <TouchableOpacity
                onPress={() => setActiveBreakdown('gold_discount')}
                activeOpacity={0.7}
                style={{width:'100%' as any}}
                testID="kpi-gold-discount"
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

        {/* v213.243/244 — Promotion Expense: GP the company absorbed on
            zero-making offers (CONFIRMED exempt + DETECTED ≥threshold making
            discount). Hidden when nothing qualifies or the viewer lacks the
            incentive_exemptions permission (fetch 403 → null). */}
        {(() => {
          const confP = promoExp?.totals?.promotion_expense || 0;
          const detP = promoExp?.detected?.totals?.promotion_expense || 0;
          const total = confP + detP;
          if (total <= 0) return null;
          const confLines = promoExp?.totals?.lines || 0;
          const detCount = promoExp?.detected?.count || 0;
          const thr = promoExp?.threshold_pct || 90;
          const parts: string[] = [];
          if (confLines) parts.push(`${confLines} confirmed`);
          if (detCount) parts.push(`${detCount} detected \u2265${thr}%`);
          return (
            <View style={s.kpiGrid} testID="kpi-row-promo-expense">
              <TouchableOpacity onPress={() => setShowPromoModal(true)} activeOpacity={0.7} style={{width:'100%' as any}} testID="kpi-promo-expense">
                <KpiCard
                  label="Promotion Expense (zero-making)"
                  value={`AED ${formatNum(total)}`}
                  color="#C04365"
                  sub={`${parts.join(' + ')} \u00b7 Tap for detail`}
                  fullWidth
                />
              </TouchableOpacity>
            </View>
          );
        })()}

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
            testID="open-velocity-radar"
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
            <View style={s.myCard} testID="my-performance">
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
                <View style={s.targetBlock} testID="my-target-block">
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
                <View style={s.targetEmpty} testID="my-target-empty">
                  <Text style={s.targetEmptyText}>
                    No target set for {MONTH_NAMES[data.my_data.target_month || month]} yet. Ask your director to set your GP target.
                  </Text>
                </View>
              )}

              {/* pt.380 — Schemes: new monthly instalment value I enrolled vs my scheme target */}
              {myScheme && ((myScheme.row && ((myScheme.row.actual || 0) > 0 || (myScheme.row.target || 0) > 0)) || (myScheme.payout && ((myScheme.payout.carry_out || 0) < 0 || (myScheme.payout.deductions || 0) > 0))) && (
                <View style={s.targetBlock} testID="my-scheme-block">
                  <Text style={s.targetBlockTitle}>{MONTH_NAMES[month]} Schemes</Text>
                  {(myScheme.row?.target || 0) > 0 ? (
                    <TargetProgressRow
                      label="Schemes"
                      actual={myScheme.row?.actual || 0}
                      target={myScheme.row?.target || 0}
                      pct={myScheme.row?.pct || 0}
                    />
                  ) : (
                    <MiniMetric label="Scheme value" value={`AED ${formatNum(myScheme.row?.actual || 0)}`} color="#9D174D"/>
                  )}
                  <Text style={s.targetEmptyText} testID="my-scheme-sub">
                    {myScheme.row?.count || 0} scheme{myScheme.row?.count === 1 ? '' : 's'} joined
                    {myScheme.row?.pending_count ? ` · ${myScheme.row.pending_count} pending` : ''}
                    {myScheme.row?.withdrawn_count ? ` · ${myScheme.row.withdrawn_count} withdrawn` : ''}
                    {myScheme.row?.closed_count ? ` · ${myScheme.row.closed_count} closed (fund transfer)` : ''}
                    {Object.entries(myScheme.row?.by_type || {}).map(([t, v]: any) => ` · ${t}: ${v.count}`).join('')}
                    {(myScheme.overdue || []).length > 0 ? ` · ${myScheme.overdue.length} customer${myScheme.overdue.length === 1 ? '' : 's'} overdue` : ''}
                  </Text>
                  {myScheme.payout && (
                    <Text style={[s.targetEmptyText, { marginTop: 4, color: (myScheme.payout.carry_out || 0) < 0 ? '#B91C1C' : '#065F46', fontWeight: '700' }]} testID="my-scheme-payout">
                      Scheme incentive sheet {isoToDisplayDate(myScheme.payout.week_start)}–{isoToDisplayDate(myScheme.payout.week_end)}: AED {formatNum(myScheme.payout.gross || 0)} earned
                      {myScheme.payout.deductions ? ` − AED ${formatNum(myScheme.payout.deductions)} deducted (${myScheme.payout.clawbacks} scheme${myScheme.payout.clawbacks === 1 ? '' : 's'} closed / stopped early)` : ''}
                      {myScheme.payout.carry_in ? ` − AED ${formatNum(Math.abs(myScheme.payout.carry_in))} carried from earlier` : ''}
                      {(myScheme.payout.carry_out || 0) < 0 ? ` → balance −AED ${formatNum(Math.abs(myScheme.payout.carry_out))} will be deducted from your coming weeks` : ` → AED ${formatNum(myScheme.payout.payable || 0)} ${myScheme.payout.paid ? 'paid' : 'payable'}`}
                    </Text>
                  )}
                </View>
              )}

              {/* Incentive earned this period */}
              {data.my_data.incentive && (
                <View style={s.incentiveBlock} testID="my-incentive-block">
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
          <View style={s.emptyCard} testID="no-data">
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
      {/* Stock Velocity Radar modal — extracted to components/sales/SalesModals.tsx */}
      <VelocityRadarModal
        showVelocityRadar={showVelocityRadar}
        setShowVelocityRadar={setShowVelocityRadar}
        radarData={radarData}
        selectedArticles={selectedArticles}
        setShowSaveDialog={setShowSaveDialog}
        savedViews={savedViews}
        applySavedView={applySavedView}
        shareSavedView={shareSavedView}
        deleteSavedView={deleteSavedView}
        radarTab={radarTab}
        setRadarTab={setRadarTab}
        radarLoading={radarLoading}
        setRadarDrill={setRadarDrill}
        radarSort={radarSort}
        setRadarSort={setRadarSort}
        onRadarDownload={canExport ? downloadRadarTree : null}
      />

      {/* v213.87 — Save-view dialog. Lets the user name the current
          filter combo and persist it as a one-tap restore chip. */}
      {/* Save-view dialog — extracted to components/sales/SalesModals.tsx */}
      <SaveViewDialog
        showSaveDialog={showSaveDialog}
        setShowSaveDialog={setShowSaveDialog}
        selectedBranches={selectedBranches}
        selectedArticles={selectedArticles}
        selectedPurities={selectedPurities}
        period={period}
        fromDate={fromDate}
        toDate={toDate}
        saveViewName={saveViewName}
        setSaveViewName={setSaveViewName}
        saveCurrentView={saveCurrentView}
      />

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
      {/* Velocity Radar drill modal — extracted to components/sales/SalesModals.tsx */}
      <RadarDrillModal
        radarDrill={radarDrill}
        setRadarDrill={setRadarDrill}
        radarDrillData={radarDrillData}
        radarDrillStack={radarDrillStack}
        setRadarDrillStack={setRadarDrillStack}
        radarDrillLoading={radarDrillLoading}
        radarSort={radarSort}
        setRadarSort={setRadarSort}
        onRadarDownload={canExport ? downloadRadarTree : null}
      />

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
        selectedDate={draftFrom}
        onSelect={(d) => { setDraftFrom(d); setShowFromCal(false); }}
      />

      {/* Calendar Picker - To */}
      <CalendarPicker
        visible={showToCal}
        onClose={() => setShowToCal(false)}
        title="Select To Date"
        selectedDate={draftTo}
        onSelect={(d) => { setDraftTo(d); setShowToCal(false); }}
      />
      {/* v213.17 (19/05/2026): Dashboard-level Pivot View modal. */}
      {/* Dashboard Pivot view — extracted to components/sales/SalesModals.tsx */}
      <PivotModal
        showPivotModal={showPivotModal}
        setShowPivotModal={setShowPivotModal}
        pivotDim={pivotDim}
        setPivotDim={setPivotDim}
        canExport={canExport}
        handlePivotDownload={handlePivotDownload}
        pivotDownloading={pivotDownloading}
        pivotElapsed={pivotElapsed}
        pivotSearch={pivotSearch}
        setPivotSearch={setPivotSearch}
        pivotSort={pivotSort}
        setPivotSort={setPivotSort}
        pivotSortDir={pivotSortDir}
        setPivotSortDir={setPivotSortDir}
        pivotLoading={pivotLoading}
        pivotData={pivotData}
      />

      {/* v213.243 — Promotion Expense detail modal (zero-making products) */}
      <Modal visible={showPromoModal} transparent animationType="slide" onRequestClose={() => setShowPromoModal(false)}>
        <View style={s.promoOverlay}>
          <View style={s.promoCard}>
            <View style={s.promoHeader}>
              <View style={{flex:1}}>
                <Text style={s.promoTitle}>Promotion Expense</Text>
                <Text style={s.promoSub}>{promoExp?.period_label || ''} · GP absorbed on zero-making offers</Text>
              </View>
              <TouchableOpacity onPress={() => setShowPromoModal(false)} testID="promo-modal-close" style={s.promoCloseBtn}>
                <Text style={s.promoCloseTxt}>✕</Text>
              </TouchableOpacity>
            </View>
            <View style={s.promoKpiRow}>
              <View style={s.promoKpiBox}><Text style={s.promoKpiVal}>AED {formatNum((promoExp?.totals?.promotion_expense || 0) + (promoExp?.detected?.totals?.promotion_expense || 0))}</Text><Text style={s.promoKpiLbl}>Promo Expense</Text></View>
              <View style={s.promoKpiBox} testID="promo-gross-wt"><Text style={s.promoKpiVal}>{((promoExp?.totals?.gross_wt || 0) + (promoExp?.detected?.totals?.gross_wt || 0)).toLocaleString(undefined,{maximumFractionDigits:1})} gm</Text><Text style={s.promoKpiLbl}>Gross Wt</Text></View>
              <View style={s.promoKpiBox}><Text style={s.promoKpiVal}>{promoExp?.totals?.lines || 0}</Text><Text style={s.promoKpiLbl}>Confirmed</Text></View>
              <View style={s.promoKpiBox}><Text style={s.promoKpiVal}>{promoExp?.detected?.count || 0}</Text><Text style={s.promoKpiLbl}>Detected {'\u2265'}{promoExp?.threshold_pct || 90}%</Text></View>
            </View>
            <ScrollView style={{maxHeight: 420}}>
              {/* CONFIRMED — on the manual exempt list (these protect incentive GP) */}
              <Text style={s.promoSecTitle}>Confirmed exempt {'\u00b7'} protects incentive GP</Text>
              {(promoExp?.by_branch || []).map((b:any, i:number) => (
                <View key={`pb-${i}`} style={s.promoRow} testID={`promo-branch-${b.branch}`}>
                  <Text style={s.promoRowName} numberOfLines={1}>{b.branch}</Text>
                  <Text style={s.promoRowSub}>{b.lines} pc {'\u00b7'} {(b.gross_wt || 0).toLocaleString(undefined,{maximumFractionDigits:1})} gm</Text>
                  <Text style={s.promoRowVal}>AED {formatNum(b.promotion_expense)}</Text>
                </View>
              ))}
              {(promoExp?.detail || []).map((d:any, i:number) => (
                <View key={`pd-${i}`} style={s.promoDetailRow} testID={`promo-detail-${i}`}>
                  <View style={{flex:1, minWidth:0}}>
                    <Text style={s.promoRowName} numberOfLines={1}>{d.barcode} · {d.product || d.article_type}</Text>
                    <Text style={s.promoRowSub} numberOfLines={1}>{d.branch} · {d.sales_person} · {(d.gross_wt || 0).toLocaleString(undefined,{maximumFractionDigits:1})} gm</Text>
                  </View>
                  <Text style={s.promoRowVal}>AED {formatNum(d.promotion_expense)}</Text>
                </View>
              ))}
              {(promoExp?.detail || []).length === 0 && (
                <Text style={s.promoEmpty}>No confirmed exempt barcodes in this period.</Text>
              )}

              {/* DETECTED — auto-flagged by making-discount threshold (NOT yet protected) */}
              {(promoExp?.detected?.detail || []).length > 0 && (
                <>
                  <Text style={[s.promoSecTitle, {marginTop:18, color:'#B45309'}]}>Detected {'\u00b7'} {'\u2265'}{promoExp?.threshold_pct || 90}% making discount</Text>
                  <Text style={[s.promoSub, {marginTop:2, marginBottom:8}]}>Auto-detected zero-making offers {'\u00b7'} not protected yet. Add the barcode in Admin Portal {'\u2192'} Zero-Making Exemptions to protect the salesman&apos;s incentive GP.</Text>
                  {(promoExp.detected.detail || []).map((d:any, i:number) => (
                    <View key={`det-${i}`} style={s.promoDetailRow} testID={`promo-detected-${i}`}>
                      <View style={{flex:1, minWidth:0}}>
                        <Text style={s.promoRowName} numberOfLines={1}>{d.barcode} · {d.product || d.article_type}</Text>
                        <Text style={s.promoRowSub} numberOfLines={1}>{d.branch} · {d.sales_person} · {(d.gross_wt || 0).toLocaleString(undefined,{maximumFractionDigits:1})} gm · {d.making_discount_pct}% off making</Text>
                      </View>
                      <Text style={s.promoRowVal}>AED {formatNum(d.promotion_expense)}</Text>
                    </View>
                  ))}
                </>
              )}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}
