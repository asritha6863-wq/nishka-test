/** pt.330 — Finance / IT / management register of JewelStep payment-mode corrections: month · store · cashier filters,
 *  Excel download, repeat-offender alerts (same cashier ≥ N corrections in the window). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api, authedUrl } from '../../services/api';
import Colors from '../../constants/Colors';
import { CoachingPanel } from '../../components/tickets/CoachingPanel';
import { DownloadOnly } from '../../components/DownloadOnly';

type Row = { ticket_id: string; store: string; raised_ddmm: string; raised_by: string; raised_by_id: string; invoice_no: string; invoice_date_ddmm: string; amount: number; wrong_mode: string; correct_mode: string; tier: string; tier_label: string; approver: string | null; approved_ddmm: string; corrected_ddmm: string; status: string; repeat_alert: number | null };
type Offender = { cashier_id: string; cashier: string; store: string; count: number; amount: number; late: number; last_ddmm: string; alerted_ddmm: string; alerted_to: string[]; alert_id?: string | null; coaching?: any; review?: any; can_coach?: boolean; can_review?: boolean };

const TIER: Record<string, string> = { same_day: '#047857', within_3: '#B45309', late: '#B91C1C' };
const shiftMonth = (ym: string, d: number) => { const [y, m] = ym.split('-').map(Number); const t = new Date(Date.UTC(y, m - 1 + d, 1)); return `${t.getUTCFullYear()}-${String(t.getUTCMonth() + 1).padStart(2, '0')}`; };
const thisMonth = () => new Date().toISOString().slice(0, 7);
const aed = (v: number) => `AED ${Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`;

function Chip({ label, on, onPress, testID }: { label: string; on: boolean; onPress: () => void; testID: string }) {
  return <TouchableOpacity onPress={onPress} style={[styles.chip, on && styles.chipOn]} testID={testID}><Text style={[styles.chipTxt, on && styles.chipTxtOn]}>{label}</Text></TouchableOpacity>;
}

export default function PmRegisterScreen() {
  const router = useRouter();
  const [month, setMonth] = useState(thisMonth());
  const [store, setStore] = useState('');
  const [cashier, setCashier] = useState('');
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.get('/payment-corrections', { params: { month, store: store || undefined, cashier: cashier || undefined }, timeout: 20000 });
      setData(r.data); setError('');
    } catch (e: any) { setError(e?.response?.data?.detail || 'Could not load the register'); }
    finally { setLoading(false); }
  }, [month, store, cashier]);
  useEffect(() => { load(); }, [load]);

  const excel = () => {
    const base = (api.defaults.baseURL || '').replace(/\/$/, '');
    const q = `month=${month}${store ? `&store=${encodeURIComponent(store)}` : ''}${cashier ? `&cashier=${encodeURIComponent(cashier)}` : ''}`;
    Linking.openURL(authedUrl(`${base}/payment-corrections/excel?${q}`)).catch(() => {});
  };
  const rows: Row[] = data?.rows || [];
  const rep = data?.repeat;
  const tiles: [string, string, string][] = data ? [['Corrections', String(data.total), 'pm-sum-total'], ['Amount', aed(data.amount), 'pm-sum-amount'], ['Late', String(data.late), 'pm-sum-late'], ['Open', String(data.open), 'pm-sum-open'], ['Corrected', String(data.corrected), 'pm-sum-corrected']] : [];
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.back} testID="pm-register-back"><Ionicons name="arrow-back" size={22} color={Colors.textPrimary} /></TouchableOpacity>
        <View style={{ flex: 1 }}>
          <Text style={styles.h1}>Payment-mode corrections</Text>
          <Text style={styles.h2} numberOfLines={2}>{data?.register_rule || 'JewelStep corrections register'}</Text>
        </View>
        <DownloadOnly><TouchableOpacity onPress={excel} style={styles.excelBtn} testID="pm-excel"><Ionicons name="download-outline" size={16} color="#fff" /><Text style={styles.excelTxt}>Excel</Text></TouchableOpacity></DownloadOnly>
      </View>
      <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />} testID="pm-register">
        <View style={styles.monthRow}>
          <TouchableOpacity onPress={() => setMonth(shiftMonth(month, -1))} style={styles.nav} testID="pm-prev"><Ionicons name="chevron-back" size={20} color={Colors.textPrimary} /></TouchableOpacity>
          <Text style={styles.month} testID="pm-month">{data?.label || month}</Text>
          <TouchableOpacity onPress={() => shiftMonth(month, 1) <= thisMonth() && setMonth(shiftMonth(month, 1))} style={[styles.nav, shiftMonth(month, 1) > thisMonth() && { opacity: 0.3 }]} testID="pm-next"><Ionicons name="chevron-forward" size={20} color={Colors.textPrimary} /></TouchableOpacity>
        </View>
        {!!(data?.stores || []).length && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips} testID="pm-stores">
            <Chip label="All stores" on={!store} onPress={() => setStore('')} testID="pm-store-all" />
            {(data.stores as string[]).map((s) => <Chip key={s} label={s} on={store === s} onPress={() => setStore(store === s ? '' : s)} testID={`pm-store-${s}`} />)}
          </ScrollView>
        )}
        {!!(data?.cashiers || []).length && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips} testID="pm-cashiers">
            <Chip label="All cashiers" on={!cashier} onPress={() => setCashier('')} testID="pm-cashier-all" />
            {(data.cashiers as any[]).map((c) => <Chip key={c.employee_id} label={`${c.name} · ${c.count}`} on={cashier === c.employee_id} onPress={() => setCashier(cashier === c.employee_id ? '' : c.employee_id)} testID={`pm-cashier-${c.employee_id}`} />)}
          </ScrollView>
        )}
        {loading && !data ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : error ? <Text style={styles.error} testID="pm-error">{error}</Text> : data && (
          <>
            <View style={styles.tiles} testID="pm-tiles">
              {tiles.map(([label, v, tid]) => <View key={label} style={styles.tile} testID={tid}><Text style={styles.tileN} numberOfLines={1}>{v}</Text><Text style={styles.tileL}>{label}</Text></View>)}
            </View>
            {!!rep && (
              <View style={[styles.repeat, !rep.offenders?.length && { backgroundColor: '#F9FAFB', borderColor: '#E5E7EB' }]} testID="pm-repeat">
                <Text style={styles.repeatTitle}>Repeat corrections · since {rep.since_ddmm}</Text>
                <Text style={styles.repeatRule}>{rep.rule}</Text>
                {!rep.offenders?.length ? <Text style={styles.empty} testID="pm-repeat-empty">No cashier has reached {rep.threshold} corrections in the last {rep.window_days} days.</Text>
                  : (rep.offenders as Offender[]).map((o) => (
                    <View key={o.cashier_id} style={styles.offender} testID={`pm-repeat-${o.cashier_id}`}>
                      <TouchableOpacity onPress={() => setCashier(o.cashier_id)} style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }} testID={`pm-repeat-open-${o.cashier_id}`}>
                        <Ionicons name="repeat" size={16} color="#B91C1C" />
                        <Text style={styles.offenderTxt}><Text style={{ fontWeight: '800' }}>{o.cashier}</Text> · {o.store} · {o.count} corrections · {aed(o.amount)}{o.late ? ` · ${o.late} late` : ''} · last {o.last_ddmm}{o.alerted_ddmm ? `\nAlerted ${o.alerted_ddmm} → ${o.alerted_to.join(', ')}` : '\nNot alerted yet'}</Text>
                      </TouchableOpacity>
                      {!!o.alert_id && <CoachingPanel alert={o as any} compact idSuffix={o.cashier_id} onDone={load} />}
                    </View>
                  ))}
                {!!rep.coaching_rule && <Text style={styles.repeatRule} testID="pm-coaching-rule">{rep.coaching_rule}</Text>}
                {!!(rep.watch || []).length && <Text style={styles.watch} testID="pm-repeat-watch">One away: {(rep.watch as Offender[]).map((w) => `${w.cashier} (${w.count})`).join(', ')}</Text>}
              </View>
            )}
            <Text style={styles.section}>Corrections · {rows.length}</Text>
            {rows.length === 0 ? <Text style={styles.empty} testID="pm-empty">No payment-mode corrections for this selection.</Text>
              : rows.map((r) => (
                <TouchableOpacity key={r.ticket_id} style={styles.row} onPress={() => router.push(`/tickets/${r.ticket_id}`)} testID={`pm-row-${r.ticket_id}`}>
                  <View style={styles.rowTop}>
                    <Text style={styles.rowId}>{r.ticket_id}</Text>
                    <View style={[styles.badge, { backgroundColor: TIER[r.tier] || '#6B7280' }]}><Text style={styles.badgeTxt}>{r.tier_label}</Text></View>
                    {!!r.repeat_alert && <View style={[styles.badge, { backgroundColor: '#7F1D1D' }]} testID={`pm-row-repeat-${r.ticket_id}`}><Text style={styles.badgeTxt}>REPEAT ×{r.repeat_alert}</Text></View>}
                    <View style={{ flex: 1 }} />
                    <Text style={styles.rowAmt}>{aed(r.amount)}</Text>
                  </View>
                  <Text style={styles.rowTxt}>{r.store} · Inv {r.invoice_no} ({r.invoice_date_ddmm}) · {r.wrong_mode} → <Text style={{ fontWeight: '800' }}>{r.correct_mode}</Text></Text>
                  <Text style={styles.rowMeta}>Raised {r.raised_ddmm} by {r.raised_by} · {r.approver ? `approver ${r.approver}${r.approved_ddmm ? ` (${r.approved_ddmm})` : ' (waiting)'}` : 'no approver'} · {r.corrected_ddmm ? `corrected ${r.corrected_ddmm}` : 'not corrected yet'} · {r.status.replace(/_/g, ' ')}</Text>
                </TouchableOpacity>
              ))}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#FAF7F7' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#F1E8E8' },
  back: { padding: 6 },
  h1: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  h2: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  excelBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#1F2937', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8 },
  excelTxt: { color: '#fff', fontWeight: '800', fontSize: 12 },
  monthRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, marginBottom: 10 },
  nav: { padding: 6 },
  month: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary, minWidth: 150, textAlign: 'center' },
  chips: { gap: 6, paddingBottom: 8 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#7F1D1D', borderColor: '#7F1D1D' },
  chipTxt: { fontSize: 12, color: Colors.textPrimary, fontWeight: '600' },
  chipTxtOn: { color: '#fff' },
  tiles: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 },
  tile: { width: '31%', flexGrow: 1, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#F1E8E8', paddingVertical: 10, paddingHorizontal: 8, alignItems: 'center' },
  tileN: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  tileL: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  repeat: { borderWidth: 1, borderColor: '#FCA5A5', backgroundColor: '#FEF2F2', borderRadius: 12, padding: 12, marginBottom: 12 },
  repeatTitle: { fontSize: 13.5, fontWeight: '800', color: '#7F1D1D' },
  repeatRule: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, marginBottom: 8 },
  offender: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginBottom: 6 },
  offenderTxt: { flex: 1, fontSize: 12.5, color: Colors.textPrimary, lineHeight: 18 },
  watch: { fontSize: 11.5, color: '#B45309', marginTop: 4, fontWeight: '600' },
  section: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginTop: 4, marginBottom: 8 },
  empty: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 8 },
  row: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: '#F1E8E8', padding: 12, marginBottom: 8 },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginBottom: 4 },
  rowId: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  badge: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6 },
  badgeTxt: { color: '#fff', fontSize: 10, fontWeight: '800' },
  rowAmt: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  rowTxt: { fontSize: 12.5, color: Colors.textPrimary },
  rowMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3, lineHeight: 16 },
  error: { color: '#B91C1C', fontSize: 13, marginTop: 30, textAlign: 'center' },
});
