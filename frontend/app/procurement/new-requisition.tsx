/**
 * pt.276 — Raise a purchase requisition from the app (store managers).
 * Store auto-filled from the manager's stores, up to 5 lines, save as draft or
 * submit straight into the Store Head → Budget → Operations → Finance chain.
 */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Alert, Platform, KeyboardAvoidingView,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';

interface Line { description: string; qty: string; unit: string; price: string }
const MAX_LINES = 5;
const PRIORITIES: { key: string; label: string; color: string }[] = [
  { key: 'low', label: 'Low', color: '#64748B' }, { key: 'normal', label: 'Normal', color: '#0F6E9E' },
  { key: 'high', label: 'High', color: '#B45309' }, { key: 'urgent', label: 'Urgent', color: '#DC2626' },
];
const UNITS = ['pcs', 'box', 'roll', 'kg', 'set', 'pack', 'litre'];
const blankLine = (): Line => ({ description: '', qty: '1', unit: 'pcs', price: '' });
const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** DD/MM/YYYY → YYYY-MM-DD (null when blank, undefined when invalid) */
function toISO(ddmmyyyy: string): string | null | undefined {
  const s = ddmmyyyy.trim();
  if (!s) return null;
  const m = s.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/);
  if (!m) return undefined;
  const d = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  if (d.getFullYear() !== Number(m[3]) || d.getMonth() !== Number(m[2]) - 1 || d.getDate() !== Number(m[1])) return undefined;
  return `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`;
}

interface Hold { hold_id: string; branch: string; category: string; note: string; by_name?: string; at: string }

export default function NewRequisition() {
  const router = useRouter();
  // pt.279 — prefill when opened from Stock Turn ("Raise PR" on a slow / overstocked category)
  const params = useLocalSearchParams<Record<string, string>>();
  const stockReview = useMemo(() => (params.stock_category ? {
    category: String(params.stock_category), turn: Number(params.turn) || null, goal: Number(params.goal) || null, avg_stock: Number(params.avg_stock) || null,
    proposal: Number(params.proposal) || null, unit: params.unit || '', from: params.from || '', to: params.to || '', status: params.status || '',
  } : null), [params.stock_category]);
  const [holds, setHolds] = useState<Hold[]>([]);
  const [loading, setLoading] = useState(true);
  const [branches, setBranches] = useState<string[]>([]);
  const [branch, setBranch] = useState('');
  const [priority, setPriority] = useState('normal');
  const [neededBy, setNeededBy] = useState('');
  const [justification, setJustification] = useState(String(params.justification || ''));
  const [lines, setLines] = useState<Line[]>([params.line ? { ...blankLine(), description: String(params.line) } : blankLine()]);
  const [busy, setBusy] = useState<'draft' | 'submit' | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      try {
        const me = (await api.get('/procurement/me', { timeout: 20000 })).data;
        let list: string[] = [];
        if (me?.caps?.all_branches) {
          const lk = (await api.get('/procurement/lookups', { timeout: 20000 })).data;
          list = lk?.branches || [];
        } else {
          list = Array.from(new Set([me?.branch_id, ...(me?.assigned_branches || [])].filter(Boolean).map((b: string) => String(b).toUpperCase())));
        }
        setBranches(list);
        const want = String(params.branch || '').toUpperCase();
        setBranch(want && list.includes(want) ? want : list.length === 1 ? list[0] : (list.includes(String(me?.branch_id || '').toUpperCase()) ? String(me.branch_id).toUpperCase() : list[0] || ''));
      } catch { setError('Could not load your stores. Pull back and try again.'); }
      finally { setLoading(false); }
    })();
  }, []);

  useEffect(() => {
    if (!branch) { setHolds([]); return; }
    api.get(`/procurement/reorder-holds?branch=${encodeURIComponent(branch)}`, { timeout: 15000 }).then((r) => setHolds(r.data?.holds || [])).catch(() => setHolds([]));
  }, [branch]);
  const hitHolds = useMemo(() => {
    const texts = lines.map((l) => l.description.toUpperCase());
    return holds.filter((h) => (stockReview?.category || '').toUpperCase() === h.category || texts.some((t) => t.includes(h.category)));
  }, [holds, lines, stockReview]);

  const total = useMemo(() => lines.reduce((s, l) => s + (Number(l.qty) || 0) * (Number(l.price) || 0), 0), [lines]);
  const setLine = (i: number, patch: Partial<Line>) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const removeLine = (i: number) => setLines((ls) => (ls.length > 1 ? ls.filter((_, j) => j !== i) : ls));

  const validate = (): string => {
    if (!branch) return 'Choose the store this requisition is for.';
    const iso = toISO(neededBy);
    if (iso === undefined) return 'Needed-by date must be DD/MM/YYYY.';
    const filled = lines.filter((l) => l.description.trim());
    if (!filled.length) return 'Add at least one item.';
    for (const l of filled) {
      if (!(Number(l.qty) > 0)) return `Quantity for “${l.description.trim()}” must be more than 0.`;
      if (l.price !== '' && Number(l.price) < 0) return 'Estimated price cannot be negative.';
    }
    return '';
  };

  const save = useCallback(async (submit: boolean) => {
    const err = validate();
    if (err) { setError(err); return; }
    setError(''); setBusy(submit ? 'submit' : 'draft');
    try {
      const body = {
        branch, priority, needed_by: toISO(neededBy) || null, justification: justification.trim(), submit, stock_review: stockReview,
        lines: lines.filter((l) => l.description.trim()).map((l) => ({ description: l.description.trim(), qty: Number(l.qty), unit: l.unit || 'pcs', est_unit_price: Number(l.price) || 0 })),
      };
      const r = (await api.post('/procurement/requisitions', body, { timeout: 30000 })).data;
      const msg = submit
        ? `${r.number} submitted for Procurement review (${money(r.est_total)}). The approvers have been notified.`
        : `${r.number} saved as a draft. Submit it from the card or the portal when ready.`;
      if (Platform.OS === 'web') { window.alert(msg); router.back(); }
      else Alert.alert(submit ? 'Requisition submitted' : 'Draft saved', msg, [{ text: 'OK', onPress: () => router.back() }]);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not save the requisition. Please try again.');
    } finally { setBusy(null); }
  }, [branch, priority, neededBy, justification, lines, router]);

  return (
    <SafeAreaView style={styles.container} testID="pr-new-screen">
      <View style={styles.header}>
        <BackButton testID="pr-new-back" />
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>New requisition</Text>
          <Text style={styles.headerSub}>Requester → Store Head → Budget → Operations → Finance</Text>
        </View>
      </View>
      {loading ? <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View> : (
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
            <Text style={styles.label}>Store</Text>
            <View style={styles.chips}>
              {branches.map((b) => (
                <TouchableOpacity key={b} style={[styles.chip, branch === b && styles.chipOn]} onPress={() => setBranch(b)} testID={`pr-branch-${b}`}>
                  <Text style={[styles.chipTxt, branch === b && styles.chipTxtOn]}>{b}</Text>
                </TouchableOpacity>
              ))}
              {!branches.length && <Text style={styles.muted}>No store is linked to your account — ask HR to set your branch.</Text>}
            </View>

            {!!stockReview && (
              <View style={styles.reviewBox} testID="pr-stock-review">
                <Ionicons name="cube-outline" size={14} color="#1E40AF" />
                <Text style={styles.reviewTxt}>From Stock Turn · <Text style={{ fontWeight: '800' }}>{stockReview.category}</Text>{stockReview.status ? ` · ${stockReview.status}` : ''}{stockReview.turn != null ? ` · turn ${stockReview.turn.toFixed(2)}× vs goal ${stockReview.goal ?? '—'}×` : ''}</Text>
              </View>
            )}
            {hitHolds.length > 0 && (
              <View style={styles.holdBox} testID="pr-hold-warning">
                <Ionicons name="pause-circle" size={15} color="#92400E" />
                <View style={{ flex: 1 }}>
                  <Text style={styles.holdTitle}>Reorders on hold at {branch}</Text>
                  {hitHolds.map((h) => <Text key={h.hold_id} style={styles.holdTxt} testID={`pr-hold-${h.category}`}>• {h.category}{h.note ? ` — “${h.note}”` : ''} ({h.by_name || 'procurement'})</Text>)}
                  <Text style={styles.holdSub}>You can still submit; approvers will see this hold flagged on the requisition.</Text>
                </View>
              </View>
            )}
            {holds.length > 0 && !hitHolds.length && (
              <Text style={styles.holdHint} testID="pr-hold-hint">{holds.length} categor{holds.length === 1 ? 'y is' : 'ies are'} on reorder hold at {branch}: {holds.map((h) => h.category).join(', ')}</Text>
            )}

            <Text style={styles.label}>Priority</Text>
            <View style={styles.chips}>
              {PRIORITIES.map((p) => (
                <TouchableOpacity key={p.key} style={[styles.chip, priority === p.key && { backgroundColor: p.color, borderColor: p.color }]} onPress={() => setPriority(p.key)} testID={`pr-priority-${p.key}`}>
                  <Text style={[styles.chipTxt, priority === p.key && styles.chipTxtOn]}>{p.label}</Text>
                </TouchableOpacity>
              ))}
            </View>

            <Text style={styles.label}>Needed by <Text style={styles.optional}>(optional, DD/MM/YYYY)</Text></Text>
            <TextInput style={styles.input} value={neededBy} onChangeText={setNeededBy} placeholder="DD/MM/YYYY" placeholderTextColor="#9CA3AF" keyboardType="numbers-and-punctuation" testID="pr-needed-by" />

            <Text style={styles.label}>Items <Text style={styles.optional}>({lines.length}/{MAX_LINES})</Text></Text>
            {lines.map((l, i) => (
              <View key={i} style={styles.lineCard} testID={`pr-line-${i}`}>
                <View style={styles.lineHead}>
                  <Text style={styles.lineNo}>#{i + 1}</Text>
                  {lines.length > 1 && (
                    <TouchableOpacity onPress={() => removeLine(i)} testID={`pr-line-remove-${i}`} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}>
                      <Ionicons name="trash-outline" size={16} color="#DC2626" />
                    </TouchableOpacity>
                  )}
                </View>
                <TextInput style={styles.input} value={l.description} onChangeText={(v) => setLine(i, { description: v })} placeholder="What do you need? e.g. Gift boxes 10cm" placeholderTextColor="#9CA3AF" testID={`pr-line-desc-${i}`} />
                <View style={styles.lineRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.miniLabel}>Qty</Text>
                    <TextInput style={styles.input} value={l.qty} onChangeText={(v) => setLine(i, { qty: v.replace(/[^0-9.]/g, '') })} keyboardType="decimal-pad" testID={`pr-line-qty-${i}`} />
                  </View>
                  <View style={{ flex: 1.4 }}>
                    <Text style={styles.miniLabel}>Unit</Text>
                    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 4 }}>
                      {UNITS.map((u) => (
                        <TouchableOpacity key={u} style={[styles.unitChip, l.unit === u && styles.unitChipOn]} onPress={() => setLine(i, { unit: u })} testID={`pr-line-unit-${i}-${u}`}>
                          <Text style={[styles.unitTxt, l.unit === u && { color: '#fff' }]}>{u}</Text>
                        </TouchableOpacity>
                      ))}
                    </ScrollView>
                  </View>
                  <View style={{ flex: 1.2 }}>
                    <Text style={styles.miniLabel}>Est. price / unit</Text>
                    <TextInput style={styles.input} value={l.price} onChangeText={(v) => setLine(i, { price: v.replace(/[^0-9.]/g, '') })} placeholder="0.00" placeholderTextColor="#9CA3AF" keyboardType="decimal-pad" testID={`pr-line-price-${i}`} />
                  </View>
                </View>
                <Text style={styles.lineTotal}>{money((Number(l.qty) || 0) * (Number(l.price) || 0))}</Text>
              </View>
            ))}
            {lines.length < MAX_LINES && (
              <TouchableOpacity style={styles.addLine} onPress={() => setLines((ls) => [...ls, blankLine()])} testID="pr-add-line">
                <Ionicons name="add-circle-outline" size={16} color={Colors.primary} />
                <Text style={styles.addLineTxt}>Add another item</Text>
              </TouchableOpacity>
            )}

            <Text style={styles.label}>Why is this needed? <Text style={styles.optional}>(optional)</Text></Text>
            <TextInput style={[styles.input, { minHeight: 70, textAlignVertical: 'top' }]} multiline value={justification} onChangeText={setJustification} placeholder="Short justification for the approvers" placeholderTextColor="#9CA3AF" testID="pr-justification" />

            <View style={styles.totalRow}>
              <Text style={styles.totalLbl}>Estimated total</Text>
              <Text style={styles.totalVal} testID="pr-total">{money(total)}</Text>
            </View>
            {!!error && <View style={styles.errorBox} testID="pr-error"><Ionicons name="alert-circle" size={15} color="#B91C1C" /><Text style={styles.errorTxt}>{error}</Text></View>}
          </ScrollView>
          <View style={styles.footer}>
            <TouchableOpacity style={[styles.btnGhost, busy && { opacity: 0.6 }]} disabled={!!busy} onPress={() => save(false)} testID="pr-save-draft">
              {busy === 'draft' ? <ActivityIndicator size="small" color={Colors.primary} /> : <Text style={styles.btnGhostTxt}>Save as draft</Text>}
            </TouchableOpacity>
            <TouchableOpacity style={[styles.btnPrimary, busy && { opacity: 0.6 }]} disabled={!!busy} onPress={() => save(true)} testID="pr-submit">
              {busy === 'submit' ? <ActivityIndicator size="small" color="#fff" /> : (<><Ionicons name="send" size={14} color="#fff" /><Text style={styles.btnPrimaryTxt}>Submit for approval</Text></>)}
            </TouchableOpacity>
          </View>
        </KeyboardAvoidingView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  centerFill: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 14, marginBottom: 6 },
  optional: { textTransform: 'none', fontWeight: '600', letterSpacing: 0 },
  miniLabel: { fontSize: 10, fontWeight: '700', color: Colors.textSecondary, marginBottom: 3 },
  muted: { fontSize: 12, color: Colors.textSecondary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  chipTxtOn: { color: '#fff' },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary },
  lineCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 10, marginBottom: 8, gap: 7 },
  lineHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  lineNo: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary },
  lineRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' },
  unitChip: { paddingHorizontal: 8, paddingVertical: 8, borderRadius: 8, borderWidth: 1, borderColor: Colors.border },
  unitChipOn: { backgroundColor: '#0F6E9E', borderColor: '#0F6E9E' },
  unitTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textPrimary },
  lineTotal: { alignSelf: 'flex-end', fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary, fontVariant: ['tabular-nums'] },
  addLine: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 8 },
  addLineTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primary },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: Colors.border },
  totalLbl: { fontSize: 12.5, color: Colors.textSecondary, fontWeight: '600' },
  totalVal: { fontSize: 18, fontWeight: '900', color: Colors.textPrimary, fontVariant: ['tabular-nums'] },
  errorBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, marginTop: 12 },
  reviewBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#EFF6FF', borderRadius: 10, padding: 9, marginTop: 12 },
  reviewTxt: { flex: 1, fontSize: 12, color: '#1E40AF' },
  holdBox: { flexDirection: 'row', alignItems: 'flex-start', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 10, padding: 10, marginTop: 10 },
  holdTitle: { fontSize: 12.5, fontWeight: '800', color: '#92400E' },
  holdTxt: { fontSize: 12, color: '#78350F', marginTop: 2 },
  holdSub: { fontSize: 11, color: '#A16207', marginTop: 4 },
  holdHint: { fontSize: 11, color: '#A16207', marginTop: 8 },
  errorTxt: { flex: 1, fontSize: 12.5, color: '#B91C1C', fontWeight: '600' },
  footer: { flexDirection: 'row', gap: 10, padding: 12, borderTopWidth: 1, borderTopColor: Colors.border, backgroundColor: Colors.cardBackground },
  btnGhost: { flex: 1, borderRadius: 12, borderWidth: 1, borderColor: Colors.primary, paddingVertical: 12, alignItems: 'center', justifyContent: 'center' },
  btnGhostTxt: { fontSize: 13.5, fontWeight: '800', color: Colors.primary },
  btnPrimary: { flex: 1.4, flexDirection: 'row', gap: 6, borderRadius: 12, backgroundColor: Colors.primary, paddingVertical: 12, alignItems: 'center', justifyContent: 'center' },
  btnPrimaryTxt: { fontSize: 13.5, fontWeight: '800', color: '#fff' },
});
