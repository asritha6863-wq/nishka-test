/** pt.544 — purchase-request currency, the rate frozen on this request, VAT on / off and the payment condition.
 *  pt.545 — local purchases in AED, imports (India too) in USD only — no INR. */
import React, { useEffect } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { DhText } from '../Dirham';

export type FxState = { currency: string; rate: string; keep: number | null; keepTyped: string; vat: boolean; cond: string };
export type FxLookups = { currencies?: string[]; fx_per_aed?: Record<string, number>; fx_text?: Record<string, string>; payment_conditions?: string[]; vat_pct?: number; weight_categories?: string[] };

const NAMES: Record<string, string> = { AED: 'Local purchase', USD: 'Import' };
export const FX_DEFAULT: FxState = { currency: 'AED', rate: '', keep: null, keepTyped: '', vat: true, cond: '' };
/* Typed the way Travel shows it: 1 USD = ? AED. Stored as units per 1 AED. */
export const rateInput = (cur: string, perAed?: number | null) => (!perAed ? '' : cur === 'USD' ? (1 / perAed).toFixed(4) : String(perAed));
export const perAedFrom = (cur: string, typed: string) => { const v = Number(typed || 0); if (!(v > 0)) return 0; return cur === 'USD' ? 1 / v : v; };
export const perAedOf = (f: FxState) => (f.currency === 'AED' ? 1 : f.keep && f.rate === f.keepTyped ? f.keep : perAedFrom(f.currency, f.rate));
export const toAed = (amount: number, cur: string, perAed: number) => (cur === 'AED' ? amount : perAed > 0 ? amount / perAed : 0);
export const fxMoney = (n: number, cur = 'AED') => `${cur} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function CurrencyBlock({ value, onChange, lk, total }: { value: FxState; onChange: (v: FxState) => void; lk: FxLookups; total: number }) {
  const cur = value.currency;
  const pick = (c: string) => {
    const per = c === 'AED' ? null : (lk.fx_per_aed || {})[c] || null;
    const typed = c === 'AED' ? '' : rateInput(c, per);
    onChange({ ...value, currency: c, rate: typed, keep: per, keepTyped: typed, vat: c === 'AED' });
  };
  // lookups still loading when Import was picked → fill the company rate once it arrives (never over a typed rate)
  const companyPer = cur !== 'AED' ? (lk.fx_per_aed || {})[cur] : null;
  useEffect(() => {
    if (companyPer && !value.rate) onChange({ ...value, rate: rateInput(cur, companyPer), keep: companyPer, keepTyped: rateInput(cur, companyPer) });
  }, [companyPer]); // eslint-disable-line react-hooks/exhaustive-deps
  const company = cur !== 'AED' ? (lk.fx_text || {})[cur] : '';
  const picks = lk.payment_conditions || [];
  return (
    <View style={styles.box} testID="pr-currency-card">
      <Text style={styles.miniLabel}>Local or import</Text>
      <View style={styles.chips}>
        {(lk.currencies || ['AED', 'USD']).map((c) => (
          <TouchableOpacity key={c} style={[styles.chip, cur === c && styles.chipOn]} onPress={() => pick(c)} testID={`pr-currency-${c}`}>
            <Text style={[styles.chipTxt, cur === c && { color: '#fff' }]}>{NAMES[c] || c} · </Text>
            <DhText text={c} style={[styles.chipTxt, cur === c && { color: '#fff' }]} />
          </TouchableOpacity>
        ))}
      </View>
      <Text style={styles.hint}>Local purchases are in AED. Imports — India included — are in US Dollars only.</Text>
      {cur !== 'AED' && (
        <>
          <Text style={styles.miniLabel}>1 US Dollar = ? Dirham</Text>
          <TextInput style={styles.input} value={value.rate} onChangeText={(v) => onChange({ ...value, rate: v.replace(/[^0-9.]/g, '') })} keyboardType="decimal-pad" placeholder="Rate" placeholderTextColor="#9CA3AF" testID="pr-fx-rate" />
          {company ? <DhText style={styles.hint} text={`Company rate ${company} — change it for this request only`} testID="pr-fx-company" /> : <Text style={styles.hint}>No company rate set yet — type the rate</Text>}
          <View style={styles.aedRow} testID="pr-fx-aed-value">
            <Text style={styles.aedLbl}>AED value (approval limits & budgets)</Text>
            <DhText style={styles.aedVal} text={fxMoney(toAed(total, cur, perAedOf(value)))} />
          </View>
        </>
      )}
      <TouchableOpacity style={styles.vatRow} onPress={() => onChange({ ...value, vat: !value.vat })} testID="pr-vat-applies" accessibilityRole="checkbox" accessibilityState={{ checked: value.vat }} aria-checked={value.vat}>
        <Ionicons name={value.vat ? 'checkbox' : 'square-outline'} size={20} color={value.vat ? Colors.primary : Colors.textSecondary} />
        <View style={{ flex: 1 }}>
          <Text style={styles.vatTitle}>Add VAT ({lk.vat_pct ?? 5}%) on the quotation and PO</Text>
          <Text style={styles.hint}>{cur === 'AED' ? 'Normal for local purchases.' : 'Usually off for imports — VAT is paid at customs instead.'}</Text>
        </View>
      </TouchableOpacity>
      <Text style={styles.miniLabel}>Payment condition (printed on the PO)</Text>
      <View style={styles.chips}>
        {picks.map((p, i) => (
          <TouchableOpacity key={p} style={[styles.chipSm, value.cond === p && styles.chipSmOn]} onPress={() => onChange({ ...value, cond: value.cond === p ? '' : p })} testID={`pr-paycond-${i}`}>
            <Text style={[styles.chipSmTxt, value.cond === p && { color: '#fff' }]}>{p}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <TextInput style={[styles.input, { marginTop: 6 }]} value={value.cond} onChangeText={(v) => onChange({ ...value, cond: v })} placeholder="Or type your own, e.g. 30% advance, balance in 60 days" placeholderTextColor="#9CA3AF" testID="pr-payment-condition" />
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, gap: 2 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 4, marginTop: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 11, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.background },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  chipSm: { paddingHorizontal: 9, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.background },
  chipSmOn: { backgroundColor: '#1F2937', borderColor: '#1F2937' },
  chipSmTxt: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  hint: { fontSize: 10.5, color: Colors.textSecondary, marginTop: 3, lineHeight: 14 },
  aedRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: Colors.background, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, marginTop: 8 },
  aedLbl: { fontSize: 11, color: Colors.textSecondary, flex: 1 },
  aedVal: { fontSize: 14, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  vatRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, marginTop: 10 },
  vatTitle: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
});
