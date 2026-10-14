/** pt.353 — the passport block form (traveler profile · confirm-on-trip · new request). Values are plain strings; dates ISO. */
import React from 'react';
import { View, Text, TextInput } from 'react-native';
import Colors from '../../constants/Colors';
import { DateInput } from '../DateInput';
import { Field, Row, Chips, Toggle, st } from './shared';

export type Profile = Record<string, any>;
export const EMPTY_PROFILE: Profile = { first_name: '', middle_name: '', last_name: '', gender: '', dob: '', nationality: '', passport_number: '', passport_issue: '', passport_expiry: '', passport_place: '',
  visa_required: false, visa_type: '', visa_number: '', visa_expiry: '', emirates_id: '', aadhaar: '', pan: '', mobile: '', email: '', ffn: '', meal_pref: '', seat_pref: '', emergency_name: '', emergency_relation: '', emergency_phone: '' };

export const cleanProfile = (p: Profile): Profile => {
  const out: Profile = {};
  Object.keys(EMPTY_PROFILE).forEach((k) => { const v = p?.[k]; if (k === 'visa_required') out[k] = !!v; else if (v !== undefined && v !== null && String(v).trim() !== '' && !String(v).includes('•')) out[k] = String(v).trim(); });
  return out;
};

export function ProfileForm({ p, onChange, compact = false, testID = 'pf' }: { p: Profile; onChange: (p: Profile) => void; compact?: boolean; testID?: string }) {
  const set = (k: string) => (v: any) => onChange({ ...p, [k]: v });
  const T = (label: string, k: string, ph = '', required = false, kb: any = 'default') => (
    <Field label={label} required={required}><TextInput style={st.input} value={p[k] ?? ''} onChangeText={set(k)} placeholder={ph} placeholderTextColor={Colors.textDisabled} keyboardType={kb} autoCapitalize={k.includes('name') ? 'characters' : 'none'} testID={`${testID}-${k}`} /></Field>
  );
  const D = (label: string, k: string, required = false) => (
    <Field label={label} required={required}><DateInput style={st.input} value={p[k] || ''} onChangeISO={set(k)} placeholderTextColor={Colors.textDisabled} testID={`${testID}-${k}`} /></Field>
  );
  return (
    <View style={{ gap: 10 }}>
      <Text style={st.section}>As per passport</Text>
      <Row>{T('First name', 'first_name', '', true)}{T('Middle name', 'middle_name', 'blank if not on passport')}</Row>
      <Row>{T('Last name / surname', 'last_name', '', true)}
        <Field label="Gender" required><Chips options={[{ key: 'Male', label: 'Male' }, { key: 'Female', label: 'Female' }]} value={p.gender || ''} onChange={set('gender')} testID={`${testID}-gender`} /></Field></Row>
      <Row>{D('Date of birth', 'dob', true)}{T('Nationality', 'nationality', '', true)}</Row>
      <Row>{T('Passport number', 'passport_number', '', true)}{T('Place of issue', 'passport_place')}</Row>
      <Row>{D('Passport issue date', 'passport_issue')}{D('Passport expiry', 'passport_expiry', true)}</Row>
      <Text style={st.section}>Visa & IDs</Text>
      <Toggle label="Visa required for this trip" value={!!p.visa_required} onChange={set('visa_required')} testID={`${testID}-visa_required`} />
      <Row>{T('Visa type', 'visa_type')}{T('Visa number', 'visa_number')}{D('Visa expiry', 'visa_expiry')}</Row>
      <Row>{T('Emirates ID', 'emirates_id')}{T('Aadhaar', 'aadhaar')}{T('PAN', 'pan')}</Row>
      {!compact && <>
        <Text style={st.section}>Contact & preferences</Text>
        <Row>{T('Mobile', 'mobile', '+971…', false, 'phone-pad')}{T('E-mail', 'email', '', false, 'email-address')}</Row>
        <Row>{T('Frequent-flyer no.', 'ffn')}{T('Meal preference', 'meal_pref', 'veg / non-veg')}{T('Seat preference', 'seat_pref', 'aisle / window')}</Row>
        <Text style={st.section}>Emergency contact</Text>
        <Row>{T('Name', 'emergency_name')}{T('Relation', 'emergency_relation')}{T('Phone', 'emergency_phone', '', false, 'phone-pad')}</Row>
      </>}
    </View>
  );
}
