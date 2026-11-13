/** pt.516 — Customer details (KYC) data request (ITH019): Marketing → Keerthi (Marketing manager) → Nithin (Marketing director) → Javeed (owner) → IT (Mansoor). */
import React from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity } from 'react-native';
import Colors from '../../constants/Colors';

export const KYC_FIELDS: [string, string][] = [['name', 'Customer name'], ['mobile', 'Mobile number'], ['email', 'E-mail'], ['dob', 'Date of birth'], ['anniversary', 'Anniversary'],
  ['nationality', 'Nationality'], ['purchases', 'Purchase history'], ['scheme', 'Scheme membership']];

export type KycValue = { purpose: string; fields: string[]; stores: string[]; date_from: string; date_to: string; needed_by: string };
export const emptyKyc = (): KycValue => ({ purpose: '', fields: [], stores: [], date_from: '', date_to: '', needed_by: '' });
const DATE_RX = /^\d{2}\/\d{2}\/\d{4}$/;
export const kycMissing = (v: KycValue): string[] => [
  ...(v.purpose.trim().length < 5 ? ['Purpose'] : []), ...(!v.fields.length ? ['Customer details needed'] : []),
  ...([['From date', v.date_from], ['To date', v.date_to], ['Needed by', v.needed_by]] as [string, string][]).filter(([, d]) => d && !DATE_RX.test(d)).map(([l]) => `${l} (DD/MM/YYYY)`),
];

const toggle = (list: string[], k: string) => (list.includes(k) ? list.filter((x) => x !== k) : [...list, k]);

function Chips({ items, on, onToggle, prefix }: { items: [string, string][]; on: string[]; onToggle: (k: string) => void; prefix: string }) {
  return (
    <View style={s.chips}>
      {items.map(([k, label]) => (
        <TouchableOpacity key={k} style={[s.chip, on.includes(k) && s.chipOn]} onPress={() => onToggle(k)} testID={`${prefix}-${k}`}>
          <Text style={[s.chipTxt, on.includes(k) && { color: '#fff' }]}>{label}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

export function KycRequestForm({ value, onChange, stores }: { value: KycValue; onChange: (v: KycValue) => void; stores: { branch_id: string; name: string }[] }) {
  const set = (patch: Partial<KycValue>) => onChange({ ...value, ...patch });
  const date = (k: 'date_from' | 'date_to' | 'needed_by', label: string) => (
    <View style={{ flex: 1 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput style={s.input} value={value[k]} onChangeText={(t) => set({ [k]: t } as any)} placeholder="DD/MM/YYYY" placeholderTextColor={Colors.textDisabled} testID={`kyc-${k}`} />
    </View>
  );
  return (
    <View style={s.box} testID="kyc-form">
      <Text style={s.flow} testID="kyc-flow">Approvals: Keerthi (Marketing manager) → Nithin (Marketing director) → Javeed → IT (Mansoor) prepares the data.</Text>
      <Text style={s.label}>What is it for? *</Text>
      <TextInput style={[s.input, { minHeight: 70 }]} value={value.purpose} onChangeText={(t) => set({ purpose: t })} multiline textAlignVertical="top"
        placeholder="e.g. Diwali SMS campaign for gold buyers" placeholderTextColor={Colors.textDisabled} testID="kyc-purpose" />
      <Text style={s.label}>Customer details needed *</Text>
      <Chips items={KYC_FIELDS} on={value.fields} onToggle={(k) => set({ fields: toggle(value.fields, k) })} prefix="kyc-field" />
      <Text style={s.label}>Stores (none picked = all stores)</Text>
      <Chips items={stores.filter((b) => b.branch_id !== 'HO').map((b) => [b.branch_id, b.name])} on={value.stores} onToggle={(k) => set({ stores: toggle(value.stores, k) })} prefix="kyc-store" />
      <View style={s.row}>{date('date_from', 'Bought from')}{date('date_to', 'Bought to')}</View>
      {date('needed_by', 'Needed by')}
    </View>
  );
}

const s = StyleSheet.create({
  box: { backgroundColor: '#FDF2F8', borderRadius: 12, padding: 12, marginBottom: 14, borderWidth: 1, borderColor: '#FBCFE8' },
  flow: { fontSize: 12, color: '#9D174D', fontWeight: '700', lineHeight: 17 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 12, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 999, paddingHorizontal: 11, paddingVertical: 6, backgroundColor: '#fff' },
  chipOn: { backgroundColor: '#BE185D', borderColor: '#BE185D' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: '#475569' },
  row: { flexDirection: 'row', gap: 10 },
});
