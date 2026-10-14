/** pt.364 — multi-city legs editor: Dubai → Mumbai → Hyderabad → Kochi → Dubai, one row per leg, "+ Add leg" pre-fills the next origin */
import React from 'react';
import { View, Text, TextInput, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { DateInput } from '../DateInput';
import { st, Field, TRAVEL_BLUE } from './shared';

export type Leg = { from_city: string; from_airport: string; to_city: string; to_airport: string; date: string };
export const emptyLeg = (from = '', from_airport = ''): Leg => ({ from_city: from, from_airport, to_city: '', to_airport: '', date: '' });

const In = (props: any) => <TextInput {...props} style={st.input} placeholderTextColor={Colors.textDisabled} />;

export function LegsEditor({ legs, onChange }: { legs: Leg[]; onChange: (legs: Leg[]) => void }) {
  const upd = (i: number, patch: Partial<Leg>) => onChange(legs.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const add = () => { const last = legs[legs.length - 1]; onChange([...legs, emptyLeg(last?.to_city || '', last?.to_airport || '')]); };
  const remove = (i: number) => onChange(legs.filter((_, j) => j !== i));
  const route = legs.filter((l) => l.from_city && l.to_city).length ? [legs[0]?.from_city, ...legs.map((l) => l.to_city)].filter(Boolean).join(' → ') : '';
  return (
    <View style={{ gap: 8 }} testID="legs-editor">
      <Text style={st.hint}>Add every flight leg in order. Departure and return dates come from the first and last leg.</Text>
      {legs.map((l, i) => (
        <View key={i} style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 6 }} testID={`leg-${i}`}>
          <View style={{ flexDirection: 'row', alignItems: 'center' }}>
            <Text style={{ flex: 1, fontSize: 12.5, fontWeight: '800', color: TRAVEL_BLUE }}>Leg {i + 1}</Text>
            {legs.length > 1 && <TouchableOpacity onPress={() => remove(i)} testID={`leg-remove-${i}`}><Ionicons name="close-circle" size={20} color={Colors.textSecondary} /></TouchableOpacity>}
          </View>
          <View style={st.two}>
            <Field label="From city" required><In value={l.from_city} onChangeText={(v: string) => upd(i, { from_city: v })} placeholder="Dubai" testID={`leg-${i}-from`} /></Field>
            <Field label="Airport"><In value={l.from_airport} onChangeText={(v: string) => upd(i, { from_airport: v })} placeholder="DXB" autoCapitalize="characters" testID={`leg-${i}-from-airport`} /></Field>
          </View>
          <View style={st.two}>
            <Field label="To city" required><In value={l.to_city} onChangeText={(v: string) => upd(i, { to_city: v })} placeholder="Mumbai" testID={`leg-${i}-to`} /></Field>
            <Field label="Airport"><In value={l.to_airport} onChangeText={(v: string) => upd(i, { to_airport: v })} placeholder="BOM" autoCapitalize="characters" testID={`leg-${i}-to-airport`} /></Field>
          </View>
          <Field label="Date" required><DateInput style={st.input} value={l.date} onChangeISO={(v: string) => upd(i, { date: v })} placeholderTextColor={Colors.textDisabled} testID={`leg-${i}-date`} /></Field>
        </View>
      ))}
      <TouchableOpacity style={st.btnGhost} onPress={add} disabled={legs.length >= 6} testID="leg-add"><Ionicons name="add-circle-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{legs.length >= 6 ? 'Maximum 6 legs' : 'Add leg'}</Text></TouchableOpacity>
      {!!route && <Text style={{ fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary }} testID="legs-route">{route}</Text>}
    </View>
  );
}
