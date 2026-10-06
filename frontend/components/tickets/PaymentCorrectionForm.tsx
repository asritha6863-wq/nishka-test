/** pt.329 — JewelStep payment-mode correction (ITH017): structured form on the New Ticket page + live "who approves" hint. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DateInput } from '../DateInput';

export interface PaymentCorrectionValue { invoice_no: string; invoice_date: string; amount: string; wrong_mode: string; correct_mode: string; reason: string }
export const emptyPaymentCorrection = (): PaymentCorrectionValue => ({ invoice_no: '', invoice_date: new Date().toISOString().slice(0, 10), amount: '', wrong_mode: '', correct_mode: '', reason: '' });
export const paymentCorrectionMissing = (v: PaymentCorrectionValue): string[] => {
  const m: string[] = [];
  if (!v.invoice_no.trim()) m.push('Invoice number');
  if (!v.invoice_date) m.push('Invoice date');
  if (!(Number(v.amount) > 0)) m.push('Amount');
  if (!v.wrong_mode) m.push('Recorded payment mode');
  if (!v.correct_mode) m.push('Correct payment mode');
  if (v.wrong_mode && v.wrong_mode === v.correct_mode) m.push('Different correct mode');
  return m;
};

const AMBER = '#92400E';

function ModeChips({ label, value, onPick, modes, exclude, testID }: { label: string; value: string; onPick: (m: string) => void; modes: string[]; exclude?: string; testID: string }) {
  return (
    <View style={{ marginBottom: 12 }}>
      <Text style={styles.label}>{label} *</Text>
      <View style={styles.chips}>
        {modes.map((m) => {
          const on = value === m; const off = exclude === m;
          return (
            <TouchableOpacity key={m} style={[styles.chip, on && styles.chipOn, off && { opacity: 0.35 }]} disabled={off} onPress={() => onPick(m)} testID={`${testID}-${m.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}>
              <Text style={[styles.chipTxt, on && styles.chipTxtOn]}>{m}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
}

export function PaymentCorrectionForm({ value, onChange, storeId }: { value: PaymentCorrectionValue; onChange: (v: PaymentCorrectionValue) => void; storeId: string }) {
  const [opts, setOpts] = useState<any>(null);
  const [preview, setPreview] = useState<any>(null);
  const [previewErr, setPreviewErr] = useState('');
  useEffect(() => { api.get('/payment-corrections/options').then((r) => setOpts(r.data)).catch(() => setOpts({ modes: ['Cash', 'Card', 'Tabby', 'Bank transfer', 'Other'] })); }, []);
  useEffect(() => {
    if (!storeId || !value.invoice_date) { setPreview(null); return; }
    let live = true;
    api.post('/payment-corrections/preview', { store_id: storeId, invoice_date: value.invoice_date })
      .then((r) => { if (live) { setPreview(r.data); setPreviewErr(''); } })
      .catch((e) => { if (live) { setPreview(null); setPreviewErr(e?.response?.data?.detail || ''); } });
    return () => { live = false; };
  }, [storeId, value.invoice_date]);
  const set = (k: keyof PaymentCorrectionValue, v: string) => onChange({ ...value, [k]: v });
  const modes: string[] = opts?.modes || [];
  return (
    <View style={styles.card} testID="pm-form">
      <View style={styles.head}>
        <Ionicons name="card-outline" size={16} color={AMBER} />
        <Text style={styles.title}>Payment-mode correction</Text>
      </View>
      <Text style={styles.hint}>The cashier recorded the wrong payment mode in JewelStep. {opts?.owner?.name ? `${String(opts.owner.name).split(' ')[0]} (IT)` : 'IT'} is the only person who corrects it — after the approval below.</Text>
      <View style={styles.row2}>
        <View style={{ flex: 1 }}>
          <Text style={styles.label}>Invoice / bill no. *</Text>
          <TextInput style={styles.input} value={value.invoice_no} onChangeText={(t) => set('invoice_no', t)} placeholder="e.g. INV-24518" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" testID="pm-invoice-no" />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.label}>Invoice date *</Text>
          <DateInput value={value.invoice_date} onChangeISO={(iso) => set('invoice_date', iso)} style={styles.input} testID="pm-invoice-date" />
        </View>
      </View>
      <View style={{ marginBottom: 12 }}>
        <Text style={styles.label}>Invoice amount (AED) *</Text>
        <TextInput style={styles.input} value={value.amount} onChangeText={(t) => set('amount', t.replace(/[^0-9.]/g, ''))} keyboardType="decimal-pad" placeholder="e.g. 12500" placeholderTextColor={Colors.textDisabled} testID="pm-amount" />
      </View>
      {!opts ? <ActivityIndicator color={AMBER} /> : (
        <>
          <ModeChips label="Recorded as (wrong)" value={value.wrong_mode} onPick={(m) => set('wrong_mode', m)} modes={modes} exclude={value.correct_mode} testID="pm-wrong" />
          <ModeChips label="Should be (correct)" value={value.correct_mode} onPick={(m) => set('correct_mode', m)} modes={modes} exclude={value.wrong_mode} testID="pm-correct" />
        </>
      )}
      <Text style={styles.label}>Why did it happen? (optional)</Text>
      <TextInput style={[styles.input, { minHeight: 60 }]} value={value.reason} onChangeText={(t) => set('reason', t)} placeholder="e.g. customer paid by card after the bill was closed as cash" placeholderTextColor={Colors.textDisabled} multiline testID="pm-reason" />
      {preview && (
        <View style={[styles.approver, preview.late && { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' }]} testID="pm-approver-hint">
          <Ionicons name={preview.late ? 'warning-outline' : 'shield-checkmark-outline'} size={14} color={preview.late ? '#B91C1C' : AMBER} />
          <Text style={[styles.approverTxt, preview.late && { color: '#B91C1C' }]}>{preview.approval_rule}. Then only {String(preview.owner?.name || 'IT').split(' ')[0]} corrects it in JewelStep.</Text>
        </View>
      )}
      {!!previewErr && <Text style={[styles.hint, { color: '#B91C1C' }]} testID="pm-approver-error">{previewErr}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 14, marginBottom: 20 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 4 },
  title: { fontSize: 14, fontWeight: '800', color: AMBER },
  hint: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, marginBottom: 12 },
  row2: { flexDirection: 'row', gap: 10, marginBottom: 12 },
  label: { fontSize: 12, fontWeight: '700', color: Colors.textPrimary, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: '#E5E7EB', backgroundColor: '#fff' },
  chipOn: { backgroundColor: AMBER, borderColor: AMBER },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  chipTxtOn: { color: '#fff' },
  approver: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, marginTop: 12, padding: 10, borderRadius: 8, borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#fff' },
  approverTxt: { flex: 1, fontSize: 12, color: AMBER, lineHeight: 17, fontWeight: '600' },
});
