/** pt.606 — one chat message: text, reply quote, photos / documents / voice notes, a shared ticket / PO / customer, read ticks. */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Pressable } from 'react-native';
import { Image } from 'expo-image';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import Colors from '../../constants/Colors';
import { openAuthedUrl, api } from '../../services/api';
import { Msg, fileUrl, hhmm, shareRoute } from '../../services/chat';
import { VoicePlayer } from './VoicePlayer';
import { MentionText } from './Mentions';

const SHARE_ICON: Record<string, string> = { ticket: 'help-buoy-outline', po: 'document-text-outline', customer: 'person-circle-outline' };
const SHARE_LABEL: Record<string, string> = { ticket: 'Ticket', po: 'Purchase order', customer: 'Customer' };

function Ticks({ m, channel }: { m: Msg; channel: boolean }) {
  if (m.pending) return <Ionicons name="time-outline" size={12} color="rgba(255,255,255,0.8)" />;
  if (channel) return <Text style={s.readBy}><Ionicons name="eye-outline" size={11} /> {m.read_count || 0}</Text>;
  const all = !!m.read_total && (m.read_count || 0) >= m.read_total;
  return <Ionicons name={m.read_count ? 'checkmark-done' : 'checkmark'} size={14} color={all ? '#7DD3FC' : 'rgba(255,255,255,0.85)'} />;
}

function Attachments({ m, mine }: { m: Msg; mine: boolean }) {
  return (
    <>
      {(m.attachments || []).map((a) => a.kind === 'image' ? (
        <TouchableOpacity key={a.file_id} onPress={() => openAuthedUrl(`${api.defaults.baseURL}/chat/files/${a.file_id}`, true)} testID={`chat-image-${a.file_id}`}>
          <Image source={{ uri: fileUrl(a.file_id) }} style={s.image} contentFit="cover" />
        </TouchableOpacity>
      ) : a.kind === 'voice' ? (
        <VoicePlayer key={a.file_id} fileId={a.file_id} mine={mine} testID={`chat-voice-${a.file_id}`} />
      ) : (
        <TouchableOpacity key={a.file_id} style={[s.doc, mine && { backgroundColor: 'rgba(255,255,255,0.18)' }]} onPress={() => openAuthedUrl(`${api.defaults.baseURL}/chat/files/${a.file_id}`, true)} testID={`chat-doc-${a.file_id}`}>
          <Ionicons name="document-attach-outline" size={20} color={mine ? '#fff' : Colors.primary} />
          <Text style={[s.docName, mine && { color: '#fff' }]} numberOfLines={1}>{a.name}</Text>
          <Text style={[s.docSize, mine && { color: 'rgba(255,255,255,0.8)' }]}>{Math.max(1, Math.round(a.size / 1024))} KB</Text>
        </TouchableOpacity>
      ))}
    </>
  );
}

export function Bubble({ m, mine, me, showName, channel, onLongPress, onSeen }: { m: Msg; mine: boolean; me: string; showName: boolean; channel: boolean; onLongPress: (m: Msg) => void; onSeen?: (m: Msg) => void }) {
  if (m.system) return <Text style={s.system} testID={`chat-system-${m.message_id}`}>{m.text}</Text>;
  const tc = mine ? '#fff' : Colors.textPrimary;
  return (
    <View style={[s.wrap, mine ? { alignItems: 'flex-end' } : { alignItems: 'flex-start' }]}>
      <Pressable onLongPress={() => onLongPress(m)} delayLongPress={300} style={[s.bubble, mine ? s.mine : s.theirs, m.important && s.important]} testID={`chat-msg-${m.message_id}`}>
        {showName && !mine && <Text style={s.sender}>{m.sender_name}</Text>}
        {m.important && <Text style={[s.impTag, mine && { color: '#FDE68A' }]} testID={`chat-important-${m.message_id}`}>❗ Important</Text>}
        {m.reply_to && !m.deleted && (
          <View style={[s.quote, mine && { backgroundColor: 'rgba(255,255,255,0.18)', borderLeftColor: '#fff' }]}>
            <Text style={[s.quoteName, mine && { color: '#fff' }]}>{m.reply_to.sender_name}</Text>
            <Text style={[s.quoteTxt, mine && { color: 'rgba(255,255,255,0.9)' }]} numberOfLines={2}>{m.reply_to.text}</Text>
          </View>
        )}
        {m.deleted ? <Text style={[s.deleted, { color: mine ? 'rgba(255,255,255,0.85)' : Colors.textSecondary }]}>This message was deleted</Text> : (
          <>
            <Attachments m={m} mine={mine} />
            {m.share && (
              <TouchableOpacity style={[s.share, mine && { backgroundColor: 'rgba(255,255,255,0.18)' }]} onPress={() => router.push(shareRoute(m.share!) as any)} testID={`chat-share-${m.message_id}`}>
                <Ionicons name={SHARE_ICON[m.share.kind] as any} size={22} color={mine ? '#fff' : Colors.primary} />
                <View style={{ flex: 1 }}>
                  <Text style={[s.shareKind, mine && { color: 'rgba(255,255,255,0.85)' }]}>{SHARE_LABEL[m.share.kind]}</Text>
                  <Text style={[s.shareTitle, { color: tc }]} numberOfLines={2}>{m.share.title}</Text>
                  {!!m.share.subtitle && <Text style={[s.shareSub, mine && { color: 'rgba(255,255,255,0.85)' }]} numberOfLines={1}>{m.share.subtitle}</Text>}
                </View>
                <Ionicons name="chevron-forward" size={16} color={mine ? '#fff' : Colors.textSecondary} />
              </TouchableOpacity>
            )}
            {!!m.text && <MentionText text={m.text} mentions={m.mentions} all={m.mention_all} me={me} mine={mine} style={[s.text, { color: tc }]} />}
          </>
        )}
        {(m.mention_all || m.important) && !m.deleted && m.seen_total != null && (   // pt.611 — Important messages too
          <TouchableOpacity style={[s.seen, mine && { backgroundColor: 'rgba(255,255,255,0.18)' }]} onPress={() => onSeen?.(m)} hitSlop={{ top: 6, bottom: 6, left: 6, right: 6 }} testID={`chat-seen-${m.message_id}`}>
            <Ionicons name="eye-outline" size={13} color={mine ? '#fff' : Colors.primary} />
            <Text style={[s.seenTxt, mine && { color: '#fff' }]}>Seen by {m.seen_count || 0} of {m.seen_total}</Text>
          </TouchableOpacity>
        )}
        <View style={s.meta}>
          <Text style={[s.time, mine && { color: 'rgba(255,255,255,0.8)' }]}>{hhmm(m.created_at)}</Text>
          {mine && !m.deleted && <Ticks m={m} channel={channel} />}
        </View>
      </Pressable>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { paddingHorizontal: 10, marginVertical: 2 },
  bubble: { maxWidth: '82%', borderRadius: 16, paddingHorizontal: 11, paddingTop: 7, paddingBottom: 5, gap: 4 },
  mine: { backgroundColor: Colors.primary, borderBottomRightRadius: 4 },
  theirs: { backgroundColor: '#fff', borderBottomLeftRadius: 4, borderWidth: 1, borderColor: '#F1E4E7' },
  important: { borderWidth: 2, borderColor: '#F59E0B' },
  sender: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  impTag: { fontSize: 11, fontWeight: '800', color: '#B45309' },
  text: { fontSize: 14.5, lineHeight: 20 },
  deleted: { fontSize: 13.5, fontStyle: 'italic' },
  quote: { borderLeftWidth: 3, borderLeftColor: Colors.primary, backgroundColor: '#FDF2F5', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 },
  quoteName: { fontSize: 11.5, fontWeight: '800', color: Colors.primary },
  quoteTxt: { fontSize: 12.5, color: Colors.textSecondary },
  image: { width: 220, height: 220, borderRadius: 10, backgroundColor: '#F3E8EB' },
  doc: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FDF2F5', borderRadius: 10, padding: 8, minWidth: 200 },
  docName: { flex: 1, fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  docSize: { fontSize: 11, color: Colors.textSecondary },
  share: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FDF2F5', borderRadius: 10, padding: 9, minWidth: 220 },
  shareKind: { fontSize: 10.5, fontWeight: '800', color: Colors.textSecondary, textTransform: 'uppercase' },
  shareTitle: { fontSize: 13.5, fontWeight: '700' },
  shareSub: { fontSize: 11.5, color: Colors.textSecondary },
  meta: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: 4 },
  time: { fontSize: 10.5, color: Colors.textSecondary },
  readBy: { fontSize: 10.5, color: 'rgba(255,255,255,0.85)' },
  seen: { flexDirection: 'row', alignItems: 'center', gap: 5, alignSelf: 'flex-start', backgroundColor: '#FDF2F5', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4 },
  seenTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.primaryDark },
  system: { alignSelf: 'center', textAlign: 'center', fontSize: 11.5, color: Colors.textSecondary, backgroundColor: '#F3E8EB', borderRadius: 10, paddingHorizontal: 10, paddingVertical: 4, marginVertical: 6, marginHorizontal: 30 },
});
