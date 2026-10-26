/** pt.431 — Agency scorecard for the travel desk: who answers fastest and who books cheapest over the last months
 *  (quotes received, reply time, cheapest-in-a-race wins, booking orders → e-ticket turnaround, booked fare per person). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, Chips, Pill, TRAVEL_BLUE } from '../../components/travel/shared';

const MONTHS = [{ key: '3', label: '3 months' }, { key: '6', label: '6 months' }, { key: '12', label: '12 months' }];
const hrs = (h: number | null | undefined) => (h == null ? '—' : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${Math.round(h)} h` : `${(h / 24).toFixed(1)} d`);
const n0 = (v: number | null | undefined) => (v == null ? '—' : Math.round(v).toLocaleString('en-US'));

function Highlight({ icon, label, row, value, color, testID }: { icon: any; label: string; row: any; value: string; color: string; testID: string }) {
  return (
    <View style={{ flex: 1, backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 4 }} testID={testID}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}><Ionicons name={icon} size={15} color={color} /><Text style={{ fontSize: 11, fontWeight: '800', color, textTransform: 'uppercase', letterSpacing: 0.4 }}>{label}</Text></View>
      <Text style={{ fontSize: 15, fontWeight: '800', color: Colors.textPrimary }} numberOfLines={1}>{row ? row.name : 'Not enough data yet'}</Text>
      <Text style={st.hint}>{row ? value : 'Shows once agencies have replied or booked'}</Text>
    </View>
  );
}

function AgencyRow({ a, fastest, cheapest }: { a: any; fastest: boolean; cheapest: boolean }) {
  const top = a.rank === 1;
  return (
    <View style={[st.card, { gap: 6 }, top && { borderColor: '#86EFAC' }]} testID={`score-row-${a.key}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Text style={{ fontSize: 13, fontWeight: '800', color: top ? '#15803D' : Colors.textSecondary, width: 28 }}>#{a.rank}</Text>
        <Text style={{ flex: 1, fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary }} numberOfLines={1} testID={`score-row-${a.key}-name`}>{a.name}</Text>
        {fastest && <Pill text="fastest reply" color="#0369A1" testID={`score-row-${a.key}-fastest`} />}
        {cheapest && <Pill text="cheapest" color="#15803D" testID={`score-row-${a.key}-cheapest`} />}
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 14 }}>
        <Stat label="Quotes" value={`${a.quotes}`} sub={`${a.trips} trip${a.trips === 1 ? '' : 's'} · used ${a.used}×`} testID={`score-row-${a.key}-quotes`} />
        <Stat label="Replies in" value={hrs(a.reply_hours)} sub={a.reply_n ? `median of ${a.reply_n}` : 'no reply timed yet'} testID={`score-row-${a.key}-reply`} />
        <Stat label="Cheapest quote" value={a.win_pct == null ? '—' : `${a.win_pct}%`} sub={a.races ? `${a.wins} of ${a.races} head-to-head` : 'no head-to-head yet'} testID={`score-row-${a.key}-win`} />
        <Stat label="Booking orders" value={`${a.orders}`} sub={a.orders ? `${a.tickets} e-ticket${a.tickets === 1 ? '' : 's'} back` : 'none sent'} testID={`score-row-${a.key}-orders`} />
        <Stat label="E-ticket in" value={hrs(a.ticket_hours)} sub={a.tickets ? 'order → ticket' : 'no ticket timed yet'} testID={`score-row-${a.key}-ticket`} />
        <Stat label="Booked fare / person" value={a.booked_fare_aed == null ? '—' : `AED ${n0(a.booked_fare_aed)}`} sub={a.booked ? `${a.booked} booking${a.booked === 1 ? '' : 's'}${a.book_win_pct != null ? ` · beat others ${a.book_win_pct}%` : ''}` : 'nothing booked yet'} testID={`score-row-${a.key}-fare`} />
      </View>
    </View>
  );
}

const Stat = ({ label, value, sub, testID }: { label: string; value: string; sub: string; testID: string }) => (
  <View style={{ minWidth: 96, gap: 1 }} testID={testID}>
    <Text style={{ fontSize: 10.5, color: Colors.textDisabled, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.3 }}>{label}</Text>
    <Text style={{ fontSize: 14, fontWeight: '800', color: Colors.textPrimary }}>{value}</Text>
    <Text style={st.hint}>{sub}</Text>
  </View>
);

export default function AgencyScorecard() {
  const [months, setMonths] = useState('6');
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get(`/travel/desk/agency-scorecard?months=${months}`); setD(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the scorecard'); } finally { setRefreshing(false); }
  }, [months]);
  useEffect(() => { setD(null); load(); }, [load]);
  const rows: any[] = d?.rows || [];
  const fastest = rows.find((r) => r.key === d?.fastest);
  const cheapest = rows.find((r) => r.key === d?.cheapest);
  return (
    <SafeAreaView style={st.container} testID="travel-scorecard">
      <View style={st.header}>
        <BackButton testID="travel-scorecard-back" />
        <View style={{ flex: 1 }}><Text style={st.headerTitle}>Agency scorecard</Text><Text style={st.headerSub}>Who answers fastest · who books cheapest</Text></View>
      </View>
      {err ? <View style={{ padding: 30, alignItems: 'center' }} testID="travel-scorecard-error"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={{ color: '#475569', marginTop: 10, textAlign: 'center' }}>{err}</Text></View> : (
        <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <Chips options={MONTHS} value={months} onChange={setMonths} testID="travel-scorecard-months" />
          {!d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (<>
            <Text style={st.hint} testID="travel-scorecard-summary">{d.quotes} quote{d.quotes === 1 ? '' : 's'} · {d.orders} booking order{d.orders === 1 ? '' : 's'} · {d.trips} trip{d.trips === 1 ? '' : 's'} since {d.since.split('-').reverse().join('/')}</Text>
            <View style={{ flexDirection: 'row', gap: 10 }}>
              <Highlight icon="flash-outline" label="Fastest reply" row={fastest} value={fastest ? `replies in ~${hrs(fastest.reply_hours)} (median of ${fastest.reply_n})` : ''} color="#0369A1" testID="travel-scorecard-fastest" />
              <Highlight icon="pricetag-outline" label="Books cheapest" row={cheapest} value={cheapest ? (cheapest.book_win_pct != null ? `booked below every other quote ${cheapest.book_win_pct}% of the time` : `cheapest quote ${cheapest.win_pct}% of head-to-heads`) : ''} color="#15803D" testID="travel-scorecard-cheapest" />
            </View>
            {rows.length === 0 && <View style={st.card}><Text style={{ color: Colors.textSecondary, fontSize: 13 }} testID="travel-scorecard-empty">No agency quotes or booking orders in this window yet. Send a quote request or a booking order from a trip and the agencies will start to appear here.</Text></View>}
            {rows.map((a) => <AgencyRow key={a.key} a={a} fastest={a.key === d.fastest} cheapest={a.key === d.cheapest} />)}
            {rows.length > 0 && <Text style={st.hint}>Ranked by how often the agency booked (or quoted) below every other agency on the same trip, then by reply speed. Reply time = quote request → quote received; e-ticket time = booking order → ticket received.</Text>}
          </>)}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
