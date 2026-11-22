import React, { useCallback, useEffect, useMemo, useState, useRef } from 'react';
import { StvTypeRows, TargetNote, TargetEditModal, type EditTarget } from '../../components/StockTurnTypeRows';  // pt.348 — type / karat drill-down · pt.350 category target
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, TextInput, Platform, Modal, Linking, Animated, Dimensions, Share,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Svg, { Polyline, Line as SvgLine, Circle as SvgCircle, Text as SvgText } from 'react-native-svg';
import { api, authedUrl, openAuthedUrl } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { GapHeatmap } from '../../components/stock-turn/GapHeatmap';
import { ReorderActions, useReorderHolds } from '../../components/stock-turn/ReorderActions';
import { isoToDisplayDate, ddmmyyyyToISO } from '../../utils/dateFormat';
import { showAlert, confirmDialog } from '../../utils/dialog';
import { DownloadOnly } from '../../components/DownloadOnly';

// pt.202 — lightweight shimmer skeleton shown while Stock Turn data loads
// (the "This Year" fetch can take a few seconds) so the screen never looks blank.
const Shimmer = ({ w, h, style }: { w?: any; h?: number; style?: any }) => {
  const op = useRef(new Animated.Value(0.4)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(op, { toValue: 0.9, duration: 650, useNativeDriver: true }),
      Animated.timing(op, { toValue: 0.4, duration: 650, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, []);
  return <Animated.View style={[{ width: w ?? '100%', height: h ?? 12, backgroundColor: '#E2E8F0', borderRadius: 6, opacity: op }, style]} />;
};

const StockTurnSkeleton = () => (
  <View testID="st-skeleton" style={{ paddingTop: 6 }}>
    <View style={skel.card}>
      <View style={skel.rowBetween}><Shimmer w={150} h={15} /><Shimmer w={70} h={20} style={{ borderRadius: 999 }} /></View>
      <Shimmer w={'70%'} h={10} style={{ marginTop: 8 }} />
    </View>
    {[0, 1, 2].map((i) => (
      <View key={i} style={skel.card}>
        <View style={skel.rowBetween}><Shimmer w={120} h={14} /><Shimmer w={54} h={14} /></View>
        <Shimmer h={10} style={{ marginTop: 12 }} />
        <Shimmer w={'85%'} h={10} style={{ marginTop: 8 }} />
        <Shimmer w={'60%'} h={10} style={{ marginTop: 8 }} />
      </View>
    ))}
  </View>
);

const skel = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: '#EEF2F7' },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
});


// Roles allowed to configure turn goals + the diamond valuation rate.
const GOAL_ADMIN_ROLES = ['superadmin', 'coo', 'chairman', 'md', 'hr'];

type ProductRow = {
  product: string; purity: string; unit?: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; avg_stock_pcs: number;
  closing_stock_wt?: number; closing_stock_pcs?: number; closing_date?: string | null;
  proposal_stock_wt: number; proposal_stock_pcs: number;
  annualized_wt: number; annualized_pcs: number;
  stock_turn_wt: number | null; stock_turn_pcs: number | null;
  is_value_cat?: boolean; sold_cost?: number; avg_stock_cost?: number; value_turn?: number | null;
};
type PurityRow = {
  purity: string; unit?: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; avg_stock_pcs: number; proposal_stock_wt: number; proposal_stock_pcs: number;
  stock_turn_wt: number | null; stock_turn_pcs: number | null;
  product_count: number; products: ProductRow[];
  is_value_cat?: boolean; sold_cost?: number; avg_stock_cost?: number; value_turn?: number | null;
};
type CategoryRow = {
  category: string; unit?: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; avg_stock_pcs: number; proposal_stock_wt: number; proposal_stock_pcs: number;
  stock_turn_wt: number | null; stock_turn_pcs: number | null;
  product_count: number; purity_count: number; purities: PurityRow[];
  is_value_cat?: boolean; sold_cost?: number; avg_stock_cost?: number; value_turn?: number | null;
};
type BranchRow = {
  branch: string; sales_wt: number; sales_wt_stone?: number; sales_pcs: number;
  avg_stock_wt: number; avg_stock_wt_stone?: number;
  closing_stock_wt?: number; closing_stock_wt_stone?: number; closing_stock_pcs?: number; closing_date?: string | null;
  stock_turn_wt: number | null; stock_turn_wt_stone?: number | null; stock_turn_pcs: number | null;
  has_stone?: boolean; has_metal?: boolean;
  categories: CategoryRow[];
};

const pad = (n: number) => String(n).padStart(2, '0');
const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

const PRESETS: { key: string; label: string; range: () => [string, string] }[] = [
  // pt.480 — 'This Month' runs till YESTERDAY: today's closing stock is only uploaded after the day ends
  { key: 'this-month', label: 'This Month', range: () => { const n = new Date(); const first = new Date(n.getFullYear(), n.getMonth(), 1); const y = new Date(n); y.setDate(y.getDate() - 1); return [iso(first), iso(y < first ? first : y)]; } },
  { key: 'last-month', label: 'Last Month', range: () => { const n = new Date(); const s = new Date(n.getFullYear(), n.getMonth() - 1, 1); const e = new Date(n.getFullYear(), n.getMonth(), 0); return [iso(s), iso(e)]; } },
  { key: 'last-90', label: 'Last 90 Days', range: () => { const n = new Date(); const s = new Date(n); s.setDate(s.getDate() - 89); return [iso(s), iso(n)]; } },
  { key: 'ytd', label: 'This Year', range: () => { const n = new Date(); return [iso(new Date(n.getFullYear(), 0, 1)), iso(n)]; } },
];

// Turn colour is GOAL-relative: healthy at/above the category's turn goal,
// warning at half-goal, slow/dead below. Diamonds carry a lower goal than gold.
const turnColor = (t: number | null, goal = 4) => {
  if (t == null) return { bg: '#F1F5F9', fg: '#64748B' };
  if (t >= goal) return { bg: '#DCFCE7', fg: '#15803D' };
  if (t >= goal * 0.5) return { bg: '#FEF9C3', fg: '#A16207' };
  return { bg: '#FEE2E2', fg: '#B91C1C' };
};

const fmtWt = (n: number) => `${Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g`;
// Unit-aware weight formatter — Diamond Jewellery is in carats (ct), rest grams.
const fmtW = (n: number, u?: string) => `${Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })} ${u === 'ct' ? 'ct' : 'g'}`;
const CARAT_CATS = new Set(['DIAMOND JEWELLERY']);
const catUnit = (cat: string) => (CARAT_CATS.has((cat || '').toUpperCase()) ? 'ct' : 'g');
const fmtTurn = (t: number | null) => (t == null ? '—' : `${t.toFixed(2)}×`);
// pt.126.12 — AED (cost) formatter for studded value columns.
const fmtAED = (n?: number | null) => `AED ${Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

// Trend arrow comparing this period's turn vs the previous equal window.
const trendInfo = (cur: number | null, prev: number | null) => {
  if (cur == null || prev == null) return null;
  const d = cur - prev;
  if (Math.abs(d) < 0.05) return { icon: 'remove-outline' as const, color: '#94A3B8', text: 'flat' };
  return d > 0
    ? { icon: 'arrow-up' as const, color: '#15803D', text: `+${d.toFixed(2)}×` }
    : { icon: 'arrow-down' as const, color: '#B91C1C', text: `${d.toFixed(2)}×` };
};

type Flag = 'dead' | 'slow' | 'overstock';
const SLOW_OPTS = [1, 2, 3];
const OVER_OPTS = [0, 10, 25, 50];
const PUR_ORDER: Record<string, number> = { '24K': 0, '22K': 1, '18K': 2, '14K': 3 };
const purRank = (p: string) => (p in PUR_ORDER ? PUR_ORDER[p] : 90);
// Gold Coins & Bars is intentionally IN Stock Turn (bullion velocity) — flag it
// so directors see at a glance it's counted alongside jewellery.
const BULLION_CAT = 'GOLD COINS & BARS';
// Bullion (coins & bars) turns faster than jewellery, so it gets a higher bar.
const BULLION_FAST = 6, BULLION_OK = 3;
const bullionNote = (c: CategoryRow, unit: 'wt' | 'pcs'): { text: string; color: string } | null => {
  const turn = unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs;
  if (turn == null) return null;
  const avg = unit === 'wt' ? c.avg_stock_wt : c.avg_stock_pcs;
  const prop = unit === 'wt' ? c.proposal_stock_wt : c.proposal_stock_pcs;
  let verdict: string, color: string;
  if (turn >= BULLION_FAST) { verdict = 'moving fast'; color = '#15803D'; }
  else if (turn >= BULLION_OK) { verdict = 'turning steadily'; color = '#A16207'; }
  else { verdict = 'moving slowly'; color = '#B91C1C'; }
  let stock = '';
  if (prop > 0) {
    if (avg > prop * 1.1) stock = ' · overstocked, ease orders';
    else if (avg < prop * 0.9) stock = ' · understocked, top up';
    else stock = ' · stock level healthy';
  }
  return { text: `Coins ${verdict} — ${turn.toFixed(2)}× turn${stock}`, color };
};
const FLAG_META: Record<Flag, { label: string; bg: string; fg: string }> = {
  dead: { label: 'DEAD', bg: '#FEE2E2', fg: '#B91C1C' },
  slow: { label: 'SLOW', bg: '#FEF9C3', fg: '#A16207' },
  overstock: { label: 'OVERSTOCK', bg: '#E0E7FF', fg: '#4338CA' },
};

// Flag a product for the active unit: DEAD = has stock but no sales;
// SLOW = turn below HALF the category's turn goal; OVERSTOCK = holding more
// than proposal by more than `overMargin` (%).
function productFlags(p: ProductRow, unit: 'wt' | 'pcs', goal: number, overMargin: number): Flag[] {
  const avg = unit === 'wt' ? p.avg_stock_wt : p.avg_stock_pcs;
  const sold = unit === 'wt' ? p.sales_wt : p.sales_pcs;
  const turn = unit === 'wt' ? p.stock_turn_wt : p.stock_turn_pcs;
  const prop = unit === 'wt' ? p.proposal_stock_wt : p.proposal_stock_pcs;
  const flags: Flag[] = [];
  if (avg > 0) {
    if (sold <= 0) flags.push('dead');
    else if (turn != null && turn < goal * 0.5) flags.push('slow');
  }
  if (prop > 0 && avg > prop * (1 + overMargin / 100)) flags.push('overstock');
  return flags;
}

// pt.241 — roll-up totals strip shown on the CATEGORY and PURITY rows so
// leadership see Sold / Avg Stock / Proposal / GAP% at a glance WITHOUT having
// to open the product table. Unit-aware (g / ct / pcs); GAP% mirrors the
// per-product formula: ▼ = avg below proposal (short), ▲ = above (over).
function RollupStrip({ row, cunit, unit, testID }: { row: any; cunit?: string; unit: 'wt' | 'pcs'; testID?: string }) {
  const soldNum = unit === 'wt' ? (row.sales_wt || 0) : (row.sales_pcs || 0);
  const avgNum = unit === 'wt' ? (row.avg_stock_wt || 0) : (row.avg_stock_pcs || 0);
  const propNum = unit === 'wt' ? (row.proposal_stock_wt || 0) : (row.proposal_stock_pcs || 0);
  const fmtV = (n: number) => (unit === 'wt' ? fmtW(n, cunit) : `${Number(n || 0).toLocaleString()} pcs`);
  const closeNum = unit === 'wt' ? (row.closing_stock_wt || 0) : (row.closing_stock_pcs || 0);   // pt.480
  const closeDt = row.closing_date ? ` ${String(row.closing_date).slice(8, 10)}/${String(row.closing_date).slice(5, 7)}` : '';
  const gapPct = propNum > 0 ? ((propNum - avgNum) / propNum) * 100 : null;
  const gapColor = gapPct === null ? '#94A3B8' : (gapPct <= -5 ? '#B42318' : (gapPct >= 5 ? '#C2620E' : '#64748B'));
  const gapTxt = gapPct === null ? '—' : `${gapPct >= 0 ? '▼' : '▲'} ${Math.abs(Math.round(gapPct))}%`;
  return (
    <View style={styles.rollupStrip} testID={testID}>
      <View style={styles.rollupItem}><Text style={styles.rollupLbl}>SOLD</Text><Text style={styles.rollupVal}>{fmtV(soldNum)}</Text></View>
      <View style={styles.rollupItem} testID={testID ? `${testID}-closing` : undefined}><Text style={styles.rollupLbl}>CLOSING{closeDt}</Text><Text style={styles.rollupVal}>{row.closing_date ? fmtV(closeNum) : '—'}</Text></View>
      <View style={styles.rollupItem}><Text style={styles.rollupLbl}>AVG STK</Text><Text style={styles.rollupVal}>{fmtV(avgNum)}</Text></View>
      <View style={styles.rollupItem}><Text style={styles.rollupLbl}>PROPOSAL</Text><Text style={styles.rollupVal}>{propNum > 0 ? fmtV(propNum) : '—'}</Text></View>
      <View style={styles.rollupItem}><Text style={styles.rollupLbl}>GAP %</Text><Text style={[styles.rollupVal, { color: gapColor, fontWeight: '700' }]}>{gapTxt}</Text></View>
    </View>
  );
}


// pt.268 — tap-to-sort on the GAP % header. 'over' = most overstocked first
// (avg furthest ABOVE proposal → most negative gap), 'short' = most short first.
// Rows without a proposal keep their place at the bottom. Returns [product, originalIndex].
function sortByGap(products: any[], unit: 'wt' | 'pcs', mode: 'none' | 'over' | 'short'): [any, number][] {
  const rows: [any, number][] = (products || []).map((p, i) => [p, i]);
  if (mode === 'none') return rows;
  const gap = (p: any) => {
    const prop = unit === 'wt' ? p.proposal_stock_wt : p.proposal_stock_pcs;
    const avg = unit === 'wt' ? p.avg_stock_wt : p.avg_stock_pcs;
    return prop > 0 ? ((prop - avg) / prop) * 100 : null;
  };
  const withGap = rows.filter(([p]) => gap(p) !== null);
  const noGap = rows.filter(([p]) => gap(p) === null);
  withGap.sort(([a], [b]) => (mode === 'over' ? (gap(a) as number) - (gap(b) as number) : (gap(b) as number) - (gap(a) as number)));
  return withGap.concat(noGap);
}


// pt.186 — mobile Proposal-vs-Actual mini trend line (mirror of the web
// sparkline): daily actual stock (line) + dashed PROPOSAL + faint LAST-MONTH
// average. Green when latest actual sits at/above proposal, red below.
function StvSpark({ series, prop, prevAvg }: { series: any[]; prop: number; prevAvg: number }) {
  if (!series || series.length < 2) return null;
  const W = 92, H = 22, PAD = 2;
  const vals = series.map((p: any) => p.v);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (prop > 0) { lo = Math.min(lo, prop); hi = Math.max(hi, prop); }
  if (prevAvg > 0) { lo = Math.min(lo, prevAvg); hi = Math.max(hi, prevAvg); }
  if (hi === lo) hi = lo + 1;
  const x = (i: number) => PAD + (i * (W - 2 * PAD)) / (series.length - 1);
  const y = (v: number) => H - PAD - ((v - lo) / (hi - lo)) * (H - 2 * PAD);
  const pts = series.map((p: any, i: number) => `${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ');
  const last = vals[vals.length - 1];
  const col = prop > 0 ? (last >= prop ? '#15803D' : '#B91C1C') : '#64748B';
  return (
    <Svg width={W} height={H} style={{ marginTop: 3 }}>
      {prevAvg > 0 ? <SvgLine x1={PAD} y1={y(prevAvg)} x2={W - PAD} y2={y(prevAvg)} stroke="#93C5FD" strokeWidth={1} strokeDasharray="1,2" /> : null}
      {prop > 0 ? <SvgLine x1={PAD} y1={y(prop)} x2={W - PAD} y2={y(prop)} stroke="#94A3B8" strokeWidth={1} strokeDasharray="3,2" /> : null}
      <Polyline points={pts} fill="none" stroke={col} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
      <SvgCircle cx={x(series.length - 1)} cy={y(last)} r={1.8} fill={col} />
    </Svg>
  );
}

// pt.222 — tap a mini trend to open this larger day-by-day stock chart: actual
// daily stock line + dots, dashed PROPOSAL and faint LAST-MONTH reference lines,
// dated x-axis and value labels. Green when latest sits at/above proposal, red below.
function BigTrendChart({ series, prop, prevAvg, isVal, unit, category, branch }: { series: any[]; prop: number; prevAvg: number; isVal: boolean; unit: string; category?: string; branch?: string }) {
  const svgRef = useRef<any>(null);
  if (!series || series.length < 2) return null;
  const W = Math.min(Dimensions.get('window').width - 76, 440), H = 210;
  const padL = 8, padR = 12, padT = 16, padB = 26;
  const vals = series.map((p: any) => p.v);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (prop > 0) { lo = Math.min(lo, prop); hi = Math.max(hi, prop); }
  if (prevAvg > 0) { lo = Math.min(lo, prevAvg); hi = Math.max(hi, prevAvg); }
  if (hi === lo) hi = lo + 1;
  const room = (hi - lo) * 0.12; lo -= room; hi += room;
  const n = series.length;
  const x = (i: number) => padL + (i * (W - padL - padR)) / (n - 1);
  const y = (v: number) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
  const pts = series.map((p: any, i: number) => `${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ');
  const last = vals[n - 1];
  const col = prop > 0 ? (last >= prop ? '#15803D' : '#B91C1C') : '#4338CA';
  const fmt = (v: number) => isVal
    ? 'AED ' + Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 })
    : Number(v).toLocaleString(undefined, { maximumFractionDigits: v < 10 ? 2 : 0 }) + ' ' + (unit || 'g');
  const shortDate = (d: string) => (d && d.length >= 10) ? d.slice(8, 10) + '/' + d.slice(5, 7) : (d || '');
  const step = Math.max(1, Math.ceil(n / 6));

  // pt.223 — export/share the chart as a PNG. Web: rasterise the rendered <svg>
  // to a canvas and trigger a download. Native: react-native-svg toDataURL → Share.
  const doExport = () => {
    const clean = (s?: string) => (s || '').replace(/[^A-Za-z0-9]+/g, '_');
    const fname = `stock_${clean(branch)}_${clean(category)}.png`;
    const deliver = (dataUrl: string) => {
      if (Platform.OS === 'web') {
        try { const a = document.createElement('a'); a.href = dataUrl; a.download = fname; document.body.appendChild(a); a.click(); a.remove(); } catch (e) {}
      } else {
        try { Share.share({ url: dataUrl, message: `${category || ''} · ${branch || ''} daily stock` }); } catch (e) {}
      }
    };
    const node: any = svgRef.current;
    if (Platform.OS !== 'web' && node && typeof node.toDataURL === 'function') {
      node.toDataURL((b64: string) => deliver('data:image/png;base64,' + b64));
      return;
    }
    if (Platform.OS === 'web') {
      try {
        const el: any = document.querySelector('[data-testid="st-bigchart-canvas"] svg');
        if (!el) return;
        const xml = new XMLSerializer().serializeToString(el);
        const svg64 = 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(xml)));
        const img = new (window as any).Image();
        img.onload = () => {
          const scale = 2;
          const canvas = document.createElement('canvas');
          canvas.width = W * scale; canvas.height = H * scale;
          const ctx: any = canvas.getContext('2d');
          ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          deliver(canvas.toDataURL('image/png'));
        };
        img.src = svg64;
      } catch (e) {}
    }
  };

  return (
    <View>
      <View testID="st-bigchart-canvas">
        <Svg ref={svgRef} width={W} height={H}>
          <SvgLine x1={padL} y1={y(hi)} x2={W - padR} y2={y(hi)} stroke="#EEF2F7" strokeWidth={1} />
          <SvgLine x1={padL} y1={y(lo)} x2={W - padR} y2={y(lo)} stroke="#EEF2F7" strokeWidth={1} />
          {prevAvg > 0 ? (
            <>
              <SvgLine x1={padL} y1={y(prevAvg)} x2={W - padR} y2={y(prevAvg)} stroke="#93C5FD" strokeWidth={1.2} strokeDasharray="2,3" />
              <SvgText x={W - padR} y={y(prevAvg) - 3} fontSize={9} fill="#2563EB" textAnchor="end">last mo {fmt(prevAvg)}</SvgText>
            </>
          ) : null}
          {prop > 0 ? (
            <>
              <SvgLine x1={padL} y1={y(prop)} x2={W - padR} y2={y(prop)} stroke="#94A3B8" strokeWidth={1.2} strokeDasharray="4,3" />
              <SvgText x={padL} y={y(prop) - 3} fontSize={9} fill="#475569">proposal {fmt(prop)}</SvgText>
            </>
          ) : null}
          <Polyline points={pts} fill="none" stroke={col} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {series.map((p: any, i: number) => (
            <SvgCircle key={'c' + i} cx={x(i)} cy={y(p.v)} r={i === n - 1 ? 3 : 1.8} fill={col} />
          ))}
          {series.map((p: any, i: number) => ((i % step === 0 || i === n - 1) ? (
            <SvgText key={'d' + i} x={x(i)} y={H - 8} fontSize={9} fill="#64748B" textAnchor="middle">{shortDate(p.date)}</SvgText>
          ) : null))}
          <SvgText x={x(n - 1)} y={y(last) - 6} fontSize={10} fontWeight="700" fill={col} textAnchor="end">{fmt(last)}</SvgText>
        </Svg>
      </View>
      <TouchableOpacity onPress={doExport} testID="st-bigchart-export" style={styles.bigChartExportBtn} activeOpacity={0.7}>
        <Ionicons name="share-outline" size={14} color="#4338CA" />
        <Text style={styles.bigChartExportTxt}>{Platform.OS === 'web' ? 'Download image' : 'Share image'}</Text>
      </TouchableOpacity>
    </View>
  );
}

// pt.126 — Value/Weight Stock Turn from daily current-stock uploads (read-only on mobile).
// Studded (Diamond/Precious/Uncut/Platinum): Cost of Sale ÷ Avg Stock Value.
// Gold (GJW/GCGB): Sale Gross Wt ÷ Avg Stock Gross Wt. Avg = Σ daily uploads ÷ calendar days.
function StockValueTurn({ eid, fromISO, toISO, branchFilter }: { eid: string; fromISO: string; toISO: string; branchFilter?: string }) {
  const [loading, setLoading] = useState(true);
  const [vd, setVd] = useState<any>(null);
  const [ann, setAnn] = useState(false);  // pt.130 — annualise the turn to a full-year projection
  const [bigChart, setBigChart] = useState<any>(null);   // pt.222 — tap-to-expand day-by-day stock chart
  const [openTypes, setOpenTypes] = useState<Record<string, boolean>>({});   // pt.348 — category → product-type rows
  const [reloadN, setReloadN] = useState(0);   // pt.349 — bump after a target edit
  const [refreshing, setRefreshing] = useState(false);
  const [catEdit, setCatEdit] = useState<EditTarget | null>(null);   // pt.350 — store × category target from the app

  useEffect(() => {
    let alive = true;
    (async () => {
      if (!eid) return;  // pt.186 — wait for auth store to hydrate; avoids a 422 empty-state flash on direct nav
      if (!reloadN) setLoading(true); else setRefreshing(true);
      try {
        const res = await api.get('/sales-dashboard/stock-turn/value-report', {
          params: { employee_id: eid, from_date: fromISO, to_date: toISO },
        });
        if (alive) setVd(res.data);
      } catch (e) {
        if (alive) setVd({ branches: [] });
      } finally {
        if (alive) { setLoading(false); setRefreshing(false); }
      }
    })();
    return () => { alive = false; };
  }, [eid, fromISO, toISO, reloadN]);

  const fmtVal = (n: number) => 'AED ' + Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 0 });
  const fmtWt = (n: number) => Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 }) + ' g';
  const HEALTH: Record<string, { bg: string; fg: string }> = {
    green: { bg: '#DCFCE7', fg: '#15803D' },
    amber: { bg: '#FEF9C3', fg: '#A16207' },
    red: { bg: '#FEE2E2', fg: '#B91C1C' },
  };
  const openExport = (fmt: 'xlsx' | 'pdf') => {
    const base = (api.defaults.baseURL || '').replace(/\/$/, '');
    const q = `employee_id=${encodeURIComponent(eid)}&from_date=${fromISO}&to_date=${toISO}&format=${fmt}`
      + (branchFilter && branchFilter !== 'all' ? `&branch=${encodeURIComponent(branchFilter)}` : '');   // pt.349
    openAuthedUrl(`${base}/sales-dashboard/stock-turn/value-report/export?${q}`).catch(() => {});
  };

  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>;
  const allBranches = (vd && vd.branches) || [];
  const branches = (branchFilter && branchFilter !== 'all') ? allBranches.filter((b: any) => b.branch === branchFilter) : allBranches;   // pt.349 — store chip filters the Value view too
  const canEdit = !!(vd && vd.can_edit_targets);   // pt.349 — SuperAdmin & co. edit type / karat targets from the app
  const ht = (vd && vd.health_thresholds) || null;
  const annF = (ann && vd?.calendar_days) ? 365 / vd.calendar_days : 1;
  const annSfx = ann ? '×/yr' : '×';

  return (
    <View testID="st-value-view">
      <View style={styles.valBanner}>
        <Ionicons name="cash-outline" size={16} color="#4338CA" />
        <Text style={styles.valBannerTxt}>
          New model: Studded = Cost of Sale ÷ Avg Stock Value. Gold = Sale Gross Wt ÷ Avg Stock Gross Wt.
          Avg Stock = sum of your uploaded daily snapshots ÷ the number of days you uploaded per category ({vd?.from_display} → {vd?.to_display}). Diamond, Precious &amp; Uncut also show a second weight turn (Diamond in carats; Precious &amp; Uncut in grams).
        </Text>
      </View>
      {branches.length > 0 && (
        <View style={styles.stvExportBar}>
          <Text style={styles.stvLegend}>🟢 Healthy · 🟡 Watch · 🔴 Slow{ht ? `  (val ≥${ht.value.green}× · wt ≥${ht.weight.green}×)` : ''}</Text>
          <TouchableOpacity style={[styles.stvExportBtn, ann && { backgroundColor: '#4338CA', borderColor: '#4338CA' }]} onPress={() => setAnn((v) => !v)} testID="st-value-annualise-toggle">
            <Ionicons name="calendar-outline" size={13} color={ann ? '#fff' : '#4338CA'} />
            <Text style={[styles.stvExportTxt, { color: ann ? '#fff' : '#4338CA' }]}>/yr</Text>
          </TouchableOpacity>
          <DownloadOnly><TouchableOpacity style={styles.stvExportBtn} onPress={() => openExport('xlsx')} testID="st-value-export-xlsx">
            <Ionicons name="document-outline" size={13} color="#15803D" />
            <Text style={[styles.stvExportTxt, { color: '#15803D' }]}>Excel</Text>
          </TouchableOpacity></DownloadOnly>
          <DownloadOnly><TouchableOpacity style={styles.stvExportBtn} onPress={() => openExport('pdf')} testID="st-value-export-pdf">
            <Ionicons name="document-text-outline" size={13} color="#B91C1C" />
            <Text style={[styles.stvExportTxt, { color: '#B91C1C' }]}>PDF</Text>
          </TouchableOpacity></DownloadOnly>
        </View>
      )}
      {refreshing ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 6 }} testID="st-value-refreshing">
          <ActivityIndicator size="small" color="#7C3AED" />
          <Text style={{ fontSize: 12, color: '#7C3AED', fontWeight: '700' }}>Target saved — refreshing the turn figures…</Text>
        </View>
      ) : null}
      {branches.length === 0 ? (
        <View style={styles.center}><Text style={styles.empty} testID="st-value-empty">No daily stock uploaded for this period yet. Upload the Daily Current Stock file (branch &amp; date) from the admin portal.</Text></View>
      ) : (<>
      {(vd?.dead_stock_count || 0) > 0 && (
        <View style={styles.stvDeadBanner} testID="st-value-dead-summary">
          <Ionicons name="warning-outline" size={15} color="#991B1B" />
          <Text style={styles.stvDeadBannerTxt}>
            Dead stock — {vd.dead_stock_count} categor{vd.dead_stock_count === 1 ? 'y' : 'ies'} holding stock with zero sales this period: {(vd.dead_stock_items || []).map((it: any) => `${it.branch} · ${it.category}`).join(', ')}
          </Text>
        </View>
      )}
      {branches.map((b: any) => (
        <View key={b.branch} style={styles.branchCard} testID={`st-value-card-${b.branch}`}>
          <View style={styles.branchHead}><Text style={styles.branchName}>{b.branch}</Text></View>
          <View style={styles.prodHeadRow}>
            <Text style={[styles.prodH, { flex: 2 }]}>CATEGORY</Text>
            <Text style={[styles.prodH, styles.rt, { flex: 1.3 }]}>SALE</Text>
            <Text style={[styles.prodH, styles.rt, { flex: 1.3 }]}>AVG STK</Text>
            <Text style={[styles.prodH, styles.rt]}>TURN</Text>
          </View>
          {(b.categories || []).map((c: any) => {
            const isVal = c.basis === 'value';
            const hc = c.turn == null ? null : HEALTH[c.health];
            const whc = c.weight_turn == null ? null : HEALTH[c.weight_health];
            // pt.185 — mirror the web Value Turn: show the Proposed level + OVERSTOCK flag.
            const propVal = isVal ? c.proposal_val : c.proposal_wt;
            const propUnit = isVal ? '' : (c.proposal_wt_unit === 'ct' ? ' ct' : ' g');
            const propStr = (propVal && propVal > 0)
              ? (isVal ? fmtVal(propVal) : `${Number(propVal).toLocaleString(undefined, { maximumFractionDigits: 1 })}${propUnit}`)
              : null;
            const tKey = `${b.branch}-${c.code}`;
            const nTypes = (c.types || []).length;
            const typesOpen = !!openTypes[tKey];
            return (
              <View key={c.code}>
              <View style={styles.prodRow} testID={`st-value-row-${b.branch}-${c.code}`}>
                <View style={{ flex: 2 }}>
                  <TouchableOpacity
                    style={{ flexDirection: 'row', alignItems: 'center' }}
                    onPress={() => nTypes && setOpenTypes((o) => ({ ...o, [tKey]: !o[tKey] }))}
                    disabled={!nTypes}
                    testID={`st-value-expand-${b.branch}-${c.code}`}
                    hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }}
                  >
                    {nTypes ? <Ionicons name={typesOpen ? 'chevron-down' : 'chevron-forward'} size={13} color="#7C3AED" style={{ marginRight: 3 }} /> : null}
                    <Text style={styles.prodTxt} numberOfLines={1}>{c.category}</Text>
                    {canEdit ? (
                      <TouchableOpacity onPress={() => setCatEdit({ branch: b.branch, code: c.code, category: c.category, type: '', typeLabel: '', current: c.target ?? null })} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID={`st-value-cat-edit-${b.branch}-${c.code}`} style={{ marginLeft: 6 }}>
                        <Ionicons name="pencil" size={12} color="#7C3AED" />
                      </TouchableOpacity>
                    ) : null}
                  </TouchableOpacity>
                  <TargetNote row={c} annF={annF} annSfx={annSfx} testID={`st-value-target-${b.branch}-${c.code}`} />
                  <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap' }}>
                    <Text style={styles.valBasis}>{isVal ? 'VALUE' : 'WEIGHT'}{!c.has_stock ? ' · no stock' : ''}</Text>
                    {c.dead_stock ? (
                      <View style={styles.stvDeadBadge} testID={`st-value-dead-${b.branch}-${c.code}`}>
                        <Text style={styles.stvDeadBadgeTxt}>DEAD STOCK</Text>
                      </View>
                    ) : null}
                    {c.overstock ? (
                      <View style={styles.stvOverBadge} testID={`st-value-overstock-${b.branch}-${c.code}`}>
                        <Text style={styles.stvOverBadgeTxt}>OVERSTOCK</Text>
                      </View>
                    ) : null}
                  </View>
                  {(c.series && c.series.length >= 2) ? (
                    <TouchableOpacity
                      testID={`st-value-spark-${b.branch}-${c.code}`}
                      activeOpacity={0.6}
                      onPress={() => setBigChart({ branch: b.branch, category: c.category, series: c.series, prop: isVal ? (c.proposal_val || 0) : (c.proposal_wt || 0), prevAvg: c.prev_avg || 0, isVal, unit: c.unit || (isVal ? 'AED' : 'g') })}
                      style={{ flexDirection: 'row', alignItems: 'center' }}
                    >
                      <StvSpark series={c.series} prop={isVal ? (c.proposal_val || 0) : (c.proposal_wt || 0)} prevAvg={c.prev_avg || 0} />
                      <Ionicons name="expand-outline" size={11} color="#94A3B8" style={{ marginLeft: 3 }} />
                    </TouchableOpacity>
                  ) : null}
                </View>
                <Text style={[styles.prodTxt, styles.rt, { flex: 1.3 }]}>{isVal ? fmtVal(c.sale_metric) : fmtWt(c.sale_metric)}</Text>
                <View style={{ flex: 1.3, alignItems: 'flex-end' }}>
                  <Text style={styles.stvAvgVal} numberOfLines={1}>{isVal ? fmtVal(c.avg_stock) : fmtWt(c.avg_stock)}</Text>
                  {propStr ? (
                    <Text style={styles.stvPropTxt} numberOfLines={1} testID={`st-value-prop-${b.branch}-${c.code}`}>Prop {propStr}</Text>
                  ) : null}
                </View>
                <View style={{ flex: 1.2, alignItems: 'flex-end' }}>
                  {c.turn == null ? (
                    <Text style={[styles.prodTurn, { color: '#9CA3AF' }]} testID={`st-value-turn-${b.branch}-${c.code}`}>—</Text>
                  ) : (
                    <Text
                      style={[styles.stvTurnPill, hc ? { backgroundColor: hc.bg, color: hc.fg } : { backgroundColor: '#F1F5F9', color: '#4338CA' }]}
                      testID={`st-value-turn-${b.branch}-${c.code}`}
                    >
                      {Number(c.turn * annF).toFixed(2)}{annSfx}
                    </Text>
                  )}
                  {c.has_weight_turn ? (
                    c.weight_turn == null ? (
                      <Text style={styles.stvWtTurnDash} testID={`st-value-wtturn-${b.branch}-${c.code}`}>— {c.weight_unit}</Text>
                    ) : (
                      <Text
                        style={[styles.stvWtTurnPill, whc ? { backgroundColor: whc.bg, color: whc.fg } : { backgroundColor: '#EEF2FF', color: '#4338CA' }]}
                        testID={`st-value-wtturn-${b.branch}-${c.code}`}
                      >
                        {Number(c.weight_turn * annF).toFixed(2)}{annSfx} {c.weight_unit}
                      </Text>
                    )
                  ) : null}
                </View>
              </View>
              {typesOpen ? <StvTypeRows branch={b.branch} cat={c} annF={annF} annSfx={annSfx} fmt={isVal ? fmtVal : fmtWt} canEdit={canEdit} eid={eid} onSaved={() => setReloadN((n) => n + 1)} /> : null}
              </View>
            );
          })}
        </View>
      ))}
      {canEdit ? <TargetEditModal edit={catEdit} eid={eid} onClose={() => setCatEdit(null)} onSaved={() => setReloadN((n) => n + 1)} /> : null}
      </>)}
      <View style={{ height: 40 }} />

      {/* pt.222 — tap-to-expand day-by-day stock chart */}
      <Modal visible={!!bigChart} transparent animationType="fade" onRequestClose={() => setBigChart(null)}>
        <View style={styles.bigChartOverlay}>
          <View style={styles.bigChartSheet} testID="st-bigchart-modal">
            <View style={styles.bigChartHead}>
              <View style={{ flex: 1 }}>
                <Text style={styles.bigChartTitle} numberOfLines={1}>{bigChart?.category}</Text>
                <Text style={styles.bigChartSub}>{bigChart?.branch} · daily {bigChart?.isVal ? 'stock value' : 'stock weight'}</Text>
              </View>
              <TouchableOpacity onPress={() => setBigChart(null)} testID="st-bigchart-close" hitSlop={{ top: 10, bottom: 10, left: 10, right: 10 }}>
                <Ionicons name="close" size={24} color="#64748B" />
              </TouchableOpacity>
            </View>
            {bigChart ? (
              <BigTrendChart series={bigChart.series} prop={bigChart.prop} prevAvg={bigChart.prevAvg} isVal={bigChart.isVal} unit={bigChart.unit} category={bigChart.category} branch={bigChart.branch} />
            ) : null}
            <View style={styles.bigChartLegend}>
              <View style={styles.bigChartLegRow}><View style={[styles.bigChartSwatch, { backgroundColor: '#15803D' }]} /><Text style={styles.bigChartLegTxt}>Actual daily stock (green at/above proposal, red below)</Text></View>
              <View style={styles.bigChartLegRow}><View style={[styles.bigChartSwatch, { backgroundColor: '#94A3B8' }]} /><Text style={styles.bigChartLegTxt}>Proposal (target stock level)</Text></View>
              <View style={styles.bigChartLegRow}><View style={[styles.bigChartSwatch, { backgroundColor: '#93C5FD' }]} /><Text style={styles.bigChartLegTxt}>Last month's average</Text></View>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

// pt.149 — Month-vs-Month: each category's annualised rotation this month vs last.
function MonthTrendView({ eid, branchFilter }: { eid: string; branchFilter: string }) {
  const [loading, setLoading] = useState(true);
  const [td, setTd] = useState<any>(null);
  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      try {
        const res = await api.get('/sales-dashboard/stock-turn/month-compare', {
          params: { employee_id: eid, ...(branchFilter && branchFilter !== 'all' ? { branch: branchFilter } : {}) },
        });
        if (alive) setTd(res.data);
      } catch (e) {
        if (alive) setTd({ categories: [] });
      } finally { if (alive) setLoading(false); }
    })();
    return () => { alive = false; };
  }, [eid, branchFilter]);
  if (loading) return <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>;
  const cats = (td && td.categories) || [];
  const fmtT = (v: any) => (v === null || v === undefined) ? '—' : Number(v).toFixed(2) + '×';
  return (
    <View testID="st-trend-view">
      <View style={styles.trendBanner}>
        <Ionicons name="trending-up-outline" size={18} color="#7E22CE" />
        <Text style={styles.trendBannerTxt}>Rotation this month ({mLabel(td?.this_month)}, till date) vs last month ({mLabel(td?.last_month)}). Bigger swings first.</Text>
      </View>
      {cats.length === 0 ? (
        <View style={styles.center}><Text style={styles.empty} testID="st-trend-empty">No category data to compare yet. Upload daily current stock so rotation can be computed.</Text></View>
      ) : (
        <View style={styles.trendCard}>
          <View style={styles.trendHeadRow}>
            <Text style={[styles.trendHcell, { flex: 2 }]}>Category</Text>
            <Text style={[styles.trendHcell, { flex: 1, textAlign: 'right' }]}>Last</Text>
            <Text style={[styles.trendHcell, { flex: 1, textAlign: 'right' }]}>This</Text>
            <Text style={[styles.trendHcell, { flex: 1.1, textAlign: 'right' }]}>Trend</Text>
          </View>
          {cats.map((c: any) => {
            const meta = c.trend === 'up' ? { ic: 'arrow-up', col: '#15803D', bg: '#DCFCE7' } : c.trend === 'down' ? { ic: 'arrow-down', col: '#B91C1C', bg: '#FEE2E2' } : { ic: 'remove', col: '#64748B', bg: '#F1F5F9' };
            return (
              <View key={c.category} style={styles.trendRow} testID={`st-trend-row-${c.category}`}>
                <View style={{ flex: 2 }}>
                  <Text style={styles.trendCat} numberOfLines={1}>{c.category}</Text>
                  <Text style={styles.trendUnit}>{c.is_value_cat ? 'value turn' : (c.unit === 'ct' ? 'carat turn' : 'weight turn')}</Text>
                </View>
                <Text style={[styles.trendVal, { flex: 1 }]}>{fmtT(c.last_turn)}</Text>
                <Text style={[styles.trendVal, { flex: 1, fontWeight: '800', color: Colors.textPrimary }]}>{fmtT(c.this_turn)}</Text>
                <View style={{ flex: 1.1, alignItems: 'flex-end' }}>
                  <View style={[styles.trendPill, { backgroundColor: meta.bg }]}>
                    <Ionicons name={meta.ic as any} size={11} color={meta.col} />
                    <Text style={[styles.trendPillTxt, { color: meta.col }]}>{c.delta === null ? '—' : (c.delta > 0 ? '+' : '') + Number(c.delta).toFixed(2)}</Text>
                  </View>
                </View>
              </View>
            );
          })}
        </View>
      )}
      <View style={{ height: 40 }} />
    </View>
  );
}
function mLabel(m?: string) { if (!m) return ''; const p = m.split('-'); const n = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']; return (n[parseInt(p[1], 10) - 1] || '') + ' ' + p[0]; }



export default function StockTurnPage() {
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id;

  const [fromISO, setFromISO] = useState(PRESETS[1].range()[0]);
  const [toISO, setToISO] = useState(PRESETS[1].range()[1]);
  const [fromText, setFromText] = useState(isoToDisplayDate(PRESETS[1].range()[0]));
  const [toText, setToText] = useState(isoToDisplayDate(PRESETS[1].range()[1]));
  const [activePreset, setActivePreset] = useState('last-month');
  const [inceptionISO, setInceptionISO] = useState('');
  const [unit, setUnit] = useState<'wt' | 'pcs'>('wt');
  const [zeroWtOpen, setZeroWtOpen] = useState(false);   // pt.480
  const [branchFilter, setBranchFilter] = useState<string>('all');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [alertsMode, setAlertsMode] = useState(false);
  const [compareMode, setCompareMode] = useState(false);
  const [valueMode, setValueMode] = useState(false);  // pt.126 — daily-stock value/weight turn
  const [trendMode, setTrendMode] = useState(false);   // pt.149 — month-vs-month rotation trends
  const [compareCategory, setCompareCategory] = useState<string>('');
  const [overMargin, setOverMargin] = useState(0);
  const [expandedPurity, setExpandedPurity] = useState<Record<string, boolean>>({});
  const [gapSort, setGapSort] = useState<'none' | 'over' | 'short'>('none');  // pt.268 — tap GAP % header: overstocked first → short first → default
  const [slowHint, setSlowHint] = useState(false);   // pt.269 — "first open after an update can take a minute"
  const [heatMode, setHeatMode] = useState(false);   // pt.271 — Branch × Category overstock heatmap
  const reorder = useReorderHolds();                  // pt.279 — Raise PR / Hold reorders shortcuts (procurement)
  const scrollRef = useRef<ScrollView>(null);
  const pendingScroll = useRef<string | null>(null);  // branch card to scroll to after a heatmap drill-down
  const [prevTurn, setPrevTurn] = useState<Record<string, { wt: number | null; pcs: number | null }>>({});
  const [oldJewellery, setOldJewellery] = useState<any[]>([]);   // pt.194 — old/exchanged pieces pulled out of Stock Turn
  const [oldStockDays, setOldStockDays] = useState(90);          // pt.196 — stale threshold
  const [purityAudit, setPurityAudit] = useState<any[]>([]);     // pt.196 — data-quality karat mismatches
  const [erpInvoiceUrl, setErpInvoiceUrl] = useState('');        // pt.197 — ERP invoice deep-link template
  const [expandedPa, setExpandedPa] = useState<Record<number, boolean>>({});  // pt.197 — purity row invoice drill-down
  const [nudging, setNudging] = useState<string>('');            // pt.197 — branch currently sending an old-stock nudge
  const [scrapLatest, setScrapLatest] = useState<any[]>([]);     // pt.200 — Scrap & Dust (regular old gold / melting) per store
  const [scrapWa, setScrapWa] = useState<any[]>([]);             // pt.200 — per-store WhatsApp number + pre-filled message
  const [scrapOpen, setScrapOpen] = useState(false);             // pt.200 — Scrap & Dust panel collapse
  const [scrapExpanded, setScrapExpanded] = useState<Record<string, boolean>>({}); // pt.200 — per-store product breakdown
  const [scrapUndo, setScrapUndo] = useState<{ label: string; docs: any[] } | null>(null); // pt.200 — clear undo
  const [clearingScrap, setClearingScrap] = useState('');        // pt.200 — branch currently being cleared
  const [sendAllOpen, setSendAllOpen] = useState(false);         // pt.200 — Send-All modal
  const [scrapSnapshots, setScrapSnapshots] = useState<any[]>([]); // pt.201 — daily scrap weights for the trend chart
  const [scrapGlobalRate, setScrapGlobalRate] = useState<number>(0); // pt.212 — global default 24K AED/g
  const [scrapRateBy, setScrapRateBy] = useState<Record<string, any>>({}); // pt.212 — per-store rate overrides
  const [scrapGlobalUpd, setScrapGlobalUpd] = useState<{ at?: string; by?: string }>({}); // pt.212 — global rate audit
  const [rateModal, setRateModal] = useState(false);              // pt.212 — Set gold rates modal
  const [rateDraft, setRateDraft] = useState<Record<string, string>>({}); // pt.212 — draft edits {__global__|BRANCH: value}
  const [savingRate, setSavingRate] = useState(false);            // pt.212 — saving indicator
  const [rateLog, setRateLog] = useState<any[]>([]);              // pt.213 — 24K rate change log
  const [rateLogOpen, setRateLogOpen] = useState(false);          // pt.213 — log vs editor view in the rate modal
  const [historyOpen, setHistoryOpen] = useState(false);         // pt.201 — clear-history log modal
  const [historyRows, setHistoryRows] = useState<any[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [restoringId, setRestoringId] = useState('');
  // pt.217 — clear-log filters (store + date range)
  const [historyBranch, setHistoryBranch] = useState('');
  const [historyRange, setHistoryRange] = useState<'all' | '7' | '30' | 'month'>('all');
  const [historyAllBranches, setHistoryAllBranches] = useState<string[]>([]);
  // pt.217 — Store WhatsApp Numbers editor (admin)
  const [numbersModal, setNumbersModal] = useState(false);
  const [numbersLoading, setNumbersLoading] = useState(false);
  const [savingNumbers, setSavingNumbers] = useState(false);
  const [numberBranches, setNumberBranches] = useState<string[]>([]);
  const [numberDraft, setNumberDraft] = useState<Record<string, string>>({});
  const [oldOpen, setOldOpen] = useState(false);

  const [data, setData] = useState<{ days: number; scope_branches: string[] | null; has_inventory: boolean; has_daily_stock?: boolean; branches: BranchRow[]; turn_goals?: { jewellery_turn: number; coins_turn: number; diamond_turn: number }; diamond_aed_per_ct?: number; diamond_aed_per_ct_auto?: number; diamond_aed_per_ct_override?: number } | null>(null);
  // pt.271 — heatmap cell tap → filter to the branch, open the category + its purities, scroll to it
  const drillTo = useCallback((branch: string, category: string) => {
    setHeatMode(false);
    setBranchFilter(branch);
    const key = `${branch}::${category}`;
    setExpanded((p) => ({ ...p, [key]: true }));
    const b = (data?.branches || []).find((x: any) => x.branch === branch);
    const c = (b?.categories || []).find((x: any) => x.category === category);
    if (c) setExpandedPurity((p) => ({ ...p, ...Object.fromEntries((c.purities || []).map((pu: any) => [`${key}::${pu.purity}`, true])) }));
    pendingScroll.current = branch;
  }, [data]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string>('');
  const [uploadStatus, setUploadStatus] = useState<any>(null);

  // pt.106 — Turn Goals editor (admin only).
  const role = (user?.role || '').toLowerCase();
  const isGoalAdmin = GOAL_ADMIN_ROLES.includes(role);
  const [goalsOpen, setGoalsOpen] = useState(false);
  const [goalDraft, setGoalDraft] = useState<{ jewellery: string; coins: string; diamond: string; diaRate: string }>({ jewellery: '', coins: '', diamond: '', diaRate: '' });
  const [savingGoals, setSavingGoals] = useState(false);

  // pt.107 — Upload is a separate RBAC capability (the "add" action on the
  // stock_turn module). Directors are view-only by default.
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const permissions = useAuthStore((s) => s.permissions);
  const setPermissions = useAuthStore((s) => s.setPermissions);
  const canUpload = hasPermission('stock_turn', 'add');
  const canView = hasPermission('stock_turn', 'view');
  // pt.367 — "Turn Goals" follows the Permission Center grant (same rule as the backend `_is_goal_admin`), not the role.
  const canSetGoals = hasPermission('stock_turn', 'set_targets');
  const [askingAccess, setAskingAccess] = useState(false);
  const askTargetsAccess = async () => {
    if (!user?.employee_id || askingAccess) return;
    setAskingAccess(true);
    try {
      const r = await api.post('/sales-dashboard/stock-turn/targets/request-access', null, { params: { employee_id: user.employee_id } });
      showAlert('Asked an admin', r.data?.message || 'Request sent.');
    } catch (e: any) { showAlert('Could not send', e?.response?.data?.detail || e?.message || 'Try again later'); }
    finally { setAskingAccess(false); }
  };
  // Route guard: block direct-URL access for users without the module.
  const [permsReady, setPermsReady] = useState(user?.role === 'superadmin' || Object.keys(permissions).length > 0);
  useEffect(() => {
    if (user?.role === 'superadmin' || Object.keys(permissions).length > 0) { setPermsReady(true); return; }
    if (!user?.employee_id) return;
    api.get(`/user-rbac/${user.employee_id}`)
      .then((r) => setPermissions(r.data?.effective_permissions || {}))
      .catch(() => {})
      .finally(() => setPermsReady(true));
  }, [user?.employee_id]);

  // pt.107 — real calendar picker (web): open the native date popup and write
  // the chosen ISO date straight into the range. Falls back to typed entry.
  const pickDate = useCallback((which: 'from' | 'to') => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const input = document.createElement('input');
    input.type = 'date';
    input.value = which === 'from' ? fromISO : toISO;
    if (which === 'to') input.min = fromISO;
    if (which === 'from') input.max = toISO;
    input.style.position = 'fixed';
    input.style.left = '-9999px';
    input.style.opacity = '0';
    document.body.appendChild(input);
    const cleanup = () => { try { document.body.removeChild(input); } catch {} };
    input.onchange = (e: any) => {
      const isoVal = e?.target?.value;
      if (isoVal) {
        if (which === 'from') { setFromISO(isoVal); setFromText(isoToDisplayDate(isoVal)); }
        else { setToISO(isoVal); setToText(isoToDisplayDate(isoVal)); }
        setActivePreset('');
      }
      cleanup();
    };
    input.onblur = cleanup;
    try { (input as any).showPicker(); } catch { input.click(); }
  }, [fromISO, toISO]);

  // pt.270 — while the server recomputes in the background (cache_meta.refreshing),
  // quietly re-fetch and swap the fresh figures in — no spinner, no flicker.
  const silentTimer = useRef<any>(null);
  const scheduleSilentRefresh = useCallback((meta: any, f: string, t: string) => {
    if (!meta || !meta.refreshing || !eid) return;
    if (silentTimer.current) clearTimeout(silentTimer.current);
    silentTimer.current = setTimeout(async () => {
      silentTimer.current = null;
      try {
        const r = await api.get('/sales-dashboard/stock-turn/report', { params: { employee_id: eid, from_date: f, to_date: t }, timeout: 90000 });
        const fresh = r.data;
        setData((cur: any) => {
          if (!cur || (cur.from_date !== fresh.from_date) || (cur.to_date !== fresh.to_date)) return cur;
          return fresh.cache_meta?.computed_ts !== cur.cache_meta?.computed_ts ? fresh : cur;
        });
        if (fresh.cache_meta?.refreshing) scheduleSilentRefresh(fresh.cache_meta, f, t);
      } catch { /* silent */ }
    }, 30000);
  }, [eid]);
  useEffect(() => () => { if (silentTimer.current) clearTimeout(silentTimer.current); }, []);

  const load = useCallback(async () => {
    if (!eid) return;
    setLoading(true);
    setSlowHint(false);
    if (silentTimer.current) { clearTimeout(silentTimer.current); silentTimer.current = null; }
    const slowTimer = setTimeout(() => setSlowHint(true), 8000);
    // Previous equal-length window immediately before `from` — for the trend arrow.
    const d1 = new Date(fromISO), d2 = new Date(toISO);
    const len = Math.round((d2.getTime() - d1.getTime()) / 86400000) + 1;
    const pTo = new Date(d1); pTo.setDate(pTo.getDate() - 1);
    const pFrom = new Date(pTo); pFrom.setDate(pFrom.getDate() - (len - 1));
    // pt.269 — progressive load: the branch list appears the moment the main
    // report lands; the trend/scrap/purity extras fill in behind it. The main
    // call gets 90 s (a cold compute after a deploy can exceed the 30 s default).
    const secondary = Promise.all([
      api.get('/sales-dashboard/stock-turn/report', { params: { employee_id: eid, from_date: iso(pFrom), to_date: iso(pTo) }, timeout: 90000 }).catch(() => null),
      api.get('/sales-dashboard/stock-turn/daily-stock/scrap', { params: { employee_id: eid, from_date: fromISO, to_date: toISO } }).catch(() => null),
      api.get('/sales-dashboard/stock-turn/purity-audit', { params: { employee_id: eid, from_date: fromISO, to_date: toISO } }).catch(() => null),
      api.get('/sales-dashboard/stock-turn/scrap/whatsapp', { params: { employee_id: eid, from_date: fromISO, to_date: toISO } }).catch(() => null),
    ]);
    try {
      const r = await api.get('/sales-dashboard/stock-turn/report', { params: { employee_id: eid, from_date: fromISO, to_date: toISO }, timeout: 90000 });
      setData(r.data);
      setLoading(false);
      setRefreshing(false);
      clearTimeout(slowTimer);
      scheduleSilentRefresh(r.data?.cache_meta, fromISO, toISO);
      const [pr, sc, pa, wa] = await secondary;
      setOldJewellery(sc?.data?.old_jewellery || []);
      setOldStockDays(sc?.data?.old_stock_days || 90);
      setScrapLatest(sc?.data?.latest || []);
      setScrapSnapshots(sc?.data?.snapshots || []);
      setScrapGlobalRate(sc?.data?.gold_rate_24k || 0);
      setScrapRateBy(sc?.data?.gold_rate_by_branch || {});
      setScrapGlobalUpd({ at: sc?.data?.gold_rate_global_updated_at, by: sc?.data?.gold_rate_global_updated_by });
      setScrapWa(wa?.data?.stores || []);
      setPurityAudit(pa?.data?.mismatches || []);
      setErpInvoiceUrl(pa?.data?.erp_invoice_url || '');
      const pmap: Record<string, { wt: number | null; pcs: number | null }> = {};
      (pr?.data?.branches || []).forEach((b: BranchRow) => b.categories.forEach((c) => {
        pmap[`${b.branch}::${c.category}`] = { wt: c.stock_turn_wt, pcs: c.stock_turn_pcs };
      }));
      setPrevTurn(pmap);
      try {
        const us = await api.get('/sales-dashboard/stock-turn/upload-status', { params: { employee_id: eid } });
        setUploadStatus(us.data);
      } catch { setUploadStatus(null); }
    } catch {
      setData(null);
    } finally {
      clearTimeout(slowTimer);
      setSlowHint(false);
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid, fromISO, toISO, scheduleSilentRefresh]);

  useEffect(() => { load(); }, [load]);

  // Most-recent daily-stock upload date across the caller's scope — shown top-right.
  const lastStockUpdate = useMemo(() => {
    const rows = (uploadStatus?.branches || []).filter((r: any) => r.last_upload);
    if (!rows.length) return null;
    const top = rows.reduce((a: any, b: any) => (String(b.last_upload) > String(a.last_upload) ? b : a));
    return { display: top.last_upload_display as string, days: top.days_since as number | null };
  }, [uploadStatus]);

  const applyPreset = (p: typeof PRESETS[number]) => {
    const [f, t] = p.range();
    setFromISO(f); setToISO(t); setFromText(isoToDisplayDate(f)); setToText(isoToDisplayDate(t)); setActivePreset(p.key);
  };

  // pt.130 — 'Till Date' = first day stock was ever uploaded (in scope) → today.
  const applyTillDate = async () => {
    if (!eid) return;  // pt.186 — guard until auth store hydrates
    let f = inceptionISO;
    if (!f) {
      try {
        const r = await api.get('/sales-dashboard/stock-turn/daily-stock/range', { params: { employee_id: eid } });
        f = r.data?.first_date || '';
        if (f) setInceptionISO(f);
      } catch { /* ignore */ }
    }
    const today = iso(new Date());
    if (!f) f = `${new Date().getFullYear()}-01-01`;
    setFromISO(f); setToISO(today); setFromText(isoToDisplayDate(f)); setToText(isoToDisplayDate(today)); setActivePreset('till-date');
  };

  const applyRange = () => {
    const f = ddmmyyyyToISO(fromText); const t = ddmmyyyyToISO(toText);
    if (f) setFromISO(f);
    if (t) setToISO(t);
    setActivePreset('');
  };

  const branches = data?.branches || [];
  const shownBranches = branchFilter === 'all' ? branches : branches.filter((b) => b.branch === branchFilter);

  const goals = data?.turn_goals || { jewellery_turn: 4, coins_turn: 6, diamond_turn: 2 };
  const groupGoal = (cat: string) => {
    const u = (cat || '').toUpperCase();
    if (u === 'GOLD COINS & BARS') return goals.coins_turn;
    if (u === 'DIAMOND JEWELLERY') return goals.diamond_turn;
    return goals.jewellery_turn;
  };
  const diaRate = data?.diamond_aed_per_ct || 0;
  const diamondNote = (c: CategoryRow): string | null => {
    if ((c.category || '').toUpperCase() !== 'DIAMOND JEWELLERY' || diaRate <= 0 || !(c.avg_stock_wt > 0)) return null;
    const val = Math.round(c.avg_stock_wt * diaRate);
    return `Diamond stock ≈ AED ${val.toLocaleString()} · ${c.avg_stock_wt.toLocaleString(undefined, { maximumFractionDigits: 2 })} ct @ AED ${diaRate.toLocaleString(undefined, { maximumFractionDigits: 0 })}/ct`;
  };

  const openGoals = () => {
    setGoalDraft({
      jewellery: String(goals.jewellery_turn),
      coins: String(goals.coins_turn),
      diamond: String(goals.diamond_turn),
      diaRate: data?.diamond_aed_per_ct_override ? String(data.diamond_aed_per_ct_override) : '',
    });
    setGoalsOpen(true);
  };

  const saveGoals = async () => {
    if (savingGoals) return;
    const j = parseFloat(goalDraft.jewellery), c = parseFloat(goalDraft.coins), d = parseFloat(goalDraft.diamond);
    for (const [label, v] of [['Jewellery', j], ['Coins', c], ['Diamond', d]] as [string, number][]) {
      if (isNaN(v) || v <= 0 || v > 100) { showAlert('Invalid goal', `${label} turn must be a number between 0 and 100.`); return; }
    }
    const raw = goalDraft.diaRate.trim();
    const dr = raw === '' ? 0 : parseFloat(raw);
    if (raw !== '' && (isNaN(dr) || dr < 0)) { showAlert('Invalid rate', 'Diamond AED/ct must be 0 (auto) or a positive number.'); return; }
    setSavingGoals(true);
    try {
      await api.put('/sales-dashboard/stock-turn/settings', null, {
        params: { employee_id: eid, jewellery_turn: j, coins_turn: c, diamond_turn: d, diamond_aed_per_ct: dr },
      });
      setGoalsOpen(false);
      await load();
      showAlert('Saved', 'Turn goals updated. Colours and prefill now use the new targets.');
    } catch (e: any) {
      showAlert('Could not save', e?.response?.data?.detail || 'Please check the values and try again.');
    } finally {
      setSavingGoals(false);
    }
  };

  const totals = useMemo(() => {
    let sw = 0, swS = 0, sp = 0, aw = 0, awS = 0, cw = 0, cwS = 0, cp = 0; let cd: string | null = null;
    branches.forEach((b) => { sw += b.sales_wt; swS += (b.sales_wt_stone || 0); sp += b.sales_pcs; aw += b.avg_stock_wt; awS += (b.avg_stock_wt_stone || 0); cw += (b.closing_stock_wt || 0); cwS += (b.closing_stock_wt_stone || 0); cp += (b.closing_stock_pcs || 0); if (b.closing_date && (!cd || b.closing_date > cd)) cd = b.closing_date; });
    return { sales_wt: sw, sales_wt_stone: swS, sales_pcs: sp, avg_wt: aw, avg_wt_stone: awS, closing_wt: cw, closing_wt_stone: cwS, closing_pcs: cp, closing_date: cd as string | null };
  }, [branches]);

  // Flagged products (dead / slow / overstock) across the shown branches.
  const flagged = useMemo(() => {
    const rows: { branch: string; category: string; purity: string; p: ProductRow; flags: Flag[] }[] = [];
    shownBranches.forEach((b) => b.categories.forEach((c) => (c.purities || []).forEach((pu) => pu.products.forEach((p) => {
      const fl = productFlags(p, unit, groupGoal(c.category), overMargin);
      if (fl.length) rows.push({ branch: b.branch, category: c.category, purity: pu.purity, p, flags: fl });
    }))));
    const rank = (f: Flag[]) => (f.includes('dead') ? 0 : f.includes('slow') ? 1 : 2);
    rows.sort((a, z) => {
      const r = rank(a.flags) - rank(z.flags);
      if (r !== 0) return r;
      const at = unit === 'wt' ? a.p.stock_turn_wt : a.p.stock_turn_pcs;
      const zt = unit === 'wt' ? z.p.stock_turn_wt : z.p.stock_turn_pcs;
      return (at ?? 0) - (zt ?? 0);
    });
    return rows;
  }, [shownBranches, unit, overMargin, data]);

  const alertCounts = useMemo(() => {
    let dead = 0, slow = 0, over = 0;
    flagged.forEach((r) => { if (r.flags.includes('dead')) dead++; if (r.flags.includes('slow')) slow++; if (r.flags.includes('overstock')) over++; });
    return { dead, slow, over, total: flagged.length };
  }, [flagged]);

  // Branch Compare: one category's turn side-by-side across all in-scope branches.
  const compareData = useMemo(() => {
    const catTotals = new Map<string, number>();
    branches.forEach((b) => b.categories.forEach((c) => catTotals.set(c.category, (catTotals.get(c.category) || 0) + c.sales_wt)));
    const categoryList = [...catTotals.entries()].sort((a, z) => z[1] - a[1]).map((e) => e[0]);
    const activeCat = compareCategory && categoryList.includes(compareCategory) ? compareCategory : (categoryList[0] || '');
    const purSet = new Set<string>();
    branches.forEach((b) => { const c = b.categories.find((x) => x.category === activeCat); if (c) (c.purities || []).forEach((pu) => purSet.add(pu.purity)); });
    const purities = [...purSet].sort((a, z) => purRank(a) - purRank(z) || a.localeCompare(z));
    const rows = branches.map((b) => {
      const c = b.categories.find((x) => x.category === activeCat);
      const cells: Record<string, { turn: number | null; sold: number }> = {};
      purities.forEach((pu) => {
        const pr = c ? (c.purities || []).find((x) => x.purity === pu) : null;
        cells[pu] = pr ? { turn: unit === 'wt' ? pr.stock_turn_wt : pr.stock_turn_pcs, sold: unit === 'wt' ? pr.sales_wt : pr.sales_pcs } : { turn: null, sold: 0 };
      });
      return { branch: b.branch, total: c ? { turn: unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs, sold: unit === 'wt' ? c.sales_wt : c.sales_pcs } : { turn: null, sold: 0 }, cells };
    });
    return { categoryList, activeCat, purities, rows };
  }, [branches, compareCategory, unit]);

  // pt.349 — exports carry the selected store chip (was: always every branch) and a guaranteed-fresh download token
  const dlUrl = (path: string) =>
    `${api.defaults.baseURL}/sales-dashboard/stock-turn/${path}?employee_id=${encodeURIComponent(eid || '')}&from_date=${fromISO}&to_date=${toISO}`
    + (branchFilter && branchFilter !== 'all' ? `&branch=${encodeURIComponent(branchFilter)}` : '');

  const openUrl = (url: string) => { openAuthedUrl(url).catch(() => {}); };

  // pt.197 — ERP deep-link: turn an invoice number into a real link when an ERP
  // URL template ({invoice_no}) is configured; otherwise it stays plain text.
  const erpHasLink = !!(erpInvoiceUrl && erpInvoiceUrl.indexOf('{invoice_no}') >= 0);
  const openErpInvoice = (no: string) => {
    if (!erpHasLink || !no) return;
    const url = erpInvoiceUrl.replace('{invoice_no}', encodeURIComponent(no));
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank');
    else Linking.openURL(url).catch(() => {});
  };

  // pt.197 — Old-Stock Nudge: send a store's overdue old-jewellery list straight
  // to its assigned manager on WhatsApp (directors/leadership only, server-gated).
  const nudgeManager = async (branch: string) => {
    if (nudging) return;
    const ok = await confirmDialog(
      'Nudge store manager',
      `Send ${branch}'s overdue old-stock list to its store manager on WhatsApp?`,
      'Send',
    );
    if (!ok) return;
    setNudging(branch);
    try {
      const res = await api.post('/sales-dashboard/stock-turn/old-stock-nudge', { employee_id: eid, branch });
      const j = res.data || {};
      if (j.suppressed) {
        showAlert('Preview mode', `WhatsApp is suppressed here. On the live app this would message ${j.recipient_name || 'the manager'} (${j.recipient_phone_masked || ''}) with ${j.count} old item(s).`);
      } else if (j.sent) {
        showAlert('Nudge sent', `Sent to ${j.recipient_name || 'manager'} (${j.recipient_phone_masked || ''}) — ${j.count} old item(s) to chase.`);
      } else {
        showAlert('Not sent', j.error || 'Nudge could not be sent.');
      }
    } catch (e: any) {
      showAlert('Could not send', e?.response?.data?.detail || 'Please try again.');
    } finally {
      setNudging('');
    }
  };

  // pt.200 — Scrap & Dust (regular old gold / melting). These per-store closing
  // weights are NEVER part of any stock turn; the panel lets leadership push each
  // store to melt via a pre-filled WhatsApp (wa.me) message.
  const canClearScrap = role === 'superadmin' || isGoalAdmin || canUpload;
  // pt.212 — setting the 24K gold rate is admins-only (backend also enforces it).
  const canEditGoldRate = role === 'superadmin' || isGoalAdmin || eid === '107' || eid === '007';
  const openRateModal = () => {
    const draft: Record<string, string> = { __global__: scrapGlobalRate ? String(scrapGlobalRate) : '' };
    scrapLatest.forEach((r: any) => {
      const ov = scrapRateBy[r.branch];
      draft[r.branch] = ov && ov.rate_24k_aed_per_g ? String(ov.rate_24k_aed_per_g) : '';
    });
    setRateDraft(draft);
    setRateModal(true);
  };
  const openRateLog = async () => {
    setRateLogOpen(true);
    try {
      const r = await api.get('/sales-dashboard/stock-turn/gold-rate/history', { params: { limit: 100 } });
      setRateLog(r.data?.history || []);
    } catch { setRateLog([]); }
  };
  const saveGoldRates = async () => {
    if (savingRate) return;
    setSavingRate(true);
    try {
      const put = (rate: number, branch?: string) => {
        const p: any = { rate_24k_aed_per_g: rate, updated_by: eid || '' };
        if (branch) p.branch = branch;
        return api.put('/sales-dashboard/stock-turn/gold-rate', null, { params: p });
      };
      // Global default first.
      const gNew = parseFloat(rateDraft.__global__ || '0') || 0;
      if (gNew !== (scrapGlobalRate || 0)) await put(gNew);
      // Per-store overrides that changed (blank/0 clears → falls back to default).
      for (const r of scrapLatest) {
        const cur = scrapRateBy[r.branch]?.rate_24k_aed_per_g || 0;
        const raw = (rateDraft[r.branch] || '').trim();
        const nv = raw === '' ? 0 : (parseFloat(raw) || 0);
        if (nv !== cur) await put(nv, r.branch);
      }
      setRateModal(false);
      await load();
    } catch (e: any) {
      showAlert('Could not save rates', e?.response?.data?.detail || 'Please try again.');
    } finally { setSavingRate(false); }
  };
  const scrapWaFor = (branch: string) => scrapWa.find((s: any) => s.branch === branch);
  const openScrapWa = (branch: string) => {
    const s = scrapWaFor(branch);
    const num = (s?.wa_number || '').toString();
    const msg = s?.message || '';
    const url = `https://wa.me/${num}?text=${encodeURIComponent(msg)}`;
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank');
    else Linking.openURL(url).catch(() => {});
  };
  const exportScrap = (fmt: 'xlsx' | 'pdf') => {
    openUrl(`${dlUrl('daily-stock/scrap/export')}&format=${fmt}`);
  };
  const clearScrapBranch = async (branch: string) => {
    if (clearingScrap) return;
    const ok = await confirmDialog('Clear old-gold?', `Clear all Scrap & Dust for ${branch}? It returns only when a new gold file with scrap is uploaded. You can Undo right after.`, 'Clear');
    if (!ok) return;
    setClearingScrap(branch);
    try {
      const res = await api.post(`/sales-dashboard/stock-turn/daily-stock/scrap/clear?employee_id=${encodeURIComponent(eid || '')}&branch=${encodeURIComponent(branch)}`);
      const j = res.data || {};
      if (j.success) { setScrapUndo({ label: branch, docs: j.removed || [] }); await load(); }
      else showAlert('Could not clear', j.detail || 'Please try again.');
    } catch (e: any) {
      showAlert('Could not clear', e?.response?.data?.detail || 'Please try again.');
    } finally { setClearingScrap(''); }
  };
  const clearAllScrap = async () => {
    if (!scrapLatest.length) return;
    const names = scrapLatest.map((r: any) => r.branch).join(', ');
    const ok = await confirmDialog('Clear ALL old-gold?', `Clear Scrap & Dust for all ${scrapLatest.length} store(s)?\n${names}\nYou can Undo this in one tap right after.`, 'Clear all');
    if (!ok) return;
    setClearingScrap('__all__');
    try {
      const res = await api.post(`/sales-dashboard/stock-turn/daily-stock/scrap/clear-all?employee_id=${encodeURIComponent(eid || '')}`);
      const j = res.data || {};
      if (j.success) { setScrapUndo({ label: 'all stores', docs: j.removed || [] }); await load(); }
      else showAlert('Could not clear', j.detail || 'Please try again.');
    } catch (e: any) {
      showAlert('Could not clear', e?.response?.data?.detail || 'Please try again.');
    } finally { setClearingScrap(''); }
  };
  const undoScrapClear = async () => {
    const u = scrapUndo;
    setScrapUndo(null);
    if (!u || !u.docs.length) return;
    try {
      await api.post(`/sales-dashboard/stock-turn/daily-stock/scrap/restore?employee_id=${encodeURIComponent(eid || '')}`, { docs: u.docs });
      await load();
    } catch { showAlert('Could not undo', 'Please try again.'); }
  };
  // pt.217 — Store WhatsApp Numbers: admins set/override each store's scrap alert number.
  const openNumbers = async () => {
    setNumbersModal(true); setNumbersLoading(true);
    try {
      const [br, st] = await Promise.all([
        api.get('/branches'),
        api.get('/sales-dashboard/stock-turn/settings'),
      ]);
      const list = (Array.isArray(br.data) ? br.data : []).map((b: any) => b.branch_id || b.name).filter(Boolean).sort();
      setNumberBranches(list);
      const saved = st.data?.branch_whatsapp || {};
      const draft: Record<string, string> = {};
      list.forEach((b: string) => { draft[b] = saved[b] || ''; });
      setNumberDraft(draft);
    } catch { showAlert('Could not load', 'Please try again.'); } finally { setNumbersLoading(false); }
  };
  const saveNumbers = async () => {
    if (savingNumbers) return;
    setSavingNumbers(true);
    const payload: any = { branch_whatsapp: {} };
    numberBranches.forEach((b) => { payload.branch_whatsapp[b] = (numberDraft[b] || '').trim(); });
    try {
      await api.put(`/sales-dashboard/stock-turn/settings/whatsapp?employee_id=${encodeURIComponent(eid || '')}`, payload);
      setNumbersModal(false);
      try {
        const wres = await api.get('/sales-dashboard/stock-turn/scrap/whatsapp', { params: { employee_id: eid, from_date: fromISO, to_date: toISO } });
        setScrapWa(wres.data?.stores || []);
      } catch {}
      showAlert('Saved', 'Store WhatsApp numbers updated.');
    } catch (e: any) { showAlert('Save failed', e?.response?.data?.detail || 'Please try again.'); }
    finally { setSavingNumbers(false); }
  };
  // pt.201 — Clear History Log: who cleared which store's old-gold + one-tap restore.
  // pt.217 — with store + date-range filters.
  const openHistory = async (opts: { branch?: string; range?: 'all' | '7' | '30' | 'month' } = {}) => {
    const b = opts.branch !== undefined ? opts.branch : historyBranch;
    const rng = opts.range !== undefined ? opts.range : historyRange;
    setHistoryOpen(true);
    setHistoryLoading(true);
    const params: any = { employee_id: eid };
    if (b) params.branch = b;
    if (rng !== 'all') {
      const now = new Date();
      params.to_date = iso(now);
      const f = new Date(now);
      if (rng === '7') f.setDate(f.getDate() - 6);
      else if (rng === '30') f.setDate(f.getDate() - 29);
      else if (rng === 'month') f.setDate(1);
      params.from_date = iso(f);
    }
    try {
      const res = await api.get('/sales-dashboard/stock-turn/daily-stock/scrap/clear-history', { params });
      setHistoryRows(res.data?.events || []);
      setHistoryAllBranches(res.data?.all_branches || []);
    } catch { setHistoryRows([]); } finally { setHistoryLoading(false); }
  };
  const restoreHistory = async (id: string) => {
    if (restoringId) return;
    setRestoringId(id);
    try {
      await api.post(`/sales-dashboard/stock-turn/daily-stock/scrap/restore-from-history?employee_id=${encodeURIComponent(eid || '')}`, { audit_id: id });
      await openHistory();
      await load();
    } catch (e: any) {
      showAlert('Could not restore', e?.response?.data?.detail || 'Please try again.');
    } finally { setRestoringId(''); }
  };
  // pt.201 — a store's scrap-weight series (oldest→newest) for the mini trend chart.
  const scrapSeriesFor = (branch: string) =>
    scrapSnapshots.filter((s: any) => s.branch === branch).slice().sort((a: any, b: any) => (String(a.date) < String(b.date) ? -1 : 1));


  const doUpload = () => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.xlsx';
    input.onchange = async (e: any) => {
      const file = e.target?.files?.[0];
      if (!file) return;
      setUploadMsg('Uploading…');
      try {
        const fd = new FormData();
        fd.append('file', file);
        if (eid) fd.append('employee_id', eid);
        const r = await fetch(`${api.defaults.baseURL}/sales-dashboard/stock-turn/upload`, { method: 'POST', body: fd });
        const j = await r.json();
        if (r.ok) {
          setUploadMsg(`Saved ${j.rows_processed} rows (${j.inserted} new, ${j.updated} updated)${j.skipped_out_of_scope ? `, ${j.skipped_out_of_scope} skipped (out of scope)` : ''}.`);
          load();
        } else {
          setUploadMsg(`Upload failed: ${j.detail || r.status}`);
        }
      } catch (err: any) {
        setUploadMsg(`Upload error: ${err?.message || err}`);
      }
    };
    input.click();
  };

  // pt.213 — Scrap & Dust card, extracted so it renders in BOTH the standard
  // (weight) view AND the Value Turn view (parity with the web portal).
  const renderScrapCard = () => {
    if (scrapLatest.length === 0) return null;
    return (
      <View style={styles.scrapCard} testID="st-scrap">
        <TouchableOpacity style={styles.scrapHead} onPress={() => setScrapOpen((v) => !v)} testID="st-scrap-toggle">
          <Ionicons name="sync-circle-outline" size={18} color="#9A3412" />
          <View style={{ flex: 1 }}>
            <Text style={styles.scrapTitle}>Scrap &amp; Dust <Text style={styles.scrapTitleSub}>(old gold on hand)</Text></Text>
            <Text style={styles.scrapSub}>{scrapLatest.length} store{scrapLatest.length === 1 ? '' : 's'} · tracked separately · never part of any turn</Text>
          </View>
          {(() => { const g = scrapLatest.filter((r: any) => r.growing).length; return g > 0 ? (
            <View style={styles.scrapGrowBadge} testID="st-scrap-grow-badge"><Ionicons name="trending-up" size={11} color="#B91C1C" /><Text style={styles.scrapGrowBadgeTxt}>{g} building up</Text></View>
          ) : null; })()}
          <Ionicons name={scrapOpen ? 'chevron-up' : 'chevron-down'} size={16} color="#9A3412" style={{ marginLeft: 6 }} />
        </TouchableOpacity>
        {scrapOpen && (
          <>
            <View style={styles.scrapActions}>
              <TouchableOpacity style={styles.scrapSendAllBtn} onPress={() => setSendAllOpen(true)} testID="st-scrap-sendall">
                <Ionicons name="logo-whatsapp" size={13} color="#fff" />
                <Text style={styles.scrapSendAllTxt}>Send All{scrapWa.length ? ` (${scrapWa.length})` : ''}</Text>
              </TouchableOpacity>
              {canEditGoldRate && (
                <TouchableOpacity style={styles.scrapGhostBtn} onPress={openRateModal} testID="st-scrap-rate-btn">
                  <Ionicons name="pricetag-outline" size={13} color="#9A3412" /><Text style={styles.scrapGhostTxt}>Rate{scrapGlobalRate ? ` (${scrapGlobalRate})` : ''}</Text>
                </TouchableOpacity>
              )}
              {canEditGoldRate && (
                <TouchableOpacity style={styles.scrapGhostBtn} onPress={openNumbers} testID="st-scrap-numbers-btn">
                  <Ionicons name="call-outline" size={13} color="#9A3412" /><Text style={styles.scrapGhostTxt}>Numbers</Text>
                </TouchableOpacity>
              )}
              <DownloadOnly><TouchableOpacity style={styles.scrapGhostBtn} onPress={() => exportScrap('xlsx')} testID="st-scrap-export-xlsx">
                <Ionicons name="document-outline" size={13} color="#9A3412" /><Text style={styles.scrapGhostTxt}>Excel</Text>
              </TouchableOpacity></DownloadOnly>
              <DownloadOnly><TouchableOpacity style={styles.scrapGhostBtn} onPress={() => exportScrap('pdf')} testID="st-scrap-export-pdf">
                <Ionicons name="document-text-outline" size={13} color="#9A3412" /><Text style={styles.scrapGhostTxt}>PDF</Text>
              </TouchableOpacity></DownloadOnly>
              {canClearScrap && (
                <TouchableOpacity style={styles.scrapClearAllBtn} onPress={clearAllScrap} disabled={clearingScrap === '__all__'} testID="st-scrap-clearall">
                  {clearingScrap === '__all__' ? <ActivityIndicator size="small" color="#B91C1C" /> : <Ionicons name="trash-outline" size={13} color="#B91C1C" />}
                  <Text style={styles.scrapClearAllTxt}>Clear all</Text>
                </TouchableOpacity>
              )}
              {canClearScrap && (
                <TouchableOpacity style={styles.scrapGhostBtn} onPress={openHistory} testID="st-scrap-history-btn">
                  <Ionicons name="time-outline" size={13} color="#9A3412" /><Text style={styles.scrapGhostTxt}>History</Text>
                </TouchableOpacity>
              )}
            </View>
            {scrapLatest.map((r: any) => {
              const open = !!scrapExpanded[r.branch];
              const waStore = scrapWaFor(r.branch);
              return (
                <View key={r.branch} style={styles.scrapBranch} testID={`st-scrap-branch-${r.branch}`}>
                  <View style={styles.scrapRow}>
                    <TouchableOpacity style={{ flex: 1 }} onPress={() => setScrapExpanded((p) => ({ ...p, [r.branch]: !open }))} testID={`st-scrap-row-${r.branch}`}>
                      <View style={styles.scrapRowNameLine}>
                        <Ionicons name={open ? 'chevron-down' : 'chevron-forward'} size={13} color="#9A3412" />
                        <Text style={styles.scrapBranchName}>{r.branch}</Text>
                        {r.growing && (
                          <View style={styles.scrapTrendUp} testID={`st-scrap-growing-${r.branch}`}><Ionicons name="trending-up" size={9} color="#B91C1C" /><Text style={styles.scrapTrendUpTxt}>building up{r.wow_delta != null ? ` +${(r.wow_delta).toLocaleString(undefined, { maximumFractionDigits: 1 })}g` : ''}</Text></View>
                        )}
                        {r.shrinking && (
                          <View style={styles.scrapTrendDown} testID={`st-scrap-melting-${r.branch}`}><Ionicons name="trending-down" size={9} color="#047857" /><Text style={styles.scrapTrendDownTxt}>melting</Text></View>
                        )}
                      </View>
                      <Text style={styles.scrapMeta}>as of {r.date_display} · {(r.gross_wt || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g · {Math.round(r.qty || 0)} pcs</Text>
                      {r.fine_gold_est > 0 ? (
                        <Text style={styles.scrapFine} testID={`st-scrap-fine-${r.branch}`}>≈ {(r.fine_gold_est).toLocaleString(undefined, { maximumFractionDigits: 1 })} g fine gold (24K eq){r.unclassified_gross > 0 ? ` · +${(r.unclassified_gross).toLocaleString(undefined, { maximumFractionDigits: 1 })} g unmarked` : ''}</Text>
                      ) : null}
                      {r.fine_gold_value_aed > 0 ? (
                        <Text style={styles.scrapValue} testID={`st-scrap-value-${r.branch}`}>≈ AED {(r.fine_gold_value_aed).toLocaleString()} · AED {(r.gold_rate_used || 0).toLocaleString()}/g {r.gold_rate_source === 'branch' ? '(store rate)' : '(default rate)'}</Text>
                      ) : (
                        <Text style={styles.scrapRateHint} testID={`st-scrap-rate-${r.branch}`}>24K rate not set — {canEditGoldRate ? 'tap Rate to set it' : 'ask an admin to set it'}</Text>
                      )}
                    </TouchableOpacity>
                    <TouchableOpacity style={styles.scrapWaBtn} onPress={() => openScrapWa(r.branch)} testID={`st-scrap-wa-${r.branch}`}>
                      <Ionicons name="logo-whatsapp" size={13} color="#fff" />
                      <Text style={styles.scrapWaTxt}>Send</Text>
                    </TouchableOpacity>
                    {canClearScrap && (
                      <TouchableOpacity style={styles.scrapClearBtn} onPress={() => clearScrapBranch(r.branch)} disabled={clearingScrap === r.branch} testID={`st-scrap-clear-${r.branch}`}>
                        {clearingScrap === r.branch ? <ActivityIndicator size="small" color="#B91C1C" /> : <Ionicons name="trash-outline" size={15} color="#B91C1C" />}
                      </TouchableOpacity>
                    )}
                  </View>
                  {waStore && !waStore.has_phone && (
                    <Text style={styles.scrapNoNum} testID={`st-scrap-nonum-${r.branch}`}>no number on file — WhatsApp opens so you can pick the contact</Text>
                  )}
                  {open && (
                    <View style={styles.scrapDetail} testID={`st-scrap-det-${r.branch}`}>
                      {(() => {
                        const series = scrapSeriesFor(r.branch);
                        if (series.length < 2) return null;
                        const max = Math.max(...series.map((s: any) => s.gross_wt || 0)) || 1;
                        return (
                          <View style={styles.scrapChart} testID={`st-scrap-trend-${r.branch}`}>
                            <Text style={styles.scrapChartLabel}>Scrap gross wt · {series.length} days · peak {max.toLocaleString(undefined, { maximumFractionDigits: 1 })} g</Text>
                            <View style={styles.scrapChartBars}>
                              {series.map((s: any, i: number) => {
                                const h = Math.max(2, Math.round(((s.gross_wt || 0) / max) * 46));
                                const last = i === series.length - 1;
                                return <View key={i} style={[styles.scrapBar, { height: h, backgroundColor: last ? '#EA580C' : '#FDBA74' }]} />;
                              })}
                            </View>
                            <View style={styles.scrapChartAxis}>
                              <Text style={styles.scrapChartAxisTxt}>{series[0].date_display}</Text>
                              <Text style={styles.scrapChartAxisTxt}>{series[series.length - 1].date_display}</Text>
                            </View>
                          </View>
                        );
                      })()}
                      {(r.products || []).length ? (r.products || []).map((p: any, i: number) => (
                        <View key={(p.product || '') + i} style={styles.scrapItemRow}>
                          <Text style={styles.scrapItemProd} numberOfLines={1}>{p.product}</Text>
                          <Text style={styles.scrapItemWt}>{(p.gross_wt || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g</Text>
                        </View>
                      )) : <Text style={styles.scrapNoNum}>No product breakdown captured.</Text>}
                    </View>
                  )}
                </View>
              );
            })}
          </>
        )}
      </View>
    );
  };


  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.topbar}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.title} testID="stock-turn-title">Stock Turn</Text>
          <Text style={styles.subtitle}>Inventory velocity by category & product</Text>
        </View>
        {lastStockUpdate && (
          <View style={styles.lastUpd} testID="st-last-updated">
            <Text style={styles.lastUpdLabel}>Stock updated</Text>
            <Text style={styles.lastUpdDate} testID="st-last-updated-date">{lastStockUpdate.display}</Text>
            {lastStockUpdate.days != null && (
              <Text style={styles.lastUpdAgo}>{lastStockUpdate.days === 0 ? 'today' : `${lastStockUpdate.days}d ago`}</Text>
            )}
          </View>
        )}
      </View>

      {permsReady && !canView ? (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 }} testID="stock-turn-no-access">
          <Ionicons name="lock-closed-outline" size={40} color="#94A3B8" />
          <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.primaryDark, marginTop: 12 }}>Stock Turn isn't enabled for you</Text>
          <Text style={{ fontSize: 13, color: '#64748B', textAlign: 'center', marginTop: 6, lineHeight: 19 }}>
            Ask an admin to switch on the Stock Turn module for your role in the Permission Center.
          </Text>
        </View>
      ) : (
      <ScrollView
        ref={scrollRef}
        style={styles.scroll}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={Colors.primary} />}
      >
        {/* Range presets */}
        <View style={styles.chipRow}>
          {PRESETS.map((p) => (
            <TouchableOpacity
              key={p.key}
              style={[styles.chip, activePreset === p.key && styles.chipActive]}
              onPress={() => applyPreset(p)}
              testID={`st-preset-${p.key}`}
            >
              <Text style={[styles.chipTxt, activePreset === p.key && styles.chipTxtActive]}>{p.label}</Text>
            </TouchableOpacity>
          ))}
          <TouchableOpacity
            key="till-date"
            style={[styles.chip, activePreset === 'till-date' && styles.chipActive]}
            onPress={applyTillDate}
            testID="st-preset-till-date"
          >
            <Text style={[styles.chipTxt, activePreset === 'till-date' && styles.chipTxtActive]}>Till Date</Text>
          </TouchableOpacity>
        </View>

        {/* Custom range */}
        <View style={styles.rangeCard}>
          <View style={styles.rangeField}>
            <Text style={styles.rangeLabel}>From</Text>
            <View style={styles.dateInputWrap}>
              <TextInput
                style={styles.rangeInput}
                value={fromText}
                onChangeText={setFromText}
                placeholder="DD/MM/YYYY"
                autoCapitalize="none"
                testID="st-from-input"
              />
              {Platform.OS === 'web' && (
                <TouchableOpacity style={styles.calBtn} onPress={() => pickDate('from')} testID="st-from-calendar">
                  <Ionicons name="calendar-outline" size={18} color={Colors.primary} />
                </TouchableOpacity>
              )}
            </View>
          </View>
          <View style={styles.rangeField}>
            <Text style={styles.rangeLabel}>To</Text>
            <View style={styles.dateInputWrap}>
              <TextInput
                style={styles.rangeInput}
                value={toText}
                onChangeText={setToText}
                placeholder="DD/MM/YYYY"
                autoCapitalize="none"
                testID="st-to-input"
              />
              {Platform.OS === 'web' && (
                <TouchableOpacity style={styles.calBtn} onPress={() => pickDate('to')} testID="st-to-calendar">
                  <Ionicons name="calendar-outline" size={18} color={Colors.primary} />
                </TouchableOpacity>
              )}
            </View>
          </View>
          <TouchableOpacity style={styles.applyBtn} onPress={applyRange} testID="st-apply-range">
            <Ionicons name="search" size={16} color="#fff" />
            <Text style={styles.applyTxt}>Apply</Text>
          </TouchableOpacity>
        </View>

        {/* Summary */}
        {data && (
          <View style={styles.summaryRow}>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>PERIOD</Text>
              <Text style={styles.sumVal} testID="st-days">{isoToDisplayDate((data as any).from_date || fromISO)} → {isoToDisplayDate((data as any).to_date || toISO)}</Text>
              <Text style={styles.sumSub}>{data.days} days</Text>
              {!!(data as any).cache_meta && (
                <Text style={[styles.cacheChip, (data as any).cache_meta.refreshing && { color: '#B45309' }]} testID="st-cache-chip">
                  figures as of {(data as any).cache_meta.computed_hhmm}{(data as any).cache_meta.refreshing ? ' · refreshing…' : ''}
                </Text>
              )}
            </View>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>NET SALES</Text>
              <Text style={styles.sumVal}>{fmtWt(totals.sales_wt)}</Text>
              <Text style={styles.sumSub}>{totals.sales_pcs.toLocaleString()} pcs{totals.sales_wt_stone > 0 ? ` · ${totals.sales_wt_stone.toLocaleString(undefined, { maximumFractionDigits: 1 })} ct` : ''}</Text>
            </View>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>CLOSING STOCK</Text>
              <Text style={styles.sumVal} testID="st-closing-total">{totals.closing_date ? `${fmtWt(totals.closing_wt)}${totals.closing_wt_stone > 0 ? ` · ${totals.closing_wt_stone.toLocaleString(undefined, { maximumFractionDigits: 1 })} ct` : ''}` : '—'}</Text>
              <Text style={styles.sumSub}>{totals.closing_date ? `${totals.closing_pcs.toLocaleString()} pcs · as of ${isoToDisplayDate(totals.closing_date)}` : 'no daily stock in range'}</Text>
            </View>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>AVG STOCK</Text>
              <Text style={styles.sumVal}>{fmtWt(totals.avg_wt)}{totals.avg_wt_stone > 0 ? ` · ${totals.avg_wt_stone.toLocaleString(undefined, { maximumFractionDigits: 1 })} ct` : ''}</Text>
              <Text style={styles.sumSub}>{(data.has_inventory || data.has_daily_stock) ? (data.has_inventory ? 'uploaded' : 'from daily uploads') : 'not set'}</Text>
            </View>
          </View>
        )}

        {/* pt.480 — daily files that saved with 0 weight (POS export change on 12-Oct-2026) → Avg / Closing read 0 */}
        {!!(data as any)?.zero_weight_uploads?.length && (
          <View style={styles.zeroWtBanner} testID="st-zero-weight-banner">
            <Ionicons name="alert-circle" size={18} color="#B45309" />
            <View style={{ flex: 1 }}>
              <Text style={styles.zeroWtTitle}>
                {(data as any).zero_weight_uploads.reduce((n: number, z: any) => n + z.count, 0)} daily stock file{(data as any).zero_weight_uploads.reduce((n: number, z: any) => n + z.count, 0) === 1 ? '' : 's'} in this range saved with 0 weight / 0 pcs
              </Text>
              <Text style={styles.zeroWtTxt}>
                The POS export changed its weight / pieces / carat column names from 12 Oct 2026, so these days hold only values — Avg Stock and Closing Stock read 0 for them. Re-upload those files: the uploader now reads the common column-name variants and, if it still cannot read weights, refuses the file and tells you which columns it found.
              </Text>
              <Text style={styles.zeroWtList} numberOfLines={zeroWtOpen ? undefined : 2}>
                {(data as any).zero_weight_uploads.map((z: any) => `${z.branch} · ${z.category}: ${z.dates.length > 3 ? `${isoToDisplayDate(z.dates[0])} → ${isoToDisplayDate(z.dates[z.dates.length - 1])} (${z.count})` : z.dates.map(isoToDisplayDate).join(', ')}`).join('\n')}
              </Text>
              <TouchableOpacity onPress={() => setZeroWtOpen((v) => !v)} testID="st-zero-weight-toggle"><Text style={styles.zeroWtMore}>{zeroWtOpen ? 'Show less' : 'Show all stores'}</Text></TouchableOpacity>
            </View>
          </View>
        )}

        {/* Unit toggle + actions */}
        <View style={styles.actionsRow}>
          <View style={styles.unitToggle}>
            <TouchableOpacity style={[styles.unitBtn, unit === 'wt' && styles.unitBtnActive]} onPress={() => setUnit('wt')} testID="st-unit-wt">
              <Text style={[styles.unitTxt, unit === 'wt' && styles.unitTxtActive]}>Weight (g)</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.unitBtn, unit === 'pcs' && styles.unitBtnActive]} onPress={() => setUnit('pcs')} testID="st-unit-pcs">
              <Text style={[styles.unitTxt, unit === 'pcs' && styles.unitTxtActive]}>Pieces</Text>
            </TouchableOpacity>
          </View>
          {canUpload && (
            <TouchableOpacity style={styles.ghostBtn} onPress={() => openUrl(dlUrl('template'))} testID="st-download-template">
              <Ionicons name="download-outline" size={15} color={Colors.primary} />
              <Text style={styles.ghostTxt}>Template</Text>
            </TouchableOpacity>
          )}
          {Platform.OS === 'web' && canUpload && (
            <TouchableOpacity style={styles.ghostBtn} onPress={doUpload} testID="st-upload">
              <Ionicons name="cloud-upload-outline" size={15} color={Colors.primary} />
              <Text style={styles.ghostTxt}>Upload</Text>
            </TouchableOpacity>
          )}
          <DownloadOnly><TouchableOpacity style={styles.ghostBtn} onPress={() => openUrl(dlUrl('report/export') + (gapSort !== 'none' ? `&gap_sort=${gapSort}` : ''))} testID="st-export">
            <Ionicons name="grid-outline" size={15} color={Colors.primary} />
            <Text style={styles.ghostTxt}>Export</Text>
          </TouchableOpacity></DownloadOnly>
          <TouchableOpacity
            style={[styles.alertBtn, alertsMode && styles.alertBtnActive]}
            onPress={() => { setAlertsMode((v) => !v); setCompareMode(false); }}
            testID="st-alerts-toggle"
          >
            <Ionicons name="warning-outline" size={15} color={alertsMode ? '#fff' : '#B45309'} />
            <Text style={[styles.alertBtnTxt, alertsMode && styles.alertBtnTxtActive]}>
              Alerts{alertCounts.total ? ` (${alertCounts.total})` : ''}
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.compareBtn, compareMode && styles.compareBtnActive]}
            onPress={() => { setCompareMode((v) => !v); setAlertsMode(false); }}
            testID="st-compare-toggle"
          >
            <Ionicons name="git-compare-outline" size={15} color={compareMode ? '#fff' : '#0D9488'} />
            <Text style={[styles.compareBtnTxt, compareMode && styles.compareBtnTxtActive]}>Compare</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.compareBtn, valueMode && { backgroundColor: '#4338CA', borderColor: '#4338CA' }]}
            onPress={() => { setValueMode((v) => !v); setAlertsMode(false); setCompareMode(false); setTrendMode(false); setHeatMode(false); }}
            testID="st-value-toggle"
          >
            <Ionicons name="cash-outline" size={15} color={valueMode ? '#fff' : '#4338CA'} />
            <Text style={[styles.compareBtnTxt, { color: valueMode ? '#fff' : '#4338CA' }]}>Value Turn</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.compareBtn, trendMode && { backgroundColor: '#7E22CE', borderColor: '#7E22CE' }]}
            onPress={() => { setTrendMode((v) => !v); setValueMode(false); setAlertsMode(false); setCompareMode(false); setHeatMode(false); }}
            testID="st-trend-toggle"
          >
            <Ionicons name="trending-up-outline" size={15} color={trendMode ? '#fff' : '#7E22CE'} />
            <Text style={[styles.compareBtnTxt, { color: trendMode ? '#fff' : '#7E22CE' }]}>Trends</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.compareBtn, heatMode && { backgroundColor: '#B42318', borderColor: '#B42318' }]}
            onPress={() => { setHeatMode((v) => !v); setValueMode(false); setTrendMode(false); setAlertsMode(false); setCompareMode(false); }}
            testID="st-heatmap-toggle"
          >
            <Ionicons name="grid-outline" size={15} color={heatMode ? '#fff' : '#B42318'} />
            <Text style={[styles.compareBtnTxt, { color: heatMode ? '#fff' : '#B42318' }]}>Heatmap</Text>
          </TouchableOpacity>
          {canSetGoals ? (
            <TouchableOpacity style={styles.goalsBtn} onPress={openGoals} testID="st-goals-btn">
              <Ionicons name="options-outline" size={15} color="#4338CA" />
              <Text style={styles.goalsBtnTxt}>Turn Goals</Text>
            </TouchableOpacity>
          ) : (
            <TouchableOpacity style={[styles.goalsBtn, { backgroundColor: '#F5F7FF', borderStyle: 'dashed' }]} onPress={askTargetsAccess} disabled={askingAccess} testID="st-targets-hint"
              accessibilityHint="Setting targets is a Permission Center grant — an admin ticks 'Set targets' under Stock Turn for you">
              <Ionicons name="lock-closed-outline" size={13} color="#4338CA" />
              <Text style={styles.goalsBtnTxt}>{askingAccess ? 'Asking…' : 'Targets view-only · Ask admin'}</Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Alert summary — dead / slow / overstock counts (once stock is uploaded) */}
        {data?.has_inventory && (
          <View style={styles.alertSummary} testID="st-alert-summary">
            <View style={[styles.alertCount, { backgroundColor: FLAG_META.dead.bg }]}>
              <Text style={[styles.alertCountTxt, { color: FLAG_META.dead.fg }]}>{alertCounts.dead} dead</Text>
            </View>
            <View style={[styles.alertCount, { backgroundColor: FLAG_META.slow.bg }]}>
              <Text style={[styles.alertCountTxt, { color: FLAG_META.slow.fg }]}>{alertCounts.slow} slow</Text>
            </View>
            <View style={[styles.alertCount, { backgroundColor: FLAG_META.overstock.bg }]}>
              <Text style={[styles.alertCountTxt, { color: FLAG_META.overstock.fg }]}>{alertCounts.over} overstocked</Text>
            </View>
            {alertsMode && (
              <View style={styles.slowChips}>
                <Text style={styles.slowLabel}>Slow = below ½ each category's turn goal</Text>
                <Text style={[styles.slowLabel, { marginLeft: 8 }]}>Overstock &gt;</Text>
                {OVER_OPTS.map((o) => (
                  <TouchableOpacity
                    key={o}
                    style={[styles.slowChip, overMargin === o && styles.slowChipActive]}
                    onPress={() => setOverMargin(o)}
                    testID={`st-over-${o}`}
                  >
                    <Text style={[styles.slowChipTxt, overMargin === o && styles.slowChipTxtActive]}>{o === 0 ? 'any' : `+${o}%`}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            )}
          </View>
        )}

        {uploadMsg ? <Text style={styles.uploadMsg} testID="st-upload-msg">{uploadMsg}</Text> : null}

        {/* pt.149 — Upload reminder: branches behind on daily-stock uploads */}
        {!valueMode && uploadStatus?.stale_count > 0 && (
          <View style={styles.uploadReminder} testID="st-upload-reminder">
            <Text style={styles.uploadReminderTitle}><Ionicons name="notifications" size={13} color="#B91C1C" /> Upload reminder — {uploadStatus.stale_count} branch{uploadStatus.stale_count === 1 ? '' : 'es'} behind</Text>
            <Text style={styles.uploadReminderSub}>No daily current-stock file in over {uploadStatus.stale_days} days. Nudge them so average-stock &amp; turn stay accurate.</Text>
            <View style={styles.uploadChipWrap}>
              {(uploadStatus.stale_branches || []).map((r: any) => (
                <View key={r.branch} style={styles.uploadChip} testID={`st-upload-stale-${r.branch}`}>
                  <Text style={styles.uploadChipTxt}>{r.branch} · {r.never ? 'never uploaded' : `${r.days_since}d ago`}</Text>
                </View>
              ))}
            </View>
          </View>
        )}

        {valueMode && <StockValueTurn eid={eid} fromISO={fromISO} toISO={toISO} branchFilter={branchFilter} />}
        {valueMode && renderScrapCard()}
        {trendMode && <MonthTrendView eid={eid} branchFilter={branchFilter} />}
        {heatMode && !loading && <GapHeatmap branches={branches} onCell={drillTo} />}

        {/* Branch filter */}
        {!trendMode && !heatMode && branches.length > 1 && (   /* pt.349 — store chips also filter the Value view + exports */
          <View style={styles.chipRow}>
            <TouchableOpacity style={[styles.bchip, branchFilter === 'all' && styles.bchipActive]} onPress={() => setBranchFilter('all')} testID="st-branch-all">
              <Text style={[styles.bchipTxt, branchFilter === 'all' && styles.bchipTxtActive]}>All Branches</Text>
            </TouchableOpacity>
            {branches.map((b) => (
              <TouchableOpacity key={b.branch} style={[styles.bchip, branchFilter === b.branch && styles.bchipActive]} onPress={() => setBranchFilter(b.branch)} testID={`st-branch-${b.branch}`}>
                <Text style={[styles.bchipTxt, branchFilter === b.branch && styles.bchipTxtActive]}>{b.branch}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {!valueMode && !trendMode && !heatMode && (loading ? (
          <>
            <StockTurnSkeleton />
            {slowHint && (
              <Text style={styles.slowHint} testID="st-slow-hint">
                Still crunching… the first open after an update can take up to a minute while the stock figures are recomputed — later opens are instant.
              </Text>
            )}
          </>
        ) : !data || branches.length === 0 ? (
          <View style={styles.center}><Text style={styles.empty} testID="st-empty">No sales data in this range for your branches.</Text></View>
        ) : (
          <>
            {!data.has_inventory && !data.has_daily_stock && (
              <View style={styles.banner} testID="st-no-stock-banner">
                <Ionicons name="information-circle-outline" size={18} color="#A16207" />
                <Text style={styles.bannerTxt}>No stock uploaded yet — stock-turn shows “—”. Upload a daily current-stock file (Value Turn view) or the Average Stock template.</Text>
              </View>
            )}
            {data.has_daily_stock && !data.has_inventory && (
              <View style={[styles.banner, { backgroundColor: '#EFF6FF', borderColor: '#BFDBFE' }]} testID="st-daily-stock-banner">
                <Ionicons name="information-circle-outline" size={18} color="#1E40AF" />
                <Text style={[styles.bannerTxt, { color: '#1E40AF' }]}>Category &amp; branch Average Stock is auto-filled from your daily current-stock uploads (÷ days uploaded). Diamond weight (carats) &amp; per-product detail still need the template.</Text>
              </View>
            )}
            {renderScrapCard()}
            {oldJewellery.length > 0 && (
              <View style={styles.oldCard} testID="st-old-jewellery">
                <TouchableOpacity style={styles.oldHead} onPress={() => setOldOpen((v) => !v)} testID="st-old-toggle">
                  <Ionicons name={oldOpen ? 'chevron-down' : 'chevron-forward'} size={16} color="#92400E" />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.oldTitle}>Old / Exchanged Jewellery</Text>
                    <Text style={styles.oldSub}>{oldJewellery.length} store{oldJewellery.length === 1 ? '' : 's'} · pulled out of Stock Turn (not sellable new stock)</Text>
                  </View>
                  {(() => { const st = oldJewellery.reduce((s: number, o: any) => s + (o.stale_count || 0), 0); return st > 0 ? (
                    <View style={styles.oldStaleBadge} testID="st-old-stale-badge"><Text style={styles.oldStaleBadgeTxt}>{st} held &gt;{oldStockDays}d</Text></View>
                  ) : null; })()}
                </TouchableOpacity>
                {oldOpen && oldJewellery.map((o: any) => (
                  <View key={o.branch} style={styles.oldBranch} testID={`st-old-branch-${o.branch}`}>
                    <View style={styles.oldBranchHeadRow}>
                      <Text style={[styles.oldBranchName, { flex: 1, marginBottom: 0 }]} numberOfLines={2}>{o.branch}<Text style={styles.oldBranchSub}>  · as of {o.date_display} · {(o.total_gross_wt || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g{o.total_value ? ` · AED ${Math.round(o.total_value).toLocaleString()}` : ''}{o.stale_count ? `  · ${o.stale_count} stale` : ''}</Text></Text>
                      {o.stale_count > 0 && (
                        <TouchableOpacity
                          style={[styles.nudgeBtn, nudging === o.branch && { opacity: 0.6 }]}
                          onPress={() => nudgeManager(o.branch)}
                          disabled={!!nudging}
                          testID={`st-nudge-${o.branch}`}
                        >
                          {nudging === o.branch
                            ? <ActivityIndicator size="small" color="#fff" />
                            : <Ionicons name="logo-whatsapp" size={13} color="#fff" />}
                          <Text style={styles.nudgeBtnTxt}>{nudging === o.branch ? 'Sending…' : 'Nudge manager'}</Text>
                        </TouchableOpacity>
                      )}
                    </View>
                    {(o.items || []).map((it: any, i: number) => (
                      <View key={it.product + i} style={[styles.oldItemRow, it.stale && styles.oldItemRowStale]}>
                        <Text style={styles.oldItemProd} numberOfLines={1}>{it.product}</Text>
                        <Text style={[styles.oldItemAge, it.stale && styles.oldItemAgeStale]}>{it.age_days != null ? `${it.age_days}d${it.stale ? ' ⚠' : ''}` : '—'}</Text>
                        <Text style={styles.oldItemWt}>{(it.gross_wt || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g</Text>
                        <Text style={styles.oldItemVal}>{it.value ? `AED ${Math.round(it.value).toLocaleString()}` : '—'}</Text>
                      </View>
                    ))}
                  </View>
                ))}
              </View>
            )}
            {compareMode ? (
              compareData.categoryList.length === 0 ? (
                <View style={styles.center}><Text style={styles.empty} testID="st-compare-empty">No data to compare.</Text></View>
              ) : (
                <>
                  <View style={styles.chipRow}>
                    {compareData.categoryList.map((cat) => (
                      <TouchableOpacity
                        key={cat}
                        style={[styles.cmpCatChip, compareData.activeCat === cat && styles.cmpCatChipActive]}
                        onPress={() => setCompareCategory(cat)}
                        testID={`st-cmp-cat-${cat}`}
                      >
                        <Text style={[styles.cmpCatChipTxt, compareData.activeCat === cat && styles.cmpCatChipTxtActive]}>{cat}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                  <View style={styles.cmpTopRow}>
                    <Text style={styles.cmpHint}>Turn of {compareData.activeCat} across your branches — spot where stock is mis-allocated.</Text>
                    <DownloadOnly><TouchableOpacity
                      style={styles.ghostBtn}
                      onPress={() => openUrl(`${dlUrl('compare/export')}&category=${encodeURIComponent(compareData.activeCat)}&unit=${unit}`)}
                      testID="st-compare-export"
                    >
                      <Ionicons name="grid-outline" size={15} color={Colors.primary} />
                      <Text style={styles.ghostTxt}>Export</Text>
                    </TouchableOpacity></DownloadOnly>
                  </View>
                  <ScrollView horizontal showsHorizontalScrollIndicator style={styles.cmpWrap} testID="st-compare-table">
                    <View>
                      <View style={styles.cmpHeadRow}>
                        <Text style={[styles.cmpHcell, styles.cmpBranchCol]}>BRANCH</Text>
                        {compareData.purities.map((pu) => (
                          <Text key={pu} style={[styles.cmpHcell, styles.cmpValCol]}>{pu}</Text>
                        ))}
                        <Text style={[styles.cmpHcell, styles.cmpValCol]}>TOTAL</Text>
                      </View>
                      {compareData.rows.map((row) => (
                        <View key={row.branch} style={styles.cmpRow} testID={`st-cmp-row-${row.branch}`}>
                          <Text style={[styles.cmpBranchCell, styles.cmpBranchCol]} numberOfLines={1}>{row.branch}</Text>
                          {compareData.purities.map((pu) => {
                            const cell = row.cells[pu];
                            const cc = turnColor(cell.turn, groupGoal(compareCategory));
                            return (
                              <View key={pu} style={[styles.cmpCell, styles.cmpValCol, { backgroundColor: cc.bg }]}>
                                <Text style={[styles.cmpTurn, { color: cc.fg }]}>{fmtTurn(cell.turn)}</Text>
                              </View>
                            );
                          })}
                          <View style={[styles.cmpCell, styles.cmpValCol, { backgroundColor: turnColor(row.total.turn, groupGoal(compareCategory)).bg }]}>
                            <Text style={[styles.cmpTurn, { color: turnColor(row.total.turn, groupGoal(compareCategory)).fg, fontWeight: '900' }]}>{fmtTurn(row.total.turn)}</Text>
                          </View>
                        </View>
                      ))}
                    </View>
                  </ScrollView>
                </>
              )
            ) : alertsMode ? (
              <View style={styles.alertsWrap}>
                {purityAudit.length > 0 && (
                  <View style={styles.paCard} testID="st-purity-audit">
                    <View style={styles.paHead}>
                      <Ionicons name="warning-outline" size={16} color="#991B1B" />
                      <Text style={styles.paTitle}>Data Quality — Purity mismatches</Text>
                      <View style={styles.paBadge}><Text style={styles.paBadgeTxt}>{purityAudit.length}</Text></View>
                    </View>
                    <Text style={styles.paSub}>Typed karat ≠ product name — {erpHasLink ? 'tap a row, then an invoice to open it in your ERP' : 'tap a row to see the exact invoices to fix at source'}.</Text>
                    {purityAudit.slice(0, 25).map((m: any, i: number) => {
                      const open = !!expandedPa[i];
                      const invs = (m.invoices || []);
                      return (
                        <View key={m.product + m.branch + i}>
                          <TouchableOpacity style={styles.paRow} onPress={() => setExpandedPa((p) => ({ ...p, [i]: !open }))} testID={`st-purity-row-${i}`}>
                            <Ionicons name={open ? 'chevron-down' : 'chevron-forward'} size={13} color="#B91C1C" style={{ marginRight: 4 }} />
                            <View style={{ flex: 1 }}>
                              <Text style={styles.paProd} numberOfLines={1}>{m.product}</Text>
                              <Text style={styles.paMeta}>{m.branch} · {m.category} · {m.source} ×{m.count}</Text>
                            </View>
                            <Text style={styles.paKarat}>{m.name_karat}</Text>
                            <Ionicons name="arrow-forward" size={12} color="#94A3B8" style={{ marginHorizontal: 4 }} />
                            <Text style={styles.paTyped}>{m.typed_purity}</Text>
                          </TouchableOpacity>
                          {open && (
                            <View style={styles.paDetail} testID={`st-purity-det-${i}`}>
                              {m.source === 'sales' && invs.length > 0 ? (
                                invs.map((v: any, j: number) => (
                                  <View key={(v.invoice_no || '') + j} style={styles.paInvRow}>
                                    {v.invoice_no ? (
                                      erpHasLink ? (
                                        <TouchableOpacity onPress={() => openErpInvoice(v.invoice_no)} testID={`st-erp-link-${i}-${j}`} style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }}>
                                          <Text style={styles.paInvLink}>{v.invoice_no}</Text>
                                          <Ionicons name="open-outline" size={11} color="#1D4ED8" />
                                        </TouchableOpacity>
                                      ) : (
                                        <Text style={styles.paInvNo}>{v.invoice_no}</Text>
                                      )
                                    ) : (
                                      <Text style={styles.paInvMuted}>—</Text>
                                    )}
                                    <Text style={styles.paInvMeta} numberOfLines={1}>{v.date_display || ''}{v.sales_person ? ` · ${v.sales_person}` : ''}{v.barcode ? ` · ${v.barcode}` : ''}</Text>
                                  </View>
                                ))
                              ) : invs.length > 0 ? (
                                <Text style={styles.paInvMeta}>Seen in stock snapshots on: {invs.map((v: any) => v.date_display).filter(Boolean).join(', ')}</Text>
                              ) : (
                                <Text style={styles.paInvMuted}>No source rows captured.</Text>
                              )}
                            </View>
                          )}
                        </View>
                      );
                    })}
                  </View>
                )}
                {flagged.length === 0 ? (
                  purityAudit.length === 0 ? (
                    <View style={styles.center}><Text style={styles.empty} testID="st-alerts-empty">No stock alerts — nothing dead, slow, or overstocked in range. Upload Average Stock to enable alerts.</Text></View>
                  ) : null
                ) : (
                  flagged.map((r, i) => {
                    const u = catUnit(r.category);
                    const sold = unit === 'wt' ? fmtW(r.p.sales_wt, u) : `${r.p.sales_pcs.toLocaleString()} pcs`;
                    const avg = unit === 'wt' ? fmtW(r.p.avg_stock_wt, u) : `${r.p.avg_stock_pcs.toLocaleString()} pcs`;
                    const turn = unit === 'wt' ? r.p.stock_turn_wt : r.p.stock_turn_pcs;
                    return (
                      <View key={r.branch + r.category + r.p.product + i} style={styles.alertRow} testID={`st-alert-${i}`}>
                        <View style={{ flex: 1 }}>
                          <View style={styles.alertBadges}>
                            {r.flags.map((f) => (
                              <View key={f} style={[styles.flagBadge, { backgroundColor: FLAG_META[f].bg }]}>
                                <Text style={[styles.flagBadgeTxt, { color: FLAG_META[f].fg }]}>{FLAG_META[f].label}</Text>
                              </View>
                            ))}
                          </View>
                          <Text style={styles.alertProd} numberOfLines={2}>{r.p.product}</Text>
                          <Text style={styles.alertSub}>{r.branch} · {r.category} · {r.purity} · sold {sold} · avg {avg}</Text>
                        </View>
                        <Text style={[styles.alertTurn, { color: turnColor(turn, groupGoal(r.category)).fg }]}>{fmtTurn(turn)}</Text>
                      </View>
                    );
                  })
                )}
              </View>
            ) : shownBranches.map((b) => (
              <View
                key={b.branch}
                style={styles.branchCard}
                testID={`st-branch-card-${b.branch}`}
                onLayout={(e) => {
                  if (pendingScroll.current === b.branch) {
                    pendingScroll.current = null;
                    const y = Math.max(0, e.nativeEvent.layout.y - 8);
                    setTimeout(() => scrollRef.current?.scrollTo({ y, animated: true }), 50);
                  }
                }}
              >
                <View style={styles.branchHead}>
                  <Text style={styles.branchName}>{b.branch}</Text>
                  {unit === 'wt' ? (
                    <View style={styles.branchPills}>
                      <View style={[styles.turnPill, { backgroundColor: turnColor(b.stock_turn_wt, goals.jewellery_turn).bg }]}>
                        <Text style={[styles.turnPillTxt, { color: turnColor(b.stock_turn_wt, goals.jewellery_turn).fg }]}>g {fmtTurn(b.stock_turn_wt)}</Text>
                      </View>
                      {b.has_stone && (
                        <View style={[styles.turnPill, { backgroundColor: turnColor(b.stock_turn_wt_stone ?? null, goals.diamond_turn).bg }]}>
                          <Text style={[styles.turnPillTxt, { color: turnColor(b.stock_turn_wt_stone ?? null, goals.diamond_turn).fg }]}>ct {fmtTurn(b.stock_turn_wt_stone ?? null)}</Text>
                        </View>
                      )}
                    </View>
                  ) : (
                    <View style={[styles.turnPill, { backgroundColor: turnColor(b.stock_turn_pcs, goals.jewellery_turn).bg }]}>
                      <Text style={[styles.turnPillTxt, { color: turnColor(b.stock_turn_pcs, goals.jewellery_turn).fg }]}>Turn {fmtTurn(b.stock_turn_pcs)}</Text>
                    </View>
                  )}
                </View>
                <Text style={styles.branchSub}>{unit === 'wt' ? `${fmtWt(b.sales_wt)}${b.has_stone ? ` · ${(b.sales_wt_stone || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} ct` : ''}` : `${b.sales_pcs.toLocaleString()} pcs`} sold · {b.categories.length} categories</Text>

                {b.categories.map((c) => {
                  const key = `${b.branch}::${c.category}`;
                  const open = !!expanded[key];
                  const tc = turnColor(unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs, groupGoal(c.category));
                  const pv = prevTurn[key];
                  const ti = trendInfo(unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs, pv ? (unit === 'wt' ? pv.wt : pv.pcs) : null);
                  const bnote = c.category === BULLION_CAT ? bullionNote(c, unit) : null;
                  const dnote = diamondNote(c);
                  return (
                    <View key={key} style={styles.catCard}>
                      <TouchableOpacity style={styles.catHead} onPress={() => setExpanded((p) => ({ ...p, [key]: !open }))} testID={`st-cat-${b.branch}-${c.category}`}>
                        <Ionicons name={open ? 'chevron-down' : 'chevron-forward'} size={16} color="#64748B" />
                        <View style={{ flex: 1 }}>
                          <View style={styles.catNameRow}>
                            <Text style={styles.catName}>{c.category}</Text>
                            {c.category === BULLION_CAT && (
                              <View style={styles.bullionTag} testID={`st-bullion-${b.branch}-${c.category}`}>
                                <Ionicons name="ellipse" size={7} color="#92400E" />
                                <Text style={styles.bullionTagTxt}>BULLION</Text>
                              </View>
                            )}
                          </View>
                          <Text style={styles.catSub}>{unit === 'wt' ? `${fmtW(c.sales_wt, c.unit)} · ${(c.sales_pcs || 0).toLocaleString()} pc${c.sales_pcs === 1 ? '' : 's'} sold` : `${c.sales_pcs.toLocaleString()} pcs sold`} · {c.purity_count} purities · {c.product_count} product type{c.product_count === 1 ? '' : 's'}{c.is_value_cat ? ` · Stock ${fmtAED(c.avg_stock_cost)}` : ''}</Text>
                        </View>
                        {ti && (
                          <View style={styles.trendChip} testID={`st-trend-${b.branch}-${c.category}`}>
                            <Ionicons name={ti.icon} size={11} color={ti.color} />
                            <Text style={[styles.trendTxt, { color: ti.color }]}>{ti.text}</Text>
                          </View>
                        )}
                        <View style={[styles.turnPillSm, { backgroundColor: tc.bg }]}>
                          <Text style={[styles.turnPillTxtSm, { color: tc.fg }]}>{fmtTurn(unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs)}</Text>
                        </View>
                        {c.is_value_cat && (
                          <View style={styles.stValChip} testID={`st-cat-valueturn-${b.branch}-${c.category}`}>
                            <Text style={styles.stValChipTxt}>{fmtTurn(c.value_turn ?? null)} val</Text>
                          </View>
                        )}
                      </TouchableOpacity>

                      <RollupStrip row={c} cunit={c.unit} unit={unit} testID={`st-cat-rollup-${b.branch}-${c.category}`} />
                      <ReorderActions branch={b.branch} row={c} unit={unit} goal={groupGoal(c.category)} fromISO={fromISO} toISO={toISO} hold={reorder.holdFor(b.branch, c.category)} canManage={reorder.canManage} onChanged={reorder.reload} />

                      {bnote && (
                        <View style={[styles.bullionNote, { borderLeftColor: bnote.color }]} testID={`st-bullion-note-${b.branch}`}>
                          <Ionicons name="sparkles-outline" size={12} color={bnote.color} />
                          <Text style={[styles.bullionNoteTxt, { color: bnote.color }]}>{bnote.text}</Text>
                        </View>
                      )}

                      {dnote && (
                        <View style={[styles.bullionNote, { borderLeftColor: '#7C3AED', backgroundColor: '#F5F3FF' }]} testID={`st-diamond-note-${b.branch}`}>
                          <Ionicons name="diamond-outline" size={12} color="#7C3AED" />
                          <Text style={[styles.bullionNoteTxt, { color: '#6D28D9' }]}>{dnote}</Text>
                        </View>
                      )}

                      {open && (c.purities || []).map((pu) => {
                        const pkey = `${b.branch}::${c.category}::${pu.purity}`;
                        const popen = !!expandedPurity[pkey];
                        const putc = turnColor(unit === 'wt' ? pu.stock_turn_wt : pu.stock_turn_pcs, groupGoal(c.category));
                        return (
                          <View key={pkey} style={styles.purCard}>
                            <TouchableOpacity style={[styles.purHead, { backgroundColor: putc.bg, borderLeftWidth: 4, borderLeftColor: putc.fg }]} onPress={() => setExpandedPurity((p) => ({ ...p, [pkey]: !popen }))} testID={`st-purity-${b.branch}-${c.category}-${pu.purity}`}>
                              <Ionicons name={popen ? 'chevron-down' : 'chevron-forward'} size={14} color={putc.fg} />
                              <Text style={[styles.purName, { color: putc.fg }]}>{pu.purity}</Text>
                              <Text style={styles.purSub}>{unit === 'wt' ? `${fmtW(pu.sales_wt, c.unit)} · ${(pu.sales_pcs || 0).toLocaleString()} pc${pu.sales_pcs === 1 ? '' : 's'} sold` : `${pu.sales_pcs.toLocaleString()} pcs sold`} · {pu.product_count} product type{pu.product_count === 1 ? '' : 's'}{pu.is_value_cat ? ` · Stock ${fmtAED(pu.avg_stock_cost)}` : ''}</Text>
                              <View style={{ flex: 1 }} />
                              <View style={[styles.turnPillSm, { backgroundColor: putc.bg }]}>
                                <Text style={[styles.turnPillTxtSm, { color: putc.fg }]}>{fmtTurn(unit === 'wt' ? pu.stock_turn_wt : pu.stock_turn_pcs)}</Text>
                              </View>
                              {pu.is_value_cat && (
                                <View style={styles.stValChip}>
                                  <Text style={styles.stValChipTxt}>{fmtTurn(pu.value_turn ?? null)} val</Text>
                                </View>
                              )}
                            </TouchableOpacity>
                            <RollupStrip row={pu} cunit={c.unit} unit={unit} testID={`st-purity-rollup-${b.branch}-${c.category}-${pu.purity}`} />
                            {popen && (
                              <View style={styles.prodWrap}>
                                <View style={styles.prodHeadRow}>
                                  <Text style={[styles.prodH, { flex: 1.6 }]}>PRODUCT</Text>
                                  <Text style={[styles.prodH, styles.rt]}>{unit === 'wt' ? `SOLD (${c.unit === 'ct' ? 'ct' : 'g'})` : 'SOLD (pcs)'}</Text>
                                  <Text style={[styles.prodH, styles.rt]}>CLOSING</Text>
                                  <Text style={[styles.prodH, styles.rt]}>AVG STK</Text>
                                  <Text style={[styles.prodH, styles.rt]}>PROPOSAL</Text>
                                  <TouchableOpacity
                                    style={{ flex: 1, alignItems: 'flex-end' }}
                                    onPress={() => setGapSort((g) => (g === 'none' ? 'over' : g === 'over' ? 'short' : 'none'))}
                                    testID="st-gap-sort" accessibilityLabel={`Sort by GAP %: ${gapSort}`} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}>
                                    <Text style={[styles.prodH, styles.rt, gapSort !== 'none' && { color: '#4338CA' }]}>
                                      {gapSort === 'over' ? 'GAP % ▲' : gapSort === 'short' ? 'GAP % ▼' : 'GAP % ⇅'}
                                    </Text>
                                  </TouchableOpacity>
                                  <Text style={[styles.prodH, styles.rt]}>TURN</Text>
                                </View>
                                {gapSort !== 'none' && (
                                  <Text style={styles.gapSortHint} testID="st-gap-sort-hint">
                                    {gapSort === 'over' ? 'Most overstocked first (avg above proposal) · tap again for short-first' : 'Most short first (avg below proposal) · tap again to reset'}
                                  </Text>
                                )}
                                {sortByGap(pu.products, unit, gapSort).map(([p, i]) => {
                                  const ptc = turnColor(unit === 'wt' ? p.stock_turn_wt : p.stock_turn_pcs, groupGoal(c.category));
                                  const sold = unit === 'wt' ? fmtW(p.sales_wt, c.unit) : `${p.sales_pcs.toLocaleString()}`;
                                  const avg = unit === 'wt' ? fmtW(p.avg_stock_wt, c.unit) : `${p.avg_stock_pcs.toLocaleString()}`;
                                  const closing = !p.closing_date ? '—' : (unit === 'wt' ? fmtW(p.closing_stock_wt || 0, c.unit) : `${Number(p.closing_stock_pcs || 0).toLocaleString()}`);
                                  const prop = unit === 'wt' ? fmtW(p.proposal_stock_wt, c.unit) : `${p.proposal_stock_pcs.toLocaleString()}`;
                                  // GAP % = how far avg stock sits from the proposal, as % of proposal.
                                  // + (▼) = avg is BELOW proposal (short); − (▲) = avg is ABOVE proposal (over).
                                  const propNum = unit === 'wt' ? p.proposal_stock_wt : p.proposal_stock_pcs;
                                  const avgNum = unit === 'wt' ? p.avg_stock_wt : p.avg_stock_pcs;
                                  const gapPct = propNum > 0 ? ((propNum - avgNum) / propNum) * 100 : null;
                                  const gapColor = gapPct === null ? '#94A3B8' : (gapPct <= -5 ? '#B42318' : (gapPct >= 5 ? '#C2620E' : '#64748B'));
                                  const gapTxt = gapPct === null ? '—' : `${gapPct >= 0 ? '▼' : '▲'} ${Math.abs(Math.round(gapPct))}%`;
                                  return (
                                    <View key={p.product + i} testID={`st-prod-${b.branch}-${c.category}-${pu.purity}-${i}`}>
                                      <View style={styles.prodRow}>
                                        <Text style={[styles.prodTxt, { flex: 1.6 }]} numberOfLines={2}>{p.product}</Text>
                                        <Text style={[styles.prodTxt, styles.rt]}>{sold}</Text>
                                        <Text style={[styles.prodTxt, styles.rt]} testID={`st-closing-${b.branch}-${c.category}-${pu.purity}-${i}`}>{closing}</Text>
                                        <Text style={[styles.prodTxt, styles.rt]}>{avg}</Text>
                                        <Text style={[styles.prodTxt, styles.rt]}>{prop}</Text>
                                        <Text style={[styles.prodTxt, styles.rt, { color: gapColor, fontWeight: '700' }]} testID={`st-gap-${b.branch}-${c.category}-${pu.purity}-${i}`}>{gapTxt}</Text>
                                        <Text style={[styles.prodTurn, styles.rt, { color: ptc.fg }]}>{fmtTurn(unit === 'wt' ? p.stock_turn_wt : p.stock_turn_pcs)}</Text>
                                      </View>
                                      {p.is_value_cat && (
                                        <View style={styles.stValSub} testID={`st-prod-value-${b.branch}-${c.category}-${pu.purity}-${i}`}>
                                          <Ionicons name="cash-outline" size={11} color="#7C3AED" />
                                          <Text style={styles.stValSubTxt}>
                                            Sold {fmtAED(p.sold_cost)} · Avg stock {fmtAED(p.avg_stock_cost)} · <Text style={styles.stValSubTurn}>{fmtTurn(p.value_turn ?? null)} value turn</Text>
                                          </Text>
                                        </View>
                                      )}
                                    </View>
                                  );
                                })}
                              </View>
                            )}
                          </View>
                        );
                      })}
                    </View>
                  );
                })}
              </View>
            ))}
            <View style={{ height: 40 }} />
          </>
        ))}
      </ScrollView>
      )}

      {/* pt.106 — Turn Goals editor (admin only) */}
      <Modal visible={goalsOpen} transparent animationType="fade" onRequestClose={() => setGoalsOpen(false)}>
        <View style={styles.goalsOverlay}>
          <View style={styles.goalsSheet} testID="st-goals-modal">
            <View style={styles.goalsHeadRow}>
              <Text style={styles.goalsTitle}>Turn Goals</Text>
              <TouchableOpacity onPress={() => setGoalsOpen(false)} testID="st-goals-close">
                <Ionicons name="close" size={22} color="#64748B" />
              </TouchableOpacity>
            </View>
            <Text style={styles.goalsHint}>Healthy-turn targets per line. They drive the colour bands, alerts and template prefill. Diamonds move slower than gold; coins faster.</Text>

            <View style={styles.goalField}>
              <Text style={styles.goalLabel}>GOLD / OTHER JEWELLERY (×)</Text>
              <TextInput style={styles.goalInput} value={goalDraft.jewellery} onChangeText={(t) => setGoalDraft((g) => ({ ...g, jewellery: t }))} keyboardType="decimal-pad" placeholder="4" testID="st-goal-jewellery" />
            </View>
            <View style={styles.goalField}>
              <Text style={styles.goalLabel}>GOLD COINS & BARS (×)</Text>
              <TextInput style={styles.goalInput} value={goalDraft.coins} onChangeText={(t) => setGoalDraft((g) => ({ ...g, coins: t }))} keyboardType="decimal-pad" placeholder="6" testID="st-goal-coins" />
            </View>
            <View style={styles.goalField}>
              <Text style={styles.goalLabel}>DIAMOND JEWELLERY (×)</Text>
              <TextInput style={styles.goalInput} value={goalDraft.diamond} onChangeText={(t) => setGoalDraft((g) => ({ ...g, diamond: t }))} keyboardType="decimal-pad" placeholder="2" testID="st-goal-diamond" />
            </View>
            <View style={styles.goalField}>
              <Text style={styles.goalLabel}>DIAMOND VALUE (AED / carat)</Text>
              <TextInput style={styles.goalInput} value={goalDraft.diaRate} onChangeText={(t) => setGoalDraft((g) => ({ ...g, diaRate: t }))} keyboardType="decimal-pad" placeholder={`Auto: ${(data?.diamond_aed_per_ct_auto || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`} testID="st-goal-diarate" />
              <Text style={styles.goalSubHint}>Leave blank (or 0) to auto-derive from sales history{data?.diamond_aed_per_ct_auto ? ` (currently ≈ AED ${(data.diamond_aed_per_ct_auto).toLocaleString(undefined, { maximumFractionDigits: 0 })}/ct)` : ''}.</Text>
            </View>

            <TouchableOpacity style={[styles.goalSave, savingGoals && { opacity: 0.6 }]} onPress={saveGoals} disabled={savingGoals} testID="st-goals-save">
              {savingGoals ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={18} color="#fff" />}
              <Text style={styles.goalSaveTxt}>{savingGoals ? 'Saving…' : 'Save goals'}</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* pt.200 — Scrap "Send All": WhatsApp opens one chat at a time */}
      <Modal visible={sendAllOpen} transparent animationType="fade" onRequestClose={() => setSendAllOpen(false)}>
        <View style={styles.goalsOverlay}>
          <View style={styles.sendAllSheet} testID="st-sendall-modal">
            <View style={styles.goalsHeadRow}>
              <Text style={styles.sendAllTitle}><Ionicons name="logo-whatsapp" size={15} color="#166534" /> Send Old-Gold to {scrapWa.length} store{scrapWa.length === 1 ? '' : 's'}</Text>
              <TouchableOpacity onPress={() => setSendAllOpen(false)} testID="st-sendall-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
            </View>
            <Text style={styles.goalsHint}>WhatsApp opens one chat at a time — tap Send for each store to push it for melting.</Text>
            <ScrollView style={{ maxHeight: 380 }}>
              {scrapWa.map((s: any) => (
                <View key={s.branch} style={styles.sendAllRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.sendAllBranch}>{s.branch}{s.growing ? '  ↑' : ''}</Text>
                    <Text style={styles.sendAllMeta} numberOfLines={1}>{(s.gross_wt || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g · {Math.round(s.qty || 0)} pcs · {s.has_phone ? `${s.contact_role || 'Contact'}${s.contact_name ? ` ${s.contact_name}` : ''}` : 'no number — pick a contact'}</Text>
                  </View>
                  <TouchableOpacity style={styles.scrapWaBtn} onPress={() => openScrapWa(s.branch)} testID={`st-sendall-item-${s.branch}`}>
                    <Ionicons name="logo-whatsapp" size={13} color="#fff" /><Text style={styles.scrapWaTxt}>Send</Text>
                  </TouchableOpacity>
                </View>
              ))}
              {scrapWa.length === 0 && <Text style={styles.scrapNoNum}>No stores with old gold right now.</Text>}
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* pt.217 — Store WhatsApp Numbers (admin): set/override each store's scrap alert number */}
      <Modal visible={numbersModal} transparent animationType="fade" onRequestClose={() => setNumbersModal(false)}>
        <View style={styles.goalsOverlay}>
          <View style={styles.sendAllSheet} testID="st-numbers-modal">
            <View style={styles.goalsHeadRow}>
              <Text style={styles.sendAllTitle}><Ionicons name="logo-whatsapp" size={15} color="#166534" /> Store WhatsApp Numbers</Text>
              <TouchableOpacity onPress={() => setNumbersModal(false)} testID="st-numbers-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
            </View>
            <Text style={styles.goalsHint}>The number each store gets its Old-Gold alert on. Leave blank to use the branch Manager's number.</Text>
            {numbersLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ marginVertical: 24 }} />
            ) : (
              <>
                <ScrollView style={{ maxHeight: 400 }}>
                  {numberBranches.map((b) => (
                    <View key={b} style={styles.rateRow}>
                      <View style={{ flex: 1 }}><Text style={styles.rateBranch}>{b}</Text></View>
                      <TextInput
                        style={styles.numInput}
                        keyboardType="phone-pad"
                        value={numberDraft[b] ?? ''}
                        onChangeText={(t) => setNumberDraft((p) => ({ ...p, [b]: t }))}
                        placeholder="+9715XXXXXXXX"
                        placeholderTextColor="#94A3B8"
                        testID={`st-number-input-${b}`}
                      />
                    </View>
                  ))}
                  {numberBranches.length === 0 && <Text style={styles.scrapNoNum}>No branches found.</Text>}
                </ScrollView>
                <TouchableOpacity style={styles.goalSaveBtn} onPress={saveNumbers} disabled={savingNumbers} testID="st-numbers-save">
                  {savingNumbers ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={18} color="#fff" />}
                  <Text style={styles.goalSaveTxt}>{savingNumbers ? 'Saving…' : 'Save numbers'}</Text>
                </TouchableOpacity>
              </>
            )}
          </View>
        </View>
      </Modal>

      {/* pt.212 — Set 24K gold rates (default + per-store) · pt.213 — with change log */}
      <Modal visible={rateModal} transparent animationType="fade" onRequestClose={() => setRateModal(false)}>
        <View style={styles.goalsOverlay}>
          <View style={styles.sendAllSheet} testID="st-rate-modal">
            <View style={styles.goalsHeadRow}>
              <Text style={styles.sendAllTitle}><Ionicons name="pricetag" size={15} color="#B45309" /> {rateLogOpen ? '24K rate change log' : 'Set 24K gold rate (AED/g)'}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <TouchableOpacity onPress={() => (rateLogOpen ? setRateLogOpen(false) : openRateLog())} testID="st-rate-log-toggle">
                  <Text style={styles.rateLogLink}>{rateLogOpen ? '‹ Rates' : 'Change log'}</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={() => { setRateModal(false); setRateLogOpen(false); }} testID="st-rate-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
              </View>
            </View>
            {rateLogOpen ? (
              <ScrollView style={{ maxHeight: 420 }} testID="st-rate-log-list">
                {rateLog.length === 0 ? (
                  <Text style={styles.rateMeta}>No rate changes logged yet.</Text>
                ) : rateLog.map((h: any) => (
                  <View key={h.id} style={styles.rateLogRow} testID={`st-rate-log-row-${h.id}`}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rateBranch}>{h.scope === 'branch' ? h.branch : 'Default (all stores)'}</Text>
                      <Text style={styles.rateMeta}>{h.updated_by_name || h.updated_by} · {isoToDisplayDate(String(h.updated_at).slice(0, 10))} {String(h.updated_at).slice(11, 16)}</Text>
                    </View>
                    <Text style={styles.rateLogChange}>
                      {h.prev_rate_24k_aed_per_g ? `AED ${Number(h.prev_rate_24k_aed_per_g).toLocaleString()}` : '—'} → <Text style={{ color: '#B45309', fontWeight: '800' }}>{h.rate_24k_aed_per_g ? `AED ${Number(h.rate_24k_aed_per_g).toLocaleString()}` : 'cleared'}</Text>/g
                    </Text>
                  </View>
                ))}
              </ScrollView>
            ) : (
            <>
            <Text style={styles.goalsHint}>The default is used for every store; enter a store rate to override it (blank = use default). Values scrap fine-gold in AED.</Text>
            <ScrollView style={{ maxHeight: 400 }}>
              <View style={styles.rateRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.rateBranch}>Default (all stores)</Text>
                  {!!scrapGlobalUpd.at && <Text style={styles.rateMeta}>upd {isoToDisplayDate(String(scrapGlobalUpd.at).slice(0, 10))}{scrapGlobalUpd.by ? ` · ${scrapGlobalUpd.by}` : ''}</Text>}
                </View>
                <TextInput
                  style={styles.rateInput}
                  keyboardType="numeric"
                  value={rateDraft.__global__ ?? ''}
                  onChangeText={(t) => setRateDraft((p) => ({ ...p, __global__: t }))}
                  placeholder="e.g. 250"
                  placeholderTextColor="#94A3B8"
                  testID="st-rate-input-global"
                />
              </View>
              {scrapLatest.map((r: any) => {
                const ov = scrapRateBy[r.branch];
                return (
                  <View key={r.branch} style={styles.rateRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rateBranch}>{r.branch}</Text>
                      <Text style={styles.rateMeta}>
                        eff AED {(r.gold_rate_used || scrapGlobalRate || 0).toLocaleString()}/g · {r.gold_rate_source === 'branch' ? 'store' : (r.gold_rate_source === 'global' ? 'default' : 'not set')}
                        {ov?.updated_at ? ` · upd ${isoToDisplayDate(String(ov.updated_at).slice(0, 10))}` : ''}
                      </Text>
                    </View>
                    <TextInput
                      style={styles.rateInput}
                      keyboardType="numeric"
                      value={rateDraft[r.branch] ?? ''}
                      onChangeText={(t) => setRateDraft((p) => ({ ...p, [r.branch]: t }))}
                      placeholder={scrapGlobalRate ? String(scrapGlobalRate) : 'default'}
                      placeholderTextColor="#94A3B8"
                      testID={`st-rate-input-${r.branch}`}
                    />
                  </View>
                );
              })}
            </ScrollView>
            <TouchableOpacity style={styles.goalSaveBtn} onPress={saveGoldRates} disabled={savingRate} testID="st-rate-save">
              {savingRate ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={18} color="#fff" />}
              <Text style={styles.goalSaveTxt}>{savingRate ? 'Saving…' : 'Save rates'}</Text>
            </TouchableOpacity>
            </>
            )}
          </View>
        </View>
      </Modal>

      {/* pt.201 — Old-Gold Clear History log with restore */}
      <Modal visible={historyOpen} transparent animationType="fade" onRequestClose={() => setHistoryOpen(false)}>
        <View style={styles.goalsOverlay}>
          <View style={styles.sendAllSheet} testID="st-history-modal">
            <View style={styles.goalsHeadRow}>
              <Text style={styles.sendAllTitle}><Ionicons name="time-outline" size={15} color="#9A3412" /> Old-Gold Clear Log</Text>
              <TouchableOpacity onPress={() => setHistoryOpen(false)} testID="st-history-close"><Ionicons name="close" size={22} color="#64748B" /></TouchableOpacity>
            </View>
            <Text style={styles.goalsHint}>Who cleared which store's old-gold, and when. Restore re-inserts the exact cleared records.</Text>
            <View style={styles.histFilters}>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 6 }}>
                <TouchableOpacity style={[styles.histChip, historyBranch === '' && styles.histChipOn]} onPress={() => { setHistoryBranch(''); openHistory({ branch: '' }); }} testID="st-history-branch-all">
                  <Text style={[styles.histChipTxt, historyBranch === '' && styles.histChipTxtOn]}>All stores</Text>
                </TouchableOpacity>
                {historyAllBranches.map((b) => (
                  <TouchableOpacity key={b} style={[styles.histChip, historyBranch === b && styles.histChipOn]} onPress={() => { setHistoryBranch(b); openHistory({ branch: b }); }} testID={`st-history-branch-${b}`}>
                    <Text style={[styles.histChipTxt, historyBranch === b && styles.histChipTxtOn]}>{b}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                {([['all', 'All time'], ['7', '7 days'], ['30', '30 days'], ['month', 'This month']] as const).map(([k, lbl]) => (
                  <TouchableOpacity key={k} style={[styles.histChip, historyRange === k && styles.histChipOn]} onPress={() => { setHistoryRange(k as any); openHistory({ range: k as any }); }} testID={`st-history-range-${k}`}>
                    <Text style={[styles.histChipTxt, historyRange === k && styles.histChipTxtOn]}>{lbl}</Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
            </View>
            {historyLoading ? (
              <ActivityIndicator color={Colors.primary} style={{ marginVertical: 24 }} />
            ) : (
              <ScrollView style={{ maxHeight: 400 }}>
                {historyRows.map((h: any) => (
                  <View key={h.id} style={styles.histRow} testID={`st-history-row-${h.id}`}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.histBranch}>{h.action === 'scrap_clear_all' ? 'All stores' : h.branch}</Text>
                      <Text style={styles.histMeta}>{h.by_name} · {h.at_display} · {h.snapshot_count} record{h.snapshot_count === 1 ? '' : 's'}</Text>
                    </View>
                    {h.restored ? (
                      <View style={styles.histDone} testID={`st-history-done-${h.id}`}><Ionicons name="checkmark-circle" size={14} color="#047857" /><Text style={styles.histDoneTxt}>Restored</Text></View>
                    ) : h.restorable ? (
                      <TouchableOpacity style={styles.histRestoreBtn} onPress={() => restoreHistory(h.id)} disabled={restoringId === h.id} testID={`st-history-restore-${h.id}`}>
                        {restoringId === h.id ? <ActivityIndicator size="small" color="#7C2D12" /> : <Ionicons name="arrow-undo" size={13} color="#7C2D12" />}
                        <Text style={styles.histRestoreTxt}>Restore</Text>
                      </TouchableOpacity>
                    ) : (
                      <Text style={styles.histOld}>—</Text>
                    )}
                  </View>
                ))}
                {historyRows.length === 0 && <Text style={styles.scrapNoNum}>No clear history yet.</Text>}
              </ScrollView>
            )}
          </View>
        </View>
      </Modal>

      {/* pt.200 — Clear-scrap Undo snackbar */}
      {scrapUndo && (
        <View style={styles.undoBar} testID="st-scrap-undo">
          <Ionicons name="sync-circle-outline" size={16} color="#FDBA74" />
          <Text style={styles.undoTxt}>Cleared old-gold for {scrapUndo.label} ({scrapUndo.docs.length} record{scrapUndo.docs.length === 1 ? '' : 's'}).</Text>
          <TouchableOpacity style={styles.undoBtn} onPress={undoScrapClear} testID="st-scrap-undo-btn"><Text style={styles.undoBtnTxt}>Undo</Text></TouchableOpacity>
          <TouchableOpacity onPress={() => setScrapUndo(null)} testID="st-scrap-undo-dismiss"><Ionicons name="close" size={16} color="#94A3B8" /></TouchableOpacity>
        </View>
      )}

    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  trendBanner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FaF5FF', borderWidth: 1, borderColor: '#E9D5FF', borderRadius: 12, padding: 12, marginBottom: 12 },
  zeroWtBanner: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 12, padding: 12, marginBottom: 12 },
  zeroWtTitle: { fontSize: 13, fontWeight: '700', color: '#92400E' },
  zeroWtTxt: { fontSize: 12, color: '#78350F', marginTop: 4, lineHeight: 17 },
  zeroWtList: { fontSize: 11, color: '#92400E', marginTop: 6, fontFamily: Platform.OS === 'web' ? 'monospace' : undefined },
  zeroWtMore: { fontSize: 12, color: '#B45309', fontWeight: '700', marginTop: 6 },
  trendBannerTxt: { flex: 1, fontSize: 12, color: '#6B21A8', lineHeight: 17 },
  trendCard: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  trendHeadRow: { flexDirection: 'row', backgroundColor: '#F8FAFC', paddingVertical: 8, paddingHorizontal: 12, borderBottomWidth: 1, borderBottomColor: Colors.border },
  trendHcell: { fontSize: 11, fontWeight: '800', color: '#64748B', textTransform: 'uppercase' },
  trendRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, paddingHorizontal: 12, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  trendCat: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  trendUnit: { fontSize: 10.5, color: '#94A3B8' },
  trendVal: { fontSize: 13, color: '#475569', textAlign: 'right' },
  trendPill: { flexDirection: 'row', alignItems: 'center', gap: 2, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3 },
  trendPillTxt: { fontSize: 11, fontWeight: '800' },
  topbar: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingTop: 8, paddingBottom: 10 },
  title: { fontSize: 22, fontWeight: '800', color: Colors.primaryDark },
  subtitle: { fontSize: 12, color: '#94A3B8', marginTop: 1 },
  lastUpd: { alignItems: 'flex-end', backgroundColor: '#F8FAFC', borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, paddingHorizontal: 10, paddingVertical: 6 },
  lastUpdLabel: { fontSize: 9, color: '#94A3B8', fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.3 },
  lastUpdDate: { fontSize: 13, color: Colors.primaryDark, fontWeight: '800', marginTop: 1 },
  lastUpdAgo: { fontSize: 9, color: '#94A3B8', fontWeight: '600', marginTop: 1 },
  scroll: { flex: 1, paddingHorizontal: 14 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  chip: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: '#64748B' },
  chipTxtActive: { color: '#fff' },
  rangeCard: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 12 },
  rangeField: { flex: 1 },
  rangeLabel: { fontSize: 10, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.5, marginBottom: 3 },
  rangeInput: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, paddingVertical: 8, paddingLeft: 10, paddingRight: 32, fontSize: 13, color: '#1A1A2E', backgroundColor: '#fff' },
  dateInputWrap: { position: 'relative', justifyContent: 'center' },
  calBtn: { position: 'absolute', right: 6, top: 0, bottom: 0, justifyContent: 'center', paddingHorizontal: 4 },
  applyBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: Colors.primary, paddingVertical: 9, paddingHorizontal: 14, borderRadius: 8 },
  applyTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  summaryRow: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  sumChip: { flex: 1, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10 },
  sumLabel: { fontSize: 9, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.5 },
  sumVal: { fontSize: 13, fontWeight: '800', color: Colors.primaryDark, marginTop: 3 },
  sumSub: { fontSize: 10, color: '#94A3B8', marginTop: 1 },
  actionsRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  unitToggle: { flexDirection: 'row', backgroundColor: '#EEE3E7', borderRadius: 999, padding: 3 },
  unitBtn: { paddingVertical: 6, paddingHorizontal: 12, borderRadius: 999 },
  unitBtnActive: { backgroundColor: '#fff' },
  unitTxt: { fontSize: 12, fontWeight: '700', color: '#8A6B75' },
  unitTxtActive: { color: Colors.primary },
  ghostBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 999, paddingVertical: 7, paddingHorizontal: 12 },
  ghostTxt: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  alertBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 12 },
  alertBtnActive: { backgroundColor: '#B45309', borderColor: '#B45309' },
  alertBtnTxt: { fontSize: 12, fontWeight: '700', color: '#B45309' },
  alertBtnTxtActive: { color: '#fff' },
  alertSummary: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6, marginBottom: 10 },
  alertCount: { paddingVertical: 4, paddingHorizontal: 10, borderRadius: 999 },
  alertCountTxt: { fontSize: 11, fontWeight: '800' },
  slowChips: { flexDirection: 'row', alignItems: 'center', gap: 4, marginLeft: 4 },
  slowLabel: { fontSize: 10, fontWeight: '700', color: '#94A3B8' },
  slowChip: { paddingVertical: 3, paddingHorizontal: 8, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  slowChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  slowChipTxt: { fontSize: 11, fontWeight: '700', color: '#64748B' },
  slowChipTxtActive: { color: '#fff' },
  alertsWrap: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  alertRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, paddingHorizontal: 12, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  alertBadges: { flexDirection: 'row', gap: 4, marginBottom: 3 },
  flagBadge: { paddingVertical: 2, paddingHorizontal: 7, borderRadius: 999 },
  flagBadgeTxt: { fontSize: 9, fontWeight: '800', letterSpacing: 0.3 },
  alertProd: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  alertSub: { fontSize: 10.5, color: '#94A3B8', marginTop: 1 },
  alertTurn: { fontSize: 15, fontWeight: '800' },
  compareBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#CCFBF1', borderWidth: 1, borderColor: '#99F6E4', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 12 },
  compareBtnActive: { backgroundColor: '#0D9488', borderColor: '#0D9488' },
  compareBtnTxt: { fontSize: 12, fontWeight: '700', color: '#0D9488' },
  compareBtnTxtActive: { color: '#fff' },
  goalsBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#E0E7FF', borderWidth: 1, borderColor: '#C7D2FE', borderRadius: 999, paddingVertical: 7, paddingHorizontal: 12 },
  goalsBtnTxt: { fontSize: 12, fontWeight: '700', color: '#4338CA' },
  goalsOverlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'center', alignItems: 'center', padding: 20 },
  goalsSheet: { width: '100%', maxWidth: 420, backgroundColor: '#fff', borderRadius: 18, padding: 20 },
  bigChartOverlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', justifyContent: 'center', alignItems: 'center', padding: 20 },
  bigChartSheet: { width: '100%', maxWidth: 460, backgroundColor: '#fff', borderRadius: 18, padding: 18 },
  bigChartHead: { flexDirection: 'row', alignItems: 'center', marginBottom: 10 },
  bigChartTitle: { fontSize: 16, fontWeight: '800', color: '#1A1A2E' },
  bigChartSub: { fontSize: 12, color: '#64748B', marginTop: 1 },
  bigChartLegend: { marginTop: 12, gap: 5 },
  bigChartExportBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginTop: 10, paddingVertical: 9, borderRadius: 10, borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#EEF2FF' },
  bigChartExportTxt: { fontSize: 13, fontWeight: '700', color: '#4338CA' },
  bigChartLegRow: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  bigChartSwatch: { width: 14, height: 3, borderRadius: 2 },
  bigChartLegTxt: { fontSize: 11, color: '#475569', flex: 1 },
  goalsHeadRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  goalsTitle: { fontSize: 18, fontWeight: '800', color: Colors.primaryDark },
  goalsHint: { fontSize: 12, color: '#64748B', marginTop: 6, marginBottom: 14, lineHeight: 17 },
  goalField: { marginBottom: 12 },
  goalLabel: { fontSize: 10, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.5, marginBottom: 4 },
  goalInput: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, paddingVertical: 10, paddingHorizontal: 12, fontSize: 15, fontWeight: '700', color: '#1A1A2E', backgroundColor: '#F8FAFC' },
  goalSubHint: { fontSize: 10.5, color: '#94A3B8', marginTop: 4, lineHeight: 15 },
  goalSave: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: '#4338CA', borderRadius: 12, paddingVertical: 13, marginTop: 6 },
  goalSaveTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  cmpCatChip: { paddingVertical: 6, paddingHorizontal: 12, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  cmpCatChipActive: { backgroundColor: '#0D9488', borderColor: '#0D9488' },
  cmpCatChipTxt: { fontSize: 12, fontWeight: '700', color: '#64748B' },
  cmpCatChipTxtActive: { color: '#fff' },
  cmpHint: { fontSize: 11, color: '#94A3B8', marginBottom: 10 },
  cmpTopRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 10 },
  trendChip: { flexDirection: 'row', alignItems: 'center', gap: 2, paddingVertical: 3, paddingHorizontal: 7, borderRadius: 999, backgroundColor: '#F8FAFC', marginRight: 6 },
  trendTxt: { fontSize: 10, fontWeight: '800' },
  cmpWrap: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border },
  cmpHeadRow: { flexDirection: 'row', borderBottomWidth: 1, borderBottomColor: '#E2E8F0', backgroundColor: '#FBF6F8' },
  cmpHcell: { fontSize: 10, fontWeight: '800', color: '#64748B', letterSpacing: 0.3, paddingVertical: 10, paddingHorizontal: 8, textAlign: 'center' },
  cmpBranchCol: { width: 130, textAlign: 'left' },
  cmpValCol: { width: 74 },
  cmpRow: { flexDirection: 'row', borderBottomWidth: 1, borderBottomColor: '#F1F5F9', alignItems: 'stretch' },
  cmpBranchCell: { width: 130, fontSize: 12, fontWeight: '700', color: '#1A1A2E', paddingVertical: 12, paddingHorizontal: 8 },
  cmpCell: { alignItems: 'center', justifyContent: 'center', paddingVertical: 12, marginVertical: 3, marginHorizontal: 2, borderRadius: 6 },
  cmpTurn: { fontSize: 13, fontWeight: '800' },
  uploadMsg: { fontSize: 12, color: '#15803D', backgroundColor: '#DCFCE7', borderRadius: 8, padding: 8, marginBottom: 10 },
  uploadReminder: { backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FECACA', borderLeftWidth: 4, borderLeftColor: '#EF4444', borderRadius: 10, padding: 12, marginBottom: 12 },
  uploadReminderTitle: { fontSize: 13, fontWeight: '800', color: '#B91C1C' },
  uploadReminderSub: { fontSize: 12, color: '#7F1D1D', marginTop: 3, marginBottom: 6, lineHeight: 16 },
  uploadChipWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  uploadChip: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 3 },
  uploadChipTxt: { fontSize: 11, fontWeight: '700', color: '#B91C1C' },
  banner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FEF9C3', borderRadius: 10, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: '#FDE68A' },
  bannerTxt: { flex: 1, fontSize: 12, color: '#854D0E', lineHeight: 17 },
  branchCard: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  branchHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  branchName: { fontSize: 16, fontWeight: '800', color: Colors.primaryDark },
  branchPills: { flexDirection: 'row', gap: 6 },
  branchSub: { fontSize: 11, color: '#94A3B8', marginTop: 2, marginBottom: 8 },
  turnPill: { paddingVertical: 4, paddingHorizontal: 10, borderRadius: 999 },
  turnPillTxt: { fontSize: 12, fontWeight: '800' },
  turnPillSm: { paddingVertical: 3, paddingHorizontal: 8, borderRadius: 999, minWidth: 46, alignItems: 'center' },
  turnPillTxtSm: { fontSize: 12, fontWeight: '800' },
  catCard: { borderWidth: 1, borderColor: '#F1E7EB', borderRadius: 10, marginBottom: 8, overflow: 'hidden' },
  oldCard: { backgroundColor: '#FFFBEB', borderRadius: 14, borderWidth: 1, borderColor: '#FDE68A', padding: 4, marginBottom: 12 },
  oldHead: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 10, paddingVertical: 10 },
  oldTitle: { fontSize: 14, fontWeight: '800', color: '#92400E' },
  oldSub: { fontSize: 11, color: '#A16207', marginTop: 1 },
  oldBranch: { paddingHorizontal: 12, paddingBottom: 8, paddingTop: 4, borderTopWidth: 1, borderTopColor: '#FDE68A' },
  oldBranchName: { fontSize: 12, fontWeight: '800', color: '#92400E', marginBottom: 4 },
  oldBranchSub: { fontSize: 11, fontWeight: '600', color: '#B45309' },
  oldItemRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 3, gap: 8 },
  oldItemProd: { flex: 1, fontSize: 12, color: '#1A1A2E' },
  oldItemWt: { fontSize: 12, color: '#7C2D12', fontWeight: '700', minWidth: 64, textAlign: 'right' },
  oldItemVal: { fontSize: 12, color: '#475569', minWidth: 92, textAlign: 'right' },
  oldItemAge: { fontSize: 11, color: '#78716C', minWidth: 48, textAlign: 'right' },
  oldItemAgeStale: { color: '#B91C1C', fontWeight: '800' },
  oldItemRowStale: { backgroundColor: '#FEF2F2', borderRadius: 6 },
  oldStaleBadge: { backgroundColor: '#B91C1C', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2 },
  oldStaleBadgeTxt: { color: '#fff', fontSize: 10, fontWeight: '800' },
  paCard: { backgroundColor: '#FEF2F2', borderRadius: 14, borderWidth: 1, borderColor: '#FCA5A5', padding: 10, marginBottom: 12 },
  paHead: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  paTitle: { flex: 1, fontSize: 14, fontWeight: '800', color: '#991B1B' },
  paBadge: { backgroundColor: '#B91C1C', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2 },
  paBadgeTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  paSub: { fontSize: 11, color: '#B45309', marginTop: 2, marginBottom: 6 },
  paRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 5, borderTopWidth: 1, borderTopColor: '#FEE2E2' },
  paProd: { fontSize: 12, color: '#1A1A2E', fontWeight: '600' },
  paMeta: { fontSize: 10, color: '#64748B', marginTop: 1 },
  paKarat: { fontSize: 12, fontWeight: '800', color: '#166534' },
  paTyped: { fontSize: 12, fontWeight: '800', color: '#B91C1C', minWidth: 40, textAlign: 'right' },
  paDetail: { backgroundColor: '#FFFAFA', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6, marginTop: 2, marginBottom: 2 },
  paInvRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 3 },
  paInvLink: { fontSize: 12, fontWeight: '800', color: '#1D4ED8', textDecorationLine: 'underline' },
  paInvNo: { fontSize: 12, fontWeight: '700', color: '#0F172A' },
  paInvMeta: { flex: 1, fontSize: 10.5, color: '#64748B' },
  paInvMuted: { fontSize: 11, color: '#94A3B8' },
  nudgeBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#166534', borderRadius: 8, paddingVertical: 5, paddingHorizontal: 10, marginLeft: 8 },
  nudgeBtnTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  oldBranchHeadRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 4 },
  scrapCard: { backgroundColor: '#FFF7ED', borderRadius: 14, borderWidth: 1, borderColor: '#FED7AA', padding: 4, marginBottom: 12 },
  scrapHead: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 10, paddingVertical: 10 },
  scrapTitle: { fontSize: 14, fontWeight: '800', color: '#9A3412' },
  scrapTitleSub: { fontSize: 11, fontWeight: '600', color: '#C2703E' },
  scrapSub: { fontSize: 11, color: '#C2703E', marginTop: 1 },
  scrapGrowBadge: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2 },
  scrapGrowBadgeTxt: { color: '#B91C1C', fontSize: 10, fontWeight: '800' },
  scrapActions: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, paddingHorizontal: 10, paddingBottom: 8, borderTopWidth: 1, borderTopColor: '#FED7AA', paddingTop: 8 },
  scrapSendAllBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#25D366', borderRadius: 8, paddingVertical: 6, paddingHorizontal: 12 },
  scrapSendAllTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  scrapGhostBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#fff', borderWidth: 1, borderColor: '#FDBA74', borderRadius: 8, paddingVertical: 6, paddingHorizontal: 10 },
  scrapGhostTxt: { color: '#9A3412', fontSize: 11, fontWeight: '700' },
  scrapClearAllBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 8, paddingVertical: 6, paddingHorizontal: 10 },
  scrapClearAllTxt: { color: '#B91C1C', fontSize: 11, fontWeight: '800' },
  scrapBranch: { paddingHorizontal: 12, paddingBottom: 8, paddingTop: 6, borderTopWidth: 1, borderTopColor: '#FED7AA' },
  scrapRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  scrapRowNameLine: { flexDirection: 'row', alignItems: 'center', gap: 5, flexWrap: 'wrap' },
  scrapBranchName: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  scrapMeta: { fontSize: 11, color: '#9A3412', marginTop: 2 },
  scrapFine: { fontSize: 11, color: '#047857', fontWeight: '700', marginTop: 1 },
  scrapRateHint: { fontSize: 10, color: '#B45309', fontWeight: '600', marginTop: 1, fontStyle: 'italic' },
  rateRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  rateBranch: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  rateMeta: { fontSize: 10, color: '#94A3B8', marginTop: 2 },
  rateInput: { width: 90, paddingVertical: 8, paddingHorizontal: 10, borderWidth: 1, borderColor: '#FDBA74', borderRadius: 8, fontSize: 14, color: '#1A1A2E', textAlign: 'right', backgroundColor: '#FFFBEB' },
  numInput: { width: 190, paddingVertical: 8, paddingHorizontal: 10, borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 8, fontSize: 13, color: '#1A1A2E', backgroundColor: '#fff' },
  rateLogLink: { fontSize: 12, color: '#B45309', fontWeight: '800' },
  rateLogRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  rateLogChange: { fontSize: 12, color: '#64748B', fontWeight: '600', textAlign: 'right' },
  scrapValue: { fontSize: 11, color: '#B45309', fontWeight: '700', marginTop: 1 },
  scrapTrendUp: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1 },
  scrapTrendUpTxt: { color: '#B91C1C', fontSize: 9.5, fontWeight: '800' },
  scrapTrendDown: { flexDirection: 'row', alignItems: 'center', gap: 2, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#6EE7B7', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1 },
  scrapTrendDownTxt: { color: '#047857', fontSize: 9.5, fontWeight: '800' },
  scrapWaBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#25D366', borderRadius: 999, paddingVertical: 6, paddingHorizontal: 12 },
  scrapWaTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  scrapClearBtn: { padding: 6, borderRadius: 8, borderWidth: 1, borderColor: '#FCA5A5', backgroundColor: '#fff' },
  scrapNoNum: { fontSize: 10.5, color: '#B45309', marginTop: 3 },
  scrapDetail: { backgroundColor: '#FFFBF5', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6, marginTop: 6 },
  scrapItemRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 3, gap: 8 },
  scrapItemProd: { flex: 1, fontSize: 12, color: '#1A1A2E' },
  scrapItemWt: { fontSize: 12, color: '#9A3412', fontWeight: '700', minWidth: 64, textAlign: 'right' },
  sendAllSheet: { width: '100%', maxWidth: 480, backgroundColor: '#fff', borderRadius: 18, padding: 20 },
  sendAllTitle: { fontSize: 15, fontWeight: '800', color: '#9A3412' },
  sendAllRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  sendAllBranch: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  sendAllMeta: { fontSize: 11, color: '#64748B', marginTop: 1 },
  undoBar: { position: 'absolute', left: 16, right: 16, bottom: 24, backgroundColor: '#1A1A2E', borderRadius: 12, paddingVertical: 11, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 10 },
  undoTxt: { flex: 1, color: '#fff', fontSize: 12.5 },
  undoBtn: { backgroundColor: '#FDBA74', borderRadius: 7, paddingVertical: 6, paddingHorizontal: 12 },
  undoBtnTxt: { color: '#7C2D12', fontWeight: '800', fontSize: 12 },
  scrapChart: { backgroundColor: '#FFF3E6', borderRadius: 8, padding: 8, marginBottom: 6 },
  scrapChartLabel: { fontSize: 10.5, fontWeight: '700', color: '#9A3412', marginBottom: 4 },
  scrapChartBars: { flexDirection: 'row', alignItems: 'flex-end', height: 50, gap: 1 },
  scrapBar: { flex: 1, borderRadius: 1, minWidth: 1 },
  scrapChartAxis: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 2 },
  scrapChartAxisTxt: { fontSize: 9, color: '#C2703E' },
  histRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  histBranch: { fontSize: 13, fontWeight: '800', color: '#1A1A2E' },
  histMeta: { fontSize: 11, color: '#64748B', marginTop: 1 },
  histRestoreBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#FDBA74', borderRadius: 8, paddingVertical: 6, paddingHorizontal: 12 },
  histRestoreTxt: { color: '#7C2D12', fontSize: 11, fontWeight: '800' },
  histDone: { flexDirection: 'row', alignItems: 'center', gap: 3 },
  histDoneTxt: { color: '#047857', fontSize: 11, fontWeight: '700' },
  histOld: { color: '#94A3B8', fontSize: 12 },
  histFilters: { paddingTop: 4, paddingBottom: 2 },
  histChip: { paddingVertical: 5, paddingHorizontal: 11, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: '#FED7AA', marginRight: 6 },
  histChipOn: { backgroundColor: '#9A3412', borderColor: '#9A3412' },
  histChipTxt: { fontSize: 11, fontWeight: '700', color: '#9A3412' },
  histChipTxtOn: { color: '#fff' },

  catHead: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10, backgroundColor: '#FBF6F8' },
  catNameRow: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  catName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  bullionTag: { flexDirection: 'row', alignItems: 'center', gap: 3, backgroundColor: '#FEF3C7', borderWidth: 1, borderColor: '#FBBF24', borderRadius: 999, paddingVertical: 1, paddingHorizontal: 6 },
  bullionTagTxt: { fontSize: 8.5, fontWeight: '800', color: '#92400E', letterSpacing: 0.3 },
  bullionNote: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 6, paddingHorizontal: 12, backgroundColor: '#FFFBEB', borderLeftWidth: 3 },
  bullionNoteTxt: { flex: 1, fontSize: 11, fontWeight: '700' },
  catSub: { fontSize: 10, color: '#94A3B8', marginTop: 1 },
  rollupStrip: { flexDirection: 'row', flexWrap: 'wrap', paddingHorizontal: 12, paddingVertical: 8, backgroundColor: '#FAFAFB', borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  rollupItem: { minWidth: 78, marginRight: 16, marginVertical: 2 },
  rollupLbl: { fontSize: 8.5, fontWeight: '800', color: '#A0AABA', letterSpacing: 0.4, marginBottom: 1 },
  rollupVal: { fontSize: 12, fontWeight: '600', color: '#334155' },
  purCard: { borderTopWidth: 1, borderTopColor: '#F4EEF0', backgroundColor: '#fff' },
  purHead: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 8, paddingHorizontal: 12, backgroundColor: '#FDFAFB' },
  purName: { fontSize: 12, fontWeight: '800', color: '#7A2B45', minWidth: 44 },
  purSub: { fontSize: 10, color: '#94A3B8' },
  prodWrap: { paddingHorizontal: 10, paddingBottom: 8, backgroundColor: '#fff' },
  prodHeadRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  prodH: { flex: 1, fontSize: 9, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.3 },
  gapSortHint: { fontSize: 10, color: '#4338CA', paddingVertical: 4, textAlign: 'right' },
  slowHint: { fontSize: 11, color: '#92400E', backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 8, padding: 8, marginTop: 8, textAlign: 'center' },
  cacheChip: { fontSize: 9, color: '#94A3B8', marginTop: 2 },
  prodRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F8FAFC' },
  prodTxt: { flex: 1, fontSize: 11.5, color: '#475569' },
  prodTurn: { flex: 1, fontSize: 12.5, fontWeight: '800' },
  rt: { textAlign: 'right' },
  center: { paddingVertical: 60, alignItems: 'center' },
  empty: { fontSize: 13, color: '#94A3B8' },
  valBanner: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', backgroundColor: '#EEF2FF', borderWidth: 1, borderColor: '#C7D2FE', borderRadius: 10, padding: 12, marginBottom: 14 },
  valBannerTxt: { flex: 1, fontSize: 11, color: '#3730A3', lineHeight: 16 },
  valBasis: { fontSize: 9, fontWeight: '700', color: '#7C3AED', marginTop: 2 },
  stvExportBar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 10, flexWrap: 'wrap' },
  stvLegend: { flex: 1, fontSize: 10, color: '#64748B', minWidth: 140 },
  stvExportBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 6, paddingVertical: 6, paddingHorizontal: 10, backgroundColor: '#fff' },
  stvExportTxt: { fontSize: 11, fontWeight: '800' },
  stvTurnPill: { fontSize: 12, fontWeight: '800', borderRadius: 999, paddingVertical: 2, paddingHorizontal: 9, overflow: 'hidden', textAlign: 'center' },
  stvWtTurnPill: { fontSize: 10.5, fontWeight: '800', borderRadius: 999, paddingVertical: 1, paddingHorizontal: 7, overflow: 'hidden', textAlign: 'center', marginTop: 3 },
  stvWtTurnDash: { fontSize: 10, fontWeight: '700', color: '#9CA3AF', marginTop: 3 },
  stvDeadBadge: { backgroundColor: '#FEE2E2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 4, paddingVertical: 1, paddingHorizontal: 5, marginLeft: 6 },
  stvDeadBadgeTxt: { fontSize: 8, fontWeight: '800', color: '#B91C1C', letterSpacing: 0.3 },
  stvOverBadge: { backgroundColor: '#FFEDD5', borderWidth: 1, borderColor: '#FDBA74', borderRadius: 4, paddingVertical: 1, paddingHorizontal: 5, marginLeft: 6, marginTop: 2 },
  stvOverBadgeTxt: { fontSize: 8, fontWeight: '800', color: '#9A3412', letterSpacing: 0.3 },
  stvAvgVal: { fontSize: 11.5, color: '#475569', fontWeight: '600', textAlign: 'right' },
  stvPropTxt: { fontSize: 9, color: '#9A3412', fontWeight: '700', marginTop: 1, textAlign: 'right' },
  stvDeadBanner: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 10, padding: 12, marginBottom: 14 },
  stvDeadBannerTxt: { flex: 1, fontSize: 11, color: '#991B1B', fontWeight: '600', lineHeight: 16 },
  stValChip: { backgroundColor: '#F3E8FF', borderRadius: 999, paddingVertical: 3, paddingHorizontal: 9, marginLeft: 6 },
  stValChipTxt: { fontSize: 11, fontWeight: '800', color: '#7C3AED' },
  stValSub: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingLeft: 8, paddingRight: 8, paddingBottom: 8, marginTop: -2 },
  stValSubTxt: { flex: 1, fontSize: 10.5, color: '#7C3AED', fontWeight: '600' },
  stValSubTurn: { fontWeight: '900', color: '#6D28D9' },
});
