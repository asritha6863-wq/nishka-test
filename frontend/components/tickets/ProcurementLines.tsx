/** pt.573 — a ticket with several devices (e.g. mobile + SIM): IT prices each one; they become one purchase request, a line per device. */
import React from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

export type ProcLine = { description: string; qty: string; price: string };
export const KIND_LABEL: Record<string, string> = { laptop: 'Laptop', mobile: 'Mobile phone', sim: 'SIM card', tablet: 'Tablet', printer: 'Printer', pos: 'POS / terminal', software: 'Software', other: 'Other device' };

export function linesFor(kinds: string[], simText?: string): ProcLine[] {
  return kinds.map((k) => ({ description: k === 'sim' && simText ? `SIM card — ${simText}` : KIND_LABEL[k] || k, qty: '1', price: '' }));
}

export function linesProblem(lines: ProcLine[]): string {
  if (!lines.length) return 'Keep at least one item';
  if (lines.some((l) => !l.description.trim())) return 'Tell Procurement what to buy for each item';
  if (lines.some((l) => !(Number(l.qty) > 0))) return 'Each quantity must be greater than zero';
  if (lines.some((l) => !(Number(l.price) > 0))) return 'An estimated unit price (AED) is needed for each item so Budget can check it';
  return '';
}

export function ProcurementLines({ lines, onChange }: { lines: ProcLine[]; onChange: (l: ProcLine[]) => void }) {
  const set = (i: number, k: keyof ProcLine, v: string) => onChange(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const total = lines.reduce((s, l) => s + (Number(l.qty) || 0) * (Number(l.price) || 0), 0);
  return (
    <View testID="send-to-procurement-lines">
      <Text style={s.hint}>One purchase request with a line for each device. Remove a line if you are giving a spare instead.</Text>
      {lines.map((l, i) => (
        <View key={i} style={s.card} testID={`send-to-procurement-line-${i}`}>
          <View style={s.row}>
            <TextInput style={[s.input, s.grow]} value={l.description} onChangeText={(v) => set(i, 'description', v)} placeholder="Item" placeholderTextColor={Colors.textDisabled} testID={`send-to-procurement-line-desc-${i}`} />
            <TouchableOpacity onPress={() => onChange(lines.filter((_, j) => j !== i))} disabled={lines.length < 2} style={{ opacity: lines.length < 2 ? 0.3 : 1 }} testID={`send-to-procurement-line-remove-${i}`}>
              <Ionicons name="close-circle" size={24} color="#B91C1C" />
            </TouchableOpacity>
          </View>
          <View style={s.row}>
            <TextInput style={[s.input, { width: 64 }]} value={l.qty} onChangeText={(v) => set(i, 'qty', v)} keyboardType="numeric" placeholder="Qty" placeholderTextColor={Colors.textDisabled} testID={`send-to-procurement-line-qty-${i}`} />
            <TextInput style={[s.input, s.grow]} value={l.price} onChangeText={(v) => set(i, 'price', v)} keyboardType="numeric" placeholder="Est. unit price (AED)" placeholderTextColor={Colors.textDisabled} testID={`send-to-procurement-line-price-${i}`} />
          </View>
        </View>
      ))}
      <Text style={s.total} testID="send-to-procurement-lines-total">Estimated total: AED {total.toLocaleString(undefined, { maximumFractionDigits: 2 })}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  hint: { fontSize: 12, color: Colors.textSecondary, marginBottom: 6 },
  card: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, padding: 8, marginBottom: 8, gap: 6, backgroundColor: '#FAFAFA' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  grow: { flex: 1, minWidth: 0, flexShrink: 1 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 8, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#fff' },
  total: { fontSize: 12.5, fontWeight: '800', color: '#0F766E', marginTop: 2, marginBottom: 6 },
});
