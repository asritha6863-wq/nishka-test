/** pt.509 — hotel booking on the phone: progress for everyone · desk asks hotels (e-mail + secure reply link) · replies · send options ·
 *  booking request · record a reply · Accounts pay · booking confirmation */
import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, Amt, Pill, Chips, ddmmyyyy, dateTime, openFile, replyTime, TRAVEL_BLUE } from '../shared';
import { RecordSheet, PaySheet, Stage, PAY_MODES, payMode } from './HotelSheets';

const HOTEL_PINK = '#C04365';
const BASE_STEPS = ['Hotels asked', 'Options to you', 'Hotel picked', 'Booking request'];
const stepsFor = (pm: string) => (pm === 'prepaid' ? [...BASE_STEPS, 'Hotel confirmed', 'Accounts paid', 'Confirmation in'] : [...BASE_STEPS, 'Hotel confirmed · booked']);
const stepOf = (d: any, last: number) => {
  const s = d.status;
  if (['booked', 'paid', 'bill_submitted'].includes(s) && d.booking?.hotel) return last;
  return ({ payment_sent: 5, hotel_confirmed: 4, hotel_requested: 3, option_selected: 2, pending_reapproval: 2, options_sent: 1, with_travel_desk: 0 } as any)[s] ?? -1;
};
export const scoreLine = (sc: any) => [sc.reply_hours != null && `replies ~${replyTime(sc.reply_hours)}`, sc.avg_rate && `avg ${sc.currency} ${Math.round(sc.avg_rate)}/night`, sc.booked && `booked ${sc.booked}×`].filter(Boolean).join(' · ') || `asked ${sc.asked}×`;
const prefsText = (d: any) => {
  const p = d.selection?.hotel_prefs || {};
  const bf = p.breakfast ?? (d.hotel?.breakfast_needed ? true : null);
  return [bf === true ? 'breakfast wanted' : bf === false ? 'room only' : '', p.requests || d.hotel?.requests].filter(Boolean).join(' · ');
};
const err = (e: any, f = 'Something went wrong') => e?.response?.data?.detail || e?.message || f;

async function shareLink(d: any, stage: Stage, rfqId?: string) {
  try {
    const r = (await api.post(`/travel/requests/${d.trip_id}/hotel/link`, { stage, rfq_id: rfqId })).data;
    await Clipboard.setStringAsync(r.text);
    notify('Link copied', `Paste it into WhatsApp for ${r.hotel}. The e-mailed link for this step stops working.`);
  } catch (e: any) { notify('Could not create the link', err(e)); }
}

export function HotelProgress({ d }: { d: any }) {
  const hb = d.hotel_booking || {};
  const pm = payMode(d);
  const STEPS = stepsFor(hb.payment_mode);   // payment step shown only once the desk chose 'Accounts pay before arrival'
  const last = STEPS.length - 1;
  const i = stepOf(d, last);
  if (d.travel_mode !== 'hotel' || i < 0) return null;
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: HOTEL_PINK }]} testID="hotel-progress">
      <Text style={[st.section, { color: HOTEL_PINK }]}>Hotel booking</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {STEPS.map((l, k) => <Pill key={l} text={`${k < i || (k === i && k === last) ? '✓' : k === i ? '●' : '○'} ${l}`} color={k <= i ? (k === i && k !== last ? TRAVEL_BLUE : '#16A34A') : '#9CA3AF'} testID={`hotel-step-${k}`} />)}
      </View>
      {!!hb.hotel?.name && <Text style={{ fontSize: 13, color: Colors.textPrimary }} testID="hotel-progress-hotel">{hb.hotel.name} · {PAY_MODES[pm].toLowerCase()}{hb.confirm?.amount && pm === 'prepaid' ? ' · to pay ' : ''}</Text>}
      {!!prefsText(d) && <Text style={st.hint} testID="hotel-progress-prefs">Guest: {prefsText(d)}</Text>}
      {!!hb.confirm?.amount && pm === 'prepaid' && <Amt v={hb.confirm.amount} cur={d.currency} size={13} testID="hotel-progress-amount" />}
      {pm === 'pay_at_checkin' && ['booked', 'paid'].includes(d.status) && <Text style={[st.hint, { color: '#B45309' }]} testID="hotel-progress-pay-at-hotel">Pay the hotel at check-in / check-out, keep the bill and claim it here after the stay.</Text>}
      {pm === 'bill_after' && d.status === 'booked' && <Text style={st.hint} testID="hotel-progress-bill-after">The hotel sends its bill to Accounts after check-out.</Text>}
      {!!hb.final?.confirmation_no && <Text style={{ fontSize: 13, fontWeight: '800', color: '#16A34A' }} testID="hotel-progress-conf">Confirmation {hb.final.confirmation_no}</Text>}
      {!!hb.declined && d.status === 'with_travel_desk' && <Text style={[st.hint, { color: '#B45309' }]}>{hb.hotel?.name} could not confirm — {hb.declined.note}. The desk is sending other options.</Text>}
    </View>
  );
}

function ReplyRow({ d, h, onRecord }: { d: any; h: any; onRecord: () => void }) {
  const r = h.reply || {};
  const color = h.status === 'replied' ? '#16A34A' : h.status === 'declined' ? '#DC2626' : '#D97706';
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 4 }} testID={`hotel-rfq-${h.rfq_id}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name="bed-outline" size={16} color={HOTEL_PINK} />
        <Text style={{ flex: 1, fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary }}>{h.name}</Text>
        <Pill text={h.status === 'replied' ? 'rooms offered' : h.status === 'declined' ? 'no rooms' : 'waiting'} color={color} testID={`hotel-rfq-${h.rfq_id}-status`} />
      </View>
      <Text style={st.hint}>{h.email} · asked {dateTime(h.asked_at)} · e-mail {h.email_status}</Text>
      {!!r.accounts_email && <Text style={st.hint} testID={`hotel-rfq-${h.rfq_id}-accounts`}>Accounts: {r.accounts_email}</Text>}
      {h.status === 'replied' && (
        <View style={{ gap: 2 }}>
          <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}>
            <Text style={st.v}>{r.room_type || 'Room'} ·</Text><Amt v={r.rate_per_night} cur={d.currency} size={13} /><Text style={st.hint}>/night · total</Text><Amt v={r.total} cur={d.currency} size={13} testID={`hotel-rfq-${h.rfq_id}-total`} />
          </View>
          <Text style={st.hint}>{[r.breakfast ? 'breakfast included' : 'room only', r.cancellation, r.valid_until && `valid till ${ddmmyyyy(r.valid_until)}`, h.via === 'email' ? 'read from their e-mail — check' : h.via === 'desk' ? 'recorded by the desk' : 'via the reply link'].filter(Boolean).join(' · ')}</Text>
          {!!r.note && <Text style={st.hint}>“{r.note}”</Text>}
        </View>
      )}
      {h.status === 'declined' && !!r.note && <Text style={st.hint}>“{r.note}”</Text>}
      {(h.file_ids || []).map((fid: string) => <TouchableOpacity key={fid} onPress={() => openFile(fid)} testID={`hotel-rfq-file-${fid}`}><Text style={{ color: TRAVEL_BLUE, fontSize: 12, fontWeight: '700' }}>Open the hotel's attachment</Text></TouchableOpacity>)}
      {h.status === 'asked' && (
        <View style={{ flexDirection: 'row', gap: 6 }}>
          <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={onRecord} testID={`hotel-rfq-${h.rfq_id}-record`}><Text style={st.btnGhostTxt}>Record reply</Text></TouchableOpacity>
          <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={() => shareLink(d, 'rates', h.rfq_id)} testID={`hotel-rfq-${h.rfq_id}-link`}><Ionicons name="link-outline" size={14} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Copy link</Text></TouchableOpacity>
        </View>
      )}
    </View>
  );
}

function AskForm({ d, reload }: { d: any; reload: () => void }) {
  const [saved, setSaved] = useState<any[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [rows, setRows] = useState<{ name: string; email: string }[]>([{ name: '', email: '' }]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const asked = new Set(((d.hotel_rfq?.hotels) || []).map((h: any) => h.email));
  useEffect(() => { api.get(`/travel/hotels?city=${encodeURIComponent(d.hotel?.city || d.to_city || '')}`).then((r) => setSaved((r.data?.hotels || []).filter((v: any) => v.email && !asked.has(v.email)).slice(0, 12))).catch(() => setSaved([])); }, [d.hotel_rfq?.hotels?.length]);   // pt.511 — saved hotels, same city first
  const toggle = (n: string) => setPicked((p) => (p.includes(n) ? p.filter((x) => x !== n) : p.length >= 3 ? p : [...p, n]));
  const send = async () => {
    const hotels = [...saved.filter((v) => picked.includes(v.name)).map((v) => ({ name: v.name, email: v.email })), ...rows.filter((r) => r.name.trim() || r.email.trim())];
    if (!hotels.length) { notify('Add a hotel', 'Pick a saved hotel or type a hotel name and its reservations e-mail'); return; }
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/hotel/ask`, { hotels, note }); setPicked([]); setRows([{ name: '', email: '' }]); setNote(''); notify('Sent', `Enquiry e-mailed from Nishka One to ${hotels.length} hotel(s)`); reload(); }
    catch (e: any) { notify('Could not send', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 8 }} testID="hotel-ask-form">
      {saved.length > 0 && <>
        <Text style={st.label}>Saved hotels · same city first (Travel → Hotels)</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          {saved.map((v) => (
            <TouchableOpacity key={v.email} onPress={() => toggle(v.name)} style={[st.chip, { borderRadius: 12, paddingVertical: 6 }, picked.includes(v.name) && st.chipOn]} testID={`hotel-saved-${v.name}`}>
              <Text style={[st.chipTxt, picked.includes(v.name) && { color: '#fff' }]}>{v.name}{v.city ? ` · ${v.city}` : ''}</Text>
              {!!v.score && <Text style={{ fontSize: 10.5, color: picked.includes(v.name) ? '#ffffffcc' : Colors.textSecondary }} testID={`hotel-saved-${v.name}-score`}>{scoreLine(v.score)}</Text>}
            </TouchableOpacity>
          ))}
        </View>
      </>}
      <Text style={st.label}>Other hotels</Text>
      {rows.map((r, i) => (
        <View key={i} style={{ flexDirection: 'row', gap: 6 }}>
          <TextInput style={[st.input, { flex: 1 }]} value={r.name} onChangeText={(v) => setRows((x) => x.map((y, j) => (j === i ? { ...y, name: v } : y)))} placeholder="Hotel name" placeholderTextColor={Colors.textDisabled} testID={`hotel-ask-name-${i}`} />
          <TextInput style={[st.input, { flex: 1.3 }]} value={r.email} onChangeText={(v) => setRows((x) => x.map((y, j) => (j === i ? { ...y, email: v.trim() } : y)))} placeholder="reservations@hotel.com" autoCapitalize="none" keyboardType="email-address" placeholderTextColor={Colors.textDisabled} testID={`hotel-ask-email-${i}`} />
        </View>
      ))}
      {rows.length < 3 && <TouchableOpacity onPress={() => setRows((x) => [...x, { name: '', email: '' }])} testID="hotel-ask-add-row"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 12.5 }}>+ Add another hotel</Text></TouchableOpacity>}
      <TextInput style={[st.input, { minHeight: 48, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholder="Note for the hotels (optional) — e.g. late check-in, near the client site" placeholderTextColor={Colors.textDisabled} testID="hotel-ask-note" />
      <TouchableOpacity style={[st.btn, { backgroundColor: HOTEL_PINK }, busy && { opacity: 0.6 }]} onPress={send} disabled={busy} testID="hotel-ask-send"><Ionicons name="mail-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : 'E-mail the hotels from Nishka One'}</Text></TouchableOpacity>
      <Text style={st.hint}>Each hotel gets the guest names, dates and a secure reply link. Once every hotel answers, the options go to the requester automatically.</Text>
    </View>
  );
}

export function HotelAsk({ d, reload }: { d: any; reload: () => void }) {
  const can = d.can || {};
  const hs: any[] = d.hotel_rfq?.hotels || [];
  const [rec, setRec] = useState<any>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!can.hotel_ask && !hs.length) return null;
  if (!can.hotel_ask && !(d.can?.desk)) return null;
  const replied = hs.filter((h) => h.status === 'replied');
  const sendOpts = async () => {
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/hotel/send-options`, { rfq_ids: replied.map((h) => h.rfq_id) }); notify('Sent', `${Math.min(3, replied.length)} hotel option(s) sent to ${d.requested_by?.name}`); reload(); }
    catch (e: any) { notify('Could not send', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: HOTEL_PINK }]} testID="hotel-ask-card">
      <View style={{ flexDirection: 'row', alignItems: 'center' }}>
        <Text style={[st.section, { color: HOTEL_PINK, flex: 1 }]}>Ask hotels · {hs.length ? `${replied.length}/${hs.length} answered` : 'rooms & rates'}</Text>
        {can.hotel_ask && hs.length > 0 && <TouchableOpacity onPress={() => setOpen((o) => !o)} testID="hotel-ask-more"><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 12.5 }}>{open ? 'Close' : '+ Ask more'}</Text></TouchableOpacity>}
      </View>
      {hs.map((h) => <ReplyRow key={h.rfq_id} d={d} h={h} onRecord={() => setRec(h)} />)}
      {can.hotel_ask && (!hs.length || open) && <AskForm d={d} reload={() => { setOpen(false); reload(); }} />}
      {can.hotel_send_options && <TouchableOpacity style={[st.btn, busy && { opacity: 0.6 }]} onPress={sendOpts} disabled={busy} testID="hotel-send-options"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : `Send ${Math.min(3, replied.length)} option(s) to ${String(d.requested_by?.name || 'the requester').split(' ')[0]}`}</Text></TouchableOpacity>}
      {rec && <RecordSheet d={d} stage="rates" rfqId={rec.rfq_id} hotel={rec.name} onClose={() => setRec(null)} onDone={reload} />}
    </View>
  );
}

function BookingRequest({ d, reload }: { d: any; reload: () => void }) {
  const sel = (d.options?.hotel || []).find((o: any) => o.option_id === d.selection?.hotel_option_id) || {};
  const rfq = (d.hotel_rfq?.hotels || []).find((h: any) => h.rfq_id === sel.rfq_id);
  const hb = d.hotel_booking || {};
  const [email, setEmail] = useState<string>(hb.hotel?.email || sel.email || rfq?.email || '');
  const [acc, setAcc] = useState<string>(hb.hotel?.accounts_email || sel.accounts_email || rfq?.reply?.accounts_email || '');
  const [pm, setPm] = useState<string>(hb.payment_mode || 'prepaid');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const again = d.status === 'hotel_requested';
  const prefs = prefsText(d);
  const send = async () => {
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/hotel/booking-request`, { email, accounts_email: acc, payment_mode: pm, note }); notify('Sent', `Booking request e-mailed to ${sel.name}${acc ? ' (hotel accounts copied)' : ''}`); reload(); }
    catch (e: any) { notify('Could not send', err(e)); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 8 }} testID="hotel-booking-request">
      <Text style={{ fontSize: 13, color: Colors.textPrimary }}>{again ? 'Resend the booking request to' : `${d.requested_by?.name?.split(' ')[0] || 'The requester'} picked`} <Text style={{ fontWeight: '800' }}>{sel.name}</Text></Text>
      {!!prefs && <Text style={st.hint} testID="hotel-booking-prefs">Guest wants: {prefs}</Text>}
      <Text style={st.label}>Front desk / reservations e-mail</Text>
      <TextInput style={st.input} value={email} onChangeText={(v) => setEmail(v.trim())} placeholder="reservations@hotel.com" autoCapitalize="none" keyboardType="email-address" placeholderTextColor={Colors.textDisabled} testID="hotel-booking-email" />
      <Text style={st.label}>Hotel accounts e-mail (copied, if you have it)</Text>
      <TextInput style={st.input} value={acc} onChangeText={(v) => setAcc(v.trim())} placeholder="accounts@hotel.com" autoCapitalize="none" keyboardType="email-address" placeholderTextColor={Colors.textDisabled} testID="hotel-booking-accounts-email" />
      <Text style={st.label}>Who pays the hotel</Text>
      <Chips options={Object.entries(PAY_MODES).map(([key, label]) => ({ key, label }))} value={pm} onChange={setPm} testID="hotel-booking-paymode" />
      <Text style={st.hint}>{pm === 'prepaid' ? 'The hotel replies with the amount and bank details → Accounts pay → the hotel sends the voucher.' : pm === 'bill_after' ? 'The hotel confirms now; after check-out it e-mails the bill straight to Accounts.' : 'The hotel confirms now; the employee pays at the hotel and claims it back.'}</Text>
      <TextInput style={[st.input, { minHeight: 44, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholder="Note for the hotel (optional)" placeholderTextColor={Colors.textDisabled} testID="hotel-booking-note" />
      <TouchableOpacity style={[again ? st.btnGhost : [st.btn, { backgroundColor: HOTEL_PINK }], busy && { opacity: 0.6 }]} onPress={send} disabled={busy} testID="hotel-booking-send">
        <Ionicons name="mail-outline" size={16} color={again ? TRAVEL_BLUE : '#fff'} /><Text style={again ? st.btnGhostTxt : st.btnTxt}>{busy ? 'Sending…' : again ? 'Resend booking request' : 'Send booking request to the hotel'}</Text>
      </TouchableOpacity>
    </View>
  );
}

export function HotelBooking({ d, reload }: { d: any; reload: () => void }) {
  const can = d.can || {};
  const hb = d.hotel_booking || {};
  const [rec, setRec] = useState<Stage | null>(null);
  const [pay, setPay] = useState(false);
  const show = d.travel_mode === 'hotel' && (can.hotel_send || can.hotel_reply || can.hotel_pay || (d.can?.desk && hb.hotel));
  if (!show) return null;
  const c = hb.confirm;
  const name = hb.hotel?.name || 'the hotel';
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: '#7C3AED' }]} testID="hotel-booking-card">
      <Text style={[st.section, { color: '#7C3AED' }]}>{can.hotel_pay && !can.hotel_send ? 'Accounts · pay the hotel' : 'Hotel booking'}</Text>
      {d.status === 'hotel_requested' && <Text style={st.hint} testID="hotel-booking-waiting">Waiting for {name} to confirm · {PAY_MODES[payMode(d)].toLowerCase()} · requested {dateTime(hb.requested_at)} · e-mail {hb.email_status}{hb.hotel?.accounts_email ? ` · accounts ${hb.hotel.accounts_email} copied` : ''}</Text>}
      {!!c && <View style={{ gap: 3 }} testID="hotel-confirm-details">
        <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.v}>{name} confirmed{c.amount ? (payMode(d) === 'prepaid' ? ' · to pay' : ' · total') : ''}</Text>{!!c.amount && <Amt v={c.amount} cur={d.currency} size={14} testID="hotel-confirm-amount" />}</View>
        <Text style={st.hint}>{[c.confirmation_no && `ref ${c.confirmation_no}`, c.pay_by && `pay by ${ddmmyyyy(c.pay_by)}`, c.via === 'desk' ? 'recorded by the desk' : 'via the hotel\u2019s link', dateTime(c.at)].filter(Boolean).join(' · ')}</Text>
        {!!c.payment_details && <View style={st.info}><Text style={st.infoTxt} testID="hotel-payment-details">{c.payment_details}</Text></View>}
        {(c.file_ids || []).map((fid: string) => <TouchableOpacity key={fid} onPress={() => openFile(fid)}><Text style={{ color: TRAVEL_BLUE, fontSize: 12, fontWeight: '700' }}>Open the hotel's proforma / confirmation</Text></TouchableOpacity>)}
      </View>}
      {!!hb.payment && <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }} testID="hotel-payment-done"><Text style={st.v}>Paid</Text><Amt v={hb.payment.amount} cur={d.currency} size={13} /><Text style={st.hint}>· ref {hb.payment.payment_ref} · {ddmmyyyy(hb.payment.paid_on)} · by {hb.payment.by?.name}</Text></View>}
      {(hb.inbox || []).map((m: any, i: number) => <View key={i} style={st.info}><Text style={st.infoTxt}>📨 {m.sender} · {dateTime(m.at)}{'\n'}{m.subject}{'\n'}{String(m.text || '').slice(0, 280)}</Text>{(m.files || []).map((f: any) => <TouchableOpacity key={f.file_id} onPress={() => openFile(f.file_id)}><Text style={{ color: TRAVEL_BLUE, fontSize: 12, fontWeight: '700' }}>{f.name}</Text></TouchableOpacity>)}</View>)}
      {can.hotel_send && <BookingRequest d={d} reload={reload} />}
      {can.hotel_reply && (
        <View style={{ flexDirection: 'row', gap: 6 }}>
          <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={() => setRec(d.status === 'hotel_requested' ? 'booking' : 'final')} testID="hotel-record-btn"><Text style={st.btnTxt}>{d.status === 'hotel_requested' ? "Record hotel's confirmation" : 'Record booking confirmation'}</Text></TouchableOpacity>
          <TouchableOpacity style={st.btnGhost} onPress={() => shareLink(d, d.status === 'hotel_requested' ? 'booking' : 'final')} testID="hotel-booking-link"><Ionicons name="link-outline" size={14} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Copy link</Text></TouchableOpacity>
        </View>
      )}
      {can.hotel_pay && <TouchableOpacity style={[st.btn, { backgroundColor: '#16A34A' }]} onPress={() => setPay(true)} testID="hotel-pay-btn"><Ionicons name="card-outline" size={16} color="#fff" /><Text style={st.btnTxt}>Pay hotel</Text></TouchableOpacity>}
      {d.status === 'payment_sent' && <Text style={st.hint}>Waiting for {name}'s booking confirmation — the hotel got the payment details and a link to send it.</Text>}
      {rec && <RecordSheet d={d} stage={rec} hotel={name} onClose={() => setRec(null)} onDone={reload} />}
      {pay && <PaySheet d={d} onClose={() => setPay(false)} onDone={reload} />}
    </View>
  );
}
