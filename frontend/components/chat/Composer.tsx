/** pt.606 — the chat composer: text + emoji, reply, 'Important', photo / camera / document, voice note, share a ticket / PO / customer. */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import * as DocumentPicker from 'expo-document-picker';
import { useAudioRecorder, RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync } from 'expo-audio';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { Msg, Share, Person, uploadChatFile } from '../../services/chat';
import { SharePicker } from './SharePicker';
import { MentionList, useMentions } from './Mentions';
import { ScheduleSheet } from './Scheduled';
import { TemplatesSheet } from './Templates';
import { NudgePicker, NO_NUDGE } from './NudgePicker';

const DOC_TYPES = ['application/pdf', 'application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel', 'text/plain', 'text/csv'];

interface Props { roomId: string; replyTo: Msg | null; onClearReply: () => void; onSent: (m: Msg) => void; onError: (e: string) => void; members?: Person[]; canAll?: boolean; canSchedule?: boolean; onScheduled?: () => void }

export function Composer({ roomId, replyTo, onClearReply, onSent, onError, members, canAll, canSchedule, onScheduled }: Props) {
  const [text, setText] = useState('');
  const [important, setImportant] = useState(false);
  const [busy, setBusy] = useState('');
  const [menu, setMenu] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [later, setLater] = useState(false);
  const [saved, setSaved] = useState(false);
  const [nudge, setNudge] = useState(NO_NUDGE);
  const [recSecs, setRecSecs] = useState<number | null>(null);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const timer = useRef<any>(null);
  useEffect(() => () => clearInterval(timer.current), []);
  const mention = useMentions(text, setText, members || [], canAll);

  const post = async (extra: { file_ids?: string[]; share?: Share }, withText = true) => {
    const r = await api.post(`/chat/rooms/${roomId}/messages`, { text: withText ? text.trim() : '', reply_to: replyTo?.message_id || null, important,
      mention_ids: withText ? mention.ids() : [], mention_all: withText && mention.all(),
      auto_remind_hours: important || (withText && mention.all()) ? nudge.hours : 0, auto_remind_times: nudge.times, ...extra });
    onSent(r.data.message);
    if (withText) { setText(''); mention.clear(); }
    setImportant(false); setNudge(NO_NUDGE); onClearReply();
  };
  const run = async (label: string, fn: () => Promise<void>) => {
    setBusy(label); setMenu(false);
    try { await fn(); } catch (e: any) { onError(e?.response?.data?.detail || e?.message || 'Not sent — please try again'); } finally { setBusy(''); }
  };
  const sendText = () => text.trim() && run('text', () => post({}));
  const sendFile = (uri: string, name: string, type: string) => run('file', async () => {
    const f = await uploadChatFile(roomId, uri, name, type);
    await post({ file_ids: [f.file_id] });
  });
  const pickImage = async (camera: boolean) => {
    const opt = { quality: 0.7 as const, mediaTypes: ['images'] as any };
    if (camera && !(await ImagePicker.requestCameraPermissionsAsync()).granted) return onError('Allow the camera to take a photo');
    const r = camera ? await ImagePicker.launchCameraAsync(opt) : await ImagePicker.launchImageLibraryAsync(opt);
    const a = !r.canceled && r.assets?.[0];
    if (a) sendFile(a.uri, a.fileName || `photo-${Date.now()}.jpg`, a.mimeType || 'image/jpeg');
  };
  const pickDoc = async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: DOC_TYPES, multiple: false, copyToCacheDirectory: true });
    const a = !r.canceled && r.assets?.[0];
    if (a) sendFile(a.uri, a.name, a.mimeType || 'application/pdf');
  };
  const startRec = async () => {
    setMenu(false);
    try {
      if (!(await requestRecordingPermissionsAsync()).granted) return onError('Allow the microphone to send a voice note');
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
      setRecSecs(0);
      timer.current = setInterval(() => setRecSecs((x) => (x ?? 0) + 1), 1000);
    } catch (e: any) { onError(e?.message || 'Could not start recording'); }
  };
  const stopRec = async (sendIt: boolean) => {
    clearInterval(timer.current);
    const secs = recSecs || 0;
    setRecSecs(null);
    try { await recorder.stop(); } catch { /* already stopped */ }
    try { await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true }); } catch { /* ignore */ }
    const uri = recorder.uri;
    if (!sendIt || !uri || secs < 1) return;
    const web = Platform.OS === 'web';
    run('voice', async () => {
      const f = await uploadChatFile(roomId, uri, `voice-${Date.now()}.${web ? 'webm' : 'm4a'}`, web ? 'audio/webm' : 'audio/mp4');
      await post({ file_ids: [f.file_id] }, false);
    });
  };

  if (recSecs !== null) {
    return (
      <View style={[s.bar, s.recBar]} testID="chat-recording">
        <TouchableOpacity onPress={() => stopRec(false)} testID="chat-rec-cancel"><Ionicons name="trash-outline" size={22} color="#B91C1C" /></TouchableOpacity>
        <View style={s.dot} /><Text style={s.recTxt}>Recording {Math.floor(recSecs / 60)}:{String(recSecs % 60).padStart(2, '0')}</Text>
        <TouchableOpacity style={s.send} onPress={() => stopRec(true)} testID="chat-rec-send"><Ionicons name="send" size={18} color="#fff" /></TouchableOpacity>
      </View>
    );
  }
  return (
    <View>
      {replyTo && (
        <View style={s.reply} testID="chat-reply-bar">
          <View style={{ flex: 1 }}><Text style={s.replyName}>Replying to {replyTo.sender_name}</Text><Text style={s.replyTxt} numberOfLines={1}>{replyTo.text || 'Attachment'}</Text></View>
          <TouchableOpacity onPress={onClearReply} testID="chat-reply-clear"><Ionicons name="close" size={18} color={Colors.textSecondary} /></TouchableOpacity>
        </View>
      )}
      {menu && (
        <View style={s.menu} testID="chat-attach-menu">
          {[['image-outline', 'Photo', () => pickImage(false), 'photo'], ['camera-outline', 'Camera', () => pickImage(true), 'camera'], ['document-attach-outline', 'Document', pickDoc, 'doc'],
            ['link-outline', 'Ticket / PO / Customer', () => { setMenu(false); setSharing(true); }, 'share']].map(([ic, l, fn, k]: any) => (
            <TouchableOpacity key={k} style={s.menuItem} onPress={fn} testID={`chat-attach-${k}`}><Ionicons name={ic} size={20} color={Colors.primary} /><Text style={s.menuTxt}>{l}</Text></TouchableOpacity>
          ))}
        </View>
      )}
      <MentionList found={mention.found} onPick={mention.pick} />
      {(important || mention.all()) && <View style={s.nudge}><NudgePicker value={nudge} onChange={setNudge} /></View>}
      <View style={s.bar}>
        <TouchableOpacity onPress={() => setMenu((m) => !m)} testID="chat-attach-btn"><Ionicons name={menu ? 'close-circle' : 'add-circle-outline'} size={26} color={Colors.primary} /></TouchableOpacity>
        <TouchableOpacity onPress={() => setImportant((v) => !v)} style={[s.imp, important && s.impOn]} testID="chat-important-toggle">
          <Text style={[s.impTxt, important && { color: '#fff' }]}>!</Text>
        </TouchableOpacity>
        {canSchedule && (
          <TouchableOpacity onPress={() => setSaved(true)} style={s.tpl} testID="chat-templates-btn"><Ionicons name="bookmarks-outline" size={21} color={Colors.primary} /></TouchableOpacity>
        )}
        <TextInput style={s.input} value={text} onChangeText={setText} placeholder={important ? 'Important message…' : members?.length ? 'Message — type @ to mention' : 'Message'} placeholderTextColor={Colors.textSecondary}
          multiline maxLength={4000} testID="chat-input" />
        {canSchedule && !busy && !!text.trim() && (
          <TouchableOpacity style={s.later} onPress={() => setLater(true)} testID="chat-schedule-btn"><Ionicons name="time-outline" size={20} color={Colors.primary} /></TouchableOpacity>
        )}
        {busy ? <ActivityIndicator color={Colors.primary} style={{ width: 40 }} /> : text.trim() ? (
          <TouchableOpacity style={s.send} onPress={sendText} testID="chat-send"><Ionicons name="send" size={18} color="#fff" /></TouchableOpacity>
        ) : (
          <TouchableOpacity style={s.send} onPress={startRec} testID="chat-mic"><Ionicons name="mic" size={19} color="#fff" /></TouchableOpacity>
        )}
      </View>
      <ScheduleSheet visible={later} roomId={roomId} canAll={!!canAll} draft={{ text: text.trim(), important, nudge }} onClose={() => setLater(false)}
        onSaved={() => { setLater(false); setText(''); mention.clear(); setImportant(false); setNudge(NO_NUDGE); onScheduled?.(); }} />
      {canSchedule && <TemplatesSheet visible={saved} roomId={roomId} current={{ text: text.trim(), important }} onClose={() => setSaved(false)}
        onPick={(t) => { setSaved(false); setText(t.text); setImportant(t.important); }} />}
      <SharePicker visible={sharing} onClose={() => setSharing(false)} onPick={(sh) => { setSharing(false); run('share', () => post({ share: sh })); }} />
    </View>
  );
}

const s = StyleSheet.create({
  bar: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, paddingHorizontal: 10, paddingVertical: 8, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  recBar: { alignItems: 'center' },
  input: { flex: 1, maxHeight: 120, minHeight: 40, borderRadius: 20, backgroundColor: Colors.whisperWhite, paddingHorizontal: 14, paddingTop: 10, paddingBottom: 10, fontSize: 14.5, color: Colors.textPrimary },
  send: { width: 40, height: 40, borderRadius: 20, backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  later: { width: 40, height: 40, borderRadius: 20, borderWidth: 1.5, borderColor: Colors.primary, alignItems: 'center', justifyContent: 'center' },
  tpl: { width: 26, height: 40, alignItems: 'center', justifyContent: 'center' },
  nudge: { paddingHorizontal: 12, paddingTop: 8, paddingBottom: 2, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  imp: { width: 26, height: 26, borderRadius: 13, borderWidth: 1.5, borderColor: '#F59E0B', alignItems: 'center', justifyContent: 'center', marginBottom: 7 },
  impOn: { backgroundColor: '#F59E0B' },
  impTxt: { fontWeight: '900', color: '#B45309', fontSize: 14 },
  reply: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 8, backgroundColor: '#FDF2F5', borderTopWidth: 1, borderTopColor: Colors.border, borderLeftWidth: 4, borderLeftColor: Colors.primary },
  replyName: { fontSize: 12, fontWeight: '800', color: Colors.primary },
  replyTxt: { fontSize: 12.5, color: Colors.textSecondary },
  menu: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, padding: 10, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  menuItem: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 999, backgroundColor: '#FDF2F5' },
  menuTxt: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: '#DC2626' },
  recTxt: { flex: 1, fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
});
