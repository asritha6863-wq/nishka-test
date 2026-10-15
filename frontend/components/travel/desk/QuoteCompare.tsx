/** pt.374 — Quote Compare on the phone: agency replies · current options · paid last time, cheapest first, best price marked, one-tap Use */
import React, { useMemo } from 'react';
import { View, Text, TouchableOpacity, ScrollView, Modal } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { st, CABIN, TRAVEL_BLUE } from '../shared';
import { optionFlags } from './DeskAssist';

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

export function buildCompare(d: any, ctx: any, current: any) {
  const pol = ctx?.policy, fm = ctx?.fare_memory;
  const pax = Math.max(1, (d.travelers || []).filter((t: any) => t.status !== 'removed').length);
  const nights = d.hotel?.nights || 1, rooms = d.hotel?.sharing_ok ? 1 : pax;
  const sources: any[] = [];
  for (const e of ctx?.quote_inbox?.entries || []) sources.push({ key: `inbox-${e.inbox_id}`, kind: 'inbox', label: short(e.sender), currency: e.currency || d.currency, flight: e.flight || [], hotel: e.hotel || [], entry: e });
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

export function QuoteCompareSheet({ d, ctx, current, visible, onClose, onUseFlight, onUseHotel }: { d: any; ctx: any; current: any; visible: boolean; onClose: () => void; onUseFlight?: (r: any) => void; onUseHotel?: (r: any) => void }) {
  const cmp = useMemo(() => buildCompare(d, ctx, current), [d, ctx, current]);
  const cur = d.currency;
  const cap = ctx?.policy?.hotel_cap_per_night || 0;
  const Card = ({ r, best, kind }: { r: any; best: boolean; kind: 'flight' | 'hotel' }) => (
    <View style={{ borderWidth: 1, borderColor: best ? '#15803D' : Colors.border, backgroundColor: best ? '#ECFDF5' : '#fff', borderRadius: 10, padding: 8, gap: 2 }} testID={`cmp-${r.id}`}>
      <Src kind={r.source.kind} label={r.source.label} />
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
        <Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>{kind === 'flight' ? r.o.airline : r.o.name}</Text>
        {kind === 'flight' ? <Text style={st.hint}>{r.o.flight_numbers || ''} · {CABIN[r.o.cabin_class || 'economy']}</Text> : r.o.room_type ? <Text style={st.hint}>{r.o.room_type}</Text> : null}
        {best && <Text style={{ fontSize: 11, fontWeight: '800', color: '#15803D' }} testID={`cmp-${r.id}-best`}>★ best price</Text>}
      </View>
      <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>{kind === 'flight' ? `${r.cur} ${num(r.o.fare_per_person).toLocaleString()}/person${num(r.o.taxes) ? ` + ${num(r.o.taxes).toLocaleString()} taxes` : ''} · party ${r.cur} ${r.total.toLocaleString()}` : `${r.cur} ${num(r.o.rate_per_night).toLocaleString()}/night × ${r.nt} n × ${r.rm} room · ${r.cur} ${r.total.toLocaleString()}`}{!r.same ? ` · in ${r.cur} (trip is ${cur})` : ''}</Text>
      {kind === 'hotel' && cap > 0 && r.same ? <Text style={{ fontSize: 11.5, color: num(r.o.rate_per_night) > cap ? '#B91C1C' : '#15803D' }}>{num(r.o.rate_per_night) > cap ? `above the ${cur} ${cap.toLocaleString()} cap` : `within the ${cur} ${cap.toLocaleString()} cap`}</Text> : null}
      {r.flags.map((f: any, i: number) => <Text key={i} style={{ fontSize: 11.5, color: '#B45309' }}>⚠ {f.text}</Text>)}
      {r.o.note ? <Text style={st.hint}>{r.o.note}</Text> : null}
      {r.source.kind !== 'current' && (kind === 'flight' ? onUseFlight : onUseHotel) ? <TouchableOpacity onPress={() => (kind === 'flight' ? onUseFlight!(r) : onUseHotel!(r))} style={{ alignSelf: 'flex-start', marginTop: 4, paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: TRAVEL_BLUE }} testID={`cmp-${r.id}-use`}><Text style={{ fontSize: 12, color: TRAVEL_BLUE, fontWeight: '800' }}>Use this {kind}</Text></TouchableOpacity> : null}
    </View>
  );
  return (
    <Sheet visible={visible} onClose={onClose} title={`Compare quotes · ${d.number}`} testID="quote-compare">
      <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 8 }}>
        <View style={{ backgroundColor: '#F8FAFC', borderRadius: 10, padding: 8, gap: 2 }} testID="cmp-summary">
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-best-flight">{cmp.bestF ? <>Best flight <Text style={{ fontWeight: '800' }}>{cmp.bestF.o.airline}</Text> {cur} {num(cmp.bestF.o.fare_per_person).toLocaleString()}/person from {cmp.bestF.source.label}</> : 'No flight quote within policy yet'}</Text>
          <Text style={{ fontSize: 12.5, color: Colors.textPrimary }} testID="cmp-best-hotel">{cmp.bestH ? <>Best hotel <Text style={{ fontWeight: '800' }}>{cmp.bestH.o.name}</Text> {cur} {num(cmp.bestH.o.rate_per_night).toLocaleString()}/night from {cmp.bestH.source.label}</> : 'No hotel quote within policy yet'}</Text>
        </View>
        {!cmp.flights.length && !cmp.hotels.length && <Text style={st.hint} testID="cmp-empty">Nothing to compare yet — forward or upload an agency reply, or enter options.</Text>}
        {cmp.flights.length > 0 && <Text style={st.section}>Flights · cheapest first ({cmp.pax} pax)</Text>}
        {cmp.flights.map((r) => <Card key={r.id} r={r} best={cmp.bestF?.id === r.id} kind="flight" />)}
        {cmp.hotels.length > 0 && <Text style={st.section}>Hotels · cheapest first</Text>}
        {cmp.hotels.map((r) => <Card key={r.id} r={r} best={cmp.bestH?.id === r.id} kind="hotel" />)}
        <Text style={st.hint}>Best price = cheapest total for the party among agency quotes / current options in {cur} that break no policy rule. "Paid last time" rows are for reference.</Text>
      </ScrollView>
    </Sheet>
  );
}
