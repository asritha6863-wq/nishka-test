/** pt.354 — trip calendar: who is travelling where this month (desk · Operations Head · Accounts · admins) */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, StatusPill, Pill, ddmmyyyy, TRAVEL_BLUE } from '../../components/travel/shared';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const DOW = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
const STATUS_DOT: Record<string, string> = { booked: '#16A34A', bill_submitted: '#7C3AED', paid: '#6B7280', options_sent: '#0369A1', option_selected: '#0369A1', with_travel_desk: '#D97706', pending_reapproval: '#D97706' };
const dot = (s: string) => STATUS_DOT[s] || '#D97706';
const shift = (m: string, by: number) => { const y = +m.slice(0, 4), mo = +m.slice(5, 7) - 1 + by; const d = new Date(y, mo, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function TravelCalendar() {
  const router = useRouter();
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [sel, setSel] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { const r = await api.get(`/travel/calendar?month=${month}`); setD(r.data); setErr(''); setSel((s) => (s && s.startsWith(month) ? s : r.data.today?.startsWith(month) ? r.data.today : null)); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the calendar'); }
  }, [month]);
  useEffect(() => { setD(null); load(); }, [load]);
  const cells = useMemo(() => {
    if (!d) return [];
    const first = new Date(d.first + 'T00:00:00'); const last = new Date(d.last + 'T00:00:00');
    const lead = (first.getDay() + 6) % 7;
    const out: Array<string | null> = Array(lead).fill(null);
    for (let day = 1; day <= last.getDate(); day += 1) out.push(`${month}-${String(day).padStart(2, '0')}`);
    while (out.length % 7) out.push(null);
    return out;
  }, [d, month]);
  const byId = useMemo(() => Object.fromEntries((d?.trips || []).map((t: any) => [t.trip_id, t])), [d]);
  const dayTrips = sel ? (d?.days?.[sel] || []).map((id: string) => byId[id]).filter(Boolean) : [];
  const travelersOn = (iso: string) => (d?.days?.[iso] || []).reduce((a: number, id: string) => a + (byId[id]?.travelers?.length || 0), 0);
  return (
    <SafeAreaView style={st.container} testID="travel-calendar">
      <View style={st.header}>
        <BackButton testID="calendar-back" onPress={() => (router.canGoBack() ? router.back() : router.replace('/travel' as any))} />
        <View style={{ flex: 1 }}><Text style={st.headerTitle}>Trip calendar</Text><Text style={st.headerSub}>Who is travelling where</Text></View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        <View style={[st.card, { gap: 10 }]}>
          <View style={{ flexDirection: 'row', alignItems: 'center' }}>
            <TouchableOpacity onPress={() => setMonth((m) => shift(m, -1))} style={{ padding: 6 }} testID="calendar-prev"><Ionicons name="chevron-back" size={22} color={TRAVEL_BLUE} /></TouchableOpacity>
            <Text style={{ flex: 1, textAlign: 'center', fontWeight: '800', fontSize: 16, color: Colors.textPrimary }} testID="calendar-month">{MONTHS[+month.slice(5, 7) - 1]} {month.slice(0, 4)}</Text>
            <TouchableOpacity onPress={() => setMonth((m) => shift(m, 1))} style={{ padding: 6 }} testID="calendar-next"><Ionicons name="chevron-forward" size={22} color={TRAVEL_BLUE} /></TouchableOpacity>
          </View>
          {err ? <View style={st.warn}><Text style={st.warnTxt} testID="calendar-error">{err}</Text></View> : !d ? <ActivityIndicator color={TRAVEL_BLUE} /> : <>
            <View style={{ flexDirection: 'row', gap: 6, flexWrap: 'wrap' }} testID="calendar-summary">
              <Pill text={`${d.summary.trips} trip${d.summary.trips === 1 ? '' : 's'}`} /><Pill text={`${d.summary.travelers} traveler${d.summary.travelers === 1 ? '' : 's'}`} color="#6B7280" />
              {d.today?.startsWith(month) && <Pill text={`${d.summary.away_today} away today`} color={d.summary.away_today ? '#16A34A' : '#9CA3AF'} />}
            </View>
            <View style={{ flexDirection: 'row', maxWidth: 520, width: '100%', alignSelf: 'center' }}>{DOW.map((w) => <Text key={w} style={{ flex: 1, textAlign: 'center', fontSize: 11, fontWeight: '700', color: Colors.textSecondary }}>{w}</Text>)}</View>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', maxWidth: 520, width: '100%', alignSelf: 'center' }}>
              {cells.map((iso, i) => {
                if (!iso) return <View key={`e${i}`} style={{ width: `${100 / 7}%`, aspectRatio: 1 }} />;
                const ids: string[] = d.days?.[iso] || [];
                const isToday = iso === d.today; const isSel = iso === sel;
                return (
                  <TouchableOpacity key={iso} onPress={() => setSel(iso)} style={{ width: `${100 / 7}%`, aspectRatio: 1, padding: 2 }} testID={`cal-day-${iso}`}>
                    <View style={{ flex: 1, borderRadius: 10, alignItems: 'center', justifyContent: 'center', gap: 2, backgroundColor: isSel ? TRAVEL_BLUE : ids.length ? '#EFF6FF' : 'transparent', borderWidth: isToday ? 1.5 : 0, borderColor: TRAVEL_BLUE }}>
                      <Text style={{ fontSize: 13, fontWeight: isToday || isSel ? '800' : '600', color: isSel ? '#fff' : Colors.textPrimary }}>{+iso.slice(8, 10)}</Text>
                      {ids.length > 0 && <View style={{ flexDirection: 'row', gap: 2 }}>{ids.slice(0, 4).map((id) => <View key={id} style={{ width: 5, height: 5, borderRadius: 3, backgroundColor: isSel ? '#fff' : dot(byId[id]?.status) }} />)}</View>}
                      {ids.length > 0 && <Text style={{ fontSize: 9, color: isSel ? '#DBEAFE' : Colors.textSecondary }}>{travelersOn(iso)} pax</Text>}
                    </View>
                  </TouchableOpacity>
                );
              })}
            </View>
            <View style={{ flexDirection: 'row', gap: 10, flexWrap: 'wrap' }}>{[['#D97706', 'with desk / approvals'], ['#0369A1', 'options'], ['#16A34A', 'booked'], ['#7C3AED', 'billed'], ['#6B7280', 'paid']].map(([c, l]) => <View key={l} style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}><View style={{ width: 7, height: 7, borderRadius: 4, backgroundColor: c }} /><Text style={st.hint}>{l}</Text></View>)}</View>
          </>}
        </View>
        {d && sel && <>
          <Text style={st.section} testID="calendar-day-title">{ddmmyyyy(sel)} · {dayTrips.length ? `${travelersOn(sel)} traveling` : 'nobody traveling'}</Text>
          {dayTrips.map((t: any) => (
            <TouchableOpacity key={t.trip_id} style={st.card} onPress={() => router.push(`/travel/${t.trip_id}` as any)} testID={`cal-trip-${t.number}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{t.number}</Text>{t.urgent && <Text style={{ color: '#DC2626', fontSize: 11, fontWeight: '800' }}>⚡</Text>}<View style={{ flex: 1 }} /><StatusPill status={t.status} /></View>
              <Text style={{ fontSize: 14, fontWeight: '700', color: Colors.textPrimary }}>{t.from_city} → {t.to_city}</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{ddmmyyyy(t.depart_date)}{t.return_date ? ` – ${ddmmyyyy(t.return_date)}` : ''} · {t.days} day{t.days === 1 ? '' : 's'} · {t.reason_label}</Text>
              <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>{t.travelers.map((x: any) => `${x.name}${x.department ? ` (${x.department})` : ''}`).join(', ')}</Text>
            </TouchableOpacity>
          ))}
        </>}
        {d && !sel && d.trips.length > 0 && <>
          <Text style={st.section}>Trips this month · {d.trips.length}</Text>
          {d.trips.map((t: any) => (
            <TouchableOpacity key={t.trip_id} style={st.card} onPress={() => router.push(`/travel/${t.trip_id}` as any)} testID={`cal-trip-${t.number}`}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{t.number}</Text><View style={{ flex: 1 }} /><StatusPill status={t.status} /></View>
              <Text style={{ fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary }}>{t.to_city} · {ddmmyyyy(t.depart_date)}{t.return_date ? ` – ${ddmmyyyy(t.return_date)}` : ''}</Text>
              <Text style={{ fontSize: 12.5, color: Colors.textSecondary }}>{t.travelers.map((x: any) => x.name).join(', ')}</Text>
            </TouchableOpacity>
          ))}
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}
