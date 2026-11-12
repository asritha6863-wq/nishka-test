/** pt.353 — one travel request (mobile): summary · approvals · travelers · options · booking & documents · bill · timeline */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, ActivityIndicator, RefreshControl, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter, useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, TRAVEL_BLUE, routeText } from '../../components/travel/shared';
import { TripSummary } from '../../components/travel/TripSummary';
import { DecisionBar } from '../../components/travel/DecisionBar';
import { TravelerLines } from '../../components/travel/TravelerLines';
import { OptionsPicker } from '../../components/travel/OptionsPicker';
import { BookingCard } from '../../components/travel/BookingCard';
import { Timeline } from '../../components/travel/Timeline';
import { DeskPanel } from '../../components/travel/desk/DeskPanel';
import { DeskTools } from '../../components/travel/desk/DeskTools';
import { PolicyCard } from '../../components/travel/PolicyCard';
import { ClaimsCard } from '../../components/travel/ClaimsCard';
import { BillsCard } from '../../components/travel/BillsCard';
import { NudgeLog } from '../../components/travel/NudgeLog';
import { HotelProgress, HotelAsk, HotelBooking } from '../../components/travel/hotel/HotelPanel';
import { CheckinCard } from '../../components/travel/hotel/CheckinCard';
import { StayCard } from '../../components/travel/hotel/StayCard';

export default function TravelRequestScreen() {
  const router = useRouter();
  const { trip_id } = useLocalSearchParams<{ trip_id: string }>();
  const [d, setD] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get(`/travel/requests/${trip_id}`); setD(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load this travel request'); }
    finally { setRefreshing(false); }
  }, [trip_id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  useEffect(() => { api.get('/travel/me').then((r) => setMe(r.data)).catch(() => {}); }, []);
  return (
    <SafeAreaView style={st.container} testID="travel-request">
      <View style={st.header}>
        <BackButton testID="trip-back" onPress={() => (router.canGoBack() ? router.back() : router.replace('/travel' as any))} />
        <View style={{ flex: 1 }}>
          <Text style={st.headerTitle} testID="trip-number">{d?.number || 'Travel request'}</Text>
          <Text style={st.headerSub} numberOfLines={1}>{d ? `${d.travel_mode === 'ground' ? 'Local travel' : d.travel_mode === 'hotel' ? 'Hotel booking' : d.request_type === 'group' ? 'Group' : 'Individual'} · ${routeText(d)}` : ' '}</Text>
        </View>
      </View>
      {err ? (
        <View style={{ padding: 20, gap: 10 }}><View style={st.warn}><Text style={st.warnTxt} testID="trip-error">{err}</Text></View><TouchableOpacity style={st.btnGhost} onPress={load} testID="trip-retry"><Text style={st.btnGhostTxt}>Retry</Text></TouchableOpacity></View>
      ) : !d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <TripSummary d={d} />
          <DecisionBar d={d} reload={load} />
          <PolicyCard d={d} />
          <HotelProgress d={d} />
          <HotelAsk d={d} reload={load} />
          <HotelBooking d={d} reload={load} />
          <DeskPanel d={d} me={me} reload={load} />
          <DeskTools d={d} reload={load} />
          <OptionsPicker d={d} reload={load} />
          <TravelerLines d={d} reload={load} />
          <BookingCard d={d} reload={load} />
          <StayCard d={d} />
          <CheckinCard d={d} />
          <BillsCard d={d} reload={load} />
          <ClaimsCard d={d} reload={load} />
          <NudgeLog d={d} />
          <Timeline d={d} />
          {d.travel_mode === 'air' && <Text style={{ fontSize: 11, color: Colors.textSecondary, textAlign: 'center' }}>Passport and ID numbers are encrypted; other travelers see them masked.</Text>}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
