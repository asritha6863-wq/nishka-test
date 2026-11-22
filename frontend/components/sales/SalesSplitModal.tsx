import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { Colors } from '../../constants/Colors';
import { showAlert } from '../../utils/dialog';

// pt.576 — split a store's monthly sales target across its sellers in one tap (AI + last 3 / 6 months).
type Seller = { name: string; monthly: number[]; avg_sales: number; active_months: number; starter: boolean;
  suggested: number; share_pct: number; reason: string; current_target: number };
type Split = { store_target: number; total: number; source: string; note: string; sellers: Seller[];
  history_months: { year: number; month: number }[] };
type Props = { visible: boolean; branch: string; year: number; month: number; sellers: string[]; assignedBy: string;
  monthLabel: string; onClose: () => void; onSaved: () => void };

const fmt = (n: number) => new Intl.NumberFormat('en-AE', { maximumFractionDigits: 0 }).format(n || 0);
const num = (v: string) => parseFloat(String(v).replace(/[^0-9.]/g, '')) || 0;

function MonthsToggle({ months, onPick }: { months: number; onPick: (m: number) => void }) {
  return (
    <View style={s.toggle}>
      {[3, 6].map((m) => (
        <TouchableOpacity key={m} onPress={() => onPick(m)} style={[s.toggleBtn, months === m && s.toggleOn]} testID={`split-months-${m}`}>
          <Text style={[s.toggleTxt, months === m && s.toggleTxtOn]}>Last {m} months</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const digits = (v: string) => v.replace(/[^0-9]/g, '');
const shown = (v: string) => (v === '' ? '' : fmt(num(v)));

function SellerRow({ r, value, target, onChange }: { r: Seller; value: string; target: number; onChange: (v: string) => void }) {
  const id = r.name.replace(/\s+/g, '-');
  const pct = target > 0 ? Math.round((num(value) * 1000) / target) / 10 : 0;
  return (
    <View style={s.row} testID={`split-row-${id}`}>
      <View style={{ flex: 1 }}>
        <Text style={s.name} numberOfLines={1}>{r.name}</Text>
        <Text style={s.meta} numberOfLines={1}>
          {r.starter ? 'Starter share · no sales in this period' : `Avg AED ${fmt(r.avg_sales)} · ${r.active_months} month${r.active_months === 1 ? '' : 's'}`}
          {r.current_target > 0 ? ` · now ${fmt(r.current_target)}` : ''}
        </Text>
        <Text style={s.reason} numberOfLines={2} testID={`split-reason-${id}`}>{r.reason}</Text>
      </View>
      <View style={{ alignItems: 'flex-end', gap: 2 }}>
        <TextInput style={s.input} value={shown(value)} keyboardType="numeric" inputMode="numeric"
          onChangeText={(v) => onChange(digits(v))} testID={`split-input-${id}`} />
        <Text style={s.meta} testID={`split-share-${id}`}>{pct}%</Text>
      </View>
    </View>
  );
}

export function SalesSplitModal({ visible, branch, year, month, sellers, assignedBy, monthLabel, onClose, onSaved }: Props) {
  const [months, setMonths] = useState(3);
  const [data, setData] = useState<Split | null>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [total, setTotal] = useState('');
  const [busy, setBusy] = useState<'load' | 'save' | null>(null);
  const [err, setErr] = useState('');

  const load = useCallback(async (m: number, override?: number) => {
    setBusy('load'); setErr('');
    try {
      const r = await api.post('/sales-dashboard/targets/sales-split',
        { branch, year, month, months: m, sellers, ai: true, ...(override ? { total: override } : {}) }, { timeout: 120000 });
      setData(r.data);
      setTotal(String(Math.round(r.data.total || 0)));
      setVals(Object.fromEntries((r.data.sellers || []).map((x: Seller) => [x.name, String(Math.round(x.suggested))])));
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Could not work out the split — please try again');
    } finally { setBusy(null); }
  }, [branch, year, month, sellers]);

  useEffect(() => { if (visible && branch) { setData(null); load(months); } }, [visible, branch]); // eslint-disable-line react-hooks/exhaustive-deps

  const pick = (m: number) => { setMonths(m); load(m, num(total) || undefined); };
  const sum = Object.values(vals).reduce((a, v) => a + num(v), 0);
  const target = num(total);
  const off = Math.round(sum - target);
  const locked = !!data?.store_target;
  const canSave = !busy && !!data?.sellers?.length && target > 0 && off === 0;

  const save = async () => {
    setBusy('save'); setErr('');
    try {
      const payload = (data?.sellers || []).map((x) => ({ employee_name: x.name, branch, month, year, target_amount: num(vals[x.name] || '0') }));
      const r = await api.post(`/sales-dashboard/targets/employee/bulk?assigned_by=${encodeURIComponent(assignedBy)}`, payload);
      const skipped = (r.data?.skipped_count || 0);
      showAlert('Sales targets saved', `${r.data?.updated || 0} seller${r.data?.updated === 1 ? '' : 's'} updated for ${monthLabel}.` +
        (skipped ? `\n${skipped} row(s) were not saved (outside your stores or the month is closed).` : '') + '\nIncentives still follow the GP targets.');
      onSaved();
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Save failed — please try again');
    } finally { setBusy(null); }
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={s.backdrop}>
        <View style={s.sheet} testID="sales-split-modal">
          <View style={s.head}>
            <Ionicons name="sparkles" size={18} color={Colors.primary} />
            <Text style={s.title} numberOfLines={1}>Split {branch} sales target · {monthLabel}</Text>
            <TouchableOpacity onPress={onClose} hitSlop={10} testID="split-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <MonthsToggle months={months} onPick={pick} />
          <View style={s.totalLine}>
            <Text style={s.totalLbl}>Store sales target (AED)</Text>
            <TextInput style={[s.totalInput, locked && s.totalLocked]} value={shown(total)} keyboardType="numeric" inputMode="numeric" editable={!locked}
              onChangeText={(v) => setTotal(digits(v))} testID="split-total-input" />
            <TouchableOpacity onPress={() => load(months, num(total) || undefined)} style={s.resplit} disabled={!!busy} testID="split-resplit">
              <Ionicons name="refresh" size={14} color={Colors.primary} />
            </TouchableOpacity>
          </View>
          {data && !data.store_target && <Text style={s.warn} testID="split-no-store-target">No store sales target is set for {monthLabel} — type the total above and tap refresh.</Text>}
          {data?.note ? <Text style={s.warn} testID="split-note">{data.note}</Text> : null}
          {err ? <Text style={s.error} testID="split-error">{err}</Text> : null}
          {busy === 'load' ? (
            <View style={s.loading} testID="split-loading"><ActivityIndicator color={Colors.primary} /><Text style={s.meta}>Working out each seller's share from the last {months} months…</Text></View>
          ) : (
            <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: 8, paddingBottom: 8 }}>
              {data?.source === 'ai' && <Text style={s.badge} testID="split-source-ai">AI suggestion · based on each seller's last {months} months</Text>}
              {(data?.sellers || []).map((r) => (
                <SellerRow key={r.name} r={r} value={vals[r.name] ?? ''} target={target} onChange={(v) => setVals((p) => ({ ...p, [r.name]: v }))} />
              ))}
            </ScrollView>
          )}
          {data && off !== 0 && busy !== 'load' ? (
            <Text style={s.warn} testID="split-mismatch">Adjust the sellers so they add up to AED {fmt(target)} before saving.</Text>
          ) : null}
          <View style={s.foot}>
            <Text style={[s.sum, off !== 0 && { color: '#B45309' }]} testID="split-sum">
              Total AED {fmt(sum)}{off !== 0 ? ` (${off > 0 ? '+' : ''}${fmt(off)} vs store)` : ' = store target'}
            </Text>
            <TouchableOpacity onPress={save} disabled={!canSave} style={[s.save, !canSave && { opacity: 0.5 }]} testID="split-save">
              {busy === 'save' ? <ActivityIndicator color="#fff" /> : <Text style={s.saveTxt}>Save sales targets</Text>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: Colors.overlay, justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, gap: 10, maxHeight: '92%', width: '100%', maxWidth: 720, alignSelf: 'center' },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  toggle: { flexDirection: 'row', gap: 8 },
  toggleBtn: { flex: 1, paddingVertical: 8, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, alignItems: 'center' },
  toggleOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  toggleTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  toggleTxtOn: { color: '#fff' },
  totalLine: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  totalLbl: { fontSize: 12, color: Colors.textSecondary, fontWeight: '700' },
  totalInput: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 6, fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  totalLocked: { backgroundColor: Colors.background, color: Colors.textSecondary },
  resplit: { padding: 8, borderRadius: 10, borderWidth: 1, borderColor: Colors.border },
  warn: { fontSize: 12, color: '#92400E', backgroundColor: '#FFFBEB', padding: 8, borderRadius: 8 },
  error: { fontSize: 12, color: '#B91C1C', backgroundColor: '#FEF2F2', padding: 8, borderRadius: 8 },
  loading: { alignItems: 'center', gap: 8, paddingVertical: 30 },
  badge: { fontSize: 11, fontWeight: '700', color: Colors.primary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 10, borderRadius: 12, backgroundColor: Colors.background },
  name: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11, color: Colors.textSecondary },
  reason: { fontSize: 11, color: Colors.textPrimary, fontStyle: 'italic', marginTop: 2 },
  input: { width: 110, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 8, paddingVertical: 6, textAlign: 'right', fontWeight: '800', backgroundColor: '#fff', color: Colors.textPrimary },
  foot: { flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: Colors.border, paddingTop: 10 },
  sum: { flex: 1, fontSize: 12, fontWeight: '800', color: '#047857' },
  save: { backgroundColor: Colors.primary, paddingHorizontal: 18, paddingVertical: 12, borderRadius: 999, minWidth: 150, alignItems: 'center' },
  saveTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
});
