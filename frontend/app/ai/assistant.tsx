/**
 * pt.460 — Nishka AI assistant (Claude Sonnet 5.5): conversations with memory, grounded on live data.
 * Non-streaming JSON on the phone (React Native fetch has no token streaming); the portal streams.
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, FlatList, ActivityIndicator, KeyboardAvoidingView, Platform, Modal, ScrollView } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useAssistantVoice } from '../../hooks/useAssistantVoice';

import { TopBar } from '../../components/ui/TopBar';
type Msg = { message_id?: string; role: 'user' | 'assistant'; content: string; intent?: string; pending?: boolean };

const Md = ({ text, light }: { text: string; light?: boolean }) => (
  <Text style={[s.text, light && { color: '#FFF' }]}>
    {text.replace(/^\s*[-*] /gm, '• ').split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith('**') && part.endsWith('**') ? <Text key={i} style={{ fontWeight: '800' }}>{part.slice(2, -2)}</Text> : <Text key={i}>{part}</Text>)}
  </Text>
);
type Sess = { session_id: string; title: string; message_count: number; updated_at: string; context?: { kind: string; ref: string; title?: string } | null };
type Briefing = { briefing_id: string; title: string; text: string; date: string; scope: string; recipients: number };

const SUGGESTIONS = [
  'Turnover and GP for all stores this month vs last month',
  'Who is closest to the next incentive slab in Karama?',
  'How many scheme customers are overdue, and who leads new schemes this month?',
  'What is the probation policy?',
];

export default function AiAssistant() {
  const router = useRouter();
  const [access, setAccess] = useState<any | null>(null);
  const [sessions, setSessions] = useState<Sess[]>([]);
  const [current, setCurrent] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [showSessions, setShowSessions] = useState(false);
  const [briefing, setBriefing] = useState<Briefing | null>(null);
  const [briefOpen, setBriefOpen] = useState(false);
  const [alwaysRead, setAlwaysRead] = useState(false);
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const readNext = useRef(false);
  const list = useRef<FlatList<Msg>>(null);
  const sendRef = useRef<(t?: string, byVoice?: boolean) => void>(() => {});
  const voice = useAssistantVoice(useCallback((text: string) => sendRef.current(text, true), []));

  const loadSessions = useCallback(async () => {
    const r = await api.get('/ai/assistant/sessions');
    let rows: Sess[] = r.data?.rows || [];
    if (!rows.length) { const n = await api.post('/ai/assistant/sessions', {}); rows = [n.data]; }
    setSessions(rows);
    return rows;
  }, []);

  const open = useCallback(async (sid: string) => {
    setCurrent(sid);
    const r = await api.get(`/ai/assistant/sessions/${sid}/messages`);
    setMsgs(r.data?.rows || []);
  }, []);

  useEffect(() => { AsyncStorage.getItem('ai_always_read').then(v => setAlwaysRead(v === '1')).catch(() => {}); }, []);
  const toggleAlwaysRead = () => { const v = !alwaysRead; setAlwaysRead(v); AsyncStorage.setItem('ai_always_read', v ? '1' : '0').catch(() => {}); if (!v) voice.stopPlayback(); };
  const readAloud = async (m: Msg) => { setSpeakingId(m.message_id || m.content.slice(0, 40)); try { await voice.speak(m.content); } finally { setSpeakingId(null); } };

  useEffect(() => {
    (async () => {
      try {
        const a = await api.get('/ai/assistant/access');
        setAccess(a.data);
        if (a.data?.allowed) {
          const rows = await loadSessions(); await open(rows[0].session_id);
          api.get('/ai/briefing/latest').then(b => setBriefing(b.data?.briefing || null)).catch(() => {});
        }
      } catch (e: any) { setAccess({ allowed: false, reason: e?.response?.data?.detail || 'Could not reach the assistant' }); }
    })();
  }, []);

  const send = async (text?: string, byVoice = false) => {
    const question = (text ?? q).trim();
    if (!question || busy) return;
    readNext.current = byVoice || alwaysRead;
    setQ(''); setBusy(true);
    setMsgs(m => [...m, { role: 'user', content: question }, { role: 'assistant', content: '', pending: true }]);
    try {
      let sid = current;
      if (!sid) { const n = await api.post('/ai/assistant/sessions', {}); sid = n.data.session_id as string; setCurrent(sid); setSessions(s => [n.data, ...s]); }
      const r = await api.post(`/ai/assistant/sessions/${sid}/ask`, { question, stream: false }, { timeout: 90000 });
      const reply: Msg = { role: 'assistant', content: r.data.answer, intent: r.data.intent, message_id: r.data.message_id };
      setMsgs(m => [...m.slice(0, -1), reply]);
      loadSessions();
      if (readNext.current) { readNext.current = false; void readAloud(reply); }
    } catch (e: any) {
      setMsgs(m => [...m.slice(0, -1), { role: 'assistant', content: e?.response?.data?.detail || 'Sorry — the assistant is busy, please try again.', intent: 'error' }]);
    } finally { setBusy(false); setTimeout(() => list.current?.scrollToEnd({ animated: true }), 100); }
  };

  sendRef.current = send;

  const newSession = async () => { const n = await api.post('/ai/assistant/sessions', {}); setSessions(s => [n.data, ...s]); setShowSessions(false); await open(n.data.session_id); };
  const askAboutBriefing = async () => {
    if (!briefing) return;
    const n = await api.post('/ai/assistant/sessions', { title: `About: ${briefing.title}`, context: { kind: 'briefing', ref: briefing.briefing_id } });
    setSessions(s => [n.data, ...s]); setBriefOpen(false); await open(n.data.session_id);
  };

  if (!access) return <SafeAreaView style={s.safe}><ActivityIndicator color="#7E22CE" style={{ marginTop: 40 }} /></SafeAreaView>;
  if (!access.allowed) {
    return (
      <SafeAreaView style={s.safe}>
        <TopBar compact title="Nishka AI" back={false} right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><TouchableOpacity onPress={() => router.back()} testID="ai-back"><Ionicons name="arrow-back" size={22} color="#1A1A2E" /></TouchableOpacity></View>} />
        <View style={s.denied} testID="ai-denied"><Ionicons name="lock-closed" size={18} color="#92400E" /><Text style={s.deniedText}>{access.reason || 'Not available for your role yet'}</Text></View>
        <TouchableOpacity onPress={() => router.replace('/ai-search')} style={s.linkBtn} testID="ai-open-classic"><Text style={s.linkText}>Open classic Ask Nishka instead</Text></TouchableOpacity>
      </SafeAreaView>
    );
  }

  const cur = sessions.find(x => x.session_id === current);
  return (
    <SafeAreaView style={s.safe}>
      <TopBar compact title="Nishka AI" sub={<>{cur?.title || 'New conversation'} · tap for conversations</>} back={false} right={<View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#fff', borderRadius: 999, padding: 3 }}><TouchableOpacity onPress={() => router.back()} testID="ai-back"><Ionicons name="arrow-back" size={22} color="#1A1A2E" /></TouchableOpacity><TouchableOpacity onPress={() => setShowSessions(true)} style={{ flex: 1, alignItems: 'center' }} testID="ai-sessions-open">
          
          
        </TouchableOpacity><TouchableOpacity onPress={toggleAlwaysRead} testID="ai-always-read" style={{ marginRight: 10 }} accessibilityLabel={alwaysRead ? 'Answers are read aloud' : 'Answers are silent unless asked by voice'}>
          <Ionicons name={alwaysRead ? 'volume-high' : 'volume-mute-outline'} size={22} color={alwaysRead ? '#7E22CE' : '#9CA3AF'} />
        </TouchableOpacity><TouchableOpacity onPress={newSession} testID="ai-new-session"><Ionicons name="add-circle-outline" size={24} color="#7E22CE" /></TouchableOpacity></View>} />
      {(voice.state !== 'idle' || voice.error) && (
        <View style={[s.voiceBar, voice.error ? { backgroundColor: '#FEF2F2', borderColor: '#FECACA' } : null]} testID="ai-voice-status">
          {voice.state === 'listening' && <><Ionicons name="mic" size={15} color="#B91C1C" /><Text style={s.voiceText}>Listening… speak your question, pause to send (or tap the mic)</Text></>}
          {voice.state === 'transcribing' && <><ActivityIndicator size="small" color="#7E22CE" /><Text style={s.voiceText}>Understanding…</Text></>}
          {voice.state === 'speaking' && <><Ionicons name="volume-high" size={15} color="#7E22CE" /><Text style={s.voiceText}>Reading the answer…</Text><TouchableOpacity onPress={voice.stopPlayback} testID="ai-voice-stop"><Text style={s.voiceStop}>Stop</Text></TouchableOpacity></>}
          {!!voice.error && voice.state === 'idle' && <><Ionicons name="alert-circle" size={15} color="#B91C1C" /><Text style={[s.voiceText, { color: '#B91C1C' }]}>{voice.error}</Text><TouchableOpacity onPress={voice.clearError} testID="ai-voice-error-dismiss"><Ionicons name="close" size={16} color="#B91C1C" /></TouchableOpacity></>}
        </View>
      )}
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={80}>
        <FlatList ref={list} data={msgs} keyExtractor={(m, i) => m.message_id || String(i)} contentContainerStyle={{ padding: 14, paddingBottom: 20 }} testID="ai-messages"
          onContentSizeChange={() => list.current?.scrollToEnd({ animated: false })}
          ListHeaderComponent={briefing ? (
            <View style={s.brief} testID="ai-briefing-card">
              <TouchableOpacity onPress={() => setBriefOpen(o => !o)} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} testID="ai-briefing-toggle">
                <Ionicons name="sunny-outline" size={15} color="#92400E" /><Text style={s.briefTitle} numberOfLines={1}>{briefing.title}</Text><Ionicons name={briefOpen ? 'chevron-up' : 'chevron-down'} size={15} color="#92400E" />
              </TouchableOpacity>
              {briefOpen && <>
                <Text style={s.briefText} testID="ai-briefing-text">{briefing.text}</Text>
                <TouchableOpacity onPress={askAboutBriefing} style={s.briefAsk} testID="ai-ask-about-briefing"><Text style={{ color: '#7E22CE', fontWeight: '800', fontSize: 12 }}>Ask about this briefing →</Text></TouchableOpacity>
              </>}
            </View>
          ) : undefined}
          ListEmptyComponent={
            <View testID="ai-empty">
              <Text style={s.hint}>Ask about sales, walk-ins, incentives, scheme customers, staff or SOP policies — answers come from live data inside your branches, and you can ask follow-ups.</Text>
              {SUGGESTIONS.map(t => (
                <TouchableOpacity key={t} onPress={() => send(t)} style={s.sugg} testID="ai-suggestion"><Ionicons name="sparkles-outline" size={13} color="#7E22CE" /><Text style={s.suggText}>{t}</Text></TouchableOpacity>
              ))}
            </View>
          }
          renderItem={({ item }) => (
            <View style={[s.row, item.role === 'user' && { justifyContent: 'flex-end' }]} testID={`ai-msg-${item.role}`}>
              <View style={[s.bubble, item.role === 'user' ? s.me : s.bot]}>
                {item.pending ? <ActivityIndicator color="#7E22CE" size="small" /> : <Md text={item.content} light={item.role === 'user'} />}
                {item.role === 'assistant' && !item.pending && (
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 }}>
                    {!!item.intent && <Text style={s.intent}>{item.intent.replace(/_/g, ' ')}</Text>}
                    <TouchableOpacity onPress={() => (speakingId === (item.message_id || item.content.slice(0, 40)) ? voice.stopPlayback() : readAloud(item))} style={{ marginLeft: 'auto' }} testID="ai-speak" hitSlop={8}>
                      <Ionicons name={speakingId === (item.message_id || item.content.slice(0, 40)) && voice.state === 'speaking' ? 'stop-circle-outline' : 'volume-medium-outline'} size={17} color="#7E22CE" />
                    </TouchableOpacity>
                  </View>
                )}
              </View>
            </View>
          )} />
        <View style={s.inputRow}>
          <TextInput style={s.input} value={q} onChangeText={setQ} placeholder={voice.state === 'listening' ? 'Listening…' : 'Ask anything, or tap the mic…'} placeholderTextColor="#9CA3AF" multiline testID="ai-input" onSubmitEditing={() => send()} />
          <TouchableOpacity onPress={voice.toggle} disabled={busy || voice.state === 'transcribing'} style={[s.micBtn, voice.state === 'listening' && s.micOn, (busy || voice.state === 'transcribing') && { opacity: 0.5 }]} testID="ai-mic" accessibilityLabel="Ask by voice">
            <Ionicons name={voice.state === 'listening' ? 'stop' : 'mic'} size={18} color={voice.state === 'listening' ? '#FFF' : '#7E22CE'} />
          </TouchableOpacity>
          <TouchableOpacity onPress={() => send()} disabled={busy || !q.trim()} style={[s.sendBtn, (busy || !q.trim()) && { opacity: 0.5 }]} testID="ai-send">
            {busy ? <ActivityIndicator color="#FFF" size="small" /> : <Ionicons name="send" size={18} color="#FFF" />}
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
      <Modal visible={showSessions} transparent animationType="fade" onRequestClose={() => setShowSessions(false)}>
        <TouchableOpacity style={s.overlay} activeOpacity={1} onPress={() => setShowSessions(false)}>
          <View style={s.sheet} testID="ai-sessions-sheet">
            <Text style={s.sheetTitle}>Conversations</Text>
            <ScrollView style={{ maxHeight: 360 }}>
              {sessions.map(x => (
                <TouchableOpacity key={x.session_id} onPress={() => { setShowSessions(false); open(x.session_id); }} style={[s.sessRow, x.session_id === current && { backgroundColor: '#F3E8FF' }]} testID={`ai-session-${x.session_id}`}>
                  <Text style={s.sessTitle} numberOfLines={1}>{x.context ? '📎 ' : ''}{x.title || 'New conversation'}</Text>
                  <Text style={s.sessMeta}>{x.message_count || 0} messages</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity onPress={newSession} style={s.newBtn}><Text style={s.newText}>+ New conversation</Text></TouchableOpacity>
          </View>
        </TouchableOpacity>
      </Modal>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: '#FAFAFA' },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 10, backgroundColor: '#FFF', borderBottomWidth: 1, borderBottomColor: '#EEE', gap: 10 },
  title: { fontSize: 16, fontWeight: '800', color: '#1A1A2E' },
  sub: { fontSize: 11, color: '#94A3B8' },
  denied: { margin: 16, flexDirection: 'row', gap: 8, alignItems: 'center', backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', padding: 12, borderRadius: 10 },
  deniedText: { flex: 1, color: '#92400E', fontSize: 13 },
  linkBtn: { alignSelf: 'center', marginTop: 6 },
  linkText: { color: '#7E22CE', fontWeight: '700', fontSize: 13 },
  hint: { color: '#64748B', fontSize: 13, lineHeight: 19, marginBottom: 12 },
  sugg: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E9D5FF', borderRadius: 10, padding: 10, marginBottom: 8 },
  suggText: { flex: 1, color: '#3B0764', fontSize: 13 },
  row: { flexDirection: 'row', marginBottom: 10 },
  bubble: { maxWidth: '84%', padding: 10, borderRadius: 14 },
  me: { backgroundColor: '#7E22CE', borderBottomRightRadius: 4 },
  bot: { backgroundColor: '#FFF', borderWidth: 1, borderColor: '#E2E8F0', borderBottomLeftRadius: 4 },
  text: { fontSize: 14, lineHeight: 20, color: '#1A1A2E' },
  intent: { fontSize: 10, color: '#94A3B8', marginTop: 4 },
  inputRow: { flexDirection: 'row', alignItems: 'flex-end', gap: 8, padding: 10, backgroundColor: '#FFF', borderTopWidth: 1, borderTopColor: '#EEE' },
  input: { flex: 1, backgroundColor: '#F3F4F6', borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: '#111827', maxHeight: 110 },
  sendBtn: { backgroundColor: '#7E22CE', width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center' },
  overlay: { flex: 1, backgroundColor: 'rgba(15,17,30,0.5)', justifyContent: 'center', padding: 24 },
  sheet: { backgroundColor: '#FFF', borderRadius: 14, padding: 14 },
  sheetTitle: { fontSize: 15, fontWeight: '800', color: '#1A1A2E', marginBottom: 8 },
  sessRow: { paddingVertical: 10, paddingHorizontal: 10, borderRadius: 8 },
  sessTitle: { fontSize: 13.5, fontWeight: '700', color: '#1A1A2E' },
  sessMeta: { fontSize: 11, color: '#94A3B8' },
  newBtn: { marginTop: 10, alignItems: 'center', paddingVertical: 10, borderRadius: 999, backgroundColor: '#F3E8FF' },
  newText: { color: '#7E22CE', fontWeight: '800', fontSize: 13 },
  micBtn: { width: 40, height: 40, borderRadius: 20, borderWidth: 1.5, borderColor: '#7E22CE', alignItems: 'center', justifyContent: 'center', backgroundColor: '#FFF' },
  micOn: { backgroundColor: '#B91C1C', borderColor: '#B91C1C' },
  voiceBar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginHorizontal: 14, marginTop: 8, paddingVertical: 8, paddingHorizontal: 12, borderRadius: 10, backgroundColor: '#F5F3FF', borderWidth: 1, borderColor: '#DDD6FE' },
  voiceText: { flex: 1, color: '#4C1D95', fontSize: 12.5, fontWeight: '600' },
  voiceStop: { color: '#B91C1C', fontWeight: '800', fontSize: 12.5 },
  brief: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 10, marginBottom: 12 },
  briefTitle: { flex: 1, color: '#92400E', fontWeight: '800', fontSize: 12.5 },
  briefText: { color: '#1A1A2E', fontSize: 13, lineHeight: 19, marginTop: 8 },
  briefAsk: { alignSelf: 'flex-end', marginTop: 8, paddingVertical: 6, paddingHorizontal: 10, borderRadius: 8, borderWidth: 1, borderColor: '#7E22CE', backgroundColor: '#FFF' },
});
