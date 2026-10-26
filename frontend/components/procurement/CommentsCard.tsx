/** pt.425 — short comments on a request: approvers ask, requesters answer — no Return needed. Everyone involved is told.
 *  pt.427 — @mention a colleague: type @ and pick; they get an alert, can open the request and stay in the thread. */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

type Person = { employee_id: string; name: string; sub?: string };
type Comment = { comment_id: string; text: string; by: { employee_id: string; name: string }; at: string; mentions?: Person[] };
const when = (iso: string) => { const d = new Date(iso); const p = (n: number) => (n < 10 ? '0' : '') + n; return isNaN(d.getTime()) ? '' : `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`; };

const Rich = ({ text, mentions }: { text: string; mentions?: Person[] }) => {
  const names = (mentions || []).map((m) => `@${m.name}`).filter(Boolean).sort((a, b) => b.length - a.length);
  if (!names.length) return <Text style={styles.txt}>{text}</Text>;
  const parts: { t: string; m: boolean }[] = [];
  let rest = text;
  while (rest.length) {
    let idx = -1; let hit = '';
    for (const n of names) { const i = rest.indexOf(n); if (i >= 0 && (idx < 0 || i < idx)) { idx = i; hit = n; } }
    if (idx < 0) { parts.push({ t: rest, m: false }); break; }
    if (idx > 0) parts.push({ t: rest.slice(0, idx), m: false });
    parts.push({ t: hit, m: true }); rest = rest.slice(idx + hit.length);
  }
  return <Text style={styles.txt}>{parts.map((p, i) => <Text key={i} style={p.m ? styles.mention : undefined}>{p.t}</Text>)}</Text>;
};

export function CommentsCard({ prId }: { prId: string }) {
  const [rows, setRows] = useState<Comment[] | null>(null);
  const [me, setMe] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [picked, setPicked] = useState<Person[]>([]);
  const [sugg, setSugg] = useState<Person[]>([]);
  const timer = useRef<any>(null);
  const load = useCallback(async () => { try { const r = (await api.get(`/procurement/requisitions/${prId}/comments`)).data; setRows(r.comments); setMe(r.me); } catch { setRows([]); } }, [prId]);
  useEffect(() => { load(); }, [load]);
  const onChange = (t: string) => {
    setText(t); setErr('');
    const m = /@([^\s@]{2,})$/.exec(t);
    if (timer.current) clearTimeout(timer.current);
    if (!m) { setSugg([]); return; }
    timer.current = setTimeout(async () => { try { setSugg((await api.get('/procurement/people', { params: { q: m[1] } })).data.people || []); } catch { setSugg([]); } }, 250);
  };
  const pick = (p: Person) => {
    setText((t) => t.replace(/@([^\s@]{2,})$/, `@${p.name} `));
    setPicked((arr) => (arr.some((x) => x.employee_id === p.employee_id) ? arr : [...arr, p]));
    setSugg([]);
  };
  const send = async () => {
    if (text.trim().length < 2) { setErr('Write a comment first'); return; }
    setBusy(true); setErr('');
    const mentions = picked.filter((p) => text.includes(`@${p.name}`)).map((p) => p.employee_id);
    try { await api.post(`/procurement/requisitions/${prId}/comments`, { text: text.trim(), mentions }); setText(''); setPicked([]); await load(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not post the comment'); } finally { setBusy(false); }
  };
  return (
    <View style={styles.card} testID="pr-comments">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Ionicons name="chatbubbles-outline" size={16} color={Colors.textSecondary} />
        <Text style={styles.title}>Comments{rows && rows.length ? ` · ${rows.length}` : ''}</Text>
      </View>
      <Text style={styles.sub}>Ask a question or add context — the requester and the current approvers are told right away. Type @ to pull a colleague in.</Text>
      {rows === null ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 8 }} /> : rows.length === 0 ? <Text style={styles.empty} testID="pr-comments-empty">No comments yet.</Text> : rows.map((c) => (
        <View key={c.comment_id} style={[styles.bubble, c.by?.employee_id === me && styles.mine]} testID={`pr-comment-${c.comment_id}`}>
          <Text style={styles.by}>{c.by?.employee_id === me ? 'You' : c.by?.name} · {when(c.at)}</Text>
          <Rich text={c.text} mentions={c.mentions} />
        </View>
      ))}
      {sugg.length > 0 && (
        <View style={styles.sugg} testID="pr-mention-suggestions">
          {sugg.map((p) => (
            <TouchableOpacity key={p.employee_id} style={styles.suggRow} onPress={() => pick(p)} testID={`pr-mention-${p.employee_id}`}>
              <Ionicons name="at-outline" size={14} color={Colors.primary} />
              <Text style={styles.suggName}>{p.name}</Text>
              {!!p.sub && <Text style={styles.suggSub} numberOfLines={1}>{p.sub}</Text>}
            </TouchableOpacity>
          ))}
        </View>
      )}
      <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-end' }}>
        <TextInput style={styles.input} value={text} onChangeText={onChange} placeholder="Write a comment… use @ to mention" placeholderTextColor={Colors.textDisabled} multiline testID="pr-comment-input" />
        <TouchableOpacity style={[styles.send, (busy || text.trim().length < 2) && { opacity: 0.5 }]} disabled={busy || text.trim().length < 2} onPress={send} testID="pr-comment-send">
          {busy ? <ActivityIndicator color="#fff" size="small" /> : <Ionicons name="send" size={16} color="#fff" />}
        </TouchableOpacity>
      </View>
      {picked.filter((p) => text.includes(`@${p.name}`)).length > 0 && <Text style={styles.hint} testID="pr-mention-hint">Will be pulled in: {picked.filter((p) => text.includes(`@${p.name}`)).map((p) => p.name).join(', ')}</Text>}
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
  mention: { color: Colors.primary, fontWeight: '800' },
  sugg: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, backgroundColor: '#fff', overflow: 'hidden' },
  suggRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 10, paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  suggName: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  suggSub: { fontSize: 11, color: Colors.textSecondary, flex: 1 },
  hint: { fontSize: 11, color: Colors.primary, fontWeight: '600' },
  input: { flex: 1, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, minHeight: 40, maxHeight: 110 },
  send: { backgroundColor: Colors.primary, borderRadius: 10, width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  err: { fontSize: 11.5, color: '#B91C1C', fontWeight: '600' },
});
