/** pt.611 — saved wordings for channel notices: my own · this channel's posters · the company list (HR / admins).
 *  Open the list, tap a wording and it is in the message box, ready to send or schedule. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, StyleSheet, TouchableOpacity, Pressable, Modal, ScrollView, KeyboardAvoidingView, Platform, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';

type Scope = 'mine' | 'channel' | 'company';
export interface Template { template_id: string; scope: Scope; title: string; text: string; important: boolean; can_edit: boolean }
interface Form { template_id?: string; title: string; text: string; important: boolean; scope: Scope }
const SCOPES: Scope[] = ['mine', 'channel', 'company'];
const HEAD: Record<Scope, string> = { mine: 'My wordings', channel: 'Shared in this channel', company: 'Company list' };
const WHO: Record<Scope, string> = { mine: 'Only me', channel: 'This channel’s posters', company: 'Company list' };

interface Props { visible: boolean; roomId: string; current: { text: string; important: boolean }; onPick: (t: Template) => void; onClose: () => void }

export function TemplatesSheet({ visible, roomId, current, onPick, onClose }: Props) {
  const [list, setList] = useState<Template[] | null>(null);
  const [canCompany, setCanCompany] = useState(false);
  const [form, setForm] = useState<Form | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get(`/chat/rooms/${roomId}/templates`)
    .then((r) => { setList(r.data.templates || []); setCanCompany(!!r.data.can_company); })
    .catch((e) => { setList([]); setErr(e?.response?.data?.detail || 'Could not load the saved wordings'); }), [roomId]);
  useEffect(() => { if (visible) { setForm(null); setErr(''); load(); } }, [visible, load]);

  const save = async () => {
    if (!form) return;
    if (!form.title.trim() || !form.text.trim()) return setErr('Give the wording a short name and its text');
    setBusy(true); setErr('');
    try {
      const body = { title: form.title.trim(), text: form.text.trim(), important: form.important, scope: form.scope };
      await api.post(form.template_id ? `/chat/templates/${form.template_id}` : `/chat/rooms/${roomId}/templates`, body);
      setForm(null); await load();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the wording'); } finally { setBusy(false); }
  };
  const remove = async (t: Template) => {
    if (!(await confirmDialog('Remove this saved wording?', t.scope === 'mine' ? `“${t.title}” will leave your list.` : `“${t.title}” will leave the list for everyone who uses it.`, 'Remove'))) return;
    try { await api.post(`/chat/templates/${t.template_id}/remove`); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not remove the wording'); }
    load();
  };
  const set = (p: Partial<Form>) => setForm((f) => (f ? { ...f, ...p } : f));

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <Pressable style={s.overlay} onPress={onClose}>
          <Pressable style={s.sheet} onPress={() => {}} testID="chat-templates-sheet">
            <Text style={s.title}>{form ? (form.template_id ? 'Change the saved wording' : 'Save a new wording') : 'Saved wordings'}</Text>
            {form ? (
              <>
                <TextInput style={s.input} value={form.title} onChangeText={(v) => set({ title: v })} maxLength={60} placeholder="Short name, e.g. Stock audit reminder" placeholderTextColor={Colors.textSecondary} testID="chat-template-title" />
                <TextInput style={[s.input, s.text]} value={form.text} onChangeText={(v) => set({ text: v })} multiline maxLength={4000} placeholder="The notice" placeholderTextColor={Colors.textSecondary} testID="chat-template-text" />
                <TouchableOpacity style={s.toggle} onPress={() => set({ important: !form.important })} testID="chat-template-important">
                  <Ionicons name={form.important ? 'checkbox' : 'square-outline'} size={20} color={form.important ? '#F59E0B' : Colors.textSecondary} /><Text style={s.toggleTxt}>Mark as Important</Text>
                </TouchableOpacity>
                <Text style={s.label}>Who can use it</Text>
                <View style={s.chips}>
                  {SCOPES.filter((k) => (form.template_id ? k === form.scope : k !== 'company' || canCompany)).map((k) => (
                    <TouchableOpacity key={k} style={[s.chip, form.scope === k && s.chipOn]} onPress={() => set({ scope: k })} testID={`chat-template-scope-${k}`}>
                      <Text style={[s.chipTxt, form.scope === k && { color: '#fff' }]}>{WHO[k]}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </>
            ) : !list ? <ActivityIndicator color={Colors.primary} style={{ margin: 20 }} /> : (
              <ScrollView style={{ flexGrow: 0 }} keyboardShouldPersistTaps="handled">
                {!list.length && <Text style={s.empty} testID="chat-templates-empty">Nothing saved yet. Save the notices you send often — the next time they take two taps.</Text>}
                {SCOPES.map((k) => [k, list.filter((t) => t.scope === k)] as [Scope, Template[]]).filter(([, rows]) => rows.length).map(([k, rows]) => (
                  <View key={k} testID={`chat-templates-${k}`}>
                    <Text style={s.head}>{HEAD[k]}</Text>
                    {rows.map((t) => (
                      <View key={t.template_id} style={s.item}>
                        <TouchableOpacity style={{ flex: 1 }} onPress={() => onPick(t)} testID={`chat-template-${t.template_id}`}>
                          <Text style={s.itemTitle} numberOfLines={1}>{t.important ? '❗ ' : ''}{t.title}</Text>
                          <Text style={s.itemTxt} numberOfLines={2}>{t.text}</Text>
                        </TouchableOpacity>
                        {t.can_edit && (
                          <>
                            <TouchableOpacity style={s.icon} onPress={() => { setErr(''); setForm({ ...t }); }} testID={`chat-template-edit-${t.template_id}`}><Ionicons name="create-outline" size={19} color={Colors.primaryDark} /></TouchableOpacity>
                            <TouchableOpacity style={s.icon} onPress={() => remove(t)} testID={`chat-template-remove-${t.template_id}`}><Ionicons name="trash-outline" size={19} color="#B91C1C" /></TouchableOpacity>
                          </>
                        )}
                      </View>
                    ))}
                  </View>
                ))}
              </ScrollView>
            )}
            {!!err && <Text style={s.err} testID="chat-template-error">{err}</Text>}
            <View style={s.btns}>
              <TouchableOpacity style={[s.btn, s.ghost]} onPress={form ? () => { setForm(null); setErr(''); } : onClose} testID={form ? 'chat-template-back' : 'chat-templates-close'}>
                <Text style={[s.btnTxt, { color: Colors.textPrimary }]}>{form ? 'Back' : 'Close'}</Text>
              </TouchableOpacity>
              {form ? (
                <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="chat-template-save"><Text style={s.btnTxt}>Save</Text></TouchableOpacity>
              ) : (
                <TouchableOpacity style={s.btn} onPress={() => { setErr(''); setForm({ title: '', text: current.text, important: current.important, scope: 'mine' }); }} testID="chat-template-new">
                  <Ionicons name="add" size={18} color="#fff" /><Text style={s.btnTxt}>Save a new wording</Text>
                </TouchableOpacity>
              )}
            </View>
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.3)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, gap: 8, maxHeight: '85%' },
  title: { fontSize: 15.5, fontWeight: '800', color: Colors.textPrimary },
  head: { fontSize: 11.5, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase', marginTop: 10 },
  empty: { fontSize: 13, color: Colors.textSecondary, paddingVertical: 14 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingLeft: 10, paddingVertical: 8, marginTop: 6 },
  itemTitle: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  itemTxt: { fontSize: 12.5, color: Colors.textSecondary, marginTop: 1 },
  icon: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center' },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14.5, color: Colors.textPrimary },
  text: { minHeight: 90, maxHeight: 170, textAlignVertical: 'top' },
  label: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  toggle: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  toggleTxt: { fontSize: 13.5, fontWeight: '600', color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, backgroundColor: '#FDF2F5' },
  chipOn: { backgroundColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.primaryDark },
  err: { fontSize: 12.5, fontWeight: '700', color: '#B91C1C' },
  btns: { flexDirection: 'row', gap: 10, marginTop: 6 },
  btn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, borderRadius: 999, paddingVertical: 12 },
  ghost: { backgroundColor: '#F3F4F6' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13.5 },
});
