import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { complaintsApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const LBL: Record<string, string> = { open: 'Open', in_review: 'In review', resolved: 'Resolved', closed: 'Closed' };
const when = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');

export default function ComplaintDetail() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const [c, setC] = useState<any>(null);
  const [text, setText] = useState(''); const [note, setNote] = useState('');
  const [err, setErr] = useState(''); const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); setC(await complaintsApi.get(String(code))); } catch (e) { setErr(errText(e)); } }, [code]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, after?: () => void) => { setBusy(true); setErr(''); try { setC(await fn()); after?.(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const Btn = ({ t, onPress, red, id }: any) => (<TouchableOpacity style={[s.btn, red && { backgroundColor: '#C62828' }, busy && { opacity: 0.6 }]} disabled={busy} onPress={onPress} testID={id}><Text style={s.btnTxt}>{t}</Text></TouchableOpacity>);
  const canWrite = c && c.status !== 'closed' && !(c.status === 'resolved' && !c.is_handler);
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        {!!err && <Text style={s.err} testID="cp-error">{err}</Text>}
        {!c && !err && <ActivityIndicator color={ROSE} />}
        {c && (<>
          <Text style={s.h1}>{c.subject}</Text>
          <Text style={s.sub}>{c.code} · {c.category} · {LBL[c.status]} · raised {when(c.created_at)}{c.is_handler ? ` by ${c.raised_by_name}` : ''}</Text>
          <Card style={{ marginBottom: 12 }}><Text style={s.txt}>{c.details}</Text>{c.is_handler && !!c.against_id && <Text style={s.note}>{tr("About:")} {c.against_id}</Text>}
            {!!c.outcome && <Text style={[s.note, { marginTop: 8 }]}>{tr("Outcome:")} {c.outcome}</Text>}</Card>
          <Text style={s.h2}>{tr("Messages")}</Text>
          {c.messages.length === 0 && <Text style={s.note}>{tr("No messages yet.")}</Text>}
          {c.messages.map((m: any, i: number) => (
            <View key={i} style={[s.msg, m.side === 'hr' ? s.hr : s.me]}><Text style={s.note}>{m.side === 'hr' ? 'HR' : m.by_name} · {when(m.at)}</Text><Text style={s.txt}>{m.text}</Text></View>))}
          {canWrite && (<View style={{ marginTop: 10 }}><TextInput style={[s.in, { height: 80, textAlignVertical: 'top' }]} multiline placeholder={tr("Write a message")} value={text} onChangeText={setText} testID="cp-text" />
            <Btn t={tr("Send")} id="cp-message" onPress={() => run(() => complaintsApi.message(c.code, text), () => setText(''))} /></View>)}
          {c.is_handler && c.status !== 'closed' && (<Card style={{ marginTop: 14 }}><Text style={s.h2}>{tr("Status")}</Text>
            <TextInput style={s.in} placeholder={tr("Outcome (required to resolve or close)")} value={note} onChangeText={setNote} testID="cp-note" />
            <View style={s.row}>
              {c.status === 'open' && <Btn t={tr("Start review")} id="cp-review" onPress={() => run(() => complaintsApi.setStatus(c.code, 'in_review'))} />}
              {c.status !== 'resolved' && <Btn t={tr("Resolve")} id="cp-resolve" onPress={() => run(() => complaintsApi.setStatus(c.code, 'resolved', note), () => setNote(''))} />}
              <Btn t={tr("Close")} red id="cp-close" onPress={() => run(() => complaintsApi.setStatus(c.code, 'closed', note), () => setNote(''))} /></View></Card>)}
          {c.is_mine && c.status === 'resolved' && !c.reopened && (<View style={{ marginTop: 14 }}><TextInput style={s.in} placeholder={tr("Why do you reopen it?")} value={text} onChangeText={setText} testID="cp-reopen-text" />
            <Btn t={tr("Reopen (once)")} id="cp-reopen" onPress={() => run(() => complaintsApi.reopen(c.code, text), () => setText(''))} /></View>)}
        </>)}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 22, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 14, fontSize: 13 },
  h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8 }, txt: { color: INK, fontSize: 14, lineHeight: 20 }, note: { fontSize: 12, color: MUTED, marginTop: 3 }, row: { flexDirection: 'row', gap: 10, marginTop: 10, flexWrap: 'wrap' },
  in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' }, btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 18, alignItems: 'center', marginTop: 8 },
  btnTxt: { color: '#fff', fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, msg: { padding: 10, borderRadius: 10, marginBottom: 8, maxWidth: '90%' },
  hr: { backgroundColor: '#f3e3e8', alignSelf: 'flex-start' }, me: { backgroundColor: '#e8f0fe', alignSelf: 'flex-end' },
});
