/** pt.354 — travel desk queue on the phone: everything waiting for the desk, with SLA / passport / confirmation flags */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, StatusPill, Pill, Chips, Amt, notify, ddmmyyyy, hoursText, routeText, TRAVEL_BLUE } from '../../components/travel/shared';

const FILTERS = [{ key: 'all', label: 'All' }, { key: 'with_travel_desk', label: 'Need options' }, { key: 'options_sent', label: 'Options sent' }, { key: 'option_selected', label: 'To book' }, { key: 'pending_reapproval', label: 'Re-approval' }, { key: 'booked', label: 'Booked' }, { key: 'closed', label: 'Billed / closed' }];

export default function TravelDeskQueue() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [f, setF] = useState('all');
  const [who, setWho] = useState('');   // pt.368 — handler filter: '' all · 'unassigned' · employee_id
  const [busy, setBusy] = useState('');
  const [plan, setPlan] = useState<any>(null);   // pt.371 — last rebalance result
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get('/travel/desk/queue?include_closed=1'); setD(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the queue'); } finally { setRefreshing(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const w = d?.workload || { members: [], unassigned: 0, me: '', can_assign: false };
  const deskIds = new Set((w.members || []).map((m: any) => m.employee_id));
  const rows = (d?.queue || []).filter((r: any) => f === 'all' ? !['bill_submitted', 'paid', 'cancelled'].includes(r.status) : f === 'closed' ? ['bill_submitted', 'paid', 'cancelled'].includes(r.status) : r.status === f)
    .filter((r: any) => !who ? true : who === 'unassigned' ? !deskIds.has(r.desk_handler?.employee_id) : r.desk_handler?.employee_id === who);
  const c = d?.counts || {};
  const take = async (r: any) => {
    setBusy(r.trip_id);
    try { await api.post(`/travel/requests/${r.trip_id}/desk-assign`, { employee_id: w.me }); notify('Taken', `${r.number} is yours now`); load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not take the trip'); } finally { setBusy(''); }
  };
  const rebalance = async () => {
    setBusy('rebalance');
    try { const r = await api.post('/travel/desk/rebalance', {}); setPlan(r.data); notify('Desk load', r.data.note); load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not rebalance'); } finally { setBusy(''); }
  };
  const workChips = [{ key: '', label: 'Everyone' }, ...(w.members || []).map((m: any) => ({ key: m.employee_id, label: `${m.employee_id === w.me ? 'Me' : (m.name || '').split(' ')[0]} · ${m.active}` })), { key: 'unassigned', label: `Unassigned · ${w.unassigned || 0}` }];
  return (
    <SafeAreaView style={st.container} testID="travel-desk-queue">
      <View style={st.header}>
        <BackButton testID="desk-back" onPress={() => (router.canGoBack() ? router.back() : router.replace('/travel' as any))} />
        <View style={{ flex: 1 }}><Text style={st.headerTitle}>Travel desk</Text><Text style={st.headerSub}>{d ? `${c.with_travel_desk || 0} need options · ${c.option_selected || 0} to book · ${c.sla_breached || 0} over SLA` : ' '}</Text></View>
      </View>
      {err ? <View style={{ padding: 20 }}><View style={st.warn}><Text style={st.warnTxt} testID="desk-error">{err}</Text></View></View> : !d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <Chips options={FILTERS} value={f} onChange={setF} testID="desk-filter" />
          {!!w.alert && (
            <View style={[st.warn, { flexDirection: 'row', alignItems: 'center', gap: 8 }]} testID="desk-load-alert">
              <Ionicons name="scale-outline" size={16} color="#B45309" /><Text style={[st.warnTxt, { flex: 1 }]}>{w.alert.note}</Text>
            </View>
          )}
          {(w.members || []).length > 0 && (
            <View style={{ gap: 6 }} testID="desk-workload">
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Text style={[st.hint, { flex: 1 }]}>Desk workload · active trips per handler</Text>
                {w.can_rebalance && (
                  <TouchableOpacity onPress={rebalance} disabled={busy === 'rebalance'} style={{ flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 5, paddingHorizontal: 10, borderRadius: 999, backgroundColor: w.alert ? '#B45309' : TRAVEL_BLUE }} testID="desk-rebalance">
                    <Ionicons name="git-compare-outline" size={14} color="#fff" /><Text style={{ color: '#fff', fontSize: 11.5, fontWeight: '800' }}>{busy === 'rebalance' ? 'Spreading…' : 'Spread the load'}</Text>
                  </TouchableOpacity>
                )}
              </View>
              <Chips options={workChips} value={who} onChange={setWho} testID="desk-workload-filter" />
              {!!plan && (
                <View style={[st.info, { gap: 3 }]} testID="desk-rebalance-result">
                  <Text style={[st.infoTxt, { fontWeight: '800' }]}>{plan.note}</Text>
                  {(plan.moves || []).map((m: any) => <Text key={m.trip_id} style={st.infoTxt} testID={`desk-rebalance-move-${m.number}`}>{m.number} · {m.from ? `${(m.from.name || '').split(' ')[0]} → ` : 'unassigned → '}{(m.to?.name || '').split(' ')[0]}</Text>)}
                  <Text style={st.hint}>After: {(plan.after || []).map((a: any) => `${(a.name || a.employee_id).split(' ')[0]} ${a.active}`).join(' · ')}</Text>
                </View>
              )}
            </View>
          )}
          {rows.length === 0 && <View style={st.card}><Text style={{ color: Colors.textSecondary, fontSize: 13 }} testID="desk-empty">Nothing here right now.</Text></View>}
          {rows.map((r: any) => (
            <TouchableOpacity key={r.trip_id} style={[st.card, r.sla?.breached && { borderColor: '#FCA5A5' }]} onPress={() => router.push(`/travel/${r.trip_id}` as any)} testID={`desk-row-${r.number}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{r.number}</Text>
                {r.urgent && <Text style={{ color: '#DC2626', fontSize: 11, fontWeight: '800' }}>⚡ urgent</Text>}
                <View style={{ flex: 1 }} /><StatusPill status={r.status} />
              </View>
              <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.textPrimary }}>{routeText(r)}</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{ddmmyyyy(r.depart_date)}{r.return_date ? ` – ${ddmmyyyy(r.return_date)}` : ''}{r.days_to_travel != null ? ` · in ${r.days_to_travel} d` : ''} · {r.request_type === 'group' ? `${r.traveler_count} travelers` : r.travelers?.[0]?.name} · by {r.requested_by?.name}</Text>
              <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                {r.sla?.limit_hours != null && <Pill text={`${hoursText(r.sla.hours)} at step`} color={r.sla.breached ? '#DC2626' : '#6B7280'} />}
                {r.unconfirmed?.length > 0 && <Pill text={`unconfirmed: ${r.unconfirmed.join(', ')}`} color="#D97706" />}
                {r.incomplete?.length > 0 && <Pill text={`incomplete: ${r.incomplete.join(', ')}`} color="#DC2626" />}
                {r.desk_handler ? <Pill text={`${r.desk_handler.employee_id === w.me ? 'you' : r.desk_handler.name}`} color={r.desk_handler.employee_id === w.me ? TRAVEL_BLUE : '#6B7280'} testID={`desk-handler-${r.number}`} />
                  : !['bill_submitted', 'paid', 'cancelled'].includes(r.status) && deskIds.has(w.me) && (
                    <TouchableOpacity onPress={() => take(r)} disabled={busy === r.trip_id} style={{ paddingVertical: 3, paddingHorizontal: 10, borderRadius: 999, backgroundColor: TRAVEL_BLUE }} testID={`desk-take-${r.number}`}>
                      <Text style={{ color: '#fff', fontSize: 11, fontWeight: '800' }}>{busy === r.trip_id ? '…' : 'Take'}</Text>
                    </TouchableOpacity>
                  )}
                <View style={{ flex: 1 }} />
                {r.selection_total > 0 && <Amt v={r.bill_total ?? r.selection_total} cur={r.currency} size={13} />}
              </View>
              {r.passport_warnings?.length > 0 && <View style={st.warn}>{r.passport_warnings.map((w: string, i: number) => <Text key={i} style={st.warnTxt}>{w}</Text>)}</View>}
            </TouchableOpacity>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
