/** pt.317 — IT setup ticket: the tick-list IT works through; the requester watches progress. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate, uaeTime, shortName } from './ticks';
import { SetupChecklistTemplatesModal } from './SetupChecklistTemplates';

export interface ChecklistItem { item_id: string; label: string; group?: string | null; done: boolean; done_by?: string | null; done_by_name?: string | null; done_at?: string | null }
const TEAL = '#0F766E';

export function SetupChecklist({ ticketId, items, isITSide, frozen, onChanged }: { ticketId: string; items: ChecklistItem[]; isITSide: boolean; frozen: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [templates, setTemplates] = useState(false);
  const [draft, setDraft] = useState<{ item_id?: string; label: string }[]>([]);
  const [newLabel, setNewLabel] = useState('');
  const done = items.filter((i) => i.done).length;
  const pct = items.length ? Math.round((done / items.length) * 100) : 0;
  const canTick = isITSide && !frozen;

  const tick = async (it: ChecklistItem) => {
    setBusy(it.item_id);
    try { await api.post(`/tickets/${ticketId}/setup-checklist/${it.item_id}`, { done: !it.done }); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not update the item'); } finally { setBusy(null); }
  };
  const startEdit = () => { setDraft(items.map((i) => ({ item_id: i.item_id, label: i.label }))); setNewLabel(''); setEditing(true); };
  const save = async () => {
    const list = [...draft, ...(newLabel.trim() ? [{ label: newLabel.trim() }] : [])];
    setBusy('save');
    try { await api.put(`/tickets/${ticketId}/setup-checklist`, { items: list }); setEditing(false); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save the list'); } finally { setBusy(null); }
  };

  return (
    <View style={styles.card} testID="setup-checklist">
      <View style={styles.head}>
        <Ionicons name="checkbox-outline" size={18} color={TEAL} />
        <Text style={styles.title}>Setup checklist</Text>
        <Text style={styles.progress} testID="setup-progress">{done}/{items.length}</Text>
        {canTick && !editing && (
          <TouchableOpacity onPress={startEdit} testID="setup-edit-btn" style={styles.editBtn}><Ionicons name="create-outline" size={15} color={TEAL} /><Text style={styles.editTxt}>Edit list</Text></TouchableOpacity>
        )}
      </View>
      <View style={styles.bar}><View style={[styles.fill, { width: `${pct}%` as any, backgroundColor: pct === 100 ? '#16A34A' : TEAL }]} /></View>
      {!editing ? items.map((it) => (
        <TouchableOpacity key={it.item_id} style={styles.row} disabled={!canTick || busy === it.item_id} onPress={() => tick(it)} testID={`setup-check-${it.item_id}`} accessibilityState={{ checked: it.done }}>
          {busy === it.item_id ? <ActivityIndicator size="small" color={TEAL} /> : <Ionicons name={it.done ? 'checkmark-circle' : 'ellipse-outline'} size={22} color={it.done ? '#16A34A' : canTick ? TEAL : Colors.textDisabled} />}
          <View style={{ flex: 1 }}>
            <Text style={[styles.label, it.done && styles.labelDone]}>{it.label}</Text>
            {!!it.group && <Text style={styles.meta} testID={`setup-group-${it.item_id}`}>{it.group}</Text>}
            {it.done && !!it.done_at && <Text style={styles.meta}>{shortName(it.done_by_name)} · {uaeDate(it.done_at)} {uaeTime(it.done_at)}</Text>}
          </View>
        </TouchableOpacity>
      )) : (
        <View style={{ gap: 6 }} testID="setup-edit-list">
          {draft.map((d, i) => (
            <View key={d.item_id || `n${i}`} style={styles.editRow}>
              <TextInput style={styles.input} value={d.label} onChangeText={(v) => setDraft(draft.map((x, j) => (j === i ? { ...x, label: v } : x)))} testID={`setup-item-input-${d.item_id || i}`} />
              <TouchableOpacity onPress={() => setDraft(draft.filter((_, j) => j !== i))} testID={`setup-remove-${d.item_id || i}`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>
            </View>
          ))}
          <View style={styles.editRow}>
            <TextInput style={styles.input} value={newLabel} onChangeText={setNewLabel} placeholder="Add an item — e.g. VPN profile installed" placeholderTextColor={Colors.textDisabled} testID="setup-add-input"
              onSubmitEditing={() => { if (newLabel.trim()) { setDraft([...draft, { label: newLabel.trim() }]); setNewLabel(''); } }} />
            <TouchableOpacity onPress={() => { if (newLabel.trim()) { setDraft([...draft, { label: newLabel.trim() }]); setNewLabel(''); } }} testID="setup-add-btn"><Ionicons name="add-circle" size={22} color={TEAL} /></TouchableOpacity>
          </View>
          <View style={{ flexDirection: 'row', gap: 8, justifyContent: 'flex-end' }}>
            <TouchableOpacity style={[styles.btn, { backgroundColor: '#E5E7EB' }]} onPress={() => setEditing(false)} testID="setup-cancel-btn"><Text style={[styles.btnTxt, { color: Colors.textPrimary }]}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={[styles.btn, { backgroundColor: TEAL }]} onPress={save} disabled={busy === 'save'} testID="setup-save-btn">{busy === 'save' ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Save list</Text>}</TouchableOpacity>
          </View>
        </View>
      )}
      {!isITSide && done < items.length && <Text style={styles.hint} testID="setup-hint">IT ticks each step as it is done — you will be told when everything is ready.</Text>}
      {isITSide && !frozen && done < items.length && <Text style={styles.hint} testID="setup-hint">Tick every item before handing over — the hand-over stays locked until then.</Text>}
      {isITSide && (
        <TouchableOpacity onPress={() => setTemplates(true)} style={{ alignSelf: 'flex-start' }} testID="setup-templates-link">
          <Text style={styles.templatesLink}>Default lists for new setup tickets ›</Text>
        </TouchableOpacity>
      )}
      <SetupChecklistTemplatesModal visible={templates} onClose={() => setTemplates(false)} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: TEAL + '0D', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: TEAL + '40', gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: TEAL, flex: 1 },
  progress: { fontSize: 13, fontWeight: '900', color: TEAL, fontVariant: ['tabular-nums'] },
  editBtn: { flexDirection: 'row', alignItems: 'center', gap: 3, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 999, backgroundColor: TEAL + '15' },
  editTxt: { fontSize: 11, fontWeight: '800', color: TEAL },
  bar: { height: 6, borderRadius: 3, backgroundColor: TEAL + '22', overflow: 'hidden' },
  fill: { height: 6, borderRadius: 3 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6 },
  label: { fontSize: 13.5, color: Colors.textPrimary, fontWeight: '600' },
  labelDone: { color: Colors.textSecondary, textDecorationLine: 'line-through', fontWeight: '500' },
  meta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  editRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  input: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#fff' },
  btn: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, minWidth: 90, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  hint: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic' },
  templatesLink: { fontSize: 11.5, color: TEAL, fontWeight: '700' },
});
