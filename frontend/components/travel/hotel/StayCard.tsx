/** pt.512 — the booked stay on the trip page: share card (hotel, address, map pin, dates — safe for a driver) · 1–5 star rating from
 *  check-out day · desk: check-out WhatsApp (time, what is paid, keep the bill, rating link) + guests' ratings */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Share, Linking, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, ddmmyyyy, dateTime, TRAVEL_BLUE } from '../shared';

const err = (e: any) => e?.response?.data?.detail || 'Please try again';

export const Stars = ({ value, onPick, size = 26, testID }: { value: number; onPick?: (n: number) => void; size?: number; testID?: string }) => (
  <View style={{ flexDirection: 'row', gap: 4 }} testID={testID}>
    {[1, 2, 3, 4, 5].map((n) => (
      <TouchableOpacity key={n} disabled={!onPick} onPress={() => onPick?.(n)} testID={testID ? `${testID}-${n}` : undefined} hitSlop={4}>
        <Ionicons name={n <= value ? 'star' : 'star-outline'} size={size} color={n <= value ? '#F59E0B' : '#CBD5E1'} />
      </TouchableOpacity>
    ))}
  </View>
);

function RateBox({ d, mine, onDone }: { d: any; mine: any; onDone: () => void }) {
  const [stars, setStars] = useState<number>(mine?.stars || 0);
  const [comment, setComment] = useState<string>(mine?.comment || '');
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!stars) { notify('Pick the stars', 'Tap 1 to 5 stars first'); return; }
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/rating`, { stars, comment }); notify('Thank you', 'Your rating is saved'); onDone(); }
    catch (e: any) { notify('Could not save', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 8, borderTopWidth: 1, borderTopColor: '#EEF2F7', paddingTop: 10 }} testID="stay-rate">
      <Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>{mine ? 'Your rating' : 'How was the hotel?'}</Text>
      <Stars value={stars} onPick={setStars} testID="stay-rate-stars" />
      <TextInput style={[st.input, { minHeight: 50, textAlignVertical: 'top' }]} value={comment} onChangeText={setComment} multiline placeholder="Anything the desk should know? (optional)" placeholderTextColor={Colors.textDisabled} testID="stay-rate-comment" />
      <TouchableOpacity style={[st.btn, busy && { opacity: 0.6 }]} onPress={save} disabled={busy} testID="stay-rate-save"><Text style={st.btnTxt}>{busy ? 'Saving…' : mine ? 'Update rating' : 'Send rating'}</Text></TouchableOpacity>
    </View>
  );
}

function CheckoutDesk({ d, co, onDone }: { d: any; co: any; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try { const r = await api.post(`/travel/requests/${d.trip_id}/checkout-reminder`); notify('Sent', `Check-out WhatsApp to ${r.data.sent.map((x: any) => x.name).join(', ') || 'nobody'}`); onDone(); }
    catch (e: any) { notify('Could not send', err(e)); } finally { setBusy(false); }
  };
  const when = co.sent ? `Sent ${dateTime(co.sent.at)} to ${(co.sent.to || []).map((t: any) => `${t.name} (${t.whatsapp || '—'})`).join(', ')}`
    : !co.enabled ? 'Switched off in Travel settings' : `Goes at ${String(co.hour).padStart(2, '0')}:00 UAE on ${ddmmyyyy(co.due_on)} to ${(co.to || []).map((t: any) => t.name).join(', ') || 'the guests'}`;
  return (
    <View style={{ gap: 6, borderTopWidth: 1, borderTopColor: '#EEF2F7', paddingTop: 10 }} testID="checkout-card">
      <Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>Check-out WhatsApp + rating link</Text>
      <Text style={st.hint} testID="checkout-when">{when}</Text>
      {!!co.text && <Text style={{ fontSize: 12, color: Colors.textPrimary, backgroundColor: '#EFF6FF', borderRadius: 10, padding: 10, lineHeight: 18 }} testID="checkout-text">{co.text}</Text>}
      <TouchableOpacity style={[st.btnGhost, busy && { opacity: 0.6 }]} onPress={send} disabled={busy} testID="checkout-send"><Ionicons name="send-outline" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{busy ? 'Sending…' : co.sent ? 'Send again now' : 'Send now'}</Text></TouchableOpacity>
    </View>
  );
}

export function StayCard({ d }: { d: any }) {
  const [c, setC] = useState<any>(null);
  const booked = !!d.booking?.hotel && ['booked', 'bill_submitted', 'paid'].includes(d.status);
  const load = () => api.get(`/travel/requests/${d.trip_id}/stay`).then((r) => setC(r.data)).catch(() => setC(null));
  useEffect(() => { if (booked) load(); }, [booked, d.status]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!booked || !c?.eligible) return null;
  const share = async () => {
    if (Platform.OS === 'web' && !(navigator as any).share) { await Clipboard.setStringAsync(c.share_text); notify('Copied', 'Hotel details copied — paste them anywhere'); return; }
    try { await Share.share({ message: c.share_text, title: c.hotel.name }); } catch { /* cancelled */ }
  };
  return (
    <View style={[st.card, { gap: 8, borderLeftWidth: 4, borderLeftColor: TRAVEL_BLUE }]} testID="stay-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}><Ionicons name="bed-outline" size={16} color={TRAVEL_BLUE} /><Text style={[st.section, { marginBottom: 0, flexShrink: 1 }]}>{c.is_guest ? 'Your stay' : 'Stay'} · {c.hotel.name}</Text></View>
      {!!c.hotel.address && <Text style={st.hint}>📍 {c.hotel.address}</Text>}
      <Text style={st.hint} testID="stay-dates">Check-in {ddmmyyyy(c.hotel.check_in)} · check-out {ddmmyyyy(c.hotel.check_out)} by {c.checkout_time}</Text>
      <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
        <TouchableOpacity style={st.btnGhost} onPress={() => Linking.openURL(c.hotel.map_link)} testID="stay-map"><Ionicons name="navigate-outline" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Open map</Text></TouchableOpacity>
        <TouchableOpacity style={st.btnGhost} onPress={share} testID="stay-share"><Ionicons name="share-social-outline" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Share hotel details</Text></TouchableOpacity>
        <TouchableOpacity style={st.btnGhost} onPress={() => Linking.openURL(`https://wa.me/?text=${encodeURIComponent(c.share_text)}`)} testID="stay-share-whatsapp"><Ionicons name="logo-whatsapp" size={15} color="#16A34A" /><Text style={st.btnGhostTxt}>WhatsApp</Text></TouchableOpacity>
      </View>
      <Text style={[st.hint, { fontSize: 11 }]}>Shares the hotel, address, map pin and dates only — fine to forward to family or a driver.</Text>
      {c.can_rate && <RateBox d={d} mine={c.my_rating} onDone={load} />}
      {!c.can_rate && !!c.my_rating && <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }} testID="stay-my-rating"><Text style={st.hint}>Your rating</Text><Stars value={c.my_rating.stars} size={14} /></View>}
      {(c.ratings || []).length > 0 && (
        <View style={{ gap: 4 }} testID="stay-ratings">
          <Text style={st.label}>Guests' ratings</Text>
          {c.ratings.map((r: any) => <View key={r.employee_id} style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}><Stars value={r.stars} size={13} /><Text style={{ fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary }}>{r.name}</Text>{!!r.comment && <Text style={st.hint}>“{r.comment}”</Text>}</View>)}
        </View>
      )}
      {!!c.checkout && <CheckoutDesk d={d} co={c.checkout} onDone={load} />}
    </View>
  );
}
