/**
 * pt.647 — add or edit a subscription on the phone (the same fields and rules as the Procurement portal):
 * what it is, the company it is paid to, how often and how much, the bill day, how the bill is raised.
 * /procurement/subscription-form        → new
 * /procurement/subscription-form?id=…   → edit
 */
import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Platform, KeyboardAvoidingView } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { SearchableDropdown } from '../../components/SearchableDropdown';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

interface Form {
  name: string; supplier_id: string | null; supplier_name: string; amount: string; vat: string; currency: string; category_id: string; branch: string; for_department: string;
  bill_day: number; mode: string; frequency: string; on_invoice: string; first_month: string; owner_id: string; paid_by: string; notes: string;
}
type Opt = { key: string; icon: any; title: string; text: string };

const FREQ: [string, string, string][] = [['monthly', 'Monthly', 'every month'], ['quarterly', 'Every 3 months', 'every 3 months'], ['yearly', 'Yearly', 'every year']];
const MODES: Opt[] = [
  { key: 'tap', icon: 'finger-print-outline', title: 'One tap', text: 'On the bill day the person responsible gets a reminder and raises the bill with one tap.' },
  { key: 'auto', icon: 'repeat-outline', title: 'By itself', text: 'On the bill day the bill is created and sent for approval. The person responsible is told.' },
];
const ON_INVOICE: Opt[] = [
  { key: 'wait', icon: 'file-tray-outline', title: 'Keep it for the bill', text: 'A forwarded invoice waits and attaches itself as soon as the bill is raised.' },
  { key: 'raise', icon: 'flash-outline', title: 'Raise the bill now', text: 'A forwarded invoice raises the bill for approval straight away and is attached to it.' },
];
const monthsFrom = (iso: string, n: number) => {
  const [y, m] = iso.split('-').map(Number);
  return Array.from({ length: n }, (_, i) => { const d = new Date(Date.UTC(y, m - 1 + i, 1)); return { value: d.toISOString().slice(0, 7), label: d.toLocaleString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }) }; });
};

function Chips({ items, value, onPick, testID }: { items: [string, string][]; value: string; onPick: (k: string) => void; testID: string }) {
  return (
    <View style={styles.chips}>
      {items.map(([k, label]) => (
        <TouchableOpacity key={k} style={[styles.chip, value === k && styles.chipOn]} onPress={() => onPick(k)} testID={`${testID}-${k}`}>
          <Text style={[styles.chipTxt, value === k && { color: '#fff' }]}>{label}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

function OptionCards({ items, value, onPick, testID }: { items: Opt[]; value: string; onPick: (k: string) => void; testID: string }) {
  return (
    <View style={{ gap: 8 }}>
      {items.map((m) => (
        <TouchableOpacity key={m.key} style={[styles.opt, value === m.key && styles.optOn]} onPress={() => onPick(m.key)} testID={`${testID}-${m.key}`}>
          <Ionicons name={m.icon} size={18} color={value === m.key ? '#0F766E' : '#94A3B8'} />
          <View style={{ flex: 1 }}><Text style={styles.optTitle}>{m.title}</Text><Text style={styles.optTxt}>{m.text}</Text></View>
          <Ionicons name={value === m.key ? 'radio-button-on' : 'radio-button-off'} size={18} color={value === m.key ? '#0F766E' : '#CBD5E1'} />
        </TouchableOpacity>
      ))}
    </View>
  );
}

export default function SubscriptionFormScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [lk, setLk] = useState<any>(null);
  const [suppliers, setSuppliers] = useState<{ supplier_id: string; name: string }[]>([]);
  const [meta, setMeta] = useState<{ month: string; can_manage_all: boolean; number?: string } | null>(null);
  const [f, setF] = useState<Form | null>(null);
  const [sellerOpen, setSellerOpen] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Form>) => setF((x) => (x ? { ...x, ...patch } : x));

  useEffect(() => {
    (async () => {
      try {
        const [l, s] = await Promise.all([api.get('/procurement/lookups', { timeout: 25000 }), api.get('/procurement/subscriptions', { params: { include_ended: true }, timeout: 25000 })]);
        const row = id ? (s.data.subscriptions || []).find((x: any) => x.sub_id === id) : null;
        if (id && !row) { setErr('This subscription was not found.'); return; }
        if (row && (!row.can_edit || row.ended_at)) { setErr(row.ended_at ? 'This subscription has ended — re-open it in the Procurement portal first.' : 'Only the person responsible, Procurement or Finance can change this subscription.'); return; }
        setLk(l.data); setMeta({ month: s.data.month, can_manage_all: !!s.data.can_manage_all, number: row?.number });
        setF(row ? { name: row.name, supplier_id: row.supplier_id || null, supplier_name: row.supplier_name || '', amount: String(row.amount_incl_vat ?? ''), vat: row.vat_amount == null ? '' : String(row.vat_amount),
          currency: row.currency || 'AED', category_id: row.category_id || 'services', branch: row.branch || '', for_department: row.for_department || '', bill_day: row.bill_day || 1, mode: row.mode || 'tap',
          frequency: row.frequency || 'monthly', on_invoice: row.on_invoice || 'wait', first_month: row.first_month || '', owner_id: row.owner?.employee_id || '', paid_by: row.paid_by || '', notes: row.notes || '' }
          : { name: '', supplier_id: null, supplier_name: '', amount: '', vat: '', currency: 'AED', category_id: 'services', branch: String(user?.branch_id || l.data.ho_branch || 'HO').toUpperCase(), for_department: '',
            bill_day: 1, mode: 'tap', frequency: 'monthly', on_invoice: 'wait', first_month: '', owner_id: String(user?.employee_id || ''), paid_by: '', notes: '' });
      } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not open the form'); }
    })();
    api.get('/procurement/suppliers', { timeout: 25000 }).then((r) => setSuppliers((r.data.suppliers || []).filter((x: any) => x.is_active !== false))).catch(() => {});
  }, [id, user?.branch_id, user?.employee_id]);

  const every = (FREQ.find((x) => x[0] === f?.frequency) || FREQ[0])[2];
  const months = useMemo(() => {
    if (!meta || !f) return [];
    const list = monthsFrom(meta.month, f.frequency === 'monthly' ? 3 : 12);
    if (f.first_month && !list.some((x) => x.value === f.first_month)) list.unshift(monthsFrom(f.first_month, 1)[0]);
    return id ? list : [{ value: '', label: 'This month if the bill day is still ahead, else next month' }, ...list];
  }, [meta, f?.frequency, f?.first_month, id]);   // eslint-disable-line react-hooks/exhaustive-deps
  const sellerHits = useMemo(() => {
    const q = (f?.supplier_name || '').trim().toLowerCase();
    return !sellerOpen || q.length < 2 || f?.supplier_id ? [] : suppliers.filter((x) => x.name.toLowerCase().includes(q)).slice(0, 5);
  }, [suppliers, f?.supplier_name, f?.supplier_id, sellerOpen]);

  const save = async () => {
    if (!f) return;
    if (f.name.trim().length < 2) { setErr('What is the subscription? Type its name, e.g. Canva Pro'); return; }
    if (!(Number(f.amount) > 0)) { setErr(`Type the amount paid ${every}`); return; }
    setBusy(true); setErr('');
    const body = { name: f.name, supplier_id: f.supplier_id, supplier_name: f.supplier_name, amount_incl_vat: Number(f.amount), vat_amount: f.vat === '' ? null : Number(f.vat), currency: f.currency, category_id: f.category_id,
      branch: f.branch, for_department: f.for_department, bill_day: f.bill_day, mode: f.mode, frequency: f.frequency, on_invoice: f.on_invoice, first_month: f.first_month || null, owner_id: f.owner_id || null,
      paid_by: f.paid_by, notes: f.notes };
    try {
      if (id) await api.put(`/procurement/subscriptions/${id}`, body, { timeout: 30000 }); else await api.post('/procurement/subscriptions', body, { timeout: 30000 });
      router.back();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); setBusy(false); }
  };

  const users: any[] = lk?.users || [];
  const ownerName = users.find((u) => u.employee_id === f?.owner_id)?.name || user?.name || '';
  return (
    <SafeAreaView style={styles.container} testID="subscription-form-screen">
      <View style={styles.header}>
        <BackButton testID="sub-form-back" />
        <View style={{ flex: 1 }}><Text style={styles.headerTitle}>{id ? 'Edit subscription' : 'New subscription'}</Text>{!!meta?.number && <Text style={styles.headerSub}>{meta.number}</Text>}</View>
      </View>
      {!f ? (err ? <Text style={styles.err} testID="sub-form-error">{err}</Text> : <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />) : (
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
            <Text style={styles.label}>What is it?</Text>
            <TextInput style={styles.input} value={f.name} onChangeText={(v) => set({ name: v })} placeholder="e.g. Canva Pro, ChatGPT Plus, Zoom" placeholderTextColor="#9CA3AF" testID="sub-form-name" />

            <Text style={styles.label}>Paid to</Text>
            <TextInput style={styles.input} value={f.supplier_name} onChangeText={(v) => { set({ supplier_name: v, supplier_id: null }); setSellerOpen(true); }} onFocus={() => setSellerOpen(true)}
              placeholder="The company on the invoice" placeholderTextColor="#9CA3AF" testID="sub-form-seller" />
            {sellerHits.map((x) => (
              <TouchableOpacity key={x.supplier_id} style={styles.hit} onPress={() => { set({ supplier_name: x.name, supplier_id: x.supplier_id }); setSellerOpen(false); }} testID={`sub-form-seller-hit-${x.supplier_id}`}>
                <Ionicons name="business-outline" size={14} color="#0F6E9E" /><Text style={styles.hitTxt} numberOfLines={1}>{x.name}</Text>
              </TouchableOpacity>
            ))}
            <Text style={styles.hint}>{f.supplier_id ? 'On the supplier list.' : 'Never “Subscription” or “Online”. Not sure yet? Leave it blank — no bill is raised until it is added.'}</Text>

            <Text style={styles.label}>How often is it billed?</Text>
            <Chips items={FREQ.map(([k, l]) => [k, l] as [string, string])} value={f.frequency} onPick={(k) => set({ frequency: k })} testID="sub-form-frequency" />
            {f.frequency !== 'monthly' && <Text style={styles.hint}>The person responsible is reminded a week before each renewal.</Text>}

            <Text style={styles.label} testID="sub-form-amount-label">Amount {every} (incl. VAT)</Text>
            <Chips items={(lk?.bill_currencies || ['AED']).map((c: string) => [c, c] as [string, string])} value={f.currency} onPick={(k) => set({ currency: k })} testID="sub-form-currency" />
            <TextInput style={[styles.input, { marginTop: 8 }]} value={f.amount} onChangeText={(v) => set({ amount: v.replace(/[^0-9.]/g, '') })} keyboardType="decimal-pad" placeholder="0.00" placeholderTextColor="#9CA3AF" testID="sub-form-amount" />
            <Text style={styles.miniLabel}>VAT in that amount (optional)</Text>
            <TextInput style={styles.input} value={f.vat} onChangeText={(v) => set({ vat: v.replace(/[^0-9.]/g, '') })} keyboardType="decimal-pad" placeholder={f.currency === 'AED' ? 'Blank = worked out from the VAT setting' : 'Blank = no VAT'} placeholderTextColor="#9CA3AF" testID="sub-form-vat" />

            <SearchableDropdown label="Bill day (day of the month)" options={Array.from({ length: 28 }, (_, i) => ({ label: String(i + 1), value: String(i + 1) }))} selectedValue={String(f.bill_day)}
              onSelect={(v) => v && set({ bill_day: Number(v) })} testID="sub-form-bill-day" />
            <SearchableDropdown label="First bill" options={months} selectedValue={f.first_month} onSelect={(v) => (v || !id) && set({ first_month: v })} placeholder="This month if the bill day is still ahead, else next month" testID="sub-form-first-month" />

            <Text style={styles.label}>How is the bill raised?</Text>
            <OptionCards items={MODES} value={f.mode} onPick={(k) => set({ mode: k })} testID="sub-form-mode" />

            <Text style={styles.label}>The seller's invoice is forwarded by e-mail before the bill is raised</Text>
            <OptionCards items={ON_INVOICE} value={f.on_invoice} onPick={(k) => set({ on_invoice: k })} testID="sub-form-on-invoice" />

            <SearchableDropdown label="Category" options={(lk?.categories || []).map((c: any) => ({ label: c.name, value: c.category_id }))} selectedValue={f.category_id} onSelect={(v) => v && set({ category_id: v })} testID="sub-form-category" />
            <SearchableDropdown label="Store" options={[...new Set([f.branch, ...(lk?.branches || [])])].filter(Boolean).map((b: any) => ({ label: b, value: b }))} selectedValue={f.branch} onSelect={(v) => v && set({ branch: v })} testID="sub-form-branch" />
            <SearchableDropdown label="For department (optional — its head approves the bill too)" options={(lk?.departments || []).map((d: string) => ({ label: d, value: d }))} selectedValue={f.for_department}
              onSelect={(v) => set({ for_department: v })} placeholder="—" testID="sub-form-department" />
            {meta?.can_manage_all ? (
              <SearchableDropdown label="Person responsible (the bill is raised in this person's name)" options={users.map((u) => ({ label: `${u.name} (${u.employee_id})`, value: u.employee_id }))} selectedValue={f.owner_id}
                onSelect={(v) => v && set({ owner_id: v })} testID="sub-form-owner" />
            ) : (
              <><Text style={styles.label}>Person responsible</Text><Text style={styles.readonly} testID="sub-form-owner">{ownerName} — the bill is raised in this name</Text></>
            )}

            <Text style={styles.label}>Paid by (optional)</Text>
            <TextInput style={styles.input} value={f.paid_by} onChangeText={(v) => set({ paid_by: v })} placeholder="e.g. company card ending 4321" placeholderTextColor="#9CA3AF" testID="sub-form-paid-by" />
            <Text style={styles.label}>Notes (optional)</Text>
            <TextInput style={[styles.input, { minHeight: 70, textAlignVertical: 'top' }]} multiline value={f.notes} onChangeText={(v) => set({ notes: v })} placeholder="Who uses it, plan, renewal terms…" placeholderTextColor="#9CA3AF" testID="sub-form-notes" />

            {!!err && <Text style={styles.errBox} testID="sub-form-error">{err}</Text>}
            <TouchableOpacity style={[styles.saveBtn, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="sub-form-save">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.saveTxt}>{id ? 'Save' : 'Add subscription'}</Text>}
            </TouchableOpacity>
          </ScrollView>
        </KeyboardAvoidingView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary },
  headerSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  label: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.6, marginTop: 16, marginBottom: 6 },
  miniLabel: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary, marginTop: 10, marginBottom: 4 },
  hint: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 5, lineHeight: 16 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary },
  readonly: { fontSize: 13.5, color: Colors.textPrimary, backgroundColor: '#F1F5F9', borderRadius: 10, paddingHorizontal: 11, paddingVertical: 10 },
  hit: { flexDirection: 'row', alignItems: 'center', gap: 7, paddingHorizontal: 11, paddingVertical: 9, backgroundColor: '#F0F9FF', borderWidth: 1, borderColor: '#BAE6FD', borderRadius: 9, marginTop: 4 },
  hitTxt: { flex: 1, fontSize: 13, fontWeight: '700', color: '#0C4A6E' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 7 },
  chip: { paddingHorizontal: 13, paddingVertical: 8, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  chipOn: { backgroundColor: '#0F766E', borderColor: '#0F766E' },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textPrimary },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.cardBackground },
  optOn: { borderColor: '#0F766E', backgroundColor: '#F0FDFA' },
  optTitle: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  optTxt: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2, lineHeight: 16 },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600', padding: 16 },
  errBox: { fontSize: 13, color: '#B91C1C', fontWeight: '700', backgroundColor: '#FEF2F2', borderWidth: 1, borderColor: '#FCA5A5', borderRadius: 10, padding: 10, marginTop: 16 },
  saveBtn: { backgroundColor: '#0F766E', borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 18 },
  saveTxt: { color: '#fff', fontSize: 14.5, fontWeight: '800' },
});
