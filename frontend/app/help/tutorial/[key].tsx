import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, Image, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, authedUrl, refreshDownloadToken } from '../../../services/api';
import { useAuthStore } from '../../../store/authStore';
import Colors from '../../../constants/Colors';
import { PrivacyShield } from '../../../components/PrivacyShield';
import { LabelText, LangChips, DEFAULT_LANGS, loadLang, saveLang } from '../../../components/help/TutorialBits';
import { TutorialQuiz, QuizQ } from '../../../components/help/TutorialQuiz';

import { TopBar, HeaderActions } from '../../../components/ui/TopBar';
type Step = { title: string; body: string; image_url: string; who: string };
type Doc = { key: string; title: string; summary: string; color: string; translating: boolean; asked_lang: string; steps: Step[]; quiz?: QuizQ[];
  my_quiz?: { first: { score: number; total: number } } | null };

/** pt.597 — one guide, one step per screen, inside PrivacyShield (no screenshots on the phone, watermark on the web). */
export default function TutorialViewer() {
  const { key, send } = useLocalSearchParams<{ key: string; send?: string }>();
  const { user, isLoading } = useAuthStore();
  const [lang, setLang] = useState('en');
  const [doc, setDoc] = useState<Doc | null>(null);
  const [err, setErr] = useState('');
  const [i, setI] = useState(0);
  const [quizOn, setQuizOn] = useState(false);
  const [tokReady, setTokReady] = useState(false);
  const scroll = useRef<any>(null);
  const { height } = useWindowDimensions();
  const base = (api.defaults.baseURL || '').replace(/\/api\/?$/, '');

  const load = useCallback(async (l: string) => {
    try {
      const r = await api.get(`/tutorials/${key}?lang=${l}${send ? `&send_id=${encodeURIComponent(send)}` : ''}`);
      setDoc(r.data); setErr('');
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not open this guide'); }
  }, [key, send]);

  useEffect(() => {
    if (isLoading) return;
    if (!user?.employee_id) { AsyncStorage.setItem('post_login_route', `/help/tutorial/${key}${send ? `?send=${send}` : ''}`).finally(() => router.replace('/login')); return; }
    refreshDownloadToken(true).finally(() => setTokReady(true));
    loadLang().then((l) => { setLang(l); load(l); });
  }, [isLoading, user?.employee_id, key, send, load]);

  useEffect(() => { // a translation still being made → look again in 20 s
    if (!doc?.translating) return;
    const t = setTimeout(() => load(lang), 20000);
    return () => clearTimeout(t);
  }, [doc, lang, load]);

  const go = (n: number) => {
    if (!doc) return;
    const next = Math.max(0, Math.min(doc.steps.length - 1, n));
    setI(next); scroll.current?.scrollTo({ y: 0, animated: false });
    api.post(`/tutorials/${key}/progress`, { step: next, lang }).catch(() => {});
  };
  const pick = (c: string) => { setLang(c); saveLang(c); load(c); };
  const step = doc?.steps[i];
  const last = !!doc && i === doc.steps.length - 1;
  const hasQuiz = !!doc?.quiz?.length;
  const toList = () => router.replace('/help/tutorials' as any);
  const langName = DEFAULT_LANGS.find((l) => l.code === doc?.asked_lang)?.name || '';

  return (
    <PrivacyShield>
      <SafeAreaView style={styles.container} edges={['top', 'bottom']}>
        <TopBar compact title={<>{doc?.title || 'Guide'}</>} back={false} right={<HeaderActions><TouchableOpacity onPress={() => (router.canGoBack() ? router.back() : router.replace('/help/tutorials' as any))} style={styles.back} testID="tutorial-back">
            <Ionicons name="arrow-back" size={22} color={Colors.primaryDark} />
          </TouchableOpacity></HeaderActions>} />
        <View style={styles.langBar}><LangChips langs={DEFAULT_LANGS} value={lang} onChange={pick} small /></View>
        {err ? <Text style={styles.err} testID="tutorial-error">{err}</Text> : null}
        {!doc && !err ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 50 }} /> : null}
        {doc && quizOn && hasQuiz ? (
          <TutorialQuiz tutorialKey={doc.key} quiz={doc.quiz!} lang={lang} color={doc.color} previous={doc.my_quiz?.first} onDone={toList} />
        ) : null}
        {doc && step && !quizOn ? (
          <>
            <View style={styles.bars} testID="tutorial-progress">
              {doc.steps.map((_, n) => <TouchableOpacity key={n} onPress={() => go(n)} style={[styles.bar, n <= i && { backgroundColor: doc.color }]} testID={`tutorial-bar-${n}`} />)}
            </View>
            {doc.translating ? <Text style={styles.wait} testID="tutorial-translating">{langName} is being prepared — showing English for now.</Text> : null}
            <ScrollView ref={scroll} contentContainerStyle={styles.body}>
              <View style={styles.tagRow}>
                <Text style={[styles.tag, { color: doc.color }]} testID="tutorial-step-tag">STEP {i + 1} OF {doc.steps.length}</Text>
                {step.who === 'managers' ? <Text style={styles.mgr} testID="tutorial-step-managers">Managers</Text> : null}
              </View>
              <Text style={styles.sTitle} testID="tutorial-step-title">{step.title}</Text>
              <LabelText text={step.body} style={styles.sBody} testID="tutorial-step-body" />
              {step.image_url && tokReady ? (
                <View style={styles.phone} testID="tutorial-step-image">
                  <Image source={{ uri: authedUrl(base + step.image_url) }} style={{ width: '100%', height: Math.min(560, height * 0.62), borderRadius: 18 }} resizeMode="contain" />
                </View>
              ) : null}
            </ScrollView>
            <View style={styles.nav}>
              <TouchableOpacity onPress={() => go(i - 1)} disabled={i === 0} style={[styles.navBtn, styles.prev, i === 0 && { opacity: 0.35 }]} testID="tutorial-prev">
                <Ionicons name="chevron-back" size={18} color={Colors.primaryDark} /><Text style={styles.prevText}>Back</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={() => (last ? (hasQuiz ? setQuizOn(true) : toList()) : go(i + 1))} style={[styles.navBtn, { backgroundColor: doc.color }]}
                testID={last ? (hasQuiz ? 'tutorial-quiz-start' : 'tutorial-done') : 'tutorial-next'}>
                <Text style={styles.nextText}>{last ? (hasQuiz ? 'Quick quiz' : 'Done') : 'Next'}</Text><Ionicons name={last ? (hasQuiz ? 'help-circle-outline' : 'checkmark') : 'chevron-forward'} size={18} color="#fff" />
              </TouchableOpacity>
            </View>
          </>
        ) : null}
      </SafeAreaView>
    </PrivacyShield>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingTop: 10, paddingBottom: 8, backgroundColor: '#fff' },
  back: { width: 40, height: 40, borderRadius: 20, borderWidth: 1, borderColor: Colors.border, alignItems: 'center', justifyContent: 'center' },
  hTitle: { flex: 1, fontSize: 17, fontWeight: '800', color: Colors.primaryDark },
  langBar: { backgroundColor: '#fff', paddingHorizontal: 16, paddingBottom: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  err: { color: '#B91C1C', margin: 20, fontSize: 14 },
  bars: { flexDirection: 'row', gap: 4, paddingHorizontal: 16, paddingTop: 12 },
  bar: { flex: 1, height: 5, borderRadius: 3, backgroundColor: '#EBDDE2' },
  wait: { marginHorizontal: 16, marginTop: 10, fontSize: 12.5, color: '#92400E', backgroundColor: '#FEF3C7', padding: 8, borderRadius: 10 },
  body: { padding: 20, paddingBottom: 30 },
  tagRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  tag: { fontSize: 11.5, fontWeight: '900', letterSpacing: 1.3 },
  mgr: { fontSize: 11, fontWeight: '800', color: '#1D4ED8', backgroundColor: '#DBEAFE', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, overflow: 'hidden' },
  sTitle: { fontSize: 24, fontWeight: '800', color: Colors.primaryDark, marginTop: 6, lineHeight: 31 },
  sBody: { fontSize: 16, color: '#3F2A31', lineHeight: 25, marginTop: 10 },
  phone: { marginTop: 20, padding: 8, borderRadius: 26, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, alignSelf: 'center', width: '82%', maxWidth: 300 },
  nav: { flexDirection: 'row', gap: 12, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  navBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 13, borderRadius: 999 },
  prev: { borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  prevText: { fontSize: 15, fontWeight: '800', color: Colors.primaryDark },
  nextText: { fontSize: 15, fontWeight: '800', color: '#fff' },
});
