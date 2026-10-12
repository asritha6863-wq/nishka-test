/** pt.354 — travel desk queue on the phone: everything waiting for the desk, with SLA / passport / confirmation flags */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, StatusPill, Pill, Chips, Amt, ddmmyyyy, hoursText, TRAVEL_BLUE } from '../../components/travel/shared';

const FILTERS = [{ key: 'all', label: 'All' }, { key: 'with_travel_desk', label: 'Need options' }, { key: 'options_sent', label: 'Options sent' }, { key: 'option_selected', label: 'To book' }, { key: 'pending_reapproval', label: 'Re-approval' }, { key: 'booked', label: 'Booked' }, { key: 'closed', label: 'Billed / closed' }];

export default function TravelDeskQueue() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [f, setF] = useState('all');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get('/travel/desk/queue?include_closed=1'); setD(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the queue'); } finally { setRefreshing(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const rows = (d?.queue || []).filter((r: any) => f === 'all' ? !['bill_submitted', 'paid', 'cancelled'].includes(r.status) : f === 'closed' ? ['bill_submitted', 'paid', 'cancelled'].includes(r.status) : r.status === f);
  const c = d?.counts || {};
  return (
    <SafeAreaView style={st.container} testID="travel-desk-queue">
      <View style={st.header}>
        <BackButton testID="desk-back" onPress={() => (router.canGoBack() ? router.back() : router.replace('/travel' as any))} />
        <View style={{ flex: 1 }}><Text style={st.headerTitle}>Travel desk</Text><Text style={st.headerSub}>{d ? `${c.with_travel_desk || 0} need options · ${c.option_selected || 0} to book · ${c.sla_breached || 0} over SLA` : ' '}</Text></View>
      </View>
      {err ? <View style={{ padding: 20 }}><View style={st.warn}><Text style={st.warnTxt} testID="desk-error">{err}</Text></View></View> : !d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <Chips options={FILTERS} value={f} onChange={setF} testID="desk-filter" />
          {rows.length === 0 && <View style={st.card}><Text style={{ color: Colors.textSecondary, fontSize: 13 }} testID="desk-empty">Nothing here right now.</Text></View>}
          {rows.map((r: any) => (
            <TouchableOpacity key={r.trip_id} style={[st.card, r.sla?.breached && { borderColor: '#FCA5A5' }]} onPress={() => router.push(`/travel/${r.trip_id}` as any)} testID={`desk-row-${r.number}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{r.number}</Text>
                {r.urgent && <Text style={{ color: '#DC2626', fontSize: 11, fontWeight: '800' }}>⚡ urgent</Text>}
                <View style={{ flex: 1 }} /><StatusPill status={r.status} />
              </View>
              <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.textPrimary }}>{r.from_city} → {r.to_city}</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{ddmmyyyy(r.depart_date)}{r.return_date ? ` – ${ddmmyyyy(r.return_date)}` : ''}{r.days_to_travel != null ? ` · in ${r.days_to_travel} d` : ''} · {r.request_type === 'group' ? `${r.traveler_count} travelers` : r.travelers?.[0]?.name} · by {r.requested_by?.name}</Text>
              <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                {r.sla?.limit_hours != null && <Pill text={`${hoursText(r.sla.hours)} at step`} color={r.sla.breached ? '#DC2626' : '#6B7280'} />}
                {r.unconfirmed?.length > 0 && <Pill text={`unconfirmed: ${r.unconfirmed.join(', ')}`} color="#D97706" />}
                {r.incomplete?.length > 0 && <Pill text={`incomplete: ${r.incomplete.join(', ')}`} color="#DC2626" />}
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
