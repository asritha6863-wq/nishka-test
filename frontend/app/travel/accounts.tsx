/** pt.425 — Accounts: travel bills queue on the phone (unpaid / returned / paid) → tap opens the trip where the bill is cleared or returned.
 *  Replaces the portal "Bills & Accounts" link. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, StatusPill, Amt, Chips, ddmmyyyy, dateTime, routeText, TRAVEL_BLUE } from '../../components/travel/shared';

const TABS = [{ key: 'unpaid', label: 'Unpaid' }, { key: 'returned', label: 'Returned' }, { key: 'paid', label: 'Paid' }, { key: 'all', label: 'All' }];

export default function TravelAccounts() {
  const router = useRouter();
  const [tab, setTab] = useState('unpaid');
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { setD((await api.get(`/travel/accounts/queue?status=${tab}`)).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the bills'); } finally { setRefreshing(false); }
  }, [tab]);
  useEffect(() => { setD(null); load(); }, [load]);
  const bills = d?.bills || [];
  return (
    <SafeAreaView style={st.container} testID="travel-accounts">
      <View style={st.header}>
        <BackButton testID="travel-accounts-back" />
        <View style={{ flex: 1 }}><Text style={st.headerTitle}>Bills & Accounts</Text><Text style={st.headerSub}>Every bill tied to who travelled, where and who approved</Text></View>
      </View>
      {err ? <View style={{ padding: 30, alignItems: 'center' }} testID="travel-accounts-error"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={{ color: '#475569', marginTop: 10, textAlign: 'center' }}>{err}</Text></View> : (
        <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={TRAVEL_BLUE} />}>
          {d && <View style={[st.card, { flexDirection: 'row', flexWrap: 'wrap', gap: 14 }]} testID="travel-accounts-summary">
            <View><Text style={st.label}>Unpaid bills</Text><Text style={{ fontSize: 20, fontWeight: '800', color: '#B45309' }} testID="travel-accounts-unpaid-count">{d.unpaid_count || 0}</Text></View>
            <View><Text style={st.label}>Unpaid · consolidated</Text><Amt v={d.unpaid_total_aed || 0} size={20} testID="travel-accounts-unpaid-aed" /></View>
            {Object.entries(d.unpaid_totals || {}).filter(([c]) => c !== 'AED').map(([c, v]) => <View key={c}><Text style={st.label}>Unpaid · {c}</Text><Amt v={v} cur={c} size={16} /></View>)}
          </View>}
          {(d?.hotels_to_pay || []).length > 0 && (
            <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: '#7C3AED' }]} testID="travel-hotels-to-pay">
              <Text style={[st.section, { color: '#7C3AED' }]}>Hotels to pay · {d.hotels_to_pay.length}</Text>
              {d.hotels_to_pay.map((r: any) => (
                <TouchableOpacity key={r.trip_id} style={st.row} onPress={() => router.push(`/travel/${r.trip_id}` as any)} testID={`travel-hotel-pay-${r.number}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary }}>{r.hotel} <Text style={{ color: Colors.textSecondary, fontWeight: '600', fontSize: 12 }}>· {r.number}</Text></Text>
                    <Text style={st.hint}>{(r.travelers || []).filter((t: any) => t.status !== 'removed').map((t: any) => t.name).join(', ')} · {ddmmyyyy(r.depart_date)} – {ddmmyyyy(r.return_date)}{r.pay_by ? ` · pay by ${ddmmyyyy(r.pay_by)}` : ''}</Text>
                  </View>
                  <Amt v={r.amount} cur={r.currency || 'AED'} size={14} />
                </TouchableOpacity>
              ))}
            </View>
          )}
          <Chips options={TABS} value={tab} onChange={setTab} testID="travel-accounts-tabs" />
          {!d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 30 }} /> : bills.length === 0 ? <Text style={{ color: Colors.textSecondary, fontSize: 13, textAlign: 'center', marginTop: 24 }} testID="travel-accounts-empty">No bills here.</Text>
            : bills.map((r: any) => (
              <TouchableOpacity key={r.trip_id} style={[st.card, { gap: 6 }]} onPress={() => router.push(`/travel/${r.trip_id}` as any)} testID={`travel-bill-${r.number}`}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary, flex: 1 }}>{r.bill?.bill_no || 'Bill'} <Text style={{ color: Colors.textSecondary, fontWeight: '600', fontSize: 12 }}>· {r.number}</Text></Text>
                  <Amt v={r.bill?.total} cur={r.bill?.currency || 'AED'} size={15} />
                </View>
                <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>{(r.travelers || []).filter((t: any) => t.status !== 'removed').map((t: any) => t.name).join(', ')}</Text>
                <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{routeText(r)} · {ddmmyyyy(r.depart_date)}{r.return_date ? ` – ${ddmmyyyy(r.return_date)}` : ''}</Text>
                <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{r.bill?.vendor_name}{r.bill?.vendor_invoice_no ? ` · inv ${r.bill.vendor_invoice_no}` : ''} · submitted {dateTime(r.bill?.submitted_at)}</Text>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <StatusPill status={r.status} />
                  {r.age_days != null && <Text style={{ fontSize: 11.5, color: r.age_days > 7 ? '#B45309' : Colors.textSecondary, fontWeight: '700' }}>{r.age_days} d in queue</Text>}
                  {Math.abs(r.bill?.variance || 0) > 0.5 && r.status !== 'paid' && <Text style={{ fontSize: 11.5, color: '#B45309', fontWeight: '700' }}>variance vs booked</Text>}
                  {r.bill?.currency && r.bill.currency !== 'AED' && <Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>≈ <Amt v={r.bill.total_aed} size={11.5} bold={false} color={Colors.textSecondary} /></Text>}
                </View>
                {(r.approvals || []).length > 0 && <Text style={st.hint}>Approved by {r.approvals.map((a: any) => `${(a.by?.name || '').split(' ')[0]} ${ddmmyyyy(a.at)}`).join(' · ')}</Text>}
              </TouchableOpacity>
            ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}
