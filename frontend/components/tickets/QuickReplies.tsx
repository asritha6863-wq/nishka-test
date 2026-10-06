import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

type QR = { key: string; label: string; status: string };
const ICON: Record<string, any> = { in_progress: 'play-circle', waiting_user: 'help-circle', resolve: 'checkmark-done-circle', none: 'chatbubble-ellipses' };
const COLOR: Record<string, string> = { in_progress: '#7C3AED', waiting_user: '#B45309', resolve: '#15803D', none: '#374151' };
const notify = (msg: string) => { if (Platform.OS === 'web') window.alert(msg); else Alert.alert('Helpdesk', msg); };

/* pt.326 — one-tap replies for the IT side; the list lives in Portal → Ticket Routing → Helpdesk engine settings. */
export function QuickReplies({ ticketId, onDone }: { ticketId: string; onDone: () => void }) {
  const [items, setItems] = useState<QR[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => {
    api.get('/tickets/escalation/settings').then((r) => setItems(r.data?.quick_replies || [])).catch(() => setItems([]));
  }, []);
  if (!items || items.length === 0) return null;
  const send = async (q: QR) => {
    setBusy(q.key);
    try {
      const r = await api.post(`/tickets/${ticketId}/quick-reply`, { key: q.key });
      notify(r.data?.message || `“${q.label}” posted`);
      onDone();
    } catch (e: any) {
      notify(e?.response?.data?.detail || 'Could not post the reply');
    } finally { setBusy(null); }
  };
  return (
    <View style={styles.card} testID="ticket-quick-replies">
      <Text style={styles.title}><Ionicons name="flash" size={13} color="#374151" /> Quick replies · one tap posts the comment and tells the store</Text>
      <View style={styles.row}>
        {items.map((q) => (
          <TouchableOpacity key={q.key} style={[styles.btn, { borderColor: COLOR[q.status] || COLOR.none }]} onPress={() => send(q)} disabled={!!busy} testID={`quick-reply-${q.key}`}>
            {busy === q.key ? <ActivityIndicator size="small" color={COLOR[q.status] || COLOR.none} /> : <Ionicons name={ICON[q.status] || ICON.none} size={15} color={COLOR[q.status] || COLOR.none} />}
            <Text style={[styles.btnTxt, { color: COLOR[q.status] || COLOR.none }]}>{q.label}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 12, padding: 12, marginBottom: 16, gap: 8 },
  title: { fontSize: 12, fontWeight: '700', color: '#374151' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 20, borderWidth: 1.5, backgroundColor: '#FAFAFA' },
  btnTxt: { fontSize: 12.5, fontWeight: '700' },
});
