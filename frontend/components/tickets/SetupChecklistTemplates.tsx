/** pt.318 — Default setup checklists (software / hardware / mixed) that every new IT setup ticket starts with. IT Head & admins edit; others read. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate } from './ticks';
import { ItemStepsEditor, RoleProfilesEditor } from './SetupExtrasEditor';

type Kind = 'software' | 'hardware' | 'mixed';
const KINDS: Kind[] = ['software', 'hardware', 'mixed'];
const TEAL = '#0F766E';

export function SetupChecklistTemplates({ compact }: { compact?: boolean }) {
  const [data, setData] = useState<any>(null);
  const [kind, setKind] = useState<Kind>('software');
  const [draft, setDraft] = useState<string[]>([]);
  const [newLabel, setNewLabel] = useState('');
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const load = async () => {
    try { const r = await api.get('/tickets/setup/checklist-templates'); setData(r.data); setDraft(r.data.templates[kind] || []); setDirty(false); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the default lists'); }
  };
  useEffect(() => { load(); }, []);
  useEffect(() => { if (data) { setDraft(data.templates[kind] || []); setDirty(false); setNewLabel(''); } }, [kind]);

  const canEdit = !!data?.can_edit;
  const add = () => { const v = newLabel.trim(); if (!v) return; setDraft([...draft, v]); setNewLabel(''); setDirty(true); };
  const move = (i: number, d: number) => { const j = i + d; if (j < 0 || j >= draft.length) return; const n = [...draft]; [n[i], n[j]] = [n[j], n[i]]; setDraft(n); setDirty(true); };
  const save = async (restore = false) => {
    const list = restore ? [] : [...draft, ...(newLabel.trim() ? [newLabel.trim()] : [])];
    if (!restore && list.length === 0) { notify('Empty list', 'Add at least one item, or use “Restore default”.'); return; }
    setBusy(true);
    try { const r = await api.put('/tickets/setup/checklist-templates', { [kind]: list }); setData(r.data); setDraft(r.data.templates[kind] || []); setNewLabel(''); setDirty(false); notify('Saved', restore ? 'Default list restored.' : 'New setup tickets will start with this list.'); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save'); } finally { setBusy(false); }
  };

  if (err) return <Text style={styles.err} testID="templates-error">{err}</Text>;
  if (!data) return <ActivityIndicator color={TEAL} style={{ marginVertical: 12 }} />;
  return (
    <View style={{ gap: 10 }} testID="checklist-templates">
      <View style={styles.tabs}>
        {KINDS.map((k) => (
          <TouchableOpacity key={k} style={[styles.tab, kind === k && styles.tabOn]} onPress={() => setKind(k)} testID={`templates-tab-${k}`}>
            <Text style={[styles.tabTxt, kind === k && styles.tabTxtOn]}>{data.kind_labels?.[k] || k}</Text>
            {data.custom?.[k] && <View style={styles.dot} />}
          </TouchableOpacity>
        ))}
      </View>
      <Text style={styles.hint} testID="templates-hint">{data.custom?.[kind] ? `Customised list${data.updated?.at ? ` · last changed ${uaeDate(data.updated.at)} by ${data.updated.by_name || data.updated.by}` : ''}` : 'Using the built-in default list'}. Changes apply to new tickets only — open tickets keep their own list.</Text>
      {draft.map((label, i) => (
        <View key={`${i}-${label}`} style={styles.row} testID={`templates-item-${i}`}>
          <Text style={styles.num}>{i + 1}.</Text>
          {canEdit ? (
            <TextInput style={styles.input} value={label} onChangeText={(v) => { setDraft(draft.map((x, j) => (j === i ? v : x))); setDirty(true); }} testID={`templates-input-${i}`} />
          ) : <Text style={[styles.input, { borderColor: 'transparent' }]}>{label}</Text>}
          {canEdit && (
            <>
              <TouchableOpacity onPress={() => move(i, -1)} disabled={i === 0} testID={`templates-up-${i}`}><Ionicons name="chevron-up" size={18} color={i === 0 ? Colors.textDisabled : TEAL} /></TouchableOpacity>
              <TouchableOpacity onPress={() => move(i, 1)} disabled={i === draft.length - 1} testID={`templates-down-${i}`}><Ionicons name="chevron-down" size={18} color={i === draft.length - 1 ? Colors.textDisabled : TEAL} /></TouchableOpacity>
              <TouchableOpacity onPress={() => { setDraft(draft.filter((_, j) => j !== i)); setDirty(true); }} testID={`templates-remove-${i}`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>
            </>
          )}
        </View>
      ))}
      {canEdit ? (
        <>
          <View style={styles.row}>
            <Ionicons name="add" size={18} color={TEAL} />
            <TextInput style={styles.input} value={newLabel} onChangeText={setNewLabel} placeholder="Add an item — e.g. VPN profile installed" placeholderTextColor={Colors.textDisabled} onSubmitEditing={add} testID="templates-add-input" />
            <TouchableOpacity onPress={add} testID="templates-add-btn"><Ionicons name="add-circle" size={22} color={TEAL} /></TouchableOpacity>
          </View>
          <View style={styles.actions}>
            {data.custom?.[kind] && <TouchableOpacity onPress={() => save(true)} disabled={busy} testID="templates-restore-btn"><Text style={styles.link}>Restore default</Text></TouchableOpacity>}
            <View style={{ flex: 1 }} />
            <TouchableOpacity style={[styles.btn, { backgroundColor: dirty || newLabel.trim() ? TEAL : '#9CA3AF' }]} onPress={() => save(false)} disabled={busy || (!dirty && !newLabel.trim())} testID="templates-save-btn">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Save list</Text>}
            </TouchableOpacity>
          </View>
        </>
      ) : (
        <Text style={styles.hint} testID="templates-readonly">Only the IT Head or an admin can change these lists.</Text>
      )}
      {!compact && <Text style={styles.hint}>Software = user ID / access requests · Hardware = devices · Mixed = device + logins. Up to 25 items per list.</Text>}
    </View>
  );
}

type Section = 'kinds' | 'items' | 'profiles';
const SECTIONS: { key: Section; label: string; icon: any }[] = [{ key: 'kinds', label: 'Kind lists', icon: 'list-outline' }, { key: 'items', label: 'Item steps', icon: 'laptop-outline' }, { key: 'profiles', label: 'Role profiles & kits', icon: 'people-outline' }];

/** pt.329 — three sections: kind lists · per-item steps · role access profiles (+ new-joiner kits). Inline (Admin Settings) or in the modal (ticket page). */
export function SetupTemplatesTabs({ active }: { active?: boolean }) {
  const [section, setSection] = useState<Section>('kinds');
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState('');
  const load = async () => { try { const r = await api.get('/tickets/setup/checklist-templates'); setData(r.data); setErr(''); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); } };
  useEffect(() => { if (active !== false) load(); }, [active]);
  return (
    <View style={{ gap: 10 }} testID="templates-tabs">
      <View style={styles.tabs}>
        {SECTIONS.map((s) => (
          <TouchableOpacity key={s.key} style={[styles.tab, section === s.key && styles.tabOn]} onPress={() => setSection(s.key)} testID={`templates-section-${s.key}`}>
            <Ionicons name={s.icon} size={13} color={section === s.key ? '#fff' : Colors.textSecondary} />
            <Text style={[styles.tabTxt, section === s.key && styles.tabTxtOn]}>{s.label}</Text>
          </TouchableOpacity>
        ))}
      </View>
      {section === 'kinds' && <SetupChecklistTemplates />}
      {section !== 'kinds' && (err ? <Text style={styles.err}>{err}</Text> : !data ? <ActivityIndicator color={TEAL} style={{ marginVertical: 12 }} /> : section === 'items' ? <ItemStepsEditor data={data} reload={load} /> : <RoleProfilesEditor data={data} reload={load} />)}
    </View>
  );
}

export function SetupChecklistTemplatesModal({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.overlay}>
        <View style={styles.sheet} testID="templates-modal">
          <View style={styles.sheetHead}>
            <Ionicons name="construct-outline" size={18} color={TEAL} />
            <Text style={styles.sheetTitle}>IT setup templates</Text>
            <TouchableOpacity onPress={onClose} testID="templates-close"><Ionicons name="close" size={24} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          <ScrollView contentContainerStyle={{ padding: 14 }} keyboardShouldPersistTaps="handled"><SetupTemplatesTabs active={visible} /></ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  tabs: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  tab: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  tabOn: { backgroundColor: TEAL, borderColor: TEAL },
  tabTxt: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary },
  tabTxtOn: { color: '#fff' },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#F59E0B' },
  hint: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', lineHeight: 16 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { width: 20, fontSize: 12, color: Colors.textSecondary, fontWeight: '700', textAlign: 'right' },
  input: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#fff' },
  actions: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  btn: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, minWidth: 90, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  link: { color: '#B45309', fontSize: 12.5, fontWeight: '700' },
  err: { color: '#B91C1C', fontSize: 13 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#F8FAFC', borderTopLeftRadius: 18, borderTopRightRadius: 18, maxHeight: '90%' },
  sheetHead: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 14, borderBottomWidth: 1, borderBottomColor: Colors.border },
  sheetTitle: { flex: 1, fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
});
