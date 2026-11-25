import React, { useState } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

export type QuizQ = { q: string; options: string[] };
type Result = { score: number; total: number; right: boolean[]; correct: number[]; passed: boolean; first: { score: number; total: number } | null; attempts: number };

/** pt.598 — 3 questions after the last step; the first try is what HR sees, the right answers are shown after submitting. */
export const TutorialQuiz = ({ tutorialKey, quiz, lang, color, previous, onDone }: {
  tutorialKey: string; quiz: QuizQ[]; lang: string; color: string; previous?: { score: number; total: number } | null; onDone: () => void;
}) => {
  const [answers, setAnswers] = useState<(number | null)[]>(quiz.map(() => null));
  const [res, setRes] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const ready = answers.every((a) => a !== null);

  const submit = async () => {
    setBusy(true); setErr('');
    try { setRes((await api.post(`/tutorials/${tutorialKey}/quiz`, { answers, lang })).data); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save your answers'); }
    setBusy(false);
  };
  const retry = () => { setRes(null); setAnswers(quiz.map(() => null)); };

  return (
    <View style={{ flex: 1 }}>
      <ScrollView contentContainerStyle={styles.body} testID="tutorial-quiz">
        <Text style={[styles.tag, { color }]}>QUICK QUIZ · {quiz.length} QUESTIONS</Text>
        <Text style={styles.h}>{res ? (res.passed ? 'All right — well done!' : `You got ${res.score} of ${res.total}`) : 'Check what you learned'}</Text>
        {!res && previous ? <Text style={styles.prev} testID="tutorial-quiz-previous">Your first try: {previous.score} of {previous.total}. A new try is practice only.</Text> : null}
        {res ? <Text style={styles.prev} testID="tutorial-quiz-score">{res.first && res.attempts > 1 ? `Your first try (what HR sees): ${res.first.score} of ${res.first.total}.` : 'Saved — HR sees this first try.'}</Text> : null}
        {quiz.map((q, n) => (
          <View key={n} style={styles.card} testID={`tutorial-quiz-q-${n}`}>
            <Text style={styles.q}>{n + 1}. {q.q}</Text>
            {q.options.map((o, k) => {
              const picked = answers[n] === k;
              const good = !!res && res.correct[n] === k;
              const bad = !!res && picked && !good;
              return (
                <TouchableOpacity key={k} disabled={!!res} onPress={() => setAnswers((a) => a.map((x, i) => (i === n ? k : x)))}
                  style={[styles.opt, picked && { borderColor: color, backgroundColor: color + '12' }, good && styles.good, bad && styles.bad]} testID={`tutorial-quiz-q-${n}-opt-${k}`}>
                  <Ionicons name={good ? 'checkmark-circle' : bad ? 'close-circle' : picked ? 'radio-button-on' : 'radio-button-off'} size={20}
                    color={good ? '#15803D' : bad ? '#B91C1C' : picked ? color : Colors.dustyLavender} />
                  <Text style={styles.optText}>{o}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
        ))}
        {err ? <Text style={styles.err} testID="tutorial-quiz-error">{err}</Text> : null}
      </ScrollView>
      <View style={styles.nav}>
        {res ? (
          <>
            {!res.passed ? <TouchableOpacity style={[styles.btn, styles.ghost]} onPress={retry} testID="tutorial-quiz-retry"><Text style={styles.ghostText}>Try again</Text></TouchableOpacity> : null}
            <TouchableOpacity style={[styles.btn, { backgroundColor: color }]} onPress={onDone} testID="tutorial-quiz-done"><Text style={styles.btnText}>Done</Text><Ionicons name="checkmark" size={18} color="#fff" /></TouchableOpacity>
          </>
        ) : (
          <TouchableOpacity style={[styles.btn, { backgroundColor: color }, (!ready || busy) && { opacity: 0.4 }]} disabled={!ready || busy} onPress={submit} testID="tutorial-quiz-submit">
            {busy ? <ActivityIndicator color="#fff" /> : <><Text style={styles.btnText}>Check my answers</Text><Ionicons name="send" size={16} color="#fff" /></>}
          </TouchableOpacity>
        )}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  body: { padding: 20, paddingBottom: 30, gap: 14 },
  tag: { fontSize: 11.5, fontWeight: '900', letterSpacing: 1.3 },
  h: { fontSize: 24, fontWeight: '800', color: Colors.primaryDark, lineHeight: 31 },
  prev: { fontSize: 13, color: '#5B4A50', marginTop: -6 },
  card: { backgroundColor: '#fff', borderRadius: 16, borderWidth: 1, borderColor: Colors.border, padding: 14, gap: 8 },
  q: { fontSize: 15.5, fontWeight: '800', color: Colors.primaryDark, lineHeight: 22 },
  opt: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 11, borderRadius: 12, borderWidth: 1, borderColor: Colors.border },
  good: { borderColor: '#16A34A', backgroundColor: '#DCFCE7' },
  bad: { borderColor: '#DC2626', backgroundColor: '#FEE2E2' },
  optText: { flex: 1, fontSize: 14.5, color: '#3F2A31', lineHeight: 20 },
  err: { color: '#B91C1C', fontSize: 13 },
  nav: { flexDirection: 'row', gap: 12, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderTopWidth: 1, borderTopColor: Colors.border },
  btn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 13, borderRadius: 999 },
  btnText: { fontSize: 15, fontWeight: '800', color: '#fff' },
  ghost: { borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  ghostText: { fontSize: 15, fontWeight: '800', color: Colors.primaryDark },
});
