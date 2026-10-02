/** pt.308 — add / edit an asset (manual tag allowed for existing equipment; blank tag = auto NJ-XXX-0001) */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { ASSET_TEAL, TYPE_ICONS, notify, ddmmyyyy } from '../../components/assets/shared';
import { PeoplePicker, Person } from '../../components/assets/PeoplePicker';

const F = ({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) => (
  <View style={{ gap: 4 }}><Text style={styles.label}>{label}</Text>{children}{!!hint && <Text style={styles.hint}>{hint}</Text>}</View>
);
const toIso = (ddmmyyyyStr: string) => { const m = ddmmyyyyStr.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : ddmmyyyyStr.trim() || null; };

export default function AssetForm() {
  const router = useRouter();
  const { id, tag: tagParam } = useLocalSearchParams<{ id?: string; tag?: string }>();
  const [me, setMe] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const [pick, setPick] = useState(false);
  const [owner, setOwner] = useState<Person | null>(null);
  const [f, setF] = useState<any>({ tag: '', type: 'laptop', brand: '', model: '', serial: '', imei: '', sim_number: '', phone_number: '', specs: '', condition: 'good', branch: '', location: '', notes: '',
    purchase: { date: '', cost: '', supplier: '', invoice_no: '', po_number: '', pr_number: '', warranty_until: '' } });
  const set = (k: string, v: any) => setF((s: any) => ({ ...s, [k]: v }));
  const setP = (k: string, v: any) => setF((s: any) => ({ ...s, purchase: { ...s.purchase, [k]: v } }));

  useEffect(() => {
    (async () => {
      try {
        const m = await api.get('/assets/me'); setMe(m.data);
        if (id) {
          const r = await api.get(`/assets/${id}`); const a = r.data; const p = a.purchase || {};
          setF({ tag: a.tag, type: a.type, brand: a.brand || '', model: a.model || '', serial: a.serial || '', imei: a.imei || '', sim_number: a.sim_number || '', phone_number: a.phone_number || '', specs: a.specs || '', condition: a.condition || 'good',
            branch: a.branch || '', location: a.location || '', notes: a.notes || '', purchase: { date: p.date ? ddmmyyyy(p.date) : '', cost: p.cost ? String(p.cost) : '', supplier: p.supplier || '', invoice_no: p.invoice_no || '', po_number: p.po_number || '', pr_number: p.pr_number || '', warranty_until: p.warranty_until ? ddmmyyyy(p.warranty_until) : '' } });
        } else if (m.data?.branches?.length) set('branch', m.data.branches.includes('HO') ? 'HO' : m.data.branches[0]);
        if (!id && tagParam) set('tag', String(tagParam).toUpperCase());
      } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load'); }
    })();
  }, [id]);

  const save = async () => {
    if (!f.type) { notify('Error', 'Pick a type'); return; }
    if (f.type !== 'sim' && !f.model.trim() && !f.brand.trim()) { notify('Error', 'Enter at least a brand or model'); return; }
    setSaving(true);
    try {
      const body = { ...f, purchase: { ...f.purchase, date: toIso(f.purchase.date), warranty_until: toIso(f.purchase.warranty_until), cost: Number(f.purchase.cost || 0) }, assigned_to: owner?.employee_id || null };
      const r = id ? await api.put(`/assets/${id}`, body) : await api.post('/assets', body);
      notify('Saved', `${r.data.tag} ${id ? 'updated' : 'added to the register'}${owner ? ` — registered to ${owner.name}` : ''}.`);
      router.replace(`/it-assets/${r.data.asset_id}` as any);
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setSaving(false); }
  };

  const types: Array<{ key: string; label: string }> = me?.types || [];
  const isSim = f.type === 'sim';
  const isPhone = f.type === 'mobile' || f.type === 'tablet';
  return (
    <SafeAreaView style={styles.container} testID="asset-form">
      <View style={styles.header}>
        <BackButton testID="asset-form-back" />
        <Text style={styles.headerTitle}>{id ? 'Edit asset' : 'Add asset'}</Text>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 80, gap: 14 }} keyboardShouldPersistTaps="handled">
        <F label="Type *">
          <View style={styles.typeRow}>
            {types.map((t) => (
              <TouchableOpacity key={t.key} style={[styles.typeChip, f.type === t.key && styles.typeChipOn]} onPress={() => set('type', t.key)} testID={`asset-form-type-${t.key}`}>
                <Ionicons name={TYPE_ICONS[t.key] || 'cube-outline'} size={14} color={f.type === t.key ? '#fff' : ASSET_TEAL} /><Text style={[styles.typeTxt, f.type === t.key && { color: '#fff' }]}>{t.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </F>
        <F label="Asset tag" hint="Leave blank to auto-number (NJ-LAP-0001…). Type your existing sticker tag for older equipment.">
          <TextInput style={styles.input} value={f.tag} onChangeText={(v) => set('tag', v.toUpperCase())} placeholder="e.g. NJ-LAP-0007 or IT-023" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" testID="asset-form-tag" />
        </F>
        <View style={styles.two}>
          <F label="Brand"><TextInput style={styles.input} value={f.brand} onChangeText={(v) => set('brand', v)} placeholder={isSim ? 'du / Etisalat' : 'Dell, HP, Apple…'} placeholderTextColor={Colors.textDisabled} testID="asset-form-brand" /></F>
          <F label="Model"><TextInput style={styles.input} value={f.model} onChangeText={(v) => set('model', v)} placeholder={isSim ? 'Plan' : 'Latitude 5440'} placeholderTextColor={Colors.textDisabled} testID="asset-form-model" /></F>
        </View>
        {!isSim && <F label="Serial number"><TextInput style={styles.input} value={f.serial} onChangeText={(v) => set('serial', v)} placeholder="Service tag / S/N" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" testID="asset-form-serial" /></F>}
        {(isPhone || isSim) && (
          <View style={styles.two}>
            {isPhone && <F label="IMEI"><TextInput style={styles.input} value={f.imei} onChangeText={(v) => set('imei', v)} keyboardType="numeric" placeholderTextColor={Colors.textDisabled} testID="asset-form-imei" /></F>}
            <F label="SIM number"><TextInput style={styles.input} value={f.sim_number} onChangeText={(v) => set('sim_number', v)} keyboardType="numeric" placeholderTextColor={Colors.textDisabled} testID="asset-form-sim" /></F>
            <F label="Phone number"><TextInput style={styles.input} value={f.phone_number} onChangeText={(v) => set('phone_number', v)} keyboardType="phone-pad" placeholder="05x xxx xxxx" placeholderTextColor={Colors.textDisabled} testID="asset-form-phone" /></F>
          </View>
        )}
        <F label="Specs / notes">
          <TextInput style={[styles.input, { minHeight: 56 }]} value={f.specs} onChangeText={(v) => set('specs', v)} placeholder="i5 · 16 GB · 512 GB SSD…" placeholderTextColor={Colors.textDisabled} multiline testID="asset-form-specs" />
        </F>
        <View style={styles.two}>
          <F label="Branch">
            <View style={styles.typeRow}>{(me?.branches || []).map((b: string) => (
              <TouchableOpacity key={b} style={[styles.smallChip, f.branch === b && styles.typeChipOn]} onPress={() => set('branch', b)} testID={`asset-form-branch-${b}`}><Text style={[styles.typeTxt, f.branch === b && { color: '#fff' }]}>{b}</Text></TouchableOpacity>
            ))}</View>
          </F>
        </View>
        <View style={styles.two}>
          <F label="Location"><TextInput style={styles.input} value={f.location} onChangeText={(v) => set('location', v)} placeholder="Accounts desk, IT store…" placeholderTextColor={Colors.textDisabled} testID="asset-form-location" /></F>
          <F label="Condition">
            <View style={styles.typeRow}>{(me?.conditions || ['new', 'good', 'fair', 'poor']).map((c: string) => (
              <TouchableOpacity key={c} style={[styles.smallChip, f.condition === c && styles.typeChipOn]} onPress={() => set('condition', c)} testID={`asset-form-cond-${c}`}><Text style={[styles.typeTxt, f.condition === c && { color: '#fff' }]}>{c}</Text></TouchableOpacity>
            ))}</View>
          </F>
        </View>

        <Text style={styles.section}>Purchase</Text>
        <View style={styles.two}>
          <F label="Purchase date" hint="DD/MM/YYYY — older dates are fine"><TextInput style={styles.input} value={f.purchase.date} onChangeText={(v) => setP('date', v)} placeholder="15/03/2024" placeholderTextColor={Colors.textDisabled} testID="asset-form-date" /></F>
          <F label="Cost (AED)"><TextInput style={styles.input} value={String(f.purchase.cost)} onChangeText={(v) => setP('cost', v)} keyboardType="numeric" placeholder="3500" placeholderTextColor={Colors.textDisabled} testID="asset-form-cost" /></F>
        </View>
        <View style={styles.two}>
          <F label="Supplier"><TextInput style={styles.input} value={f.purchase.supplier} onChangeText={(v) => setP('supplier', v)} placeholderTextColor={Colors.textDisabled} testID="asset-form-supplier" /></F>
          <F label="Invoice no"><TextInput style={styles.input} value={f.purchase.invoice_no} onChangeText={(v) => setP('invoice_no', v)} placeholderTextColor={Colors.textDisabled} testID="asset-form-invoice" /></F>
        </View>
        <F label="Warranty until" hint="DD/MM/YYYY"><TextInput style={styles.input} value={f.purchase.warranty_until} onChangeText={(v) => setP('warranty_until', v)} placeholder="15/03/2027" placeholderTextColor={Colors.textDisabled} testID="asset-form-warranty" /></F>

        {!id && (
          <>
            <Text style={styles.section}>Already in use?</Text>
            <TouchableOpacity style={styles.ownerBtn} onPress={() => setPick(true)} testID="asset-form-owner">
              <Ionicons name="person-outline" size={18} color={ASSET_TEAL} />
              <Text style={styles.ownerTxt}>{owner ? `${owner.name} · ${owner.employee_id}` : 'Register directly to an employee (no confirmation needed for existing equipment)'}</Text>
              {owner && <TouchableOpacity onPress={() => setOwner(null)}><Ionicons name="close-circle" size={18} color={Colors.textDisabled} /></TouchableOpacity>}
            </TouchableOpacity>
          </>
        )}
        <TouchableOpacity style={styles.save} onPress={save} disabled={saving} testID="asset-form-save">
          {saving ? <ActivityIndicator color="#fff" /> : <Text style={styles.saveTxt}>{id ? 'Save changes' : 'Add to register'}</Text>}
        </TouchableOpacity>
      </ScrollView>
      <PeoplePicker visible={pick} onClose={() => setPick(false)} onPick={(p) => { setOwner(p); setPick(false); if (!f.branch && p.branch_id) set('branch', p.branch_id); }} title="Already in use by" />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  headerTitle: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  label: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  hint: { fontSize: 11, color: Colors.textDisabled },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, backgroundColor: Colors.cardBackground },
  two: { flexDirection: 'row', gap: 10, flexWrap: 'wrap' },
  typeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  typeChip: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: ASSET_TEAL + '55', backgroundColor: Colors.cardBackground },
  smallChip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: ASSET_TEAL + '55', backgroundColor: Colors.cardBackground },
  typeChipOn: { backgroundColor: ASSET_TEAL, borderColor: ASSET_TEAL },
  typeTxt: { fontSize: 12, fontWeight: '700', color: ASSET_TEAL },
  section: { fontSize: 12.5, fontWeight: '800', color: ASSET_TEAL, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 6 },
  ownerBtn: { flexDirection: 'row', alignItems: 'center', gap: 10, borderWidth: 1, borderColor: ASSET_TEAL + '55', borderRadius: 12, padding: 12, backgroundColor: Colors.cardBackground },
  ownerTxt: { flex: 1, fontSize: 13, color: Colors.textPrimary },
  save: { backgroundColor: ASSET_TEAL, borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 8 },
  saveTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
});
