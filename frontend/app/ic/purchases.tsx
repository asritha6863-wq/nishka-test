import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../components/hr/charts';
import { icApi, icErr } from '../../services/icApi';
import { tr } from '../../i18n';

const COL: Record<string, string> = { ok: '#2E7D32', warn: '#F57C00', over: '#C62828', no_budget: '#C62828', not_approved: '#C62828', no_year: '#C62828' };
const nice = (v: string) => Number(v).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const msg = (e: any) => { const d = e?.response?.data?.detail; return typeof d === 'string' ? d : icErr(e); };

/** Purchase Approvals: the IC reviews each purchase request with its department's yearly budget. The decision uses the existing procurement actions. */
export default function IcPurchases() {
  const [tab, setTab] = useState<'waiting' | 'done'>('waiting');
  const [q, setQ] = useState('');
  const [data, setData] = useState<any>(null);
  const [open, setOpen] = useState<any>(null);
  const [note, setNote] = useState('');
  const [err, setErr] = useState(''); const [okMsg, setOkMsg] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); setData(await icApi.purchaseQueue(tab, q)); } catch (e) { setErr(msg(e)); } }, [tab, q]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const show = async (id: string) => { try { setErr(''); setOkMsg(''); setNote(''); setOpen(await icApi.purchasePanel(id)); } catch (e) { setErr(msg(e)); } };
  const act = async (what: 'approve' | 'return' | 'reject') => {
    setBusy(true); setErr('');
    try { await icApi.purchaseAct(open.request.pr_id, what, note); setOkMsg(what === 'approve' ? 'Approved' : what === 'return' ? 'Returned to the requester' : 'Rejected'); setOpen(null); await load(); }
    catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };
  const b = open?.budget;
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Purchase approvals")}</Text>
        <Text style={s.sub}>{tr("Review each request with its department's budget for the year.")}</Text>
        {!!err && <Text style={s.err} testID="pa-error">{err}</Text>}
        {!!okMsg && <Text style={s.ok} testID="pa-ok">{okMsg}</Text>}
        <View style={s.wrap}>{(['waiting', 'done'] as const).map(k => (<TouchableOpacity key={k} style={[s.chip, tab === k && s.chipOn]} onPress={() => { setTab(k); setOpen(null); }} testID={`pa-tab-${k}`}>
          <Text style={[s.chipTxt, tab === k && { color: '#fff' }]}>{k === 'waiting' ? 'Waiting for me' : 'Done by me'}{data ? ` (${data.counts[k]})` : ''}</Text></TouchableOpacity>))}</View>
        <TextInput style={s.in} placeholder={tr("Search number, department, person or item")} value={q} onChangeText={setQ} onSubmitEditing={load} testID="pa-search" />
        {!data && !err && <ActivityIndicator color={ROSE} />}
        {data && data.items.length === 0 && <Text style={s.note}>{tr("Nothing here.")}</Text>}
        {(data?.items || []).map((r: any) => (
          <TouchableOpacity key={r.pr_id} onPress={() => show(r.pr_id)} testID={`pa-row-${r.pr_id}`}><Card style={{ marginTop: 10 }}>
            <Text style={s.name}>{r.number} <Text style={s.note}>· {r.department} · {r.requested_by}</Text></Text><Text style={s.note}>{nice(r.est_total)} AED · {r.lines} item(s) · {r.status}</Text></Card></TouchableOpacity>))}

        {open && (<Card style={{ marginTop: 16 }}>
          <Text style={s.h2}>{open.request.number} · {open.request.department}</Text>
          <Text style={s.note}>{tr("Requested by")} {open.request.requested_by} · {nice(open.request.est_total)} AED · {open.request.status}</Text>
          {open.request.lines.map((l: any, i: number) => <Text key={i} style={s.txt}>• {l.description} · {l.qty} {l.unit || ''} × {l.unit_price}</Text>)}
          <View style={[s.panel, { borderColor: COL[b.flag] }]} testID="pa-budget">
            <Text style={[s.h2, { color: COL[b.flag] }]}>{b.note}</Text>
            <Text style={s.note}>{b.year ? `${b.year.name} · ` : ''}Approved budget {nice(b.approved)} · Spent {nice(b.spent)} · Committed {nice(b.committed)}</Text>
            <Text style={s.note}>{tr("This request")} {nice(b.this_request)} · Remaining {nice(b.remaining)} · Remaining after this request {nice(b.remaining_after)}{b.pct_used_after != null ? ` · ${b.pct_used_after}% used after` : ''}</Text></View>
          <Text style={s.note}>{tr("Requester, last 12 months:")} {open.requester.requests_12m} requests ({nice(open.requester.total_12m)} AED), {open.requester.rejected_12m} rejected.</Text>
          {open.request.history.length > 0 && <View style={{ marginTop: 6 }}>{open.request.history.map((h: any, i: number) => <Text key={i} style={s.note}>{String(h.at || '').slice(0, 16).replace('T', ' ')} · {h.by} · {h.action}{h.note ? ` · ${h.note}` : ''}</Text>)}</View>}
          {open.can_act_here && tab === 'waiting' && (<View style={{ marginTop: 10 }}>
            <TextInput style={s.in} placeholder={tr("Note (required to return or reject)")} value={note} onChangeText={setNote} testID="pa-note" />
            <View style={s.row}>
              <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={() => act('approve')} testID="pa-approve"><Text style={s.btnTxt}>{tr("Approve")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, { backgroundColor: '#F57C00' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={() => act('return')} testID="pa-return"><Text style={s.btnTxt}>{tr("Return")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={() => act('reject')} testID="pa-reject"><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity></View></View>)}
        </Card>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 900, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 6 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 10 }, row: { flexDirection: 'row', gap: 10, marginTop: 10, flexWrap: 'wrap' }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' },
  name: { fontSize: 15, fontWeight: '800', color: INK }, txt: { color: INK, fontSize: 13, marginTop: 3 }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' }, panel: { borderWidth: 2, borderRadius: 12, padding: 12, marginVertical: 10 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 20 }, btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginBottom: 10 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13 },
});
