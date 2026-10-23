import React, { useRef, useState, useCallback, useEffect } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, TextInput, KeyboardAvoidingView, Platform, Linking, Alert } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../constants/Colors';
import { useAuthStore } from '../store/authStore';
import { api } from '../services/api';
import { BackButton } from '../components/BackButton';
import { isoToDisplayDate } from '../utils/dateFormat';

type Msg = { role: 'user' | 'assistant'; text: string; error?: boolean; data?: any; intent?: string };
type Bar = { label: string; sub?: string; value: number; value2?: number; valueText?: string };

const SUGGESTIONS = [
  'Who are the top 5 GP performers this month?',
  'Category-wise sales for KARAMA this month',
  'How many bills and what average bill value did HAMDAN do last month?',
  '22K gold turnover and weight by branch this year',
  'Walk-ins and conversion % by branch this month vs last month',
  'Who is just below their next incentive slab this month?',
  'Which salespeople are below target in HAMDAN?',
];

// Intents whose live data can be rendered as a bar chart. Non-chartable
// answers (e.g. a single person's incentive, employee lookup) get no button.
const CHARTABLE = new Set(['top_performers', 'branch_performance', 'daily_sales', 'walk_ins', 'sales_turnover', 'incentive_alerts']);

const money = (n: number) => Math.round(Number(n) || 0).toLocaleString('en-US');

function buildSeries(intent?: string, data?: any): { bars: Bar[]; caption: string } | null {
  if (!intent || !data || !CHARTABLE.has(intent)) return null;
  let bars: Bar[] = [];
  let caption = '';
  if (intent === 'sales_turnover') {
    // pt.409 — chart the breakdown (category / purity / branch / day …) by net turnover; nothing to chart for a single total
    if (!Array.isArray(data.breakdown) || !data.breakdown.length) return null;
    caption = `Turnover (AED)${data.period ? ` · ${data.period}` : ''}`;
    bars = data.breakdown.filter((r: any) => !String(r.key || '').startsWith('OTHERS')).map((r: any) => ({ label: r.key, value: Number(r.turnover_net) || 0 }));
  } else if (intent === 'incentive_alerts') {
    // pt.411 — how close each person is to the next slab (gap in achievement points; smaller = closer)
    caption = `Gap to next slab (achievement %)${data.period ? ` · ${data.period}` : ''}`;
    bars = (data.near || []).map((r: any) => ({ label: r.name, sub: r.branch, value: Number(r.gap_pct) || 0, valueText: `${r.achievement_pct}% → ${r.next_threshold_pct}%` }));
  } else if (intent === 'top_performers') {
    const metric = data.metric === 'sales' ? 'sales' : 'gp';
    caption = metric === 'sales' ? 'Sales (AED)' : 'Gross Profit (AED)';
    bars = (data.results || []).map((r: any) => ({ label: r.name, sub: r.branch, value: Number(r[metric]) || 0 }));
  } else if (intent === 'branch_performance') {
    caption = 'Gross Profit (AED)';
    bars = (data.branches || []).map((b: any) => ({ label: b.branch, value: Number(b.gp) || 0 }));
  } else if (intent === 'daily_sales') {
    caption = `Gross Profit (AED)${data.date ? ` · ${isoToDisplayDate(data.date)}` : ''}`;
    bars = (data.results || []).map((r: any) => ({ label: r.branch, value: Number(r.gp) || 0 }));
  } else if (intent === 'walk_ins') {
    // pt.411 — walk-ins vs converted (purchase) groups per branch / day / month; single total → one grouped bar
    const rows: any[] = Array.isArray(data.breakdown) && data.breakdown.length ? data.breakdown : (data.totals ? [{ key: data.branch || 'All stores', ...data.totals }] : []);
    caption = `Walk-ins vs converted${data.period ? ` · ${data.period}` : ''}`;
    bars = rows.map((r: any) => {
      const w = Number(r.walk_ins) || 0; const c = Number(r.conversions) || 0;
      return { label: r.key, value: w, value2: c, valueText: `${w.toLocaleString('en-US')} · ${c.toLocaleString('en-US')} (${w ? Math.round((c / w) * 100) : 0}%)` };
    });
  }
  bars = bars.filter((b) => b.label);
  if (bars.length < 1 || !bars.some((b) => b.value > 0 || (b.value2 || 0) > 0)) return null;
  return { bars: bars.slice(0, intent === 'walk_ins' ? 12 : 8), caption };
}

const isMoney = (caption: string) => caption.includes('AED');

const BarChartInline = ({ bars, caption }: { bars: Bar[]; caption: string }) => {
  const max = Math.max(...bars.map((b) => b.value), 1);
  const dual = bars.some((b) => typeof b.value2 === 'number');
  const fmt = (n: number) => (isMoney(caption) ? money(n) : (Number(n) || 0).toLocaleString('en-US'));
  return (
    <View style={styles.chartWrap} testID="ai-chart">
      <Text style={styles.chartCaption}>{caption}</Text>
      {dual && (
        <View style={styles.chartLegend} testID="ai-chart-legend">
          <View style={[styles.legendDot, { backgroundColor: '#C4B5FD' }]} /><Text style={styles.legendText}>Walk-ins</Text>
          <View style={[styles.legendDot, { backgroundColor: '#7C3AED', marginLeft: 12 }]} /><Text style={styles.legendText}>Converted (purchase)</Text>
        </View>
      )}
      {bars.map((b, i) => (
        <View key={i} style={styles.chartRow} testID={`ai-chart-bar-${i}`}>
          <View style={styles.chartLabelWrap}>
            <Text style={styles.chartLabel} numberOfLines={1}>{b.label}</Text>
            {b.sub ? <Text style={styles.chartSub} numberOfLines={1}>{b.sub}</Text> : null}
          </View>
          <View style={styles.chartBarTrack}>
            <View style={[styles.chartBarFill, dual && styles.chartBarFillLight, { width: (`${Math.max((b.value / max) * 100, 2)}%` as any) }]} />
            {dual && <View style={[styles.chartBarFill, styles.chartBarFillOverlay, { width: (`${Math.max(((b.value2 || 0) / max) * 100, 1)}%` as any) }]} />}
          </View>
          <Text style={[styles.chartValue, dual && styles.chartValueWide]} numberOfLines={1}>{b.valueText ?? fmt(b.value)}</Text>
        </View>
      ))}
    </View>
  );
};

export default function AiSearchScreen() {
  const { user } = useAuthStore();
  const [query, setQuery] = useState('');
  const [messages, setMessages] = useState<Msg[]>([]);
  const [loading, setLoading] = useState(false);
  const [recent, setRecent] = useState<string[]>([]);
  const [pins, setPins] = useState<{ id: string; query: string; last_sent_at?: string | null }[]>([]);
  const [chartOpen, setChartOpen] = useState<Record<number, boolean>>({});
  const sessionId = useRef<string | undefined>(undefined);
  const scrollRef = useRef<ScrollView>(null);

  const toggleChart = useCallback((i: number) => setChartOpen((o) => ({ ...o, [i]: !o[i] })), []);

  // pt.410 — pin a question so its answer arrives with the 9 am WhatsApp brief
  const loadPins = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get('/ai-search/pins', { params: { employee_id: user.employee_id } });
      setPins(r.data?.pins || []);
    } catch { /* silent */ }
  }, [user?.employee_id]);

  const pinOf = useCallback((q: string) => pins.find((p) => p.query.trim().toLowerCase() === q.trim().toLowerCase()), [pins]);

  const togglePin = useCallback(async (q: string) => {
    if (!user?.employee_id) return;
    const existing = pinOf(q);
    try {
      if (existing) {
        await api.post(`/ai-search/pins/${existing.id}/remove`, { employee_id: user.employee_id, query: q });
      } else {
        await api.post('/ai-search/pins', { employee_id: user.employee_id, query: q });
      }
      await loadPins();
    } catch (e: any) {
      Alert.alert('Pin', e?.response?.data?.detail || 'Could not update the pin.');
    }
  }, [user?.employee_id, pinOf, loadPins]);

  const shareToWhatsApp = useCallback((text: string) => {
    const header = `*Nishka One*\n${new Date().toLocaleDateString('en-GB')}\n\n`;
    const url = `https://wa.me/?text=${encodeURIComponent(header + text)}`;
    Linking.openURL(url).catch(() => { /* silent — WhatsApp may not be installed */ });
  }, []);

  const loadRecent = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const r = await api.get('/ai-search/recent', { params: { employee_id: user.employee_id } });
      setRecent(r.data?.recent || []);
    } catch { /* silent */ }
  }, [user?.employee_id]);

  useEffect(() => { loadRecent(); loadPins(); }, [loadRecent, loadPins]);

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
      setMessages((m) => [...m, {
        role: 'assistant', text: res.data?.answer || 'No answer.',
        data: res.data?.data, intent: res.data?.intent,
      }]);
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
              {pins.length > 0 && (
                <View style={styles.recentWrap} testID="ai-pins-section">
                  <Text style={styles.recentHeading}>PINNED · ARRIVES WITH YOUR 9 AM WHATSAPP BRIEF</Text>
                  {pins.map((p, i) => (
                    <View key={`p-${p.id}`} style={[styles.chip, styles.pinChip]} testID={`ai-pin-${i}`}>
                      <Ionicons name="pin" size={16} color="#B45309" />
                      <TouchableOpacity style={{ flex: 1 }} onPress={() => ask(p.query)} testID={`ai-pin-ask-${i}`}>
                        <Text style={styles.chipText} numberOfLines={2}>{p.query}</Text>
                      </TouchableOpacity>
                      <TouchableOpacity onPress={() => togglePin(p.query)} hitSlop={8} testID={`ai-pin-remove-${i}`} accessibilityLabel="Unpin">
                        <Ionicons name="close-circle" size={18} color="#9CA3AF" />
                      </TouchableOpacity>
                    </View>
                  ))}
                </View>
              )}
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
            messages.map((m, i) => {
              const series = (m.role === 'assistant' && !m.error) ? buildSeries(m.intent, m.data) : null;
              const askedQ = m.role === 'assistant' ? (messages[i - 1]?.role === 'user' ? messages[i - 1].text : '') : '';
              const pinned = askedQ ? !!pinOf(askedQ) : false;
              return (
                <View key={i} style={[styles.bubbleRow, m.role === 'user' ? styles.rowRight : styles.rowLeft]}>
                  <View style={styles.msgCol}>
                    <View style={[styles.bubble, m.role === 'user' ? styles.userBubble : styles.aiBubble, m.error && styles.errBubble]} testID={`ai-msg-${m.role}-${i}`}>
                      <Text style={[styles.bubbleText, m.role === 'user' && { color: '#fff' }, m.error && { color: '#B91C1C' }]}>{m.text}</Text>
                    </View>
                    {m.role === 'assistant' && !m.error && (
                      <View style={styles.actionRow} testID={`ai-actions-${i}`}>
                        {series && (
                          <TouchableOpacity style={styles.actionBtn} onPress={() => toggleChart(i)} testID={`ai-chart-btn-${i}`}>
                            <Ionicons name="bar-chart-outline" size={15} color="#7C3AED" />
                            <Text style={styles.actionText}>{chartOpen[i] ? 'Hide chart' : 'Chart it'}</Text>
                          </TouchableOpacity>
                        )}
                        <TouchableOpacity style={styles.actionBtn} onPress={() => shareToWhatsApp(m.text)} testID={`ai-share-btn-${i}`}>
                          <Ionicons name="logo-whatsapp" size={15} color="#25D366" />
                          <Text style={styles.actionText}>Share to WhatsApp</Text>
                        </TouchableOpacity>
                        {!!askedQ && (
                          <TouchableOpacity style={[styles.actionBtn, pinned && styles.actionBtnOn]} onPress={() => togglePin(askedQ)} testID={`ai-pin-btn-${i}`}>
                            <Ionicons name={pinned ? 'pin' : 'pin-outline'} size={15} color="#B45309" />
                            <Text style={styles.actionText}>{pinned ? 'Pinned to 9 am brief ✓' : 'Pin to 9 am brief'}</Text>
                          </TouchableOpacity>
                        )}
                      </View>
                    )}
                    {series && chartOpen[i] && <BarChartInline bars={series.bars} caption={series.caption} />}
                  </View>
                </View>
              );
            })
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
  msgCol: { maxWidth: '88%' },
  bubble: { borderRadius: 14, paddingVertical: 10, paddingHorizontal: 14, alignSelf: 'flex-start' },
  userBubble: { backgroundColor: '#7C3AED', borderTopRightRadius: 4, alignSelf: 'flex-end' },
  aiBubble: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#ECECF2', borderTopLeftRadius: 4 },
  errBubble: { backgroundColor: '#FEF2F2', borderColor: '#FCA5A5' },
  bubbleText: { fontSize: 14, color: Colors.text, lineHeight: 20 },
  thinking: { fontSize: 13, color: '#7C3AED', fontWeight: '600' },
  actionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 6, marginLeft: 2 },
  actionBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#fff', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 20, paddingVertical: 6, paddingHorizontal: 11 },
  actionText: { fontSize: 12.5, fontWeight: '700', color: Colors.text },
  actionBtnOn: { backgroundColor: '#FFFBEB', borderColor: '#FCD34D' },
  pinChip: { borderColor: '#FCD34D', backgroundColor: '#FFFBEB' },
  chartWrap: { marginTop: 8, marginLeft: 2, backgroundColor: '#fff', borderWidth: 1, borderColor: '#ECECF2', borderRadius: 12, padding: 12 },
  chartCaption: { fontSize: 11, fontWeight: '800', color: '#7C3AED', letterSpacing: 0.5, marginBottom: 10, textTransform: 'uppercase' },
  chartRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 9 },
  chartLabelWrap: { width: 96, paddingRight: 8 },
  chartLabel: { fontSize: 11.5, fontWeight: '700', color: Colors.text },
  chartSub: { fontSize: 9.5, color: Colors.textSecondary },
  chartBarTrack: { flex: 1, height: 16, backgroundColor: '#F1EDFA', borderRadius: 8, overflow: 'hidden' },
  chartBarFill: { height: 16, backgroundColor: '#7C3AED', borderRadius: 8 },
  chartBarFillLight: { backgroundColor: '#C4B5FD' },
  chartBarFillOverlay: { position: 'absolute', left: 0, top: 0 },
  chartLegend: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  legendDot: { width: 10, height: 10, borderRadius: 5, marginRight: 5 },
  legendText: { fontSize: 11, color: Colors.textSecondary, fontWeight: '600' },
  chartValueWide: { width: 118 },
  chartValue: { width: 78, textAlign: 'right', fontSize: 11.5, fontWeight: '700', color: Colors.text },
  inputBar: { flexDirection: 'row', alignItems: 'center', gap: 8, padding: 10, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: '#EEE' },
  input: { flex: 1, backgroundColor: '#F2F2F7', borderRadius: 22, paddingHorizontal: 16, paddingVertical: Platform.OS === 'ios' ? 12 : 8, fontSize: 14, color: Colors.text },
  sendBtn: { width: 42, height: 42, borderRadius: 21, backgroundColor: '#7C3AED', alignItems: 'center', justifyContent: 'center' },
  sendBtnDisabled: { backgroundColor: '#C4B5E8' },
});
