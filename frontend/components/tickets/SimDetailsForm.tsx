/** pt.559 / pt.560 — SIM card details on the device request (ITH018 · SIM card). Every field is optional: what it is for, a suggested
 * network, SIM type and number — IT picks the network and the package (SimPackageCard on the ticket). */
import React from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';

const USES: [string, string][] = [['local', 'Local calls'], ['international', 'International calls'], ['data', 'Mobile data']];
const FORMS: [string, string][] = [['physical', 'Physical SIM'], ['esim', 'eSIM']];
const NETWORKS: [string, string][] = [['etisalat', 'e&'], ['du', 'du'], ['virgin', 'Virgin Mobile']];
const NUMBER_MODES: [string, string][] = [['new', 'New number'], ['keep', 'Keep existing number']];

export type SimValue = { uses: string[]; network: string; form: string; number_mode: string; number: string };
export const emptySim = (): SimValue => ({ uses: [], network: '', form: '', number_mode: '', number: '' });
const UAE_MOBILE = (v: string) => /^05\d{8}$/.test(v.replace(/\D/g, '').replace(/^(00971|971)/, '0').replace(/^5(\d{8})$/, '05$1'));
export const simMissing = (v: SimValue): string[] => [
  ...(v.number_mode === 'keep' && !UAE_MOBILE(v.number) ? ['Number to keep (UAE mobile, e.g. 050 123 4567)'] : []),
];
export const simPayload = (v: SimValue) => ({ ...v, number: v.number_mode === 'keep' ? v.number : '' });

function Pick({ items, value, onPick, prefix, multi }: { items: [string, string][]; value: string | string[]; onPick: (k: string) => void; prefix: string; multi?: boolean }) {
  const on = (k: string) => (multi ? (value as string[]).includes(k) : value === k);
  return (
    <View style={s.chips}>
      {items.map(([k, label]) => (
        <TouchableOpacity key={k} style={[s.chip, on(k) && s.chipOn]} onPress={() => onPick(k)} testID={`${prefix}-${k}`}>
          <Text style={[s.chipTxt, on(k) && { color: '#fff' }]}>{multi && on(k) ? '✓ ' : ''}{label}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export function SimDetailsForm({ value, onChange }: { value: SimValue; onChange: (v: SimValue) => void }) {
  const set = (patch: Partial<SimValue>) => onChange({ ...value, ...patch });
  const toggle = (k: string) => set({ uses: value.uses.includes(k) ? value.uses.filter((x) => x !== k) : [...value.uses, k] });
  return (
    <View style={s.box} testID="sim-form">
      <Text style={s.title}>SIM card details</Text>
      <Text style={s.hint}>All optional — IT picks the network and the package.</Text>
      <Text style={s.label}>What is it for? (optional)</Text>
      <Pick items={USES} value={value.uses} onPick={toggle} prefix="sim-use" multi />
      <Text style={s.label}>Suggested network (optional)</Text>
      <Pick items={NETWORKS} value={value.network} onPick={(k) => set({ network: value.network === k ? '' : k })} prefix="sim-network" />
      <Text style={s.label}>SIM type (optional)</Text>
      <Pick items={FORMS} value={value.form} onPick={(k) => set({ form: value.form === k ? '' : k })} prefix="sim-form" />
      <Text style={s.label}>Number (optional)</Text>
      <Pick items={NUMBER_MODES} value={value.number_mode} onPick={(k) => set({ number_mode: value.number_mode === k ? '' : k })} prefix="sim-number-mode" />
      {value.number_mode === 'keep' && (
        <TextInput style={[s.input, { marginTop: 8 }]} value={value.number} onChangeText={(t) => set({ number: t })} keyboardType="phone-pad"
          placeholder="Number to keep, e.g. 050 123 4567" placeholderTextColor={Colors.textDisabled} testID="sim-number" />
      )}
    </View>
  );
}

const s = StyleSheet.create({
  box: { backgroundColor: '#FDF2F8', borderRadius: 12, padding: 12, marginTop: 12, borderWidth: 1, borderColor: '#FBCFE8' },
  title: { fontSize: 13, fontWeight: '800', color: '#9D174D' },
  hint: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 12, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 11, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#BE185D', borderColor: '#BE185D' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
});
