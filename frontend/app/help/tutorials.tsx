import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { LangChips, DEFAULT_LANGS, TutorialLang, loadLang, saveLang } from '../../components/help/TutorialBits';
import { TutorialAdminSheet } from '../../components/help/TutorialAdminSheet';

type Row = { key: string; icon: string; color: string; title: string; summary: string; steps: number; opened: boolean; finished: boolean; max_step: number;
  quiz?: { score: number; total: number } | null; quiz_total?: number };

/** pt.597 — Profile → User Manual: the step-by-step guides of the modules this person can open (nothing else is listed). */
export default function TutorialsScreen() {
  const [lang, setLang] = useState('en');
  const [langs, setLangs] = useState<TutorialLang[]>(DEFAULT_LANGS);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [canManage, setCanManage] = useState(false);
  const [err, setErr] = useState('');
  const [admin, setAdmin] = useState<Row | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (l: string) => {
    try {
      const r = await api.get(`/tutorials?lang=${l}`);
      setRows(r.data.tutorials); setLangs(r.data.langs || DEFAULT_LANGS); setCanManage(!!r.data.can_manage); setErr('');
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not load the guides'); setRows([]); }
  }, []);
  useEffect(() => { loadLang().then((l) => { setLang(l); load(l); }); }, [load]);
  const pick = (c: string) => { setLang(c); saveLang(c); load(c); };

  return (
    <SafeAreaView style={styles.container} edges={['top']}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => (router.canGoBack() ? router.back() : router.replace('/(tabs)/profile' as any))} style={styles.back} testID="tutorials-back">
          <Ionicons name="arrow-back" size={22} color={Colors.primaryDark} />
        </TouchableOpacity>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>User Manual</Text>
          <Text style={styles.sub}>Step-by-step guides for the modules you use</Text>
        </View>
      </View>
      <ScrollView contentContainerStyle={styles.body} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(lang); setRefreshing(false); }} />}>
        <LangChips langs={langs} value={lang} onChange={pick} />
        {rows === null ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : null}
        {err ? <Text style={styles.err} testID="tutorials-error">{err}</Text> : null}
        {rows && !rows.length && !err ? <Text style={styles.empty} testID="tutorials-empty">No guides for your modules yet.</Text> : null}
        {(rows || []).map((t, i) => (
          <View key={t.key} style={styles.card} testID={`tutorial-card-${t.key}`}>
            <TouchableOpacity style={styles.cardMain} onPress={() => router.push(`/help/tutorial/${t.key}` as any)} testID={`tutorial-open-${t.key}`} activeOpacity={0.85}>
              <View style={[styles.icon, { backgroundColor: t.color + '1A' }]}><Ionicons name={t.icon as any} size={24} color={t.color} /></View>
              <View style={{ flex: 1 }}>
                <Text style={styles.num}>GUIDE {i + 1}</Text>
                <Text style={styles.cardTitle}>{t.title}</Text>
                <Text style={styles.cardSum}>{t.summary}</Text>
                <View style={styles.metaRow}>
                  <Text style={styles.meta}>{t.steps} steps</Text>
                  <Text style={[styles.pill, t.finished ? styles.pillDone : t.opened ? styles.pillGoing : styles.pillNew]} testID={`tutorial-state-${t.key}`}>
                    {t.finished ? 'Finished ✓' : t.opened ? `Step ${Math.max(1, t.max_step + 1)} of ${t.steps}` : 'New'}
                  </Text>
                  {t.quiz ? (
                    <Text style={[styles.pill, t.quiz.score === t.quiz.total ? styles.pillDone : styles.pillGoing]} testID={`tutorial-quiz-${t.key}`}>Quiz {t.quiz.score}/{t.quiz.total}</Text>
                  ) : null}
                </View>
              </View>
              <Ionicons name="chevron-forward" size={20} color={Colors.dustyLavender} />
            </TouchableOpacity>
            {canManage ? (
              <TouchableOpacity style={styles.adminBtn} onPress={() => setAdmin(t)} testID={`tutorial-admin-${t.key}`}>
                <Ionicons name="paper-plane-outline" size={15} color={Colors.primary} />
                <Text style={styles.adminText}>Send to team · who opened · download</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        ))}
        <View style={styles.note} testID="tutorials-privacy-note">
          <Ionicons name="lock-closed-outline" size={16} color={Colors.dustyLavender} />
          <Text style={styles.noteText}>These guides stay inside Nishka One. Screenshots are blocked and each screen carries your ID.</Text>
        </View>
      </ScrollView>
      {admin ? <TutorialAdminSheet tutorial={admin} langs={langs} onClose={() => setAdmin(null)} /> : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  back: { width: 40, height: 40, borderRadius: 20, borderWidth: 1, borderColor: Colors.border, alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 20, fontWeight: '800', color: Colors.primaryDark },
  sub: { fontSize: 12.5, color: Colors.dustyLavender, marginTop: 1 },
  body: { padding: 16, gap: 14, paddingBottom: 40 },
  err: { color: '#B91C1C', fontSize: 13 },
  empty: { color: Colors.dustyLavender, textAlign: 'center', marginTop: 30 },
  card: { backgroundColor: '#fff', borderRadius: 18, borderWidth: 1, borderColor: Colors.border, overflow: 'hidden' },
  cardMain: { flexDirection: 'row', alignItems: 'center', gap: 14, padding: 16 },
  icon: { width: 52, height: 52, borderRadius: 16, alignItems: 'center', justifyContent: 'center' },
  num: { fontSize: 10.5, fontWeight: '800', color: Colors.primary, letterSpacing: 1.2 },
  cardTitle: { fontSize: 16, fontWeight: '800', color: Colors.primaryDark, marginTop: 2 },
  cardSum: { fontSize: 13, color: '#5B4A50', marginTop: 4, lineHeight: 18 },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 10 },
  meta: { fontSize: 12, color: Colors.dustyLavender, fontWeight: '600' },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 3, borderRadius: 999, overflow: 'hidden' },
  pillNew: { backgroundColor: '#FDF2F5', color: Colors.primary },
  pillGoing: { backgroundColor: '#FEF3C7', color: '#92400E' },
  pillDone: { backgroundColor: '#DCFCE7', color: '#166534' },
  adminBtn: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 16, paddingVertical: 11, borderTopWidth: 1, borderTopColor: '#F6E4EA', backgroundColor: '#FFFAFB' },
  adminText: { fontSize: 12.5, fontWeight: '700', color: Colors.primary },
  note: { flexDirection: 'row', gap: 8, alignItems: 'flex-start', paddingHorizontal: 4, marginTop: 4 },
  noteText: { flex: 1, fontSize: 12, color: Colors.dustyLavender, lineHeight: 17 },
});
