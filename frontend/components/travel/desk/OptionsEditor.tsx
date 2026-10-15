/** pt.354 — travel desk on the phone: enter / resend flight & hotel options (same fields as the portal) */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { DateInput } from '../../DateInput';
import { st, notify, Field, Row, Chips, Toggle, Amt, CABIN, TRAVEL_BLUE } from '../shared';
import { useDeskContext, QuoteReader, PolicyStrip, FareMemory, QuoteInbox, optionFlags, Flags } from './DeskAssist';
import { QuoteCompareSheet } from './QuoteCompare';

const CABINS = Object.entries(CABIN).map(([key, label]) => ({ key, label }));
const newFlight = () => ({ airline: '', flight_numbers: '', itinerary: '', depart_at: '', arrive_at: '', return_depart_at: '', return_arrive_at: '', cabin_class: 'economy', fare_per_person: '', taxes: '', baggage: '', rules: '', valid_until: '', note: '', recommended: false });
const newHotel = () => ({ name: '', address: '', distance: '', room_type: '', rate_per_night: '', nights: '', rooms: '', taxes: '', valid_until: '', note: '', recommended: false });
const num = (v: any) => (v === '' || v == null ? 0 : Number(v) || 0);

const Num = ({ v, set, testID, ph }: { v: any; set: (x: string) => void; testID: string; ph?: string }) => (
  <TextInput style={st.input} value={String(v ?? '')} onChangeText={(x) => set(x.replace(/[^\d.]/g, ''))} keyboardType="decimal-pad" placeholder={ph} placeholderTextColor={Colors.textDisabled} testID={testID} />
);
const Txt = ({ v, set, testID, ph, multi }: { v: any; set: (x: string) => void; testID: string; ph?: string; multi?: boolean }) => (
  <TextInput style={[st.input, multi && { minHeight: 56, textAlignVertical: 'top' }]} value={String(v ?? '')} onChangeText={set} placeholder={ph} placeholderTextColor={Colors.textDisabled} multiline={!!multi} testID={testID} />
);

function FlightCard({ o, i, n, cur, travelers, pol, fm, onChange, onRemove }: { o: any; i: number; n: number; cur: string; travelers: number; pol?: any; fm?: any; onChange: (o: any) => void; onRemove: () => void }) {
  const set = (k: string) => (v: any) => onChange({ ...o, [k]: v });
  const useAirline = (c: any) => onChange({ ...o, airline: c.airline, flight_numbers: c.flight_numbers || o.flight_numbers, baggage: c.baggage || o.baggage, note: o.note || `as booked on ${c.number} at ${cur} ${c.fare_per_person}/person` });
  const total = num(o.fare_per_person) * travelers + num(o.taxes);
  return (
    <View style={[st.card, { borderColor: o.recommended ? '#B45309' : Colors.border }]} testID={`fe-${i}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>Flight option {i + 1}</Text>{n > 1 && <TouchableOpacity onPress={onRemove} testID={`fe-${i}-remove`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>}</View>
      <Field label="Airline" required><Txt v={o.airline} set={set('airline')} testID={`fe-${i}-airline`} ph="Emirates" /></Field>
      <Row style={{ gap: 8 }}><Field label="Flight numbers"><Txt v={o.flight_numbers} set={set('flight_numbers')} testID={`fe-${i}-numbers`} ph="EK 500 / EK 501" /></Field><Field label="Baggage"><Txt v={o.baggage} set={set('baggage')} testID={`fe-${i}-baggage`} ph="30 kg" /></Field></Row>
      <Row style={{ gap: 8 }}><Field label="Departs"><Txt v={o.depart_at} set={set('depart_at')} testID={`fe-${i}-dep`} ph="20/11 08:15" /></Field><Field label="Arrives"><Txt v={o.arrive_at} set={set('arrive_at')} testID={`fe-${i}-arr`} ph="20/11 12:50" /></Field></Row>
      <Row style={{ gap: 8 }}><Field label="Return departs"><Txt v={o.return_depart_at} set={set('return_depart_at')} testID={`fe-${i}-rdep`} /></Field><Field label="Return arrives"><Txt v={o.return_arrive_at} set={set('return_arrive_at')} testID={`fe-${i}-rarr`} /></Field></Row>
      <Field label="Cabin"><Chips options={CABINS} value={o.cabin_class} onChange={set('cabin_class')} testID={`fe-${i}-cabin`} /></Field>
      <Row style={{ gap: 8 }}><Field label="Fare / person" required><Num v={o.fare_per_person} set={set('fare_per_person')} testID={`fe-${i}-fare`} /></Field><Field label="Taxes (all)"><Num v={o.taxes} set={set('taxes')} testID={`fe-${i}-taxes`} /></Field></Row>
      <Row style={{ gap: 8, alignItems: 'flex-end' }}><Field label="Quote valid until"><DateInput value={o.valid_until} onChangeISO={set('valid_until')} style={st.input} testID={`fe-${i}-valid`} /></Field><View style={{ flex: 1, alignItems: 'flex-end', paddingBottom: 10 }}><Text style={st.hint}>total · {travelers} pax</Text><Amt v={total} cur={cur} size={15} testID={`fe-${i}-total`} /></View></Row>
      <Field label="Fare rules"><Txt v={o.rules} set={set('rules')} testID={`fe-${i}-rules`} ph="Non-refundable · date change fee…" /></Field>
      <Field label="Note to requester"><Txt v={o.note} set={set('note')} testID={`fe-${i}-note`} ph="e.g. as booked on TR-…, agency Al Rais" /></Field>
      <Field label="Itinerary per leg (multi-city)"><Txt v={o.itinerary} set={set('itinerary')} testID={`fe-${i}-itinerary`} ph={"DXB → BOM EK500 20/11 08:15\nBOM → HYD 6E201 23/11 …"} multi /></Field>
      <Toggle label="Recommended by the desk" value={!!o.recommended} onChange={set('recommended')} testID={`fe-${i}-recommended`} />
      <Flags flags={optionFlags('flight', o, pol, travelers, fm)} testID={`fe-${i}-flags`} onUse={useAirline} />
    </View>
  );
}

function HotelCard({ o, i, n, cur, nights, pol, onChange, onRemove }: { o: any; i: number; n: number; cur: string; nights: number; pol?: any; onChange: (o: any) => void; onRemove: () => void }) {
  const set = (k: string) => (v: any) => onChange({ ...o, [k]: v });
  const total = num(o.rate_per_night) * (num(o.nights) || nights || 1) * (num(o.rooms) || 1) + num(o.taxes);
  return (
    <View style={[st.card, { borderColor: o.recommended ? '#B45309' : Colors.border }]} testID={`he-${i}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center' }}><Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>Hotel option {i + 1}</Text>{n > 1 && <TouchableOpacity onPress={onRemove} testID={`he-${i}-remove`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>}</View>
      <Field label="Hotel" required><Txt v={o.name} set={set('name')} testID={`he-${i}-name`} /></Field>
      <Row style={{ gap: 8 }}><Field label="Address / area"><Txt v={o.address} set={set('address')} testID={`he-${i}-address`} /></Field><Field label="Distance"><Txt v={o.distance} set={set('distance')} testID={`he-${i}-distance`} ph="2 km from office" /></Field></Row>
      <Row style={{ gap: 8 }}><Field label="Room type"><Txt v={o.room_type} set={set('room_type')} testID={`he-${i}-room`} ph="Standard · B&B" /></Field><Field label="Rate / night" required><Num v={o.rate_per_night} set={set('rate_per_night')} testID={`he-${i}-rate`} /></Field></Row>
      <Row style={{ gap: 8 }}><Field label="Nights" hint={`trip: ${nights || '—'}`}><Num v={o.nights} set={set('nights')} testID={`he-${i}-nights`} ph={String(nights || '')} /></Field><Field label="Rooms"><Num v={o.rooms} set={set('rooms')} testID={`he-${i}-rooms`} ph="1" /></Field><Field label="Taxes"><Num v={o.taxes} set={set('taxes')} testID={`he-${i}-taxes`} /></Field></Row>
      <Row style={{ gap: 8, alignItems: 'flex-end' }}><Field label="Quote valid until"><DateInput value={o.valid_until} onChangeISO={set('valid_until')} style={st.input} testID={`he-${i}-valid`} /></Field><View style={{ flex: 1, alignItems: 'flex-end', paddingBottom: 10 }}><Text style={st.hint}>total</Text><Amt v={total} cur={cur} size={15} testID={`he-${i}-total`} /></View></Row>
      <Field label="Note"><Txt v={o.note} set={set('note')} testID={`he-${i}-note`} /></Field>
      <Toggle label="Recommended by the desk" value={!!o.recommended} onChange={set('recommended')} testID={`he-${i}-recommended`} />
      <Flags flags={optionFlags('hotel', o, pol, 1)} testID={`he-${i}-flags`} />
    </View>
  );
}

const fromExisting = (list: any[], blank: () => any) => (list?.length ? list.map((o) => ({ ...blank(), ...o, fare_per_person: o.fare_per_person ?? '', taxes: o.taxes ?? '', rate_per_night: o.rate_per_night ?? '', nights: o.nights ?? '', rooms: o.rooms ?? '' })) : [blank()]);

export function OptionsEditor({ d, visible, onClose, onDone }: { d: any; visible: boolean; onClose: () => void; onDone: () => void }) {
  const [mode, setMode] = useState<string>(d.option_mode || 'three');
  const max = mode === 'single' ? 1 : 3;
  const [fl, setFl] = useState<any[]>(() => (d.flight?.required ? fromExisting(d.options?.flight, newFlight) : []));
  const [ho, setHo] = useState<any[]>(() => (d.hotel?.required ? fromExisting(d.options?.hotel, newHotel) : []));
  const [msg, setMsg] = useState(d.options?.message || '');
  const [busy, setBusy] = useState(false);
  const travelers = (d.travelers || []).filter((t: any) => t.status !== 'removed').length || 1;
  const upd = (set: any) => (i: number) => (o: any) => set((xs: any[]) => xs.map((x, j) => (j === i ? o : x)));
  const del = (set: any) => (i: number) => () => set((xs: any[]) => xs.filter((_, j) => j !== i));
  const { ctx, reload: reloadCtx } = useDeskContext(d.trip_id, visible);
  const pol = ctx?.policy;
  const [cmp, setCmp] = useState(false);
  const canCompare = (ctx?.quote_inbox?.total || 0) > 0 || (ctx?.fare_memory?.typical?.flights || 0) > 0 || (ctx?.fare_memory?.typical?.hotels || 0) > 0;
  const useCmpFlight = (r: any) => { const o = r.source.kind === 'memory' ? { airline: r.o.airline, flight_numbers: r.o.flight_numbers, cabin_class: r.o.cabin_class, fare_per_person: r.same ? r.o.fare_per_person : '', baggage: r.o.baggage, rules: r.o.rules, note: `as booked on ${r.o.number}` } : { ...r.o, fare_per_person: r.same ? r.o.fare_per_person : '', taxes: r.same ? r.o.taxes : '', total: r.same ? r.o.total : '' }; setFl((rows) => merge(rows, [o], newFlight)); setCmp(false); };
  const useCmpHotel = (r: any) => { const o = r.source.kind === 'memory' ? { name: r.o.name, address: r.o.address, distance: r.o.distance, room_type: r.o.room_type, rate_per_night: r.same ? r.o.rate_per_night : '', nights: d.hotel?.nights || r.o.nights, note: `as booked on ${r.o.number}` } : { ...r.o, rate_per_night: r.same ? r.o.rate_per_night : '', taxes: r.same ? r.o.taxes : '', total: r.same ? r.o.total : '' }; setHo((rows) => merge(rows, [o], newHotel)); setCmp(false); };
  const filled = (r: any) => Object.entries(r).some(([k, v]) => !['cabin_class', 'recommended'].includes(k) && v !== '' && v != null && v !== false);
  const merge = (rows: any[], incoming: any[], blank: () => any) => {
    const out = rows.filter(filled);
    for (const o of incoming) { if (out.length >= max) break; out.push({ ...blank(), ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v == null ? '' : v])) }); }
    return out.length ? out : [blank()];
  };
  const onParsed = (r: any) => { if (r.flight?.length) setFl((rows) => merge(rows, r.flight, newFlight)); if (r.hotel?.length) setHo((rows) => merge(rows, r.hotel, newHotel)); };
  const reuseFlight = (f: any) => setFl((rows) => merge(rows, [{ airline: f.airline, flight_numbers: f.flight_numbers, cabin_class: f.cabin_class, fare_per_person: f.currency === d.currency ? f.fare_per_person : '', baggage: f.baggage, rules: f.rules, note: `as booked on ${f.number}` }], newFlight));
  const reuseHotel = (h: any) => setHo((rows) => merge(rows, [{ name: h.name, address: h.address, distance: h.distance, room_type: h.room_type, rate_per_night: h.currency === d.currency ? h.rate_per_night : '', nights: d.hotel?.nights || h.nights, note: `as booked on ${h.number}` }], newHotel));
  const send = async () => {
    const flight = fl.filter((o) => o.airline.trim()).map((o) => ({ ...o, fare_per_person: num(o.fare_per_person), taxes: num(o.taxes), valid_until: o.valid_until || null }));
    const hotel = ho.filter((o) => o.name.trim()).map((o) => ({ ...o, rate_per_night: num(o.rate_per_night), taxes: num(o.taxes), nights: num(o.nights) || null, rooms: num(o.rooms) || null, valid_until: o.valid_until || null }));
    if (d.flight?.required && !flight.length) { notify('Missing', 'Add at least one flight option (airline + fare)'); return; }
    if (d.hotel?.required && !hotel.length) { notify('Missing', 'Add at least one hotel option (name + rate)'); return; }
    setBusy(true);
    try { await api.put(`/travel/requests/${d.trip_id}/options`, { mode, flight: flight.slice(0, max), hotel: hotel.slice(0, max), message: msg }); notify('Sent', 'Options sent to the requester'); onDone(); onClose(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not send the options'); } finally { setBusy(false); }
  };
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={[st.sheet, { maxHeight: '94%' }]} testID="options-editor">
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}><Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{d.options?.sent_at ? 'Resend options' : 'Enter options'} · {d.number}</Text><TouchableOpacity onPress={onClose} testID="options-editor-close"><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity></View>
          <Chips options={[{ key: 'three', label: '3-option · requester compares' }, { key: 'single', label: 'Single quote · requester confirms' }]} value={mode} onChange={(k) => { setMode(k); if (k === 'single') { setFl((rows) => rows.slice(0, 1)); setHo((rows) => rows.slice(0, 1)); } }} testID="opt-mode" />
          <Text style={st.hint}>{mode === 'single' ? 'Single quote mode — one option per part.' : `Up to ${max} options per part.`} Amounts in the trip currency.</Text>
          <ScrollView style={{ marginTop: 8 }} contentContainerStyle={{ gap: 10, paddingBottom: 8 }} keyboardShouldPersistTaps="handled">
            {canCompare && <TouchableOpacity style={st.btnGhost} onPress={() => setCmp(true)} testID="compare-open"><Ionicons name="scale-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Compare quotes side by side</Text></TouchableOpacity>}
            {cmp && <QuoteCompareSheet d={d} ctx={ctx} current={{ flight: fl, hotel: ho }} visible={cmp} onClose={() => setCmp(false)} onUseFlight={useCmpFlight} onUseHotel={useCmpHotel} canPick onSent={() => { onDone(); onClose(); }} />}
            <QuoteInbox d={d} inbox={ctx?.quote_inbox} onUse={onParsed} onChanged={reloadCtx} />
            <QuoteReader d={d} onParsed={onParsed} />
            <PolicyStrip pol={pol} travelers={travelers} />
            <FareMemory fm={ctx?.fare_memory} cur={d.currency} onReuseFlight={d.flight?.required ? reuseFlight : undefined} onReuseHotel={d.hotel?.required ? reuseHotel : undefined} />
            {d.flight?.required && <>
              <Text style={st.section}>Flight</Text>
              {fl.map((o, i) => <FlightCard key={i} o={o} i={i} n={fl.length} cur={d.currency} travelers={travelers} pol={pol} fm={ctx?.fare_memory} onChange={upd(setFl)(i)} onRemove={del(setFl)(i)} />)}
              {fl.length < max && <TouchableOpacity style={st.btnGhost} onPress={() => setFl((x) => [...x, newFlight()])} testID="fe-add"><Ionicons name="add" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add flight option</Text></TouchableOpacity>}
            </>}
            {d.hotel?.required && <>
              <Text style={st.section}>Hotel</Text>
              {ho.map((o, i) => <HotelCard key={i} o={o} i={i} n={ho.length} cur={d.currency} nights={d.hotel?.nights || 0} pol={pol} onChange={upd(setHo)(i)} onRemove={del(setHo)(i)} />)}
              {ho.length < max && <TouchableOpacity style={st.btnGhost} onPress={() => setHo((x) => [...x, newHotel()])} testID="he-add"><Ionicons name="add" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add hotel option</Text></TouchableOpacity>}
            </>}
            <Field label="Message to the requester"><Txt v={msg} set={setMsg} testID="options-editor-message" multi ph="Option 1 is the recommended one — fares valid 3 days." /></Field>
          </ScrollView>
          <TouchableOpacity style={[st.btn, { marginTop: 8 }]} onPress={send} disabled={busy} testID="options-editor-send"><Ionicons name="paper-plane-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : 'Send options to the requester'}</Text></TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}
