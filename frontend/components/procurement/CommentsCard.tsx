/** pt.425 — short comments on a request: approvers ask, requesters answer — no Return needed. Everyone involved is told. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Comment = { comment_id: string; text: string; by: { employee_id: string; name: string }; at: string };
const when = (iso: string) => { const d = new Date(iso); const p = (n: number) => (n < 10 ? '0' : '') + n; return isNaN(d.getTime()) ? '' : `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`; };

export function CommentsCard({ prId }: { prId: string }) {
  const [rows, setRows] = useState<Comment[] | null>(null);
  const [me, setMe] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const load = useCallback(async () => { try { const r = (await api.get(`/procurement/requisitions/${prId}/comments`)).data; setRows(r.comments); setMe(r.me); } catch { setRows([]); } }, [prId]);
  useEffect(() => { load(); }, [load]);
  const send = async () => {
    if (text.trim().length < 2) { setErr('Write a comment first'); return; }
    setBusy(true); setErr('');
    try { await api.post(`/procurement/requisitions/${prId}/comments`, { text: text.trim() }); setText(''); await load(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not post the comment'); } finally { setBusy(false); }
  };
  return (
    <View style={styles.card} testID="pr-comments">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="chatbubbles-outline" size={16} color={Colors.textSecondary} />
        <Text style={styles.title}>Comments{rows && rows.length ? ` · ${rows.length}` : ''}</Text>
      </View>
      <Text style={styles.sub}>Ask a question or add context here — the requester and the current approvers are told right away.</Text>
      {rows === null ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 8 }} /> : rows.length === 0 ? <Text style={styles.empty} testID="pr-comments-empty">No comments yet.</Text> : rows.map((c) => (
        <View key={c.comment_id} style={[styles.bubble, c.by?.employee_id === me && styles.mine]} testID={`pr-comment-${c.comment_id}`}>
          <Text style={styles.by}>{c.by?.employee_id === me ? 'You' : c.by?.name} · {when(c.at)}</Text>
          <Text style={styles.txt}>{c.text}</Text>
        </View>
      ))}
      <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-end' }}>
        <TextInput style={styles.input} value={text} onChangeText={(t) => { setText(t); setErr(''); }} placeholder="Write a comment…" placeholderTextColor={Colors.textDisabled} multiline testID="pr-comment-input" />
        <TouchableOpacity style={[styles.send, (busy || text.trim().length < 2) && { opacity: 0.5 }]} disabled={busy || text.trim().length < 2} onPress={send} testID="pr-comment-send">
          {busy ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="send" size={16} color="#fff" />}
        </TouchableOpacity>
      </View>
      {!!err && <Text style={styles.err} testID="pr-comment-error">{err}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 8 },
  title: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16 },
  empty: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic' },
  bubble: { backgroundColor: '#F8FAFC', borderRadius: 10, padding: 9, gap: 2, alignSelf: 'flex-start', maxWidth: '92%' },
  mine: { backgroundColor: '#FDF2F5', alignSelf: 'flex-end' },
  by: { fontSize: 11, color: Colors.textSecondary, fontWeight: '700' },
  txt: { fontSize: 13, color: Colors.textPrimary, lineHeight: 18 },
  input: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, minHeight: 40, maxHeight: 110 },
  send: { backgroundColor: Colors.primary, borderRadius: 10, width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  err: { fontSize: 11.5, color: '#B91C1C', fontWeight: '600' },
});
