/** pt.573 — "Request new laptop / mobile / device": pick one or more devices; with several, raise them as ONE ticket (default) or one ticket each. */
import React from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

export const DEVICE_KINDS = [
  { key: 'laptop', label: 'Laptop', icon: 'laptop-outline' }, { key: 'mobile', label: 'Mobile phone', icon: 'phone-portrait-outline' }, { key: 'sim', label: 'SIM card', icon: 'cellular-outline' }, { key: 'tablet', label: 'Tablet', icon: 'tablet-portrait-outline' },
  { key: 'printer', label: 'Printer', icon: 'print-outline' }, { key: 'pos', label: 'POS / terminal', icon: 'card-outline' },
  { key: 'software', label: 'Software', icon: 'code-slash-outline' },   // pt.584 — licence / subscription / app
  { key: 'other', label: 'Other device', icon: 'hardware-chip-outline' },
];
export const kindLabel = (k: string) => DEVICE_KINDS.find((d) => d.key === k)?.label || k;

type P = { kinds: string[]; onChange: (k: string[]) => void; split: boolean; onSplit: (v: boolean) => void; hide?: string[] };

export function DeviceKindPicker({ kinds, onChange, split, onSplit, hide = [] }: P) {
  const toggle = (k: string) => onChange(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k]);
  const many = kinds.length > 1;
  const names = kinds.map(kindLabel).join(' + ');
  return (
    <View>
      <Text style={s.label}>Device * <Text style={s.soft}>— pick one or more</Text></Text>
      <View style={s.chips}>
        {DEVICE_KINDS.filter((d) => !hide.includes(d.key) || kinds.includes(d.key)).map((d) => {
          const on = kinds.includes(d.key);
          return (
            <TouchableOpacity key={d.key} style={[s.chip, on && s.chipOn]} onPress={() => toggle(d.key)} testID={`ticket-device-${d.key}`}>
              <Ionicons name={(on ? 'checkmark-circle' : d.icon) as any} size={14} color={on ? '#fff' : Colors.textSecondary} />
              <Text style={[s.chipTxt, on && s.chipTxtOn]}>{d.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
      {many && (
        <View style={s.modeBox} testID="ticket-device-mode">
          <Text style={s.modeTitle}>{kinds.length} devices — how should we raise them?</Text>
          <View style={s.chips}>
            {[{ v: false, t: 'One ticket for all', id: 'one' }, { v: true, t: 'A ticket for each device', id: 'split' }].map((o) => (
              <TouchableOpacity key={o.id} style={[s.chip, split === o.v && s.chipOn]} onPress={() => onSplit(o.v)} testID={`ticket-device-mode-${o.id}`}>
                <Text style={[s.chipTxt, split === o.v && s.chipTxtOn]}>{o.t}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <Text style={s.soft} testID="ticket-device-mode-hint">
            {split ? `${kinds.length} tickets (${names}) — your manager can approve them together with “Approve all”; IT tracks each device on its own ticket.`
              : `One ticket and one approval for ${names}; IT handles them together and buys them on one purchase request.`}
          </Text>
        </View>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  label: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8 },
  soft: { fontSize: 12, fontWeight: '400', color: Colors.textSecondary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
  chip: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: 10, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, flexDirection: 'row', alignItems: 'center', gap: 6 },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 14, color: Colors.textSecondary },
  chipTxtOn: { color: '#fff', fontWeight: '600' },
  modeBox: { backgroundColor: '#F0FDFA', borderWidth: 1, borderColor: '#99F6E4', borderRadius: 10, padding: 10, marginBottom: 8 },
  modeTitle: { fontSize: 13, fontWeight: '800', color: '#0F766E', marginBottom: 8 },
});
