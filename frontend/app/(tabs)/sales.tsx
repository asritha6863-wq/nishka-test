import React, { useState, useEffect, useCallback, useRef } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Modal, TextInput, Image, Platform, Alert, Share } from 'react-native';
import Svg, { Polyline } from 'react-native-svg';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Ionicons } from '@expo/vector-icons';
const DIRHAM_ICON = require('../../assets/images/dirham.png');
// Render "AED 1,234.56" style strings with the Dirham glyph instead of the "AED" text.
function DhValue({value, style}:{value:string; style?:any}) {
  // v211 (15/05/2026): Fix for the Đ-glyph spreading away from the
  // value in flex rows (user-reported in the Gross Profit Breakdown
  // modal — "Đ" stuck to the left edge of the Making GP column while
  // "173.6K" floated at the right edge of the same cell). The bug
  // was that the inner Text still carried `flex` and `textAlign:right`
  // — so React Native gave the Text element the full column width
  // and shoved the value to its right edge, while the Image sat
  // pinned at flex-start of the outer View.
  //
  // Fix: layout props (flex / width / margins / textAlign) now live
  // exclusively on the outer View; typography (color / fontSize /
  // fontWeight) lives on the inner Text — and we strip the layout
  // keys from the Text style so the Image + Text render as a tight
  // unit anchored by the outer View's `justifyContent`.
  const flat = StyleSheet.flatten(style) || {};
  const m = typeof value === 'string' ? value.match(/^AED\s+(.*)$/) : null;
  const fontSize = (flat.fontSize as number) || 14;
  const h = Math.round(fontSize * 0.92);
  const color = (flat.color as string) || '#1A1A2E';
  if (!m) return <Text style={style} numberOfLines={1}>{value}</Text>;
  const layoutKeys = ['flex', 'width', 'minWidth', 'maxWidth', 'marginRight',
                      'marginLeft', 'marginHorizontal', 'marginVertical',
                      'margin', 'paddingHorizontal', 'paddingLeft',
                      'paddingRight', 'alignSelf', 'textAlign'];
  const textAlign = flat.textAlign || 'left';
  const justify = textAlign === 'right' ? 'flex-end'
                 : textAlign === 'center' ? 'center' : 'flex-start';
  const outerStyle: any = {flexDirection: 'row', alignItems: 'center', justifyContent: justify};
  const innerTextStyle: any = {...flat};
  for (const k of layoutKeys) {
    if (flat[k] !== undefined) outerStyle[k] = flat[k];
    delete innerTextStyle[k];
  }
  return (
    <View style={outerStyle}>
      <Image source={DIRHAM_ICON} style={{width: h*1.15, height: h, tintColor: color, resizeMode: 'contain', marginRight: 4}} />
      <Text style={innerTextStyle} numberOfLines={1}>{m[1]}</Text>
    </View>
  );
}

/* v213.32 (19/05/2026): single source-of-truth for the summary-card design.
 * Used across BreakdownModal headline (L1), purityDrill (L2), categoryDrill
 * (L3), productDrill (L3 alt) and stockDrill totals (L4). Before this
 * extraction the same ~3-line JSX was inlined 16+ times; tweaking the
 * design meant editing 16 places.
 *
 * Props:
 *   - color: tint for the left border + value text (e.g. #1565C0)
 *   - label: uppercased card title (e.g. "Total Weight")
 *   - value: simple string (renders inside a styled Text). For richer
 *     content (e.g. <DhValue/> for AED amounts) pass `valueElement`.
 *   - size: value fontSize. 15 = L3/L4 default, 16 = L2, 18 = L1 headline.
 *   - valueElement: full JSX override (used for AED amounts via DhValue
 *     since DhValue manages its own typography).
 */
function SummaryCard({color, label, value, size = 15, valueElement}: {
  color: string;
  label: string;
  value?: string;
  size?: number;
  valueElement?: React.ReactNode;
}) {
  return (
    <View style={{flex:1,minWidth:0,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:color}}>
      <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>{label}</Text>
      {valueElement ?? (
        <Text style={{fontSize:size,fontWeight:'800',color,marginTop:2}} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.6}>
          {value}
        </Text>
      )}
    </View>
  );
}

/* v213.33 (19/05/2026): shared header for the categoryDrill / productDrill /
 * purityDrill modals. Same structure: blue back chevron + bold title (left,
 * flex), pink "Close" link (right). Only title typography varies between
 * the 3 levels. stockDrill is intentionally NOT covered here — its header
 * has different paddings, dark colours, and a toolkit attached below; the
 * cost of parameterising for one outlier would defeat the dedup goal.
 *
 * Note: the back chevron goes to the level's own dismiss handler (one level
 * up the funnel), while the Close link short-circuits the whole modal stack
 * to the parent's `onClose` (back to the main dashboard).
 */
function DrillModalHeader({
  title,
  titleFontSize = 14,
  titleNumberOfLines = 2,
  onBack,
  onClose,
  backTestId,
}: {
  title: string;
  titleFontSize?: number;
  titleNumberOfLines?: number;
  onBack: () => void;
  onClose: () => void;
  backTestId: string;
}) {
  return (
    <View style={{backgroundColor:'#FFFFFF',paddingTop:48,paddingBottom:16,paddingHorizontal:16,borderBottomWidth:1,borderBottomColor:'#E5E7EB'}}>
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
        <TouchableOpacity onPress={onBack} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid={backTestId}>
          <Text style={{color:'#1565C0',fontSize:18,fontWeight:'700',marginRight:8}}>{'<'}</Text>
          <Text style={{color:'#1A1A2E',fontSize:titleFontSize,fontWeight:'700'}} numberOfLines={titleNumberOfLines}>{title}</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={onClose} data-testid="breakdown-close">
          <Text style={{color:'#C04365',fontSize:14,fontWeight:'600',marginLeft:12}}>Close</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

/* v213.36 (19/05/2026): tiny inline sparkline used inside Velocity Radar
 * drill category cards. Renders a 6-month pcs polyline so buyers can spot
 * whether a category dropped sharply (fading), wobbled (slow), or
 * stair-stepped up (gem) at a glance — without needing a second drill.
 *
 *   - series:  array of {month, pcs, amount}
 *   - color:   stroke colour (usually mirrors the parent supplier tier:
 *              red=fading, amber=slow, green=gem; falls back to blue when
 *              no parent tier is known)
 *   - W/H:     compact default 56×16 — fits beside the share% pill
 *
 * Returns null when fewer than 2 non-zero points exist (a flat 0-series is
 * visually noise and just adds clutter).
 */
function MiniSparkline({ series, color = '#1565C0', W = 56, H = 16 }: {
  series: Array<{pcs: number}> | undefined | null;
  color?: string;
  W?: number;
  H?: number;
}) {
  if (!series || series.length < 2) return null;
  const vals = series.map(s => Number(s?.pcs ?? 0));
  const nonZero = vals.filter(v => v > 0);
  if (nonZero.length < 2) return null;
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = (max - min) || 1;
  const step = W / (vals.length - 1);
  const points = vals.map((v, i) => {
    const x = i * step;
    // 2-pt vertical inset so the stroke doesn't clip on the top/bottom edge
    const y = H - ((v - min) / span) * (H - 4) - 2;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  return (
    <Svg width={W} height={H} data-testid="velocity-drill-sparkline">
      <Polyline points={points} stroke={color} strokeWidth={1.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { NishkaHeatmap } from '../../components/NishkaHeatmap';
import { BranchYearTargets } from '../../components/BranchYearTargets';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';


const MONTH_NAMES = ['','January','February','March','April','May','June','July','August','September','October','November','December'];

type PeriodType = 'custom' | 'month' | 'year';

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
}
function toDisplay(iso: string) { return iso ? iso.split('-').reverse().join('/') : ''; }

export default function SalesTab() {
  const user = useAuthStore((s) => s.user);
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
            {lastDateFmt && <View style={s.lastDateBadge}><Text style={s.lastDateText}>Data till {lastDateFmt}</Text></View>}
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
            <KpiCard label="Total Bills" value={`${kpi.total_bills||0}`} color="#374151" sub="Tap for breakdown" fullWidth/>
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

// ===== HELPERS =====
function formatNum(n: number) {
  if (!n && n!==0) return '0';
  if (Math.abs(n)>=1000000) return (n/1000000).toFixed(2)+'M';
  if (Math.abs(n)>=1000) return (n/1000).toFixed(1)+'K';
  return n.toLocaleString(undefined,{minimumFractionDigits:0,maximumFractionDigits:2});
}

function getBreakdownConfig(type: string, kpi: any) {
  if (!type || !kpi) return null;
  const pct = (val: number, total: number) => total > 0 ? ((val/total)*100).toFixed(1) : '0.0';
  switch(type) {
    case 'turnover': {
      const goldPurityItems = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .sort((a: any, b: any) => (b[1]?.net_amount||0) - (a[1]?.net_amount||0))
            .filter(([k]: [string, any]) => k !== 'OTHER')
            .map(([purityKey, val]: [string, any]) => ({
              name: `  ${purityKey}`, display: `AED ${formatNum(val?.net_amount||0)}`, pct: pct(val?.net_amount||0, kpi.gold_turnover||0), indent: true
            }))
        : [];
      return {
        title: 'Turnover Breakdown', totalLabel: 'Total Turnover (Net)',
        totalDisplay: `AED ${formatNum(kpi.turnover_net||0)}`,
        items: [
          {name:'Gold Turnover', display:`AED ${formatNum(kpi.gold_turnover||0)}`, pct: pct(kpi.gold_turnover||0, kpi.turnover_net||0)},
          ...goldPurityItems,
          {name:'Studded Turnover', display:`AED ${formatNum(kpi.studded_turnover||0)}`, pct: pct(kpi.studded_turnover||0, kpi.turnover_net||0)},
        ]
      };
    }
    case 'avg_turnover':
      return {
        title: 'Avg Turnover/Day', totalLabel: 'Avg Turnover/Day',
        totalDisplay: `AED ${formatNum(kpi.avg_turnover||0)}`,
        items: [
          {name:'Avg Gold Turnover', display:`AED ${formatNum(kpi.avg_gold_turnover||0)}`, pct: pct(kpi.avg_gold_turnover||0, kpi.avg_turnover||0)},
          {name:'Avg Studded Turnover', display:`AED ${formatNum(kpi.avg_studded_turnover||0)}`, pct: pct(kpi.avg_studded_turnover||0, kpi.avg_turnover||0)},
        ]
      };
    case 'gold_wt': {
      const purityItems = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .sort((a: any, b: any) => (b[1]?.gross_wt||0) - (a[1]?.gross_wt||0))
            .filter(([k]: [string, any]) => k !== 'OTHER')
            .map(([purityKey, val]: [string, any]) => ({
              name: purityKey, display: `${(val?.gross_wt||0).toFixed(3)} gm`, pct: pct(val?.gross_wt||0, kpi.total_gold_weight||0), drillPurity: purityKey
            }))
        : [];
      return {
        title: 'Gold Weight Breakdown', totalLabel: 'Total Gold Gross Weight',
        totalDisplay: `${(kpi.total_gold_weight||0).toFixed(3)} gm`,
        items: purityItems
      };
    }
    case 'avg_gold_wt':
      return {
        title: 'Avg Gold Weight/Day', totalLabel: 'Avg Gold Weight/Day',
        totalDisplay: `${(kpi.avg_weight||0).toFixed(3)} gm`,
        items: [
          {name:'Avg Gold Jewellery', display:`${(kpi.avg_gjw_weight||0).toFixed(3)} gm`, pct: pct(kpi.avg_gjw_weight||0, kpi.avg_weight||0)},
          {name:'Avg Gold Coins & Bars', display:`${(kpi.avg_gcgb_weight||0).toFixed(3)} gm`, pct: pct(kpi.avg_gcgb_weight||0, kpi.avg_weight||0)},
        ]
      };
    case 'studded': {
      const STUDDED_ARTICLE_MAP: Record<string,string> = {'Diamond Jewellery':'DJW','Precious Stone':'PRJW','Uncut Diamond':'UDJW','Platinum Jewellery':'PTJW'};
      const items = kpi.studded_breakdown ? Object.entries(kpi.studded_breakdown).sort((a:any,b:any) => b[1]-a[1]).map(([name, val]: [string, any]) => ({
        name, display:`AED ${formatNum(val)}`, pct: pct(val, kpi.diamond_silver_value||0), drillStuddedArticle: STUDDED_ARTICLE_MAP[name] || undefined
      })) : [];
      return {
        title: 'Studded Breakdown', totalLabel: 'Total Studded',
        totalDisplay: `AED ${formatNum(kpi.diamond_silver_value||0)}`, items
      };
    }
    case 'avg_studded': {
      const items = kpi.avg_studded_breakdown ? Object.entries(kpi.avg_studded_breakdown).sort((a:any,b:any) => b[1]-a[1]).map(([name, val]: [string, any]) => ({
        name:`Avg ${name}`, display:`AED ${formatNum(val)}`, pct: pct(val, kpi.avg_studded||0)
      })) : [];
      return {
        title: 'Avg Studded/Day', totalLabel: 'Avg Studded/Day',
        totalDisplay: `AED ${formatNum(kpi.avg_studded||0)}`, items
      };
    }
    case 'profit': {
      // Build gold purity table data (22K, 18K, 24K rows with columns)
      const goldPurityTable = kpi.gold_purity_breakdown
        ? Object.entries(kpi.gold_purity_breakdown)
            .filter(([_, v]: [string, any]) => v.net_amount > 0)
            .sort((a: any, b: any) => (b[1].net_amount || 0) - (a[1].net_amount || 0))
            .map(([purity, v]: [string, any]) => ({
              purity,
              making_profit: v.making_profit || 0,
              making_pct: v.making_profit_pct || 0,
              discount: v.discount || 0,
              discount_pct: v.discount_pct || 0,
            }))
        : [];
      // Build studded profit sub-items from breakdown (now objects with making/discount)
      const studdedArticleTable = kpi.studded_profit_breakdown
        ? Object.entries(kpi.studded_profit_breakdown)
            .filter(([_, v]: [string, any]) => (typeof v === 'object' ? v.net_amount > 0 : v > 0))
            .sort((a: any, b: any) => {
              const aProfit = typeof a[1] === 'object' ? (a[1].profit || 0) : a[1];
              const bProfit = typeof b[1] === 'object' ? (b[1].profit || 0) : b[1];
              return bProfit - aProfit;
            })
            .map(([name, val]: [string, any]) => {
              if (typeof val === 'object') {
                return { purity: name, profit: val.profit || 0, discount: val.discount || 0, special_pct: val.special_discount_pct || 0, special_label: val.special_discount_label || '-', net_discount_pct: val.net_discount_pct || 0 };
              }
              return { purity: name, profit: val, discount: 0, special_pct: 0, special_label: '-', net_discount_pct: 0 };
            })
        : [];
      // Build studded purity table data
      const studdedPurityTable = kpi.studded_purity_breakdown
        ? Object.entries(kpi.studded_purity_breakdown)
            .filter(([_, v]: [string, any]) => v.net_amount > 0)
            .sort((a: any, b: any) => (b[1].profit || 0) - (a[1].profit || 0))
            .map(([purity, v]: [string, any]) => ({
              purity,
              profit: v.profit || 0,
              discount: v.discount || 0,
              discount_pct: v.discount_pct || 0,
            }))
        : [];
      return {
        title: 'Gross Profit Breakdown', totalLabel: 'Total Gross Profit',
        totalDisplay: `AED ${formatNum(kpi.gross_profit||0)}`,
        items: [
          {name:'Gold Gross Profit', display:`AED ${formatNum(kpi.gold_gross_profit||kpi.gold_making_profit||0)}`, pct: pct(kpi.gold_gross_profit||kpi.gold_making_profit||0, kpi.gross_profit||0)},
          {name:'  Making Profit', display:`AED ${formatNum(kpi.gold_making_profit||0)}`, pct: pct(kpi.gold_making_profit||0, kpi.gold_gross_profit||kpi.gold_making_profit||0), indent: true},
          ...(goldPurityTable.length > 0 ? [{type: 'purity_table', tableType: 'gold', data: goldPurityTable, name: '_gold_table_'}] : []),
          ...(kpi.gold_stone_profit ? [{name:'  Stone Profit', display:`AED ${formatNum(kpi.gold_stone_profit||0)}`, pct: pct(kpi.gold_stone_profit||0, kpi.gold_gross_profit||kpi.gold_making_profit||0), indent: true}] : []),
          {name:'Studded Profit', display:`AED ${formatNum(kpi.diamond_profit||0)}`, pct: pct(kpi.diamond_profit||0, kpi.gross_profit||0)},
          ...(studdedArticleTable.length > 0 ? [{type: 'purity_table', tableType: 'studded_article', data: studdedArticleTable, name: '_studded_article_table_'}] : []),
          ...(studdedPurityTable.length > 0 ? [{type: 'purity_table', tableType: 'studded', data: studdedPurityTable, name: '_studded_table_'}] : []),
        ]
      };
    }
    case 'profit_margin': {
      const overallMargin = kpi.total_sales > 0 ? ((kpi.gross_profit||0)/(kpi.total_sales)*100) : 0;
      const goldMargin = kpi.gold_turnover > 0 ? ((kpi.gold_gross_profit||kpi.gold_making_profit||0)/(kpi.gold_turnover)*100) : 0;
      const studdedMargin = kpi.studded_turnover > 0 ? ((kpi.diamond_profit||0)/(kpi.studded_turnover)*100) : 0;
      return {
        title: 'Gross Margin Breakdown', totalLabel: 'Overall Gross Margin',
        totalDisplay: `${overallMargin.toFixed(1)}%`,
        items: [
          {name:'Gold Gross Margin', display:`${goldMargin.toFixed(1)}%`, pct: pct(goldMargin, overallMargin)},
          {name:'Studded Gross Margin', display:`${studdedMargin.toFixed(1)}%`, pct: pct(studdedMargin, overallMargin)},
        ]
      };
    }
    case 'bills':
      return {
        title: 'Bills Breakdown', totalLabel: 'Total Bills',
        totalDisplay: `${kpi.total_bills||0}`,
        items: [
          {name:'Gold Bills', display:`${kpi.gold_bills||0}`, pct: pct(kpi.gold_bills||0, kpi.total_bills||0)},
          {name:'Studded Bills', display:`${kpi.studded_bills||0}`, pct: pct(kpi.studded_bills||0, kpi.total_bills||0)},
        ]
      };
    case 'avg_bills':
      return {
        title: 'Avg Bills/Day', totalLabel: 'Avg Bills/Day',
        totalDisplay: `${formatNum(kpi.avg_bills||0)}`,
        items: [
          {name:'Avg Gold Bills', display:`${formatNum(kpi.avg_gold_bills||0)}`, pct: pct(kpi.avg_gold_bills||0, kpi.avg_bills||0)},
          {name:'Avg Studded Bills', display:`${formatNum(kpi.avg_studded_bills||0)}`, pct: pct(kpi.avg_studded_bills||0, kpi.avg_bills||0)},
        ]
      };
    // v212.0 (16/05/2026): Gold Making Discount drill-down — surfaces the
    // combined % + GJW vs GCGB split + per-branch breakdown the user asked
    // for. Tier colour on the % cells matches the PDF (green ≤30% / amber
    // 30-50% / red ≥50%) so the mobile and PDF views tell the same story.
    case 'gold_discount': {
      const gmd = kpi.gold_making_discount || {};
      if (!gmd.available) {
        return {
          title: 'Gold Making Discount', totalLabel: 'Status',
          totalDisplay: 'Not available for this period',
          items: [
            {name:'No "Making Amt." data found', display:'Re-upload the gold-sales Excel', pct: 0},
          ]
        };
      }
      const combined = gmd.combined || {};
      const gjw = (gmd.by_article && gmd.by_article.GJW) || {};
      const gcgb = (gmd.by_article && gmd.by_article.GCGB) || {};
      const tierColor = (t: string) => t === 'red' ? '#B91C1C' : t === 'amber' ? '#B45309' : '#15803D';
      const items: any[] = [
        {name: 'GJW — Gold Jewellery',
         display: `${(gjw.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(gjw.discount_aed||0)}`,
         pct: pct(gjw.discount_aed||0, combined.discount_aed||0),
         color: tierColor(gjw.tier || 'amber')},
        {name: 'GCGB — Coins & Bars',
         display: `${(gcgb.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(gcgb.discount_aed||0)}`,
         pct: pct(gcgb.discount_aed||0, combined.discount_aed||0),
         color: tierColor(gcgb.tier || 'amber')},
      ];
      (gmd.by_branch || []).forEach((b: any) => {
        items.push({
          name: `Branch · ${b.branch}`,
          display: `${(b.discount_pct ?? 0).toFixed(1)}% · AED ${formatNum(b.discount_aed||0)}`,
          pct: pct(b.discount_aed||0, combined.discount_aed||0),
          color: tierColor(b.tier || 'amber'),
        });
      });
      return {
        title: 'Gold Making Discount',
        totalLabel: `Discount % (${gmd.thresholds?.green ?? 30}% / ${gmd.thresholds?.amber ?? 50}% thresholds)`,
        totalDisplay: `${(combined.discount_pct ?? 0).toFixed(1)}%`,
        items,
      };
    }
    default: return null;
  }
}

function BreakdownModal({activeType, kpi, onClose, filterParams, periodInfo, dashboardData}: {activeType: string|null, kpi: any, onClose: () => void, filterParams?: any, periodInfo?: any, dashboardData?: any}) {
  const config = getBreakdownConfig(activeType||'', kpi);
  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canExport = hasPermission('sales_dashboard', 'export');
  // v213.41 (20/05/2026): user feedback — the secondary breakdown modals
  // (Bills, Studded, Gold Weight, AVG x/Day, etc.) used to all carry
  // Download PDF / Download Excel / Email PDF / Email Excel controls,
  // creating UI clutter. Directors only ever export the FULL sales
  // report (the "Turnover (Net)" modal); for the secondary breakdowns
  // they just want to inspect the numbers. We now gate every download /
  // email control behind `canExportHere` so they appear ONLY when the
  // user opened the Turnover breakdown — everywhere else the modal is
  // pure read-only inspection.
  const canExportHere = canExport && activeType === 'turnover';
  // v213.42 (20/05/2026): Export-scope mini-bar — lets the user tweak
  // the branch + article filter just for the download, without losing
  // their place on the dashboard. Initialised from the dashboard's
  // current filterParams so opening the modal and tapping Download
  // immediately gives them the SAME scope they're already viewing —
  // the picker is opt-in only when they want a different combination.
  //
  // - exportScopeBranches  []        ⇒  all branches (default)
  //                         [HAMDAN] ⇒  one branch
  //                         [HAMDAN, KARAMA] ⇒ two
  // - exportScopeArticles  similar, [] = all article types.
  const [exportScopeBranches, setExportScopeBranches] = useState<string[]>(() => {
    const b = filterParams?.branch;
    return (b && b !== 'all') ? String(b).split(',').filter(Boolean) : [];
  });
  const [exportScopeArticles, setExportScopeArticles] = useState<string[]>(() => {
    const a = filterParams?.article_type;
    return a ? String(a).split(',').filter(Boolean) : [];
  });
  const [showExportBranchPicker, setShowExportBranchPicker] = useState(false);
  const [showExportArticlePicker, setShowExportArticlePicker] = useState(false);
  const [showExportScopeBar, setShowExportScopeBar] = useState(false);
  // Compute the effective filterParams used by both the pre-warm useEffect
  // and the actual download URL builder. Stable identity via useMemo so
  // the dependency arrays don't churn on every render.
  const effectiveFilterParams = React.useMemo(() => ({
    ...filterParams,
    branch: exportScopeBranches.length > 0 ? exportScopeBranches.join(',') : 'all',
    article_type: exportScopeArticles.length > 0 ? exportScopeArticles.join(',') : '',
  }), [filterParams, exportScopeBranches, exportScopeArticles]);
  // Article-type labels — fixed enum matching the backend ARTICLE_LABELS.
  // Keep this list in sync with /app/backend/routes/sales_dashboard.py
  // ARTICLE_LABELS (only 6 article types are ever sold by Nishka).
  const ARTICLE_OPTIONS = [
    {key: 'GJW',  label: 'GJW · Gold Jewellery'},
    {key: 'GCGB', label: 'GCGB · Coins & Bars'},
    {key: 'DJW',  label: 'DJW · Diamond Jewellery'},
    {key: 'PRJW', label: 'PRJW · Precious Stone'},
    {key: 'UDJW', label: 'UDJW · Uncut Diamond'},
    {key: 'PTJW', label: 'PTJW · Platinum Jewellery'},
  ];
  // Pull available branches from the dashboardData prop, falling back to
  // the parent dashboard's branch_breakdown which is always the user-
  // scoped list (Director 098 → just HAMDAN, Chairman 001 → all 7).
  const availableBranches: string[] = React.useMemo(() => {
    const raw = (dashboardData?.branch_breakdown || []).map((b: any) => b?.branch).filter(Boolean);
    return Array.from(new Set(raw));
  }, [dashboardData]);
  // Human-readable scope label for the mini-bar header
  const scopeLabelParts: string[] = [];
  if (exportScopeBranches.length === 0) scopeLabelParts.push('All branches');
  else if (exportScopeBranches.length === 1) scopeLabelParts.push(exportScopeBranches[0]);
  else scopeLabelParts.push(`${exportScopeBranches.length} branches`);
  if (exportScopeArticles.length === 0) scopeLabelParts.push('All articles');
  else if (exportScopeArticles.length === 1) scopeLabelParts.push(exportScopeArticles[0]);
  else scopeLabelParts.push(`${exportScopeArticles.length} articles`);
  // Compare to dashboard scope — used to surface a "(changed)" hint that
  // helps users notice when their mini-bar diverges from the dashboard.
  const dashboardBranches = (filterParams?.branch && filterParams.branch !== 'all') ? String(filterParams.branch).split(',') : [];
  const dashboardArticles = filterParams?.article_type ? String(filterParams.article_type).split(',') : [];
  const isScopeChanged = (
    JSON.stringify([...exportScopeBranches].sort()) !== JSON.stringify([...dashboardBranches].sort())
    || JSON.stringify([...exportScopeArticles].sort()) !== JSON.stringify([...dashboardArticles].sort())
  );
  const resetExportScope = () => {
    setExportScopeBranches(dashboardBranches);
    setExportScopeArticles(dashboardArticles);
  };
  // v213.43 (20/05/2026): Export-scope presets — up to 3 slots, originally
  // persisted ONLY via AsyncStorage so were per-device.
  // v213.44 (20/05/2026): now also synced to the backend via
  // /api/sales-dashboard/export-presets/{employee_id} so a director's
  // chips follow them across web → iOS → Android. AsyncStorage stays as
  // a fast-render cache (chips appear instantly on next mount while the
  // backend roundtrip is in flight) — when the network response arrives
  // it wins (single source of truth).
  type ExportPreset = {id: string; label: string; branches: string[]; articles: string[]};
  const PRESETS_KEY = 'nishka.exportScope.presets.v1';
  const [exportPresets, setExportPresets] = useState<ExportPreset[]>([]);
  // Auto-generated label from the current selection — keeps the chip
  // text compact (single branch + article, otherwise count). The user
  // never has to type anything.
  const autoLabel = React.useMemo(() => {
    const b = exportScopeBranches;
    const a = exportScopeArticles;
    const bp = b.length === 0 ? 'All branches' : b.length === 1 ? b[0] : `${b.length} branches`;
    const ap = a.length === 0 ? 'All articles' : a.length === 1 ? a[0] : `${a.length} articles`;
    return `${bp} · ${ap}`;
  }, [exportScopeBranches, exportScopeArticles]);
  // 1. Quick-render: hydrate from AsyncStorage immediately
  // 2. Then fetch the canonical list from backend (network wins on conflict)
  // The async sequence below tolerates either side failing — if AsyncStorage
  // is empty and the backend is offline, the user just starts fresh (no
  // crash, no orphan chips).
  React.useEffect(() => {
    let mounted = true;
    AsyncStorage.getItem(PRESETS_KEY)
      .then((raw) => {
        if (!mounted || !raw) return;
        try {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) setExportPresets(parsed.slice(0, 3));
        } catch {}
      })
      .catch(() => {});
    // Backend hydration
    const eid = filterParams?.employee_id;
    if (!eid) return () => { mounted = false; };
    api.get(`/sales-dashboard/export-presets/${encodeURIComponent(eid)}`)
      .then((r) => {
        if (!mounted) return;
        const server = (r.data?.presets || []) as ExportPreset[];
        // Network wins — overwrite local cache.
        setExportPresets(server.slice(0, 3));
        AsyncStorage.setItem(PRESETS_KEY, JSON.stringify(server.slice(0, 3))).catch(() => {});
      })
      .catch(() => {}); // tolerate offline — UI still works via cache
    return () => { mounted = false; };
  }, [filterParams?.employee_id]);
  const persistPresets = (next: ExportPreset[]) => {
    setExportPresets(next);
    // Optimistic: update cache + UI instantly, fire-and-forget the backend.
    // On failure the next mount's backend fetch will reconcile.
    AsyncStorage.setItem(PRESETS_KEY, JSON.stringify(next)).catch(() => {});
    const eid = filterParams?.employee_id;
    if (eid) {
      api.put(`/sales-dashboard/export-presets/${encodeURIComponent(eid)}`, {presets: next})
        .catch(() => {});
    }
  };
  const saveCurrentAsPreset = () => {
    // De-dupe: if a preset already matches this exact scope, surface it
    // instead of creating a duplicate. Comparison is order-insensitive.
    const matches = (p: ExportPreset) =>
      JSON.stringify([...p.branches].sort()) === JSON.stringify([...exportScopeBranches].sort())
      && JSON.stringify([...p.articles].sort()) === JSON.stringify([...exportScopeArticles].sort());
    if (exportPresets.some(matches)) return;
    const newPreset: ExportPreset = {
      id: `${Date.now()}`,
      label: autoLabel,
      branches: [...exportScopeBranches],
      articles: [...exportScopeArticles],
    };
    // LRU: newest first, max 3
    persistPresets([newPreset, ...exportPresets].slice(0, 3));
  };
  const applyPreset = (p: ExportPreset) => {
    setExportScopeBranches([...p.branches]);
    setExportScopeArticles([...p.articles]);
  };
  const deletePreset = (id: string) => {
    persistPresets(exportPresets.filter(p => p.id !== id));
  };
  // Is the current selection equal to a saved preset? Used to highlight
  // the active preset chip.
  const activePresetId = React.useMemo(() => {
    const m = exportPresets.find(p =>
      JSON.stringify([...p.branches].sort()) === JSON.stringify([...exportScopeBranches].sort())
      && JSON.stringify([...p.articles].sort()) === JSON.stringify([...exportScopeArticles].sort())
    );
    return m?.id || null;
  }, [exportPresets, exportScopeBranches, exportScopeArticles]);
  const [downloading, setDownloading] = useState<string|null>(null);
  // v213.5 (19/05/2026): Download-complete toast — gives directors clear
  // visual confirmation that the file actually saved to their Downloads
  // folder. Without this they were anxiously refreshing thinking nothing
  // happened (anchor-click downloads happen silently in the browser tray,
  // not in-page). Auto-clears after 5s.
  const [downloadToast, setDownloadToast] = useState<{filename: string, sizeKb: number, fmt: 'pdf'|'excel'} | null>(null);
  React.useEffect(() => {
    if (!downloadToast) return;
    const t = setTimeout(() => setDownloadToast(null), 5000);
    return () => clearTimeout(t);
  }, [downloadToast]);
  // v213.6 (19/05/2026): Recent Downloads tray — keeps the last 5 reports
  // the user downloaded (across sessions, persisted to localStorage). One
  // click re-downloads via the SAME `url` — within 5 min that hits the
  // server cache and downloads instantly, with no PDF rebuild required.
  // Helps directors who export the same monthly report repeatedly without
  // having to re-pick filters every time.
  type RecentDownload = { filename: string; sizeKb: number; fmt: 'pdf'|'excel'; url: string; at: number };
  const [recents, setRecents] = useState<RecentDownload[]>(() => {
    if (typeof window === 'undefined') return [];
    try {
      const raw = window.localStorage.getItem('nishka_recent_downloads_v1');
      const arr = raw ? JSON.parse(raw) : [];
      return Array.isArray(arr) ? arr.slice(0, 5) : [];
    } catch { return []; }
  });
  const [recentsOpen, setRecentsOpen] = useState(false);
  const pushRecent = React.useCallback((item: RecentDownload) => {
    setRecents((prev) => {
      // Dedupe by URL (same report should not appear twice — bump it to top).
      const filtered = prev.filter((r) => r.url !== item.url);
      const next = [item, ...filtered].slice(0, 5);
      try {
        if (typeof window !== 'undefined') {
          window.localStorage.setItem('nishka_recent_downloads_v1', JSON.stringify(next));
        }
      } catch {}
      return next;
    });
  }, []);
  const removeRecent = React.useCallback((url: string) => {
    setRecents((prev) => {
      const next = prev.filter((r) => r.url !== url);
      try {
        if (typeof window !== 'undefined') {
          window.localStorage.setItem('nishka_recent_downloads_v1', JSON.stringify(next));
        }
      } catch {}
      return next;
    });
  }, []);
  // Re-download a remembered report. Uses the exact stored URL so the
  // server cache key matches and the response is instant when the cache
  // is still warm (5-min TTL). Falls back to a fresh build if expired.
  const redownload = React.useCallback(async (item: RecentDownload) => {
    if (downloading || typeof window === 'undefined') return;
    setDownloading(item.fmt);
    const ctrl = new AbortController();
    const hardTimeout = setTimeout(() => ctrl.abort(), 4 * 60 * 1000);
    try {
      const res = await fetch(item.url, { signal: ctrl.signal });
      if (!res.ok) {
        const detailText = await res.text().catch(() => '');
        throw new Error(`HTTP ${res.status}${detailText ? ` — ${detailText.slice(0, 200)}` : ''}`);
      }
      const blob = await res.blob();
      const cd = res.headers.get('content-disposition') || '';
      const fnameMatch = cd.match(/filename="([^"]+)"/);
      const fname = fnameMatch?.[1] || item.filename;
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
      const sizeKb = Math.max(1, Math.round(blob.size / 1024));
      setDownloadToast({ filename: fname, sizeKb, fmt: item.fmt });
      pushRecent({ ...item, filename: fname, sizeKb, at: Date.now() });
    } catch (e: any) {
      const isAbort = e?.name === 'AbortError';
      window.alert(isAbort
        ? `Re-download timed out after 4 minutes.`
        : `Re-download failed: ${e?.message || 'unknown error'}`);
    } finally {
      clearTimeout(hardTimeout);
      setDownloading(null);
      setRecentsOpen(false);
    }
  }, [downloading, pushRecent]);
  const [productDrill, setProductDrill] = useState<{purity: string, products: any[], articleType?: string, articleLabel?: string} | null>(null);
  // v213.10 (19/05/2026): client-side sort + search + top-movers filter for
  // the Purity Products screen. Backend sort is also wired (via the new
  // /v2/purity-products-export endpoint) but the in-app list filters
  // locally for instant feedback — only the Download buttons pass the
  // chosen sort/filter to the server so the exported file matches what
  // the user is currently looking at on screen.
  const [productSort, setProductSort] = useState<'amount'|'weight'|'items'|'name'>('amount');
  const [productSortDir, setProductSortDir] = useState<'asc'|'desc'>('desc');
  const [productSearch, setProductSearch] = useState('');
  const [productTopMoversOnly, setProductTopMoversOnly] = useState(false);
  // v213.15 (19/05/2026): Group-by tabs on the Products page — same
  // pivot options as the Stock Drill modal (Supplier / Sub-Brand /
  // Collection / Gender / Category / Sub-Category / Metal Color). When
  // anything other than 'product' is selected the productDrill data is
  // re-fetched from the backend with `group_by=<key>` and the rows
  // are now per-supplier (or whatever the user picked) instead of
  // per-product. Reset to 'product' on every new purity drill.
  const [productGroupBy, setProductGroupBy] = useState<'product'|'supplier_name'|'sub_brand'|'collection'|'gender'|'category'|'sub_category'|'metal_color'>('product');
  // v213.15: refetch the products list when the group_by tab changes
  // (only when a drill is already open — initial drill from
  // handlePurityTap fetches with group_by=product).
  React.useEffect(() => {
    if (!productDrill || !filterParams) return;
    if (productGroupBy === 'product') return; // initial state, no refetch
    let cancelled = false;
    (async () => {
      try {
        setLoadingProducts(true);
        let url = `/sales-dashboard/v2/purity-products?employee_id=${filterParams.employee_id}&purity=${productDrill.purity}&period=${filterParams.period}&year=${filterParams.year}&group_by=${productGroupBy}`;
        if (productDrill.articleType) url += `&article_type=${productDrill.articleType}`;
        if (filterParams.month) url += `&month=${filterParams.month}`;
        if (filterParams.from_date) url += `&from_date=${filterParams.from_date}`;
        if (filterParams.to_date) url += `&to_date=${filterParams.to_date}`;
        if (filterParams.branch) url += `&branch=${encodeURIComponent(filterParams.branch)}`;
        const res = await api.get(url);
        if (!cancelled) {
          setProductDrill(prev => prev ? {...prev, products: res.data.products || []} : prev);
        }
      } catch {}
      if (!cancelled) setLoadingProducts(false);
    })();
    return () => { cancelled = true; };
  }, [productGroupBy]);
  // v213.10 (19/05/2026): Download handler for the Purity Products page.
  // Mirrors the same robust fetch+blob+toast flow used by the main Sales
  // PDF download (see `handleDownload` above) — passes the current sort,
  // search and top-movers state to the backend so the exported file
  // matches exactly what the user sees on screen. Re-uses the same
  // `downloading` state so the button shows the same elapsed spinner.
  const handleProductsDownload = async (format: 'pdf' | 'excel') => {
    if (!productDrill || !filterParams?.employee_id) return;
    setDownloading(format);
    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
      ? 'https://nishka-backend.onrender.com/api'
      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
    const yr = filterParams.year || new Date().getFullYear();
    const mo = filterParams.month || 0;
    const dateQs = (filterParams.period === 'custom' && filterParams.from_date && filterParams.to_date)
      ? `&from_date=${filterParams.from_date}&to_date=${filterParams.to_date}`
      : '';
    const fmt = format === 'pdf' ? 'pdf' : 'xlsx';
    const url =
      `${baseUrl}/sales-dashboard/v2/purity-products-export` +
      `?employee_id=${encodeURIComponent(filterParams.employee_id)}` +
      `&purity=${encodeURIComponent(productDrill.purity)}` +
      `&format=${fmt}&period=${filterParams.period}&year=${yr}` +
      (mo ? `&month=${mo}` : '') + dateQs +
      (filterParams.branch && filterParams.branch !== 'all' ? `&branch=${encodeURIComponent(filterParams.branch)}` : '') +
      (productDrill.articleType ? `&article_type=${encodeURIComponent(productDrill.articleType)}` : '') +
      `&sort=${productSort}&sort_dir=${productSortDir}` +
      (productSearch.trim() ? `&search=${encodeURIComponent(productSearch.trim())}` : '') +
      (productTopMoversOnly ? '&top_movers_only=true' : '') +
      `&group_by=${productGroupBy}`;
    try {
      if (Platform.OS === 'web' && typeof window !== 'undefined') {
        const ctrl = new AbortController();
        const hardTimeout = setTimeout(() => ctrl.abort(), 90 * 1000);
        try {
          const res = await fetch(url, { signal: ctrl.signal });
          if (!res.ok) {
            const detailText = await res.text().catch(() => '');
            throw new Error(`HTTP ${res.status}${detailText ? ` — ${detailText.slice(0, 200)}` : ''}`);
          }
          const blob = await res.blob();
          const cd = res.headers.get('content-disposition') || '';
          const fnameMatch = cd.match(/filename="([^"]+)"/);
          const fname = fnameMatch?.[1] || `${productDrill.purity}_Products.${fmt}`;
          const blobUrl = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = blobUrl;
          a.download = fname;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
          const sizeKb = Math.max(1, Math.round(blob.size / 1024));
          setDownloadToast({ filename: fname, sizeKb, fmt: format });
          pushRecent({ filename: fname, sizeKb, fmt: format, url, at: Date.now() });
        } finally {
          clearTimeout(hardTimeout);
        }
      } else {
        const { Linking } = require('react-native');
        await Linking.openURL(url);
      }
    } catch (e: any) {
      console.error('[ProductsExport] failed', e);
      const isAbort = e?.name === 'AbortError';
      const msg = isAbort
        ? `${format.toUpperCase()} timed out after 90s.`
        : `${format.toUpperCase()} failed: ${e?.message || 'unknown error'}.`;
      if (typeof window !== 'undefined') window.alert(msg);
    } finally {
      setDownloading(null);
    }
  };

  // Reset these filters whenever a new purity drill is opened — otherwise
  // a stale search term from the previous purity confuses the user.
  React.useEffect(() => {
    if (productDrill) {
      setProductSort('amount');
      setProductSortDir('desc');
      setProductSearch('');
      setProductTopMoversOnly(false);
      setProductGroupBy('product');  // v213.15
    }
  }, [productDrill?.purity, productDrill?.articleType]);
  const [purityDrill, setPurityDrill] = useState<{articleType: string, label: string, purities: any[]} | null>(null);
  const [categoryDrill, setCategoryDrill] = useState<{product: string, purity: string, categories: any[], articleType?: string} | null>(null);
  // v212.2 (18/05/2026): Level-4 stock-item drill — itemized rows with all
  // stock attributes (supplier, sub-brand, gender, sub-category, metal color,
  // collection). User-approved scope: flat by default, with chips at the top
  // to pivot (Group by Supplier / Sub-Brand / Collection / Gender / etc).
  const [stockDrill, setStockDrill] = useState<{
    purity: string, product?: string, articleType?: string, category?: string,
    groupBy: string | null, data: any, loading: boolean,
  } | null>(null);
  // v213.11 (19/05/2026): Stock-Drill toolkit state — Search + Sort
  // (mirrors the Purity Products page state shape so the UX is
  // consistent across drilldowns). Auto-resets when a new drill opens.
  // v213.28 (19/05/2026): sort + sort-direction now persisted per-device
  // in AsyncStorage. Search is intentionally NOT persisted — it's a
  // stateful query, not a preference.
  const STOCK_SORT_PREF_KEY = 'nishka.stockDrill.sort.v1';
  const [stockSort, setStockSort] = useState<'amount'|'weight'|'pcs'|'date'|'product'|'supplier'>('amount');
  const [stockSortDir, setStockSortDir] = useState<'asc'|'desc'>('desc');
  const [stockSearch, setStockSearch] = useState('');
  const [stockSortPrefLoaded, setStockSortPrefLoaded] = useState(false);
  React.useEffect(() => {
    (async () => {
      try {
        const raw = await AsyncStorage.getItem(STOCK_SORT_PREF_KEY);
        if (raw) {
          const [s, d] = raw.split('|');
          const validSort = ['amount','weight','pcs','date','product','supplier'];
          const validDir  = ['asc','desc'];
          if (validSort.includes(s)) setStockSort(s as any);
          if (validDir.includes(d))  setStockSortDir(d as any);
        }
      } catch {}
      setStockSortPrefLoaded(true);
    })();
  }, []);
  React.useEffect(() => {
    if (stockDrill) {
      // v213.28: don't clobber the persisted sort on every drill open —
      // only reset the search input (which is per-drill, not a pref).
      setStockSearch('');
    }
  }, [stockDrill?.purity, stockDrill?.product, stockDrill?.articleType]);
  // Persist sort changes (debounced via React batching — fires once per render).
  React.useEffect(() => {
    if (!stockSortPrefLoaded) return; // skip the initial load tick
    AsyncStorage.setItem(STOCK_SORT_PREF_KEY, `${stockSort}|${stockSortDir}`).catch(() => {});
  }, [stockSort, stockSortDir, stockSortPrefLoaded]);
  // v213.27 (19/05/2026): persist the last group-by chip choice so directors
  // who always pivot by Supplier (or Sub-Brand, etc) don't have to re-tap
  // every drilldown. `null` means the user explicitly chose the flat "Items"
  // view last — that's a deliberate preference too, so we preserve it.
  // Sentinel `undefined` = pref not loaded yet (still reading from
  // AsyncStorage). Persists per-device, not per-user — that's fine, the
  // mobile app is single-user-per-device.
  const STOCK_GROUPBY_PREF_KEY = 'nishka.stockDrill.lastGroupBy.v1';
  const [lastGroupByPref, setLastGroupByPref] = useState<string | null | undefined>(undefined);
  React.useEffect(() => {
    (async () => {
      try {
        const v = await AsyncStorage.getItem(STOCK_GROUPBY_PREF_KEY);
        // Stored values: 'supplier' / 'sub_brand' / 'gender' / 'collection' / ... / '' (= null/items)
        setLastGroupByPref(v === null ? null : (v === '' ? null : v));
      } catch { setLastGroupByPref(null); }
    })();
  }, []);
  const [loadingProducts, setLoadingProducts] = useState(false);
  const [loadingPurity, setLoadingPurity] = useState(false);
  const [loadingCategories, setLoadingCategories] = useState(false);

  const handlePurityTap = async (purity: string, articleType?: string) => {
    if (!filterParams) return;
    setLoadingProducts(true);
    try {
      let url = `/sales-dashboard/v2/purity-products?employee_id=${filterParams.employee_id}&purity=${purity}&period=${filterParams.period}&year=${filterParams.year}`;
      if (articleType) url += `&article_type=${articleType}`;
      if (filterParams.month) url += `&month=${filterParams.month}`;
      if (filterParams.from_date) url += `&from_date=${filterParams.from_date}`;
      if (filterParams.to_date) url += `&to_date=${filterParams.to_date}`;
      if (filterParams.branch) url += `&branch=${encodeURIComponent(filterParams.branch)}`;
      const res = await api.get(url);
      setProductDrill({purity, products: res.data.products || [], articleType, articleLabel: purityDrill?.label});
    } catch { }
    setLoadingProducts(false);
  };

  const handleStuddedArticleTap = async (articleType: string) => {
    if (!filterParams) return;
    setLoadingPurity(true);
    try {
      let url = `/sales-dashboard/v2/studded-purity?employee_id=${filterParams.employee_id}&article_type=${articleType}&period=${filterParams.period}&year=${filterParams.year}`;
      if (filterParams.month) url += `&month=${filterParams.month}`;
      if (filterParams.from_date) url += `&from_date=${filterParams.from_date}`;
      if (filterParams.to_date) url += `&to_date=${filterParams.to_date}`;
      if (filterParams.branch) url += `&branch=${encodeURIComponent(filterParams.branch)}`;
      const res = await api.get(url);
      setPurityDrill({articleType, label: res.data.label || articleType, purities: res.data.purities || []});
    } catch { }
    setLoadingPurity(false);
  };

  const handleProductTap = async (product: string, purity: string, articleType?: string) => {
    if (!filterParams) return;
    setLoadingCategories(true);
    try {
      let url = `/sales-dashboard/v2/product-categories?employee_id=${filterParams.employee_id}&product=${encodeURIComponent(product)}&purity=${purity}&period=${filterParams.period}&year=${filterParams.year}`;
      if (articleType) url += `&article_type=${articleType}`;
      if (filterParams.month) url += `&month=${filterParams.month}`;
      if (filterParams.from_date) url += `&from_date=${filterParams.from_date}`;
      if (filterParams.to_date) url += `&to_date=${filterParams.to_date}`;
      if (filterParams.branch) url += `&branch=${encodeURIComponent(filterParams.branch)}`;
      const res = await api.get(url);
      const cats = res.data.categories || [];
      // v213.24 (19/05/2026) → v213.25: when there's only ONE (or zero)
      // meaningful category the intermediate "categoryDrill" page is pure
      // friction — for EVERY article_type the data only ever has one
      // "category" row at this level and that row is just the article-
      // type label echoed back (GOLD JEWELLERY / DIAMOND JEWELLERY /
      // PRECIOUS STONES / UNCUT DIAMOND / PLATINUM / GOLD COINS & BARS).
      // User reported it as an unnecessary extra tap on multiple
      // products (22 KARAT BANGLE, 22 KARAT CHUTTY, …). Auto-skip
      // straight to the stock detail in that case. We deliberately do
      // NOT forward the lone category as a backend filter — `articleType`
      // already narrows the query correctly, and the echo label is not
      // a real sub-category in the underlying schema (forwarding it
      // would just produce a 0-row stock detail).
      if (cats.length <= 1) {
        setLoadingCategories(false);
        // v213.27: groupBy intentionally omitted so the user's persisted
        // last-used pivot (Supplier / Sub-Brand / Collection / Gender /
        // …) is auto-applied.
        fetchStockDetail(purity, {
          product,
          articleType,
        });
        return;
      }
      setCategoryDrill({product, purity, categories: cats, articleType});
    } catch { }
    setLoadingCategories(false);
  };

  // v212.2 (18/05/2026): Level-4 — fetch stock-item rows (flat or grouped).
  // Accessible from BOTH Level 2 (product list — "Show all items") AND
  // Level 3 (category list — "Items in <category>"). The chip row inside
  // the modal re-calls this with a different `groupBy` for one-tap pivots.
  const fetchStockDetail = async (
    purity: string,
    args: {product?: string; articleType?: string; category?: string; groupBy?: string | null},
  ) => {
    if (!filterParams) return;
    // v213.27: if the caller did NOT explicitly specify a groupBy (i.e.
    // `undefined`, not `null`), apply the user's persisted preference.
    // Explicit `null` from the chip tap = user just chose "Items" — honour it.
    const effectiveGroupBy: string | null = (args.groupBy === undefined)
      ? (lastGroupByPref === undefined ? null : lastGroupByPref)
      : args.groupBy;
    setStockDrill({purity, ...args, groupBy: effectiveGroupBy, data: null, loading: true});
    try {
      const params = new URLSearchParams({
        employee_id: filterParams.employee_id,
        purity,
        period: filterParams.period,
        year: String(filterParams.year),
      });
      if (args.articleType) params.set("article_type", args.articleType);
      if (args.product)     params.set("product", args.product);
      if (filterParams.month)     params.set("month", String(filterParams.month));
      if (filterParams.from_date) params.set("from_date", filterParams.from_date);
      if (filterParams.to_date)   params.set("to_date", filterParams.to_date);
      if (filterParams.branch)    params.set("branch", filterParams.branch);
      if (effectiveGroupBy)       params.set("group_by", effectiveGroupBy);
      const res = await api.get(`/sales-dashboard/v2/stock-detail?${params.toString()}`);
      setStockDrill({purity, ...args, groupBy: effectiveGroupBy, data: res.data, loading: false});
    } catch (e) {
      setStockDrill({purity, ...args, groupBy: effectiveGroupBy, data: {error: 'Failed to load stock detail'}, loading: false});
    }
  };

  React.useEffect(() => { setProductDrill(null); setPurityDrill(null); setCategoryDrill(null); setStockDrill(null); }, [activeType]);

  // v212.6 (18/05/2026): pre-warm the PDF/Excel server cache when the
  // breakdown modal stays open for ≥2s. User-reported: "PDF DOWNLOAD IS
  // TAKING MORE TIME LIKE MINUTES TO DOWNLOAD" — root cause is the
  // Render free-tier cold-start + ReportLab build (6-30s). By fetching
  // the file silently in the background while the user is still
  // browsing the breakdown, the actual click-to-download tap hits the
  // 5-minute server cache and feels instantaneous.
  //
  // 2-second debounce — if the user closes the modal quickly we don't
  // waste CPU on a download they didn't want.
  //
  // v213.41 (20/05/2026): only pre-warm when the user is on the
  // Turnover modal (the only one with visible download buttons). Pre-
  // warming a PDF for a Bills / Studded / Gold Weight modal — where
  // the buttons no longer exist — would be wasted compute on every
  // tile inspection. The condition mirrors `canExportHere` inside
  // BreakdownModal.
  React.useEffect(() => {
    if (!activeType || activeType !== 'turnover' || !filterParams?.employee_id) return;
    let cancelled = false;
    const t = setTimeout(async () => {
      if (cancelled) return;
      try {
        // v213.7 (19/05/2026): CRITICAL BUG FIX — the pre-warm was firing
        // requests against `https://nishka-backend.onrender.com/api/api/...`
        // (DOUBLE `/api/api/`) because `api.defaults.baseURL` already ends
        // in `/api` (configured in `/app/frontend/services/api.ts` line 28)
        // and the pre-warm was naively appending another `/api`. This
        // produced silent 404s on every modal open and (more importantly)
        // poisoned the browser's connection-keep-alive pool to the
        // backend, occasionally causing the REAL download fetch that
        // followed to stall waiting for a connection. The fix mirrors
        // the exact baseUrl logic used in `handleDownload` below (with
        // the explicit production-hostname check).
        const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
          ? 'https://nishka-backend.onrender.com/api'
          : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
        const yr = filterParams.year || new Date().getFullYear();
        const mo = filterParams.month || 0;
        const dateQs = (filterParams.period === 'custom' && filterParams.from_date && filterParams.to_date)
          ? `&from_date=${filterParams.from_date}&to_date=${filterParams.to_date}` : '';
        let warmUrl: string;
        if (activeType === 'gold') {
          warmUrl =
            `${baseUrl}/sales-dashboard/v2/stock-detail-export` +
            `?employee_id=${encodeURIComponent(filterParams.employee_id)}` +
            `&format=pdf&period=${filterParams.period}&year=${yr}` +
            (filterParams.month ? `&month=${filterParams.month}` : '') +
            dateQs +
            (filterParams.branch && filterParams.branch !== 'all' ? `&branch=${encodeURIComponent(filterParams.branch)}` : '') +
            `&article_type=GJW,GCGB`;
        } else {
          // v213.4 (18/05/2026): MUST mirror the exact querystring used by
          // handleDownload (line ~1308) so the server cache key matches.
          // v213.9 (19/05/2026): Removed `&lite=true`. User is now on Render
          // Standard tier so the 30s edge timeout no longer applies, and
          // the user explicitly asked for the Employee Performance section
          // back in the PDF (which lite mode skipped). Both pre-warm and
          // Download now build the FULL PDF, restoring Top-5 Employees,
          // per-branch ranking tables, Gold Making Discount per-branch
          // breakdowns, and the 6-month historical graph.
          warmUrl =
            `${baseUrl}/sales-dashboard/v2/export-report-direct` +
            `?employee_id=${encodeURIComponent(filterParams.employee_id)}` +
            `&format=pdf&year=${yr}&month=${mo}` + dateQs +
            (effectiveFilterParams.branch && effectiveFilterParams.branch !== 'all' ? `&branches=${encodeURIComponent(effectiveFilterParams.branch)}` : '') +
            (effectiveFilterParams.article_type ? `&article_type=${encodeURIComponent(effectiveFilterParams.article_type)}` : '');
        }
        // HEAD would be cleanest but the endpoint streams the bytes —
        // fire-and-forget GET, ignore the response (cached server-side).
        // AbortController lets us stop the download if user closes modal.
        const ctrl = new AbortController();
        const cancelOnClose = () => ctrl.abort();
        if (cancelled) { cancelOnClose(); return; }
        await fetch(warmUrl, {signal: ctrl.signal}).then(r => r.blob()).catch(() => null);
      } catch {} // best-effort — never surface errors from pre-warm
    }, 2000);
    return () => { cancelled = true; clearTimeout(t); };
    // v213.42: include `effectiveFilterParams.branch / article_type` so a
    // user adjusting the export-scope mini-bar re-warms with the new
    // filter (otherwise the cached PDF would still match the dashboard's
    // unfiltered scope and the actual download would feel slow).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeType, filterParams?.employee_id, filterParams?.period, filterParams?.year, filterParams?.month, filterParams?.from_date, filterParams?.to_date, effectiveFilterParams.branch, effectiveFilterParams.article_type]);

  // v212.6: elapsed-seconds counter shown inside the Download button
  // while generating, so the user knows the server is working (not hung).
  // Without this users hit "Refresh" thinking the page is frozen, which
  // makes the problem worse (cancels the in-flight build).
  //
  // v213.5 (19/05/2026): SAFETY NET — hard auto-clear `downloading` after
  // 5 minutes. This is belt-and-braces protection against ever showing
  // the absurd "Generating... 45810s" spinner the user screenshotted on
  // 19/05/2026 (their tab was open 12.7h with the spinner still ticking).
  // Even if the new fetch-based downloader ever leaks state, this prevents
  // the UI from getting permanently stuck.
  const [downloadElapsed, setDownloadElapsed] = React.useState(0);
  React.useEffect(() => {
    if (!downloading) { setDownloadElapsed(0); return; }
    const t0 = Date.now();
    const id = setInterval(() => setDownloadElapsed(Math.floor((Date.now() - t0) / 1000)), 1000);
    const safety = setTimeout(() => {
      console.warn('[Sales download] safety auto-clear at 5min — spinner state was leaked');
      setDownloading(null);
    }, 5 * 60 * 1000);
    return () => { clearInterval(id); clearTimeout(safety); };
  }, [downloading]);

  // Companion to handleDownload — "Email me when ready" flow. Queues the
  // export server-side so heavy PDFs don't hit Render's 30s request budget;
  // the user gets the file dropped into their inbox the moment it's ready.
  const handleEmailMe = async (format: 'pdf' | 'excel') => {
    if (!filterParams?.employee_id || !kpi) return;
    // v212.4 (18/05/2026): the email-async job runner is wired to the
    // legacy /export-report-async endpoint which builds the full Sales
    // Report — not the itemised stock detail. Until we add an async
    // stock-detail builder (v213 backlog), explain the limitation and
    // point the user to Download Excel which is instant for this view.
    // v213.7 (19/05/2026): CRITICAL BUG FIX — line was `active === 'gold'`
    // but the variable is named `activeType` (the prop name on this
    // `BreakdownModal` component, line 1050). The undefined identifier
    // `active` threw `ReferenceError: active is not defined` BEFORE any
    // try/catch around the URL construction — which means
    // `setDownloading(format)` had already fired but the spinner never
    // got cleared (the throw bypassed every `setDownloading(null)` call
    // including the brand-new `finally` block, since the throw happened
    // OUTSIDE the try). User-visible symptom: "Generating... 45810s"
    // spinner stuck for 12.7 hours. This single 5-char typo caused the
    // entire saga in CHANGELOG entries v213.4 → v213.6.
    if (activeType === 'gold') {
      if (typeof window !== 'undefined') {
        window.alert(
          'Email of itemised Stock Detail is on the way (v213).\n\n' +
          'For now, please use "Download Excel" — the same itemised stock report ' +
          'downloads instantly and you can attach it to an email yourself.'
        );
      }
      return;
    }
    setDownloading(('email-' + format) as any);
    try {
      const res = await api.post(
        `/sales-dashboard/v2/export-report-async?employee_id=${filterParams.employee_id}&format=${format}`,
        { kpi: {...kpi, article_breakdown: dashboardData?.article_breakdown || []}, period_info: {...(periodInfo || {}), last_data_date: dashboardData?.last_data_date || '', branches_selected: dashboardData?.branch_breakdown?.map((b:any) => b.branch) || []}, branch_breakdown: dashboardData?.branch_breakdown || [], salespeople: dashboardData?.salespeople || [], branch_gold_purity: dashboardData?.branch_gold_purity || {}, branch_studded_articles: dashboardData?.branch_studded_articles || {} },
        { timeout: 20000 }
      );
      const { job_id, recipient_email, estimated_seconds } = res.data || {};
      const fmtName = format.toUpperCase();
      const eta = estimated_seconds ? ` (~${estimated_seconds}s)` : '';
      if (typeof window !== 'undefined') {
        window.alert(
          `${fmtName} queued${eta}.\n\nWe'll email it to ${recipient_email} as soon as it's ready.\n\nJob ID: ${job_id}\n\nTip: leave this app open — you don't have to wait here, the email will arrive even if you close the tab.`
        );
      }
    } catch (e: any) {
      const status = e?.response?.status;
      const detail = e?.response?.data?.detail || e?.message || 'Unknown error';
      const msg = status === 400 ? `${detail}` :
                  status === 403 ? 'You don\'t have export permission for Sales Dashboard.' :
                  `Could not queue ${format.toUpperCase()} export${status ? ` (HTTP ${status})` : ''}: ${detail}`;
      console.error('[Sales export-async]', { format, status, code: e?.code, message: e?.message, detail });
      if (typeof window !== 'undefined') window.alert(msg);
    }
    setDownloading(null);
  };

  const handleDownload = async (format: 'pdf' | 'excel', _lite: boolean = false) => {
    if (!filterParams?.employee_id) return;
    setDownloading(format);
    // ROOT-CAUSE FIX (13/05/2026): the legacy `api.post` flow kept failing
    // with "Network Error" on production for some users — most likely
    // edge-proxy / browser-fetch quirks specific to large multipart POSTs.
    // We now use a GET endpoint that re-fetches the dashboard data
    // server-side and streams the file back. The browser handles the
    // download natively via `window.location.href` (or an anchor click on
    // web), bypassing axios / CORS / fetch entirely. Same way every other
    // link-based download on the web works.
    // v213.7 (19/05/2026): Same `.replace(/\/api$/, '')` defensive strip as
    // the pre-warm — `api.defaults.baseURL` already ends in `/api` so
    // appending another `/api` produced `/api/api/` 404s on dev/preview.
    // The production-hostname branch was always correct; only the
    // fallback was broken.
    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
      ? 'https://nishka-backend.onrender.com/api'
      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
    const yr = filterParams.year || new Date().getFullYear();
    const mo = filterParams.month || 0;
    const dateQs =
      (filterParams.period === 'custom' && filterParams.from_date && filterParams.to_date)
        ? `&from_date=${filterParams.from_date}&to_date=${filterParams.to_date}`
        : '';

    // v212.4 (18/05/2026): When the user is in the GOLD WEIGHT BREAKDOWN
    // modal and hits Download PDF / Excel, route to the stock-detail
    // endpoint (purity + all stock attributes) instead of the generic
    // Sales Report. User-reported bug 18/05/2026: "WHEN I CLICK ON
    // PARTICULAR GOLD WIEGHT BREAKDOWN THE SAME PDF OF SALE IS OPENING".
    // v213.7 (19/05/2026): TRUE ROOT CAUSE of "Generating... 45810s".
    // Line was `active === 'gold'` but `active` was never declared in
    // `handleDownload`'s scope — it's `activeType` (the prop name on
    // `BreakdownModal`, line 1050). This `ReferenceError: active is not
    // defined` threw SYNCHRONOUSLY at this exact line, BEFORE any
    // try/catch around the fetch logic. The throw happened AFTER
    // `setDownloading(format)` had already fired (line ~1387) but
    // before any cleanup path. Result: spinner state stuck on 'pdf'
    // forever, elapsed counter ticked up indefinitely → user saw
    // "Generating... 45810s" (12.7 hours). CHANGELOG entries v213.4
    // (cache-key alignment), v213.5 (fetch+blob rewrite), and v213.6
    // (Recent Downloads tray) were all built on top of this still-broken
    // baseline — none of them could fix the user's symptom because the
    // root cause was a 5-character typo none of those changes touched.
    const isGoldStockExport = activeType === 'gold';
    let url: string;
    if (isGoldStockExport) {
      const fmtParam = format === 'pdf' ? 'pdf' : 'xlsx';
      url =
        `${baseUrl}/sales-dashboard/v2/stock-detail-export` +
        `?employee_id=${encodeURIComponent(filterParams.employee_id)}` +
        `&format=${fmtParam}` +
        `&period=${filterParams.period}` +
        `&year=${yr}` +
        (filterParams.month ? `&month=${filterParams.month}` : '') +
        dateQs +
        (filterParams.branch && filterParams.branch !== 'all' ? `&branch=${encodeURIComponent(filterParams.branch)}` : '') +
        // Constrain to gold-bearing article types so Studded rows don't
        // pollute the Gold Weight Breakdown export.
        `&article_type=GJW,GCGB`;
    } else {
      url =
        `${baseUrl}/sales-dashboard/v2/export-report-direct` +
        `?employee_id=${encodeURIComponent(filterParams.employee_id)}` +
        `&format=${format}` +
        `&year=${yr}` +
        `&month=${mo}` +
        dateQs +
        (effectiveFilterParams.branch && effectiveFilterParams.branch !== 'all' ? `&branches=${encodeURIComponent(effectiveFilterParams.branch)}` : '') +
        // v211.6 (16/05/2026): forward the article-type filter so the PDF
        // honours the same filter the user applied on the dashboard.
        // v213.42 (20/05/2026): now uses `effectiveFilterParams` which
        // respects any export-scope mini-bar override the user set.
        (effectiveFilterParams.article_type ? `&article_type=${encodeURIComponent(effectiveFilterParams.article_type)}` : '');
        // v213.9 (19/05/2026): Removed `&lite=true` default. User is on
        // Render Standard tier ($25/mo, 300s timeout, always-on) so the
        // free-tier 30s wall no longer applies. They explicitly asked for
        // the Employee Performance section back in the PDF — which lite
        // mode skipped along with per-branch rankings, Gold Making
        // Discount per-branch breakdowns, and 5 of the 6 months in the
        // historical graph. Default download now builds the FULL report.
    }

    try {
      if (Platform.OS === 'web' && typeof window !== 'undefined') {
        // v213.5 (19/05/2026) — ROOT-CAUSE FIX for "Generating... 45810s"
        // (user-reported, 19/05/2026, screenshot showed spinner stuck for
        // ~12.7 hours). The previous fire-and-forget anchor click
        // (`a.click(); setTimeout(setDownloading(null), 1500)`) was
        // fundamentally broken on production:
        //
        //   1. Many browsers (Edge, Chrome strict) silently block a
        //      programmatic `a.click()` with `target="_blank"` as a popup
        //      → no new tab, no download, but no exception either.
        //   2. The 1500 ms timeout fired regardless — but in some
        //      Expo-web builds React's state update was being shadowed by
        //      a parent re-render (filterParams change, refetch effect),
        //      leaving `downloading` stuck on 'pdf' forever. The elapsed
        //      counter (Date.now() - t0) then ticks up indefinitely,
        //      producing the absurd "Generating... 45810s" UX.
        //
        // The fix: use `fetch()` → `response.blob()` → `URL.createObjectURL` →
        // anchor with explicit `download` attribute. We KNOW exactly when
        // the request finishes (the await resolves with the full body),
        // we get a real "Network Error" exception if it fails, the file
        // is saved to the user's Downloads folder via the standard browser
        // download API (no popup blocker), and `setDownloading(null)`
        // runs in the same microtask so React commits it on the next
        // render with no race condition.
        //
        // v213.7 (19/05/2026): Tightened the hard upper bound from 4 min
        // to 90s — the production backend on Render Standard consistently
        // serves the lite PDF in 5-10s; if it ever takes >90s, something
        // is genuinely wrong and the user is better served by a quick
        // error → retry cycle than a multi-minute frozen spinner.
        const ctrl = new AbortController();
        const hardTimeout = setTimeout(() => ctrl.abort(), 90 * 1000);
        try {
          const res = await fetch(url, { signal: ctrl.signal });
          if (!res.ok) {
            // Surface a real error so the user is not staring at a stuck
            // spinner — typically 403 (permissions), 502/504 (cold start),
            // 500 (server crashed mid-build).
            const detailText = await res.text().catch(() => '');
            throw new Error(`HTTP ${res.status}${detailText ? ` — ${detailText.slice(0, 200)}` : ''}`);
          }
          const blob = await res.blob();
          const cd = res.headers.get('content-disposition') || '';
          const fnameMatch = cd.match(/filename="([^"]+)"/);
          const fallbackExt = format === 'pdf' ? 'pdf' : 'xlsx';
          const fname = fnameMatch?.[1] || `Sales_Report.${fallbackExt}`;
          const blobUrl = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = blobUrl;
          a.download = fname;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          // Defer revoke so the browser has time to start the save.
          setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
          // v213.5: success toast — confirms to the user the file
          // actually saved (browser downloads happen silently in the
          // tray; without this they'd refresh the page anxiously).
          const sizeKb = Math.max(1, Math.round(blob.size / 1024));
          setDownloadToast({
            filename: fname,
            sizeKb,
            fmt: format,
          });
          // v213.6: persist to the Recent Downloads tray (top 5, deduped
          // by URL). Tapping a recent item re-fetches the same URL which
          // hits the 5-min server cache for an instant re-download.
          pushRecent({
            filename: fname,
            sizeKb,
            fmt: format,
            url,
            at: Date.now(),
          });
        } finally {
          clearTimeout(hardTimeout);
        }
      } else {
        // React Native — defer to the OS browser/intent handler. Same UX.
        const { Linking } = require('react-native');
        await Linking.openURL(url);
      }
    } catch (e: any) {
      console.error('[Sales export-direct] download failed', e);
      const isAbort = e?.name === 'AbortError';
      const msg = isAbort
        ? `${format.toUpperCase()} download timed out after 90s. The server may be overloaded or temporarily down — try again in a moment, or use "Email me ${format.toUpperCase()}".`
        : `${format.toUpperCase()} download failed: ${e?.message || 'unknown error'}. Try "Email me ${format.toUpperCase()}" instead.`;
      if (typeof window !== 'undefined') {
        window.alert(msg);
      }
    } finally {
      // v213.7 (19/05/2026): BULLETPROOF SAFETY — `setDownloading(null)`
      // in a top-level `finally` GUARANTEES the spinner state is cleared
      // no matter which code path runs (success, HTTP error, network
      // error, abort, even a synchronous throw inside the inner try).
      // This is the final fix for the "Generating... 45810s" class of
      // bugs where the spinner ticked up indefinitely because state
      // cleanup lived inside a try block that was sometimes skipped.
      setDownloading(null);
    }
  };

  // ----- LEGACY POST-based downloader (kept for reference only) ----------
  // The handler below is the previous POST + axios flow that kept hitting
  // "Network Error" in production. It's intentionally unused now — the
  // new GET-based `handleDownload` above replaces it. Left here in case
  // we need to A/B test or roll back.
  const _legacyHandleDownloadPost = async (format: 'pdf' | 'excel', lite: boolean = false) => {
    if (!filterParams?.employee_id || !kpi) return;
    setDownloading(format);
    const liteQs = lite ? '&lite=true' : '';
    try {
      const res = await api.post(
        `/sales-dashboard/v2/export-report?employee_id=${filterParams.employee_id}&format=${format}${liteQs}`,
        { kpi: {...kpi, article_breakdown: dashboardData?.article_breakdown || []}, period_info: {...(periodInfo || {}), last_data_date: dashboardData?.last_data_date || '', branches_selected: dashboardData?.branch_breakdown?.map((b:any) => b.branch) || []}, branch_breakdown: dashboardData?.branch_breakdown || [], salespeople: dashboardData?.salespeople || [], branch_gold_purity: dashboardData?.branch_gold_purity || {}, branch_studded_articles: dashboardData?.branch_studded_articles || {} },
        // 90s timeout: PDF generation takes 5-10s locally and ~30s on
        // free-tier production hosts. We catch ECONNABORTED below and
        // auto-retry with ?lite=true to skip the 6-month target
        // history fetch (≈ 5x faster) so the user never sees a hard
        // timeout even on cold containers.
        { responseType: 'blob', timeout: 90000 }
      );
      const blob = new Blob([res.data], { type: format === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `Sales_Report_${(periodInfo?.label || 'report').replace(/\s/g, '_')}${lite ? '_lite' : ''}.${format === 'pdf' ? 'pdf' : 'xlsx'}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (e: any) {
      let msg = 'Download failed. Please try again.';
      const isTimeout = (
        e?.code === 'ECONNABORTED' ||
        /timeout/i.test(e?.message || '') ||
        e?.response?.status === 504 ||
        e?.response?.status === 502
      );
      // Auto-retry once with ?lite=true on timeout / proxy error before
      // surfacing failure. The lite path skips the 6-month target
      // history (the slowest part), giving the user a usable file even
      // on slow hosts.
      if (isTimeout && !lite) {
        setDownloading(null);
        if (typeof window !== 'undefined') {
          // Brief, non-blocking heads-up so the user knows what's happening.
          console.warn('Export timed out — retrying in fast (lite) mode…');
        }
        return handleDownload(format, true);
      }
      // ----- DIAGNOSTIC ERROR PATH -----
      // Previous error message ("Download failed. Please try again.") was
      // useless on production because it never told us which step failed.
      // We now extract the actual server-side message (when there IS one)
      // OR pin the specific failure mode (network/CORS/4xx) so the user
      // can copy-paste a useful error back to support.
      const status = e?.response?.status;
      const fmtName = format.toUpperCase();

      // Try to read the server response body — it might be a JSON detail
      // (FastAPI HTTPException) or HTML (proxy error page) or plain text.
      let serverDetail = '';
      try {
        if (e?.response?.data) {
          const blob = e.response.data;
          // axios returns a Blob because we asked for responseType:'blob'.
          const txt = typeof blob.text === 'function' ? await blob.text() : String(blob);
          // Try JSON first; fall back to truncated raw text.
          try {
            const j = JSON.parse(txt);
            serverDetail = j.detail || j.message || j.error || txt.slice(0, 200);
          } catch {
            serverDetail = txt.slice(0, 200).replace(/<[^>]+>/g, ' ').trim();
          }
        }
      } catch { /* swallow — fall through to generic message */ }

      if (status === 403) {
        msg = 'Permission denied: You do not have export access for Sales.';
      } else if (isTimeout) {
        msg = `${fmtName} timed out (even in fast mode). The server is overloaded — please retry in a minute.`;
      } else if (status === 401) {
        msg = `${fmtName} failed: Session expired. Please log out and log in again.`;
      } else if (status === 413) {
        msg = `${fmtName} failed: Report payload too large. Try a single branch / shorter period.`;
      } else if (status === 500) {
        msg = `${fmtName} failed: Server error${serverDetail ? ` — ${serverDetail}` : ''}. Tap Retry; if it persists, take a screenshot and send to support.`;
      } else if (status) {
        msg = `${fmtName} failed (HTTP ${status})${serverDetail ? `: ${serverDetail}` : ''}.`;
      } else {
        // No response object — network-layer failure (CORS, DNS, offline,
        // mixed-content block, Render proxy connection drop after 30s, etc).
        // AUTO-FALLBACK: silently fan out to the async "Email me" flow so
        // the user gets the file in their inbox even when the sync stream
        // fails. This kills the entire "Download failed. Please try again."
        // class of bugs on free-tier Render.
        console.error('[Sales export] sync failed at network layer, falling back to async-email flow', { format, message: e?.message });
        try {
          const fallback = await api.post(
            `/sales-dashboard/v2/export-report-async?employee_id=${filterParams.employee_id}&format=${format}`,
            { kpi: {...kpi, article_breakdown: dashboardData?.article_breakdown || []}, period_info: {...(periodInfo || {}), last_data_date: dashboardData?.last_data_date || '', branches_selected: dashboardData?.branch_breakdown?.map((b:any) => b.branch) || []}, branch_breakdown: dashboardData?.branch_breakdown || [], salespeople: dashboardData?.salespeople || [], branch_gold_purity: dashboardData?.branch_gold_purity || {}, branch_studded_articles: dashboardData?.branch_studded_articles || {} },
            { timeout: 25000 }
          );
          const { job_id, recipient_email } = fallback.data || {};
          msg = (
            `Direct download dropped (Render's 30s proxy closed the connection).\n\n` +
            `We've automatically queued the ${fmtName} server-side — it'll arrive at ${recipient_email} within ~2 min.\n\n` +
            `Job ID: ${job_id}\n\n` +
            `Tip: from now on, just click "✉ Email ${fmtName}" first — it's faster and works every time.`
          );
        } catch (fe: any) {
          // Even the fallback failed — surface the original message AND
          // the fallback failure so we can debug.
          const fStatus = fe?.response?.status;
          const fDetail = fe?.response?.data?.detail || fe?.message;
          msg = (
            `${fmtName} failed: ${e?.message || 'Network error'}.\n\n` +
            `Auto-fallback to "Email me" also failed${fStatus ? ` (HTTP ${fStatus})` : ''}: ${fDetail}.\n\n` +
            `Check your connection / VPN, or contact support.`
          );
        }
      }
      // Always log the full error to the console so an engineer can grab
      // it from F12 when the user reports a bug.
      console.error('[Sales export]', { format, lite, status, code: e?.code, message: e?.message, serverDetail });
      if (typeof window !== 'undefined') window.alert(msg);
    }
    setDownloading(null);
  };

  if (!activeType || !config) return null;

  // v212.2 (18/05/2026) — Level-4 itemised stock-detail drill (Gold Weight
  // Breakdown). Renders BEFORE categoryDrill so when both are set this one
  // takes precedence (deepest level wins). Mode toggles between flat list
  // (every line item with all attributes) and grouped totals (one row per
  // supplier / sub-brand / collection / gender / etc) via the chip row.
  if (stockDrill) {
    const groupOptions: {key: string; label: string}[] = [
      {key: '',              label: 'Items'},
      {key: 'supplier_name', label: 'Supplier'},
      {key: 'sub_brand',     label: 'Sub-Brand'},
      {key: 'collection',    label: 'Collection'},
      {key: 'gender',        label: 'Gender'},
      {key: 'category',      label: 'Category'},
      {key: 'sub_category',  label: 'Sub-Category'},
      {key: 'metal_color',   label: 'Metal Color'},
    ];
    const t = stockDrill.data?.totals || {items: 0, pcs: 0, gross_wt: 0, net_amount: 0};
    const isGrouped = stockDrill.data?.mode === 'grouped';
    // v213.11 (19/05/2026): Apply same search/sort to the on-screen list
    // so what the user sees IS what they download. Search hits across the
    // common item attributes. Grouped mode (supplier/sub-brand/etc.) has
    // its own server-side aggregation so we only apply search to the
    // group key + sort by amount/weight/pcs.
    const _q = (stockSearch || '').trim().toUpperCase();
    const _sortKey: Record<string, (x: any) => any> = {
      amount: (x) => x.net_amount || 0,
      weight: (x) => x.gross_wt || 0,
      pcs:    (x) => x.pcs || x.items || 0,
      date:   (x) => x.date || '',
      product:(x) => (x.product || x.key || '').toUpperCase(),
      supplier:(x) => (x.supplier_name || x.key || '').toUpperCase(),
    };
    const _keyFn = _sortKey[stockSort] || _sortKey.amount;
    const _sortMul = stockSortDir === 'asc' ? 1 : -1;
    const _items = (stockDrill.data?.items || []).filter((it: any) => {
      if (!_q) return true;
      const fields = ['product','supplier_name','sub_brand','collection','category','sub_category','branch','barcode','article_code'];
      return fields.some(f => (it[f] && String(it[f]).toUpperCase().includes(_q)));
    }).slice().sort((a: any, b: any) => {
      const va = _keyFn(a), vb = _keyFn(b);
      if (typeof va === 'string' || typeof vb === 'string') return _sortMul * String(va || '').localeCompare(String(vb || ''));
      return _sortMul * (((vb || 0) - (va || 0)));
    });
    const _groups = (stockDrill.data?.groups || []).filter((g: any) => !_q || String(g.key || '').toUpperCase().includes(_q))
      .slice().sort((a: any, b: any) => {
        const va = _keyFn(a), vb = _keyFn(b);
        if (typeof va === 'string' || typeof vb === 'string') return _sortMul * String(va || '').localeCompare(String(vb || ''));
        return _sortMul * (((vb || 0) - (va || 0)));
      });
    const headerTitle = stockDrill.product
      ? `${stockDrill.purity} · ${stockDrill.product}`
      : `${stockDrill.purity} Products`;
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setStockDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="stock-drill-fullscreen">
          <View style={{paddingHorizontal:16,paddingTop:Platform.OS==='ios'?50:24,paddingBottom:12,borderBottomWidth:1,borderBottomColor:'#F1F5F9'}}>
            <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
              <TouchableOpacity onPress={() => setStockDrill(null)} style={{flexDirection:'row',alignItems:'center',flex:1}} data-testid="stock-drill-back">
                <Text style={{fontSize:18,color:'#1A1A2E',marginRight:6}}>‹</Text>
                <Text style={{color:'#1A1A2E',fontSize:14,fontWeight:'700'}} numberOfLines={2}>{headerTitle}</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => setStockDrill(null)} data-testid="stock-drill-close">
                <Text style={{color:'#7E1B27',fontSize:14,fontWeight:'700'}}>Close</Text>
              </TouchableOpacity>
            </View>
            {/* v213.11 (19/05/2026): Stock-Drill Toolkit — Download PDF/Excel,
                Search input, and Sort tabs. Same UX pattern as the Purity
                Products page. All filters apply both client-side (for the
                on-screen list below) AND get passed to the backend so the
                downloaded file matches what the user sees. */}
            <View style={{marginTop:10,gap:8}} data-testid="stock-drill-toolkit">
              <View style={{flexDirection:'row',gap:8}}>
                <TouchableOpacity
                  onPress={() => {
                    if (!filterParams) return;
                    setDownloading('pdf');
                    const params = new URLSearchParams({
                      employee_id: filterParams.employee_id,
                      purity: stockDrill.purity,
                      period: filterParams.period,
                      year: String(filterParams.year),
                      format: 'pdf',
                      sort: stockSort,
                      sort_dir: stockSortDir,
                    });
                    if (stockDrill.articleType) params.set('article_type', stockDrill.articleType);
                    if (stockDrill.product)     params.set('product', stockDrill.product);
                    if (filterParams.month)     params.set('month', String(filterParams.month));
                    if (filterParams.from_date) params.set('from_date', filterParams.from_date);
                    if (filterParams.to_date)   params.set('to_date', filterParams.to_date);
                    if (filterParams.branch)    params.set('branch', filterParams.branch);
                    if (stockSearch.trim())     params.set('search', stockSearch.trim());
                    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
                      ? 'https://nishka-backend.onrender.com/api'
                      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
                    const url = `${baseUrl}/sales-dashboard/v2/stock-detail-export?${params.toString()}`;
                    (async () => {
                      try {
                        if (Platform.OS === 'web' && typeof window !== 'undefined') {
                          const ctrl = new AbortController();
                          const ht = setTimeout(() => ctrl.abort(), 90 * 1000);
                          try {
                            const res = await fetch(url, { signal: ctrl.signal });
                            if (!res.ok) throw new Error(`HTTP ${res.status}`);
                            const blob = await res.blob();
                            const cd = res.headers.get('content-disposition') || '';
                            const fn = cd.match(/filename="([^"]+)"/)?.[1] || `Stock_Detail.pdf`;
                            const bu = URL.createObjectURL(blob);
                            const a = document.createElement('a'); a.href = bu; a.download = fn;
                            document.body.appendChild(a); a.click(); document.body.removeChild(a);
                            setTimeout(() => URL.revokeObjectURL(bu), 5000);
                            const sk = Math.max(1, Math.round(blob.size / 1024));
                            setDownloadToast({filename: fn, sizeKb: sk, fmt: 'pdf'});
                            pushRecent({filename: fn, sizeKb: sk, fmt: 'pdf', url, at: Date.now()});
                          } finally { clearTimeout(ht); }
                        } else {
                          const { Linking } = require('react-native');
                          await Linking.openURL(url);
                        }
                      } catch (e: any) {
                        if (typeof window !== 'undefined') window.alert(`PDF failed: ${e?.message || 'unknown'}`);
                      } finally {
                        setDownloading(null);
                      }
                    })();
                  }}
                  disabled={!!downloading}
                  style={{flex:1,backgroundColor:downloading==='pdf'?'#94A3B8':'#C04365',borderRadius:8,paddingVertical:9,alignItems:'center'}}
                  data-testid="stock-detail-pdf-btn"
                >
                  <Text style={{color:'#FFFFFF',fontSize:12,fontWeight:'700'}}>
                    {downloading==='pdf' ? `Generating... ${downloadElapsed}s` : '⬇ Download Stock Detail (PDF)'}
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity
                  onPress={() => {
                    if (!filterParams) return;
                    setDownloading('excel');
                    const params = new URLSearchParams({
                      employee_id: filterParams.employee_id,
                      purity: stockDrill.purity,
                      period: filterParams.period,
                      year: String(filterParams.year),
                      format: 'xlsx',
                      sort: stockSort,
                      sort_dir: stockSortDir,
                    });
                    if (stockDrill.articleType) params.set('article_type', stockDrill.articleType);
                    if (stockDrill.product)     params.set('product', stockDrill.product);
                    if (filterParams.month)     params.set('month', String(filterParams.month));
                    if (filterParams.from_date) params.set('from_date', filterParams.from_date);
                    if (filterParams.to_date)   params.set('to_date', filterParams.to_date);
                    if (filterParams.branch)    params.set('branch', filterParams.branch);
                    if (stockSearch.trim())     params.set('search', stockSearch.trim());
                    const baseUrl = (typeof window !== 'undefined' && window.location?.hostname === 'nishka-frontend.onrender.com')
                      ? 'https://nishka-backend.onrender.com/api'
                      : ((api.defaults as any).baseURL || process.env.EXPO_PUBLIC_BACKEND_URL || '').replace(/\/$/, '').replace(/\/api$/, '') + '/api';
                    const url = `${baseUrl}/sales-dashboard/v2/stock-detail-export?${params.toString()}`;
                    (async () => {
                      try {
                        if (Platform.OS === 'web' && typeof window !== 'undefined') {
                          const ctrl = new AbortController();
                          const ht = setTimeout(() => ctrl.abort(), 90 * 1000);
                          try {
                            const res = await fetch(url, { signal: ctrl.signal });
                            if (!res.ok) throw new Error(`HTTP ${res.status}`);
                            const blob = await res.blob();
                            const cd = res.headers.get('content-disposition') || '';
                            const fn = cd.match(/filename="([^"]+)"/)?.[1] || `Stock_Detail.xlsx`;
                            const bu = URL.createObjectURL(blob);
                            const a = document.createElement('a'); a.href = bu; a.download = fn;
                            document.body.appendChild(a); a.click(); document.body.removeChild(a);
                            setTimeout(() => URL.revokeObjectURL(bu), 5000);
                            const sk = Math.max(1, Math.round(blob.size / 1024));
                            setDownloadToast({filename: fn, sizeKb: sk, fmt: 'excel'});
                            pushRecent({filename: fn, sizeKb: sk, fmt: 'excel', url, at: Date.now()});
                          } finally { clearTimeout(ht); }
                        } else {
                          const { Linking } = require('react-native');
                          await Linking.openURL(url);
                        }
                      } catch (e: any) {
                        if (typeof window !== 'undefined') window.alert(`Excel failed: ${e?.message || 'unknown'}`);
                      } finally {
                        setDownloading(null);
                      }
                    })();
                  }}
                  disabled={!!downloading}
                  style={{flex:1,backgroundColor:downloading==='excel'?'#94A3B8':'#15803D',borderRadius:8,paddingVertical:9,alignItems:'center'}}
                  data-testid="stock-detail-xlsx-btn"
                >
                  <Text style={{color:'#FFFFFF',fontSize:12,fontWeight:'700'}}>
                    {downloading==='excel' ? `Generating... ${downloadElapsed}s` : '⬇ Download Stock Detail (Excel)'}
                  </Text>
                </TouchableOpacity>
              </View>
              {/* Search */}
              <TextInput
                value={stockSearch}
                onChangeText={setStockSearch}
                placeholder="🔍 Filter by product, supplier, sub-brand…"
                placeholderTextColor="#94A3B8"
                style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
                data-testid="stock-detail-search-input"
                autoCorrect={false}
                autoCapitalize="characters"
              />
              {/* Sort tabs */}
              <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
                <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
                {([
                  ['amount', 'Amount'],
                  ['weight', 'Weight'],
                  ['pcs', 'Pcs'],
                  ['date', 'Date'],
                  ['product', 'Product'],
                  ['supplier', 'Supplier'],
                ] as const).map(([key, label]) => {
                  const isActive = stockSort === key;
                  return (
                    <TouchableOpacity
                      key={key}
                      onPress={() => {
                        if (isActive) {
                          setStockSortDir(d => d === 'desc' ? 'asc' : 'desc');
                        } else {
                          setStockSort(key);
                          setStockSortDir(['product','supplier','date'].includes(key) ? 'asc' : 'desc');
                        }
                      }}
                      style={{
                        paddingHorizontal:8,paddingVertical:4,borderRadius:6,
                        backgroundColor:isActive?'#1A1A2E':'#fff',
                        borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                      }}
                      data-testid={`stock-detail-sort-${key}`}
                    >
                      <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                        {label}{isActive ? (stockSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          </View>

          {/* Totals strip — v213.30 + v213.32: harmonised + extracted to <SummaryCard/>. */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#2E7D32" label="Items"  value={t.items.toLocaleString()} />
            <SummaryCard color="#1A1A2E" label="Pieces" value={t.pcs.toLocaleString()} />
            <SummaryCard color="#D4A017" label="Weight" value={`${(t.gross_wt||0).toFixed(1)} g`} />
            <SummaryCard color="#1565C0" label="Amount"
              valueElement={<DhValue value={`AED ${formatNum(t.net_amount||0)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
          </View>

          {/* Group-by chips */}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{maxHeight:48,marginTop:10}} contentContainerStyle={{paddingHorizontal:12,gap:6,alignItems:'center'}}>
            {groupOptions.map(({key, label}) => {
              const active = (stockDrill.groupBy || '') === key;
              return (
                <TouchableOpacity
                  key={key || 'flat'}
                  onPress={() => {
                    // v213.27: persist the chip choice per-device so the
                    // next stock drill auto-applies it.
                    const newPref = key || null;
                    setLastGroupByPref(newPref);
                    AsyncStorage.setItem(STOCK_GROUPBY_PREF_KEY, newPref || '').catch(() => {});
                    fetchStockDetail(stockDrill.purity, {
                      product: stockDrill.product, articleType: stockDrill.articleType,
                      category: stockDrill.category, groupBy: newPref,
                    });
                  }}
                  style={{
                    paddingHorizontal:14, paddingVertical:7, borderRadius:18,
                    backgroundColor: active ? '#7E1B27' : '#F1F5F9',
                    borderWidth:1, borderColor: active ? '#7E1B27' : '#E2E8F0',
                  }}
                  data-testid={`stock-group-chip-${key || 'flat'}`}
                >
                  <Text style={{fontSize:12, fontWeight:'700', color: active ? '#FFFFFF' : '#475569'}}>
                    {key ? `By ${label}` : 'Items'}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </ScrollView>

          {stockDrill.loading ? (
            <View style={{flex:1,justifyContent:'center',alignItems:'center'}}>
              <ActivityIndicator size="large" color="#7E1B27" />
              <Text style={{marginTop:10,color:'#64748B'}}>Loading stock detail…</Text>
            </View>
          ) : stockDrill.data?.error ? (
            <Text style={{marginTop:20,textAlign:'center',color:'#B91C1C'}}>{stockDrill.data.error}</Text>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}}>
              {isGrouped ? (
                /* Grouped buckets — one card per supplier/sub-brand/etc. */
                _groups.map((g: any, i: number) => {
                  const pctAmt = t.net_amount > 0 ? (g.net_amount / t.net_amount * 100).toFixed(1) : '0';
                  return (
                    <View key={i} style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`stock-group-row-${i}`}>
                      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>{g.key}</Text>
                        <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{g.items} items · {g.pcs} pcs</Text>
                      </View>
                      <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{g.gross_wt.toFixed(3)} gm</Text>
                        <DhValue value={`AED ${formatNum(g.net_amount)} (${pctAmt}%)`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                      </View>
                    </View>
                  );
                })
              ) : (
                /* Flat items — each row shows every stock attribute */
                _items.map((it: any, i: number) => (
                  <View key={i} style={{backgroundColor:'#fff',borderRadius:10,padding:12,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`stock-item-row-${i}`}>
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start',marginBottom:6}}>
                      <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>
                        {it.product || '—'} · <Text style={{color:'#64748B',fontWeight:'600'}}>{it.branch || ''}</Text>
                      </Text>
                      <DhValue value={`AED ${formatNum(it.net_amount||0)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0',marginLeft:8}} />
                    </View>
                    {/* Attribute chips — compact, two columns */}
                    <View style={{flexDirection:'row',flexWrap:'wrap',gap:6}}>
                      {it.supplier_name ? <Text style={s.stockChip}>🏭 {it.supplier_name.slice(0,28)}</Text> : null}
                      {it.sub_brand     ? <Text style={s.stockChip}>📛 {it.sub_brand}</Text> : null}
                      {it.collection    ? <Text style={s.stockChip}>📚 {it.collection}</Text> : null}
                      {it.gender        ? <Text style={s.stockChip}>👤 {it.gender}</Text> : null}
                      {it.category      ? <Text style={s.stockChip}>🏷 {it.category}</Text> : null}
                      {it.sub_category  ? <Text style={s.stockChip}>↳ {it.sub_category}</Text> : null}
                      {it.metal_color   ? <Text style={s.stockChip}>🎨 {it.metal_color}</Text> : null}
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:6}}>
                      <Text style={{fontSize:11,color:'#64748B'}}>
                        Pcs <Text style={{color:'#1A1A2E',fontWeight:'700'}}>{it.pcs}</Text> · Wt <Text style={{color:'#D4A017',fontWeight:'700'}}>{(it.gross_wt||0).toFixed(3)}g</Text>
                      </Text>
                      <Text style={{fontSize:10,color:'#94A3B8'}}>{it.date} · {it.invoice_no || ''}</Text>
                    </View>
                  </View>
                ))
              )}
              {stockDrill.data?.truncated && (
                <Text style={{fontSize:11,color:'#B91C1C',textAlign:'center',marginVertical:12,fontWeight:'600'}}>
                  Showing first {stockDrill.data.returned} of {t.items} items — use Group by chips to summarise instead.
                </Text>
              )}
              {((isGrouped ? _groups : _items) || []).length === 0 && (
                <Text style={s.tapHint}>{stockSearch ? `No items match "${stockSearch}"` : 'No stock items match this filter.'}</Text>
              )}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
  }

  // Full-screen category drill view (Level 3 - Categories)
  if (categoryDrill) {
    const totalWt = categoryDrill.categories.reduce((s: number, c: any) => s + c.gross_wt, 0);
    const totalAmt = categoryDrill.categories.reduce((s: number, c: any) => s + c.net_amount, 0);
    const totalItems = categoryDrill.categories.reduce((s: number, c: any) => s + c.count, 0);
    const totalDmCarat = categoryDrill.categories.reduce((s: number, c: any) => s + (c.diamond_carat || 0), 0);
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setCategoryDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="category-drill-fullscreen">
          <DrillModalHeader
            title={categoryDrill.product}
            titleFontSize={14}
            titleNumberOfLines={2}
            onBack={() => setCategoryDrill(null)}
            onClose={onClose}
            backTestId="category-drill-back"
          />
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#D4A017" label="Total Weight" value={`${totalWt.toFixed(3)} gm`} />
            <SummaryCard color="#1565C0" label="Total Amount"
              valueElement={<DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
            <SummaryCard color="#2E7D32" label="Total Items" value={totalItems.toLocaleString()} />
            {totalDmCarat > 0 && (
              <SummaryCard color="#7C3AED" label="Diamond Carat" value={`${totalDmCarat.toFixed(3)} ct`} />
            )}
          </View>
          {loadingCategories ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}}>
              {/* v212.2 (18/05/2026): "Show All Stock Items" entry to Level-4.
                  Lets the user skip the per-category step and jump straight to
                  the itemised stock detail for the whole product.
                  v213.26 (19/05/2026): de-emphasised — was a full-width solid
                  maroon button that dominated the page and competed with the
                  category list (the actual reason to be on this screen).
                  Now a slim right-aligned outline chip so the eye lands on
                  the categories first. */}
              <View style={{flexDirection:'row',justifyContent:'flex-end',marginBottom:8}}>
                <TouchableOpacity
                  onPress={() => fetchStockDetail(categoryDrill.purity, {
                    // v213.27: groupBy omitted so persisted pivot auto-applies.
                    product: categoryDrill.product,
                    articleType: categoryDrill.articleType,
                  })}
                  style={{backgroundColor:'#FFFFFF',borderRadius:14,paddingVertical:5,paddingHorizontal:11,borderWidth:1,borderColor:'#7E1B27',flexDirection:'row',alignItems:'center',gap:4}}
                  data-testid="show-all-stock-items-btn"
                  activeOpacity={0.7}
                >
                  <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>
                    All {totalItems} items
                  </Text>
                  <Text style={{color:'#7E1B27',fontSize:11,fontWeight:'700'}}>›</Text>
                </TouchableOpacity>
              </View>
              {categoryDrill.categories.map((c: any, i: number) => {
                const wtPct = totalWt > 0 ? ((c.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const amtPct = totalAmt > 0 ? ((c.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((c.count / totalItems) * 100).toFixed(1) : '0';
                const dmCarat = c.diamond_carat || 0;
                return (
                  <TouchableOpacity
                    key={i}
                    onPress={() => fetchStockDetail(categoryDrill.purity, {
                      // v213.27: groupBy omitted so persisted pivot auto-applies.
                      product: categoryDrill.product,
                      articleType: categoryDrill.articleType,
                      category: c.category,
                    })}
                    activeOpacity={0.7}
                    style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}}
                    data-testid={`category-row-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={2}>{c.category}</Text>
                      <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{c.count} items ({itemPct}%)  ›</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{c.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{wtPct}% of weight</Text>
                      </View>
                      {dmCarat > 0 && (
                        <View style={{alignItems:'center'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#7C3AED'}}>{dmCarat.toFixed(3)} ct</Text>
                          <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>diamond</Text>
                        </View>
                      )}
                      <View style={{alignItems:'flex-end'}}>
                        <DhValue value={`AED ${formatNum(c.net_amount)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{amtPct}% of amount</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {categoryDrill.categories.length === 0 && <Text style={s.tapHint}>No categories found</Text>}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
  }

  // Full-screen product drill view (Level 2 - Products)
  if (productDrill) {
    const totalWt = productDrill.products.reduce((s: number, p: any) => s + p.gross_wt, 0);
    const totalAmt = productDrill.products.reduce((s: number, p: any) => s + p.net_amount, 0);
    const totalItems = productDrill.products.reduce((s: number, p: any) => s + p.count, 0);
    const totalDmCarat = productDrill.products.reduce((s: number, p: any) => s + (p.diamond_carat || 0), 0);
    const headerTitle = productDrill.articleLabel
      ? `${productDrill.articleLabel} - ${productDrill.purity}`
      : `${productDrill.purity} Products`;
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setProductDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="product-drill-fullscreen">
          {/* Header */}
          <DrillModalHeader
            title={headerTitle}
            titleFontSize={16}
            titleNumberOfLines={1}
            onBack={() => setProductDrill(null)}
            onClose={onClose}
            backTestId="drill-back"
          />

          {/* Summary Cards */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <SummaryCard color="#D4A017" label="Total Weight" value={`${totalWt.toFixed(3)} gm`} />
            <SummaryCard color="#1565C0" label="Total Amount"
              valueElement={<DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:15,fontWeight:'800',color:'#1565C0',marginTop:2}} />} />
            <SummaryCard color="#2E7D32" label="Total Items" value={totalItems.toLocaleString()} />
            {totalDmCarat > 0 && (
              <SummaryCard color="#7C3AED" label="Diamond Carat" value={`${totalDmCarat.toFixed(3)} ct`} />
            )}
          </View>

          {/* Product List */}
          {loadingProducts ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:8}} keyboardShouldPersistTaps="handled">
              {/* v213.10 (19/05/2026): Sort + Search + Top-Movers + Download
                  controls. All three filters are applied client-side for
                  instant feedback; the same state is passed to the backend
                  when the user taps Download PDF / Excel so the exported
                  file matches what they see. */}
              <View style={{backgroundColor:'#F8FAFC',borderRadius:10,padding:10,marginBottom:10,gap:8}} data-testid="products-controls">
                {/* Download row */}
                <View style={{flexDirection:'row',gap:8}}>
                  <TouchableOpacity
                    onPress={() => handleProductsDownload('pdf')}
                    disabled={!!downloading}
                    style={{flex:1,backgroundColor:downloading==='pdf'?'#94A3B8':'#C04365',paddingVertical:10,borderRadius:8,alignItems:'center'}}
                    data-testid="products-export-pdf-btn"
                  >
                    <Text style={{color:'#fff',fontWeight:'700',fontSize:12}}>
                      {downloading==='pdf' ? `Generating... ${downloadElapsed}s` : '↓ Download PDF'}
                    </Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    onPress={() => handleProductsDownload('excel')}
                    disabled={!!downloading}
                    style={{flex:1,backgroundColor:downloading==='excel'?'#94A3B8':'#2E7D32',paddingVertical:10,borderRadius:8,alignItems:'center'}}
                    data-testid="products-export-excel-btn"
                  >
                    <Text style={{color:'#fff',fontWeight:'700',fontSize:12}}>
                      {downloading==='excel' ? `Generating... ${downloadElapsed}s` : '↓ Download Excel'}
                    </Text>
                  </TouchableOpacity>
                </View>
                {/* v213.15 (19/05/2026): Group-By tabs — same pivot options
                    as the Stock Drill modal. Switches the on-screen list
                    between per-product / per-supplier / per-collection /
                    etc., and forwards the choice to the backend on
                    download so the exported file matches. */}
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{gap:6,paddingVertical:2}} data-testid="products-group-by-row">
                  {([
                    ['product', 'By Product'],
                    ['supplier_name', 'By Supplier'],
                    ['sub_brand', 'By Sub-Brand'],
                    ['collection', 'By Collection'],
                    ['gender', 'By Gender'],
                    ['category', 'By Category'],
                    ['sub_category', 'By Sub-Category'],
                    ['metal_color', 'By Metal Color'],
                  ] as const).map(([key, label]) => {
                    const isActive = productGroupBy === key;
                    return (
                      <TouchableOpacity
                        key={key}
                        onPress={() => setProductGroupBy(key)}
                        style={{
                          paddingHorizontal:10,paddingVertical:6,borderRadius:14,
                          backgroundColor:isActive?'#C04365':'#fff',
                          borderWidth:1,borderColor:isActive?'#C04365':'#E5E7EB',
                        }}
                        data-testid={`products-group-by-${key}`}
                      >
                        <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                          {label}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                </ScrollView>
                {/* Search row */}
                <TextInput
                  value={productSearch}
                  onChangeText={setProductSearch}
                  placeholder="🔍 Filter products by name…"
                  placeholderTextColor="#94A3B8"
                  style={{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:'#1A1A2E'}}
                  data-testid="products-search-input"
                  autoCorrect={false}
                  autoCapitalize="characters"
                />
                {/* Sort + top-movers row */}
                <View style={{flexDirection:'row',alignItems:'center',gap:6,flexWrap:'wrap'}}>
                  <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',marginRight:2}}>SORT:</Text>
                  {([
                    ['amount', 'Amount'],
                    ['weight', 'Weight'],
                    ['items', 'Items'],
                    ['name', 'Name'],
                  ] as const).map(([key, label]) => {
                    const isActive = productSort === key;
                    return (
                      <TouchableOpacity
                        key={key}
                        onPress={() => {
                          if (isActive) {
                            setProductSortDir(d => d === 'desc' ? 'asc' : 'desc');
                          } else {
                            setProductSort(key);
                            // Smart default: items/amount/weight default desc (biggest first);
                            // name defaults asc (A→Z).
                            setProductSortDir(key === 'name' ? 'asc' : 'desc');
                          }
                        }}
                        style={{
                          paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                          backgroundColor:isActive?'#1A1A2E':'#fff',
                          borderWidth:1,borderColor:isActive?'#1A1A2E':'#E5E7EB',
                        }}
                        data-testid={`products-sort-${key}`}
                      >
                        <Text style={{fontSize:10,fontWeight:'700',color:isActive?'#fff':'#475569'}}>
                          {label}{isActive ? (productSortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                  <TouchableOpacity
                    onPress={() => setProductTopMoversOnly(v => !v)}
                    style={{
                      marginLeft:'auto',paddingHorizontal:8,paddingVertical:5,borderRadius:6,
                      backgroundColor:productTopMoversOnly?'#0EA5E9':'#fff',
                      borderWidth:1,borderColor:productTopMoversOnly?'#0EA5E9':'#E5E7EB',
                    }}
                    data-testid="products-top-movers-toggle"
                  >
                    <Text style={{fontSize:10,fontWeight:'700',color:productTopMoversOnly?'#fff':'#475569'}}>
                      ⚡ Top 80%{productTopMoversOnly?' ✓':''}
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>
              <Text style={{fontSize:12,color:'#94A3B8',marginBottom:8,textAlign:'center'}}>Tap a product to see categories</Text>
              {(() => {
                // v213.10: Compute the filtered + sorted product list.
                // Apply same logic as the backend export so the on-screen
                // list and the downloaded file are guaranteed identical.
                let list = [...productDrill.products];
                if (productSearch.trim()) {
                  const q = productSearch.trim().toUpperCase();
                  list = list.filter(p => (p.product || '').toUpperCase().includes(q));
                }
                const sortKey = {amount:'net_amount', weight:'gross_wt', items:'count', name:'product'}[productSort] || 'net_amount';
                list.sort((a, b) => {
                  const va = a[sortKey], vb = b[sortKey];
                  if (typeof va === 'string' || typeof vb === 'string') {
                    return (productSortDir === 'asc' ? 1 : -1) * String(va || '').localeCompare(String(vb || ''));
                  }
                  return (productSortDir === 'asc' ? 1 : -1) * (((vb || 0) - (va || 0)));
                });
                if (productTopMoversOnly && list.length) {
                  const allTotal = list.reduce((s, p) => s + (p.net_amount || 0), 0);
                  if (allTotal > 0) {
                    let cum = 0;
                    const kept: any[] = [];
                    for (const p of list) {
                      cum += (p.net_amount || 0);
                      kept.push(p);
                      if ((cum / allTotal) * 100 >= 80) break;
                    }
                    list = kept;
                  }
                }
                if (list.length === 0) {
                  return <Text style={s.tapHint}>{productSearch ? `No products match "${productSearch}"` : 'No products found'}</Text>;
                }
                return list.map((p: any, i: number) => {
                const wtPct = totalWt > 0 ? ((p.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const amtPct = totalAmt > 0 ? ((p.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((p.count / totalItems) * 100).toFixed(1) : '0';
                const dmCarat = p.diamond_carat || 0;
                return (
                  <TouchableOpacity key={i} activeOpacity={0.6} onPress={() => handleProductTap(p.product, productDrill.purity, productDrill.articleType)} style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:8,borderWidth:1,borderColor:'#F3F4F6'}} data-testid={`product-row-${i}`}>
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'}}>
                      <View style={{flexDirection:'row',alignItems:'center',flex:1}}>
                        <Text style={{fontSize:13,fontWeight:'700',color:'#1A1A2E',flex:1}} numberOfLines={1}>{p.product}</Text>
                        <Text style={{fontSize:14,color:'#94A3B8',marginLeft:4}}>{'>'}</Text>
                      </View>
                      <Text style={{fontSize:11,fontWeight:'600',color:'#64748B',marginLeft:8}}>{p.count} items ({itemPct}%)</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:8}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'700',color:'#D4A017'}}>{p.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{wtPct}% of weight</Text>
                      </View>
                      {dmCarat > 0 && (
                        <View style={{alignItems:'center'}}>
                          <Text style={{fontSize:12,fontWeight:'700',color:'#7C3AED'}}>{dmCarat.toFixed(3)} ct</Text>
                          <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>diamond</Text>
                        </View>
                      )}
                      <View style={{alignItems:'flex-end'}}>
                        <DhValue value={`AED ${formatNum(p.net_amount)}`} style={{fontSize:12,fontWeight:'700',color:'#1565C0'}} />
                        <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{amtPct}% of amount</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
                });
              })()}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
  }

  // Full-screen purity drill view for studded (Level 1 - Purity breakdown)
  if (purityDrill) {
    const totalAmt = purityDrill.purities.reduce((s: number, p: any) => s + p.net_amount, 0);
    const totalWt = purityDrill.purities.reduce((s: number, p: any) => s + p.gross_wt, 0);
    const totalItems = purityDrill.purities.reduce((s: number, p: any) => s + p.count, 0);
    return (
      <Modal visible={true} transparent={false} animationType="slide" onRequestClose={() => setPurityDrill(null)}>
        <View style={{flex:1,backgroundColor:'#FFFFFF'}} data-testid="purity-drill-fullscreen">
          {/* Header */}
          <DrillModalHeader
            title={purityDrill.label}
            titleFontSize={18}
            titleNumberOfLines={1}
            onBack={() => setPurityDrill(null)}
            onClose={onClose}
            backTestId="purity-drill-back"
          />

          {/* Summary Cards */}
          <View style={{flexDirection:'row',paddingHorizontal:12,paddingTop:12,gap:8}}>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#1565C0'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Amount</Text>
              <DhValue value={`AED ${formatNum(totalAmt)}`} style={{fontSize:16,fontWeight:'800',color:'#1565C0',marginTop:2}} />
            </View>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#D4A017'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Weight</Text>
              <Text style={{fontSize:16,fontWeight:'800',color:'#D4A017',marginTop:2}}>{totalWt.toFixed(3)} gm</Text>
            </View>
            <View style={{flex:1,backgroundColor:'#fff',borderRadius:10,padding:12,borderLeftWidth:3,borderLeftColor:'#2E7D32'}}>
              <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>Total Items</Text>
              <Text style={{fontSize:16,fontWeight:'800',color:'#2E7D32',marginTop:2}}>{totalItems.toLocaleString()}</Text>
            </View>
          </View>

          {/* Purity List */}
          {loadingPurity ? (
            <ActivityIndicator size="large" color={Colors.primary} style={{marginTop:40}}/>
          ) : (
            <ScrollView style={{flex:1,paddingHorizontal:12,paddingTop:12}}>
              <Text style={{fontSize:12,color:'#94A3B8',marginBottom:8,textAlign:'center'}}>Tap a purity to see products</Text>
              {purityDrill.purities.map((p: any, i: number) => {
                const amtPct = totalAmt > 0 ? ((p.net_amount / totalAmt) * 100).toFixed(1) : '0';
                const wtPct = totalWt > 0 ? ((p.gross_wt / totalWt) * 100).toFixed(1) : '0';
                const itemPct = totalItems > 0 ? ((p.count / totalItems) * 100).toFixed(1) : '0';
                return (
                  <TouchableOpacity
                    key={i}
                    activeOpacity={0.6}
                    onPress={() => handlePurityTap(p.purity, purityDrill.articleType)}
                    style={{backgroundColor:'#fff',borderRadius:12,padding:16,marginBottom:10,borderWidth:1,borderColor:'#E5E7EB'}}
                    data-testid={`purity-row-${i}`}
                  >
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
                      <View style={{flexDirection:'row',alignItems:'center'}}>
                        <View style={{backgroundColor:'#F0F7FF',borderRadius:8,paddingHorizontal:12,paddingVertical:6,marginRight:12}}>
                          <Text style={{fontSize:16,fontWeight:'800',color:'#1565C0'}}>{p.purity}</Text>
                        </View>
                        <View>
                          <DhValue value={`AED ${formatNum(p.net_amount)}`} style={{fontSize:14,fontWeight:'700',color:'#1A1A2E'}} />
                          <Text style={{fontSize:11,color:'#94A3B8',marginTop:2}}>{amtPct}% of amount</Text>
                        </View>
                      </View>
                      <Text style={{fontSize:14,color:'#94A3B8'}}>{'>'}</Text>
                    </View>
                    <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:10,paddingTop:10,borderTopWidth:1,borderTopColor:'#F3F4F6'}}>
                      <View>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#D4A017'}}>{p.gross_wt.toFixed(3)} gm</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>{wtPct}% of weight</Text>
                      </View>
                      <View style={{alignItems:'center'}}>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#2E7D32'}}>{p.count} items</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>{itemPct}%</Text>
                      </View>
                      <View style={{alignItems:'flex-end'}}>
                        <Text style={{fontSize:12,fontWeight:'600',color:'#7C3AED'}}>{p.bills} bills</Text>
                        <Text style={{fontSize:10,color:'#94A3B8'}}>GP: {formatNum(p.profit)}</Text>
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
              {purityDrill.purities.length === 0 && <Text style={s.tapHint}>No purity data found</Text>}
              <View style={{height:30}}/>
            </ScrollView>
          )}
        </View>
      </Modal>
    );
  }

  // Standard bottom-sheet breakdown (Level 0)
  return (
    <Modal visible={true} transparent animationType="fade" onRequestClose={onClose}>
      <TouchableOpacity style={s.modalOverlay} activeOpacity={1} onPress={onClose}>
        <View style={s.modalContent} onStartShouldSetResponder={() => true}>
          <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:16}}>
            <Text style={s.modalTitle}>{config.title}</Text>
            <TouchableOpacity onPress={onClose} data-testid="breakdown-close"><Text style={{color:'#C04365',fontSize:14,fontWeight:'700'}}>Close</Text></TouchableOpacity>
          </View>
          {/* v213.31 (19/05/2026): harmonised the BreakdownModal headline
              card with the rest of the drilldown chain — same border-left
              + soft-card style as categoryDrill / productDrill / stockDrill.
              Slightly larger fontSize (18px) to preserve its top-level
              prominence as the headline figure on this entry screen. */}
          <View style={{backgroundColor:'#fff',borderRadius:10,padding:14,marginBottom:12,borderLeftWidth:3,borderLeftColor:'#1565C0'}}>
            <Text style={{fontSize:10,fontWeight:'600',color:'#64748B',textTransform:'uppercase'}}>{config.totalLabel}</Text>
            <DhValue value={config.totalDisplay} style={{fontSize:18,fontWeight:'800',color:'#1565C0',marginTop:2}} />
          </View>
          {canExportHere && (
            // v213.42 (20/05/2026): Export-scope mini-bar — lets the
            // director tweak the branch + article filter just for the
            // download without losing their place on the dashboard.
            // Collapsed by default to keep the modal compact; expands
            // on tap to reveal Branch + Article chips backed by the
            // existing <MultiPicker> component.
            <View style={{backgroundColor:'#FAF7F2',borderRadius:8,padding:10,marginBottom:8,borderWidth:1,borderColor:isScopeChanged?'#D4A017':'#E5E7EB'}} data-testid="export-scope-bar">
              <TouchableOpacity onPress={() => setShowExportScopeBar(!showExportScopeBar)} style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}} data-testid="export-scope-bar-toggle">
                <View style={{flex:1}}>
                  <View style={{flexDirection:'row',alignItems:'center',gap:6}}>
                    <Text style={{fontSize:10,fontWeight:'700',color:'#64748B',textTransform:'uppercase'}}>Export scope</Text>
                    {isScopeChanged && (
                      <View style={{backgroundColor:'#FEF3C7',paddingHorizontal:5,paddingVertical:1,borderRadius:3}}>
                        <Text style={{fontSize:9,fontWeight:'700',color:'#92400E'}}>CHANGED</Text>
                      </View>
                    )}
                  </View>
                  <Text style={{fontSize:12,color:'#1A1A2E',marginTop:2,fontWeight:'600'}} numberOfLines={1}>
                    {scopeLabelParts.join(' · ')}
                  </Text>
                </View>
                <Text style={{fontSize:11,color:'#1565C0',fontWeight:'700'}}>{showExportScopeBar ? 'Done' : 'Edit ›'}</Text>
              </TouchableOpacity>
              {showExportScopeBar && (
                <View style={{marginTop:10,paddingTop:10,borderTopWidth:1,borderTopColor:'#E5E7EB'}}>
                  {/* v213.43 — Saved presets strip. Up to 3 LRU slots,
                      persisted via AsyncStorage. Highlighted when the
                      current scope matches a saved preset. Tap to apply,
                      ✕ to delete. */}
                  {exportPresets.length > 0 && (
                    <View style={{marginBottom:10}}>
                      <Text style={{fontSize:9,fontWeight:'700',color:'#64748B',textTransform:'uppercase',marginBottom:6}}>Saved presets</Text>
                      <View style={{flexDirection:'row',flexWrap:'wrap',gap:6}}>
                        {exportPresets.map((p) => {
                          const isActive = activePresetId === p.id;
                          return (
                            <View
                              key={p.id}
                              style={{
                                flexDirection:'row',alignItems:'center',
                                backgroundColor: isActive ? '#7E1B27' : '#FFFFFF',
                                borderRadius:14,borderWidth:1,
                                borderColor: isActive ? '#7E1B27' : '#D4A017',
                              }}
                              data-testid={`export-scope-preset-${p.id}`}
                            >
                              <TouchableOpacity onPress={() => applyPreset(p)} style={{paddingHorizontal:10,paddingVertical:6}}>
                                <Text style={{fontSize:11,fontWeight:'700',color: isActive ? '#FFFFFF' : '#1A1A2E'}} numberOfLines={1}>{p.label}</Text>
                              </TouchableOpacity>
                              <TouchableOpacity
                                onPress={() => deletePreset(p.id)}
                                style={{paddingHorizontal:6,paddingVertical:6,borderLeftWidth:1,borderLeftColor: isActive ? '#FFFFFF20' : '#E5E7EB'}}
                                data-testid={`export-scope-preset-delete-${p.id}`}
                              >
                                <Text style={{fontSize:10,fontWeight:'700',color: isActive ? '#FFFFFF' : '#94A3B8'}}>✕</Text>
                              </TouchableOpacity>
                            </View>
                          );
                        })}
                      </View>
                    </View>
                  )}
                  <View style={{flexDirection:'row',gap:8,marginBottom:8}}>
                    {/* Branch chip — tap opens the existing MultiPicker */}
                    <TouchableOpacity
                      onPress={() => setShowExportBranchPicker(true)}
                      style={{flex:1,backgroundColor:'#fff',borderRadius:6,padding:8,borderWidth:1,borderColor:'#D4A017'}}
                      data-testid="export-scope-branch-chip"
                    >
                      <Text style={{fontSize:9,fontWeight:'700',color:'#64748B',textTransform:'uppercase'}}>Branches</Text>
                      <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',marginTop:2}} numberOfLines={1}>
                        {exportScopeBranches.length === 0 ? 'All' : exportScopeBranches.length === 1 ? exportScopeBranches[0] : `${exportScopeBranches.length} selected`}
                      </Text>
                    </TouchableOpacity>
                    {/* Article-type chip — tap opens its MultiPicker */}
                    <TouchableOpacity
                      onPress={() => setShowExportArticlePicker(true)}
                      style={{flex:1,backgroundColor:'#fff',borderRadius:6,padding:8,borderWidth:1,borderColor:'#D4A017'}}
                      data-testid="export-scope-article-chip"
                    >
                      <Text style={{fontSize:9,fontWeight:'700',color:'#64748B',textTransform:'uppercase'}}>Article types</Text>
                      <Text style={{fontSize:12,fontWeight:'700',color:'#1A1A2E',marginTop:2}} numberOfLines={1}>
                        {exportScopeArticles.length === 0 ? 'All' : exportScopeArticles.length === 1 ? exportScopeArticles[0] : `${exportScopeArticles.length} selected`}
                      </Text>
                    </TouchableOpacity>
                  </View>
                  {/* Action row — Reset (when diverged) + Save as preset
                      (when diverged AND not already saved AND <3 slots
                      used). All three conditions tested independently
                      so the button only appears when it's actually
                      useful — directors who never change scope never
                      see this row at all. */}
                  {isScopeChanged && (
                    <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center'}}>
                      <TouchableOpacity onPress={resetExportScope} data-testid="export-scope-reset">
                        <Text style={{fontSize:11,color:'#7E1B27',fontWeight:'700'}}>↺ Reset to dashboard scope</Text>
                      </TouchableOpacity>
                      {!activePresetId && exportPresets.length < 3 && (
                        <TouchableOpacity onPress={saveCurrentAsPreset} data-testid="export-scope-save-preset" style={{backgroundColor:'#1565C0',paddingHorizontal:10,paddingVertical:5,borderRadius:6}}>
                          <Text style={{fontSize:11,color:'#FFFFFF',fontWeight:'700'}}>+ Save as preset</Text>
                        </TouchableOpacity>
                      )}
                      {!activePresetId && exportPresets.length >= 3 && (
                        <Text style={{fontSize:10,color:'#94A3B8',fontStyle:'italic'}}>Preset slots full (3/3) — delete one to save</Text>
                      )}
                      {activePresetId && (
                        <Text style={{fontSize:10,color:'#15803D',fontWeight:'700'}}>✓ Using saved preset</Text>
                      )}
                    </View>
                  )}
                </View>
              )}
            </View>
          )}
          {canExportHere && (
          <View style={{flexDirection:'row',gap:8,marginBottom:12}} data-testid="export-buttons">
              {/* v212.6 (18/05/2026): Pre-warm tip — explains why the first
                  download may take 20-30s on a cold server but subsequent
                  ones are instant. The breakdown modal silently pre-fetches
                  the file 2s after open so by the time the user clicks
                  Download the server cache is usually hot.
                  Without this hint users were hitting Refresh thinking the
                  app was frozen, which cancels the in-flight build and
                  makes the problem worse. */}
              <TouchableOpacity
                onPress={() => handleDownload('pdf')}
                disabled={!!downloading || !kpi || !dashboardData}
                style={{flex:1,backgroundColor: (downloading==='pdf' || !kpi || !dashboardData) ? '#94A3B8' : '#8B1A3A',borderRadius:8,paddingVertical:8,alignItems:'center',flexDirection:'row',justifyContent:'center',gap:6, opacity: (!kpi || !dashboardData) ? 0.6 : 1}}
                data-testid="export-pdf-btn"
              >
                {downloading==='pdf' ? <ActivityIndicator size="small" color="#fff"/> : null}
                <Text style={{color:'#fff',fontSize:12,fontWeight:'700'}}>
                  {downloading === 'pdf'
                    ? `Generating... ${downloadElapsed}s`
                    : (!kpi || !dashboardData ? 'Loading data…' : 'Download PDF')}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => handleDownload('excel')}
                disabled={!!downloading || !kpi || !dashboardData}
                style={{flex:1,backgroundColor: (downloading==='excel' || !kpi || !dashboardData) ? '#94A3B8' : '#1B7A3D',borderRadius:8,paddingVertical:8,alignItems:'center',flexDirection:'row',justifyContent:'center',gap:6, opacity: (!kpi || !dashboardData) ? 0.6 : 1}}
                data-testid="export-excel-btn"
              >
                {downloading==='excel' ? <ActivityIndicator size="small" color="#fff"/> : null}
                <Text style={{color:'#fff',fontSize:12,fontWeight:'700'}}>
                  {downloading === 'excel'
                    ? `Generating... ${downloadElapsed}s`
                    : (!kpi || !dashboardData ? 'Loading data…' : 'Download Excel')}
                </Text>
              </TouchableOpacity>
            </View>
          )}
          {/* v213.6 (19/05/2026): Recent Downloads tray — click "📥 Recent (N)"
              to expand a list of the last 5 reports the user downloaded.
              Each row click re-fetches the EXACT same URL (hits the 5-min
              server cache for instant re-download) and saves the file
              again. Persisted to localStorage so the list survives reloads.
              Directors typically export the same monthly report many
              times per day — this turns those re-exports into 1-click
              operations instead of having to re-pick filters every time. */}
          {canExportHere && recents.length > 0 && (
            <View style={{marginBottom: 12}} data-testid="recent-downloads-section">
              <TouchableOpacity
                onPress={() => setRecentsOpen((v) => !v)}
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  paddingVertical: 8,
                  paddingHorizontal: 10,
                  backgroundColor: '#F1F5F9',
                  borderRadius: 6,
                }}
                data-testid="recent-downloads-toggle"
              >
                <Text style={{fontSize: 11, fontWeight: '700', color: '#475569'}}>
                  📥 Recent Downloads ({recents.length})
                </Text>
                <Text style={{fontSize: 11, color: '#64748B'}}>{recentsOpen ? '▾' : '▸'}</Text>
              </TouchableOpacity>
              {recentsOpen && (
                <View
                  style={{
                    marginTop: 6,
                    borderWidth: 1,
                    borderColor: '#E2E8F0',
                    borderRadius: 6,
                    overflow: 'hidden',
                  }}
                  data-testid="recent-downloads-list"
                >
                  {recents.map((r, idx) => {
                    const ageMin = Math.floor((Date.now() - r.at) / 60000);
                    const ageStr = ageMin < 1 ? 'just now' : ageMin < 60 ? `${ageMin}m ago` : `${Math.floor(ageMin / 60)}h ago`;
                    return (
                      <View
                        key={r.url}
                        style={{
                          flexDirection: 'row',
                          alignItems: 'center',
                          paddingHorizontal: 10,
                          paddingVertical: 8,
                          borderBottomWidth: idx < recents.length - 1 ? 1 : 0,
                          borderBottomColor: '#F1F5F9',
                          backgroundColor: '#FFFFFF',
                          gap: 8,
                        }}
                      >
                        <Text style={{fontSize: 14}}>{r.fmt === 'pdf' ? '📄' : '📊'}</Text>
                        <TouchableOpacity
                          onPress={() => redownload(r)}
                          disabled={!!downloading}
                          style={{flex: 1}}
                          data-testid={`recent-download-${idx}`}
                        >
                          <Text
                            numberOfLines={1}
                            style={{fontSize: 11, fontWeight: '600', color: '#1E293B'}}
                          >
                            {r.filename}
                          </Text>
                          <Text style={{fontSize: 10, color: '#64748B', marginTop: 1}}>
                            {r.sizeKb} KB · {ageStr}
                          </Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          onPress={() => redownload(r)}
                          disabled={!!downloading}
                          style={{
                            paddingVertical: 4,
                            paddingHorizontal: 8,
                            backgroundColor: downloading ? '#94A3B8' : '#0EA5E9',
                            borderRadius: 4,
                          }}
                          data-testid={`recent-download-btn-${idx}`}
                        >
                          <Text style={{fontSize: 10, color: '#fff', fontWeight: '700'}}>↻</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          onPress={() => removeRecent(r.url)}
                          hitSlop={{top: 6, bottom: 6, left: 6, right: 6}}
                          data-testid={`recent-remove-${idx}`}
                        >
                          <Text style={{fontSize: 14, color: '#94A3B8', fontWeight: '700'}}>×</Text>
                        </TouchableOpacity>
                      </View>
                    );
                  })}
                </View>
              )}
            </View>
          )}
          {/* v213.5 (19/05/2026): Download-complete success toast — appears
              inline below the export buttons for 5s after a successful
              download. Gives directors clear confirmation the file actually
              saved (browser downloads are silent by default → without this
              the user couldn't tell if anything happened). */}
          {downloadToast && (
            <View
              style={{
                marginBottom: 12,
                padding: 12,
                backgroundColor: '#ECFDF5',
                borderLeftWidth: 3,
                borderLeftColor: '#059669',
                borderRadius: 6,
                flexDirection: 'row',
                alignItems: 'center',
                gap: 10,
              }}
              data-testid="download-success-toast"
            >
              <Text style={{fontSize: 18}}>{downloadToast.fmt === 'pdf' ? '📄' : '📊'}</Text>
              <View style={{flex: 1}}>
                <Text style={{fontSize: 12, fontWeight: '700', color: '#065F46'}}>
                  ✓ Saved to Downloads
                </Text>
                <Text
                  style={{fontSize: 11, color: '#047857', marginTop: 2}}
                  numberOfLines={1}
                >
                  {downloadToast.filename} · {downloadToast.sizeKb} KB
                </Text>
              </View>
              <TouchableOpacity
                onPress={() => setDownloadToast(null)}
                data-testid="download-toast-dismiss"
                hitSlop={{top: 8, bottom: 8, left: 8, right: 8}}
              >
                <Text style={{fontSize: 16, color: '#047857', fontWeight: '700'}}>×</Text>
              </TouchableOpacity>
            </View>
          )}
          {/* v213.3 (18/05/2026): when PDF generation takes >30s, surface
              a clear escape hatch with a "Try Excel instead" button +
              status text. Without this the user was stuck staring at
              "Generating... 508s" with no guidance on what to do (their
              screenshot, 18/05/2026). */}
          {canExportHere && downloading === 'pdf' && downloadElapsed >= 30 && (
            <View style={{marginBottom:12,padding:10,backgroundColor:'#FEF3C7',borderLeftWidth:3,borderLeftColor:'#B45309',borderRadius:6}} data-testid="slow-pdf-banner">
              <Text style={{fontSize:11,fontWeight:'700',color:'#7C2D12'}}>
                ⏳ PDF is taking longer than usual ({downloadElapsed}s).
              </Text>
              <Text style={{fontSize:10,color:'#7C2D12',marginTop:3,lineHeight:14}}>
                Production servers can be slow on the first request. The file will arrive — or tap below to try Excel instead (instant).
              </Text>
              <TouchableOpacity
                onPress={() => { setDownloading(null); setTimeout(() => handleDownload('excel'), 100); }}
                style={{marginTop:8,backgroundColor:'#15803D',borderRadius:6,paddingVertical:7,alignItems:'center'}}
                data-testid="switch-to-excel-btn"
              >
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>📊 Cancel PDF · Download Excel instead</Text>
              </TouchableOpacity>
            </View>
          )}
          {canExportHere && (
            // Secondary row — "Email me when ready". Kicks off a
            // background job server-side and surfaces a job_id. The user
            // can close the modal / app and the file lands in their
            // inbox once it's ready. Kills the Render 30s-timeout class
            // of bugs.
            <View style={{flexDirection:'row',gap:8,marginBottom:12}} data-testid="email-export-buttons">
              <TouchableOpacity
                onPress={() => handleEmailMe('pdf')}
                disabled={!!downloading || !kpi || !dashboardData}
                style={{flex:1,backgroundColor: (downloading==='email-pdf' || !kpi || !dashboardData) ? '#94A3B8' : '#6366F1',borderRadius:8,paddingVertical:8,alignItems:'center',flexDirection:'row',justifyContent:'center',gap:6, opacity: (!kpi || !dashboardData) ? 0.6 : 1}}
                data-testid="email-pdf-btn"
              >
                {downloading==='email-pdf' ? <ActivityIndicator size="small" color="#fff"/> : null}
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {downloading==='email-pdf' ? 'Queuing…' : '✉ Email PDF'}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => handleEmailMe('excel')}
                disabled={!!downloading || !kpi || !dashboardData}
                style={{flex:1,backgroundColor: (downloading==='email-excel' || !kpi || !dashboardData) ? '#94A3B8' : '#0EA5E9',borderRadius:8,paddingVertical:8,alignItems:'center',flexDirection:'row',justifyContent:'center',gap:6, opacity: (!kpi || !dashboardData) ? 0.6 : 1}}
                data-testid="email-excel-btn"
              >
                {downloading==='email-excel' ? <ActivityIndicator size="small" color="#fff"/> : null}
                <Text style={{color:'#fff',fontSize:11,fontWeight:'700'}}>
                  {downloading==='email-excel' ? 'Queuing…' : '✉ Email Excel'}
                </Text>
              </TouchableOpacity>
            </View>
          )}
          {loadingPurity && <ActivityIndicator size="small" color={Colors.primary} style={{marginVertical:10}}/>}
          <ScrollView style={{maxHeight:400}}>
            {config.items.map((item: any, idx: number) => {
              // Render purity table for gold or studded
              if (item.type === 'purity_table') {
                return <PurityTable key={item.name} tableType={item.tableType} data={item.data} />;
              }
              // Regular row
              return (
                <TouchableOpacity
                  key={item.name + idx}
                  activeOpacity={item.drillPurity || item.drillStuddedArticle ? 0.6 : 1}
                  onPress={() => {
                    if (item.drillPurity) handlePurityTap(item.drillPurity);
                    else if (item.drillStuddedArticle) handleStuddedArticleTap(item.drillStuddedArticle);
                  }}
                  style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',paddingVertical:10,borderBottomWidth:1,borderBottomColor:'#F3F4F6', paddingLeft: item.indent ? 16 : 0, backgroundColor: item.indent ? '#FAFBFC' : 'transparent'}}
                  data-testid={`drill-item-${item.name}`}
                >
                  <View style={{flexDirection:'row',alignItems:'center'}}>
                    <Text style={{fontSize: item.indent ? 12 : 13, fontWeight: item.indent ? '500' : '600', color: item.indent ? '#6B7280' : '#374151'}}>{item.name}</Text>
                    {(item.drillPurity || item.drillStuddedArticle) && <Text style={{fontSize:10,color:'#94A3B8',marginLeft:6}}>{'>'}</Text>}
                  </View>
                  <View style={{alignItems:'flex-end'}}>
                    <DhValue value={item.display} style={{fontSize: item.indent ? 12 : 13, fontWeight:'700', color: item.indent ? '#2196F3' : '#1565C0'}} />
                    <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{item.pct}%</Text>
                  </View>
                </TouchableOpacity>
              );
            })}
            {config.items.length === 0 && <Text style={s.tapHint}>No data available</Text>}
          </ScrollView>
        </View>
      </TouchableOpacity>
      {/* v213.42 (20/05/2026): Export-scope MultiPickers. Mounted at the
          BreakdownModal root (not inside the canExportHere block) so
          they overlay above the main breakdown content on iOS where
          modal nesting can be finicky. They're inert unless the user
          taps the corresponding chip in the export-scope mini-bar. */}
      <MultiPicker
        visible={showExportBranchPicker}
        onClose={() => setShowExportBranchPicker(false)}
        title="Export scope — Branches"
        options={availableBranches.map((b) => ({key: b, label: b}))}
        selected={exportScopeBranches}
        onDone={(v) => { setExportScopeBranches(v); setShowExportBranchPicker(false); }}
      />
      <MultiPicker
        visible={showExportArticlePicker}
        onClose={() => setShowExportArticlePicker(false)}
        title="Export scope — Article types"
        options={ARTICLE_OPTIONS}
        selected={exportScopeArticles}
        onDone={(v) => { setExportScopeArticles(v); setShowExportArticlePicker(false); }}
      />
    </Modal>
  );
}

// Purity Table Component — renders a clean table for karat-level or article-level profit/discount data
function PurityTable({tableType, data}: {tableType: string; data: any[]}) {
  if (!data || data.length === 0) return null;
  const isGold = tableType === 'gold';
  const isStuddedArticle = tableType === 'studded_article';
  const headerBg = '#F8F9FB';
  const headerColor = '#64748B';

  if (isStuddedArticle) {
    // Calculate totals for studded article table
    const totals = data.reduce((acc: any, row: any) => ({
      profit: (acc.profit || 0) + (row.profit || 0),
      discount: (acc.discount || 0) + (row.discount || 0),
    }), {});

    return (
      <View style={{marginVertical:6, marginLeft:8, borderRadius:8, borderWidth:1, borderColor:'#E5E7EB', overflow:'hidden'}} data-testid="purity-table-studded_article">
        <View style={{flexDirection:'row', backgroundColor:headerBg, paddingVertical:7, paddingHorizontal:6}}>
          <Text style={{flex:2.2, fontSize:9, fontWeight:'700', color:headerColor}}>Article</Text>
          <Text style={{flex:1.5, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>GP</Text>
          <Text style={{flex:1.3, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Discount</Text>
          <Text style={{flex:1.3, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Disc %</Text>
          <Text style={{flex:1.1, fontSize:9, fontWeight:'700', color:headerColor, textAlign:'right'}}>Net Disc%</Text>
        </View>
        {data.map((row: any, i: number) => {
          const label = row.special_label || '-';
          const showSpecial = label !== '-';
          return (
            <View key={row.purity} style={{flexDirection:'row', paddingVertical:7, paddingHorizontal:6, borderTopWidth:1, borderTopColor:'#F3F4F6', backgroundColor: i % 2 === 0 ? '#FFFFFF' : '#FAFBFC'}} data-testid={`purity-row-${row.purity}`}>
              <Text style={{flex:2.2, fontSize:10, fontWeight:'700', color:'#1A1A2E'}} numberOfLines={1}>{row.purity}</Text>
              <DhValue value={`AED ${formatNum(row.profit)}`} style={{flex:1.5, fontSize:10, fontWeight:'600', color:'#1565C0', textAlign:'right'}} />
              <DhValue value={`AED ${formatNum(row.discount)}`} style={{flex:1.3, fontSize:10, fontWeight:'600', color:'#DC2626', textAlign:'right'}} />
              <Text style={{flex:1.3, fontSize:9, fontWeight:'500', color: showSpecial && (row.special_pct || 0) > 0 ? '#D97706' : '#94A3B8', textAlign:'right'}}>
                {showSpecial ? `${label} ${(row.special_pct || 0).toFixed(1)}%` : '-'}
              </Text>
              <Text style={{flex:1.1, fontSize:9, fontWeight:'500', color: (row.net_discount_pct || 0) > 0 ? '#DC2626' : '#94A3B8', textAlign:'right'}}>{(row.net_discount_pct || 0).toFixed(1)}%</Text>
            </View>
          );
        })}
        {data.length > 1 && (
          <View style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:6, borderTopWidth:2, borderTopColor:'#CBD5E1', backgroundColor:'#F0F4F8'}} data-testid="purity-row-total">
            <Text style={{flex:2.2, fontSize:10, fontWeight:'800', color:'#1A1A2E'}}>TOTAL</Text>
            <DhValue value={`AED ${formatNum(totals.profit)}`} style={{flex:1.5, fontSize:10, fontWeight:'700', color:'#1565C0', textAlign:'right'}} />
            <DhValue value={`AED ${formatNum(totals.discount)}`} style={{flex:1.3, fontSize:10, fontWeight:'700', color:'#DC2626', textAlign:'right'}} />
            <Text style={{flex:1.3, fontSize:9, fontWeight:'500', color:'#94A3B8', textAlign:'right'}}></Text>
            <Text style={{flex:1.1, fontSize:9, fontWeight:'500', color:'#94A3B8', textAlign:'right'}}></Text>
          </View>
        )}
      </View>
    );
  }

  // Gold / Studded purity tables
  const labelHeader = 'Purity';
  const profitHeader = isGold ? 'Making GP' : 'GP';
  const pctHeader = isGold ? 'Making %' : '';

  // Calculate totals
  const totals = data.reduce((acc: any, row: any) => ({
    making_profit: (acc.making_profit || 0) + (isGold ? (row.making_profit || 0) : (row.profit || 0)),
    discount: (acc.discount || 0) + (row.discount || 0),
  }), {});
  // Weighted average for making % and discount %
  const totalMakingPct = data.length > 0 ? data.reduce((s: number, r: any) => s + (r.making_pct || 0) * (isGold ? (r.making_profit || 0) : (r.profit || 0)), 0) / (totals.making_profit || 1) : 0;
  const totalDiscPct = data.length > 0 ? data.reduce((s: number, r: any) => s + (r.discount_pct || 0) * (r.discount || 0), 0) / (totals.discount || 1) : 0;

  return (
    <View style={{marginVertical:6, marginLeft:16, borderRadius:8, borderWidth:1, borderColor:'#E5E7EB', overflow:'hidden'}} data-testid={`purity-table-${tableType}`}>
      <View style={{flexDirection:'row', backgroundColor:headerBg, paddingVertical:7, paddingHorizontal:8}}>
        <Text style={{flex:1.2, fontSize:10, fontWeight:'700', color:headerColor}}>{labelHeader}</Text>
        <Text style={{flex:1.8, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>{profitHeader}</Text>
        <Text style={{flex:1.2, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>{pctHeader}</Text>
        <Text style={{flex:1.5, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Discount</Text>
        <Text style={{flex:1, fontSize:10, fontWeight:'700', color:headerColor, textAlign:'right'}}>Disc. %</Text>
      </View>
      {data.map((row: any, i: number) => (
        <View key={row.purity} style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:8, borderTopWidth:1, borderTopColor:'#F3F4F6', backgroundColor: i % 2 === 0 ? '#FFFFFF' : '#FAFBFC'}} data-testid={`purity-row-${row.purity}`}>
          <Text style={{flex:1.2, fontSize:11, fontWeight:'700', color:'#1A1A2E'}}>{row.purity}</Text>
          <DhValue value={`AED ${formatNum(isGold ? row.making_profit : row.profit)}`} style={{flex:1.8, fontSize:11, fontWeight:'600', color:'#1565C0', textAlign:'right'}} />
          <Text style={{flex:1.2, fontSize:10, fontWeight:'500', color:'#6B7280', textAlign:'right'}}>{isGold ? `${(row.making_pct || 0).toFixed(1)}%` : ''}</Text>
          <DhValue value={`AED ${formatNum(row.discount)}`} style={{flex:1.5, fontSize:11, fontWeight:'600', color:'#DC2626', textAlign:'right'}} />
          <Text style={{flex:1, fontSize:10, fontWeight:'500', color:'#DC2626', textAlign:'right'}}>{(row.discount_pct || 0).toFixed(1)}%</Text>
        </View>
      ))}
      {data.length > 1 && (
        <View style={{flexDirection:'row', paddingVertical:8, paddingHorizontal:8, borderTopWidth:2, borderTopColor:'#CBD5E1', backgroundColor:'#F0F4F8'}} data-testid="purity-row-total">
          <Text style={{flex:1.2, fontSize:11, fontWeight:'800', color:'#1A1A2E'}}>TOTAL</Text>
          <DhValue value={`AED ${formatNum(totals.making_profit)}`} style={{flex:1.8, fontSize:11, fontWeight:'700', color:'#1565C0', textAlign:'right'}} />
          <Text style={{flex:1.2, fontSize:10, fontWeight:'600', color:'#6B7280', textAlign:'right'}}>{isGold ? `${totalMakingPct.toFixed(1)}%` : ''}</Text>
          <DhValue value={`AED ${formatNum(totals.discount)}`} style={{flex:1.5, fontSize:11, fontWeight:'700', color:'#DC2626', textAlign:'right'}} />
          <Text style={{flex:1, fontSize:10, fontWeight:'600', color:'#DC2626', textAlign:'right'}}>{totalDiscPct.toFixed(1)}%</Text>
        </View>
      )}
    </View>
  );
}


// ===== SUB COMPONENTS =====
function KpiCard({label,value,color,sub,fullWidth}:{label:string;value:string;color:string;sub?:string;fullWidth?:boolean}) {
  return (
    <View style={[s.kpiCard, fullWidth && {width:'100%'}, {borderLeftWidth:3, borderLeftColor:color}]}>
      <Text style={[s.kpiLabel,{color,fontWeight:'700'}]}>{label.toUpperCase()}</Text>
      <DhValue value={value} style={[s.kpiValue,{color}]} />
      {sub ? <Text style={s.kpiSub}>{sub}</Text> : null}
    </View>
  );
}

function MiniMetric({label,value,color}:{label:string;value:string;color:string}) {
  return (
    <View style={s.miniMetric}>
      <Text style={s.miniMetricLbl}>{label}</Text>
      <DhValue value={value} style={[s.miniMetricVal,{color}]} />
    </View>
  );
}

function TargetProgressRow({label, actual, target, pct}:{label:string; actual:number; target:number; pct:number}) {
  // Achievement tone — same thresholds used elsewhere on the dashboard.
  const tone = pct >= 95 ? '#16A34A' : pct >= 70 ? '#F59E0B' : '#DC2626';
  const fillPct = Math.min(Math.max(pct, 0), 100);
  return (
    <View style={s.targetProgRow}>
      <View style={s.targetProgHeader}>
        <Text style={s.targetProgLabel}>{label}</Text>
        <Text style={[s.targetProgPct, {color: tone}]}>{Math.round(pct)}%</Text>
      </View>
      <View style={s.targetProgBg}>
        <View style={[s.targetProgFill, {width: `${fillPct}%`, backgroundColor: tone}]} />
      </View>
      <Text style={s.targetProgValues}>
        AED {formatNum(actual)} <Text style={s.targetProgOf}>of AED {formatNum(target)}</Text>
      </Text>
    </View>
  );
}

/**
 * Incentive Forecast — friendly nudge showing the GP/sales required to unlock
 * the next slab. Re-uses the backend `next_slab` + `gp_needed_for_next_slab`
 * + `sales_needed_for_next_slab` so the maths is single-sourced.
 */
function IncentiveForecast({my, avgBill}:{my:any; avgBill:number}) {
  const next = my.next_slab || {};
  const nextLo = next.min_achievement ?? 0;
  const nextHi = next.max_achievement;
  const nextRate = next.gold_per_gm ?? next.gold_fills_per_gm ?? 0;
  const currRate = my.incentive?.slab_applied?.gold_per_gm ?? my.incentive?.slab_applied?.gold_fills_per_gm ?? 0;
  const uplift = Math.max(0, nextRate - currRate);
  // Prefer the metric the salesperson is being measured on.
  const basis = my.forecast_basis === 'gp' ? 'GP' : 'sales';
  const needAmt = basis === 'GP' ? (my.gp_needed_for_next_slab || 0) : (my.sales_needed_for_next_slab || 0);
  const billsEst = (avgBill > 0 && my.sales_needed_for_next_slab > 0)
    ? Math.max(1, Math.ceil((my.sales_needed_for_next_slab || 0) / avgBill))
    : 0;
  return (
    <View style={s.forecastBlock} data-testid="my-forecast-block">
      <View style={s.forecastHeader}>
        <Ionicons name="rocket" size={14} color="#92400E" />
        <Text style={s.forecastTitle}>Next Slab Unlock</Text>
        <Text style={s.forecastSlabPill}>
          {nextHi == null ? `${nextLo}%+` : `${nextLo}%–${nextHi}%`}
        </Text>
      </View>
      <Text style={s.forecastHeadline}>
        AED {formatNum(needAmt)} more in {basis}
      </Text>
      <Text style={s.forecastSubline}>
        to unlock {nextRate} AED/gm gold
        {uplift > 0 ? ` (+${uplift.toFixed(2)} from your current ${currRate})` : ''}
      </Text>
      {billsEst > 0 && (
        <Text style={s.forecastHint}>
          ~{billsEst} more {billsEst === 1 ? 'bill' : 'bills'} at your average AED {formatNum(avgBill)}/bill.
        </Text>
      )}
    </View>
  );
}

function TrendChart({data}:{data:any[]}) {
  const items = data;
  const maxVal = Math.max(...items.map(d => d.amount||0), 1);
  const barH = 100;
  return (
    <View style={s.chartWrap}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View style={{flexDirection:'row',alignItems:'flex-end',gap:3,height:barH+30,paddingHorizontal:4}}>
          {items.map((d,i) => {
            const h = Math.max((d.amount/maxVal)*barH, 2);
            const dateStr = d.date ? d.date.substring(8,10)+'/'+d.date.substring(5,7) : '';
            return (
              <View key={i} style={{alignItems:'center',width:32}}>
                <Text style={{fontSize:8,color:Colors.textSecondary,marginBottom:2}}>{formatNum(d.amount)}</Text>
                <View style={{width:20,height:h,backgroundColor:d.amount>0?'#C04365':'#E5E7EB',borderRadius:4}}/>
                <Text style={{fontSize:8,color:Colors.textSecondary,marginTop:3}}>{dateStr}</Text>
              </View>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
}

function TargetCard({data, onTap}:{data:any; onTap?: () => void}) {
  // The team has moved to GP-driven targets. When a salesperson row has only
  // gp_target set (sales target = 0), we show GP-vs-GP comparison instead of
  // sales-vs-sales — otherwise the card would render "Target: AED 0" and a
  // 0% bar even though the salesperson has hit 100%+ of their GP target.
  // Priority: prefer GP comparison when gp_target > 0 and sales target = 0.
  const hasGpTarget = (data.gp_target || 0) > 0;
  const hasSalesTarget = (data.target || 0) > 0;
  const useGp = hasGpTarget && !hasSalesTarget;
  const target = useGp ? (data.gp_target || 0) : (data.target || 0);
  const actual = useGp ? (data.gp_actual || 0) : (data.actual || 0);
  // v212.8 (18/05/2026): full-month (un-prorated) target. When the active
  // period is "custom" the backend prorates `target` to the selected slice
  // (e.g. 4 days out of 31 → 12.9% of monthly). Showing only the prorated
  // value confused users — they saw 16K on mobile vs 112K on the portal
  // and asked "what target is uploaded?". The fix surfaces BOTH numbers
  // when proration is active, with an explicit "Monthly: …" caption.
  const targetFull = useGp ? (data.gp_target_full ?? data.gp_target ?? 0) : (data.target_full ?? data.target ?? 0);
  const isProrated = targetFull > 0 && Math.abs(targetFull - target) > 0.5;
  // v213.51 — User feedback: drop the "(GP)" suffix from the row header
  // ("please remove gp in that employee name"). The bar colour + actual/
  // target numbers already convey whether GP or Sales mode is active —
  // adding "(GP)" to every name was redundant clutter on small screens.
  const labelSuffix = '';
  const pct = target > 0 ? Math.round((actual/target)*100) : 0;
  // Visual bar stays clamped to 0..100% — going wider would distort the
  // layout. The TEXT shows the real percentage (no cap), so directors can
  // see "595%" instead of misleadingly "200%". User feedback (14/05/2026):
  // "why there is capping of 200%".
  const barPct = Math.min(Math.max(pct, 0), 100);
  const barColor = pct >= 100 ? '#22c55e' : pct >= 70 ? '#f59e0b' : '#ef4444';
  const gap = target - actual;
  // Display name with employee code prefix when available — user asked for
  // "emp code not by name". Format: "046 — SAMBASIVA PAILA".
  //
  // v213.51 — Trim full names to FIRST TWO WORDS ("name for only 2 words")
  // so card rows stay scannable. "SAYYED BINIYAMIN KEEKOTTE MADATHINGAL"
  // → "SAYYED BINIYAMIN".
  const code = (data.employee_code || '').trim();
  const _nameParts = String(data.name || '').trim().split(/\s+/);
  const _shortName = _nameParts.slice(0, 2).join(' ');
  const displayName = code ? `${code} — ${_shortName}` : _shortName;
  // "Source: <months> · uploaded <date> by <uploader>" caption — answers
  // the user's audit question "from where the target is getting calculated?"
  const monthsList: number[] = useGp ? (data.gp_target_months || []) : (data.sales_target_months || []);
  const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const monthsText = monthsList.length > 0
    ? monthsList.map((m: number) => monthNames[m-1]).join(', ')
    : '';
  const uploadedAt = data.last_updated_at ? formatDateDDMMYYYY(data.last_updated_at) : '';
  const uploadedBy = data.uploaded_by || '';
  const sourceParts: string[] = [];
  if (monthsText) sourceParts.push(`Source: ${monthsText}`);
  if (uploadedAt) sourceParts.push(`uploaded ${uploadedAt}`);
  if (uploadedBy) sourceParts.push(`by ${uploadedBy}`);
  const sourceLabel = sourceParts.join(' · ');
  return (
    <TouchableOpacity
      style={s.targetCard}
      onPress={onTap}
      disabled={!onTap}
      activeOpacity={onTap ? 0.7 : 1}
    >
      <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:6}}>
        <Text style={[s.targetName, {flex:1, marginRight:8}]} numberOfLines={1} ellipsizeMode="tail">{displayName}{labelSuffix}</Text>
        <View style={{flexDirection:'row',alignItems:'center'}}>
          <Text style={[s.targetPct,{color:barColor}]}>{pct}%</Text>
          {onTap && (
            <Text style={{fontSize:14,color:'#94A3B8',marginLeft:6}}>›</Text>
          )}
        </View>
      </View>
      <View style={s.targetBarBg}>
        <View style={[s.targetBarFill,{width:`${barPct}%`,backgroundColor:barColor}]}/>
      </View>
      <View style={{flexDirection:'row',justifyContent:'space-between',marginTop:4}}>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.targetLabel}>Target: </Text><DhValue value={`AED ${formatNum(target)}`} style={s.targetLabel} /></View>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.targetLabel}>Actual: </Text><DhValue value={`AED ${formatNum(actual)}`} style={s.targetLabel} /></View>
        <Text style={[s.targetLabel,{color: gap>0?'#ef4444':'#22c55e',fontWeight:'600' as any}]}>
          {gap > 0 ? `Gap: ${formatNum(gap)}` : `Over: ${formatNum(Math.abs(gap))}`}
        </Text>
      </View>
      {!!sourceLabel && (
        <Text style={{fontSize:10,color:'#94A3B8',marginTop:4,fontStyle:'italic'}}>{sourceLabel}</Text>
      )}
      {isProrated && (
        <View style={{flexDirection:'row',alignItems:'center',marginTop:4,paddingTop:4,borderTopWidth:1,borderTopColor:'#F1F5F9',flexWrap:'wrap'}} data-testid="target-prorated-banner">
          <Text style={{fontSize:10,color:'#B45309',fontWeight:'700'}}>ℹ Prorated for selected dates · </Text>
          <Text style={{fontSize:10,color:'#475569',fontWeight:'600'}}>Monthly: </Text>
          <DhValue value={`AED ${formatNum(targetFull)}`} style={{fontSize:10,color:'#1A1A2E',fontWeight:'700'}} />
        </View>
      )}
    </TouchableOpacity>
  );
}

// v213.101 — Person view of "Target vs Actual" grouped by branch.
// Shows a row of branch filter chips (All + each branch) and, beneath it,
// collapsible per-branch sections (e.g. "KARAMA (5)") with the salesperson
// TargetCards underneath. Tapping a person opens their Performance Review.
function TargetPersonView({persons, year, month, period}:{persons:any[]; year:number; month:number; period:string}) {
  const router = useRouter();
  const [branchFilter, setBranchFilter] = React.useState<string>('all');
  const [collapsed, setCollapsed] = React.useState<Record<string, boolean>>({});

  // Distinct branches in stable order: most-populated first, then A→Z.
  const counts: Record<string, number> = {};
  const branchOrder: string[] = [];
  persons.forEach((p) => {
    const b = p.branch || 'Unassigned';
    if (!(b in counts)) { counts[b] = 0; branchOrder.push(b); }
    counts[b] += 1;
  });
  branchOrder.sort((a, b) => (counts[b] - counts[a]) || a.localeCompare(b));

  // If the active filter no longer exists (period/branch changed), fall back to All.
  const activeFilter = (branchFilter !== 'all' && !branchOrder.includes(branchFilter)) ? 'all' : branchFilter;
  const visibleBranches = activeFilter === 'all' ? branchOrder : [activeFilter];

  const openPerson = (t: any) => {
    router.push({
      pathname: '/director/performance-review',
      params: { focus_sp: t.name, year: String(year), month: String(month) },
    });
  };

  return (
    <>
      {branchOrder.length > 1 && (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          style={{marginBottom:10}}
          contentContainerStyle={{gap:6,paddingRight:8}}
          testID="target-branch-chip-row"
        >
          <TouchableOpacity
            onPress={() => setBranchFilter('all')}
            style={[s.branchChip, activeFilter==='all'&&s.branchChipActive]}
            testID="target-branch-chip-all"
          >
            <Text style={[s.branchChipText, activeFilter==='all'&&s.branchChipTextActive]}>All ({persons.length})</Text>
          </TouchableOpacity>
          {branchOrder.map((b) => (
            <TouchableOpacity
              key={b}
              onPress={() => setBranchFilter(b)}
              style={[s.branchChip, activeFilter===b&&s.branchChipActive]}
              testID={`target-branch-chip-${b}`}
            >
              <Text style={[s.branchChipText, activeFilter===b&&s.branchChipTextActive]}>{b} ({counts[b]})</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}

      {visibleBranches.map((b) => {
        const rows = persons.filter((p) => (p.branch || 'Unassigned') === b);
        const isCollapsed = !!collapsed[b];
        return (
          <View key={b} style={{marginBottom:10}}>
            <TouchableOpacity
              onPress={() => setCollapsed(prev => ({...prev, [b]: !prev[b]}))}
              style={s.branchGroupHeader}
              testID={`target-branch-group-${b}`}
            >
              <Text style={s.branchGroupTitle}>{b} <Text style={s.branchGroupCount}>({rows.length})</Text></Text>
              <Text style={s.branchGroupChevron}>{isCollapsed ? '▸' : '▾'}</Text>
            </TouchableOpacity>
            {!isCollapsed && rows.map((t, i) => (
              <TargetCard key={i} data={t} onTap={t.name ? () => openPerson(t) : undefined} />
            ))}
          </View>
        );
      })}
    </>
  );
}


function BranchCard({data}:{data:any}) {
  return (
    <View style={s.branchCard}>
      <View style={s.branchHeader}><Text style={s.branchName}>{data.branch}</Text><Text style={s.branchTeam}>{data.salespeople_count} staff</Text></View>
      <View style={s.branchMetrics}>
        <View style={{flexDirection:"row",alignItems:"center"}}><Text style={s.branchMetric}>Sales: </Text><DhValue value={`AED ${formatNum(data.sales_amount)}`} style={s.branchMetric} /></View>
        <View style={{flexDirection:"row",alignItems:"center",flexWrap:"wrap"}}><Text style={s.branchMetric}>GP: </Text><DhValue value={`AED ${formatNum(data.profit)}`} style={s.branchMetric} /><Text style={s.branchMetric}> | Bills: {data.bills}</Text></View>
        <Text style={[s.branchMetric,{color:'#D4A017'}]}>Weight: {data.gross_wt.toFixed(1)} gm</Text>
      </View>
    </View>
  );
}

function RankRow({data,isMe}:{data:any;isMe:boolean}) {
  const trophy = data.rank===1?'1st':data.rank===2?'2nd':data.rank===3?'3rd':`#${data.rank}`;
  return (
    <View style={[s.rankRow,isMe&&s.rankRowMe]}>
      <View style={s.rankLeft}>
        <Text style={[s.rankPos,data.rank<=3&&{color:'#D4A017',fontWeight:'800' as any}]}>{trophy}</Text>
        <View style={{flex:1}}><Text style={[s.rankName,isMe&&{color:Colors.primary}]}>{data.sales_person}</Text><Text style={s.rankBranch}>{data.branch} | {data.total_bills} bills</Text></View>
      </View>
      <View style={{alignItems:'flex-end'}}><DhValue value={`AED ${formatNum(data.total_sales)}`} style={s.rankSales} /><Text style={s.rankProfit}>GP: {formatNum(data.total_profit)}</Text></View>
    </View>
  );
}

function MultiPicker({visible,onClose,title,options,selected,onDone}:any) {
  const [sel, setSel] = React.useState<string[]>(selected);
  React.useEffect(() => { if(visible) setSel(selected); }, [visible]);
  const toggle = (k:string) => setSel(prev => prev.includes(k) ? prev.filter(x=>x!==k) : [...prev,k]);
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <TouchableOpacity style={s.modalOverlay} activeOpacity={1} onPress={onClose}>
        <View style={s.modalContent} onStartShouldSetResponder={() => true}>
          <View style={{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:12}}>
            <Text style={s.modalTitle}>{title}</Text>
            <View style={{flexDirection:'row',gap:20,alignItems:'center'}}>
              {sel.length > 0 && <TouchableOpacity onPress={() => setSel([])} style={{paddingHorizontal:8,paddingVertical:4}}><Text style={{color:'#DC2626',fontSize:12,fontWeight:'600'}}>Clear</Text></TouchableOpacity>}
              <TouchableOpacity onPress={() => onDone(sel)} style={{paddingHorizontal:8,paddingVertical:4}}><Text style={{color:'#C04365',fontSize:14,fontWeight:'700'}}>Done</Text></TouchableOpacity>
            </View>
          </View>
          {sel.length>0 && <Text style={{fontSize:11,color:Colors.textSecondary,marginBottom:8}}>{sel.length} selected</Text>}
          <ScrollView style={{maxHeight:400}}>
            {options.map((opt:any) => {
              const active = sel.includes(opt.key);
              return (
                <TouchableOpacity key={opt.key} onPress={() => toggle(opt.key)} style={[s.modalOption,active&&s.modalOptionActive]}>
                  <View style={[s.checkBox,active&&s.checkBoxActive]}>
                    {active && <Text style={s.checkMark}>{'✓'}</Text>}
                  </View>
                  <Text style={[s.modalOptionText,active&&s.modalOptionTextActive]}>{opt.label}</Text>
                </TouchableOpacity>
              );
            })}
            {options.length===0 && <Text style={s.tapHint}>No options available</Text>}
          </ScrollView>
        </View>
      </TouchableOpacity>
    </Modal>
  );
}

function CalendarPicker({visible, onClose, title, selectedDate, onSelect}:{visible:boolean; onClose:()=>void; title:string; selectedDate:string; onSelect:(d:string)=>void}) {
  const parsedDate = selectedDate ? new Date(selectedDate) : new Date();
  const [viewYear, setViewYear] = React.useState(parsedDate.getFullYear());
  const [viewMonth, setViewMonth] = React.useState(parsedDate.getMonth());
  React.useEffect(() => {
    if (visible && selectedDate) {
      const d = new Date(selectedDate);
      setViewYear(d.getFullYear());
      setViewMonth(d.getMonth());
    }
  }, [visible, selectedDate]);
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
  const firstDayOfWeek = new Date(viewYear, viewMonth, 1).getDay();
  const days: (number|null)[] = [];
  for (let i = 0; i < firstDayOfWeek; i++) days.push(null);
  for (let i = 1; i <= daysInMonth; i++) days.push(i);
  const selDay = selectedDate ? new Date(selectedDate) : null;
  const isSelected = (d: number) => selDay && selDay.getFullYear() === viewYear && selDay.getMonth() === viewMonth && selDay.getDate() === d;
  const prevMonth = () => { if (viewMonth === 0) { setViewMonth(11); setViewYear(viewYear - 1); } else setViewMonth(viewMonth - 1); };
  const nextMonth = () => { if (viewMonth === 11) { setViewMonth(0); setViewYear(viewYear + 1); } else setViewMonth(viewMonth + 1); };
  const handleSelect = (d: number) => {
    const iso = `${viewYear}-${String(viewMonth + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    onSelect(iso);
  };
  const mNames = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  const weekDays = ['Su','Mo','Tu','We','Th','Fr','Sa'];
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.modalOverlay}>
        <View style={s.calOverlayBackdrop}>
          <TouchableOpacity style={{flex:1}} activeOpacity={1} onPress={onClose}/>
        </View>
        <View style={s.calendarContent}>
          <Text style={s.modalTitle}>{title}</Text>
          <View style={s.calNavRow}>
            <TouchableOpacity onPress={prevMonth} style={s.calNavBtn}><Text style={s.calNavText}>{'<'}</Text></TouchableOpacity>
            <Text style={s.calMonthLabel}>{mNames[viewMonth]} {viewYear}</Text>
            <TouchableOpacity onPress={nextMonth} style={s.calNavBtn}><Text style={s.calNavText}>{'>'}</Text></TouchableOpacity>
          </View>
          <View style={s.calWeekRow}>
            {weekDays.map(w => <Text key={w} style={s.calWeekDay}>{w}</Text>)}
          </View>
          <View style={[s.calGrid,{minHeight:6*36}]}>
            {days.map((d, i) => d ? (
              <TouchableOpacity key={i} style={[s.calCell, isSelected(d) && s.calCellSelected]} onPress={() => handleSelect(d)}>
                <Text style={[s.calCellText, isSelected(d) && s.calCellTextSelected]}>{d}</Text>
              </TouchableOpacity>
            ) : (
              <View key={i} style={s.calCell}><Text style={s.calCellText}>{''}</Text></View>
            ))}
          </View>
          <TouchableOpacity onPress={onClose} style={s.calCloseBtn}><Text style={s.calCloseText}>Cancel</Text></TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

// ===== STYLES =====
const s = StyleSheet.create({
  container:{flex:1,backgroundColor:Colors.background},
  center:{flex:1,justifyContent:'center',alignItems:'center',padding:30},
  header:{paddingHorizontal:20,paddingTop:16,paddingBottom:8},
  headerRow:{flexDirection:'row',justifyContent:'space-between',alignItems:'flex-start'},
  headerTitle:{fontSize:22,fontWeight:'700',color:Colors.textPrimary},
  headerSub:{fontSize:12,color:Colors.textSecondary,marginTop:2},
  lastDateBadge:{backgroundColor:'#FDF2F4',paddingHorizontal:10,paddingVertical:4,borderRadius:10},
  lastDateText:{fontSize:10,color:'#C04365',fontWeight:'700'},
  errorText:{color:Colors.error,fontSize:13,textAlign:'center',marginVertical:10},
  periodRow:{flexDirection:'row',marginHorizontal:20,marginVertical:8,backgroundColor:Colors.cardBackground,borderRadius:10,borderWidth:1,borderColor:Colors.border,overflow:'hidden'},
  periodBtn:{flex:1,paddingVertical:10,alignItems:'center'},
  periodBtnActive:{backgroundColor:'#C04365'},
  periodBtnText:{fontSize:13,fontWeight:'600',color:Colors.textSecondary},
  periodBtnTextActive:{color:'#fff'},
  dateNav:{flexDirection:'row',alignItems:'center',justifyContent:'center',paddingVertical:8,marginHorizontal:20},
  navBtn:{paddingHorizontal:18,paddingVertical:6},
  navBtnText:{fontSize:20,fontWeight:'700',color:Colors.primary},
  navLabel:{fontSize:16,fontWeight:'700',color:Colors.textPrimary,minWidth:160,textAlign:'center'},
  customDateRow:{flexDirection:'row',gap:10,marginHorizontal:20,marginVertical:6},
  dateInputWrap:{flex:1},
  dateInputLabel:{fontSize:10,fontWeight:'600',color:Colors.textSecondary,marginBottom:2},
  dateInput:{borderWidth:1,borderColor:Colors.border,borderRadius:8,paddingHorizontal:10,paddingVertical:8,fontSize:13,color:Colors.textPrimary,backgroundColor:Colors.cardBackground},
  filtersRow:{flexDirection:'row',gap:8,marginHorizontal:20,marginVertical:6,alignItems:'center'},
  filterChip:{flexDirection:'row',alignItems:'center',backgroundColor:Colors.cardBackground,borderWidth:1,borderColor:Colors.border,borderRadius:8,paddingHorizontal:12,paddingVertical:8,flex:1,maxWidth:180},
  filterChipText:{fontSize:12,color:Colors.textPrimary,flex:1},
  filterChipArrow:{fontSize:8,color:'#999',marginLeft:4},
  clearBtn:{paddingHorizontal:10,paddingVertical:6},
  clearBtnText:{fontSize:12,color:'#DC2626',fontWeight:'600'},
  kpiGrid:{flexDirection:'row',flexWrap:'wrap',gap:8,marginHorizontal:20,marginTop:10},
  kpiCard:{width:'48%' as any,backgroundColor:Colors.cardBackground,borderRadius:12,padding:14,borderWidth:1,borderColor:Colors.border},
  kpiLabel:{fontSize:11,fontWeight:'600',color:Colors.textSecondary,textTransform:'uppercase',letterSpacing:0.3},
  kpiValue:{fontSize:14,fontWeight:'800',marginTop:2},
  kpiSub:{fontSize:8,color:'#888',marginTop:1},
  quickStats:{flexDirection:'row',marginHorizontal:20,marginTop:8,backgroundColor:Colors.cardBackground,borderRadius:10,paddingVertical:10,borderWidth:1,borderColor:Colors.border},
  qsItem:{flex:1,alignItems:'center'},
  qsVal:{fontSize:14,fontWeight:'700',color:Colors.textPrimary},
  qsLbl:{fontSize:10,color:Colors.textSecondary,marginTop:1},
  qsDivider:{width:1,backgroundColor:Colors.border},
  section:{marginHorizontal:16,marginTop:16},
  sectionTitle:{fontSize:16,fontWeight:'700',color:Colors.textPrimary},
  sectionHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:8},
  expandArrow:{fontSize:12,color:Colors.textSecondary},
  tapHint:{textAlign:'center',color:Colors.textSecondary,fontSize:11,paddingVertical:8,fontStyle:'italic'},
  chartWrap:{backgroundColor:Colors.cardBackground,borderRadius:12,padding:12,borderWidth:1,borderColor:Colors.border,marginTop:6},
  tglBtn:{paddingHorizontal:10,paddingVertical:4,borderRadius:6,borderWidth:1,borderColor:Colors.border},
  tglBtnActive:{backgroundColor:'#C04365',borderColor:'#C04365'},
  tglBtnText:{fontSize:11,color:Colors.textSecondary,fontWeight:'600'},
  tglBtnTextActive:{color:'#fff'},
  // v213.101 — Target vs Actual "Person" branch filter chips + group headers.
  branchChip:{paddingHorizontal:12,paddingVertical:6,borderRadius:16,borderWidth:1,borderColor:Colors.border,backgroundColor:'#fff'},
  branchChipActive:{backgroundColor:'#C04365',borderColor:'#C04365'},
  branchChipText:{fontSize:12,color:Colors.textSecondary,fontWeight:'600'},
  branchChipTextActive:{color:'#fff'},
  branchGroupHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',backgroundColor:'#F8F0F2',borderRadius:8,paddingVertical:8,paddingHorizontal:12,marginBottom:6,borderLeftWidth:3,borderLeftColor:'#C04365'},
  branchGroupTitle:{fontSize:13,fontWeight:'700',color:'#7A2540',letterSpacing:0.3},
  branchGroupCount:{fontSize:12,fontWeight:'600',color:'#C04365'},
  branchGroupChevron:{fontSize:14,color:'#7A2540',fontWeight:'700'},
  // v212.0 (16/05/2026): Gold Making Discount alert banner — surfaces above
  // the tile when the combined discount % crosses 50% (red tier). The user
  // explicitly asked for an alert at this threshold so they can intervene
  // before margins get permanently eroded.
  gmdAlertBanner:{marginHorizontal:20,marginTop:14,backgroundColor:'#FEE2E2',borderLeftWidth:4,borderLeftColor:'#B91C1C',borderRadius:8,paddingHorizontal:14,paddingVertical:10},
  gmdAlertText:{fontSize:13,fontWeight:'700',color:'#7F1D1D'},
  // v212.2 (18/05/2026): tiny rounded chip used to render each stock-item
  // attribute (supplier / sub-brand / gender / etc) on the Level-4 item
  // detail rows. Kept compact (fontSize 10, paddingX 6) so 4-6 chips fit
  // on a single phone-width row without wrapping awkwardly.
  stockChip:{fontSize:10,fontWeight:'600',color:'#475569',backgroundColor:'#F1F5F9',paddingHorizontal:6,paddingVertical:2,borderRadius:6,overflow:'hidden'},
  targetCard:{backgroundColor:Colors.cardBackground,borderRadius:10,padding:12,marginBottom:6,borderWidth:1,borderColor:Colors.border},
  targetName:{fontSize:13,fontWeight:'600',color:Colors.textPrimary},
  targetPct:{fontSize:14,fontWeight:'800'},
  targetBarBg:{height:8,backgroundColor:'#F3F4F6',borderRadius:4,overflow:'hidden'},
  targetBarFill:{height:8,borderRadius:4},
  targetLabel:{fontSize:10,color:Colors.textSecondary},
  myCard:{backgroundColor:Colors.cardBackground,borderRadius:14,padding:16,borderWidth:1,borderColor:Colors.border,borderLeftWidth:4,borderLeftColor:'#C04365'},
  myCardHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:12},
  myCardName:{fontSize:15,fontWeight:'700',color:Colors.textPrimary},
  rankBadge:{alignItems:'center',backgroundColor:'#FDF2F4',borderRadius:10,paddingHorizontal:12,paddingVertical:4},
  rankNum:{fontSize:18,fontWeight:'800',color:'#C04365'},
  rankOf:{fontSize:9,color:Colors.textSecondary},
  myMetrics:{flexDirection:'row',flexWrap:'wrap',gap:6},
  miniMetric:{width:'48%' as any,backgroundColor:Colors.background,borderRadius:8,padding:8,borderWidth:1,borderColor:Colors.border},
  miniMetricLbl:{fontSize:10,color:Colors.textSecondary,fontWeight:'600'},
  miniMetricVal:{fontSize:14,fontWeight:'700',marginTop:1},
  // Target progress block — sits between MiniMetric grid and incentive block.
  targetBlock:{marginTop:14,paddingTop:12,borderTopWidth:1,borderTopColor:Colors.border,gap:8},
  targetBlockTitle:{fontSize:10,fontWeight:'800',color:Colors.textSecondary,letterSpacing:1,textTransform:'uppercase'},
  targetEmpty:{marginTop:12,paddingTop:10,borderTopWidth:1,borderTopColor:Colors.border},
  targetEmptyText:{fontSize:11,color:Colors.textSecondary,fontStyle:'italic'},
  targetProgRow:{gap:3},
  targetProgHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center'},
  targetProgLabel:{fontSize:11,fontWeight:'700',color:Colors.textPrimary,textTransform:'uppercase',letterSpacing:0.3},
  targetProgPct:{fontSize:13,fontWeight:'800'},
  targetProgBg:{height:6,backgroundColor:'#F3F4F6',borderRadius:3,overflow:'hidden'},
  targetProgFill:{height:6,borderRadius:3},
  targetProgValues:{fontSize:10,color:Colors.textPrimary,fontWeight:'600'},
  targetProgOf:{color:Colors.textSecondary,fontWeight:'500'},
  // Incentive block — green accent matches the GP card colour family.
  incentiveBlock:{
    marginTop:14,paddingTop:12,paddingHorizontal:10,paddingBottom:10,
    borderRadius:10,backgroundColor:'#F0FDF4',borderWidth:1,borderColor:'#BBF7D0',
  },
  incentiveHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:4},
  incentiveTitle:{fontSize:11,fontWeight:'800',color:'#166534',letterSpacing:0.8,textTransform:'uppercase'},
  incentiveTotal:{fontSize:18,fontWeight:'800',color:'#166534'},
  incentiveSlabRow:{flexDirection:'row',alignItems:'center',gap:6,marginBottom:6,flexWrap:'wrap'},
  incentiveSlabLabel:{fontSize:9,fontWeight:'700',color:'#166534',letterSpacing:0.5,textTransform:'uppercase'},
  incentiveSlabValue:{fontSize:11,fontWeight:'700',color:'#166534',backgroundColor:'#DCFCE7',paddingHorizontal:6,paddingVertical:2,borderRadius:4},
  incentiveSlabHint:{fontSize:10,color:'#166534',opacity:0.75},
  incentiveBreak:{flexDirection:'row',flexWrap:'wrap',gap:8},
  incentiveBreakItem:{fontSize:10,color:'#166534',fontWeight:'600'},
  // Forecast block — amber accent, sits below the green incentive block.
  forecastBlock:{
    marginTop:10,paddingTop:10,paddingHorizontal:10,paddingBottom:10,
    borderRadius:10,backgroundColor:'#FFFBEB',borderWidth:1,borderColor:'#FDE68A',
  },
  forecastHeader:{flexDirection:'row',alignItems:'center',gap:6,marginBottom:4,flexWrap:'wrap'},
  forecastTitle:{fontSize:11,fontWeight:'800',color:'#92400E',letterSpacing:0.8,textTransform:'uppercase'},
  forecastSlabPill:{fontSize:10,fontWeight:'700',color:'#92400E',backgroundColor:'#FDE68A',paddingHorizontal:6,paddingVertical:2,borderRadius:4,marginLeft:'auto'},
  forecastHeadline:{fontSize:15,fontWeight:'800',color:'#92400E',marginTop:2},
  forecastSubline:{fontSize:11,color:'#92400E',fontWeight:'600',marginTop:2,opacity:0.9},
  forecastHint:{fontSize:10,color:'#92400E',fontStyle:'italic',marginTop:4,opacity:0.75},
  breakdownRow:{flexDirection:'row',justifyContent:'space-between',backgroundColor:Colors.cardBackground,borderRadius:10,padding:12,marginBottom:6,borderWidth:1,borderColor:Colors.border},
  breakdownRowGold:{borderLeftWidth:3,borderLeftColor:'#D4A017'},
  breakdownLabel:{fontSize:13,fontWeight:'600',color:Colors.textPrimary},
  breakdownSub:{fontSize:11,color:Colors.textSecondary,marginTop:1},
  breakdownValue:{fontSize:13,fontWeight:'700',color:Colors.textPrimary},
  breakdownProfit:{fontSize:11,fontWeight:'600',marginTop:1},
  branchCard:{backgroundColor:Colors.cardBackground,borderRadius:12,marginBottom:8,borderWidth:1,borderColor:Colors.border,borderLeftWidth:4,borderLeftColor:Colors.primary,padding:14},
  branchHeader:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginBottom:6},
  branchName:{fontSize:14,fontWeight:'700',color:Colors.textPrimary},
  branchTeam:{fontSize:11,color:Colors.textSecondary,backgroundColor:'#F3F4F6',paddingHorizontal:8,paddingVertical:2,borderRadius:8},
  branchMetrics:{gap:2},
  branchMetric:{fontSize:12,color:Colors.textSecondary},
  rankRow:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',backgroundColor:Colors.cardBackground,borderRadius:10,padding:10,marginBottom:5,borderWidth:1,borderColor:Colors.border},
  rankRowMe:{borderColor:'#C04365',borderWidth:2,backgroundColor:'#FDF2F5'},
  rankLeft:{flexDirection:'row',alignItems:'center',gap:8,flex:1},
  rankPos:{fontSize:13,fontWeight:'700',color:Colors.textSecondary,minWidth:30},
  rankName:{fontSize:12,fontWeight:'600',color:Colors.textPrimary},
  rankBranch:{fontSize:10,color:Colors.textSecondary},
  rankSales:{fontSize:12,fontWeight:'700',color:Colors.textPrimary},
  rankProfit:{fontSize:10,color:'#2d6a4f',fontWeight:'600'},
  emptyCard:{margin:16,backgroundColor:Colors.cardBackground,borderRadius:16,padding:30,alignItems:'center',borderWidth:1,borderColor:Colors.border},
  emptyTitle:{fontSize:18,fontWeight:'600',color:Colors.textPrimary,marginTop:8},
  emptyText:{fontSize:13,color:Colors.textSecondary,marginTop:8,textAlign:'center'},
  modalOverlay:{flex:1,backgroundColor:'rgba(0,0,0,0.4)',justifyContent:'flex-end'},
  modalContent:{backgroundColor:'#fff',borderTopLeftRadius:20,borderTopRightRadius:20,padding:20,maxHeight:'60%'},
  modalTitle:{fontSize:16,fontWeight:'700',color:Colors.textPrimary},
  modalOption:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:12,paddingHorizontal:4,borderBottomWidth:1,borderBottomColor:'#F3F4F6'},
  modalOptionActive:{backgroundColor:'#FDF2F4'},
  modalOptionText:{fontSize:14,color:Colors.textPrimary},
  modalOptionTextActive:{color:'#C04365',fontWeight:'600'},
  checkBox:{width:22,height:22,borderRadius:6,borderWidth:2,borderColor:'#D1D5DB',alignItems:'center',justifyContent:'center'},
  checkBoxActive:{backgroundColor:'#C04365',borderColor:'#C04365'},
  checkMark:{color:'#fff',fontSize:13,fontWeight:'700'},
  datePickerBtn:{flex:1,backgroundColor:Colors.cardBackground,borderWidth:1,borderColor:Colors.border,borderRadius:8,paddingHorizontal:12,paddingVertical:10},
  datePickerValue:{fontSize:14,fontWeight:'600',color:Colors.textPrimary,marginTop:2},
  loadMoreBtn:{alignItems:'center',paddingVertical:10,marginTop:4,backgroundColor:Colors.cardBackground,borderRadius:8,borderWidth:1,borderColor:Colors.border},
  loadMoreText:{fontSize:12,fontWeight:'600',color:'#C04365'},
  calendarContent:{backgroundColor:'#fff',borderTopLeftRadius:20,borderTopRightRadius:20,padding:20},
  calOverlayBackdrop:{flex:1},
  calNavRow:{flexDirection:'row',justifyContent:'space-between',alignItems:'center',marginTop:12,marginBottom:12},
  calNavBtn:{paddingHorizontal:16,paddingVertical:8},
  calNavText:{fontSize:20,fontWeight:'700',color:'#C04365'},
  calMonthLabel:{fontSize:16,fontWeight:'700',color:Colors.textPrimary},
  calWeekRow:{flexDirection:'row',marginBottom:4},
  calWeekDay:{width:`${100/7}%` as any,textAlign:'center',fontSize:11,fontWeight:'600',color:Colors.textSecondary,paddingVertical:4},
  calGrid:{flexDirection:'row',flexWrap:'wrap'},
  calCell:{width:`${100/7}%` as any,height:36,alignItems:'center',justifyContent:'center',borderRadius:18},
  calCellSelected:{backgroundColor:'#C04365'},
  calCellText:{fontSize:14,color:Colors.textPrimary,fontWeight:'500'},
  calCellTextSelected:{color:'#fff',fontWeight:'700'},
  calCloseBtn:{alignItems:'center',paddingVertical:12,marginTop:8},
  calCloseText:{fontSize:14,fontWeight:'600',color:Colors.textSecondary},
});
