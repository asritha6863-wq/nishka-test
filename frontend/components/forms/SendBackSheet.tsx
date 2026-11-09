import React, { useState } from 'react';
import { ActivityIndicator, Modal, Platform, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { formAPI } from '../../services/api';
import { showAlert } from '../../utils/dialog';

// pt.482/483 — HR / holding approver sends one or MANY submissions back to their employees with one note (WhatsApp + bell)
export const SendBackSheet: React.FC<{ responseIds: string[]; label: string; formTitle?: string; actorId?: string; onClose: () => void; onDone: (result: any) => void }> =
  ({ responseIds, label, formTitle, actorId, onClose, onDone }) => {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const many = responseIds.length > 1;
  const go = async () => {
    if (note.trim().length < 3) { showAlert('Add a note', `Tell ${many ? 'them' : 'the employee'} what to change.`); return; }
    setBusy(true);
    try {
      const r = many ? await formAPI.sendBackBulk(responseIds, note.trim(), actorId) : await formAPI.sendBackResponse(responseIds[0], note.trim(), actorId);
      onDone(r.data);
    } catch (e: any) {
      showAlert('Could not send back', e?.response?.data?.detail || 'Try again');
    } finally { setBusy(false); }
  };
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.backdrop}>
        <View style={st.sheet} testID="send-back-sheet">
          <View style={st.head}>
            <View style={{ flex: 1 }}>
              <Text style={st.title}>Send back to {label}</Text>
              {!!formTitle && <Text style={st.sub} numberOfLines={1}>{formTitle}</Text>}
            </View>
            <TouchableOpacity onPress={onClose} testID="send-back-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity>
          </View>
          <Text style={st.hint}>
            {many ? 'Their answers stay; each form reopens for its employee to update and resubmit. ' : 'Their answers stay; the form reopens for them to update and resubmit. '}
            Any approval in progress restarts. {many ? 'Each person gets' : 'They get'} a WhatsApp and an in-app notice with your note.
          </Text>
          <TextInput style={st.input} value={note} onChangeText={setNote} placeholder={many ? 'What should they all change?' : 'What should they change?'} placeholderTextColor={Colors.textDisabled} multiline autoFocus testID="send-back-note" />
          <TouchableOpacity style={st.btn} onPress={go} disabled={busy} testID="send-back-confirm">
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={st.btnTxt}>{many ? `Send ${responseIds.length} back for re-editing` : 'Send back for re-editing'}</Text>}
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
};

const st = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.background, borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 18, paddingBottom: Platform.OS === 'ios' ? 34 : 18 },
  head: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, marginBottom: 8 },
  title: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  hint: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17, marginBottom: 10 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 80, fontSize: 14, color: Colors.textPrimary, backgroundColor: Colors.cardBackground, textAlignVertical: 'top' },
  btn: { marginTop: 14, backgroundColor: '#B45309', borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
});
