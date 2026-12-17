/** pt.353 — Travel home: my trips, my approvals, options to choose, passport details to confirm; desk / Accounts shortcuts */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, StatusPill, Amt, Pill, ddmmyyyy, dateTime, routeText, GROUND_MODE, TRAVEL_BLUE } from '../../components/travel/shared';

import { TopBar } from '../../components/ui/TopBar';
const CLAIM_COLOR: Record<string, string> = { submitted: '#0369A1', approved: '#7C3AED', returned: '#D97706', rejected: '#DC2626', settled: '#16A34A', withdrawn: '#6B7280' };
const ClaimRow = ({ c, onPress }: { c: any; onPress: () => void }) => (
  <TouchableOpacity style={st.card} onPress={onPress} testID={`claim-row-${c.number}`}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary, fontVariant: ['tabular-nums'] }}>{c.number}</Text>
      <View style={{ flex: 1 }} />
      <Pill text={c.status_label} color={CLAIM_COLOR[c.status] || '#6B7280'} />
    </View>
    <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8 }}><Text style={{ flex: 1, fontSize: 12.5, color: Colors.textSecondary }}>{c.name} · {c.trip_number} · {c.to_city} · {dateTime(c.submitted_at)}</Text><Amt v={c.net_payable} cur={c.currency} size={14} /></View>
  </TouchableOpacity>
);

const TripRow = ({ r, onPress, extra }: { r: any; onPress: () => void; extra?: React.ReactNode }) => (
  <TouchableOpacity style={st.card} onPress={onPress} testID={`trip-row-${r.number}`}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary, fontVariant: ['tabular-nums'] }}>{r.number}</Text>
      {r.urgent && <Text style={{ color: '#DC2626', fontSize: 11, fontWeight: '800' }}>⚡ urgent</Text>}
      <View style={{ flex: 1 }} />
      <StatusPill status={r.status} />
    </View>
    <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.textPrimary }}>{r.travel_mode === 'ground' ? `🚕 ${GROUND_MODE[r.ground_mode] || 'Local'} · ` : ''}{routeText(r)}</Text>
    <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{ddmmyyyy(r.depart_date)}{r.return_date ? ` – ${ddmmyyyy(r.return_date)}` : ''} · {r.reason_label} · {r.request_type === 'group' ? `${r.traveler_count} travelers` : r.travelers?.[0]?.name}</Text>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Text style={{ fontSize: 11.5, color: Colors.textSecondary, flex: 1 }}>next: {r.next_by}</Text>
      {r.selection_total > 0 && <Amt v={r.bill_total ?? r.selection_total} cur={r.currency} size={13} />}
    </View>
    {extra}
  </TouchableOpacity>
);

export default function TravelHome() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [claims, setClaims] = useState<any>({ mine: [], approvals: [] });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [showClaims, setShowClaims] = useState(false);
  const load = useCallback(async () => {
    try { const [m, my] = await Promise.all([api.get('/travel/me'), api.get('/travel/my')]); setMe(m.data); setD(my.data); } catch { /* keep */ }
    finally { setLoading(false); setRefreshing(false); }
    api.get('/travel/claims/my').then((r) => setClaims(r.data)).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);
  const caps = me?.caps || {};
  const live = (d?.mine || []).filter((r: any) => !['paid', 'rejected', 'cancelled'].includes(r.status));
  const past = (d?.mine || []).filter((r: any) => ['paid', 'rejected', 'cancelled'].includes(r.status));
  const openClaims = (claims.mine || []).filter((c: any) => ['submitted', 'approved', 'returned'].includes(c.status));
  const closedClaims = (claims.mine || []).filter((c: any) => !['submitted', 'approved', 'returned'].includes(c.status));
  return (
    <SafeAreaView style={st.container} testID="travel-home" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Travel" sub="Requests · approvals · tickets & vouchers" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><TouchableOpacity onPress={() => router.push('/travel/profile' as any)} style={{ padding: 6 }} testID="travel-profile-btn"><Ionicons name="id-card-outline" size={22} color={TRAVEL_BLUE} /></TouchableOpacity></View>} />
      {loading ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={() => router.push('/travel/new' as any)} testID="travel-new-btn"><Ionicons name="airplane-outline" size={18} color="#fff" /><Text style={st.btnTxt}>New travel request</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btn, { flex: 1, backgroundColor: '#0F766E' }]} onPress={() => router.push('/travel/new?mode=ground' as any)} testID="travel-new-ground-btn"><Ionicons name="car-outline" size={18} color="#fff" /><Text style={st.btnTxt}>Local travel</Text></TouchableOpacity>
          </View>
          <TouchableOpacity style={[st.btn, { backgroundColor: '#C04365' }]} onPress={() => router.push('/travel/new?mode=hotel' as any)} testID="travel-new-hotel-btn"><Ionicons name="bed-outline" size={18} color="#fff" /><Text style={st.btnTxt}>Hotel booking (stay only)</Text></TouchableOpacity>
          {me?.profile_missing?.length > 0 && (
            <TouchableOpacity style={st.warn} onPress={() => router.push('/travel/profile' as any)} testID="travel-profile-warning">
              <Text style={st.warnTxt}>Your traveler profile is incomplete ({me.profile_missing.map((m: string) => m.replace(/_/g, ' ')).join(', ')}). Tap to fill it once — it auto-fills every request.</Text>
            </TouchableOpacity>
          )}
          {d?.approvals?.length > 0 && <>
            <Text style={st.section}>Waiting for your approval · {d.approvals.length}</Text>
            {d.approvals.map((r: any) => <TripRow key={r.trip_id} r={r} onPress={() => router.push(`/travel/${r.trip_id}` as any)} extra={<Text style={{ fontSize: 11.5, color: '#B45309', fontWeight: '700' }}>{r.ops_turn ? 'Operations Head decision' : `Line manager decision for ${r.my_lines.length} traveler(s)`} · requested by {r.requested_by?.name}</Text>} />)}
          </>}
          {claims.approvals?.length > 0 && <>
            <Text style={st.section}>Expense claims to approve · {claims.approvals.length}</Text>
            {claims.approvals.map((c: any) => <ClaimRow key={c.claim_id} c={c} onPress={() => router.push(`/travel/${c.trip_id}` as any)} />)}
          </>}
          {d?.selections?.length > 0 && <>
            <Text style={st.section}>Options to choose · {d.selections.length}</Text>
            {d.selections.map((r: any) => <TripRow key={r.trip_id} r={r} onPress={() => router.push(`/travel/${r.trip_id}` as any)} />)}
          </>}
          {d?.confirm_needed?.length > 0 && <>
            <Text style={st.section}>Confirm your passport details</Text>
            {d.confirm_needed.map((c: any) => (
              <TouchableOpacity key={c.trip_id} style={st.info} onPress={() => router.push(`/travel/${c.trip_id}` as any)} testID={`confirm-needed-${c.number}`}>
                <Text style={st.infoTxt}>{c.number} · {c.to_city} on {ddmmyyyy(c.depart_date)} — please confirm your details{c.missing?.length ? ` (missing: ${c.missing.map((m: string) => m.replace(/_/g, ' ')).join(', ')})` : ''}.</Text>
              </TouchableOpacity>
            ))}
          </>}
          <Text style={st.section}>My trips · {live.length}</Text>
          {live.length === 0 && <View style={st.card}><Text style={{ color: Colors.textSecondary, fontSize: 13 }} testID="travel-empty">No open trips. Raise a request for yourself or a group travelling together.</Text></View>}
          {live.map((r: any) => <TripRow key={r.trip_id} r={r} onPress={() => router.push(`/travel/${r.trip_id}` as any)} />)}
          {past.length > 0 && (
            <TouchableOpacity onPress={() => setShowAll((s) => !s)} testID="travel-toggle-past"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 13 }}>{showAll ? 'Hide' : 'Show'} closed / cancelled trips ({past.length})</Text></TouchableOpacity>
          )}
          {showAll && past.map((r: any) => <TripRow key={r.trip_id} r={r} onPress={() => router.push(`/travel/${r.trip_id}` as any)} />)}
          {(openClaims.length > 0 || closedClaims.length > 0) && <>
            <Text style={st.section}>My expense claims · {openClaims.length} open</Text>
            {openClaims.map((c: any) => <ClaimRow key={c.claim_id} c={c} onPress={() => router.push(`/travel/${c.trip_id}` as any)} />)}
            {closedClaims.length > 0 && <TouchableOpacity onPress={() => setShowClaims((s) => !s)} testID="travel-toggle-claims"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 13 }}>{showClaims ? 'Hide' : 'Show'} settled / closed claims ({closedClaims.length})</Text></TouchableOpacity>}
            {showClaims && closedClaims.map((c: any) => <ClaimRow key={c.claim_id} c={c} onPress={() => router.push(`/travel/${c.trip_id}` as any)} />)}
          </>}
          {(caps.manage || caps.accounts) && (
            <View style={[st.card, { gap: 6 }]} testID="travel-management-links">
              <Text style={st.section}>{caps.manage ? 'Travel desk · management' : 'Accounts'}</Text>
              {caps.manage && <TouchableOpacity style={st.row} onPress={() => router.push('/travel/desk' as any)} testID="travel-link-desk-queue"><Ionicons name="briefcase-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Travel desk queue{d?.counts?.desk_queue ? ` · ${d.counts.desk_queue}` : ''}</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
              <TouchableOpacity style={st.row} onPress={() => router.push('/travel/calendar' as any)} testID="travel-link-calendar"><Ionicons name="calendar-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Trip calendar — who is travelling where</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>
              <TouchableOpacity style={st.row} onPress={() => router.push('/travel/reports' as any)} testID="travel-link-reports"><Ionicons name="bar-chart-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Travel spend reports</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>
              {caps.manage && <TouchableOpacity style={st.row} onPress={() => router.push('/travel/agencies' as any)} testID="travel-link-agencies"><Ionicons name="business-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Agencies · quotes & bookings</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
              {(caps.manage || caps.accounts) && <TouchableOpacity style={st.row} onPress={() => router.push('/travel/hotels' as any)} testID="travel-link-hotels"><Ionicons name="bed-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Hotels · saved contacts & scorecard</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
              {caps.manage && <TouchableOpacity style={st.row} onPress={() => router.push('/travel/scorecard' as any)} testID="travel-link-scorecard"><Ionicons name="medal-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Agency scorecard · fastest & cheapest</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
              {(caps.accounts || caps.admin || caps.manage) && <TouchableOpacity style={st.row} onPress={() => router.push('/travel/accounts' as any)} testID="travel-link-accounts"><Ionicons name="receipt-outline" size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13.5, color: Colors.textPrimary }}>Bills & Accounts{d?.counts?.accounts_queue ? ` · ${d.counts.accounts_queue} unpaid` : ''}</Text><Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} /></TouchableOpacity>}
            </View>
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
