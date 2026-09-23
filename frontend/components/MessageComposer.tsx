import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Modal, View, Text, TextInput, TouchableOpacity, StyleSheet, ScrollView, ActivityIndicator, KeyboardAvoidingView, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { api } from '../services/api';

type Msg = { message_id: string; from_employee_id: string; text: string; created_at: string };
type Target = { employee_id: string; name?: string; designation?: string } | null;

const fmt = (iso: string) => {
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

/** "Message on Nishka" — in-app DM thread; no phone numbers or e-mails exposed. */
export function MessageComposer({ to, onClose }: { to: Target; onClose: () => void }) {
  const [thread, setThread] = useState<Msg[]>([]);
  const [me, setMe] = useState('');
  const [other, setOther] = useState<{ name: string; designation?: string } | null>(null);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const scroll = useRef<ScrollView>(null);

  const load = useCallback(async () => {
    if (!to) return;
    try {
      const r = await api.get(`/messages/with/${to.employee_id}`);
      setThread(r.data.messages || []); setMe(r.data.me); setOther(r.data.other);
    } catch { setError('Could not load the conversation'); }
    finally { setLoading(false); }
  }, [to?.employee_id]);

  useEffect(() => { setLoading(true); setThread([]); setText(''); setError(''); load(); }, [load]);
  useEffect(() => { setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 50); }, [thread.length]);

  const send = async () => {
    const t = text.trim();
    if (!t || !to || sending) return;
    setSending(true); setError('');
    try {
      const r = await api.post('/messages', { to_employee_id: to.employee_id, text: t });
      setThread(prev => [...prev, r.data.message]); setText('');
    } catch (e: any) { setError(e?.response?.data?.detail || 'Message not sent — please try again'); }
    finally { setSending(false); }
  };

  if (!to) return null;
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={s.overlay}>
        <View style={s.sheet} testID="message-composer" data-testid="message-composer">
          <View style={s.head}>
            <View style={s.headIcon}><Ionicons name="chatbubble-ellipses" size={18} color="#fff" /></View>
            <View style={{ flex: 1 }}>
              <Text style={s.headName} testID="message-composer-name">{other?.name || to.name || to.employee_id}</Text>
              <Text style={s.headSub}>{other?.designation || to.designation || 'Message on Nishka'} · #{to.employee_id}</Text>
            </View>
            <TouchableOpacity onPress={onClose} testID="message-composer-close" hitSlop={10}><Ionicons name="close" size={22} color="#6B7280" /></TouchableOpacity>
          </View>
          <ScrollView ref={scroll} style={s.thread} contentContainerStyle={{ padding: 14, gap: 8 }}>
            {loading ? <ActivityIndicator color={Colors.primary} /> : thread.length === 0 ? (
              <Text style={s.empty} testID="message-thread-empty">No messages yet. Say hello — they'll get a Nishka notification, no phone number needed.</Text>
            ) : thread.map(m => {
              const mine = m.from_employee_id === me;
              return (
                <View key={m.message_id} style={[s.bubble, mine ? s.mine : s.theirs]} testID={`message-bubble-${m.message_id}`}>
                  <Text style={[s.bubbleText, mine && { color: '#fff' }]}>{m.text}</Text>
                  <Text style={[s.bubbleTime, mine && { color: 'rgba(255,255,255,0.75)' }]}>{fmt(m.created_at)}</Text>
                </View>
              );
            })}
          </ScrollView>
          {!!error && <Text style={s.error} testID="message-composer-error">{error}</Text>}
          <View style={s.inputRow}>
            <TextInput style={s.input} value={text} onChangeText={setText} placeholder="Write a message…" placeholderTextColor="#9CA3AF"
              multiline maxLength={600} testID="message-composer-input" data-testid="message-composer-input" />
            <TouchableOpacity style={[s.sendBtn, (!text.trim() || sending) && { opacity: 0.5 }]} onPress={send} disabled={!text.trim() || sending} testID="message-composer-send" data-testid="message-composer-send">
              {sending ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="send" size={18} color="#fff" />}
            </TouchableOpacity>
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const s = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(15,23,42,0.55)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 22, borderTopRightRadius: 22, maxHeight: '85%', minHeight: 380, alignSelf: 'center', width: '100%', maxWidth: 560 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  headIcon: { width: 38, height: 38, borderRadius: 19, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  headName: { fontSize: 15.5, fontWeight: '800', color: '#1A1A2E' },
  headSub: { fontSize: 11.5, color: '#6B7280', marginTop: 2 },
  thread: { flexGrow: 1, flexShrink: 1, backgroundColor: '#FAFAFC' },
  empty: { fontSize: 13, color: '#6B7280', textAlign: 'center', marginTop: 40, lineHeight: 19, paddingHorizontal: 20 },
  bubble: { maxWidth: '80%', borderRadius: 14, paddingHorizontal: 12, paddingVertical: 8 },
  mine: { alignSelf: 'flex-end', backgroundColor: Colors.primary, borderBottomRightRadius: 4 },
  theirs: { alignSelf: 'flex-start', backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderBottomLeftRadius: 4 },
  bubbleText: { fontSize: 14, color: '#1A1A2E', lineHeight: 19 },
  bubbleTime: { fontSize: 10, color: '#9CA3AF', marginTop: 3, textAlign: 'right' },
  error: { color: '#B91C1C', fontSize: 12, paddingHorizontal: 16, paddingTop: 6 },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, padding: 12, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  input: { flex: 1, minHeight: 42, maxHeight: 120, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 14, paddingHorizontal: 14, paddingVertical: 10, fontSize: 14, color: '#1A1A2E', backgroundColor: '#fff' },
  sendBtn: { width: 42, height: 42, borderRadius: 21, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
});
