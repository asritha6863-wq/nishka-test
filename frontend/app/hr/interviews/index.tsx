import React, { useCallback, useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { hiringApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const REC: Record<string, string> = { proceed: 'Proceed', hold: 'Hold', reject: 'Reject' };
const REC_COLOR: Record<string, string> = { proceed: '#2E7D32', hold: '#F57C00', reject: '#C62828' };
const when = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');

/** The interviewer's list: only candidates whose turn it is, plus the interviews they already finished. */
export default function MyInterviews() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => { try { setErr(''); setD(await hiringApi.myInterviews()); } catch (e) { setErr(errText(e)); } }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const active = (d?.items || []).filter((x: any) => x.status === 'active');
  const done = (d?.items || []).filter((x: any) => x.status === 'done');
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page}>
        <Text style={s.h1}>{tr("My interviews")}</Text>
        <Text style={s.sub}>{tr("You see a candidate only while it is your turn to interview.")}</Text>
        {!!err && <Text style={s.err}>{err}</Text>}
        {!d && !err && <ActivityIndicator color={ROSE} style={{ marginTop: 30 }} />}
        {d && (<>
          <Text style={s.cap}>{tr("YOUR TURN (")}{active.length})</Text>
          {active.length === 0 && <Card><Text style={s.note}>{tr("No interview is waiting for you.")}</Text></Card>}
          {active.map((x: any) => (
            <TouchableOpacity key={x.interview_id} onPress={() => router.push(`/hr/interviews/${x.interview_id}` as any)} testID={`int-${x.interview_id}`}>
              <Card style={s.row}>
                <View style={{ flex: 1 }}><Text style={s.name}>{x.candidate_name}</Text><Text style={s.note}>{x.job_code} · {x.job_title} · {tr(x.label)}</Text>
                  <Text style={[s.note, { color: x.schedule?.at ? INK : '#F57C00' }]}>{x.schedule?.at ? `Scheduled: ${when(x.schedule.at)}` : 'Time not set yet'}</Text></View>
                <Text style={s.go}>{tr("Open ›")}</Text>
              </Card>
            </TouchableOpacity>
          ))}
          {done.length > 0 && <Text style={[s.cap, { marginTop: 20 }]}>{tr("DONE BY YOU (")}{done.length})</Text>}
          {done.map((x: any) => (
            <TouchableOpacity key={x.interview_id} onPress={() => router.push(`/hr/interviews/${x.interview_id}` as any)}>
              <Card style={s.row}>
                <View style={{ flex: 1 }}><Text style={s.name}>{x.candidate_name}</Text><Text style={s.note}>{x.job_code} · {tr(x.label)}</Text></View>
                <Text style={[s.pill, { color: REC_COLOR[x.recommendation], backgroundColor: (REC_COLOR[x.recommendation] || '#999') + '22' }]}>{REC[x.recommendation]}</Text>
              </Card>
            </TouchableOpacity>
          ))}
        </>)}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 80, maxWidth: 820, width: '100%', alignSelf: 'center' },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 16 }, cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8, marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 10 }, name: { fontSize: 16, fontWeight: '700', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3 },
  go: { color: ROSE, fontWeight: '800' }, pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' }, err: { color: '#C62828', fontWeight: '600' },
});
