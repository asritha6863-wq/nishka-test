/** pt.509 — hotel booking sheets: record a hotel's reply (rates · booking confirmation · final voucher) and Accounts "Pay hotel" */
import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { DateInput } from '../../DateInput';
import { st, notify, postForm, Field, Row, Chips, Toggle, AttachButtons, Snap, CurName, TRAVEL_BLUE } from '../shared';

export type Stage = 'rates' | 'booking' | 'final';
/** pt.510 — the travel desk decides per booking who pays the hotel */
export const PAY_MODES: Record<string, string> = { prepaid: 'Accounts pay before arrival', bill_after: 'Hotel bills us after the stay', pay_at_checkin: 'Employee pays at check-in' };
export const payMode = (d: any) => (d.hotel_booking?.payment_mode && PAY_MODES[d.hotel_booking.payment_mode] ? d.hotel_booking.payment_mode : 'prepaid');
const TITLE: Record<Stage, string> = { rates: "Record the hotel's rate", booking: "Record the hotel's confirmation", final: 'Record the booking confirmation' };
export const In = (p: any) => <TextInput {...p} value={p.value ?? ''} style={[st.input, p.multiline && { minHeight: 60, textAlignVertical: 'top' }]} placeholderTextColor={Colors.textDisabled} />;
const dec = (set: (v: string) => void) => (v: string) => set(v.replace(/[^\d.]/g, ''));

export function Sheet({ title, onClose, children, testID }: { title: string; onClose: () => void; children: React.ReactNode; testID: string }) {
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={st.sheet} testID={testID}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}>
            <Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{title}</Text>
            <TouchableOpacity onPress={onClose} testID={`${testID}-close`}><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 12 }} keyboardShouldPersistTaps="handled">{children}</ScrollView>
        </View>
      </View>
    </Modal>
  );
}

function FilePick({ snap, setSnap, label, testID }: { snap: Snap | null; setSnap: (s: Snap | null) => void; label: string; testID: string }) {
  return (
    <View style={{ gap: 6 }}>
      <Text style={st.label}>{label}</Text>
      {snap ? (
        <View style={[st.row, { gap: 8 }]} testID={`${testID}-picked`}>
          <Ionicons name="document-attach-outline" size={16} color={TRAVEL_BLUE} /><Text style={{ flex: 1, fontSize: 13, color: Colors.textPrimary }} numberOfLines={1}>{snap.name}</Text>
          <TouchableOpacity onPress={() => setSnap(null)} testID={`${testID}-clear`}><Ionicons name="close-circle" size={18} color={Colors.textSecondary} /></TouchableOpacity>
        </View>
      ) : <AttachButtons onPick={setSnap} testID={testID} label="File" />}
    </View>
  );
}

export function RecordSheet({ d, stage, rfqId, hotel, onClose, onDone }: { d: any; stage: Stage; rfqId?: string; hotel: string; onClose: () => void; onDone: () => void }) {
  const cur = d.currency || 'AED';
  const pm = payMode(d);
  const sel = (d.options?.hotel || []).find((o: any) => o.option_id === d.selection?.hotel_option_id);
  const [f, setF] = useState<any>({ available: true, decision: 'confirm', rooms: String(d.hotel?.sharing_ok ? 1 : (d.travelers || []).filter((t: any) => t.status !== 'removed').length || 1), amount: sel?.total ? String(sel.total) : '' });
  const [snap, setSnap] = useState<Snap | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (v: any) => setF((s: any) => ({ ...s, [k]: v }));
  const save = async () => {
    const fields: any = { stage, rfq_id: rfqId, note: f.note, contact: f.contact };
    if (stage === 'rates') Object.assign(fields, { available: f.available ? 'yes' : 'no', room_type: f.room_type, rate_per_night: f.rate_per_night, rooms: f.rooms, taxes: f.taxes, total: f.total, breakfast: f.breakfast ? 'yes' : '', cancellation: f.cancellation, valid_until: f.valid_until, address: f.address, accounts_email: f.accounts_email, map_link: f.map_link, checkout_time: f.checkout_time });
    if (stage === 'booking') Object.assign(fields, { decision: f.decision, amount: f.amount, confirmation_no: f.confirmation_no, pay_by: f.pay_by, payment_details: f.payment_details });
    if (stage === 'final') Object.assign(fields, { confirmation_no: f.confirmation_no });
    setBusy(true);
    try { await postForm(`/travel/requests/${d.trip_id}/hotel/record`, fields, snap); notify('Recorded', `${hotel}'s reply is on the request`); onDone(); onClose(); }
    catch (e: any) { notify('Could not record', e?.response?.data?.detail || e?.message || 'Try again'); } finally { setBusy(false); }
  };
  return (
    <Sheet title={TITLE[stage]} onClose={onClose} testID="hotel-record-sheet">
      <Text style={st.hint}>{hotel} · when the hotel answered by phone, WhatsApp or e-mail</Text>
      {stage === 'rates' && <>
        <Toggle label="Rooms available for these dates" value={f.available} onChange={set('available')} testID="hotel-rec-available" />
        {f.available && <>
          <Field label="Room type"><In value={f.room_type} onChangeText={set('room_type')} placeholder="Deluxe king, twin…" testID="hotel-rec-room-type" /></Field>
          <Row style={{ gap: 8 }}>
            <Field label="Rate per room / night" required hint={<CurName cur={cur} size={11} color={Colors.textDisabled} />}><In value={f.rate_per_night} onChangeText={dec(set('rate_per_night'))} keyboardType="decimal-pad" testID="hotel-rec-rate" /></Field>
            <Field label="Rooms"><In value={f.rooms} onChangeText={dec(set('rooms'))} keyboardType="number-pad" testID="hotel-rec-rooms" /></Field>
          </Row>
          <Row style={{ gap: 8 }}>
            <Field label="Taxes & fees"><In value={f.taxes} onChangeText={dec(set('taxes'))} keyboardType="decimal-pad" testID="hotel-rec-taxes" /></Field>
            <Field label="Total" hint="blank = calculated"><In value={f.total} onChangeText={dec(set('total'))} keyboardType="decimal-pad" testID="hotel-rec-total" /></Field>
          </Row>
          <Toggle label="Breakfast included" value={!!f.breakfast} onChange={set('breakfast')} testID="hotel-rec-breakfast" />
          <Field label="Cancellation policy"><In value={f.cancellation} onChangeText={set('cancellation')} testID="hotel-rec-cancellation" /></Field>
          <Field label="Rate valid until"><DateInput style={st.input} value={f.valid_until || ''} onChangeISO={set('valid_until')} placeholderTextColor={Colors.textDisabled} testID="hotel-rec-valid" /></Field>
          <Field label="Hotel accounts e-mail (optional)" hint="Copied on the booking if we pick this hotel"><In value={f.accounts_email} onChangeText={(v: string) => set('accounts_email')(v.trim())} autoCapitalize="none" keyboardType="email-address" placeholder="accounts@hotel.com" testID="hotel-rec-accounts-email" /></Field>
          <Field label="Address"><In value={f.address} onChangeText={set('address')} testID="hotel-rec-address" /></Field>
          <Field label="Google Maps link" hint="Sent to the guest the day before check-in"><In value={f.map_link} onChangeText={(v: string) => set('map_link')(v.trim())} autoCapitalize="none" placeholder="https://maps.app.goo.gl/…" testID="hotel-rec-map" /></Field>
          <Field label="Check-out time"><In value={f.checkout_time} onChangeText={set('checkout_time')} placeholder="12:00" testID="hotel-rec-checkout-time" /></Field>
        </>}
      </>}
      {stage === 'booking' && <>
        <Chips options={[{ key: 'confirm', label: 'Hotel confirmed' }, { key: 'decline', label: 'Hotel cannot confirm' }]} value={f.decision} onChange={set('decision')} testID="hotel-rec-decision" />
        {f.decision === 'confirm' && pm !== 'prepaid' && <>
          <Field label="Booking confirmation no." required><In value={f.confirmation_no} onChangeText={set('confirmation_no')} testID="hotel-rec-conf" /></Field>
          <Field label="Total for the stay" hint={pm === 'bill_after' ? 'The hotel invoices Accounts after check-out' : 'The employee pays this at the hotel'}><In value={f.amount} onChangeText={dec(set('amount'))} keyboardType="decimal-pad" testID="hotel-rec-amount" /></Field>
        </>}
        {f.decision === 'confirm' && pm === 'prepaid' && <>
          <Row style={{ gap: 8 }}>
            <Field label="Amount to pay" required hint={<CurName cur={cur} size={11} color={Colors.textDisabled} />}><In value={f.amount} onChangeText={dec(set('amount'))} keyboardType="decimal-pad" testID="hotel-rec-amount" /></Field>
            <Field label="Pay by"><DateInput style={st.input} value={f.pay_by || ''} onChangeISO={set('pay_by')} placeholderTextColor={Colors.textDisabled} testID="hotel-rec-pay-by" /></Field>
          </Row>
          <Field label="Reservation / confirmation no."><In value={f.confirmation_no} onChangeText={set('confirmation_no')} testID="hotel-rec-conf" /></Field>
          <Field label="Payment details (bank / IBAN / payment link)"><In value={f.payment_details} onChangeText={set('payment_details')} multiline testID="hotel-rec-payment-details" /></Field>
        </>}
      </>}
      {stage === 'final' && <Field label="Booking confirmation no." required><In value={f.confirmation_no} onChangeText={set('confirmation_no')} testID="hotel-rec-conf" /></Field>}
      <Field label={stage === 'booking' && f.decision === 'decline' ? 'Why (required)' : 'Notes'}><In value={f.note} onChangeText={set('note')} multiline testID="hotel-rec-note" /></Field>
      <FilePick snap={snap} setSnap={setSnap} label={stage === 'final' || (stage === 'booking' && pm !== 'prepaid') ? 'Voucher / confirmation (recommended)' : "The hotel's mail or quote (optional)"} testID="hotel-rec-file" />
      <TouchableOpacity style={[st.btn, busy && { opacity: 0.6 }]} onPress={save} disabled={busy} testID="hotel-rec-save"><Text style={st.btnTxt}>{busy ? 'Saving…' : 'Save'}</Text></TouchableOpacity>
    </Sheet>
  );
}

export function PaySheet({ d, onClose, onDone }: { d: any; onClose: () => void; onDone: () => void }) {
  const c = d.hotel_booking?.confirm || {};
  const [f, setF] = useState<any>({ amount: c.amount ? String(c.amount) : '', payment_ref: '', paid_on: '', note: '' });
  const [snap, setSnap] = useState<Snap | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setF((s: any) => ({ ...s, amount: c.amount ? String(c.amount) : s.amount })); }, [c.amount]);
  const set = (k: string) => (v: any) => setF((s: any) => ({ ...s, [k]: v }));
  const pay = async () => {
    if (!f.payment_ref.trim()) { notify('Missing', 'Payment reference is required'); return; }
    setBusy(true);
    try { await postForm(`/travel/requests/${d.trip_id}/hotel/pay`, f, snap); notify('Paid', 'The hotel was e-mailed the payment and asked for the booking confirmation'); onDone(); onClose(); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || e?.message || 'Try again'); } finally { setBusy(false); }
  };
  return (
    <Sheet title={`Pay ${d.hotel_booking?.hotel?.name || 'the hotel'}`} onClose={onClose} testID="hotel-pay-sheet">
      <Row style={{ gap: 8 }}>
        <Field label="Amount paid" required hint={<CurName cur={d.currency || 'AED'} size={11} color={Colors.textDisabled} />}><In value={f.amount} onChangeText={dec(set('amount'))} keyboardType="decimal-pad" testID="hotel-pay-amount" /></Field>
        <Field label="Paid on"><DateInput style={st.input} value={f.paid_on} onChangeISO={set('paid_on')} placeholderTextColor={Colors.textDisabled} testID="hotel-pay-date" /></Field>
      </Row>
      <Field label="Payment reference" required><In value={f.payment_ref} onChangeText={set('payment_ref')} placeholder="TRF-2026-…" testID="hotel-pay-ref" /></Field>
      <Field label="Note"><In value={f.note} onChangeText={set('note')} multiline testID="hotel-pay-note" /></Field>
      <FilePick snap={snap} setSnap={setSnap} label="Payment proof (sent to the hotel)" testID="hotel-pay-file" />
      <TouchableOpacity style={[st.btn, { backgroundColor: '#16A34A' }, busy && { opacity: 0.6 }]} onPress={pay} disabled={busy} testID="hotel-pay-save"><Ionicons name="card-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Saving…' : 'Mark paid & tell the hotel'}</Text></TouchableOpacity>
    </Sheet>
  );
}
