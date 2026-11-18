/** pt.544 — per request line: price for one piece vs the whole line · gross / net weight in grams (gold, diamond & jewellery stock only). */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import Colors from '../../constants/Colors';

type JewelLine = { price_is_total?: boolean; gross?: string; net?: string };

export function PriceModeToggle({ line, onChange, testID }: { line: JewelLine; onChange: (p: Partial<JewelLine>) => void; testID: string }) {
  const opts: [boolean, string][] = [[false, 'Price per piece'], [true, 'Total for the line']];
  return (
    <View style={styles.seg} testID={testID}>
      {opts.map(([v, label]) => {
        const on = !!line.price_is_total === v;
        return (
          <TouchableOpacity key={label} style={[styles.segBtn, on && styles.segOn]} onPress={() => onChange({ price_is_total: v })} testID={`${testID}-${v ? 'total' : 'unit'}`}>
            <Text style={[styles.segTxt, on && { color: '#fff' }]}>{label}</Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

export const weightError = (l: JewelLine) => !!l.gross && !!l.net && Number(l.net) > Number(l.gross);

export function WeightInputs({ line, onChange, i }: { line: JewelLine; onChange: (p: Partial<JewelLine>) => void; i: number }) {
  const num = (v: string) => v.replace(/[^0-9.]/g, '');
  return (
    <View>
      <View style={styles.row}>
        <View style={{ flex: 1 }}>
          <Text style={styles.miniLabel}>Gross weight (g)</Text>
          <TextInput style={styles.input} value={line.gross || ''} onChangeText={(v) => onChange({ gross: num(v) })} keyboardType="decimal-pad" placeholder="0.000" placeholderTextColor="#9CA3AF" testID={`pr-line-gross-${i}`} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.miniLabel}>Net weight (g)</Text>
          <TextInput style={styles.input} value={line.net || ''} onChangeText={(v) => onChange({ net: num(v) })} keyboardType="decimal-pad" placeholder="0.000" placeholderTextColor="#9CA3AF" testID={`pr-line-net-${i}`} />
        </View>
      </View>
      {weightError(line) && <Text style={styles.err} testID={`pr-line-weight-error-${i}`}>Net weight cannot be more than gross weight</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  seg: { flexDirection: 'row', alignSelf: 'flex-start', borderWidth: 1, borderColor: Colors.border, borderRadius: 9, padding: 2, backgroundColor: Colors.background },
  segBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 7 },
  segOn: { backgroundColor: '#1F2937' },
  segTxt: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary },
  row: { flexDirection: 'row', gap: 8 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 3, marginTop: 6 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  err: { fontSize: 11, color: '#B91C1C', fontWeight: '700', marginTop: 4 },
});
