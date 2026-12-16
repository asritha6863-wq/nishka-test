import React, { useCallback, useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../components/hr/charts';
import { icApi, icErr, saveBase64 } from '../../services/icApi';
import { tr } from '../../i18n';

/** The Internal Controller's home: what waits for me, the budget state, my units. */
export default function IcHome() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => { try { setErr(''); setD(await icApi.dashboard()); } catch (e) { setErr(icErr(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const tiles = d ? [
    { k: 'purchases_waiting', label: 'Purchases waiting', route: '/ic/purchases', color: '#C2185B' },
    { k: 'po_checks_waiting', label: 'PO checks for me', route: '/procurement', color: '#6A1B9A' },
  ] : [];
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page}>
        <Text style={s.h1}>{tr("Internal Control")}</Text>
        <Text style={s.sub}>{tr("Money, budgets, purchases and the books, checked before top management approves.")}</Text>
        {!!err && <Text style={s.err} testID="ic-error">{err}</Text>}
        {!d && !err && <ActivityIndicator color={ROSE} />}
        {d && (<>
          <View style={s.grid}>{tiles.map(t => (
            <TouchableOpacity key={t.k} style={s.tile} onPress={() => router.push(t.route as any)} testID={`ic-tile-${t.k}`}>
              <Text style={[s.num, { color: t.color }]}>{d.counts[t.k]}</Text><Text style={s.tl}>{tr(t.label)}</Text></TouchableOpacity>))}</View>
          <TouchableOpacity onPress={() => router.push('/ic/budget' as any)} testID="ic-budget-card">
            <Card style={{ marginTop: 12, borderColor: d.budget.state === 'approved' ? '#2E7D32' : '#C62828' }}><Text style={s.h2}>{tr("Budget")}</Text>
              <Text style={[s.big, { color: d.budget.state === 'approved' ? '#2E7D32' : '#C62828' }]} testID="ic-budget-state">{d.budget.label}</Text>
              {d.budget_waiting_for_chairman.length > 0 && <Text style={s.note}>{tr("Waiting for the Chairman:")} {d.budget_waiting_for_chairman.join(', ')}</Text>}</Card></TouchableOpacity>
          <Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Accounts & reports")}</Text>
            <View style={s.grid}>{([['Books import', '/ic/books'], ['Trial balance', '/ic/books/trial-balance'], ['Ledger', '/ic/books/ledger'], ['Profit & loss', '/ic/books/profit-loss'], ['Balance sheet', '/ic/books/balance-sheet'], ['Budget vs actual', '/ic/books/budget-vs-actual']] as const).map(([l, r]) => (
              <TouchableOpacity key={r} style={[s.tile, { padding: 14 }]} onPress={() => router.push(r as any)} testID={`ic-books-card-${r.split('/').pop()}`}><Text style={[s.txt, { fontWeight: '800' }]}>{l} →</Text></TouchableOpacity>))}</View></Card>
          <Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("Units under me")}</Text>
            {d.units.length === 0 ? <Text style={s.note}>{tr("No unit is assigned to you yet. The Admin assigns them.")}</Text> : <Text style={s.txt}>{d.units.join(' · ')}</Text>}</Card>
          <Card style={{ marginTop: 12 }}><Text style={s.h2}>{tr("My data")}</Text>
            <TouchableOpacity style={s.btn} testID="ic-backup" onPress={async () => { try { const r = await icApi.backup(); saveBase64(r.filename, r.content_base64, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'); } catch (e) { setErr(icErr(e)); } }}><Text style={s.btnTxt}>{tr("Download Excel backup")}</Text></TouchableOpacity></Card>
        </>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 }, tile: { flexGrow: 1, flexBasis: 180, backgroundColor: '#fff', borderRadius: 14, padding: 18, borderWidth: 1, borderColor: '#f0dde3' }, num: { fontSize: 34, fontWeight: '800' }, tl: { color: MUTED, marginTop: 4 },
  big: { fontSize: 18, fontWeight: '800' }, txt: { color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 4 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '800' },
});
