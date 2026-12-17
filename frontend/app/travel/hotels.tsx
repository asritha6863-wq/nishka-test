/** pt.511 — Hotels for the travel desk: saved contacts (front desk + accounts e-mail, phone, address, map pin) and each hotel's scorecard
 *  (reply speed, reply rate, average rate, cheapest on the trip, booked) · status of the mailbox reader. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, ScrollView, ActivityIndicator, RefreshControl, TouchableOpacity, TextInput, Linking } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { st, Chips, Pill, notify, confirmAsk, replyTime, ddmmyyyy, dateTime, TRAVEL_BLUE } from '../../components/travel/shared';
import { HotelEditSheet } from '../../components/travel/hotel/HotelEditSheet';

import { TopBar } from '../../components/ui/TopBar';
const MONTHS = [{ key: '3', label: '3 months' }, { key: '6', label: '6 months' }, { key: '12', label: '12 months' }];
const err = (e: any) => e?.response?.data?.detail || e?.message || 'Please try again';

function InboxLine() {
  const [d, setD] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get('/travel/hotel-inbox').then((r) => setD(r.data)).catch(() => setD(null));
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const check = async () => {
    setBusy(true);
    try { const r = await api.post('/travel/hotel-inbox/check'); notify('Mailbox checked', r.data.error ? r.data.error : `${r.data.checked} new mail(s) · ${r.data.matched} hotel / agency reply(ies) added`); load(); }
    catch (e: any) { notify('Could not check', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={[st.card, { gap: 4 }]} testID="hotel-inbox-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name="mail-outline" size={18} color={d.configured ? '#16A34A' : '#9CA3AF'} />
        <Text style={{ flex: 1, fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary }} testID="hotel-inbox-state">{d.configured ? `Reading hotel & agency replies from ${d.mailbox}` : 'Mailbox reading not connected yet'}</Text>
        {d.configured && <TouchableOpacity style={st.btnGhost} onPress={check} disabled={busy} testID="hotel-inbox-check"><Text style={st.btnGhostTxt}>{busy ? 'Checking…' : 'Check now'}</Text></TouchableOpacity>}
      </View>
      <Text style={st.hint}>{d.configured ? `${d.auto ? `Every ${d.every_min} min` : 'Automatic on the live app'} · last check ${d.last_run ? dateTime(d.last_run) : 'not yet'}` : 'IT adds the 3 Microsoft codes; until then forward hotel e-mails as today.'}</Text>
      {!!d.last_error && <Text style={[st.hint, { color: '#B91C1C' }]} testID="hotel-inbox-error">Last error: {d.last_error}</Text>}
      {d.configured && <LockLine lock={d.lock} onDone={load} />}
    </View>
  );
}

const LOCK_TXT: Record<string, string> = {
  locked: 'Locked to the Nishka One mailbox only',
  open: 'Not locked yet — can also open other company inboxes (steps on the web Hotels page)',
  own_blocked: "Can't open the Nishka One mailbox right now — wait up to 2 h after a Microsoft change",
  unknown: 'Lock not confirmed — no other inbox to test against',
  error: "Microsoft didn't answer properly — usually still applying a change (up to 2 h). Check again later",
};

function LockLine({ lock, onDone }: { lock: any; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const ok = lock?.state === 'locked';
  const check = async () => {
    setBusy(true);
    try { const r = await api.post('/travel/hotel-inbox/lock-check'); notify('Mailbox lock', LOCK_TXT[r.data.state]); onDone(); }
    catch (e: any) { notify('Could not check', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4 }} testID="mailbox-lock">
      <Ionicons name={ok ? 'lock-closed' : 'lock-open-outline'} size={14} color={ok ? '#16A34A' : lock ? '#B91C1C' : '#9CA3AF'} />
      <Text style={[st.hint, { flex: 1, color: ok ? '#16A34A' : lock ? '#B91C1C' : Colors.textSecondary }]} testID="mailbox-lock-state">{lock ? LOCK_TXT[lock.state] : 'Mailbox lock not checked yet'}</Text>
      <TouchableOpacity style={st.btnGhost} onPress={check} disabled={busy} testID="mailbox-lock-check"><Text style={st.btnGhostTxt}>{busy ? 'Checking…' : 'Check lock'}</Text></TouchableOpacity>
    </View>
  );
}

const Stat = ({ label, value, sub, testID }: { label: string; value: string; sub: string; testID?: string }) => (
  <View style={{ minWidth: 92, gap: 1 }} testID={testID}>
    <Text style={{ fontSize: 10.5, color: Colors.textDisabled, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.3 }}>{label}</Text>
    <Text style={{ fontSize: 14, fontWeight: '800', color: Colors.textPrimary }}>{value}</Text>
    <Text style={st.hint}>{sub}</Text>
  </View>
);

function HotelRow({ h, d, canEdit, onEdit, onRemove }: { h: any; d: any; canEdit: boolean; onEdit: () => void; onRemove: () => void }) {
  const sc = h.score || {};
  const key = h.email;
  return (
    <View style={[st.card, { gap: 6 }]} testID={`hotel-row-${key}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
        <Ionicons name="bed-outline" size={16} color="#C04365" />
        <Text style={{ flexShrink: 1, fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary }} testID={`hotel-row-${key}-name`}>{h.name}</Text>
        {!!h.city && <Pill text={h.city} color="#64748B" />}
        {key === d.fastest && <Pill text="fastest reply" color="#0369A1" testID={`hotel-row-${key}-fastest`} />}
        {key === d.cheapest && <Pill text="cheapest" color="#15803D" testID={`hotel-row-${key}-cheapest`} />}
        {key === d.best_rated && <Pill text="staff favourite" color="#B45309" testID={`hotel-row-${key}-best-rated`} />}
        {!h.hotel_id && <Pill text={h.source === 'settings' ? 'from settings' : 'not saved yet'} color="#B45309" />}
      </View>
      <Text style={st.hint}>Front desk {h.email}{h.accounts_email ? ` · accounts ${h.accounts_email}` : ''}{h.phone ? ` · ${h.phone}` : ''}</Text>
      {(!!h.address || !!h.map_link) && <Text style={st.hint} onPress={h.map_link ? () => Linking.openURL(h.map_link) : undefined}>📍 {h.address}{h.map_link ? ' · open map' : ''}</Text>}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        <Stat label="Guests rate" value={sc.stars_n ? `${sc.stars_avg} ★` : '—'} sub={sc.stars_n ? `${sc.stars_n} rating(s)` : 'not rated yet'} testID={`hotel-row-${key}-stars`} />
        <Stat label="Asked" value={`${sc.asked || 0}`} sub={sc.last_asked ? `last ${ddmmyyyy(sc.last_asked.slice(0, 10))}` : 'not in window'} />
        <Stat label="Replies in" value={replyTime(sc.reply_hours)} sub={sc.reply_rate != null ? `${sc.reply_rate}% answered` : '—'} testID={`hotel-row-${key}-reply`} />
        <Stat label="Avg / night" value={sc.avg_rate ? `${sc.currency} ${Math.round(sc.avg_rate)}` : '—'} sub={sc.offered ? `${sc.offered} offer(s)` : 'no offer yet'} testID={`hotel-row-${key}-rate`} />
        <Stat label="Cheapest" value={sc.win_pct != null ? `${sc.win_pct}%` : '—'} sub={sc.races ? `${sc.wins} of ${sc.races} trips` : 'no comparison'} />
        <Stat label="Booked" value={`${sc.booked || 0}`} sub={sc.picked ? `picked ${sc.picked}×` : 'not picked yet'} testID={`hotel-row-${key}-booked`} />
      </View>
      {(sc.comments || []).map((c: any, i: number) => <Text key={i} style={st.hint} testID={`hotel-row-${key}-comment-${i}`}>{'★'.repeat(c.stars)} “{c.comment}” — {c.name}</Text>)}
      {canEdit && (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={onEdit} testID={`hotel-row-${key}-edit`}><Text style={st.btnGhostTxt}>{h.hotel_id ? 'Edit contacts' : 'Save to the list'}</Text></TouchableOpacity>
          {!!h.hotel_id && <TouchableOpacity style={st.btnGhost} onPress={onRemove} testID={`hotel-row-${key}-remove`}><Ionicons name="trash-outline" size={16} color="#B91C1C" /></TouchableOpacity>}
        </View>
      )}
    </View>
  );
}

export default function HotelsScreen() {
  const [months, setMonths] = useState('6');
  const [q, setQ] = useState('');
  const [d, setD] = useState<any>(null);
  const [error, setError] = useState('');
  const [edit, setEdit] = useState<any>(null);
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try { const r = await api.get(`/travel/hotels?months=${months}`); setD(r.data); setError(''); }
    catch (e: any) { setError(err(e)); } finally { setRefreshing(false); }
  }, [months]);
  useEffect(() => { load(); }, [load]);
  const rows = (d?.hotels || []).filter((h: any) => !q || `${h.name} ${h.email} ${h.city}`.toLowerCase().includes(q.toLowerCase()));
  const remove = async (h: any) => {
    if (!(await confirmAsk(`Remove ${h.name} from the hotel list? Past trips keep their records.`))) return;
    try { await api.delete(`/travel/hotels/${h.hotel_id}`); load(); } catch (e: any) { notify('Could not remove', err(e)); }
  };
  return (
    <SafeAreaView style={st.container} testID="travel-hotels" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Hotels" sub="Saved contacts · who replies fastest · best rates" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}>{d?.can_edit && <TouchableOpacity onPress={() => setEdit({})} style={{ padding: 6 }} testID="hotel-add"><Ionicons name="add-circle-outline" size={24} color={TRAVEL_BLUE} /></TouchableOpacity>}</View>} />
      {error ? <View style={{ padding: 30, alignItems: 'center' }} testID="travel-hotels-error"><Ionicons name="lock-closed-outline" size={44} color="#CBD5E1" /><Text style={{ color: '#475569', marginTop: 10, textAlign: 'center' }}>{error}</Text></View> : (
        <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
          <InboxLine />
          <Chips options={MONTHS} value={months} onChange={setMonths} testID="hotel-months" />
          <TextInput style={st.input} value={q} onChangeText={setQ} placeholder="Search name, city or e-mail" placeholderTextColor={Colors.textDisabled} testID="hotel-search" />
          {!d ? <ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 30 }} /> : (<>
            <Text style={st.hint} testID="hotel-summary">{d.hotels.length} hotel(s) · {d.trips} trip(s) with hotel enquiries since {ddmmyyyy(d.since)}</Text>
            {rows.length === 0 && <View style={st.card}><Text style={{ color: Colors.textSecondary, fontSize: 13 }} testID="hotel-empty">No hotels yet — they are saved the moment the desk asks them for rates from a trip.</Text></View>}
            {rows.map((h: any) => <HotelRow key={h.email} h={h} d={d} canEdit={!!d.can_edit} onEdit={() => setEdit(h)} onRemove={() => remove(h)} />)}
          </>)}
        </ScrollView>
      )}
      {edit && <HotelEditSheet hotel={edit} onClose={() => setEdit(null)} onDone={load} />}
    </SafeAreaView>
  );
}
