import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, Modal, TextInput, Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { s } from './sales.styles';
import { formatNum, DhValue, SummaryCard, DrillModalHeader } from './salesShared';
import { PurityTable, MultiPicker } from './SalesComponents';
import { KaratTrend } from './KaratTrend';
import { getBreakdownConfig } from './breakdownConfig';
import { StockDrillModal, CategoryDrillModal, ProductDrillModal, PurityDrillModal } from './BreakdownDrills';


function BreakdownModal({activeType, kpi, onClose, filterParams, periodInfo, dashboardData}: {activeType: string|null, kpi: any, onClose: () => void, filterParams?: any, periodInfo?: any, dashboardData?: any}) {
  const config = getBreakdownConfig(activeType||'', kpi, dashboardData?.branch_gold_purity, dashboardData?.branch_breakdown);
  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canExport = hasPermission('sales_dashboard', 'export') || hasPermission('sales_turnover', 'export');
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
    purity: string, product?: string, articleType?: string, category?: string, subCategory?: string,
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
    args: {product?: string; articleType?: string; category?: string; subCategory?: string; groupBy?: string | null;
           metalColor?: string; catValue?: string; supplierName?: string; subBrand?: string; collection?: string; gender?: string},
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
      if (args.subCategory) params.set("sub_category", args.subCategory);
      // v213.x — non-product group-row drill filters.
      if (args.metalColor)   params.set("metal_color", args.metalColor);
      if (args.catValue)     params.set("category", args.catValue);
      if (args.supplierName) params.set("supplier_name", args.supplierName);
      if (args.subBrand)     params.set("sub_brand", args.subBrand);
      if (args.collection)   params.set("collection", args.collection);
      if (args.gender)       params.set("gender", args.gender);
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

  // v213.x — tapping a ROW when grouped by a NON-product dimension (By Metal
  // Color / Category / Supplier / …) drills into the flat item list filtered
  // to that value, instead of mis-treating the group label as a product name
  // (which returned nothing). groupKey is the row label (e.g. "YELLOW").
  const handleGroupTap = (groupBy: string, groupKey: string, purity: string, articleType?: string) => {
    const map: Record<string, string> = {
      metal_color: 'metalColor', category: 'catValue', supplier_name: 'supplierName',
      sub_brand: 'subBrand', collection: 'collection', gender: 'gender', sub_category: 'subCategory',
    };
    const argKey = map[groupBy];
    if (!argKey) return;
    // Force flat item mode (groupBy: null) so the user sees the actual items.
    fetchStockDetail(purity, {articleType, groupBy: null, [argKey]: groupKey} as any);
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
  if (stockDrill) return (
    <StockDrillModal
      stockDrill={stockDrill}
      setStockDrill={setStockDrill}
      stockSearch={stockSearch}
      setStockSearch={setStockSearch}
      stockSort={stockSort}
      setStockSort={setStockSort}
      stockSortDir={stockSortDir}
      setStockSortDir={setStockSortDir}
      lastGroupByPref={lastGroupByPref}
      setLastGroupByPref={setLastGroupByPref}
      STOCK_GROUPBY_PREF_KEY={STOCK_GROUPBY_PREF_KEY}
      fetchStockDetail={fetchStockDetail}
      filterParams={filterParams}
      canExport={canExport}
      downloading={downloading}
      setDownloading={setDownloading}
      downloadElapsed={downloadElapsed}
      setDownloadToast={setDownloadToast}
      pushRecent={pushRecent}
    />
  );

  // Full-screen category drill view (Level 3 - Categories)
  if (categoryDrill) return (
    <CategoryDrillModal
      categoryDrill={categoryDrill}
      setCategoryDrill={setCategoryDrill}
      onClose={onClose}
      loadingCategories={loadingCategories}
      fetchStockDetail={fetchStockDetail}
    />
  );

  // Full-screen product drill view (Level 2 - Products)
  if (productDrill) return (
    <ProductDrillModal
      productDrill={productDrill}
      setProductDrill={setProductDrill}
      onClose={onClose}
      loadingProducts={loadingProducts}
      canExport={canExport}
      downloading={downloading}
      downloadElapsed={downloadElapsed}
      handleProductsDownload={handleProductsDownload}
      productGroupBy={productGroupBy}
      setProductGroupBy={setProductGroupBy}
      productSearch={productSearch}
      setProductSearch={setProductSearch}
      productSort={productSort}
      setProductSort={setProductSort}
      productSortDir={productSortDir}
      setProductSortDir={setProductSortDir}
      productTopMoversOnly={productTopMoversOnly}
      setProductTopMoversOnly={setProductTopMoversOnly}
      handleProductTap={handleProductTap}
      handleGroupTap={handleGroupTap}
    />
  );

  // Full-screen purity drill view for studded (Level 1 - Purity breakdown)
  if (purityDrill) return (
    <PurityDrillModal
      purityDrill={purityDrill}
      setPurityDrill={setPurityDrill}
      onClose={onClose}
      loadingPurity={loadingPurity}
      handlePurityTap={handlePurityTap}
    />
  );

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
              // Section divider (e.g. "Gold GP by Branch")
              if (item.type === 'section') {
                return <Text key={item.name + idx} style={{fontSize:12, fontWeight:'800', color:'#8B1A3A', marginTop:16, marginBottom:6}} testID={`section-${item.name}`} data-testid={`section-${item.name}`}>{item.name}</Text>;
              }
              // Render purity table for gold or studded
              if (item.type === 'purity_table') {
                return <PurityTable key={item.name} tableType={item.tableType} data={item.data} />;
              }
              if (item.type === 'karat_trend') {
                return <KaratTrend key={item.name} filterParams={filterParams} />;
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
                    {item.pct != null && <Text style={{fontSize:10,color:'#94A3B8',marginTop:1}}>{item.pct}%</Text>}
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

export { BreakdownModal };
