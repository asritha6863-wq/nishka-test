/** pt.559 — SIM card details on the device request (ITH018 · SIM card): what IT must order. Network + plan required, the rest optional. */
import React from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';

const FORMS: [string, string][] = [['physical', 'Physical SIM'], ['esim', 'eSIM']];
const NETWORKS: [string, string][] = [['etisalat', 'e&'], ['du', 'du'], ['virgin', 'Virgin Mobile']];
const NUMBER_MODES: [string, string][] = [['new', 'New number'], ['keep', 'Keep existing number']];
const PLANS: [string, string][] = [['voice', 'Voice only'], ['voice_data', 'Voice + data'], ['data', 'Data only']];

export type SimValue = { form: string; network: string; number_mode: string; number: string; plan: string; data_gb: string; cost_limit: string };
export const emptySim = (): SimValue => ({ form: '', network: '', number_mode: '', number: '', plan: '', data_gb: '', cost_limit: '' });
const UAE_MOBILE = (v: string) => /^05\d{8}$/.test(v.replace(/\D/g, '').replace(/^(00971|971)/, '0').replace(/^5(\d{8})$/, '05$1'));
export const simMissing = (v: SimValue): string[] => [
  ...(!v.network ? ['SIM network'] : []), ...(!v.plan ? ['SIM plan'] : []),
  ...(v.number_mode === 'keep' && !UAE_MOBILE(v.number) ? ['Number to keep (UAE mobile, e.g. 050 123 4567)'] : []),
];
export const simPayload = (v: SimValue) => ({ ...v, number: v.number_mode === 'keep' ? v.number : '', data_gb: v.plan && v.plan !== 'voice' ? v.data_gb : '' });

function Pick({ items, value, onPick, prefix }: { items: [string, string][]; value: string; onPick: (k: string) => void; prefix: string }) {
  return (
    <View style={s.chips}>
      {items.map(([k, label]) => (
        <TouchableOpacity key={k} style={[s.chip, value === k && s.chipOn]} onPress={() => onPick(value === k ? '' : k)} testID={`${prefix}-${k}`}>
          <Text style={[s.chipTxt, value === k && { color: '#fff' }]}>{label}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export function SimDetailsForm({ value, onChange }: { value: SimValue; onChange: (v: SimValue) => void }) {
  const set = (patch: Partial<SimValue>) => onChange({ ...value, ...patch });
  return (
    <View style={s.box} testID="sim-form">
      <Text style={s.title}>SIM card details</Text>
      <Text style={s.label}>Network *</Text>
      <Pick items={NETWORKS} value={value.network} onPick={(k) => set({ network: k })} prefix="sim-network" />
      <Text style={s.label}>Plan *</Text>
      <Pick items={PLANS} value={value.plan} onPick={(k) => set({ plan: k })} prefix="sim-plan" />
      {!!value.plan && value.plan !== 'voice' && (
        <TextInput style={[s.input, { marginTop: 8 }]} value={value.data_gb} onChangeText={(t) => set({ data_gb: t.replace(/[^\d.]/g, '') })} keyboardType="numeric"
          placeholder="Data needed per month (GB), e.g. 10" placeholderTextColor={Colors.textDisabled} testID="sim-data-gb" />
      )}
      <Text style={s.label}>SIM type</Text>
      <Pick items={FORMS} value={value.form} onPick={(k) => set({ form: k })} prefix="sim-form" />
      <Text style={s.label}>Number</Text>
      <Pick items={NUMBER_MODES} value={value.number_mode} onPick={(k) => set({ number_mode: k })} prefix="sim-number-mode" />
      {value.number_mode === 'keep' && (
        <TextInput style={[s.input, { marginTop: 8 }]} value={value.number} onChangeText={(t) => set({ number: t })} keyboardType="phone-pad"
          placeholder="Number to keep, e.g. 050 123 4567" placeholderTextColor={Colors.textDisabled} testID="sim-number" />
      )}
      <Text style={s.label}>Monthly cost limit (AED)</Text>
      <TextInput style={s.input} value={value.cost_limit} onChangeText={(t) => set({ cost_limit: t.replace(/[^\d.]/g, '') })} keyboardType="numeric"
        placeholder="e.g. 150" placeholderTextColor={Colors.textDisabled} testID="sim-cost-limit" />
    </View>
  );
}

const s = StyleSheet.create({
  box: { backgroundColor: '#FDF2F8', borderRadius: 12, padding: 12, marginTop: 12, borderWidth: 1, borderColor: '#FBCFE8' },
  title: { fontSize: 13, fontWeight: '800', color: '#9D174D' },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 12, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 11, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#BE185D', borderColor: '#BE185D' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
});
