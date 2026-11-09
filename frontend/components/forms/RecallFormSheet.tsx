import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Modal, Platform, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api, formAPI } from '../../services/api';
import { confirmDialog, showAlert } from '../../utils/dialog';

// pt.482 — recall a published form: keep answers (wording-only edits) · reopen for everyone · start fresh (delete)
type Mode = 'keep' | 'reopen' | 'reset';
const MODES: { key: Mode; title: string; sub: string; icon: any; tone: string }[] = [
  { key: 'keep', title: 'Keep every submission', sub: 'Answers stay as they are. You can fix wording / instructions and republish — question types, marks and count are locked.', icon: 'lock-closed-outline', tone: '#15803D' },
  { key: 'reopen', title: 'Keep answers, reopen for everyone', sub: 'Every submitted form goes back to its employee to update and resubmit after you republish. Approvals in progress are reset.', icon: 'refresh-circle-outline', tone: '#B45309' },
  { key: 'reset', title: 'Start fresh', sub: 'Deletes ALL submissions and assignments. You rebuild the form freely and publish it again. Cannot be undone.', icon: 'trash-outline', tone: '#B91C1C' },
];

export const RecallFormSheet: React.FC<{ form: any; actorId: string; onClose: () => void; onDone: (result: any) => void }> = ({ form, actorId, onClose, onDone }) => {
  const [mode, setMode] = useState<Mode>('keep');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [prog, setProg] = useState<any>(null);
  useEffect(() => { api.get(`/forms/${form.form_id}/progress`).then((r) => setProg(r.data)).catch(() => setProg({ total: 0, filled: 0 })); }, [form.form_id]);

  const go = async () => {
    if (mode === 'reset') {
      const ok = await confirmDialog('Delete all submissions?', `${prog?.filled ?? 'All'} submitted forms and the assignment list for “${form.title}” will be deleted permanently.`, 'Delete & recall');
      if (!ok) return;
    }
    setBusy(true);
    try {
      const r = await formAPI.recallForm(form.form_id, actorId, reason.trim() || undefined, mode);
      onDone(r.data);
    } catch (e: any) {
      showAlert('Could not recall', e?.response?.data?.detail || 'Try again');
    } finally { setBusy(false); }
  };

  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.backdrop}>
        <View style={st.sheet} testID="recall-sheet">
          <View style={st.head}>
            <View style={{ flex: 1 }}>
              <Text style={st.title}>Recall form</Text>
              <Text style={st.sub} numberOfLines={2}>{form.title}</Text>
            </View>
            <TouchableOpacity onPress={onClose} testID="recall-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <ScrollView style={{ maxHeight: 520 }} keyboardShouldPersistTaps="handled">
            <View style={st.stats} testID="recall-stats">
              {prog ? (
                <Text style={st.statsTxt}>{prog.total} assigned · <Text style={{ fontWeight: '700' }}>{prog.filled} submitted</Text> · {prog.pending} not yet filled</Text>
              ) : <ActivityIndicator size="small" color={Colors.primary} />}
            </View>
            <Text style={st.label}>What happens to the submissions already in?</Text>
            {MODES.map((m) => (
              <TouchableOpacity key={m.key} style={[st.card, mode === m.key && { borderColor: m.tone, backgroundColor: m.tone + '0D' }]} onPress={() => setMode(m.key)} testID={`recall-mode-${m.key}`}>
                <Ionicons name={m.icon} size={20} color={m.tone} style={{ marginTop: 2 }} />
                <View style={{ flex: 1 }}>
                  <Text style={[st.cardTitle, mode === m.key && { color: m.tone }]}>{m.title}</Text>
                  <Text style={st.cardSub}>{m.sub}</Text>
                </View>
                <Ionicons name={mode === m.key ? 'radio-button-on' : 'radio-button-off'} size={20} color={mode === m.key ? m.tone : Colors.border} />
              </TouchableOpacity>
            ))}
            <Text style={st.label}>Reason (shown to staff)</Text>
            <TextInput style={st.input} value={reason} onChangeText={setReason} placeholder="e.g. Q4 wording was unclear — fixing and republishing" placeholderTextColor={Colors.textDisabled} multiline testID="recall-reason" />
            <View style={st.who}>
              <Ionicons name="logo-whatsapp" size={16} color="#15803D" />
              <Text style={st.whoTxt}>
                WhatsApp + in-app notice goes to {prog?.pending ?? '…'} who have not filled it, {prog?.filled ?? '…'} who submitted
                {mode === 'keep' ? ' (answers kept)' : mode === 'reopen' ? ' (will re-edit after republish)' : ' (submission withdrawn)'}, and every approver holding one of these forms.
              </Text>
            </View>
            <Text style={st.next}>Next: edit the form → Resubmit → COO approves → Publish again{mode !== 'reset' ? ' (same people, no re-selection)' : ''}.</Text>
          </ScrollView>
          <TouchableOpacity style={[st.btn, mode === 'reset' && { backgroundColor: '#B91C1C' }]} onPress={go} disabled={busy} testID="recall-confirm">
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={st.btnTxt}>{mode === 'reset' ? 'Delete everything & recall' : 'Recall form'}</Text>}
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
};

const st = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.background, borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 18, paddingBottom: Platform.OS === 'ios' ? 34 : 18, maxHeight: '92%' },
  head: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, marginBottom: 10 },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  stats: { backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 10, borderWidth: 1, borderColor: Colors.border, marginBottom: 6 },
  statsTxt: { fontSize: 13, color: Colors.textPrimary },
  label: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5, marginTop: 12, marginBottom: 6 },
  card: { flexDirection: 'row', gap: 10, alignItems: 'flex-start', borderWidth: 1.5, borderColor: Colors.border, borderRadius: 12, padding: 12, marginBottom: 8, backgroundColor: Colors.cardBackground },
  cardTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  cardSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 3, lineHeight: 17 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 60, fontSize: 14, color: Colors.textPrimary, backgroundColor: Colors.cardBackground, textAlignVertical: 'top' },
  who: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', marginTop: 12, backgroundColor: '#F0FDF4', borderRadius: 10, padding: 10 },
  whoTxt: { flex: 1, fontSize: 12, color: '#166534', lineHeight: 17 },
  next: { fontSize: 12, color: Colors.textSecondary, marginTop: 10, fontStyle: 'italic' },
  btn: { marginTop: 14, backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
});
