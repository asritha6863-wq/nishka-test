/** pt.511 — add / edit a saved hotel (front desk + accounts e-mail, phone, address, map pin) */
import React, { useState } from 'react';
import { Text, TouchableOpacity } from 'react-native';
import { api } from '../../../services/api';
import { st, notify, Field } from '../shared';
import { Sheet, In } from './HotelSheets';

const KEYS = ['name', 'city', 'email', 'accounts_email', 'phone', 'address', 'map_link', 'checkout_time', 'notes'];

export function HotelEditSheet({ hotel, onClose, onDone }: { hotel: any; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>(Object.fromEntries(KEYS.map((k) => [k, hotel?.[k] || ''])));
  const [busy, setBusy] = useState(false);
  const set = (k: string, trim = false) => (v: string) => setF({ ...f, [k]: trim ? v.trim() : v });
  const save = async () => {
    setBusy(true);
    try { hotel?.hotel_id ? await api.put(`/travel/hotels/${hotel.hotel_id}`, f) : await api.post('/travel/hotels', f); notify('Saved', `${f.name} is in the hotel list`); onDone(); onClose(); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  return (
    <Sheet title={hotel?.hotel_id ? `Edit ${hotel.name}` : 'Save a hotel'} onClose={onClose} testID="hotel-edit-sheet">
      <Field label="Hotel name" required><In value={f.name} onChangeText={set('name')} testID="hotel-edit-name" /></Field>
      <Field label="City"><In value={f.city} onChangeText={set('city')} autoCapitalize="characters" placeholder="MUMBAI" testID="hotel-edit-city" /></Field>
      <Field label="Front desk / reservations e-mail" required><In value={f.email} onChangeText={set('email', true)} autoCapitalize="none" keyboardType="email-address" testID="hotel-edit-email" /></Field>
      <Field label="Accounts e-mail"><In value={f.accounts_email} onChangeText={set('accounts_email', true)} autoCapitalize="none" keyboardType="email-address" testID="hotel-edit-accounts-email" /></Field>
      <Field label="Phone"><In value={f.phone} onChangeText={set('phone')} keyboardType="phone-pad" testID="hotel-edit-phone" /></Field>
      <Field label="Address"><In value={f.address} onChangeText={set('address')} testID="hotel-edit-address" /></Field>
      <Field label="Google Maps link" hint="Sent to the guest the day before check-in"><In value={f.map_link} onChangeText={set('map_link', true)} autoCapitalize="none" placeholder="https://maps.app.goo.gl/…" testID="hotel-edit-map" /></Field>
      <Field label="Check-out time"><In value={f.checkout_time} onChangeText={set('checkout_time')} placeholder="12:00" testID="hotel-edit-checkout-time" /></Field>
      <Field label="Notes"><In value={f.notes} onChangeText={set('notes')} multiline placeholder="corporate rate code, contact person…" testID="hotel-edit-notes" /></Field>
      <TouchableOpacity style={[st.btn, busy && { opacity: 0.6 }]} onPress={save} disabled={busy} testID="hotel-edit-save"><Text style={st.btnTxt}>{busy ? 'Saving…' : 'Save hotel'}</Text></TouchableOpacity>
    </Sheet>
  );
}
