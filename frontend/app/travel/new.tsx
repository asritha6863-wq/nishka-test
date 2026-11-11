/** pt.353 — New / edit travel request (mobile): travelers (passport block per person) · trip · flight · hotel · other · submit.
 *  pt.364 — multi-city legs (+ Add leg) and local / ground travel (`?mode=ground`: taxi, Dubai → Abu Dhabi, within a city — you pay, claim later). */
import React, { useEffect, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { DateInput } from '../../components/DateInput';
import { api } from '../../services/api';
import { st, notify, Field, Row, Chips, Toggle, PeoplePicker, Person, CABIN, TRAVEL_BLUE, CurText, CurName } from '../../components/travel/shared';
import { ProfileForm, EMPTY_PROFILE, cleanProfile, Profile } from '../../components/travel/ProfileForm';
import { ChainPreview } from '../../components/travel/ChainPreview';
import { LegsEditor, emptyLeg, Leg } from '../../components/travel/LegsEditor';
import { GroundFields } from '../../components/travel/GroundFields';

type Trav = Person & { profile: Profile; source?: string; missing?: string[]; open?: boolean; return_date?: string; hotel_note?: string; advance_amount?: string; per_diem_days?: string };

const In = (props: any) => <TextInput {...props} style={st.input} placeholderTextColor={Colors.textDisabled} />;
const BLANK = { reason_category: 'client_meeting', reason: '', cost_center: '', project: '', from_city: '', from_airport: '', to_city: '', to_airport: '', trip_type: 'return', depart_date: '', return_date: '', time_window: '',
  currency: 'AED', flight_required: true, cabin_class: 'economy', preferred_airline: '', baggage: '', hotel_required: false, hotel_city: '', check_in: '', check_out: '', hotel_area: '', room_type: '', sharing_ok: false, preferred_hotel: '', breakfast_needed: false, hotel_requests: '',
  transfer_needed: false, notes: '', budget_estimate: '', urgent: false, travel_mode: 'air', ground_mode: 'taxi', within_city: false, link_to: null as string | null, multi_city: [] as Leg[],
  purchase_supplier: '', purchase_value: '' };

export default function NewTravelRequest() {
  const router = useRouter();
  const { edit, mode } = useLocalSearchParams<{ edit?: string; mode?: string }>();
  const [me, setMe] = useState<any>(null);
  const [travelers, setTravelers] = useState<Trav[]>([]);
  const [pick, setPick] = useState(false);
  const [saving, setSaving] = useState(false);
  const [f, setF] = useState<any>({ ...BLANK, travel_mode: mode === 'ground' ? 'ground' : mode === 'hotel' ? 'hotel' : 'air', hotel_required: mode === 'hotel' });
  const set = (k: string) => (v: any) => setF((s: any) => ({ ...s, [k]: v }));
  const ground = f.travel_mode === 'ground';
  const hotelOnly = f.travel_mode === 'hotel';   // pt.509 — stay only: no flight, no passport block
  const noPass = ground || hotelOnly;

  const loadTraveler = async (p: Person): Promise<Trav> => {
    try { const r = await api.get(`/travel/profile/${p.employee_id}`); return { ...p, grade: r.data.grade, department: r.data.department, designation: r.data.designation, profile: { ...EMPTY_PROFILE, ...(r.data.profile || {}) }, source: r.data.source, missing: r.data.missing || [], open: false }; }
    catch { return { ...p, profile: { ...EMPTY_PROFILE }, missing: [], open: false }; }
  };

  useEffect(() => {
    (async () => {
      try {
        const m = (await api.get('/travel/me')).data; setMe(m);
        if (edit) {
          const d = (await api.get(`/travel/requests/${edit}`)).data;
          setF({ reason_category: d.reason_category, reason: d.reason, cost_center: d.cost_center || '', project: d.project || '', from_city: d.from_city, from_airport: d.from_airport || '', to_city: d.to_city, to_airport: d.to_airport || '', trip_type: d.trip_type, depart_date: d.depart_date || '', return_date: d.return_date || '', time_window: d.time_window || '',
            currency: d.currency, flight_required: !!d.flight?.required, cabin_class: d.flight?.cabin_class || 'economy', preferred_airline: d.flight?.preferred_airline || '', baggage: d.flight?.baggage || '', hotel_required: !!d.hotel?.required, hotel_city: d.hotel?.city || '', check_in: d.hotel?.check_in || '', check_out: d.hotel?.check_out || '', hotel_area: d.hotel?.area || '', room_type: d.hotel?.room_type || '', sharing_ok: !!d.hotel?.sharing_ok, preferred_hotel: d.hotel?.preferred_hotel || '', breakfast_needed: !!d.hotel?.breakfast_needed, hotel_requests: d.hotel?.requests || '',
            transfer_needed: !!d.other?.transfer_needed, notes: d.other?.notes || '', budget_estimate: d.budget_estimate != null ? String(d.budget_estimate) : '', urgent: !!d.urgent,
            purchase_supplier: d.purchase?.supplier || '', purchase_value: d.purchase?.value != null ? String(d.purchase.value) : '',
            travel_mode: d.travel_mode || 'air', ground_mode: d.ground_mode || 'taxi', within_city: !!d.within_city, link_to: d.linked_trip_id || null, multi_city: (d.multi_city || []).map((l: any) => ({ from_city: l.from_city || '', from_airport: l.from_airport || '', to_city: l.to_city || '', to_airport: l.to_airport || '', date: l.date || '' })) });
          const ts = await Promise.all(d.travelers.filter((t: any) => t.status !== 'removed').map((t: any) => loadTraveler({ employee_id: t.employee_id, name: t.name, department: t.department, designation: t.designation, grade: t.grade })));
          setTravelers(ts.map((t, i) => { const line = d.travelers.find((x: any) => x.employee_id === t.employee_id); return { ...t, return_date: line?.exceptions?.return_date || '', hotel_note: line?.exceptions?.hotel_note || '', advance_amount: line?.advance?.amount ? String(line.advance.amount) : '', per_diem_days: line?.per_diem?.days ? String(line.per_diem.days) : '' }; }));
        } else {
          setF((s: any) => ({ ...s, currency: m.default_currency || 'AED' }));
          setTravelers([await loadTraveler({ employee_id: m.employee_id, name: m.name, department: m.department, designation: m.designation, grade: m.grade })]);
        }
      } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load'); }
    })();
  }, [edit]);

  const upd = (i: number, patch: Partial<Trav>) => setTravelers((ts) => ts.map((t, j) => (j === i ? { ...t, ...patch } : t)));
  const addPerson = async (p: Person) => { setPick(false); if (travelers.some((t) => t.employee_id === p.employee_id)) return; setTravelers((ts) => [...ts, { ...p, profile: { ...EMPTY_PROFILE }, open: false }]); const full = await loadTraveler(p); setTravelers((ts) => ts.map((t) => (t.employee_id === p.employee_id ? { ...full } : t))); };
  const setTripType = (k: string) => setF((s: any) => ({ ...s, trip_type: k, multi_city: k === 'multi_city' && !s.multi_city?.length ? [emptyLeg(s.from_city, s.from_airport), emptyLeg()] : s.multi_city }));

  const submit = async (asDraft = false) => {
    if (!travelers.length) { notify('Error', 'Add at least one traveler'); return; }
    if (f.reason.trim().length < 5) { notify('Error', 'Describe the reason for travel'); return; }
    if (f.reason_category === 'purchase' && f.purchase_supplier.trim().length < 2) { notify('Error', 'Purchase trips need the supplier / vendor you are buying from'); return; }
    const multi = !ground && !hotelOnly && f.trip_type === 'multi_city';
    if (hotelOnly) {
      if (!f.hotel_city.trim()) { notify('Error', 'Hotel city is required'); return; }
      if (!f.check_in || !f.check_out) { notify('Error', 'Check-in and check-out dates are required'); return; }
      if (f.check_out <= f.check_in) { notify('Error', 'Check-out must be after check-in'); return; }
    } else if (multi) {
      const legs = f.multi_city || [];
      if (legs.length < 2) { notify('Error', 'A multi-city trip needs at least 2 legs — tap “Add leg”'); return; }
      const bad = legs.findIndex((l: Leg) => !l.from_city.trim() || !l.to_city.trim() || !l.date);
      if (bad >= 0) { notify('Error', `Leg ${bad + 1}: from, to and date are required`); return; }
    } else {
      if (!f.from_city.trim() || (!ground || !f.within_city) && !f.to_city.trim()) { notify('Error', ground && f.within_city ? 'City is required' : 'From and To city are required'); return; }
      if (!f.depart_date) { notify('Error', 'Date is required'); return; }
      if (!ground && f.trip_type === 'return' && !f.return_date) { notify('Error', 'Return date is required for a return trip'); return; }
    }
    if (ground && !(Number(f.budget_estimate) > 0)) { notify('Error', 'Enter the estimated fare'); return; }
    setSaving(true);
    try {
      const body = { ...f, budget_estimate: f.budget_estimate === '' ? null : Number(f.budget_estimate), purchase_value: f.purchase_value === '' ? null : Number(f.purchase_value), request_type: travelers.length > 1 ? 'group' : 'individual', submit: !asDraft,
        trip_type: ground ? (f.return_date ? 'return' : 'one_way') : hotelOnly ? 'return' : f.trip_type, to_city: hotelOnly ? f.hotel_city : ground && f.within_city ? f.from_city : f.to_city, flight_required: !noPass && f.flight_required, hotel_required: hotelOnly || (!ground && f.hotel_required),
        ...(hotelOnly ? { from_city: f.hotel_city, depart_date: f.check_in, return_date: f.check_out, multi_city: [], transfer_needed: false } : {}),
        travelers: travelers.map((t) => ({ employee_id: t.employee_id, ...(!noPass && (t.employee_id === me?.employee_id || me?.caps?.pii) ? cleanProfile(t.profile) : {}), return_date: t.return_date || null, hotel_note: t.hotel_note || '', advance_amount: Number(t.advance_amount || 0), per_diem_days: Number(t.per_diem_days || 0) })) };
      const r = edit ? await api.put(`/travel/requests/${edit}`, body) : await api.post('/travel/requests', body);
      notify(asDraft ? 'Draft saved' : 'Submitted', asDraft ? `${r.data.number} saved as a draft.` : `${r.data.number} sent for approval${r.data.warnings?.length ? `\n\n${r.data.warnings.join('\n')}` : ''}`);
      if (edit && router.canGoBack()) router.back(); else router.replace(`/travel/${r.data.trip_id}` as any);
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not submit'); } finally { setSaving(false); }
  };

  if (!me) return <SafeAreaView style={st.container}><ActivityIndicator color={TRAVEL_BLUE} style={{ marginTop: 40 }} /></SafeAreaView>;
  const allowed = me.allowed_cabin || 'economy';
  const reasons = me.reasons || [];
  const multi = !ground && !hotelOnly && f.trip_type === 'multi_city';
  return (
    <SafeAreaView style={st.container} testID="travel-new">
      <View style={st.header}><BackButton testID="travel-new-back" /><View style={{ flex: 1 }}><Text style={st.headerTitle}>{edit ? 'Edit' : 'New'} {ground ? 'local travel request' : hotelOnly ? 'hotel booking' : 'travel request'}</Text><Text style={st.headerSub}>{ground ? 'Taxi · intercity · within a city — manager and store head / HOD approve, you pay and claim the fare with receipts' : hotelOnly ? 'Stay only · same approvals as air travel · the travel desk asks the hotels, you pick, Accounts pay' : 'One request for everyone travelling together · approved, booked and billed as one trip'}</Text></View></View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 12 }} keyboardShouldPersistTaps="handled">
        {!edit && (
          <View style={{ flexDirection: 'row', gap: 8 }} testID="travel-mode-switch">
            {[['air', 'airplane-outline', 'Air travel'], ['ground', 'car-outline', 'Local travel'], ['hotel', 'bed-outline', 'Hotel only']].map(([k, icon, label]) => (
              <TouchableOpacity key={k} onPress={() => setF((s: any) => ({ ...s, travel_mode: k, hotel_required: k === 'hotel' ? true : s.hotel_required }))} style={[st.chip, { flex: 1, flexDirection: 'row', justifyContent: 'center', gap: 6, paddingVertical: 10 }, f.travel_mode === k && st.chipOn]} testID={`travel-mode-${k}`}>
                <Ionicons name={icon as any} size={16} color={f.travel_mode === k ? '#fff' : TRAVEL_BLUE} /><Text style={{ fontWeight: '800', fontSize: 13, color: f.travel_mode === k ? '#fff' : TRAVEL_BLUE }}>{label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
        <View style={st.card}>
          <View style={{ flexDirection: 'row', alignItems: 'center' }}><Text style={[st.section, { flex: 1 }]}>Travelers · {travelers.length} {travelers.length > 1 ? '(group)' : '(individual)'}</Text>
            <TouchableOpacity style={st.btnGhost} onPress={() => setPick(true)} testID="travel-add-traveler"><Ionicons name="person-add-outline" size={15} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Add colleague</Text></TouchableOpacity></View>
          {travelers.map((t, i) => {
            const isMe = t.employee_id === me.employee_id;
            const canEdit = isMe || me.caps?.pii;
            return (
              <View key={t.employee_id} style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 6 }} testID={`traveler-block-${t.employee_id}`}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                  <Ionicons name="person-circle-outline" size={26} color={TRAVEL_BLUE} />
                  <View style={{ flex: 1 }}><Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{t.name}{isMe ? ' (me)' : ''}</Text><Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>{[t.employee_id, t.department, t.designation, t.grade && `grade ${t.grade}`].filter(Boolean).join(' · ')}</Text></View>
                  {travelers.length > 1 && <TouchableOpacity onPress={() => setTravelers((ts) => ts.filter((_, j) => j !== i))} testID={`traveler-remove-${t.employee_id}`}><Ionicons name="close-circle" size={22} color={Colors.textSecondary} /></TouchableOpacity>}
                </View>
                {!noPass && t.missing && (t.missing.length ? <Text style={{ fontSize: 12, color: '#B45309', fontWeight: '700' }}>Passport details incomplete ({t.missing.map((m) => m.replace(/_/g, ' ')).join(', ')}){!canEdit ? ' — they will be asked to confirm' : ''}</Text>
                  : <Text style={{ fontSize: 12, color: '#16A34A', fontWeight: '700' }}>Passport details on file ✓{!isMe ? ' — they confirm after you submit' : ''}</Text>)}
                {!noPass && canEdit && <TouchableOpacity onPress={() => upd(i, { open: !t.open })} testID={`traveler-toggle-${t.employee_id}`}><Text style={{ color: TRAVEL_BLUE, fontWeight: '700', fontSize: 12.5 }}>{t.open ? 'Hide' : 'Check / edit'} passport details</Text></TouchableOpacity>}
                {!noPass && t.open && canEdit && <ProfileForm p={t.profile} onChange={(p) => upd(i, { profile: p })} compact testID={`tv-${t.employee_id}`} />}
                {!noPass && <Row>
                  <Field label="Advance" hint={<CurText text={`${f.currency}, if needed`} style={st.hint} />}><In value={t.advance_amount || ''} onChangeText={(v: string) => upd(i, { advance_amount: v })} keyboardType="decimal-pad" placeholder="0" testID={`traveler-advance-${t.employee_id}`} /></Field>
                  <Field label="Per diem days"><In value={t.per_diem_days || ''} onChangeText={(v: string) => upd(i, { per_diem_days: v })} keyboardType="decimal-pad" placeholder="0" testID={`traveler-perdiem-${t.employee_id}`} /></Field>
                </Row>}
                {!noPass && travelers.length > 1 && <Row>
                  <Field label="Different return (exception)"><DateInput style={st.input} value={t.return_date || ''} onChangeISO={(v) => upd(i, { return_date: v })} placeholderTextColor={Colors.textDisabled} testID={`traveler-return-${t.employee_id}`} /></Field>
                  <Field label="Hotel exception"><In value={t.hotel_note || ''} onChangeText={(v: string) => upd(i, { hotel_note: v })} placeholder="e.g. no hotel needed" /></Field>
                </Row>}
              </View>
            );
          })}
          <ChainPreview ids={travelers.map((t) => t.employee_id)} mode={hotelOnly ? 'air' : f.travel_mode} />
        </View>

        {ground && <GroundFields f={f} set={set} me={me} />}

        <View style={st.card}>
          <Text style={st.section}>{ground || hotelOnly ? 'Purpose' : 'Trip'}</Text>
          <Field label="Reason for travel" required><Chips options={reasons} value={f.reason_category} onChange={set('reason_category')} testID="reason" /></Field>
          {f.reason_category === 'purchase' && (
            <View style={[st.info, { gap: 8 }]} testID="purchase-fields">
              <Text style={st.infoTxt}>Purchase trip — Finance sees the supplier and the expected value on the request.</Text>
              <Row>
                <Field label="Supplier / vendor" required><In value={f.purchase_supplier} onChangeText={set('purchase_supplier')} placeholder="e.g. Rajesh Exports, Mumbai" testID="purchase-supplier" /></Field>
                <Field label="Expected purchase value" hint={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4 }}><Text style={st.hint}>in</Text><CurName cur={f.currency} size={11} color={Colors.textDisabled} /><Text style={st.hint}>· optional</Text></View>}><In value={f.purchase_value} onChangeText={(v: string) => set('purchase_value')(v.replace(/[^0-9.]/g, ''))} keyboardType="decimal-pad" placeholder="0" testID="purchase-value" /></Field>
              </Row>
            </View>
          )}
          <Field label="Short description" required><In value={f.reason} onChangeText={set('reason')} placeholder={ground ? 'Stock transfer to the Abu Dhabi store, client visit…' : 'Client meeting with …, purpose, agenda'} multiline testID="travel-reason" /></Field>
          <Row><Field label="Cost center"><In value={f.cost_center} onChangeText={set('cost_center')} placeholder="e.g. SCM-HO" testID="travel-cost-center" /></Field><Field label="Project / client"><In value={f.project} onChangeText={set('project')} testID="travel-project" /></Field></Row>
          {!ground && !hotelOnly && <>
            <Field label="Trip type"><Chips options={me.trip_types || []} value={f.trip_type} onChange={setTripType} testID="trip-type" /></Field>
            {multi ? <LegsEditor legs={f.multi_city || []} onChange={set('multi_city')} /> : <>
              <Row><Field label="From city" required><In value={f.from_city} onChangeText={set('from_city')} placeholder="Dubai" testID="travel-from-city" /></Field><Field label="Airport"><In value={f.from_airport} onChangeText={set('from_airport')} placeholder="DXB" autoCapitalize="characters" testID="travel-from-airport" /></Field></Row>
              <Row><Field label="To city" required><In value={f.to_city} onChangeText={set('to_city')} placeholder="Mumbai" testID="travel-to-city" /></Field><Field label="Airport"><In value={f.to_airport} onChangeText={set('to_airport')} placeholder="BOM" autoCapitalize="characters" testID="travel-to-airport" /></Field></Row>
              <Row>
                <Field label="Departure" required><DateInput style={st.input} value={f.depart_date} onChangeISO={set('depart_date')} placeholderTextColor={Colors.textDisabled} testID="travel-depart" /></Field>
                {f.trip_type !== 'one_way' && <Field label="Return" required={f.trip_type === 'return'}><DateInput style={st.input} value={f.return_date} onChangeISO={set('return_date')} placeholderTextColor={Colors.textDisabled} testID="travel-return" /></Field>}
              </Row>
            </>}
            <Field label="Preferred time window"><In value={f.time_window} onChangeText={set('time_window')} placeholder="morning / after 6 pm" testID="travel-time-window" /></Field>
          </>}
          {!ground && <Field label="Currency" hint={f.currency !== 'AED' ? <CurText text={me.fx_text?.[f.currency]} style={st.hint} /> : undefined}>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {(me.currencies || []).map((c: any) => (
                <TouchableOpacity key={c.code} onPress={() => set('currency')(c.code)} style={[st.chip, f.currency === c.code && st.chipOn]} testID={`currency-${c.code}`}>
                  <CurName cur={c.code} size={12.5} color={f.currency === c.code ? '#fff' : TRAVEL_BLUE} />
                </TouchableOpacity>
              ))}
            </View>
          </Field>}
        </View>

        {!ground && !hotelOnly && <View style={st.card}>
          <Text style={st.section}>Flight</Text>
          <Toggle label="Flight needed" value={f.flight_required} onChange={set('flight_required')} testID="travel-flight-required" />
          {f.flight_required && <>
            <Field label="Class" hint={`Your grade allows ${CABIN[allowed]}${f.cabin_class !== allowed && (f.cabin_class === 'business' || f.cabin_class === 'first') ? ' — a higher class goes to the Operations Head for confirmation' : ''}`}><Chips options={me.cabins || []} value={f.cabin_class} onChange={set('cabin_class')} testID="cabin" /></Field>
            <Row><Field label="Preferred airline"><In value={f.preferred_airline} onChangeText={set('preferred_airline')} testID="travel-airline" /></Field><Field label="Baggage needs"><In value={f.baggage} onChangeText={set('baggage')} placeholder="30 kg + samples" testID="travel-baggage" /></Field></Row>
          </>}
        </View>}

        {!ground && <View style={st.card}>
          <Text style={st.section}>Accommodation</Text>
          {!hotelOnly && <Toggle label="Hotel needed" value={f.hotel_required} onChange={(v) => setF((s: any) => ({ ...s, hotel_required: v, hotel_city: s.hotel_city || (s.trip_type === 'multi_city' ? s.multi_city?.[0]?.to_city : s.to_city) || '', check_in: s.check_in || (s.trip_type === 'multi_city' ? s.multi_city?.[0]?.date : s.depart_date) || '', check_out: s.check_out || (s.trip_type === 'multi_city' ? s.multi_city?.[s.multi_city.length - 1]?.date : s.return_date) || '' }))} testID="travel-hotel-required" />}
          {(f.hotel_required || hotelOnly) && <>
            <Row><Field label="City" required={hotelOnly}><In value={f.hotel_city} onChangeText={set('hotel_city')} testID="travel-hotel-city" /></Field><Field label="Near (office / client site)"><In value={f.hotel_area} onChangeText={set('hotel_area')} testID="travel-hotel-area" /></Field></Row>
            <Row>
              <Field label="Check-in" required={hotelOnly}><DateInput style={st.input} value={f.check_in} onChangeISO={set('check_in')} placeholderTextColor={Colors.textDisabled} testID="travel-check-in" /></Field>
              <Field label="Check-out" required={hotelOnly}><DateInput style={st.input} value={f.check_out} onChangeISO={set('check_out')} placeholderTextColor={Colors.textDisabled} testID="travel-check-out" /></Field>
            </Row>
            <Row><Field label="Room type"><In value={f.room_type} onChangeText={set('room_type')} placeholder="single / twin" testID="travel-room-type" /></Field><Field label="Preferred hotel"><In value={f.preferred_hotel} onChangeText={set('preferred_hotel')} placeholder="company-preferred or open" /></Field></Row>
            <Toggle label="Sharing allowed" value={f.sharing_ok} onChange={set('sharing_ok')} testID="travel-sharing" />
            <Toggle label="Breakfast needed" value={f.breakfast_needed} onChange={set('breakfast_needed')} testID="travel-breakfast" />
            <Field label="Requests for the hotel" hint="Sent to the hotels with the enquiry"><In value={f.hotel_requests} onChangeText={set('hotel_requests')} placeholder="early check-in, late check-out, quiet room…" testID="travel-hotel-requests" /></Field>
          </>}
        </View>}

        <View style={st.card}>
          <Text style={st.section}>Other</Text>
          {!noPass && <Toggle label="Airport transfer / local transport needed" value={f.transfer_needed} onChange={set('transfer_needed')} testID="travel-transfer" />}
          <Toggle label="Urgent travel (fast-track — shows first in every queue)" value={f.urgent} onChange={set('urgent')} testID="travel-urgent" />
          {!ground && <Field label="Estimated budget (optional)" hint={<CurText text={`in ${f.currency}`} style={st.hint} />}><In value={f.budget_estimate} onChangeText={set('budget_estimate')} keyboardType="decimal-pad" placeholder="0" testID="travel-budget" /></Field>}
          <Field label={ground ? 'Notes for the approvers / Accounts' : 'Notes for the travel desk'}><In value={f.notes} onChangeText={set('notes')} multiline placeholder={ground ? 'e.g. carrying stock, two drop-offs' : 'invitation letter / agenda can be attached after submitting'} testID="travel-notes" /></Field>
        </View>

        <TouchableOpacity style={st.btn} onPress={() => submit(false)} disabled={saving} testID="travel-submit"><Ionicons name="paper-plane-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{saving ? 'Submitting…' : edit ? 'Resubmit for approval' : 'Submit for approval'}</Text></TouchableOpacity>
        <TouchableOpacity style={st.btnGhost} onPress={() => submit(true)} disabled={saving} testID="travel-save-draft"><Text style={st.btnGhostTxt}>Save as draft</Text></TouchableOpacity>
      </ScrollView>
      <PeoplePicker visible={pick} onClose={() => setPick(false)} onPick={addPerson} exclude={travelers.map((t) => t.employee_id)} />
    </SafeAreaView>
  );
}
