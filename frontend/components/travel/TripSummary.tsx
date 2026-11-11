/** pt.353 — trip header card: status · route · dates · reason · flight / hotel / other needs · people */
import React from 'react';
import { View, Text } from 'react-native';
import Colors from '../../constants/Colors';
import { st, KV, Amt, CurName, CurText, Pill, StatusPill, ddmmyyyy, hoursText, routeText, CABIN, PART_LABEL, PART_COLOR, GROUND_MODE } from './shared';

const TRIP: Record<string, string> = { one_way: 'One-way', return: 'Return', multi_city: 'Multi-city' };

const Part = ({ status, label }: { status?: string; label: string }) => <Pill text={`${label} · ${PART_LABEL[status || 'pending'] || status}`} color={PART_COLOR[status || 'pending'] || '#D97706'} />;

export function TripSummary({ d }: { d: any }) {
  const active = (d.travelers || []).filter((t: any) => t.status !== 'removed');
  const ground = d.travel_mode === 'ground';
  return (
    <>
      <View style={st.card} testID="trip-summary">
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <StatusPill status={d.status} testID="trip-status" />
          {ground && <Pill text={`🚕 ${GROUND_MODE[d.ground_mode] || 'Local travel'}`} color="#0F766E" testID="trip-ground" />}
          {d.travel_mode === 'hotel' && <Pill text="🏨 Hotel booking" color="#C04365" testID="trip-hotel-mode" />}
          {d.sla?.limit_hours != null && <Pill text={`${d.sla.breached ? '⏳ ' : ''}${hoursText(d.sla.hours)} at this step`} color={d.sla.breached ? '#DC2626' : '#6B7280'} testID="trip-sla" />}
          {d.urgent && <Pill text="⚡ urgent" color="#DC2626" testID="trip-urgent" />}
          {d.request_type === 'group' && <Pill text={`${active.length} travelers`} testID="trip-group" />}
        </View>
        <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary }} testID="trip-route">{routeText(d)}</Text>
        <Text style={{ fontSize: 12.5, color: Colors.textSecondary }}>{ground ? (d.within_city ? 'Within the city' : 'Local travel') : d.travel_mode === 'hotel' ? `Stay · ${d.hotel?.nights || 0} night(s)` : TRIP[d.trip_type] || d.trip_type} · {ddmmyyyy(d.depart_date)}{d.return_date && d.return_date !== d.depart_date ? ` – ${ddmmyyyy(d.return_date)}` : ''}{d.time_window ? ` · ${d.time_window}` : ''} · requested by {d.requested_by?.name}</Text>
        <Text style={{ fontSize: 12, color: Colors.textSecondary }}>Next: <Text style={{ fontWeight: '800', color: Colors.textPrimary }}>{d.next_by}</Text></Text>
        {ground && d.status === 'approved' && <View style={st.info} testID="trip-ground-approved"><Text style={st.infoTxt}>Approved. Arrange the {(GROUND_MODE[d.ground_mode] || 'taxi').toLowerCase()} yourself; after the trip claim the fare below with the receipts — Accounts settles it.</Text></View>}
        {d.warnings?.length > 0 && (
          <View style={st.warn} testID="trip-warnings">{d.warnings.map((w: string, i: number) => <CurText key={i} text={w} style={st.warnTxt} />)}</View>
        )}
        {d.possible_group?.length > 0 && <View style={st.info} testID="trip-possible-group"><Text style={st.infoTxt}>Possible group — same destination and dates as {d.possible_group.map((g: any) => g.number).join(', ')}</Text></View>}
        {d.linked_trip_number && <View style={st.info}><Text style={st.infoTxt}>Linked to trip {d.linked_trip_number} (joined later).</Text></View>}
        {d.cancelled && <View style={st.warn} testID="trip-cancelled"><CurText text={`Cancelled by ${d.cancelled.by?.name} on ${ddmmyyyy(d.cancelled.at)} — ${d.cancelled.reason}${d.cancelled.penalty ? ` · penalty ${d.currency} ${d.cancelled.penalty}` : ''}${d.cancelled.refund ? ` · refund ${d.currency} ${d.cancelled.refund}` : ''}`} style={st.warnTxt} /></View>}
      </View>

      <View style={st.card} testID="trip-details">
        <Text style={st.section}>Trip</Text>
        <KV k="Reason" v={`${d.reason_label} — ${d.reason}`} />
        {!!d.purchase && <KV k="Purchase" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' }} testID="trip-purchase"><Text style={st.v}>{d.purchase.supplier}</Text>{d.purchase.value > 0 && <><Text style={st.v}>· expected</Text><Amt v={d.purchase.value} cur={d.purchase.currency || d.currency} size={13} /></>}</View>} />}
        <KV k="Cost center · project" v={[d.cost_center, d.project].filter(Boolean).join(' · ')} />
        {d.multi_city?.length > 0 && <KV k="Legs" v={<View style={{ gap: 2 }} testID="trip-legs">{d.multi_city.map((m: any, i: number) => <Text key={i} style={st.v}>{i + 1}. {m.from_city}{m.from_airport ? ` (${m.from_airport})` : ''} → {m.to_city}{m.to_airport ? ` (${m.to_airport})` : ''} · {ddmmyyyy(m.date)}</Text>)}</View>} />}
        <KV k="Currency" v={<View style={{ gap: 2 }}><CurName cur={d.currency} testID="trip-currency" />{d.currency !== 'AED' && <CurText text={d.fx_text} style={st.hint} />}</View>} />
        {d.budget_estimate != null && <KV k={ground ? 'Estimated fare' : 'Estimated budget'} v={<Amt v={d.budget_estimate} cur={d.currency} size={13} testID="trip-budget" />} />}
        {ground ? <KV k="How" v={`${GROUND_MODE[d.ground_mode] || d.ground_mode} · you pay and claim the fare with receipts`} /> : <>
        {d.travel_mode !== 'hotel' && <KV k="Flight" v={<View style={{ gap: 3 }}><Part status={d.flight?.status} label="Flight" />{d.flight?.required && <Text style={st.v}>{CABIN[d.flight.cabin_class] || d.flight.cabin_class}{d.allowed_cabin && d.flight.cabin_class !== d.allowed_cabin ? ` (grade allows ${CABIN[d.allowed_cabin]})` : ''}{d.flight.preferred_airline ? ` · ${d.flight.preferred_airline}` : ''}{d.flight.baggage ? ` · ${d.flight.baggage}` : ''}</Text>}</View>} />}
        <KV k="Hotel" v={<View style={{ gap: 3 }}><Part status={d.hotel?.status} label="Hotel" />{d.hotel?.required && <Text style={st.v}>{d.hotel.city} · {ddmmyyyy(d.hotel.check_in)} → {ddmmyyyy(d.hotel.check_out)} · {d.hotel.nights} night(s){d.hotel.room_type ? ` · ${d.hotel.room_type}` : ''}{d.hotel.sharing_ok ? ' · sharing OK' : ''}{d.hotel.area ? ` · near ${d.hotel.area}` : ''}{d.hotel.preferred_hotel ? ` · ${d.hotel.preferred_hotel}` : ''}{d.hotel.breakfast_needed ? ' · breakfast needed' : ''}{d.hotel.requests ? ` · “${d.hotel.requests}”` : ''}</Text>}</View>} />
        {d.travel_mode !== 'hotel' && <KV k="Transport" v={d.other?.transfer_needed ? 'Airport transfer / local transport needed' : 'No transfer needed'} />}
        </>}
        {(d.advance_total > 0 || d.per_diem_total > 0) && <KV k="Advance · per diem" v={<View style={{ flexDirection: 'row', gap: 8, alignItems: 'baseline' }}><Amt v={d.advance_total} cur={d.currency} size={13} /><Text style={st.hint}>·</Text><Amt v={d.per_diem_total} cur={d.currency} size={13} /></View>} />}
        <KV k="Notes" v={d.other?.notes} />
      </View>

      <View style={st.card} testID="trip-people">
        <Text style={st.section}>People</Text>
        <KV k="Requester" v={`${d.requested_by?.name} (${d.requested_by?.employee_id})`} />
        <KV k="Line approvers" v={d.approver_people?.length ? d.approver_people.map((p: any) => p.name).join(', ') : '—'} />
        {!ground && <KV k="Operations Head" v={d.ops_people?.map((p: any) => p.name).join(', ')} />}
        {!ground && <KV k="Travel desk" v={d.desk_people?.map((p: any) => p.name).join(', ')} />}
        {!ground && <KV k="Desk contact" v={d.desk_contact} />}
        {ground && <KV k="Accounts" v="settles the fare claim after the store head / HOD approves it" />}
      </View>
    </>
  );
}
