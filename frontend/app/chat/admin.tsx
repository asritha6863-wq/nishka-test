/** pt.606 — chat rules (Super Admin / 007) and the list of every chat (names only) with 007's logged review. */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Modal } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { listTime } from '../../services/chat';

import { TopBar } from '../../components/ui/TopBar';
interface R { room_id: string; kind: string; name: string; members_count: number; last_message_at?: string; readable: boolean; reviewable: boolean; review_active: boolean }

export default function ChatAdmin() {
  const [cfg, setCfg] = useState<any>(null);
  const [rooms, setRooms] = useState<R[] | null>(null);
  const [q, setQ] = useState('');
  const [err, setErr] = useState('');
  const [note, setNote] = useState('');
  const [rev, setRev] = useState<R | null>(null);
  const [reason, setReason] = useState('');
  const load = useCallback(async () => {
    try {
      setCfg((await api.get('/chat/settings')).data);
      setRooms((await api.get('/chat/admin/rooms', { params: { q } })).data.rooms); setErr('');
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load'); }
  }, [q]);
  useEffect(() => { load(); }, [load]);
  const save = async (k: string, v: string) => {
    try { await api.put('/chat/settings', { [k]: v }); setNote('Saved — the new rule applies straight away.'); load(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); }
  };
  const doReview = async () => {
    if (!rev) return;
    try { await api.post(`/chat/rooms/${rev.room_id}/review`, { reason: reason.trim() }); const id = rev.room_id; setRev(null); setReason(''); router.push(`/chat/${id}` as any); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not open it'); setRev(null); }
  };
  return (
    <SafeAreaView style={s.container} testID="chat-admin-screen" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Chat rules & review" />
      <ScrollView contentContainerStyle={{ padding: 14, gap: 12, paddingBottom: 60 }}>
        {!!err && <Text style={s.err} testID="chat-admin-error">{err}</Text>}
        {!!note && <Text style={s.ok} testID="chat-admin-note">{note}</Text>}
        {!cfg ? <ActivityIndicator color={Colors.primary} /> : (
          <>
            <Rule title="Who can create groups" opts={cfg.creators} value={cfg.settings.group_creators} edit={cfg.can_edit} onPick={(v) => save('group_creators', v)} id="creators" />
            <Rule title="Who can read chats besides the members" opts={cfg.access} value={cfg.settings.access} edit={cfg.can_edit} onPick={(v) => save('access', v)} id="access"
              hint="'Depends on the kind': one-to-one fully private · groups only by 007 with a recorded reason (members are told) · announcement channels open to Super Admin and 007." />
          </>
        )}
        <Text style={s.h}>Every chat (names only — never the messages)</Text>
        <TextInput style={s.input} value={q} onChangeText={setQ} placeholder="Search a chat or a person" placeholderTextColor={Colors.textSecondary} testID="chat-admin-search" />
        {rooms === null ? <ActivityIndicator color={Colors.primary} /> : rooms.map((r) => (
          <View key={r.room_id} style={s.row} testID={`chat-admin-room-${r.room_id}`}>
            <View style={{ flex: 1 }}><Text style={s.name} numberOfLines={1}>{r.name}</Text><Text style={s.sub}>{r.kind} · {r.members_count} people · {listTime(r.last_message_at)}</Text></View>
            {r.readable || r.review_active ? (
              <TouchableOpacity style={s.btn} onPress={() => router.push(`/chat/${r.room_id}` as any)} testID={`chat-admin-open-${r.room_id}`}><Text style={s.btnTxt}>Open</Text></TouchableOpacity>
            ) : r.reviewable ? (
              <TouchableOpacity style={[s.btn, { backgroundColor: '#F59E0B' }]} onPress={() => setRev(r)} testID={`chat-admin-review-${r.room_id}`}><Text style={s.btnTxt}>Review…</Text></TouchableOpacity>
            ) : <Text style={s.locked}>Private</Text>}
          </View>
        ))}
      </ScrollView>
      <Modal visible={!!rev} transparent animationType="fade" onRequestClose={() => setRev(null)}>
        <View style={s.overlay}>
          <View style={s.sheet} testID="chat-review-sheet">
            <Text style={s.h}>Open “{rev?.name}” for review</Text>
            <Text style={s.sub}>The reason is recorded and everyone in the chat sees: “007 opened this chat for review — reason: …”. Access lasts 24 hours.</Text>
            <TextInput style={[s.input, { minHeight: 70 }]} value={reason} onChangeText={setReason} multiline placeholder="Reason (at least 10 letters)" placeholderTextColor={Colors.textSecondary} testID="chat-review-reason" />
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <TouchableOpacity style={[s.btn, { backgroundColor: '#E5E7EB', flex: 1 }]} onPress={() => setRev(null)} testID="chat-review-cancel"><Text style={[s.btnTxt, { color: Colors.textPrimary, textAlign: 'center' }]}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, { flex: 1 }, reason.trim().length < 10 && { opacity: 0.5 }]} disabled={reason.trim().length < 10} onPress={doReview} testID="chat-review-confirm"><Text style={[s.btnTxt, { textAlign: 'center' }]}>Open for review</Text></TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

function Rule({ title, opts, value, edit, onPick, id, hint }: { title: string; opts: Record<string, string>; value: string; edit: boolean; onPick: (v: string) => void; id: string; hint?: string }) {
  return (
    <View style={s.card} testID={`chat-rule-${id}`}>
      <Text style={s.h}>{title}</Text>
      {Object.entries(opts).map(([k, l]) => (
        <TouchableOpacity key={k} disabled={!edit} style={[s.opt, value === k && s.optOn]} onPress={() => onPick(k)} testID={`chat-rule-${id}-${k}`}>
          <Text style={[s.optTxt, value === k && { color: Colors.primary, fontWeight: '800' }]}>{value === k ? '◉ ' : '○ '}{l}</Text>
        </TouchableOpacity>
      ))}
      {!!hint && <Text style={s.sub}>{hint}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  card: { backgroundColor: '#fff', borderRadius: 14, padding: 12, gap: 6 },
  h: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  opt: { paddingVertical: 8, paddingHorizontal: 10, borderRadius: 10, borderWidth: 1, borderColor: Colors.border },
  optOn: { borderColor: Colors.primary, backgroundColor: '#FDF2F5' },
  optTxt: { fontSize: 13.5, color: Colors.textPrimary },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 12, padding: 10 },
  name: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary },
  btn: { backgroundColor: Colors.primary, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  locked: { fontSize: 12, color: Colors.textSecondary },
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.35)', justifyContent: 'center', padding: 20 },
  sheet: { backgroundColor: '#fff', borderRadius: 16, padding: 16, gap: 10 },
  err: { color: '#B91C1C', fontSize: 13 },
  ok: { color: '#047857', fontSize: 13, fontWeight: '700' },
});
