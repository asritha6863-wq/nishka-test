/** pt.610 — who has seen a message (name + employee ID only). For an @all message its sender and the chat's leaders can remind the rest. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Pressable, Modal, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { dayLabel, hhmm } from '../../services/chat';

interface Row { employee_id: string; name: string; read_at?: string | null }
interface Info { read: Row[]; not_read: Row[]; mention_all: boolean; can_remind: boolean; remind_again_at?: string | null }

export function SeenSheet({ messageId, onClose }: { messageId: string | null; onClose: () => void }) {
  const [info, setInfo] = useState<Info | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setInfo(null); setNote('');
    if (messageId) api.get(`/chat/messages/${messageId}/info`).then((r) => setInfo(r.data)).catch(() => setNote('Could not load who has seen it'));
  }, [messageId]);

  const remind = async () => {
    setBusy(true);
    try {
      const n = (await api.post(`/chat/messages/${messageId}/remind`)).data.reminded;
      setNote(n ? `Reminder sent to ${n} ${n === 1 ? 'person' : 'people'}` : 'Everyone has seen it');
      setInfo((i) => (i ? { ...i, can_remind: false } : i));
    } catch (e: any) { setNote(e?.response?.data?.detail || 'Could not send the reminder'); } finally { setBusy(false); }
  };
  const left = info?.not_read.length || 0;
  const word = info?.mention_all ? 'Seen' : 'Read';
  return (
    <Modal visible={!!messageId} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={s.overlay} onPress={onClose}>
        <Pressable style={s.sheet} onPress={() => {}} testID="chat-msg-info">
          {!info && !note && <ActivityIndicator color={Colors.primary} style={{ margin: 20 }} />}
          {info && (
            <ScrollView style={{ flexGrow: 0 }}>
              <Text style={s.head} testID="chat-seen-head">{word} by {info.read.length} of {info.read.length + left}</Text>
              {info.read.map((r) => (
                <View key={r.employee_id} style={s.row} testID={`chat-seen-yes-${r.employee_id}`}>
                  <Ionicons name="checkmark-done" size={15} color="#0EA5E9" />
                  <Text style={s.name} numberOfLines={1}>{r.name}</Text><Text style={s.id}>#{r.employee_id}</Text>
                  <Text style={s.when}>{dayLabel(r.read_at || '')} {hhmm(r.read_at || '')}</Text>
                </View>
              ))}
              <Text style={[s.head, { marginTop: 12 }]}>Not {word.toLowerCase()} yet · {left}</Text>
              {info.not_read.map((r) => (
                <View key={r.employee_id} style={s.row} testID={`chat-seen-no-${r.employee_id}`}>
                  <Ionicons name="ellipse-outline" size={13} color={Colors.textSecondary} />
                  <Text style={s.name} numberOfLines={1}>{r.name}</Text><Text style={s.id}>#{r.employee_id}</Text>
                </View>
              ))}
            </ScrollView>
          )}
          {!!note && <Text style={s.note} testID="chat-remind-note">{note}</Text>}
          {info?.can_remind && left > 0 && (info.remind_again_at ? (
            <Text style={s.wait} testID="chat-remind-wait">A reminder already went out — the next one can go after {hhmm(info.remind_again_at)}</Text>
          ) : (
            <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={remind} testID="chat-remind-btn">
              <Ionicons name="notifications-outline" size={17} color="#fff" />
              <Text style={s.btnTxt}>Remind {left} {left === 1 ? 'person' : 'people'}</Text>
            </TouchableOpacity>
          ))}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.3)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, maxHeight: '75%' },
  head: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 7, paddingVertical: 5 },
  name: { flexShrink: 1, fontSize: 13.5, fontWeight: '600', color: Colors.textPrimary },
  id: { fontSize: 12, color: Colors.textSecondary },
  when: { marginLeft: 'auto', fontSize: 11.5, color: Colors.textSecondary },
  note: { fontSize: 13, fontWeight: '700', color: Colors.primaryDark, marginTop: 10 },
  wait: { fontSize: 12.5, color: Colors.textSecondary, marginTop: 10 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: Colors.primary, borderRadius: 999, paddingVertical: 12, marginTop: 12 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
});
