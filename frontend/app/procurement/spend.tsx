/**
 * pt.285 — Approved spend drill-down: month → category → department → requests (tap a request to open it in the portal).
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Platform, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { Spend, SpendCat, money, monthLabel } from '../../components/SpendCard';
import { DhText } from '../../components/Dirham';

const thisMonth = () => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`; };
const shift = (m: string, d: number) => { const dt = new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1 + d, 1); return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`; };
const openPortal = (route: string) => {
  const url = `${String(api.defaults.baseURL || '').replace(/\/api\/?$/, '')}${route}`;
  if (Platform.OS === 'web' && typeof window !== 'undefined') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url).catch(() => {});
};
interface Req { pr_id: string; number: string; branch: string; est_total: number; status: string; type_label?: string; requested_by?: { name: string }; for_department?: string; approved_at?: string; lines: { description: string }[] }

function Requests({ month, category, dept }: { month: string; category: string; dept: string }) {
  const [rows, setRows] = useState<Req[] | null>(null);
  useEffect(() => {
    setRows(null);
    api.get(`/procurement/requisitions?limit=200&category_id=${encodeURIComponent(category)}&approved_month=${month}&department=${encodeURIComponent(dept)}`, { timeout: 20000 })
      .then((r) => setRows((r.data?.requisitions || []).filter((x: Req) => ['approved', 'po_created', 'invoice_created', 'closed'].includes(x.status))))
      .catch(() => setRows([]));
  }, [month, category, dept]);
  if (!rows) return <ActivityIndicator size="small" color={Colors.primary} style={{ marginVertical: 8 }} />;
  if (!rows.length) return <Text style={styles.muted}>No requests found.</Text>;
  return (
    <View style={{ gap: 6 }} testID={`spend-requests-${category}-${dept.replace(/[^A-Z0-9]+/gi, '-')}`}>
      {rows.map((r) => (
        <TouchableOpacity key={r.pr_id} style={styles.req} onPress={() => openPortal(`/api/portal?page=procurement&route=/requisitions/${r.pr_id}`)} testID={`spend-req-${r.number}`}>
          <View style={{ flex: 1 }}>
            <View style={styles.reqTop}><Text style={styles.reqNum}>{r.number}</Text><Text style={styles.reqType}>{r.type_label || 'Purchase'}</Text><Text style={styles.reqBranch}>{r.branch}</Text></View>
            <Text style={styles.reqLines} numberOfLines={1}>{(r.lines || []).map((l) => l.description).join(', ')}</Text>
            <Text style={styles.reqBy}>{r.requested_by?.name}{r.approved_at ? ` · approved ${r.approved_at.slice(8, 10)}/${r.approved_at.slice(5, 7)}/${r.approved_at.slice(0, 4)}` : ''}</Text>
          </View>
          <DhText style={styles.reqVal} text={money(r.est_total)} />
          <Ionicons name="open-outline" size={14} color={Colors.textSecondary} />
        </TouchableOpacity>
      ))}
    </View>
  );
}

export default function SpendScreen() {
  const [month, setMonth] = useState(thisMonth());
  const [data, setData] = useState<Spend | null>(null);
  const [error, setError] = useState('');
  const [openCat, setOpenCat] = useState<string | null>(null);
  const [openDept, setOpenDept] = useState<string | null>(null);
  useEffect(() => {
    setData(null); setError('');
    api.get(`/procurement/spend?month=${month}`, { timeout: 20000 }).then((r) => setData(r.data)).catch((e) => setError(e?.response?.data?.detail || 'Could not load spend.'));
  }, [month]);
  const max = Math.max(...(data?.by_category || []).map((c) => Math.max(c.value, c.budget || 0)), 1);
  const delta = data?.prev_total ? ((data.total - data.prev_total) / data.prev_total) * 100 : null;
  return (
    <SafeAreaView style={styles.container} testID="spend-screen">
      <View style={styles.header}>
        <BackButton testID="spend-back" />
        <View style={{ flex: 1 }}><Text style={styles.headerTitle}>Approved spend</Text><Text style={styles.headerSub}>By category and department · tap to drill down</Text></View>
      </View>
      <View style={styles.monthNav}>
        <TouchableOpacity style={styles.navBtn} onPress={() => setMonth(shift(month, -1))} testID="spend-prev"><Ionicons name="chevron-back" size={18} color={Colors.primary} /></TouchableOpacity>
        <Text style={styles.monthLbl} testID="spend-month">{monthLabel(month)}</Text>
        <TouchableOpacity style={[styles.navBtn, month >= thisMonth() && { opacity: 0.3 }]} disabled={month >= thisMonth()} onPress={() => setMonth(shift(month, 1))} testID="spend-next"><Ionicons name="chevron-forward" size={18} color={Colors.primary} /></TouchableOpacity>
      </View>
      {!!error && <Text style={[styles.muted, { color: '#B91C1C', padding: 14 }]} testID="spend-error">{error}</Text>}
      {!data && !error ? <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} /> : data && (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60 }}>
          <View style={styles.totalCard}>
            <Text style={styles.eyebrow}>APPROVED THIS MONTH{data.scope?.department ? ` · ${data.scope.department} DEPARTMENT` : ''}</Text>
            <DhText style={styles.total} testID="spend-total" text={money(data.total)} />
            <DhText style={styles.sub} text={`${data.count} request${data.count === 1 ? '' : 's'}${delta != null ? ` · ${delta > 0 ? '▲' : '▼'} ${Math.abs(delta).toFixed(0)}% vs ${monthLabel(data.prev_month)} (${money(data.prev_total)})` : data.prev_total === 0 ? ` · nothing approved in ${monthLabel(data.prev_month)}` : ''}`} />
            {data.total_budget > 0 && <DhText style={[styles.sub, data.over_count ? { color: '#B42318', fontWeight: '800' } : null]} testID="spend-budget-total" text={`${money(data.total)} of ${money(data.total_budget)} budget (${data.budget_pct}%)${data.over_count ? ` · ${data.over_count} over budget` : ''}`} />}
            {data.in_approval?.n > 0 && <DhText style={[styles.sub, { color: '#B45309' }]} text={`${money(data.in_approval.value)} in ${data.in_approval.n} request${data.in_approval.n === 1 ? '' : 's'} still in the chain`} />}
            {!!data.scope?.department && <Text style={[styles.sub, { fontStyle: 'italic' }]} testID="spend-scope">Showing your department only{data.scope.categories?.length ? ' plus the budgets you look after' : ''} — company-wide figures are for Finance.</Text>}
          </View>
          {!data.by_category.length && <Text style={[styles.muted, { textAlign: 'center', marginTop: 30 }]} testID="spend-empty">Nothing approved in {monthLabel(month)}.</Text>}
          {data.by_category.map((c: SpendCat) => (
            <View key={c.category_id} style={styles.catCard} testID={`spend-cat-${c.category_id}`}>
              <TouchableOpacity style={styles.catHead} onPress={() => { setOpenCat(openCat === c.category_id ? null : c.category_id); setOpenDept(null); }} testID={`spend-cat-toggle-${c.category_id}`}>
                <Ionicons name={openCat === c.category_id ? 'chevron-down' : 'chevron-forward'} size={16} color={Colors.textSecondary} />
                <View style={[styles.dot, { backgroundColor: c.color }]} />
                <View style={{ flex: 1 }}>
                  <View style={styles.rowTop}><Text style={styles.name}>{c.name}</Text><DhText style={[styles.val, c.over && { color: '#B42318' }]} text={money(c.value)} /></View>
                  <View style={styles.track}>
                    {!!c.budget && <View style={[styles.budgetBar, { width: `${Math.max(3, (c.budget / max) * 100)}%` }]} />}
                    <View style={[styles.bar, { width: `${Math.max(3, (c.value / max) * 100)}%`, backgroundColor: c.over ? '#B42318' : c.color }]} />
                  </View>
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline' }}><Text style={styles.catSub}>{c.n} request{c.n === 1 ? '' : 's'} · {c.departments.length} department{c.departments.length === 1 ? '' : 's'}</Text>{c.budget ? <DhText style={[styles.catSub, c.over ? { color: '#B42318', fontWeight: '800' } : null]} text={c.over ? ` · over budget by ${money(c.value - c.budget)}` : ` · ${money(c.remaining)} left of ${money(c.budget)}`} /> : null}</View>
                </View>
              </TouchableOpacity>
              {openCat === c.category_id && (
                <View style={styles.depts} testID={`spend-depts-${c.category_id}`}>
                  {!c.departments.length && <Text style={styles.muted}>No approved requests yet.</Text>}
                  {c.departments.map((d) => {
                    const key = `${c.category_id}|${d.department}`;
                    return (
                      <View key={d.department}>
                        <TouchableOpacity style={styles.deptRow} onPress={() => setOpenDept(openDept === key ? null : key)} testID={`spend-dept-${c.category_id}-${d.department.replace(/[^A-Z0-9]+/gi, '-')}`}>
                          <Ionicons name={openDept === key ? 'chevron-down' : 'chevron-forward'} size={14} color={Colors.textSecondary} />
                          <Text style={styles.deptName}>{d.department === 'UNASSIGNED' ? 'No department' : d.department}</Text>
                          <Text style={styles.deptN}>{d.n} req</Text>
                          <DhText style={styles.deptVal} text={money(d.value)} />
                        </TouchableOpacity>
                        {openDept === key && <View style={{ paddingLeft: 18, paddingBottom: 6 }}><Requests month={month} category={c.category_id} dept={d.department} /></View>}
                      </View>
                    );
                  })}
                </View>
              )}
            </View>
          ))}
          {data.by_department.length > 0 && (
            <View style={{ marginTop: 10 }}>
              <Text style={styles.eyebrow}>BY DEPARTMENT</Text>
              <View style={styles.chips}>{data.by_department.map((d) => <View key={d.department} style={styles.chip} testID={`spend-dept-pill-${d.department.replace(/[^A-Z0-9]+/gi, '-')}`}><Text style={styles.chipTxt}>{d.department === 'UNASSIGNED' ? 'No department' : d.department} <Text style={{ fontWeight: '900' }}>{money(d.value).replace('AED ', '')}</Text></Text></View>)}</View>
            </View>
          )}
          <Text style={[styles.muted, { marginTop: 14, fontSize: 10.5 }]}>{data.basis}</Text>
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  monthNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 14, paddingVertical: 8, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  navBtn: { padding: 6, borderRadius: 999, backgroundColor: '#FDF2F5' },
  monthLbl: { fontSize: 14, fontWeight: '900', color: Colors.textPrimary, minWidth: 90, textAlign: 'center' },
  totalCard: { backgroundColor: Colors.cardBackground, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14, marginBottom: 10 },
  eyebrow: { fontSize: 10, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 0.8, marginBottom: 4 },
  total: { fontSize: 26, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  muted: { fontSize: 12, color: Colors.textSecondary },
  catCard: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, marginBottom: 8, overflow: 'hidden' },
  catHead: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 12 },
  dot: { width: 9, height: 9, borderRadius: 5 },
  rowTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  name: { flex: 1, fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  val: { fontSize: 13.5, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  track: { height: 5, borderRadius: 3, backgroundColor: '#F1E5E8', marginTop: 5, overflow: 'hidden', position: 'relative' },
  budgetBar: { position: 'absolute', left: 0, top: 0, bottom: 0, borderRadius: 3, backgroundColor: '#E3D3D8' },
  bar: { position: 'absolute', left: 0, top: 0, bottom: 0, borderRadius: 3 },
  catSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 3 },
  depts: { borderTopWidth: 1, borderTopColor: '#F5EDF0', paddingHorizontal: 12, paddingVertical: 6, gap: 2 },
  deptRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8 },
  deptName: { flex: 1, fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  deptN: { fontSize: 11, color: Colors.textSecondary },
  deptVal: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  req: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: Colors.background, borderRadius: 10, padding: 10 },
  reqTop: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  reqNum: { fontSize: 12, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  reqType: { fontSize: 9.5, fontWeight: '800', color: '#0F6E9E', backgroundColor: '#E0F2FE', borderRadius: 999, paddingHorizontal: 6, paddingVertical: 1, textTransform: 'uppercase' },
  reqBranch: { fontSize: 11, color: Colors.textSecondary },
  reqLines: { fontSize: 11.5, color: Colors.textPrimary, marginTop: 2 },
  reqBy: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 1 },
  reqVal: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textPrimary },
});
