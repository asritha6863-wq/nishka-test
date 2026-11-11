/** pt.353 — flight & hotel options from the travel desk: compare, select, or ask for alternatives (requester) */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, notify, Amt, CurText, Pill, CommentSheet, Toggle, ddmmyyyy, dateTime, CABIN, TRAVEL_BLUE } from './shared';

const today = () => new Date().toISOString().slice(0, 10);

function OptionCard({ o, kind, cur, selected, picked, canPick, onPick, testID }: { o: any; kind: 'flight' | 'hotel'; cur: string; selected: boolean; picked: boolean; canPick: boolean; onPick: () => void; testID: string }) {
  const expired = !!o.valid_until && o.valid_until < today();
  const border = selected ? '#16A34A' : picked ? TRAVEL_BLUE : Colors.border;
  return (
    <TouchableOpacity disabled={!canPick || expired} onPress={onPick} testID={testID}
      style={{ borderWidth: picked || selected ? 2 : 1, borderColor: border, borderRadius: 12, padding: 10, gap: 4, backgroundColor: selected ? '#F0FDF4' : picked ? '#EFF6FF' : Colors.cardBackground, opacity: expired ? 0.55 : 1 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8 }}>
        <View style={{ flex: 1 }}>
          <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{kind === 'flight' ? o.airline : o.name}</Text>
          {o.recommended && <Pill text="★ recommended" color="#B45309" />}
        </View>
        <View style={{ alignItems: 'flex-end' }}><Amt v={o.total} cur={cur} size={15} testID={`${testID}-total`} /><Text style={st.hint}>total</Text></View>
      </View>
      {kind === 'flight' ? (
        <View style={{ gap: 2 }}>
          <Text style={st.hint}>{o.flight_numbers || '—'} · {CABIN[o.cabin_class] || o.cabin_class}</Text>
          <Text style={st.hint}>dep {o.depart_at || '—'} · arr {o.arrive_at || '—'}{o.return_depart_at ? ` · back ${o.return_depart_at} → ${o.return_arrive_at || '—'}` : ''}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.hint}>fare</Text><Amt v={o.fare_per_person} cur={cur} size={11} bold={false} color={Colors.textSecondary} /><Text style={st.hint}>/person · taxes</Text><Amt v={o.taxes} cur={cur} size={11} bold={false} color={Colors.textSecondary} />{!!o.baggage && <Text style={st.hint}>· {o.baggage}</Text>}</View>
          {!!o.itinerary && <Text style={[st.hint, { color: Colors.textPrimary }]} testID={`${testID}-itinerary`}>{o.itinerary}</Text>}
          {!!o.rules && <Text style={st.hint}>{o.rules}</Text>}
        </View>
      ) : (
        <View style={{ gap: 2 }}>
          {!!(o.address || o.distance) && <Text style={st.hint}>{o.address}{o.distance ? ` · ${o.distance}` : ''}</Text>}
          {(o.breakfast || !!o.cancellation || !!o.availability) && <Text style={st.hint} testID={`${testID}-terms`}>{[o.availability, o.breakfast ? 'breakfast included' : '', o.cancellation].filter(Boolean).join(' · ')}</Text>}
          <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.hint}>{o.room_type || 'room'} ·</Text><Amt v={o.rate_per_night} cur={cur} size={11} bold={false} color={Colors.textSecondary} /><Text style={st.hint}>/night × {o.nights} night(s) × {o.rooms} room(s) · taxes</Text><Amt v={o.taxes} cur={cur} size={11} bold={false} color={Colors.textSecondary} /></View>
        </View>
      )}
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
        <Text style={st.hint}>{expired ? 'quote expired' : `valid until ${ddmmyyyy(o.valid_until)}`}{o.note ? ` · ${o.note}` : ''}</Text>
        {selected && <Pill text="✓ selected" color="#16A34A" />}
        {!selected && picked && <Pill text="your pick" color={TRAVEL_BLUE} />}
      </View>
    </TouchableOpacity>
  );
}

export function OptionsPicker({ d, reload }: { d: any; reload: () => void }) {
  const [pick, setPick] = useState<{ flight: string | null; hotel: string | null }>({ flight: null, hotel: null });
  const [alt, setAlt] = useState(false);
  const [busy, setBusy] = useState(false);
  const [bf, setBf] = useState<boolean>(!!d.hotel?.breakfast_needed);
  const [req, setReq] = useState<string>(d.hotel?.requests || '');
  const can = d.can || {};
  const opts = d.options || { flight: [], hotel: [] };
  const sel = d.selection;
  const fl: any[] = opts.flight || [], ho: any[] = opts.hotel || [];
  if (!fl.length && !ho.length) return null;
  const needF = fl.length > 0 && d.flight?.status !== 'booked';
  const needH = ho.length > 0 && d.hotel?.status !== 'booked';
  const total = (fl.find((o) => o.option_id === pick.flight)?.total || 0) + (ho.find((o) => o.option_id === pick.hotel)?.total || 0);
  const select = async () => {
    setBusy(true);
    try { const r = await api.post(`/travel/requests/${d.trip_id}/select`, { flight_option_id: pick.flight, hotel_option_id: pick.hotel, ...(needH ? { hotel_breakfast: bf, hotel_requests: req } : {}) }); notify('Selected', r.data.status === 'pending_reapproval' ? 'Selected — above the limit, so the Operations Head must re-approve' : 'Option selected — the travel desk will book it'); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not select'); } finally { setBusy(false); }
  };
  return (
    <View style={st.card} testID="options-panel">
      <Text style={st.section}>Options{opts.sent_at ? ` · sent ${dateTime(opts.sent_at)} by ${opts.sent_by?.name} · ${d.option_mode === 'single' ? 'single quote' : '3-option'}` : ''}</Text>
      {!!opts.message && <View style={st.info}><Text style={st.infoTxt} testID="options-message">{opts.message}</Text></View>}
      {!!d.quick_confirm && d.status === 'options_sent' && <Text style={{ fontSize: 12, color: '#15803D', fontWeight: '700' }} testID="options-quick-confirm">⚡ One-tap confirm link sent on WhatsApp / e-mail · valid till {dateTime(d.quick_confirm.expires_at)}</Text>}
      {sel && (
        <View style={[st.info, { backgroundColor: '#F0FDF4', borderColor: '#BBF7D0' }]} testID="selection-summary">
          <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' }}><Text style={[st.infoTxt, { color: '#14532D' }]}>Selected</Text><Amt v={sel.total} cur={sel.currency} size={14} color="#14532D" />{sel.currency !== 'AED' && <><Text style={[st.hint, { color: '#166534' }]}>≈</Text><Amt v={d.selection_total_aed} size={12} bold={false} color="#166534" /></>}</View>
          <Text style={[st.hint, { color: '#166534' }]}>by {sel.by?.name}{sel.on_behalf ? ' (travel desk, on behalf)' : ''}{sel.via === 'quick_confirm' ? ' · confirmed from the WhatsApp / e-mail link' : ''} · {dateTime(sel.at)}</Text>
          {!!sel.hotel_prefs && <Text style={[st.hint, { color: '#166534' }]} testID="selection-hotel-prefs">Hotel: {[sel.hotel_prefs.breakfast === true ? 'breakfast wanted' : sel.hotel_prefs.breakfast === false ? 'room only' : '', sel.hotel_prefs.requests].filter(Boolean).join(' · ')}</Text>}
          {sel.reapproval_reasons?.length > 0 && <CurText text={`⚠ Needs the Operations Head: ${sel.reapproval_reasons.join('; ')}`} style={{ fontSize: 12.5, color: '#B45309', fontWeight: '600' }} testID="selection-reapproval-reasons" />}
          {sel.reapproved && <Text style={{ fontSize: 12.5, color: '#15803D', fontWeight: '600' }}>✓ re-approved by {sel.reapproved.by?.name}{sel.reapproved.comment ? ` — ${sel.reapproved.comment}` : ''}</Text>}
        </View>
      )}
      {d.selection_rejected && !sel && <View style={st.warn} testID="selection-declined"><Text style={st.warnTxt}>The Operations Head declined the earlier selection — {d.selection_rejected.comment}. Choose another option.</Text></View>}
      {d.alternatives_requested && d.status === 'with_travel_desk' && <View style={st.warn} testID="alternatives-requested"><Text style={st.warnTxt}>You asked for alternatives: {d.alternatives_requested.comment}</Text></View>}
      {fl.length > 0 && <><Text style={st.label}>Flight</Text>{fl.map((o) => <OptionCard key={o.option_id} o={o} kind="flight" cur={d.currency} selected={sel?.flight_option_id === o.option_id} picked={pick.flight === o.option_id} canPick={!!can.select} onPick={() => setPick((p) => ({ ...p, flight: o.option_id }))} testID={`flight-option-${o.option_id}`} />)}</>}
      {ho.length > 0 && <><Text style={st.label}>Hotel</Text>{ho.map((o) => <OptionCard key={o.option_id} o={o} kind="hotel" cur={d.currency} selected={sel?.hotel_option_id === o.option_id} picked={pick.hotel === o.option_id} canPick={!!can.select} onPick={() => setPick((p) => ({ ...p, hotel: o.option_id }))} testID={`hotel-option-${o.option_id}`} />)}</>}
      {can.select && (
        <View style={{ gap: 8 }}>
          {needH && (
            <View style={{ gap: 6 }} testID="options-hotel-prefs">
              <Toggle label="Add breakfast" value={bf} onChange={setBf} testID="options-hotel-breakfast" />
              <TextInput style={st.input} value={req} onChangeText={setReq} placeholder="Requests for the hotel (early check-in, late check-out…)" placeholderTextColor={Colors.textDisabled} testID="options-hotel-requests" />
            </View>
          )}
          {total > 0 && <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6, justifyContent: 'flex-end' }}><Text style={{ fontSize: 13, color: Colors.textSecondary }}>Your pick:</Text><Amt v={total} cur={d.currency} size={15} testID="options-pick-total" /></View>}
          <TouchableOpacity style={[st.btn, (busy || (needF && !pick.flight) || (needH && !pick.hotel)) && { opacity: 0.5 }]} disabled={busy || (needF && !pick.flight) || (needH && !pick.hotel)} onPress={select} testID="options-select-btn"><Ionicons name="checkmark-circle-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Selecting…' : 'Select these options'}</Text></TouchableOpacity>
        </View>
      )}
      {can.request_alternatives && <TouchableOpacity style={st.btnGhost} onPress={() => setAlt(true)} testID="options-alternatives-btn"><Ionicons name="swap-horizontal-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Ask the desk for alternatives</Text></TouchableOpacity>}
      <CommentSheet visible={alt} title="Ask the travel desk for alternatives" hint="Tell the desk what you need instead (timing, airline, hotel area, budget…)." need submitLabel="Send to desk" onClose={() => setAlt(false)} testID="alternatives-sheet"
        onSubmit={async (c) => { await api.post(`/travel/requests/${d.trip_id}/request-alternatives`, { comment: c }); notify('Sent', 'The travel desk will send fresh options'); reload(); }} />
    </View>
  );
}
