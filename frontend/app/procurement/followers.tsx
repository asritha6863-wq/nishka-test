/** pt.533 — Category followers: who sees EVERY request of a category (IT → Shanbacker + Mansur, Product → Vibin / Jeby / Dinesh).
 *  Anyone with Procurement can read; only 007 / Super Admin can change. */
import React, { useCallback, useMemo, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { notify } from '../../components/assets/shared';

interface P { employee_id: string; name: string; role?: string; department?: string; as?: string; missing?: boolean }
interface Cat { category_id: string; name: string; is_active: boolean; followers: P[]; named: P[] }
interface Data { categories: Cat[]; can_edit: boolean; always_all: string; no_followers: string }
const TEAL = '#0F766E';

export default function CategoryFollowersScreen() {
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [edit, setEdit] = useState<{ id: string; ids: string[] } | null>(null);
  const [people, setPeople] = useState<P[]>([]);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try { setD((await api.get('/procurement/category-followers', { timeout: 20000 })).data); setErr(''); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the category followers'); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const onRefresh = useCallback(async () => { setRefreshing(true); await load(); setRefreshing(false); }, [load]);
  const startEdit = async (c: Cat) => {
    setEdit({ id: c.category_id, ids: c.followers.map((p) => p.employee_id) });
    if (!people.length) { try { setPeople((await api.get('/procurement/lookups', { timeout: 20000 })).data.users || []); } catch { notify('Error', 'Could not load the staff list'); } }
  };
  const save = async () => {
    if (!edit) return;
    setBusy(true);
    try { await api.put(`/procurement/category-followers/${edit.id}`, { employee_ids: edit.ids }); notify('Saved', 'Followers updated'); setEdit(null); await load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setBusy(false); }
  };
  return (
    <SafeAreaView style={s.container} testID="followers-screen">
      <View style={s.header}>
        <BackButton testID="followers-back" />
        <View style={{ flex: 1 }}><Text style={s.title}>Category followers</Text><Text style={s.sub}>Who sees every request of a category</Text></View>
      </View>
      <ScrollView contentContainerStyle={{ padding: 14, paddingBottom: 60, gap: 10 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={TEAL} />} keyboardShouldPersistTaps="handled">
        {!!err && <Text style={s.err} testID="followers-error">{err}</Text>}
        {!d && !err && <ActivityIndicator color={TEAL} style={{ marginTop: 30 }} />}
        {d && <>
          <Text style={s.note} testID="followers-rules">Followers see every request — pending and completed. {d.always_all} {d.no_followers}</Text>
          {!d.can_edit && <View style={s.ro} testID="followers-readonly"><Ionicons name="lock-closed-outline" size={14} color="#92400E" /><Text style={s.roTxt}>Read-only — only 007 and Super Admin can change followers.</Text></View>}
          {d.categories.filter((c) => c.is_active || c.followers.length).map((c) => edit?.id === c.category_id
            ? <Editor key={c.category_id} cat={c} ids={edit.ids} setIds={(ids) => setEdit({ id: c.category_id, ids })} people={people} busy={busy} onSave={save} onCancel={() => setEdit(null)} />
            : <CatCard key={c.category_id} cat={c} canEdit={d.can_edit} onEdit={() => startEdit(c)} />)}
        </>}
      </ScrollView>
    </SafeAreaView>
  );
}

function CatCard({ cat, canEdit, onEdit }: { cat: Cat; canEdit: boolean; onEdit: () => void }) {
  return (
    <View style={s.card} testID={`followers-row-${cat.category_id}`}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 8 }}>
        <View style={{ flex: 1 }}>
          <Text style={s.cat}>{cat.name}{!cat.is_active ? '  (inactive)' : ''}</Text>
          {cat.followers.length
            ? <View style={s.chips}>{cat.followers.map((p) => <View key={p.employee_id} style={s.chip}><Ionicons name="eye-outline" size={11} color={TEAL} /><Text style={s.chipTxt}>{p.name} · {p.employee_id}</Text></View>)}</View>
            : <Text style={s.none} testID={`followers-none-${cat.category_id}`}>No followers — 007, Finance, store & department heads</Text>}
          {!!cat.named.length && <Text style={s.named}>Named on it: {cat.named.map((p) => `${p.name} — ${p.as}`).join(' · ')}</Text>}
        </View>
        {canEdit && <TouchableOpacity onPress={onEdit} style={s.editBtn} testID={`followers-edit-${cat.category_id}`}><Ionicons name="pencil" size={13} color={TEAL} /><Text style={s.editTxt}>Edit</Text></TouchableOpacity>}
      </View>
    </View>
  );
}

function Editor({ cat, ids, setIds, people, busy, onSave, onCancel }: { cat: Cat; ids: string[]; setIds: (ids: string[]) => void; people: P[]; busy: boolean; onSave: () => void; onCancel: () => void }) {
  const [q, setQ] = useState('');
  const byId = useMemo(() => Object.fromEntries(people.map((p) => [p.employee_id, p])), [people]);
  const known = Object.fromEntries(cat.followers.map((p) => [p.employee_id, p]));
  const hits = useMemo(() => {
    const t = q.trim().toLowerCase();
    if (t.length < 2) return [];
    return people.filter((p) => !ids.includes(p.employee_id) && (p.name.toLowerCase().includes(t) || p.employee_id.startsWith(t))).slice(0, 8);
  }, [q, people, ids]);
  return (
    <View style={[s.card, { borderColor: TEAL }]} testID="followers-editor">
      <Text style={s.cat}>{cat.name}</Text>
      <View style={s.chips}>
        {!ids.length && <Text style={s.none}>Nobody — the category follows the default rules.</Text>}
        {ids.map((id) => (
          <TouchableOpacity key={id} style={[s.chip, s.chipOn]} onPress={() => setIds(ids.filter((x) => x !== id))} testID={`followers-remove-${id}`}>
            <Text style={[s.chipTxt, { color: '#fff' }]}>{(byId[id] || known[id])?.name || id} · {id}</Text><Ionicons name="close" size={12} color="#fff" />
          </TouchableOpacity>
        ))}
      </View>
      <TextInput style={s.input} value={q} onChangeText={setQ} placeholder="Add a person — type a name or ID" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID="followers-search" />
      {hits.map((p) => (
        <TouchableOpacity key={p.employee_id} style={s.hit} onPress={() => { setIds([...ids, p.employee_id]); setQ(''); }} testID={`followers-add-${p.employee_id}`}>
          <Ionicons name="person-add-outline" size={14} color={TEAL} />
          <Text style={s.hitTxt}>{p.name} <Text style={s.hitMeta}>{p.employee_id}{p.department ? ` · ${p.department}` : ''}</Text></Text>
        </TouchableOpacity>
      ))}
      <View style={{ flexDirection: 'row', justifyContent: 'flex-end', gap: 8, marginTop: 10 }}>
        <TouchableOpacity onPress={onCancel} style={s.ghost} testID="followers-cancel"><Text style={s.ghostTxt}>Cancel</Text></TouchableOpacity>
        <TouchableOpacity onPress={onSave} disabled={busy} style={[s.primary, busy && { opacity: 0.6 }]} testID="followers-save">
          {busy ? <ActivityIndicator color="#fff" size="small" /> : <Text style={s.primaryTxt}>Save followers</Text>}
        </TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border, backgroundColor: Colors.cardBackground },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  note: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  err: { fontSize: 13, color: '#B91C1C', fontWeight: '600' },
  ro: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: '#FDE68A' },
  roTxt: { fontSize: 12, color: '#92400E', fontWeight: '600', flex: 1 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  cat: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 6 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 999, borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#F0FDFA', paddingHorizontal: 9, paddingVertical: 4 },
  chipOn: { backgroundColor: TEAL, borderColor: TEAL },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: '#134E4A' },
  none: { fontSize: 12, color: Colors.textSecondary, marginTop: 4 },
  named: { fontSize: 11, color: Colors.textSecondary, marginTop: 6 },
  editBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: '#99F6E4', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 5 },
  editTxt: { fontSize: 12, fontWeight: '800', color: TEAL },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 13.5, color: Colors.textPrimary, marginTop: 10 },
  hit: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 9, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  hitTxt: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  hitMeta: { fontSize: 11.5, fontWeight: '500', color: Colors.textSecondary },
  ghost: { borderRadius: 999, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 14, paddingVertical: 8 },
  ghostTxt: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  primary: { borderRadius: 999, backgroundColor: TEAL, paddingHorizontal: 16, paddingVertical: 8, minWidth: 120, alignItems: 'center' },
  primaryTxt: { fontSize: 13, fontWeight: '800', color: '#fff' },
});
