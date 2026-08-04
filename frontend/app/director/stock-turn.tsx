import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl, TextInput, Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { isoToDisplayDate } from '../../utils/dateFormat';

type ProductRow = {
  product: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; avg_stock_pcs: number;
  proposal_stock_wt: number; proposal_stock_pcs: number;
  annualized_wt: number; annualized_pcs: number;
  stock_turn_wt: number | null; stock_turn_pcs: number | null;
};
type CategoryRow = {
  category: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; proposal_stock_wt: number;
  stock_turn_wt: number | null; stock_turn_pcs: number | null;
  product_count: number; products: ProductRow[];
};
type BranchRow = {
  branch: string; sales_wt: number; sales_pcs: number;
  avg_stock_wt: number; stock_turn_wt: number | null; stock_turn_pcs: number | null;
  categories: CategoryRow[];
};

const pad = (n: number) => String(n).padStart(2, '0');
const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

const PRESETS: { key: string; label: string; range: () => [string, string] }[] = [
  { key: 'this-month', label: 'This Month', range: () => { const n = new Date(); return [iso(new Date(n.getFullYear(), n.getMonth(), 1)), iso(n)]; } },
  { key: 'last-month', label: 'Last Month', range: () => { const n = new Date(); const s = new Date(n.getFullYear(), n.getMonth() - 1, 1); const e = new Date(n.getFullYear(), n.getMonth(), 0); return [iso(s), iso(e)]; } },
  { key: 'last-90', label: 'Last 90 Days', range: () => { const n = new Date(); const s = new Date(n); s.setDate(s.getDate() - 89); return [iso(s), iso(n)]; } },
  { key: 'ytd', label: 'This Year', range: () => { const n = new Date(); return [iso(new Date(n.getFullYear(), 0, 1)), iso(n)]; } },
];

// Turn colour: higher is faster-moving (good); very low = slow/dead stock.
const turnColor = (t: number | null) => {
  if (t == null) return { bg: '#F1F5F9', fg: '#64748B' };
  if (t >= 4) return { bg: '#DCFCE7', fg: '#15803D' };
  if (t >= 2) return { bg: '#FEF9C3', fg: '#A16207' };
  return { bg: '#FEE2E2', fg: '#B91C1C' };
};

const fmtWt = (n: number) => `${Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: 1 })} g`;
const fmtTurn = (t: number | null) => (t == null ? '—' : `${t.toFixed(2)}×`);

export default function StockTurnPage() {
  const user = useAuthStore((s) => s.user);
  const eid = user?.employee_id;

  const [fromISO, setFromISO] = useState(PRESETS[1].range()[0]);
  const [toISO, setToISO] = useState(PRESETS[1].range()[1]);
  const [activePreset, setActivePreset] = useState('last-month');
  const [unit, setUnit] = useState<'wt' | 'pcs'>('wt');
  const [branchFilter, setBranchFilter] = useState<string>('all');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const [data, setData] = useState<{ days: number; scope_branches: string[] | null; has_inventory: boolean; branches: BranchRow[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string>('');

  const load = useCallback(async () => {
    if (!eid) return;
    setLoading(true);
    try {
      const r = await api.get('/sales-dashboard/stock-turn/report', {
        params: { employee_id: eid, from_date: fromISO, to_date: toISO },
      });
      setData(r.data);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid, fromISO, toISO]);

  useEffect(() => { load(); }, [load]);

  const applyPreset = (p: typeof PRESETS[number]) => {
    const [f, t] = p.range();
    setFromISO(f); setToISO(t); setActivePreset(p.key);
  };

  const branches = data?.branches || [];
  const shownBranches = branchFilter === 'all' ? branches : branches.filter((b) => b.branch === branchFilter);

  const totals = useMemo(() => {
    let sw = 0, sp = 0, aw = 0;
    branches.forEach((b) => { sw += b.sales_wt; sp += b.sales_pcs; aw += b.avg_stock_wt; });
    return { sales_wt: sw, sales_pcs: sp, avg_wt: aw };
  }, [branches]);

  const dlUrl = (path: string) =>
    `${api.defaults.baseURL}/sales-dashboard/stock-turn/${path}?employee_id=${encodeURIComponent(eid || '')}&from_date=${fromISO}&to_date=${toISO}`;

  const openUrl = (url: string) => {
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank');
    else import('expo-linking').then((L) => L.openURL(url)).catch(() => {});
  };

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

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.topbar}>
        <BackButton />
        <View style={{ flex: 1 }}>
          <Text style={styles.title} data-testid="stock-turn-title">Stock Turn</Text>
          <Text style={styles.subtitle}>Inventory velocity by category & product</Text>
        </View>
      </View>

      <ScrollView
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
              data-testid={`st-preset-${p.key}`}
            >
              <Text style={[styles.chipTxt, activePreset === p.key && styles.chipTxtActive]}>{p.label}</Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Custom range */}
        <View style={styles.rangeCard}>
          <View style={styles.rangeField}>
            <Text style={styles.rangeLabel}>From</Text>
            <TextInput
              style={styles.rangeInput}
              value={fromISO}
              onChangeText={setFromISO}
              placeholder="YYYY-MM-DD"
              autoCapitalize="none"
              data-testid="st-from-input"
            />
          </View>
          <View style={styles.rangeField}>
            <Text style={styles.rangeLabel}>To</Text>
            <TextInput
              style={styles.rangeInput}
              value={toISO}
              onChangeText={setToISO}
              placeholder="YYYY-MM-DD"
              autoCapitalize="none"
              data-testid="st-to-input"
            />
          </View>
          <TouchableOpacity style={styles.applyBtn} onPress={() => { setActivePreset(''); load(); }} data-testid="st-apply-range">
            <Ionicons name="search" size={16} color="#fff" />
            <Text style={styles.applyTxt}>Apply</Text>
          </TouchableOpacity>
        </View>

        {/* Summary */}
        {data && (
          <View style={styles.summaryRow}>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>PERIOD</Text>
              <Text style={styles.sumVal} data-testid="st-days">{isoToDisplayDate(data && fromISO)} → {isoToDisplayDate(toISO)}</Text>
              <Text style={styles.sumSub}>{data.days} days</Text>
            </View>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>NET SALES</Text>
              <Text style={styles.sumVal}>{fmtWt(totals.sales_wt)}</Text>
              <Text style={styles.sumSub}>{totals.sales_pcs.toLocaleString()} pcs</Text>
            </View>
            <View style={styles.sumChip}>
              <Text style={styles.sumLabel}>AVG STOCK</Text>
              <Text style={styles.sumVal}>{fmtWt(totals.avg_wt)}</Text>
              <Text style={styles.sumSub}>{data.has_inventory ? 'uploaded' : 'not set'}</Text>
            </View>
          </View>
        )}

        {/* Unit toggle + actions */}
        <View style={styles.actionsRow}>
          <View style={styles.unitToggle}>
            <TouchableOpacity style={[styles.unitBtn, unit === 'wt' && styles.unitBtnActive]} onPress={() => setUnit('wt')} data-testid="st-unit-wt">
              <Text style={[styles.unitTxt, unit === 'wt' && styles.unitTxtActive]}>Weight (g)</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.unitBtn, unit === 'pcs' && styles.unitBtnActive]} onPress={() => setUnit('pcs')} data-testid="st-unit-pcs">
              <Text style={[styles.unitTxt, unit === 'pcs' && styles.unitTxtActive]}>Pieces</Text>
            </TouchableOpacity>
          </View>
          <TouchableOpacity style={styles.ghostBtn} onPress={() => openUrl(dlUrl('template'))} data-testid="st-download-template">
            <Ionicons name="download-outline" size={15} color={Colors.primary} />
            <Text style={styles.ghostTxt}>Template</Text>
          </TouchableOpacity>
          {Platform.OS === 'web' && (
            <TouchableOpacity style={styles.ghostBtn} onPress={doUpload} data-testid="st-upload">
              <Ionicons name="cloud-upload-outline" size={15} color={Colors.primary} />
              <Text style={styles.ghostTxt}>Upload</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={styles.ghostBtn} onPress={() => openUrl(dlUrl('report/export'))} data-testid="st-export">
            <Ionicons name="grid-outline" size={15} color={Colors.primary} />
            <Text style={styles.ghostTxt}>Export</Text>
          </TouchableOpacity>
        </View>

        {uploadMsg ? <Text style={styles.uploadMsg} data-testid="st-upload-msg">{uploadMsg}</Text> : null}

        {/* Branch filter */}
        {branches.length > 1 && (
          <View style={styles.chipRow}>
            <TouchableOpacity style={[styles.bchip, branchFilter === 'all' && styles.bchipActive]} onPress={() => setBranchFilter('all')} data-testid="st-branch-all">
              <Text style={[styles.bchipTxt, branchFilter === 'all' && styles.bchipTxtActive]}>All Branches</Text>
            </TouchableOpacity>
            {branches.map((b) => (
              <TouchableOpacity key={b.branch} style={[styles.bchip, branchFilter === b.branch && styles.bchipActive]} onPress={() => setBranchFilter(b.branch)} data-testid={`st-branch-${b.branch}`}>
                <Text style={[styles.bchipTxt, branchFilter === b.branch && styles.bchipTxtActive]}>{b.branch}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {loading ? (
          <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
        ) : !data || branches.length === 0 ? (
          <View style={styles.center}><Text style={styles.empty} data-testid="st-empty">No sales data in this range for your branches.</Text></View>
        ) : (
          <>
            {!data.has_inventory && (
              <View style={styles.banner} data-testid="st-no-stock-banner">
                <Ionicons name="information-circle-outline" size={18} color="#A16207" />
                <Text style={styles.bannerTxt}>No Average Stock uploaded yet — stock-turn shows “—”. Download the template, fill Average &amp; Proposal Stock, and upload.</Text>
              </View>
            )}
            {shownBranches.map((b) => (
              <View key={b.branch} style={styles.branchCard} data-testid={`st-branch-card-${b.branch}`}>
                <View style={styles.branchHead}>
                  <Text style={styles.branchName}>{b.branch}</Text>
                  <View style={[styles.turnPill, { backgroundColor: turnColor(unit === 'wt' ? b.stock_turn_wt : b.stock_turn_pcs).bg }]}>
                    <Text style={[styles.turnPillTxt, { color: turnColor(unit === 'wt' ? b.stock_turn_wt : b.stock_turn_pcs).fg }]}>
                      Turn {fmtTurn(unit === 'wt' ? b.stock_turn_wt : b.stock_turn_pcs)}
                    </Text>
                  </View>
                </View>
                <Text style={styles.branchSub}>{unit === 'wt' ? fmtWt(b.sales_wt) : `${b.sales_pcs.toLocaleString()} pcs`} sold · {b.categories.length} categories</Text>

                {b.categories.map((c) => {
                  const key = `${b.branch}::${c.category}`;
                  const open = !!expanded[key];
                  const tc = turnColor(unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs);
                  return (
                    <View key={key} style={styles.catCard}>
                      <TouchableOpacity style={styles.catHead} onPress={() => setExpanded((p) => ({ ...p, [key]: !open }))} data-testid={`st-cat-${b.branch}-${c.category}`}>
                        <Ionicons name={open ? 'chevron-down' : 'chevron-forward'} size={16} color="#64748B" />
                        <View style={{ flex: 1 }}>
                          <Text style={styles.catName}>{c.category}</Text>
                          <Text style={styles.catSub}>{unit === 'wt' ? fmtWt(c.sales_wt) : `${c.sales_pcs.toLocaleString()} pcs`} · {c.product_count} products</Text>
                        </View>
                        <View style={[styles.turnPillSm, { backgroundColor: tc.bg }]}>
                          <Text style={[styles.turnPillTxtSm, { color: tc.fg }]}>{fmtTurn(unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs)}</Text>
                        </View>
                      </TouchableOpacity>

                      {open && (
                        <View style={styles.prodWrap}>
                          <View style={styles.prodHeadRow}>
                            <Text style={[styles.prodH, { flex: 2 }]}>PRODUCT</Text>
                            <Text style={[styles.prodH, styles.rt]}>{unit === 'wt' ? 'SOLD (g)' : 'SOLD (pcs)'}</Text>
                            <Text style={[styles.prodH, styles.rt]}>AVG STK</Text>
                            <Text style={[styles.prodH, styles.rt]}>TURN</Text>
                          </View>
                          {c.products.map((p, i) => {
                            const ptc = turnColor(unit === 'wt' ? p.stock_turn_wt : p.stock_turn_pcs);
                            const sold = unit === 'wt' ? fmtWt(p.sales_wt) : `${p.sales_pcs.toLocaleString()}`;
                            const avg = unit === 'wt' ? fmtWt(p.avg_stock_wt) : `${p.avg_stock_pcs.toLocaleString()}`;
                            return (
                              <View key={p.product + i} style={styles.prodRow} data-testid={`st-prod-${b.branch}-${c.category}-${i}`}>
                                <Text style={[styles.prodTxt, { flex: 2 }]} numberOfLines={2}>{p.product}</Text>
                                <Text style={[styles.prodTxt, styles.rt]}>{sold}</Text>
                                <Text style={[styles.prodTxt, styles.rt]}>{avg}</Text>
                                <Text style={[styles.prodTurn, styles.rt, { color: ptc.fg }]}>{fmtTurn(unit === 'wt' ? p.stock_turn_wt : p.stock_turn_pcs)}</Text>
                              </View>
                            );
                          })}
                        </View>
                      )}
                    </View>
                  );
                })}
              </View>
            ))}
            <View style={{ height: 40 }} />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  topbar: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingTop: 8, paddingBottom: 10 },
  title: { fontSize: 22, fontWeight: '800', color: Colors.primaryDark },
  subtitle: { fontSize: 12, color: '#94A3B8', marginTop: 1 },
  scroll: { flex: 1, paddingHorizontal: 14 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 },
  chip: { paddingVertical: 7, paddingHorizontal: 14, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12, fontWeight: '700', color: '#64748B' },
  chipTxtActive: { color: '#fff' },
  rangeCard: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 12 },
  rangeField: { flex: 1 },
  rangeLabel: { fontSize: 10, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.5, marginBottom: 3 },
  rangeInput: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 8, paddingVertical: 8, paddingHorizontal: 10, fontSize: 13, color: '#1A1A2E', backgroundColor: '#fff' },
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
  uploadMsg: { fontSize: 12, color: '#15803D', backgroundColor: '#DCFCE7', borderRadius: 8, padding: 8, marginBottom: 10 },
  banner: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FEF9C3', borderRadius: 10, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: '#FDE68A' },
  bannerTxt: { flex: 1, fontSize: 12, color: '#854D0E', lineHeight: 17 },
  branchCard: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginBottom: 12 },
  branchHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  branchName: { fontSize: 16, fontWeight: '800', color: Colors.primaryDark },
  branchSub: { fontSize: 11, color: '#94A3B8', marginTop: 2, marginBottom: 8 },
  turnPill: { paddingVertical: 4, paddingHorizontal: 10, borderRadius: 999 },
  turnPillTxt: { fontSize: 12, fontWeight: '800' },
  turnPillSm: { paddingVertical: 3, paddingHorizontal: 8, borderRadius: 999, minWidth: 46, alignItems: 'center' },
  turnPillTxtSm: { fontSize: 12, fontWeight: '800' },
  catCard: { borderWidth: 1, borderColor: '#F1E7EB', borderRadius: 10, marginBottom: 8, overflow: 'hidden' },
  catHead: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10, backgroundColor: '#FBF6F8' },
  catName: { fontSize: 13, fontWeight: '700', color: '#1A1A2E' },
  catSub: { fontSize: 10, color: '#94A3B8', marginTop: 1 },
  prodWrap: { paddingHorizontal: 10, paddingBottom: 8, backgroundColor: '#fff' },
  prodHeadRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  prodH: { flex: 1, fontSize: 9, fontWeight: '800', color: '#94A3B8', letterSpacing: 0.3 },
  prodRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F8FAFC' },
  prodTxt: { flex: 1, fontSize: 11.5, color: '#475569' },
  prodTurn: { flex: 1, fontSize: 12.5, fontWeight: '800' },
  rt: { textAlign: 'right' },
  center: { paddingVertical: 60, alignItems: 'center' },
  empty: { fontSize: 13, color: '#94A3B8' },
});
