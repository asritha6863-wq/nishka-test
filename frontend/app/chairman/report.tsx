import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, ActivityIndicator, SafeAreaView, Platform, useWindowDimensions } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { createAudioPlayer } from 'expo-audio';
import { BackButton } from '../../components/BackButton';
import { api } from '../../services/api';
import { useLangStore, useT } from '../../i18n';
import { LanguageSwitch } from '../../components/LanguageSwitch';

type Period = 'today' | 'week' | 'month';
const PERIODS: [Period, string][] = [['today', 'Today'], ['week', 'This week'], ['month', 'This month']];
const TONE: Record<string, [string, string, string]> = {   // border, background, icon colour
  bad: ['#F5B5B5', '#FFF5F5', '#C62828'], warn: ['#F6D28B', '#FFFBF0', '#B45309'], ok: ['#BDE5C8', '#F4FBF6', '#2E7D32'], info: ['#E3D9DD', '#FFFFFF', '#8c7a80'],
};
const ICON: Record<string, any> = { waiting: 'hand-left-outline', sales: 'trending-up-outline', budget: 'wallet-outline', purchases: 'cart-outline', books: 'book-outline', people: 'people-outline', tasks: 'checkbox-outline' };
const PLUM = '#2A0E15', ROSE = '#C04365', MUTED = '#8c7a80';

/** Short sentences: browsers cut very long utterances, and the reader can follow sentence by sentence. */
const sentences = (t: string) => (t.match(/[^.!?؟]+[.!?؟]+/g) || [t]).map(x => x.trim()).filter(Boolean);
const webSpeech = () => (Platform.OS === 'web' && typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null);

/** The Chairman's report: what waits for him, sales, budgets, purchases, accounts, people, tasks. Read it, or tap Listen. */
export default function ChairmanReport() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const wide = width >= 900;
  const [period, setPeriod] = useState<Period>('today');
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [voice, setVoice] = useState<'idle' | 'loading' | 'speaking'>('idle');
  const [voiceNote, setVoiceNote] = useState('');
  const [copied, setCopied] = useState(false);
  const player = useRef<any>(null);
  const { t, lang } = useT();
  const langReady = useLangStore((x) => x.loaded);
  const reqNo = useRef(0);   // only the newest answer is shown (period / language changes)

  const load = useCallback(async (p: Period) => {
    if (!langReady) return;
    const my = ++reqNo.current;
    setBusy(true); setErr('');
    try { const r = (await api.get('/chairman/report', { params: { period: p, lang }, timeout: 60000 })).data; if (my === reqNo.current) setD(r); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'The report could not be loaded. Try again.'); }
    finally { setBusy(false); }
  }, [lang, langReady]);
  useFocusEffect(useCallback(() => { load(period); }, [load, period]));
  const stop = useCallback(() => {
    webSpeech()?.cancel();
    try { player.current?.pause(); } catch { /* not playing */ }
    setVoice('idle');
  }, []);
  useEffect(() => () => stop(), [stop]);   // leaving the page stops the voice

  const listen = async () => {
    if (!d?.speech) return;
    if (voice !== 'idle') { stop(); return; }
    setVoiceNote('');
    const ws = webSpeech();
    if (ws) {   // the browser's own voice: free, no key, works offline
      ws.cancel();
      const voices = ws.getVoices();
      const pick = d.lang === 'ar' ? voices.find(v => /^ar/i.test(v.lang))
        : voices.find(v => /en-GB/i.test(v.lang) && /female|libby|sonia|hazel|google uk/i.test(v.name)) || voices.find(v => /^en/i.test(v.lang));
      const parts = sentences(d.speech);
      parts.forEach((t, i) => {
        const u = new SpeechSynthesisUtterance(t);
        if (pick) u.voice = pick;
        u.lang = pick?.lang || (d.lang === 'ar' ? 'ar-AE' : 'en-GB'); u.rate = 0.95; u.pitch = 1;
        if (i === parts.length - 1) u.onend = () => setVoice('idle');
        u.onerror = () => setVoice('idle');
        ws.speak(u);
      });
      setVoice('speaking');
      return;
    }
    // phone app: the server voice (needs the AI key on the server)
    try {
      setVoice('loading');
      const r = (await api.post('/ai/voice/speak', { text: d.speech.slice(0, 4000) }, { timeout: 60000 })).data;
      const base = String(api.defaults.baseURL || '').replace(/\/api\/?$/, '');
      player.current = player.current || createAudioPlayer(null);
      player.current.replace({ uri: r.url.startsWith('http') ? r.url : base + r.url });
      player.current.play();
      setVoice('speaking');
      const sub = player.current.addListener?.('playbackStatusUpdate', (st: any) => { if (st?.didJustFinish) { setVoice('idle'); sub?.remove?.(); } });
    } catch (e: any) {
      setVoice('idle');
      setVoiceNote(e?.response?.status === 503 ? 'Voice on the phone needs the AI key on the server. Open the report on the web to listen with the browser voice.' : 'The voice could not start. Try again.');
    }
  };
  const copy = async () => { if (d?.text) { await Clipboard.setStringAsync(d.text); setCopied(true); setTimeout(() => setCopied(false), 2000); } };

  return (
    <SafeAreaView style={s.root} testID="chairman-report">
      <View style={s.top}>
        <BackButton testID="cr-back" />
        <View style={{ flex: 1 }}>
          <Text style={s.h1}>{t("Chairman's report")}</Text>
          <Text style={s.sub} numberOfLines={1}>{d ? `${d.label} · ${new Date(d.generated_at).toLocaleTimeString(lang === 'ar' ? 'ar-AE' : 'en-GB', { hour: '2-digit', minute: '2-digit' })}` : t('Loading…')}</Text>
        </View>
        <LanguageSwitch />
        <TouchableOpacity onPress={() => load(period)} style={s.iconBtn} testID="cr-refresh" accessibilityLabel="Refresh"><Ionicons name="refresh" size={20} color={PLUM} /></TouchableOpacity>
      </View>
      <ScrollView contentContainerStyle={[s.page, wide && { maxWidth: 1100 }]}>
        <View style={s.periods}>{PERIODS.map(([k, l]) => (
          <TouchableOpacity key={k} style={[s.chip, period === k && s.chipOn]} onPress={() => { stop(); setPeriod(k); }} testID={`cr-period-${k}`}>
            <Text style={[s.chipTxt, period === k && { color: '#fff' }]}>{t(l)}</Text></TouchableOpacity>))}</View>

        <View style={s.voiceCard}>
          <View style={{ flex: 1 }}>
            <Text style={s.headline} testID="cr-headline">{d?.headline || ' '}</Text>
            {!!d && <Text style={s.attn} testID="cr-attention">{d.attention ? t('{n} section(s) need your attention', { n: d.attention }) : t('Nothing urgent')}</Text>}
          </View>
          <TouchableOpacity style={[s.listen, voice !== 'idle' && { backgroundColor: PLUM }]} disabled={!d || busy} onPress={listen} testID="cr-listen" accessibilityLabel={voice === 'idle' ? 'Listen to the report' : 'Stop'}>
            {voice === 'loading' ? <ActivityIndicator color="#fff" /> : <Ionicons name={voice === 'idle' ? 'volume-high' : 'stop'} size={22} color="#fff" />}
            <Text style={s.listenTxt}>{voice === 'idle' ? t('Listen') : t('Stop')}</Text>
          </TouchableOpacity>
          <TouchableOpacity style={s.copy} disabled={!d} onPress={copy} testID="cr-copy"><Ionicons name={copied ? 'checkmark' : 'copy-outline'} size={18} color={ROSE} /><Text style={s.copyTxt}>{copied ? t('Copied') : t('Copy text')}</Text></TouchableOpacity>
        </View>
        {!!voiceNote && <Text style={s.note}>{voiceNote}</Text>}
        {!!err && <Text style={s.err} testID="cr-error">{err}</Text>}
        {busy && !d && <ActivityIndicator color={ROSE} style={{ marginTop: 30 }} />}

        <View style={wide ? s.grid : undefined}>
          {(d?.sections || []).map((x: any) => {
            const [bd, bg, ic] = TONE[x.status] || TONE.info;
            return (
              <View key={x.key} style={[s.card, { borderColor: bd, backgroundColor: bg }, wide && s.cell, x.key === 'waiting' && wide && { flexBasis: '100%' }]} testID={`cr-sec-${x.key}`}>
                <View style={s.cardHead}>
                  <Ionicons name={ICON[x.key] || 'document-text-outline'} size={18} color={ic} />
                  <Text style={s.cardTitle}>{x.title}</Text>
                  {x.path && <TouchableOpacity onPress={() => router.push(x.path)} testID={`cr-open-${x.key}`} hitSlop={{ top: 12, bottom: 12, left: 12, right: 12 }} style={{ paddingVertical: 6, paddingLeft: 10 }}><Text style={s.link}>{t('Open ›')}</Text></TouchableOpacity>}
                </View>
                {x.lines.map((l: string, i: number) => <Text key={i} style={s.line}>{l}</Text>)}
                {x.items?.length > 0 && (
                  <View style={x.key === 'waiting' ? undefined : s.items}>
                    {x.items.map((it: any, i: number) => (
                      <TouchableOpacity key={i} disabled={!it.path} onPress={() => it.path && router.push(it.path)} style={x.key === 'waiting' ? s.waitRow : s.item} testID={`cr-item-${x.key}-${i}`}>
                        <Text style={x.key === 'waiting' ? [s.line, { flex: 1, color: it.path ? ROSE : PLUM, fontWeight: '700' }] : s.itemLbl} numberOfLines={2}>{it.label}</Text>
                        <Text style={x.key === 'waiting' ? s.waitVal : [s.itemVal, it.flag === 'over' || it.flag === 'no_budget' ? { color: '#C62828' } : it.flag === 'warn' ? { color: '#B45309' } : null]}>{it.value}</Text>
                        {!!it.note && <Text style={s.itemNote} numberOfLines={2}>{it.note}</Text>}
                      </TouchableOpacity>))}
                  </View>)}
              </View>);
          })}
        </View>
        {!!d && <Text style={s.note}>{t("Built from the app's own data: procurement, department budgets, the imported books, HR and tasks. Complaints are never included.")}</Text>}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#F3F0F1' },
  top: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingVertical: 10, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#ece4e6' },
  h1: { fontSize: 20, fontWeight: '800', color: PLUM }, sub: { fontSize: 12, color: MUTED },
  iconBtn: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center' },
  page: { padding: 16, paddingBottom: 80, width: '100%', alignSelf: 'center' },
  periods: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 16, paddingVertical: 8, borderRadius: 18, borderWidth: 1, borderColor: '#e6dcdf', backgroundColor: '#fff' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: PLUM, fontWeight: '700' },
  voiceCard: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 16, padding: 16, borderWidth: 1, borderColor: '#f0dde3', marginBottom: 12 },
  headline: { fontSize: 16, fontWeight: '800', color: PLUM }, attn: { fontSize: 13, color: MUTED, marginTop: 3 },
  listen: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: ROSE, paddingHorizontal: 22, paddingVertical: 12, borderRadius: 28, minHeight: 48 },
  listenTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
  copy: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: ROSE, paddingHorizontal: 14, paddingVertical: 11, borderRadius: 24 }, copyTxt: { color: ROSE, fontWeight: '800' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 }, cell: { flexGrow: 1, flexBasis: 320 },
  card: { borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 12 },
  cardHead: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 6 }, cardTitle: { flex: 1, fontSize: 15, fontWeight: '800', color: PLUM },
  link: { paddingVertical: 8, color: ROSE, fontWeight: '800', fontSize: 13 },
  line: { fontSize: 13.5, color: PLUM, marginTop: 3, lineHeight: 19 },
  items: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  item: { flexGrow: 1, flexBasis: 120, backgroundColor: '#fff', borderRadius: 10, borderWidth: 1, borderColor: '#f0e6e9', padding: 10 },
  itemLbl: { fontSize: 12, color: MUTED }, itemVal: { fontSize: 15, fontWeight: '800', color: PLUM, marginTop: 2 }, itemNote: { fontSize: 11.5, color: MUTED, marginTop: 2, flexBasis: '100%' },
  waitRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#f5d6d6' },
  waitVal: { fontSize: 13.5, fontWeight: '800', color: PLUM },
  note: { fontSize: 12, color: MUTED, marginTop: 8 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
