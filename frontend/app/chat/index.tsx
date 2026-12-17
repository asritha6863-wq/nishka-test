/** pt.606 — Nishka Chat: the list of my chats (one-to-one, groups, store & department groups, announcement channels). */
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, StyleSheet, FlatList, TouchableOpacity, TextInput, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { Room, KIND_ICON, initials, listTime } from '../../services/chat';

import { TopBar } from '../../components/ui/TopBar';
const FILTERS: [string, string][] = [['all', 'All'], ['unread', 'Unread'], ['dm', 'People'], ['groups', 'Groups'], ['channel', 'Channels']];

export default function ChatList() {
  const [data, setData] = useState<{ rooms: Room[]; can_admin: boolean; can_review: boolean } | null>(null);
  const [q, setQ] = useState('');
  const [f, setF] = useState('all');
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { setData((await api.get('/chat/rooms')).data); setErr(''); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load your chats'); }
  }, []);
  useFocusEffect(useCallback(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, [load]));
  const rooms = useMemo(() => (data?.rooms || []).filter((r) => {
    if (q && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    if (f === 'unread') return r.unread > 0;
    if (f === 'groups') return r.kind === 'group' || r.kind === 'auto';
    return f === 'all' || r.kind === f;
  }), [data, q, f]);
  return (
    <SafeAreaView style={s.container} testID="chat-list-screen" edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Chats" right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}>{(data?.can_admin || data?.can_review) && (
          <TouchableOpacity style={s.iconBtn} onPress={() => router.push('/chat/admin' as any)} testID="chat-admin-btn"><Ionicons name="shield-checkmark-outline" size={20} color={Colors.primaryDark} /></TouchableOpacity>
        )}<TouchableOpacity style={[s.iconBtn, { backgroundColor: Colors.primary }]} onPress={() => router.push('/chat/new' as any)} testID="chat-new-btn"><Ionicons name="create-outline" size={20} color="#fff" /></TouchableOpacity></View>} />
      <View style={s.searchRow}>
        <Ionicons name="search" size={16} color={Colors.textSecondary} />
        <TextInput style={s.search} value={q} onChangeText={setQ} placeholder="Search chats" placeholderTextColor={Colors.textSecondary} testID="chat-search" />
      </View>
      <View style={s.filters}>
        {FILTERS.map(([k, l]) => (
          <TouchableOpacity key={k} onPress={() => setF(k)} style={[s.chip, f === k && s.chipOn]} testID={`chat-filter-${k}`}><Text style={[s.chipTxt, f === k && { color: '#fff' }]}>{l}</Text></TouchableOpacity>
        ))}
      </View>
      {!!err && <Text style={s.err} testID="chat-list-error">{err}</Text>}
      {!data && !err ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 30 }} /> : (
        <FlatList data={rooms} keyExtractor={(r) => r.room_id} renderItem={({ item }) => <RoomRow r={item} />}
          refreshControl={<RefreshControl refreshing={false} onRefresh={load} tintColor={Colors.primary} />}
          ListEmptyComponent={<Text style={s.empty} testID="chat-list-empty">{q || f !== 'all' ? 'No chats match.' : 'No chats yet — tap the pencil to message a colleague or start a group.'}</Text>}
          contentContainerStyle={{ paddingBottom: 40 }} />
      )}
    </SafeAreaView>
  );
}

function RoomRow({ r }: { r: Room }) {
  const lm = r.last_message;
  const who = lm && !lm.system && r.kind !== 'dm' && lm.sender_name ? `${lm.sender_name.split(' ')[0]}: ` : '';
  return (
    <TouchableOpacity style={s.row} onPress={() => router.push(`/chat/${r.room_id}` as any)} testID={`chat-room-${r.room_id}`}>
      <View style={[s.avatar, r.kind === 'channel' && { backgroundColor: '#FFF7ED' }, r.kind === 'auto' && { backgroundColor: '#ECFDF5' }]}>
        {r.kind === 'dm' ? <Text style={s.avatarTxt}>{initials(r.name)}</Text>
          : <Ionicons name={KIND_ICON[r.kind] as any} size={20} color={r.kind === 'channel' ? '#C2410C' : r.kind === 'auto' ? '#047857' : Colors.primary} />}
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <View style={s.rowTop}>
          <Text style={s.name} numberOfLines={1}>{r.name}</Text>
          <Text style={[s.time, r.unread > 0 && { color: Colors.primary, fontWeight: '700' }]}>{listTime(lm?.at || r.last_message_at)}</Text>
        </View>
        <View style={s.rowTop}>
          <Text style={[s.preview, r.unread > 0 && { color: Colors.textPrimary, fontWeight: '600' }]} numberOfLines={1}>
            {lm?.important ? '❗ ' : ''}{lm ? who + lm.text : r.subtitle}
          </Text>
          {r.muted && <Ionicons name="notifications-off-outline" size={14} color={Colors.textSecondary} />}
          {r.mentioned && <View style={s.at} testID={`chat-mentioned-${r.room_id}`}><Text style={s.badgeTxt}>@</Text></View>}
          {r.unread > 0 && <View style={s.badge} testID={`chat-unread-${r.room_id}`}><Text style={s.badgeTxt}>{r.unread > 99 ? '99+' : r.unread}</Text></View>}
        </View>
      </View>
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14, paddingVertical: 10, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 20, fontWeight: '800', color: Colors.textPrimary },
  iconBtn: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: Colors.whisperWhite, borderWidth: 1, borderColor: Colors.border },
  searchRow: { flexDirection: 'row', alignItems: 'center', gap: 8, margin: 12, marginBottom: 8, paddingHorizontal: 12, backgroundColor: '#fff', borderRadius: 999, borderWidth: 1, borderColor: Colors.border },
  search: { flex: 1, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary },
  filters: { flexDirection: 'row', gap: 6, paddingHorizontal: 12, paddingBottom: 8, flexWrap: 'wrap' },
  chip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { fontSize: 12.5, fontWeight: '700', color: Colors.textSecondary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 14, paddingVertical: 11, backgroundColor: '#fff', borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  avatar: { width: 46, height: 46, borderRadius: 23, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primaryDark, fontWeight: '800', fontSize: 15 },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  name: { flex: 1, fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  time: { fontSize: 11, color: Colors.textSecondary },
  preview: { flex: 1, fontSize: 13, color: Colors.textSecondary, marginTop: 2 },
  badge: { minWidth: 20, height: 20, borderRadius: 10, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 5 },
  badgeTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
  at: { width: 20, height: 20, borderRadius: 10, backgroundColor: '#F59E0B', alignItems: 'center', justifyContent: 'center' },
  err: { color: '#B91C1C', fontSize: 13, paddingHorizontal: 14 },
  empty: { textAlign: 'center', color: Colors.textSecondary, marginTop: 40, paddingHorizontal: 30, lineHeight: 20 },
});
