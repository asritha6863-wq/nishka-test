/** pt.544 — per request line: price for one piece vs the whole line · gross / net weight in grams (gold, diamond & jewellery stock only). */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, Image } from 'react-native';
import Colors from '../../constants/Colors';

type JewelLine = { price_is_total?: boolean; gross?: string; net?: string };

export function PriceModeToggle({ line, onChange, testID, pieces }: { line: JewelLine; onChange: (p: Partial<JewelLine> & { price_mode_manual?: boolean }) => void; testID: string; pieces?: boolean }) {
  const opts: [boolean, string][] = pieces ? [[true, 'Total value (no ×)'], [false, 'Price × pieces']] : [[false, 'Price per piece'], [true, 'Total for the line']];   // pt.552 — gold / diamond lines
  return (
    <View style={styles.seg} testID={testID}>
      {opts.map(([v, label]) => {
        const on = !!line.price_is_total === v;
        return (
          <TouchableOpacity key={label} style={[styles.segBtn, on && styles.segOn]} onPress={() => onChange({ price_is_total: v, price_mode_manual: true })} testID={`${testID}-${v ? 'total' : 'unit'}`}>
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

/* pt.552 — Diamond Ornaments requests: each line picks its ornament type (gold, studded / diamond, silver, platinum, other → typed) */
export type OrnType = { key: string; label: string; words?: string[] };
type OrnLine = { ornament_type?: string; ornament_other?: string; ornament_manual?: boolean };
const GUESS_ORDER = ['platinum', 'silver', 'studded', 'gold'];
export const guessOrnament = (text: string, types: OrnType[]) => {
  const words = new Set((String(text || '').toLowerCase().match(/[a-z0-9]+/g) || []).flatMap((w) => (w.endsWith('s') ? [w, w.slice(0, -1)] : [w])));
  const of: Record<string, string[]> = Object.fromEntries(types.map((t) => [t.key, t.words || []]));
  return GUESS_ORDER.find((k) => (of[k] || []).some((w) => words.has(w))) || '';
};
export const ornamentMissing = (l: OrnLine) => !l.ornament_type || (l.ornament_type === 'other' && !String(l.ornament_other || '').trim());

export function OrnamentPick({ line, types, onChange, i }: { line: OrnLine; types: OrnType[]; onChange: (p: Partial<OrnLine>) => void; i: number }) {
  return (
    <View testID={`pr-line-ornament-${i}`}>
      <Text style={styles.miniLabel}>Ornament type</Text>
      <View style={styles.wrap}>
        {types.map((t) => {
          const on = line.ornament_type === t.key;
          return (
            <TouchableOpacity key={t.key} style={[styles.orn, on && styles.ornOn]} onPress={() => onChange({ ornament_type: t.key, ornament_manual: true })} testID={`pr-line-ornament-${i}-${t.key}`}>
              <Text style={[styles.ornTxt, on && { color: '#fff' }]}>{t.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
      {line.ornament_type === 'other' && (
        <TextInput style={[styles.input, { marginTop: 6 }]} value={line.ornament_other || ''} onChangeText={(v) => onChange({ ornament_other: v })} maxLength={60} placeholder="Type it, e.g. Polki, Precious" placeholderTextColor="#9CA3AF" testID={`pr-line-ornament-other-${i}`} />
      )}
      {ornamentMissing(line) && <Text style={styles.err} testID={`pr-line-ornament-missing-${i}`}>{line.ornament_type === 'other' ? 'Type the ornament type' : 'Pick the ornament type'}</Text>}
    </View>
  );
}

/* pt.552 — 'Company seal needed?' (starts at Yes) */
export function SealToggle({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  return (
    <View style={styles.sealRow} testID="pr-company-seal">
      <View style={{ flex: 1 }}>
        <Text style={styles.sealTitle}>Company seal needed?</Text>
        <SealPreview on={value} />
        <Text style={styles.sealSub} testID="pr-company-seal-hint">{value ? 'The round Nishka seal is stamped over the signature boxes on the PO.' : 'The PO prints without the seal.'}</Text>
      </View>
      <View style={styles.seg}>
        {([[true, 'Yes'], [false, 'No']] as [boolean, string][]).map(([v, label]) => (
          <TouchableOpacity key={label} style={[styles.segBtn, value === v && styles.segOn]} onPress={() => onChange(v)} testID={`pr-company-seal-${v ? 'yes' : 'no'}`}>
            <Text style={[styles.segTxt, value === v && { color: '#fff' }]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
}

/* pt.552 — tiny picture of the PO signature boxes, with the seal stamped bottom-right when it is on */
const SEAL = require('../../assets/images/company_seal_small.png');
function SealPreview({ on }: { on: boolean }) {
  return (
    <View style={styles.pv} testID="pr-company-seal-preview" accessibilityLabel={on ? 'PO with the company seal' : 'PO without the seal'}>
      {['Prepared', 'Checked', 'Approved'].map((l, i) => (
        <View key={l} style={[styles.pvCol, i > 0 && styles.pvSep]}>
          <Text style={styles.pvHead}>{l}</Text>
          <View style={styles.pvBody}><View style={styles.pvSig} /></View>
        </View>
      ))}
      {on ? <Image source={SEAL} style={styles.pvSeal} testID="pr-company-seal-preview-seal" /> : <Text style={styles.pvNo}>no seal</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  pv: { flexDirection: 'row', width: 138, height: 56, marginTop: 6, borderWidth: 1, borderColor: '#D1D5DB', borderRadius: 6, backgroundColor: '#fff', overflow: 'hidden' },
  pvCol: { flex: 1 },
  pvSep: { borderLeftWidth: 1, borderLeftColor: '#D1D5DB' },
  pvHead: { fontSize: 6.5, fontWeight: '800', color: '#6B7280', textAlign: 'center', backgroundColor: '#F3F4F6', borderBottomWidth: 1, borderBottomColor: '#D1D5DB', paddingVertical: 1 },
  pvBody: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  pvSig: { width: 26, height: 2, borderRadius: 1, backgroundColor: '#9CA3AF', transform: [{ rotate: '-6deg' }] },
  pvSeal: { position: 'absolute', right: 2, bottom: -3, width: 40, height: 40, opacity: 0.92, transform: [{ rotate: '-10deg' }] },
  pvNo: { position: 'absolute', right: 4, bottom: 2, fontSize: 7.5, fontWeight: '800', color: '#4B5563' },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  orn: { borderWidth: 1, borderColor: Colors.border, borderRadius: 14, paddingHorizontal: 10, paddingVertical: 5, backgroundColor: Colors.cardBackground },
  ornOn: { backgroundColor: '#8A6A12', borderColor: '#8A6A12' },
  ornTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  sealRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 10, padding: 10, borderRadius: 10, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  sealTitle: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  sealSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2, minHeight: 28 },
  seg: { flexDirection: 'row', alignSelf: 'flex-start', borderWidth: 1, borderColor: Colors.border, borderRadius: 9, padding: 2, backgroundColor: Colors.background },
  segBtn: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 7 },
  segOn: { backgroundColor: '#1F2937' },
  segTxt: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary },
  row: { flexDirection: 'row', gap: 8 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 3, marginTop: 6 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  err: { fontSize: 11, color: '#B91C1C', fontWeight: '700', marginTop: 4 },
});
