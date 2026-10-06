/** pt.329 — Mobile editor for the IT setup extras: per-catalogue-item steps · role / designation access profiles (+ new-joiner kits).
 *  Same endpoints as the Procurement portal (GET/PUT /tickets/setup/checklist-templates). IT Head & admins edit; others read. */
import React, { useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Modal, ScrollView, FlatList } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

const TEAL = '#0F766E';
type Item = { item_id: string; name: string; category?: string; unit?: string };
type Profile = { profile_id?: string; name: string; designations: string[]; roles: string[]; steps: string[]; kit: { item_id: string; qty: number }[] };

function Picker({ visible, title, options, onPick, onClose, testID }: { visible: boolean; title: string; options: { key: string; label: string; sub?: string }[]; onPick: (k: string) => void; onClose: () => void; testID: string }) {
  const [q, setQ] = useState('');
  const rows = useMemo(() => options.filter((o) => !q.trim() || `${o.label} ${o.sub || ''}`.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 120), [options, q]);
  useEffect(() => { if (!visible) setQ(''); }, [visible]);
  return (
    <Modal visible={visible} animationType="fade" transparent onRequestClose={onClose}>
      <View style={styles.pickOverlay}>
        <View style={styles.pickSheet} testID={testID}>
          <View style={styles.pickHead}><Text style={styles.pickTitle}>{title}</Text><TouchableOpacity onPress={onClose} testID={`${testID}-close`}><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity></View>
          <TextInput style={styles.input} value={q} onChangeText={setQ} placeholder="Search…" placeholderTextColor={Colors.textDisabled} autoFocus testID={`${testID}-search`} />
          <FlatList data={rows} keyExtractor={(o) => o.key} style={{ maxHeight: 360, marginTop: 8 }} keyboardShouldPersistTaps="handled"
            renderItem={({ item }) => (
              <TouchableOpacity style={styles.pickRow} onPress={() => { onPick(item.key); onClose(); }} testID={`${testID}-opt-${item.key.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}>
                <Text style={styles.pickLabel}>{item.label}</Text>{!!item.sub && <Text style={styles.pickSub}>{item.sub}</Text>}
              </TouchableOpacity>
            )}
            ListEmptyComponent={<Text style={styles.hint}>Nothing matches.</Text>} />
        </View>
      </View>
    </Modal>
  );
}

function Steps({ steps, onChange, canEdit, testID, placeholder }: { steps: string[]; onChange: (s: string[]) => void; canEdit: boolean; testID: string; placeholder: string }) {
  const [add, setAdd] = useState('');
  const commit = () => { const v = add.trim(); if (!v) return; onChange([...steps, v]); setAdd(''); };
  return (
    <View style={{ gap: 6 }} testID={testID}>
      {steps.map((label, i) => (
        <View key={`${i}-${label}`} style={styles.row} testID={`${testID}-item-${i}`}>
          <Text style={styles.num}>{i + 1}.</Text>
          {canEdit ? <TextInput style={styles.input} value={label} onChangeText={(v) => onChange(steps.map((x, j) => (j === i ? v : x)))} testID={`${testID}-input-${i}`} /> : <Text style={[styles.input, { borderColor: 'transparent' }]}>{label}</Text>}
          {canEdit && <TouchableOpacity onPress={() => onChange(steps.filter((_, j) => j !== i))} testID={`${testID}-remove-${i}`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>}
        </View>
      ))}
      {!steps.length && <Text style={styles.hint}>No steps yet.</Text>}
      {canEdit && (
        <View style={styles.row}>
          <Ionicons name="add" size={18} color={TEAL} />
          <TextInput style={styles.input} value={add} onChangeText={setAdd} placeholder={placeholder} placeholderTextColor={Colors.textDisabled} onSubmitEditing={commit} testID={`${testID}-add-input`} />
          <TouchableOpacity onPress={commit} testID={`${testID}-add-btn`}><Ionicons name="add-circle" size={22} color={TEAL} /></TouchableOpacity>
        </View>
      )}
    </View>
  );
}

export function ItemStepsEditor({ data, reload }: { data: any; reload: () => void }) {
  const canEdit = !!data?.can_edit;
  const items: Item[] = data?.items || [];
  const [itemId, setItemId] = useState('');
  const [draft, setDraft] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState(false);
  useEffect(() => { setDraft(itemId ? data?.item_steps?.[itemId] || [] : []); setDirty(false); }, [itemId, data]);
  const withSteps = Object.keys(data?.item_steps || {});
  const name = items.find((i) => i.item_id === itemId)?.name || itemId;
  const save = async (clear = false) => {
    setBusy(true);
    try { await api.put('/tickets/setup/checklist-templates', { item_steps: { [itemId]: clear ? [] : draft } }); notify('Saved', clear ? `Extra steps removed for ${name}.` : `New setup tickets for ${name} include these steps.`); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 10 }} testID="item-steps-editor">
      <Text style={styles.hint}>Extra steps per IT catalogue item — e.g. Laptop → “Install JewelStep client”, “Join domain”. Every item on the purchase request adds its steps to the setup ticket.</Text>
      <View style={styles.chips}>
        {withSteps.map((id) => <TouchableOpacity key={id} style={[styles.chip, itemId === id && styles.chipOn]} onPress={() => setItemId(id)} testID={`item-steps-chip-${id}`}><Text style={[styles.chipTxt, itemId === id && styles.chipTxtOn]}>{items.find((i) => i.item_id === id)?.name || id} · {(data.item_steps[id] || []).length}</Text></TouchableOpacity>)}
        <TouchableOpacity style={[styles.chip, { borderStyle: 'dashed' }]} onPress={() => setPick(true)} testID="item-steps-pick"><Text style={styles.chipTxt}>{itemId && !withSteps.includes(itemId) ? name : '+ Choose an item'}</Text></TouchableOpacity>
      </View>
      <Picker visible={pick} title="IT catalogue item" options={items.map((i) => ({ key: i.item_id, label: i.name, sub: withSteps.includes(i.item_id) ? `${(data.item_steps[i.item_id] || []).length} step(s)` : undefined }))} onPick={setItemId} onClose={() => setPick(false)} testID="item-steps-picker" />
      {itemId ? (
        <View style={styles.box} testID="item-steps-box">
          <Text style={styles.boxTitle}>{name}</Text>
          <Steps steps={draft} onChange={(n) => { setDraft(n); setDirty(true); }} canEdit={canEdit} testID="item-step" placeholder="e.g. Install JewelStep client" />
          {canEdit && (
            <View style={styles.actions}>
              {withSteps.includes(itemId) && <TouchableOpacity onPress={() => save(true)} disabled={busy} testID="item-steps-clear"><Text style={styles.link}>Remove all</Text></TouchableOpacity>}
              <View style={{ flex: 1 }} />
              <TouchableOpacity style={[styles.btn, { backgroundColor: dirty ? TEAL : '#9CA3AF' }]} onPress={() => save(false)} disabled={busy || !dirty} testID="item-steps-save">{busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Save steps</Text>}</TouchableOpacity>
            </View>
          )}
        </View>
      ) : <Text style={styles.hint}>Pick an item to see or add its steps.</Text>}
    </View>
  );
}

function ProfileRow({ p, idx, onChange, onRemove, canEdit, data }: { p: Profile; idx: number; onChange: (p: Profile) => void; onRemove: () => void; canEdit: boolean; data: any }) {
  const [pick, setPick] = useState<'desig' | 'role' | 'kit' | null>(null);
  const [kitQty, setKitQty] = useState('1');
  const items: Item[] = data?.all_items || [];
  const byId = useMemo(() => Object.fromEntries(items.map((i) => [i.item_id, i])), [items]);
  const t = `profile-${idx}`;
  return (
    <View style={styles.box} testID={t}>
      <View style={styles.row}>
        {canEdit ? <TextInput style={[styles.input, { fontWeight: '800' }]} value={p.name} onChangeText={(v) => onChange({ ...p, name: v })} placeholder="Profile name — e.g. Sales Executive" placeholderTextColor={Colors.textDisabled} testID={`${t}-name`} /> : <Text style={[styles.boxTitle, { flex: 1 }]}>{p.name}</Text>}
        {canEdit && <TouchableOpacity onPress={onRemove} testID={`${t}-remove`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>}
      </View>
      <Text style={styles.sub}>Applies to</Text>
      <View style={styles.chips}>
        {p.designations.map((d) => <View key={d} style={[styles.chip, styles.chipOn]} testID={`${t}-desig-${d.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}><Text style={styles.chipTxtOn}>{d}</Text>{canEdit && <TouchableOpacity onPress={() => onChange({ ...p, designations: p.designations.filter((x) => x !== d) })}><Ionicons name="close" size={12} color="#fff" /></TouchableOpacity>}</View>)}
        {p.roles.map((r) => <View key={r} style={[styles.chip, { backgroundColor: '#E0F2FE', borderColor: '#BAE6FD' }]} testID={`${t}-role-${r}`}><Text style={styles.chipTxt}>role: {r.replace(/_/g, ' ')}</Text>{canEdit && <TouchableOpacity onPress={() => onChange({ ...p, roles: p.roles.filter((x) => x !== r) })}><Ionicons name="close" size={12} color={Colors.textSecondary} /></TouchableOpacity>}</View>)}
        {canEdit && <TouchableOpacity style={[styles.chip, { borderStyle: 'dashed' }]} onPress={() => setPick('desig')} testID={`${t}-add-desig`}><Text style={styles.chipTxt}>+ designation</Text></TouchableOpacity>}
        {canEdit && <TouchableOpacity style={[styles.chip, { borderStyle: 'dashed' }]} onPress={() => setPick('role')} testID={`${t}-add-role`}><Text style={styles.chipTxt}>+ app role</Text></TouchableOpacity>}
      </View>
      <Text style={styles.sub}>Accesses / steps IT must give</Text>
      <Steps steps={p.steps} onChange={(n) => onChange({ ...p, steps: n })} canEdit={canEdit} testID={`${t}-step`} placeholder="e.g. JewelStep POS login" />
      <Text style={styles.sub}>New-joiner kit (catalogue items)</Text>
      <View style={styles.chips}>
        {(p.kit || []).map((k) => <View key={k.item_id} style={[styles.chip, { backgroundColor: '#ECFDF5', borderColor: '#A7F3D0' }]} testID={`${t}-kit-${k.item_id}`}><Text style={styles.chipTxt}>{byId[k.item_id]?.name || k.item_id} × {k.qty}</Text>{canEdit && <TouchableOpacity onPress={() => onChange({ ...p, kit: p.kit.filter((x) => x.item_id !== k.item_id) })}><Ionicons name="close" size={12} color={Colors.textSecondary} /></TouchableOpacity>}</View>)}
        {!(p.kit || []).length && <Text style={styles.hint}>No kit yet — e.g. Laptop × 1, Mobile phone × 1.</Text>}
      </View>
      {canEdit && (
        <View style={[styles.row, { marginTop: 4 }]}>
          <Text style={styles.sub}>Qty</Text>
          <TextInput style={[styles.input, { flex: 0, width: 56, textAlign: 'center' }]} value={kitQty} onChangeText={(v) => setKitQty(v.replace(/[^0-9]/g, ''))} keyboardType="number-pad" testID={`${t}-kit-qty`} />
          <TouchableOpacity style={[styles.chip, { borderStyle: 'dashed' }]} onPress={() => setPick('kit')} testID={`${t}-add-kit`}><Text style={styles.chipTxt}>+ catalogue item</Text></TouchableOpacity>
        </View>
      )}
      <Picker visible={pick === 'desig'} title="Designation" options={(data?.designations || []).filter((d: string) => !p.designations.includes(d)).map((d: string) => ({ key: d, label: d }))} onPick={(d) => onChange({ ...p, designations: [...p.designations, d] })} onClose={() => setPick(null)} testID={`${t}-desig-picker`} />
      <Picker visible={pick === 'role'} title="App role" options={(data?.roles || []).filter((r: string) => !p.roles.includes(r)).map((r: string) => ({ key: r, label: r.replace(/_/g, ' ') }))} onPick={(r) => onChange({ ...p, roles: [...p.roles, r] })} onClose={() => setPick(null)} testID={`${t}-role-picker`} />
      <Picker visible={pick === 'kit'} title="Catalogue item" options={items.map((i) => ({ key: i.item_id, label: i.name, sub: i.category }))} onPick={(id) => onChange({ ...p, kit: [...(p.kit || []).filter((k) => k.item_id !== id), { item_id: id, qty: Math.max(1, Math.min(50, Number(kitQty) || 1)) }] })} onClose={() => setPick(null)} testID={`${t}-kit-picker`} />
    </View>
  );
}

export function RoleProfilesEditor({ data, reload }: { data: any; reload: () => void }) {
  const canEdit = !!data?.can_edit;
  const [draft, setDraft] = useState<Profile[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setDraft((data?.role_profiles || []).map((p: any) => ({ ...p, kit: p.kit || [] }))); setDirty(false); }, [data]);
  const upd = (n: Profile[]) => { setDraft(n); setDirty(true); };
  const save = async () => {
    setBusy(true);
    try { await api.put('/tickets/setup/checklist-templates', { role_profiles: draft }); notify('Saved', 'Access profiles saved.'); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 10 }} testID="role-profiles-editor">
      <Text style={styles.hint}>What each role needs — e.g. Sales Executive → JewelStep POS login, Teams, e-mail — plus the new-joiner kit (laptop, phone, software) the “New joiner kit” button puts on a purchase request.</Text>
      {draft.map((p, i) => <ProfileRow key={p.profile_id || i} p={p} idx={i} canEdit={canEdit} data={data} onChange={(n) => upd(draft.map((x, j) => (j === i ? n : x)))} onRemove={() => upd(draft.filter((_, j) => j !== i))} />)}
      {!draft.length && <Text style={styles.hint} testID="role-profiles-empty">No access profiles yet.</Text>}
      {canEdit && (
        <View style={styles.actions}>
          <TouchableOpacity onPress={() => upd([...draft, { name: '', designations: [], roles: [], steps: [], kit: [] }])} disabled={draft.length >= 20} testID="profile-add"><Text style={[styles.link, { color: TEAL }]}>+ Add profile</Text></TouchableOpacity>
          <View style={{ flex: 1 }} />
          <TouchableOpacity style={[styles.btn, { backgroundColor: dirty ? TEAL : '#9CA3AF' }]} onPress={save} disabled={busy || !dirty} testID="role-profiles-save">{busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Save profiles</Text>}</TouchableOpacity>
        </View>
      )}
      {!canEdit && <Text style={styles.hint} testID="role-profiles-readonly">Only the IT Head or an admin can change these.</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  hint: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', lineHeight: 16 },
  sub: { fontSize: 11, color: Colors.textSecondary, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.4, marginTop: 8, marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { width: 20, fontSize: 12, color: Colors.textSecondary, fontWeight: '700', textAlign: 'right' },
  input: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipOn: { backgroundColor: TEAL, borderColor: TEAL },
  chipTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  chipTxtOn: { fontSize: 12, fontWeight: '700', color: '#fff' },
  box: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 6 },
  boxTitle: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 6 },
  btn: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, minWidth: 90, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  link: { color: '#B45309', fontSize: 12.5, fontWeight: '700' },
  pickOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 16 },
  pickSheet: { backgroundColor: '#fff', borderRadius: 14, padding: 14 },
  pickHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 },
  pickTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  pickRow: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  pickLabel: { fontSize: 13.5, color: Colors.textPrimary, fontWeight: '600' },
  pickSub: { fontSize: 11.5, color: Colors.textSecondary },
});
