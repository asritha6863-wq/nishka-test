import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import { hiringApi, errText } from '../../services/hrApi';
import { Card, INK, MUTED, ROSE } from './charts';
import { tr } from '../../i18n';

const when = (s?: string) => (s ? new Date(s).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');

/** Messages between HR and the candidate. The candidate reads and answers them on their candidate page (careers site or private link);
 *  nothing is e-mailed. Opening this card marks the candidate's messages as read. */
export function CandidateMessages({ candidateId, closed }: { candidateId: string; closed?: boolean }) {
  const [list, setList] = useState<any[] | null>(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { setList(await hiringApi.messages(candidateId)); setErr(''); } catch (e) { setErr(errText(e)); }
  }, [candidateId]);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  const send = async () => {
    const t = text.trim();
    if (t.length < 2) return;
    setBusy(true); setErr('');
    try { setList(await hiringApi.sendMessage(candidateId, t)); setText(''); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <Card style={s.card}>
      <Text style={s.cap}>{tr('MESSAGES WITH THE CANDIDATE')}</Text>
      <Text style={s.note}>{tr('The candidate sees these on their candidate page and can answer there. Nothing is e-mailed.')}</Text>
      {list === null ? <Text style={s.note}>…</Text> : !list.length ? <Text style={s.note} testID="msg-empty">{tr('No messages yet.')}</Text> : (
        <View style={{ gap: 8, marginTop: 6 }} testID="msg-list">
          {list.map((m) => (
            <View key={m.message_id} style={[s.bubble, m.from === 'hr' ? s.mine : s.theirs]}>
              <Text style={s.who}>{m.from === 'hr' ? `${m.name} · HR` : tr('Candidate')} · {when(m.at)}{m.from === 'hr' ? (m.read_by_candidate ? ` · ${tr('read')}` : ` · ${tr('not read yet')}`) : ''}</Text>
              <Text style={s.txt}>{m.text}</Text>
            </View>
          ))}
        </View>
      )}
      {!closed && (
        <View style={{ marginTop: 10, gap: 8 }}>
          <TextInput style={s.input} multiline value={text} onChangeText={setText} placeholder={tr('Write to the candidate…')} placeholderTextColor={MUTED} maxLength={2000} testID="msg-input" />
          <TouchableOpacity style={[s.btn, (busy || text.trim().length < 2) && s.dim]} disabled={busy || text.trim().length < 2} onPress={send} testID="msg-send">
            <Text style={s.btnTxt}>{busy ? tr('Sending…') : tr('Send message')}</Text>
          </TouchableOpacity>
        </View>
      )}
      {!!err && <Text style={s.err}>{err}</Text>}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { marginBottom: 12 },
  cap: { fontSize: 12, fontWeight: '800', color: INK, letterSpacing: 0.6 },
  note: { color: MUTED, fontSize: 13, marginTop: 4 },
  bubble: { borderRadius: 12, padding: 10, maxWidth: '90%' as any },
  mine: { alignSelf: 'flex-end', backgroundColor: '#FDE6EE' },
  theirs: { alignSelf: 'flex-start', backgroundColor: '#F4EEF0' },
  who: { fontSize: 11, color: MUTED, marginBottom: 3 },
  txt: { fontSize: 14, color: INK },
  input: { borderWidth: 1, borderColor: '#EADCDC', borderRadius: 10, padding: 10, minHeight: 70, fontSize: 14, color: INK, backgroundColor: '#fff', textAlignVertical: 'top' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800' },
  dim: { opacity: 0.5 },
  err: { color: '#C62828', marginTop: 8 },
});
