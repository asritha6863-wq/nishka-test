/** pt.606 — one chat: messages (newest at the bottom), reply / info / delete on long-press, the composer. */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, FlatList, TouchableOpacity, ActivityIndicator, KeyboardAvoidingView, Platform, Modal } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { api, refreshDownloadToken } from '../../services/api';
import { Msg, Person, KIND_ICON, initials, dayLabel } from '../../services/chat';
import { Bubble } from '../../components/chat/Bubble';
import { Composer } from '../../components/chat/Composer';
import { PinnedBar, Pin } from '../../components/chat/PinnedBar';
import { confirmDialog } from '../../utils/dialog';

interface Room { room_id: string; kind: 'dm' | 'group' | 'auto' | 'channel'; name: string; subtitle: string; mode: string; can_post: boolean; members: Person[]; can_mention_all?: boolean; can_pin?: boolean }

const merge = (a: Msg[], b: Msg[]) => {
  const m = new Map(a.map((x) => [x.message_id, x]));
  b.forEach((x) => m.set(x.message_id, x));
  return [...m.values()].sort((x, y) => (x.created_at < y.created_at ? -1 : 1));
};

export default function ChatRoom() {
  const { roomId } = useLocalSearchParams<{ roomId: string }>();
  const [room, setRoom] = useState<Room | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [me, setMe] = useState('');
  const [more, setMore] = useState(false);
  const [err, setErr] = useState('');
  const [reply, setReply] = useState<Msg | null>(null);
  const [act, setAct] = useState<Msg | null>(null);
  const [info, setInfo] = useState<{ read: any[]; not_read: any[] } | null>(null);
  const [pinned, setPinned] = useState<Pin | null>(null);
  const loadingOlder = useRef(false);

  const latest = useCallback(async () => {
    try {
      const r = (await api.get(`/chat/rooms/${roomId}/messages`, { params: { limit: 40 } })).data;
      setMe(r.me); setMsgs((p) => merge(p, r.messages)); setMore((m) => m || r.has_more); setPinned(r.pinned || null); setErr('');
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load messages'); }
  }, [roomId]);
  useEffect(() => {
    refreshDownloadToken();
    api.get(`/chat/rooms/${roomId}`).then((r) => setRoom(r.data)).catch((e) => setErr(e?.response?.data?.detail || 'Could not open this chat'));
    latest();
    const t = setInterval(latest, 4000);
    return () => clearInterval(t);
  }, [roomId, latest]);

  const older = async () => {
    if (!more || loadingOlder.current || !msgs.length) return;
    loadingOlder.current = true;
    try {
      const r = (await api.get(`/chat/rooms/${roomId}/messages`, { params: { before: msgs[0].created_at, limit: 40 } })).data;
      setMsgs((p) => merge(r.messages, p)); setMore(r.has_more);
    } finally { loadingOlder.current = false; }
  };
  const remove = async (m: Msg) => {
    setAct(null);
    if (!(await confirmDialog('Delete this message?', 'Everyone in the chat will see "This message was deleted".', 'Delete'))) return;
    try { await api.post(`/chat/messages/${m.message_id}/delete`); latest(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not delete'); }
  };
  const pin = async (id: string | undefined, on: boolean) => {
    setAct(null);
    if (!id) return;
    try { setPinned((await api.post(`/chat/messages/${id}/pin`, { pinned: on })).data.pinned); latest(); } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not pin the message'); }
  };
  const showInfo = async (m: Msg) => {
    setAct(null);
    try { setInfo((await api.get(`/chat/messages/${m.message_id}/info`)).data); } catch { setErr('Could not load who read it'); }
  };

  const data = [...msgs].reverse();
  const group = room?.kind !== 'dm' || (!!room && room.mode !== 'member');
  return (
    <SafeAreaView style={s.container} edges={['top', 'bottom']} testID="chat-room-screen">
      <View style={s.header}>
        <BackButton testID="chat-room-back" onPress={() => router.canGoBack() ? router.back() : router.replace('/chat' as any)} />
        <TouchableOpacity style={s.headMain} onPress={() => router.push(`/chat/info?room=${roomId}` as any)} testID="chat-room-info-btn">
          <View style={s.avatar}>{room?.kind === 'dm' ? <Text style={s.avatarTxt}>{initials(room?.name)}</Text> : <Ionicons name={(KIND_ICON as any)[room?.kind || 'group']} size={18} color={Colors.primary} />}</View>
          <View style={{ flex: 1 }}>
            <Text style={s.name} numberOfLines={1} testID="chat-room-name">{room?.name || '…'}</Text>
            <Text style={s.sub} numberOfLines={1}>{room?.subtitle}</Text>
          </View>
        </TouchableOpacity>
      </View>
      {room && room.mode !== 'member' && (
        <Text style={s.banner} testID="chat-room-mode-banner">{room.mode === 'review' ? 'You are reviewing this chat — this is logged and the members were told.' : 'Reading as Super Admin / 007 — you are not a member.'}</Text>
      )}
      {pinned && <PinnedBar pin={pinned} canUnpin={!!room?.can_pin} onUnpin={() => pin(pinned.message_id, false)} />}
      {!!err && <Text style={s.err} testID="chat-room-error">{err}</Text>}
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={0}>
        <FlatList inverted data={data} keyExtractor={(m) => m.message_id} onEndReached={older} onEndReachedThreshold={0.3} contentContainerStyle={{ paddingVertical: 8 }}
          ListFooterComponent={more ? <ActivityIndicator color={Colors.primary} style={{ margin: 10 }} /> : undefined}
          renderItem={({ item, index }) => {
            const prev = data[index + 1];
            const day = dayLabel(item.created_at);
            return (
              <View>
                {(!prev || dayLabel(prev.created_at) !== day) && <Text style={s.day}>{day}</Text>}
                <Bubble m={item} mine={item.sender_id === me} me={me} showName={group && (!prev || prev.sender_id !== item.sender_id || dayLabel(prev.created_at) !== day)}
                  channel={room?.kind === 'channel'} onLongPress={(m) => !m.system && setAct(m)} />
              </View>
            );
          }} />
        {room?.can_post ? (
          <Composer roomId={String(roomId)} replyTo={reply} onClearReply={() => setReply(null)} onSent={(m) => setMsgs((p) => merge(p, [m]))} onError={setErr}
            members={room.kind === 'dm' ? [] : (room.members || []).filter((p) => p.employee_id !== me)} canAll={!!room.can_mention_all} />
        ) : room ? <Text style={s.readOnly} testID="chat-read-only">{room.kind === 'channel' ? 'Only the channel’s posters can write here.' : 'You can read this chat but not write in it.'}</Text> : null}
      </KeyboardAvoidingView>
      <Modal visible={!!act} transparent animationType="fade" onRequestClose={() => setAct(null)}>
        <TouchableOpacity style={s.overlay} activeOpacity={1} onPress={() => setAct(null)}>
          <View style={s.sheet} testID="chat-msg-actions">
            {room?.can_post && !act?.deleted && <Item icon="arrow-undo-outline" label="Reply" onPress={() => { setReply(act); setAct(null); }} id="reply" />}
            {room?.can_pin && !act?.deleted && <Item icon="pin-outline" label={pinned?.message_id === act?.message_id ? 'Unpin' : 'Pin to the top'} onPress={() => pin(act?.message_id, pinned?.message_id !== act?.message_id)} id="pin" />}
            {act?.sender_id === me && <Item icon="information-circle-outline" label="Message info" onPress={() => act && showInfo(act)} id="info" />}
            {act?.sender_id === me && !act?.deleted && <Item icon="trash-outline" label="Delete for everyone" danger onPress={() => act && remove(act)} id="delete" />}
          </View>
        </TouchableOpacity>
      </Modal>
      <Modal visible={!!info} transparent animationType="slide" onRequestClose={() => setInfo(null)}>
        <TouchableOpacity style={s.overlay} activeOpacity={1} onPress={() => setInfo(null)}>
          <View style={s.sheet} testID="chat-msg-info">
            <Text style={s.infoHead}>Read by {info?.read.length || 0}</Text>
            {(info?.read || []).map((r) => <Text key={r.employee_id} style={s.infoRow}>✓✓ {r.name} · {dayLabel(r.read_at)} {new Date(r.read_at).toTimeString().slice(0, 5)}</Text>)}
            <Text style={[s.infoHead, { marginTop: 10 }]}>Not read yet {info?.not_read.length || 0}</Text>
            {(info?.not_read || []).slice(0, 30).map((r) => <Text key={r.employee_id} style={s.infoRow}>{r.name}</Text>)}
          </View>
        </TouchableOpacity>
      </Modal>
    </SafeAreaView>
  );
}

function Item({ icon, label, onPress, danger, id }: { icon: string; label: string; onPress: () => void; danger?: boolean; id: string }) {
  return (
    <TouchableOpacity style={s.item} onPress={onPress} testID={`chat-action-${id}`}>
      <Ionicons name={icon as any} size={20} color={danger ? '#B91C1C' : Colors.primaryDark} /><Text style={[s.itemTxt, danger && { color: '#B91C1C' }]}>{label}</Text>
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F6EEF0' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 10, paddingVertical: 8, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  headMain: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10 },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: Colors.primaryLighter, alignItems: 'center', justifyContent: 'center' },
  avatarTxt: { color: Colors.primaryDark, fontWeight: '800' },
  name: { fontSize: 15.5, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary },
  banner: { backgroundColor: '#FEF3C7', color: '#92400E', fontSize: 12, fontWeight: '700', padding: 8, textAlign: 'center' },
  err: { color: '#B91C1C', fontSize: 12.5, paddingHorizontal: 12, paddingTop: 6 },
  day: { alignSelf: 'center', fontSize: 11, fontWeight: '700', color: Colors.textSecondary, backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 10, paddingVertical: 3, marginVertical: 8 },
  readOnly: { textAlign: 'center', padding: 14, color: Colors.textSecondary, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  overlay: { flex: 1, backgroundColor: 'rgba(54,18,27,0.3)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 14, gap: 2, maxHeight: '70%' },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13 },
  itemTxt: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  infoHead: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary, marginBottom: 4 },
  infoRow: { fontSize: 13, color: Colors.textSecondary, paddingVertical: 3 },
});
