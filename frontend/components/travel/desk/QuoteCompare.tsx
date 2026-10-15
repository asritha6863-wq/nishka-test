/** pt.374 — Quote Compare on the phone: agency replies · current options · paid last time, cheapest first, best price marked, one-tap Use */
import React, { useMemo, useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, Modal, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, CABIN, TRAVEL_BLUE } from '../shared';
import { optionFlags } from './DeskAssist';

const rowToFlight = (r: any) => (r.source.kind === 'memory'
  ? { airline: r.o.airline || '', flight_numbers: r.o.flight_numbers || '', cabin_class: r.o.cabin_class || 'economy', fare_per_person: num(r.o.fare_per_person), taxes: 0, baggage: r.o.baggage || '', rules: r.o.rules || '', note: `as booked on ${r.o.number}`, recommended: true }
  : { ...r.o, recommended: true, note: [r.o.note, r.source.kind === 'inbox' ? `quote from ${r.source.label}` : null].filter(Boolean).join(' · ') });
const rowToHotel = (r: any) => (r.source.kind === 'memory'
  ? { name: r.o.name || '', address: r.o.address || '', distance: r.o.distance || '', room_type: r.o.room_type || '', rate_per_night: num(r.o.rate_per_night), nights: r.nt, rooms: r.rm, taxes: 0, note: `as booked on ${r.o.number}`, recommended: true }
  : { ...r.o, recommended: true, note: [r.o.note, r.source.kind === 'inbox' ? `quote from ${r.source.label}` : null].filter(Boolean).join(' · ') });
const clean = (rows: any[]) => rows.map((r) => Object.fromEntries(Object.entries(r).filter(([k]) => !['currency', 'fare_aed', 'rate_aed', 'trip_id', 'number', 'depart_date', 'route', 'travelers'].includes(k)).map(([k, v]) => [k, v === '' ? null : v])));

export async function sendPicked(d: any, p: { flight: any[]; hotel: any[]; message: string; sources: any[] }) {
  const r = await api.put(`/travel/requests/${d.trip_id}/options`, { mode: 'single', flight: clean(p.flight), hotel: clean(p.hotel), message: p.message || '' });
  await Promise.all([...new Set(p.sources.filter((s) => s?.kind === 'inbox' && s.entry?.status === 'new').map((s) => s.entry.inbox_id))].map((id) => api.post(`/travel/requests/${d.trip_id}/quote-inbox/${id}`, { status: 'applied' }).catch(() => {})));
  return r.data;
}

const Sheet = ({ visible, title, onClose, children, testID }: { visible: boolean; title: string; onClose: () => void; children: React.ReactNode; testID: string }) => (
  <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
    <View style={st.overlay}>
      <View style={[st.sheet, { maxHeight: '94%' }]} testID={testID}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}><Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{title}</Text><TouchableOpacity onPress={onClose} testID={`${testID}-close`}><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity></View>
        {children}
      </View>
    </View>
  </Modal>
);

const num = (v: any) => (v === '' || v == null ? 0 : Number(v) || 0);
const short = (s: string) => (s || '').replace(/<.*>/, '').replace(/@.*/, '').trim() || 'agency';
const hrs = (h: number | null) => (h == null ? null : h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${Math.round(h)} h` : `${Math.round(h / 24)} d`);

/** pt.376 — "#1 · cheapest 67% · ~3 h reply" badge for an agency */
const ScoreBadge = ({ a, testID }: { a: any; testID: string }) => (!a?.quotes ? null : (
  <Text style={{ fontSize: 10.5, fontWeight: '800', color: a.rank === 1 ? '#15803D' : a.rank === 2 ? '#B45309' : Colors.textSecondary, backgroundColor: a.rank === 1 ? '#DCFCE7' : a.rank === 2 ? '#FEF3C7' : '#F1F5F9', paddingHorizontal: 6, paddingVertical: 1, borderRadius: 999, overflow: 'hidden' }} testID={testID}>
    #{a.rank}{a.win_pct != null ? ` · cheapest ${a.win_pct}%` : ''}{a.reply_hours != null ? ` · ~${hrs(a.reply_hours)} reply` : ''}
  </Text>
));

/** pt.376 — ranked agency list (who quotes cheapest, who replies fastest) */
function Scorecard({ sc }: { sc: any }) {
  const [open, setOpen] = useState(false);
  const rows: any[] = sc?.rows || [];
  if (!rows.length) return null;
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 8, gap: 4 }} testID="cmp-scorecard">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="medal-outline" size={14} color="#B45309" /><Text style={{ fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>Agency scorecard</Text>
        {rows.length > 3 ? <TouchableOpacity onPress={() => setOpen((o) => !o)} testID="cmp-scorecard-toggle"><Text style={{ fontSize: 12, color: TRAVEL_BLUE, fontWeight: '700' }}>{open ? 'Top 3' : `All ${rows.length}`}</Text></TouchableOpacity> : null}
      </View>
      <Text style={st.hint}>{sc.quotes} quote(s) on {sc.trips} trip(s) · last {sc.months} months · ranked by how often an agency was cheapest when several quoted, then reply speed</Text>
      {rows.slice(0, open ? 30 : 3).map((a) => (
        <View key={a.key} style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#F8FAFC', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 5 }} testID={`cmp-score-${a.key}`}>
          <Text style={{ fontSize: 12, fontWeight: '800', color: a.rank === 1 ? '#15803D' : Colors.textSecondary, width: 24 }}>#{a.rank}</Text>
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary }} numberOfLines={1}>{a.name}</Text>
            <Text style={st.hint}>{a.quotes} quote{a.quotes > 1 ? 's' : ''} · {a.win_pct == null ? 'no head-to-head yet' : `cheapest ${a.win_pct}% (${a.wins}/${a.races})`} · {a.reply_hours == null ? 'reply —' : `replies in ~${hrs(a.reply_hours)}`} · used {a.used}×</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

export function buildCompare(d: any, ctx: any, current: any) {
  const pol = ctx?.policy, fm = ctx?.fare_memory;
  const pax = Math.max(1, (d.travelers || []).filter((t: any) => t.status !== 'removed').length);
  const nights = d.hotel?.nights || 1, rooms = d.hotel?.sharing_ok ? 1 : pax;
  const sources: any[] = [];
  for (const e of ctx?.quote_inbox?.entries || []) sources.push({ key: `inbox-${e.inbox_id}`, kind: 'inbox', label: e.agency?.name || short(e.sender), currency: e.currency || d.currency, flight: e.flight || [], hotel: e.hotel || [], entry: e, score: e.agency });
  if (current && (current.flight?.some((o: any) => o.airline) || current.hotel?.some((o: any) => o.name))) sources.push({ key: 'current', kind: 'current', label: 'Current options', currency: d.currency, flight: (current.flight || []).filter((o: any) => o.airline), hotel: (current.hotel || []).filter((o: any) => o.name) });
  if (fm?.flights?.length || fm?.hotels?.length) sources.push({ key: 'memory', kind: 'memory', label: 'Paid last time', currency: d.currency, flight: (fm.flights || []).slice(0, 3).map((f: any) => ({ ...f, taxes: null, total: null, note: `${f.number} · scaled to ${pax} pax` })), hotel: (fm.hotels || []).slice(0, 3).map((h: any) => ({ ...h, taxes: null, total: null, nights, rooms, note: `${h.number} · scaled to ${nights} n × ${rooms} room(s)` })) });
  const flights: any[] = [], hotels: any[] = [];
  for (const s of sources) {
    s.flight.forEach((o: any, idx: number) => { const cur = o.currency || s.currency; flights.push({ id: `${s.key}-f${idx}`, source: s, o, cur, same: cur === d.currency, total: num(o.total) || num(o.fare_per_person) * pax + num(o.taxes), flags: s.kind === 'memory' ? [] : optionFlags('flight', o, pol, pax, fm) }); });
    s.hotel.forEach((o: any, idx: number) => { const cur = o.currency || s.currency; const nt = num(o.nights) || nights, rm = num(o.rooms) || rooms; hotels.push({ id: `${s.key}-h${idx}`, source: s, o, cur, same: cur === d.currency, nt, rm, total: num(o.total) || num(o.rate_per_night) * nt * rm + num(o.taxes), flags: s.kind === 'memory' ? [] : optionFlags('hotel', o, pol, pax, fm) }); });
  }
  const pick = (rows: any[]) => rows.filter((r) => r.source.kind !== 'memory' && r.same && r.total > 0 && !r.flags.length).sort((a, b) => a.total - b.total)[0] || null;
  const bestF = pick(flights), bestH = pick(hotels);
  flights.sort((a, b) => (a.total || Infinity) - (b.total || Infinity));
  hotels.sort((a, b) => (a.total || Infinity) - (b.total || Infinity));
  return { flights, hotels, bestF, bestH, pax };
}

const Src = ({ kind, label }: { kind: string; label: string }) => <Text style={{ fontSize: 11, color: Colors.textSecondary }}><Ionicons name={kind === 'inbox' ? 'mail-outline' : kind === 'current' ? 'create-outline' : 'time-outline'} size={11} /> {label}</Text>;

export function QuoteCompareSheet({ d, ctx, current, visible, onClose, onUseFlight, onUseHotel, canPick, onSent }: { d: any; ctx: any; current: any; visible: boolean; onClose: () => void; onUseFlight?: (r: any) => void; onUseHotel?: (r: any) => void; canPick?: boolean; onSent?: () => void }) {
  const cmp = useMemo(() => buildCompare(d, ctx, current), [d, ctx, current]);
  const cur = d.currency;
  const cap = ctx?.policy?.hotel_cap_per_night || 0;
  const [pick, setPick] = useState<{ flight: string | null; hotel: string | null }>({ flight: null, hotel: null });
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const pf = cmp.flights.find((r) => r.id === pick.flight) || null;
  const ph = cmp.hotels.find((r) => r.id === pick.hotel) || null;
  const pickBest = () => setPick({ flight: d.flight?.required && cmp.bestF ? cmp.bestF.id : null, hotel: d.hotel?.required && cmp.bestH ? cmp.bestH.id : null });
  const send = async () => {
    if (!pf && !ph) { notify('Pick first', 'Pick a flight and / or a hotel'); return; }
    setBusy(true);
    try { await sendPicked(d, { flight: pf && d.flight?.required ? [rowToFlight(pf)] : [], hotel: ph && d.hotel?.required ? [rowToHotel(ph)] : [], message: msg.trim(), sources: [pf?.source, ph?.source].filter(Boolean) }); notify('Sent', 'Recommended options sent — requester notified'); setPick({ flight: null, hotel: null }); onSent?.(); onClose(); }
    catch (e: any) { notify('Could not send', e?.response?.data?.detail || 'Try again'); } finally { setBusy(false); }
  };
  const Card = ({ r, best, kind }: { r: any; best: boolean; kind: 'flight' | 'hotel' }) => {
    const picked = kind === 'flight' ? pick.flight === r.id : pick.hotel === r.id;
    const toggle = () => setPick((p) => (kind === 'flight' ? { ...p, flight: picked ? null : r.id } : { ...p, hotel: picked ? null : r.id }));
    return (
    <View style={{ borderWidth: picked ? 2 : 1, borderColor: picked ? Colors.textPrimary : best ? '#15803D' : Colors.border, backgroundColor: best ? '#ECFDF5' : '#fff', borderRadius: 10, padding: 8, gap: 2 }} testID={`cmp-${r.id}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}><Src kind={r.source.kind} label={r.source.label} /><ScoreBadge a={r.source.score} testID={`cmp-${r.id}-score`} /></View>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
        <Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>{kind === 'flight' ? r.o.airline : r.o.name}</Text>
        {kind === 'flight' ? <Text style={st.hint}>{r.o.flight_numbers || ''} · {CABIN[r.o.cabin_class || 'economy']}</Text> : r.o.room_type ? <Text style={st.hint}>{r.o.room_type}</Text> : null}
        {best && <Text style={{ fontSize: 11, fontWeight: '800', color: '#15803D' }} testID={`cmp-${r.id}-best`}>★ best price</Text>}
      </View>
      <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>{kind === 'flight' ? `${r.cur} ${num(r.o.fare_per_person).toLocaleString()}/person${num(r.o.taxes) ? ` + ${num(r.o.taxes).toLocaleString()} taxes` : ''} · party ${r.cur} ${r.total.toLocaleString()}` : `${r.cur} ${num(r.o.rate_per_night).toLocaleString()}/night × ${r.nt} n × ${r.rm} room · ${r.cur} ${r.total.toLocaleString()}`}{!r.same ? ` · in ${r.cur} (trip is ${cur})` : ''}</Text>
      {kind === 'hotel' && cap > 0 && r.same ? <Text style={{ fontSize: 11.5, color: num(r.o.rate_per_night) > cap ? '#B91C1C' : '#15803D' }}>{num(r.o.rate_per_night) > cap ? `above the ${cur} ${cap.toLocaleString()} cap` : `within the ${cur} ${cap.toLocaleString()} cap`}</Text> : null}
      {r.flags.map((f: any, i: number) => <Text key={i} style={{ fontSize: 11.5, color: '#B45309' }}>⚠ {f.text}</Text>)}
      {r.o.note ? <Text style={st.hint}>{r.o.note}</Text> : null}
      <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap', marginTop: 4 }}>
        {canPick && r.same ? <TouchableOpacity onPress={toggle} style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: Colors.textPrimary, backgroundColor: picked ? Colors.textPrimary : '#fff' }} testID={`cmp-${r.id}-pick`}><Text style={{ fontSize: 12, color: picked ? '#fff' : Colors.textPrimary, fontWeight: '800' }}>{picked ? '✓ Picked for requester' : 'Pick for requester'}</Text></TouchableOpacity> : null}
        {r.source.kind !== 'current' && (kind === 'flight' ? onUseFlight : onUseHotel) ? <TouchableOpacity onPress={() => (kind === 'flight' ? onUseFlight!(r) : onUseHotel!(r))} style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: TRAVEL_BLUE }} testID={`cmp-${r.id}-use`}><Text style={{ fontSize: 12, color: TRAVEL_BLUE, fontWeight: '800' }}>Use this {kind}</Text></TouchableOpacity> : null}
      </View>
    </View>
  ); };
  return (
    <Sheet visible={visible} onClose={onClose} title={`Compare quotes · ${d.number}`} testID="quote-compare">
      <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 8 }}>
        <View style={{ backgroundColor: '#F8FAFC', borderRadius: 10, padding: 8, gap: 2 }} testID="cmp-summary">
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-best-flight">{cmp.bestF ? <>Best flight <Text style={{ fontWeight: '800' }}>{cmp.bestF.o.airline}</Text> {cur} {num(cmp.bestF.o.fare_per_person).toLocaleString()}/person from {cmp.bestF.source.label}</> : 'No flight quote within policy yet'}</Text>
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-best-hotel">{cmp.bestH ? <>Best hotel <Text style={{ fontWeight: '800' }}>{cmp.bestH.o.name}</Text> {cur} {num(cmp.bestH.o.rate_per_night).toLocaleString()}/night from {cmp.bestH.source.label}</> : 'No hotel quote within policy yet'}</Text>
        </View>
        {!cmp.flights.length && !cmp.hotels.length && <Text style={st.hint} testID="cmp-empty">Nothing to compare yet — forward or upload an agency reply, or enter options.</Text>}
        {(cmp.flights.length > 0 || cmp.hotels.length > 0) && <Scorecard sc={ctx?.agency_scorecard} />}
        {cmp.flights.length > 0 && <Text style={st.section}>Flights · cheapest first ({cmp.pax} pax)</Text>}
        {cmp.flights.map((r) => <Card key={r.id} r={r} best={cmp.bestF?.id === r.id} kind="flight" />)}
        {cmp.hotels.length > 0 && <Text style={st.section}>Hotels · cheapest first</Text>}
        {cmp.hotels.map((r) => <Card key={r.id} r={r} best={cmp.bestH?.id === r.id} kind="hotel" />)}
        <Text style={st.hint}>Best price = cheapest total for the party among agency quotes / current options in {cur} that break no policy rule. "Paid last time" rows are for reference.</Text>
      </ScrollView>
      {canPick && (cmp.flights.length > 0 || cmp.hotels.length > 0) && (
        <View style={{ borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 8, gap: 6 }} testID="cmp-pick-bar">
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-pick-flight">✈ {pf ? `${pf.o.airline} ${cur} ${num(pf.o.fare_per_person).toLocaleString()}/person · ${pf.source.label}` : d.flight?.required ? 'no flight picked' : 'no flight needed'}</Text>
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-pick-hotel">🏨 {ph ? `${ph.o.name} ${cur} ${num(ph.o.rate_per_night).toLocaleString()}/night · ${ph.source.label}` : d.hotel?.required ? 'no hotel picked' : 'no hotel needed'}</Text>
          <TextInput style={st.input} value={msg} onChangeText={setMsg} placeholder="Message to the requester (optional)" placeholderTextColor={Colors.textDisabled} testID="cmp-pick-message" />
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={pickBest} testID="cmp-pick-best"><Ionicons name="sparkles-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Pick best price</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={send} disabled={busy || (!pf && !ph)} testID="cmp-pick-send"><Ionicons name="send-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : 'Send as recommended'}</Text></TouchableOpacity>
          </View>
        </View>
      )}
    </Sheet>
  );
}
