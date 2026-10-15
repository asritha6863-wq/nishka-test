/** pt.372 — desk helpers shared by the Options editor and the Booking sheet on the phone:
 *  quote reader (paste / upload → options), policy strip + per-option flags, fare-memory reuse, e-ticket reader with passenger-name check. */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Linking } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, postFile, Amt, CABIN, TRAVEL_BLUE } from '../shared';

const RANK: Record<string, number> = { economy: 0, premium_economy: 1, business: 2, first: 3 };
const num = (v: any) => (v === '' || v == null ? 0 : Number(v) || 0);

export function useDeskContext(tripId: string, enabled = true) {
  const [ctx, setCtx] = useState<any>(null);
  const load = async () => { try { setCtx((await api.get(`/travel/requests/${tripId}/desk-context`)).data); } catch { setCtx(null); } };
  useEffect(() => { if (enabled) load(); }, [tripId, enabled]);
  return { ctx, reload: load };
}

export function optionFlags(kind: 'flight' | 'hotel', o: any, pol: any, travelers: number): string[] {
  if (!pol) return [];
  const out: string[] = [];
  if (kind === 'flight') {
    if (RANK[o.cabin_class || 'economy'] > RANK[pol.allowed_cabin || 'economy']) out.push(`${CABIN[o.cabin_class]} is above the ${pol.allowed_cabin_label} allowed for this grade`);
    const total = num(o.fare_per_person) * (travelers || 1) + num(o.taxes);
    if (pol.reapproval_limit && total > pol.reapproval_limit) out.push(`${pol.currency} ${total.toLocaleString()} is above the ${pol.currency} ${Number(pol.reapproval_limit).toLocaleString()} re-approval limit`);
  } else if (pol.hotel_cap_per_night && num(o.rate_per_night) > pol.hotel_cap_per_night) out.push(`${pol.currency} ${num(o.rate_per_night).toLocaleString()}/night is above the ${pol.currency} ${Number(pol.hotel_cap_per_night).toLocaleString()} cap`);
  if (o.valid_until && o.valid_until < new Date().toISOString().slice(0, 10)) out.push('quote already expired');
  return out;
}

export const Flags = ({ flags, testID }: { flags: string[]; testID: string }) => (flags.length ? (
  <View style={{ gap: 2, marginTop: 4 }} testID={testID}>{flags.map((f, i) => <Text key={i} style={{ fontSize: 11.5, color: '#B91C1C', fontWeight: '700' }}>⚠ {f}</Text>)}</View>
) : null);

export const PolicyStrip = ({ pol, travelers }: { pol: any; travelers: number }) => (pol ? (
  <View style={{ backgroundColor: '#F8FAFC', borderRadius: 10, padding: 8, gap: 2 }} testID="policy-strip">
    <Text style={{ fontSize: 12, fontWeight: '800', color: Colors.textPrimary }}>Policy for this trip · {travelers} pax</Text>
    <Text style={{ fontSize: 12, color: Colors.textSecondary }} testID="policy-cabin">cabin ≤ {pol.allowed_cabin_label}{pol.hotel_cap_per_night ? ` · hotel ≤ ${pol.currency} ${Number(pol.hotel_cap_per_night).toLocaleString()}/night` : ''}{pol.reapproval_limit ? ` · re-approval above ${pol.currency} ${Number(pol.reapproval_limit).toLocaleString()}` : ''}</Text>
    <Text style={st.hint}>Options that cross a limit are flagged in red as you type.</Text>
  </View>
) : null);

export function QuoteReader({ d, onParsed }: { d: any; onParsed: (r: any) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const done = (r: any) => {
    setNote(`${r.note}${r.currency_differs ? ` · quote in ${r.currency}, trip in ${d.currency}` : ''}`);
    if (r.flight?.length || r.hotel?.length) { onParsed(r); notify('Quote read', `${r.flight.length} flight + ${r.hotel.length} hotel option(s) filled — check every figure`); }
  };
  const readText = async () => {
    if (!text.trim()) { notify('Paste first', 'Paste the agency quote text, or upload the quote file'); return; }
    setBusy(true);
    try { const fd = new FormData(); fd.append('text', text.trim()); done((await api.post(`/travel/requests/${d.trip_id}/options/parse`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000, transformRequest: (x: any) => x })).data); }
    catch (e: any) { notify('Could not read', e?.response?.data?.detail || 'Try again or type the options'); } finally { setBusy(false); }
  };
  const readFile = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(true);
      done(await postFile(`/travel/requests/${d.trip_id}/options/parse`, r.assets[0].uri, r.assets[0].name, r.assets[0].mimeType || 'application/pdf', text.trim() ? { text: text.trim() } : undefined));
    } catch (e: any) { notify('Could not read', e?.response?.data?.detail || 'Try again or type the options'); } finally { setBusy(false); }
  };
  return (
    <View style={{ borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#EEF2FF', borderRadius: 12, padding: 10, gap: 8 }} testID="quote-reader">
      <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} onPress={() => setOpen((v) => !v)} testID="quote-reader-toggle">
        <Ionicons name="sparkles-outline" size={16} color={TRAVEL_BLUE} /><Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>Paste a quote → fill the options</Text><Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      {open && <>
        <TextInput style={[st.input, { minHeight: 90, textAlignVertical: 'top' }]} value={text} onChangeText={setText} multiline placeholder={'Option 1: Emirates EK500 … AED 1,250 per person + taxes …\nHotel: Taj Santacruz AED 520/night × 5 nights …'} placeholderTextColor={Colors.textDisabled} testID="quote-text" />
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={readText} disabled={busy} testID="quote-read"><Ionicons name="sparkles-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Reading…' : 'Read quote'}</Text></TouchableOpacity>
          <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={readFile} disabled={busy} testID="quote-file"><Ionicons name="document-attach-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Upload PDF / photo</Text></TouchableOpacity>
        </View>
        {!!note && <Text style={st.hint} testID="quote-note">{note}</Text>}
        <Text style={st.hint}>Counts on the Receipt OCR meter / monthly cap.</Text>
      </>}
    </View>
  );
}

export function FareMemory({ fm, cur, onReuseFlight, onReuseHotel }: { fm: any; cur: string; onReuseFlight?: (f: any) => void; onReuseHotel?: (h: any) => void }) {
  const [open, setOpen] = useState(false);
  if (!fm || (!fm.flights?.length && !fm.hotels?.length)) return null;
  const t = fm.typical || {};
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 6 }} testID="fare-memory">
      <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} onPress={() => setOpen((v) => !v)} testID="fare-memory-toggle">
        <Ionicons name="time-outline" size={16} color={Colors.textSecondary} />
        <Text style={{ fontSize: 12.5, color: Colors.textPrimary, flex: 1 }}><Text style={{ fontWeight: '800' }}>Fare memory</Text>{t.flights ? ` · ${t.flights} past flight(s) · typical ${cur} ${Number(t.fare_per_person || 0).toLocaleString()}/person` : ''}{t.hotels ? ` · ${t.hotels} hotel stay(s) · typical ${cur} ${Number(t.rate_per_night || 0).toLocaleString()}/night` : ''}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      {open && <>
        {(fm.flights || []).map((f: any) => <View key={f.trip_id} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} testID={`fm-flight-${f.number}`}><Text style={{ flex: 1, fontSize: 12, color: Colors.textPrimary }}><Text style={{ fontWeight: '700' }}>{f.airline}</Text> {f.flight_numbers || ''} · {CABIN[f.cabin_class]} · {f.currency} {Number(f.fare_per_person || 0).toLocaleString()}/person · {f.number}</Text>{onReuseFlight && <TouchableOpacity onPress={() => onReuseFlight(f)} testID={`fm-flight-${f.number}-reuse`}><Text style={{ color: TRAVEL_BLUE, fontWeight: '800', fontSize: 12 }}>Reuse</Text></TouchableOpacity>}</View>)}
        {(fm.hotels || []).map((h: any) => <View key={h.trip_id} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} testID={`fm-hotel-${h.number}`}><Text style={{ flex: 1, fontSize: 12, color: Colors.textPrimary }}><Text style={{ fontWeight: '700' }}>{h.name}</Text>{h.room_type ? ` · ${h.room_type}` : ''} · {h.currency} {Number(h.rate_per_night || 0).toLocaleString()}/night · {h.number}</Text>{onReuseHotel && <TouchableOpacity onPress={() => onReuseHotel(h)} testID={`fm-hotel-${h.number}-reuse`}><Text style={{ color: TRAVEL_BLUE, fontWeight: '800', fontSize: 12 }}>Reuse</Text></TouchableOpacity>}</View>)}
      </>}
    </View>
  );
}

const MATCH_LABEL: Record<string, string> = { exact: 'matches passport', close: 'differs slightly from passport', mismatch: 'does not match passport', missing: 'not on this document' };

export function TicketReader({ d, onParsed }: { d: any; onParsed: (r: any, file: { uri: string; name: string; type: string }) => void }) {
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<any>(null);
  const pick = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(true);
      const a = r.assets[0];
      const out = await postFile(`/travel/requests/${d.trip_id}/booking/parse`, a.uri, a.name, a.mimeType || 'application/pdf');
      setRes(out); onParsed(out, { uri: a.uri, name: a.name, type: a.mimeType || 'application/pdf' });
      notify(out.kind === 'voucher' ? 'Voucher read' : 'E-ticket read', out.name_issues ? `${out.name_issues} passenger name issue(s) — check before travel` : 'Details filled — check and save');
    } catch (e: any) { notify('Could not read', e?.response?.data?.detail || 'Type the details instead'); } finally { setBusy(false); }
  };
  return (
    <View style={{ borderWidth: 1, borderColor: '#C7D2FE', backgroundColor: '#EEF2FF', borderRadius: 12, padding: 10, gap: 6 }} testID="ticket-reader">
      <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} onPress={pick} disabled={busy} testID="ticket-read">
        <Ionicons name="scan-outline" size={16} color={TRAVEL_BLUE} /><Text style={{ fontWeight: '800', fontSize: 13.5, color: TRAVEL_BLUE, flex: 1 }}>{busy ? 'Reading…' : 'Read the e-ticket / voucher'}</Text><Ionicons name="cloud-upload-outline" size={16} color={TRAVEL_BLUE} />
      </TouchableOpacity>
      <Text style={st.hint}>PNR, ticket numbers, costs and the hotel confirmation are filled; each passenger name is checked against the passport.</Text>
      {res && <View style={{ gap: 2 }} testID="ticket-result">
        {(res.matches || []).map((m: any) => <Text key={m.employee_id} style={{ fontSize: 12, color: m.match === 'exact' ? '#15803D' : '#B91C1C', fontWeight: '700' }} testID={`ticket-match-${m.employee_id}`}>{m.match === 'exact' ? '✓' : '⚠'} {m.name} — {MATCH_LABEL[m.match]}{m.ticket_name && m.match !== 'exact' ? ` (ticket: ${m.ticket_name})` : ''}</Text>)}
        {res.unmatched?.length > 0 && <Text style={{ fontSize: 12, color: '#B91C1C' }}>Not on this trip: {res.unmatched.map((u: any) => u.ticket_name).join(', ')}</Text>}
      </View>}
    </View>
  );
}

export const openLink = (url: string) => Linking.openURL(url).catch(() => notify('Could not open', url));
