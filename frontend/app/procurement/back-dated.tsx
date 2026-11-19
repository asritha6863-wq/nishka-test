/** pt.550 — Back-Date Report on the phone: every PO date change in a month — who, which PO, real date → PO date, days back, why.
 *  SuperAdmin, 007, Finance and the people allowed to back-date (same as the computer portal). */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { openRequest } from '../../components/procurement/shared';

type Row = { po_id: string; number: string; pr_id?: string; supplier?: string; branch?: string; at: string; at_display: string; created?: string; po_date?: string | null;
  days_back?: number | null; kind: 'set' | 'reset'; reason?: string; by?: { name?: string; employee_id?: string }; stage?: string; version?: number };
type Report = { month: string; month_label: string; rows: Row[]; summary: { changes: number; pos: number; resets: number; after_issue: number; max_days?: number | null; avg_days?: number | null; by_person: { name: string; count: number }[] } };
const STAGE: Record<string, string> = { draft: 'Draft', create: 'On Create PO', after_issue: 'After issue · PDF re-sent' };
const ym = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
const shift = (m: string, n: number) => { const [y, mo] = m.split('-').map(Number); return ym(new Date(y, mo - 1 + n, 1)); };

function Item({ r }: { r: Row }) {
  return (
    <TouchableOpacity style={s.card} onPress={() => r.pr_id && openRequest(r.pr_id)} testID={`backdated-row-${r.number}`}>
      <View style={s.top}>
        <View style={{ flex: 1 }}><Text style={s.num}>{r.number}</Text><Text style={s.meta}>{r.supplier || '—'} · {r.branch || '—'}</Text></View>
        {r.days_back != null && <View style={s.days}><Text style={s.daysTxt} testID={`backdated-days-${r.number}`}>{r.days_back} days back</Text></View>}
      </View>
      <Text style={s.line}>{r.kind === 'reset' ? 'Back to the real date' : `Real date ${r.created || '—'} → PO date `}{r.kind === 'set' && <Text style={s.date}>{r.po_date}</Text>}</Text>
      {!!r.reason && <Text style={s.reason}>“{r.reason}”</Text>}
      <Text style={s.meta}>{r.by?.name || '—'} · {r.at_display} · {STAGE[r.stage || ''] || r.stage}{r.version ? ` · v${r.version}` : ''}</Text>
    </TouchableOpacity>
  );
}

export default function BackDatedScreen() {
  const now = new Date(Date.now() + 4 * 3600e3).toISOString().slice(0, 7);
  const [month, setMonth] = useState(now);
  const [d, setD] = useState<Report | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async (m: string) => {
    setBusy(true);
    try { setD((await api.get(`/procurement/reports/back-dated?month=${m}`, { timeout: 30000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the report'); setD(null); } finally { setBusy(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(month); }, [load, month]));
  const sm = d?.summary;
  return (
    <SafeAreaView style={s.container} testID="backdated-screen">
      <View style={s.header}><BackButton testID="backdated-back" /><View style={{ flex: 1 }}><Text style={s.title}>Back-dated POs</Text><Text style={s.sub}>Who changed the PO date, how many days back, and why</Text></View></View>
      <View style={s.monthRow}>
        <TouchableOpacity onPress={() => setMonth(shift(month, -1))} style={s.arrow} testID="backdated-prev"><Ionicons name="chevron-back" size={18} color={Colors.textPrimary} /></TouchableOpacity>
        <Text style={s.month} testID="backdated-month">{d?.month_label || month}</Text>
        <TouchableOpacity onPress={() => month < now && setMonth(shift(month, 1))} style={[s.arrow, month >= now && { opacity: 0.3 }]} disabled={month >= now} testID="backdated-next"><Ionicons name="chevron-forward" size={18} color={Colors.textPrimary} /></TouchableOpacity>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, gap: 10, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={busy} onRefresh={() => load(month)} />}>
        {!!err && <Text style={s.err} testID="backdated-error">{err}</Text>}
        {!d && busy && <ActivityIndicator color={Colors.primary} />}
        {sm && (
          <View style={s.totals} testID="backdated-summary">
            <Text style={s.big}>{sm.changes} change{sm.changes === 1 ? '' : 's'} · {sm.pos} PO{sm.pos === 1 ? '' : 's'}</Text>
            <Text style={s.meta}>{sm.max_days != null ? `Most ${sm.max_days} days back · average ${sm.avg_days}` : 'No back dates'}{sm.after_issue ? ` · ${sm.after_issue} after issue` : ''}{sm.resets ? ` · ${sm.resets} back to the real date` : ''}</Text>
            {!!sm.by_person.length && <Text style={s.meta}>By {sm.by_person.map((p) => `${p.name} (${p.count})`).join(', ')}</Text>}
          </View>
        )}
        {d && !d.rows.length && <Text style={s.empty} testID="backdated-empty">No back-dated POs in {d.month_label}.</Text>}
        {d?.rows.map((r) => <Item key={`${r.po_id}-${r.at}`} r={r} />)}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary },
  monthRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 14, paddingTop: 10 },
  arrow: { padding: 6, borderRadius: 18, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  month: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary, minWidth: 130, textAlign: 'center' },
  err: { color: '#B91C1C', fontWeight: '700' },
  totals: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 3 },
  big: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 20 },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 4 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary },
  days: { backgroundColor: '#FEF3C7', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 3 },
  daysTxt: { fontSize: 11.5, fontWeight: '800', color: '#B45309' },
  line: { fontSize: 12.5, color: Colors.textPrimary },
  date: { fontWeight: '800', color: '#B45309' },
  reason: { fontSize: 12.5, color: Colors.textPrimary, fontStyle: 'italic' },
});
