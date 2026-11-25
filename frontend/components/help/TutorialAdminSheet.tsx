import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, Modal, ScrollView, TouchableOpacity, TextInput, ActivityIndicator, Alert, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api, openAuthedUrl } from '../../services/api';
import Colors from '../../constants/Colors';
import { LangChips, TutorialLang } from './TutorialBits';
import { formatDateTimeDDMMYYYY as formatDateTime } from '../../utils/dateFormat';

type Send = { send_id: string; at: string; by_name: string; note: string; count: number; opened: number; finished: number; reminded_at?: string };
type Person = { employee_id: string; name: string; store: string; opened_at?: string; finished_at?: string; step: number; steps: number; quiz?: { score: number; total: number } | null };
const say = (t: string, m: string) => (Platform.OS === 'web' ? window.alert(`${t}\n\n${m}`) : Alert.alert(t, m));

/** pt.597 — HR / admins: download this guide (PDF / PowerPoint), send it to people (bell + WhatsApp link into the app), see who opened it. */
export const TutorialAdminSheet = ({ tutorial, langs, onClose }: { tutorial: { key: string; title: string }; langs: TutorialLang[]; onClose: () => void }) => {
  const [lang, setLang] = useState('en');
  const [stores, setStores] = useState<string[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [everyone, setEveryone] = useState(true);
  const [note, setNote] = useState('');
  const [count, setCount] = useState<number | null>(null);
  const [busy, setBusy] = useState('');
  const [sends, setSends] = useState<Send[]>([]);
  const [open, setOpen] = useState<{ id: string; people: Person[] } | null>(null);
  const base = (api.defaults.baseURL || '').replace(/\/api\/?$/, '');
  const body = { everyone, stores: everyone ? [] : picked, note };

  const loadSends = () => api.get(`/tutorials/admin/sends?key=${tutorial.key}`).then((r) => setSends(r.data.sends || [])).catch(() => {});
  useEffect(() => { api.get('/tutorials/admin/status').then((r) => setStores(r.data.stores || [])).catch(() => {}); loadSends(); }, []);
  useEffect(() => { setCount(null); }, [everyone, picked]);

  const run = async (what: string, fn: () => Promise<void>) => { setBusy(what); try { await fn(); } catch (e: any) { say('Could not do that', e?.response?.data?.detail || 'Please try again'); } setBusy(''); };
  const check = () => run('check', async () => { const r = await api.post(`/tutorials/${tutorial.key}/send`, { ...body, dry_run: true }); setCount(r.data.count); });
  const send = () => run('send', async () => { const r = await api.post(`/tutorials/${tutorial.key}/send`, body); say('Sent', r.data.message); setNote(''); setCount(null); loadSends(); });
  const people = (id: string) => run('people', async () => { const r = await api.get(`/tutorials/admin/sends/${id}`); setOpen({ id, people: r.data.people || [] }); });
  const remind = (id: string) => run('remind', async () => { const r = await api.post(`/tutorials/admin/sends/${id}/remind`); say('Reminder', r.data.message); loadSends(); });
  const download = (fmt: string) => run(fmt, () => openAuthedUrl(`${base}/api/tutorials/${tutorial.key}/download?fmt=${fmt}&lang=${lang}`));

  return (
    <Modal transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet} testID="tutorial-admin-sheet">
          <View style={styles.top}>
            <Text style={styles.h} numberOfLines={2}>{tutorial.title}</Text>
            <TouchableOpacity onPress={onClose} testID="tutorial-admin-close"><Ionicons name="close" size={24} color={Colors.primaryDark} /></TouchableOpacity>
          </View>
          <ScrollView contentContainerStyle={{ gap: 12, paddingBottom: 30 }}>
            <Text style={styles.sec}>DOWNLOAD TO SHARE YOURSELF</Text>
            <LangChips langs={langs} value={lang} onChange={setLang} small />
            <View style={styles.row}>
              {[['pdf', 'PDF'], ['pptx', 'PowerPoint']].map(([f, l]) => (
                <TouchableOpacity key={f} style={styles.outBtn} onPress={() => download(f)} testID={`tutorial-download-${f}`}>
                  {busy === f ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name={f === 'pdf' ? 'document-text-outline' : 'easel-outline'} size={16} color={Colors.primary} />}
                  <Text style={styles.outText}>{l}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <Text style={styles.hint}>Every page says confidential and carries your name.</Text>

            <Text style={styles.sec}>SEND IN THE APP</Text>
            <View style={styles.row}>
              {[[true, 'Everyone who uses it'], [false, 'Pick stores']].map(([v, l]) => (
                <TouchableOpacity key={String(v)} onPress={() => setEveryone(v as boolean)} style={[styles.chip, everyone === v && styles.chipOn]} testID={`tutorial-send-${v ? 'everyone' : 'stores'}`}>
                  <Text style={[styles.chipText, everyone === v && { color: '#fff' }]}>{l as string}</Text>
                </TouchableOpacity>
              ))}
            </View>
            {!everyone ? (
              <View style={styles.wrap}>
                {stores.map((s) => (
                  <TouchableOpacity key={s} onPress={() => setPicked((p) => (p.includes(s) ? p.filter((x) => x !== s) : [...p, s]))} style={[styles.chip, picked.includes(s) && styles.chipOn]} testID={`tutorial-store-${s}`}>
                    <Text style={[styles.chipText, picked.includes(s) && { color: '#fff' }]}>{s}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            ) : null}
            <TextInput value={note} onChangeText={setNote} placeholder="Short note (optional), e.g. Please read before Monday" style={styles.input} testID="tutorial-send-note" maxLength={300} />
            <View style={styles.row}>
              <TouchableOpacity style={styles.outBtn} onPress={check} testID="tutorial-send-check">
                {busy === 'check' ? <ActivityIndicator size="small" color={Colors.primary} /> : <Ionicons name="people-outline" size={16} color={Colors.primary} />}
                <Text style={styles.outText}>{count === null ? 'Who gets it?' : `${count} people`}</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[styles.fillBtn, (!everyone && !picked.length) && { opacity: 0.4 }]} disabled={!everyone && !picked.length} onPress={send} testID="tutorial-send-btn">
                {busy === 'send' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="paper-plane" size={15} color="#fff" />}
                <Text style={styles.fillText}>Send</Text>
              </TouchableOpacity>
            </View>
            <Text style={styles.hint}>Only people who can open this module get it — an app alert + WhatsApp link that opens the guide in the app.</Text>

            <Text style={styles.sec}>SENT BEFORE</Text>
            {!sends.length ? <Text style={styles.hint}>Not sent yet.</Text> : null}
            {sends.map((s) => (
              <View key={s.send_id} style={styles.send} testID={`tutorial-sent-${s.send_id}`}>
                <TouchableOpacity onPress={() => (open?.id === s.send_id ? setOpen(null) : people(s.send_id))}>
                  <Text style={styles.sendTop}>{formatDateTime(s.at)} · {s.by_name}</Text>
                  <Text style={styles.sendNum}>{s.opened} of {s.count} opened · {s.finished} finished</Text>
                </TouchableOpacity>
                {s.opened < s.count ? (
                  <TouchableOpacity onPress={() => remind(s.send_id)} style={styles.remind} testID={`tutorial-remind-${s.send_id}`}>
                    <Text style={styles.remindText}>Remind the {s.count - s.opened} who did not open it</Text>
                  </TouchableOpacity>
                ) : null}
                {open?.id === s.send_id ? open.people.map((p) => (
                  <Text key={p.employee_id} style={styles.person}>
                    {p.finished_at ? '✅' : p.opened_at ? '👀' : '⏳'} {p.name} · {p.store} — {p.finished_at ? 'finished' : p.opened_at ? `step ${p.step} of ${p.steps}` : 'not opened'}{p.quiz ? ` · quiz ${p.quiz.score}/${p.quiz.total}` : ''}
                  </Text>
                )) : null}
              </View>
            ))}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(54,18,27,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.background, borderTopLeftRadius: 24, borderTopRightRadius: 24, padding: 18, maxHeight: '88%' },
  top: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, marginBottom: 6 },
  h: { flex: 1, fontSize: 17, fontWeight: '800', color: Colors.primaryDark },
  sec: { fontSize: 11, fontWeight: '900', color: Colors.primary, letterSpacing: 1.2, marginTop: 8 },
  row: { flexDirection: 'row', gap: 10 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 12.5, fontWeight: '700', color: Colors.primaryDark },
  outBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 11, borderRadius: 999, borderWidth: 1, borderColor: Colors.primary, backgroundColor: '#fff' },
  outText: { fontSize: 13.5, fontWeight: '800', color: Colors.primary },
  fillBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 11, borderRadius: 999, backgroundColor: Colors.primary },
  fillText: { fontSize: 13.5, fontWeight: '800', color: '#fff' },
  hint: { fontSize: 12, color: Colors.dustyLavender, lineHeight: 17 },
  input: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14 },
  send: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 6 },
  sendTop: { fontSize: 12, color: Colors.dustyLavender },
  sendNum: { fontSize: 14, fontWeight: '800', color: Colors.primaryDark, marginTop: 2 },
  remind: { alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999, backgroundColor: '#FDF2F5' },
  remindText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  person: { fontSize: 12.5, color: '#3F2A31' },
});
