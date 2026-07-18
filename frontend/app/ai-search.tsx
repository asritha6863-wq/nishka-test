import React, { useRef, useState, useCallback, useEffect } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, KeyboardAvoidingView, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { BackButton } from '../components/BackButton';

type Msg = { role: 'user' | 'assistant'; text: string; error?: boolean };

const SUGGESTIONS = [
  'Who are the top 5 GP performers this month?',
  'How is each branch doing on GP this month?',
  'Show walk-ins for all stores yesterday',
  'Which salespeople are below target in HAMDAN?',
];

export default function AiSearchScreen() {
  const { user } = useAuthStore();
  const [query, setQuery] = useState('');
  const [messages, setMessages] = useState<Msg[]>([]);
  const [loading, setLoading] = useState(false);
  const [recent, setRecent] = useState<string[]>([]);
  const sessionId = useRef<string | undefined>(undefined);
  const scrollRef = useRef<ScrollView>(null);

  const loadRecent = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get('/ai-search/recent', { params: { employee_id: user.employee_id } });
      setRecent(r.data?.recent || []);
    } catch { /* silent */ }
  }, [user?.employee_id]);

  useEffect(() => { loadRecent(); }, [loadRecent]);

  const ask = useCallback(async (q: string) => {
    const question = (q || '').trim();
    if (!question || loading || !user?.employee_id) return;
    setQuery('');
    setMessages((m) => [...m, { role: 'user', text: question }]);
    setLoading(true);
    setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 60);
    try {
      const res = await api.post('/ai-search/ask', {
        employee_id: user.employee_id, query: question, session_id: sessionId.current,
      });
      sessionId.current = res.data?.session_id || sessionId.current;
      setMessages((m) => [...m, { role: 'assistant', text: res.data?.answer || 'No answer.' }]);
    } catch (e: any) {
      const detail = e?.response?.data?.detail || 'Something went wrong. Please try again.';
      setMessages((m) => [...m, { role: 'assistant', text: detail, error: true }]);
    } finally {
      setLoading(false);
      setTimeout(() => scrollRef.current?.scrollToEnd({ animated: true }), 80);
    }
  }, [loading, user?.employee_id]);

  const empty = messages.length === 0;

  return (
    <SafeAreaView style={styles.container} edges={['top']} testID="ai-search-screen">
      <View style={styles.header}>
        <BackButton />
        <View style={styles.headerTitleWrap}>
          <Ionicons name="sparkles" size={18} color="#7C3AED" />
          <Text style={styles.headerTitle} testID="ai-search-title">Ask Nishka</Text>
        </View>
        <View style={{ width: 34 }} />
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView ref={scrollRef} style={{ flex: 1 }} contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
          {empty ? (
            <View style={styles.intro} testID="ai-search-intro">
              <View style={styles.introIcon}><Ionicons name="sparkles" size={26} color="#7C3AED" /></View>
              <Text style={styles.introTitle}>Ask about your business in plain English</Text>
              <Text style={styles.introSub}>Sales, GP, achievement, walk-ins and incentives — answered from live data, scoped to your branches.</Text>
              {SUGGESTIONS.map((s, i) => (
                <TouchableOpacity key={i} style={styles.chip} onPress={() => ask(s)} testID={`ai-suggestion-${i}`}>
                  <Ionicons name="arrow-forward-circle-outline" size={16} color="#7C3AED" />
                  <Text style={styles.chipText}>{s}</Text>
                </TouchableOpacity>
              ))}
              {recent.length > 0 && (
                <View style={styles.recentWrap} testID="ai-recent-section">
                  <Text style={styles.recentHeading}>RECENT</Text>
                  {recent.map((s, i) => (
                    <TouchableOpacity key={`r-${i}`} style={[styles.chip, styles.recentChip]} onPress={() => ask(s)} testID={`ai-recent-${i}`}>
                      <Ionicons name="time-outline" size={16} color="#6B7280" />
                      <Text style={[styles.chipText, { color: Colors.textSecondary }]} numberOfLines={1}>{s}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              )}
            </View>
          ) : (
            messages.map((m, i) => (
              <View key={i} style={[styles.bubbleRow, m.role === 'user' ? styles.rowRight : styles.rowLeft]}>
                <View style={[styles.bubble, m.role === 'user' ? styles.userBubble : styles.aiBubble, m.error && styles.errBubble]} testID={`ai-msg-${m.role}-${i}`}>
                  <Text style={[styles.bubbleText, m.role === 'user' && { color: '#fff' }, m.error && { color: '#B91C1C' }]}>{m.text}</Text>
                </View>
              </View>
            ))
          )}
          {loading && (
            <View style={[styles.bubbleRow, styles.rowLeft]}>
              <View style={[styles.bubble, styles.aiBubble, { flexDirection: 'row', alignItems: 'center', gap: 8 }]} testID="ai-loading">
                <ActivityIndicator size="small" color="#7C3AED" />
                <Text style={styles.thinking}>Thinking…</Text>
              </View>
            </View>
          )}
        </ScrollView>

        <View style={styles.inputBar}>
          <TextInput
            style={styles.input}
            placeholder="Ask a question…"
            placeholderTextColor={Colors.textSecondary}
            value={query}
            onChangeText={setQuery}
            onSubmitEditing={() => ask(query)}
            returnKeyType="send"
            editable={!loading}
            testID="ai-search-input"
          />
          <TouchableOpacity
            style={[styles.sendBtn, (!query.trim() || loading) && styles.sendBtnDisabled]}
            onPress={() => ask(query)}
            disabled={!query.trim() || loading}
            testID="ai-search-send"
          >
            <Ionicons name="send" size={18} color="#fff" />
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#F7F7FB' },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#EEE' },
  headerTitleWrap: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  headerTitle: { fontSize: 17, fontWeight: '800', color: Colors.text },
  body: { padding: 16, paddingBottom: 24 },
  intro: { alignItems: 'center', paddingVertical: 24 },
  introIcon: { width: 56, height: 56, borderRadius: 16, backgroundColor: '#F3E8FF', alignItems: 'center', justifyContent: 'center', marginBottom: 14 },
  introTitle: { fontSize: 18, fontWeight: '800', color: Colors.text, textAlign: 'center', marginBottom: 6 },
  introSub: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginBottom: 18, lineHeight: 19, maxWidth: 340 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: '#EAD9FB', borderRadius: 12, paddingVertical: 12, paddingHorizontal: 14, marginBottom: 10, width: '100%', maxWidth: 380 },
  chipText: { flex: 1, fontSize: 13.5, color: Colors.text, fontWeight: '600' },
  recentWrap: { width: '100%', maxWidth: 380, marginTop: 8 },
  recentHeading: { fontSize: 11, fontWeight: '800', color: Colors.textSecondary, letterSpacing: 1, marginBottom: 8, marginLeft: 2 },
  recentChip: { borderColor: '#E5E7EB', backgroundColor: '#FAFAFB' },
  bubbleRow: { marginBottom: 10, flexDirection: 'row' },
  rowRight: { justifyContent: 'flex-end' },
  rowLeft: { justifyContent: 'flex-start' },
  bubble: { maxWidth: '86%', borderRadius: 14, paddingVertical: 10, paddingHorizontal: 14 },
  userBubble: { backgroundColor: '#7C3AED', borderTopRightRadius: 4 },
  aiBubble: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#ECECF2', borderTopLeftRadius: 4 },
  errBubble: { backgroundColor: '#FEF2F2', borderColor: '#FCA5A5' },
  bubbleText: { fontSize: 14, color: Colors.text, lineHeight: 20 },
  thinking: { fontSize: 13, color: '#7C3AED', fontWeight: '600' },
  inputBar: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: '#EEE' },
  input: { flex: 1, backgroundColor: '#F2F2F7', borderRadius: 22, paddingHorizontal: 16, paddingVertical: Platform.OS === 'ios' ? 12 : 8, fontSize: 14, color: Colors.text },
  sendBtn: { width: 42, height: 42, borderRadius: 21, backgroundColor: '#7C3AED', alignItems: 'center', justifyContent: 'center' },
  sendBtnDisabled: { backgroundColor: '#C4B5E8' },
});
