/** pt.610 — who has seen a message (name + employee ID only). For an @all or Important message (pt.611) its sender and the chat's leaders can
 *  remind the rest (once an hour), and the sender can set an automatic nudge. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Pressable, Modal, ScrollView, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { dayLabel, hhmm } from '../../services/chat';
import { NudgePicker, Nudge, NO_NUDGE } from './NudgePicker';

interface Row { employee_id: string; name: string; read_at?: string | null }
interface Auto { hours: number; times: number; sent: number; next_at: string }
interface Info { read: Row[]; not_read: Row[]; mention_all: boolean; tracked?: boolean; can_remind: boolean; remind_again_at?: string | null; can_nudge?: boolean; auto_remind?: Auto | null }

export function SeenSheet({ messageId, onClose }: { messageId: string | null; onClose: () => void }) {
  const [info, setInfo] = useState<Info | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [nudge, setNudge] = useState<Nudge>(NO_NUDGE);
  useEffect(() => {
    setInfo(null); setNote(''); setNudge(NO_NUDGE);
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
  const saveNudge = async (n: Nudge) => {
    setBusy(true);
    try {
      const auto = (await api.post(`/chat/messages/${messageId}/nudge`, n)).data.auto_remind;
      setInfo((i) => (i ? { ...i, auto_remind: auto } : i)); setNudge(NO_NUDGE);
      setNote(auto ? 'Automatic nudge set' : 'Automatic nudge stopped');
    } catch (e: any) { setNote(e?.response?.data?.detail || 'Could not save the automatic nudge'); } finally { setBusy(false); }
  };
  const left = info?.not_read.length || 0;
  const word = info?.tracked || info?.mention_all ? 'Seen' : 'Read';
  const auto = info?.auto_remind;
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
            <Text style={s.wait} testID="chat-remind-wait">A reminder went out in the last hour — the next one can go after {hhmm(info.remind_again_at)}</Text>
          ) : (
            <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={remind} testID="chat-remind-btn">
              <Ionicons name="notifications-outline" size={17} color="#fff" />
              <Text style={s.btnTxt}>Remind {left} {left === 1 ? 'person' : 'people'}</Text>
            </TouchableOpacity>
          ))}
          {info?.can_nudge && left > 0 && (auto ? (
            <View style={s.auto} testID="chat-nudge-status">
              <Ionicons name="alarm-outline" size={16} color={Colors.primaryDark} />
              <Text style={s.autoTxt}>Automatic nudge {dayLabel(auto.next_at).toLowerCase()} at {hhmm(auto.next_at)}{auto.times > 1 ? ` · ${auto.sent} of ${auto.times} sent` : ''}</Text>
              <TouchableOpacity disabled={busy} onPress={() => saveNudge(NO_NUDGE)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} testID="chat-nudge-stop"><Text style={s.stop}>Stop</Text></TouchableOpacity>
            </View>
          ) : (
            <View style={s.set}>
              <NudgePicker value={nudge} onChange={setNudge} />
              {nudge.hours > 0 && (
                <TouchableOpacity style={[s.btn, s.ghost, busy && { opacity: 0.6 }]} disabled={busy} onPress={() => saveNudge(nudge)} testID="chat-nudge-save">
                  <Ionicons name="alarm-outline" size={17} color={Colors.primaryDark} /><Text style={[s.btnTxt, { color: Colors.primaryDark }]}>Set automatic nudge</Text>
                </TouchableOpacity>
              )}
            </View>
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
  ghost: { backgroundColor: '#FDF2F5', marginTop: 8 },
  set: { marginTop: 14 },
  auto: { flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 12, backgroundColor: '#FDF2F5', borderRadius: 12, paddingHorizontal: 10, paddingVertical: 9 },
  autoTxt: { flex: 1, fontSize: 12.5, fontWeight: '700', color: Colors.primaryDark },
  stop: { fontSize: 13, fontWeight: '800', color: '#B91C1C' },
});
