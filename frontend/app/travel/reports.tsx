/** pt.354 — travel spend on the phone: month · department · cost center · project · destination, with Excel export */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api, openAuthedUrl } from '../../services/api';
import { st, Chips, Amt, Pill, ddmmyyyy, apiBase, routeText, TRAVEL_BLUE } from '../../components/travel/shared';
import { DownloadOnly } from '../../components/DownloadOnly';

import { TopBar } from '../../components/ui/TopBar';
const BASIS = [{ key: 'spend_aed', label: 'Spend (bill, else booking)' }, { key: 'paid_aed', label: 'Paid bills' }, { key: 'booked_aed', label: 'Booking actuals' }];
const ATTR = [{ key: 'traveler', label: "Traveler's department" }, { key: 'requester', label: "Requester's department" }];
const GROUPS = [{ key: 'by_month', label: 'Month', field: 'month' }, { key: 'by_department', label: 'Department', field: 'department' }, { key: 'by_cost_center', label: 'Cost center', field: 'cost_center' }, { key: 'by_project', label: 'Project', field: 'project' }, { key: 'by_destination', label: 'Destination', field: 'destination' }];
const monthLabel = (m: string) => { const d = new Date(`${m}-01T00:00:00`); return isNaN(d.getTime()) ? m : d.toLocaleString('en-GB', { month: 'short', year: 'numeric' }); };
const shiftMonth = (m: string, by: number) => { const d = new Date(+m.slice(0, 4), +m.slice(5, 7) - 1 + by, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };

export default function TravelReports() {
  const router = useRouter();
  const now = new Date().toISOString().slice(0, 7);
  const [to, setTo] = useState(now);
  const [frm, setFrm] = useState(shiftMonth(now, -11));
  const [basis, setBasis] = useState('spend_aed');
  const [attr, setAttr] = useState('traveler');
  const [group, setGroup] = useState('by_month');
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { const r = await api.get(`/travel/reports/spend?frm=${frm}&to=${to}&attribution=${attr}`); setD(r.data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the report'); }
  }, [frm, to, attr]);
  useEffect(() => { setD(null); load(); }, [load]);
  const g = GROUPS.find((x) => x.key === group)!;
  const rows: any[] = (d?.[group] || []).filter((r: any) => r[basis] > 0 || basis === 'spend_aed');
  const max = Math.max(1, ...rows.map((r) => r[basis] || 0));
  const t = d?.totals || {};
  return (
    <SafeAreaView style={st.container} testID="travel-reports" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Travel spend" sub="Consolidated to UAE Dirham" onBack={() => (router.canGoBack() ? router.back() : router.replace('/travel' as any))} right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><DownloadOnly><TouchableOpacity onPress={() => openAuthedUrl(`${apiBase()}/travel/reports/spend.xlsx?frm=${frm}&to=${to}&attribution=${attr}`)} style={{ padding: 6 }} testID="reports-export"><Ionicons name="download-outline" size={22} color={TRAVEL_BLUE} /></TouchableOpacity></DownloadOnly></View>} />
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 12 }}>
        <View style={[st.card, { gap: 8 }]}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <Text style={st.label}>Period</Text>
            <TouchableOpacity onPress={() => setFrm((m) => shiftMonth(m, -1))} testID="reports-from-prev"><Ionicons name="chevron-back" size={18} color={TRAVEL_BLUE} /></TouchableOpacity>
            <Text style={{ fontWeight: '700', color: Colors.textPrimary }} testID="reports-from">{monthLabel(frm)}</Text>
            <TouchableOpacity onPress={() => setFrm((m) => (shiftMonth(m, 1) <= to ? shiftMonth(m, 1) : m))} testID="reports-from-next"><Ionicons name="chevron-forward" size={18} color={TRAVEL_BLUE} /></TouchableOpacity>
            <Text style={st.hint}>→</Text>
            <TouchableOpacity onPress={() => setTo((m) => (shiftMonth(m, -1) >= frm ? shiftMonth(m, -1) : m))} testID="reports-to-prev"><Ionicons name="chevron-back" size={18} color={TRAVEL_BLUE} /></TouchableOpacity>
            <Text style={{ fontWeight: '700', color: Colors.textPrimary }} testID="reports-to">{monthLabel(to)}</Text>
            <TouchableOpacity onPress={() => setTo((m) => shiftMonth(m, 1))} testID="reports-to-next"><Ionicons name="chevron-forward" size={18} color={TRAVEL_BLUE} /></TouchableOpacity>
          </View>
          <Text style={st.label}>Figure</Text><Chips options={BASIS} value={basis} onChange={setBasis} testID="reports-basis" />
          <Text style={st.label}>Department attribution</Text><Chips options={ATTR} value={attr} onChange={setAttr} testID="reports-attr" />
        </View>
        {err ? <View style={st.warn}><Text style={st.warnTxt} testID="reports-error">{err}</Text></View> : !d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 20 }} /> : <>
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }} testID="reports-totals">
            {[['Spend', 'spend_aed'], ['Booked', 'booked_aed'], ['Billed', 'billed_aed'], ['Paid', 'paid_aed']].map(([l, k]) => (
              <View key={k} style={[st.card, { flexGrow: 1, flexBasis: '45%', gap: 2, borderColor: basis === k ? TRAVEL_BLUE : Colors.border }]} testID={`reports-total-${k}`}>
                <Text style={st.hint}>{l}</Text><Amt v={t[k]} size={17} />
              </View>
            ))}
            <View style={[st.card, { flexGrow: 1, flexBasis: '45%', gap: 2 }]}><Text style={st.hint}>Trips · travelers</Text><Text style={{ fontSize: 17, fontWeight: '800', color: Colors.textPrimary }}>{t.trips} · {t.travelers}</Text></View>
          </View>
          <Chips options={GROUPS} value={group} onChange={setGroup} testID="reports-group" />
          <View style={[st.card, { gap: 8 }]} testID={`reports-${group}`}>
            {rows.length === 0 && <Text style={st.hint}>No spend in this period.</Text>}
            {rows.map((r: any) => (
              <View key={r[g.field]} style={{ gap: 3 }} testID={`reports-row-${String(r[g.field]).replace(/\s+/g, '-')}`}>
                <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8 }}>
                  <Text style={{ flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary }}>{g.field === 'month' ? monthLabel(r.month) : r[g.field]}</Text>
                  <Text style={st.hint}>{r.trips} trip{r.trips === 1 ? '' : 's'}</Text><Amt v={r[basis]} size={14} />
                </View>
                <View style={{ height: 6, backgroundColor: '#EFF6FF', borderRadius: 3 }}><View style={{ width: `${Math.max(2, Math.round(((r[basis] || 0) / max) * 100))}%`, height: 6, backgroundColor: TRAVEL_BLUE, borderRadius: 3 }} /></View>
              </View>
            ))}
          </View>
          {d.trips.length > 0 && <>
            <Text style={st.section}>Trips · {d.trips.length}</Text>
            {d.trips.map((r: any) => (
              <TouchableOpacity key={r.trip_id} style={st.card} onPress={() => router.push(`/travel/${r.trip_id}` as any)} testID={`reports-trip-${r.number}`}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary }}>{r.number}</Text><Pill text={r.bill_status ? `bill ${r.bill_status}` : 'booked, no bill'} color={r.bill_status === 'paid' ? '#16A34A' : r.bill_status ? '#7C3AED' : '#6B7280'} /><View style={{ flex: 1 }} /><Amt v={r[basis]} size={14} /></View>
                <Text style={{ fontSize: 12.5, color: Colors.textSecondary }}>{routeText(r)} · {ddmmyyyy(r.depart_date)} · {r.travelers.map((x: any) => x.name).join(', ')}</Text>
                <Text style={st.hint}>{[r.departments.join(' / '), r.cost_center && `CC ${r.cost_center}`, r.project].filter(Boolean).join(' · ')}</Text>
              </TouchableOpacity>
            ))}
          </>}
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}
