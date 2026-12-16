import React, { useEffect, useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, Platform } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import { api } from '../../services/api';

/** PUBLIC page: no login. Job details + application form (name, email, CV PDF/DOCX up to 5 MB, privacy consent). */
const INK = '#36121B', ROSE = '#C04365', MUTED = '#6f5a60', LINE = '#ead7dc';
const MAX = 5 * 1024 * 1024;
const msg = (e: any) => {
  const d = e?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (e?.response?.status === 429) return 'Too many applications from this connection. Please try again later.';
  return 'We could not send your application. Please check your connection and try again.';
};

export default function Apply() {
  const router = useRouter();
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const [job, setJob] = useState<any>(null);
  const [gone, setGone] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [consent, setConsent] = useState(false);
  const [file, setFile] = useState<any>(null);          // web: File, native: {uri,name,mimeType}
  const [fileName, setFileName] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState('');
  const inputRef = useRef<any>(null);

  useEffect(() => {
    api.get(`/public/careers/jobs/${slug}`).then(r => setJob(r.data)).catch(e => setGone(e?.response?.status === 404 ? 'This position is no longer open.' : 'We could not load this position.'));
  }, [slug]);

  const checkFile = (name: string, size: number) => {
    if (!/\.(pdf|docx)$/i.test(name)) { setErr('Upload your CV as a PDF or DOCX file.'); return false; }
    if (size > MAX) { setErr('The CV is too big. Upload a PDF or DOCX of 5 MB or less.'); return false; }
    setErr(''); return true;
  };

  const pick = async () => {
    if (Platform.OS === 'web') { inputRef.current?.click(); return; }
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    if (checkFile(a.name, a.size || 0)) { setFile(a); setFileName(a.name); }
  };

  const submit = async () => {
    setErr('');
    if (name.trim().length < 2) return setErr('Enter your full name.');
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return setErr('Enter a valid email address.');
    if (!file) return setErr('Choose your CV file.');
    if (!consent) return setErr('Tick the box to accept the privacy notice.');
    const fd = new FormData();
    fd.append('full_name', name.trim());
    fd.append('email', email.trim());
    fd.append('consent', 'true');
    if (Platform.OS === 'web') fd.append('cv', file, fileName);
    else fd.append('cv', { uri: file.uri, name: file.name, type: file.mimeType || 'application/octet-stream' } as any);
    setBusy(true);
    try {
      const r = await api.post(`/public/careers/apply/${slug}`, fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 120000 });
      setDone(r.data?.reference || 'OK');
    } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };

  const back = <TouchableOpacity onPress={() => (router.canGoBack() ? router.back() : router.replace('/careers' as any))} testID="back-to-careers"><Text style={s.back}>← All open positions</Text></TouchableOpacity>;

  if (gone) return <View style={s.center}><Text style={s.h1}>{gone}</Text><View style={{ marginTop: 20 }}>{back}</View></View>;
  if (!job) return <View style={s.center}><ActivityIndicator color={ROSE} /></View>;
  if (done) return (
    <View style={s.center}>
      <Text style={s.ok}>✓</Text><Text style={s.h1}>Thank you, we received your application</Text>
      <Text style={s.p}>Position: {job.title}</Text><Text style={s.p}>Reference: {done}</Text>
      <Text style={[s.p, { textAlign: 'center' }]}>If your profile matches, our HR team will contact you by email.</Text>
      <View style={{ marginTop: 24 }}>{back}</View>
    </View>
  );

  const r = job.requirements || {};
  return (
    <ScrollView style={s.page} contentContainerStyle={s.content} keyboardShouldPersistTaps="handled">
      <View style={s.wrap}>
        {back}
        <Text style={s.h1}>{job.title}</Text>
        <Text style={s.meta}>{job.department}{job.location ? `  ·  ${job.location}` : ''}  ·  {job.openings} {job.openings === 1 ? 'opening' : 'openings'}</Text>
        <View style={s.card}>
          <Text style={s.h2}>About the role</Text>
          <Text style={s.p}>{job.description}</Text>
          {(r.education || r.experience || r.technical_skills?.length > 0 || r.languages?.length > 0 || r.min_years > 0) && <Text style={[s.h2, { marginTop: 14 }]}>What we are looking for</Text>}
          {!!r.education && <Text style={s.p}>Education: {r.education}</Text>}
          {!!r.experience && <Text style={s.p}>Experience: {r.experience}</Text>}
          {r.min_years > 0 && <Text style={s.p}>Minimum {r.min_years} years</Text>}
          {r.technical_skills?.length > 0 && <Text style={s.p}>Skills: {r.technical_skills.join(', ')}</Text>}
          {r.soft_skills?.length > 0 && <Text style={s.p}>Also: {r.soft_skills.join(', ')}</Text>}
          {r.languages?.length > 0 && <Text style={s.p}>Languages: {r.languages.join(', ')}</Text>}
        </View>

        <View style={s.card}>
          <Text style={s.h2}>Apply now</Text>
          <Text style={s.label}>Full name</Text>
          <TextInput style={s.input} value={name} onChangeText={setName} autoComplete="name" testID="ap-name" />
          <Text style={s.label}>Email</Text>
          <TextInput style={s.input} value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoComplete="email" testID="ap-email" />
          <Text style={s.label}>CV (PDF or DOCX, up to 5 MB)</Text>
          <TouchableOpacity style={s.file} onPress={pick} testID="ap-cv"><Text style={s.fileTxt}>{fileName || 'Choose file'}</Text></TouchableOpacity>
          {Platform.OS === 'web' && (
            // eslint-disable-next-line react/no-unknown-property
            React.createElement('input', { ref: inputRef, type: 'file', accept: '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document', style: { display: 'none' },
              onChange: (ev: any) => { const f = ev.target.files?.[0]; if (f && checkFile(f.name, f.size)) { setFile(f); setFileName(f.name); } else if (f) { setFile(null); setFileName(''); } } })
          )}
          <TouchableOpacity style={s.consent} onPress={() => setConsent(!consent)} testID="ap-consent">
            <View style={[s.box, consent && s.boxOn]}>{consent && <Text style={{ color: '#fff', fontWeight: '800' }}>✓</Text>}</View>
            <Text style={s.consentTxt}>I agree that Nishka Jewellery keeps my CV and details and uses them to consider me for this and other jobs.</Text>
          </TouchableOpacity>
          {!!err && <Text style={s.err} testID="ap-error">{err}</Text>}
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={submit} testID="ap-submit">
            <Text style={s.btnTxt}>{busy ? 'Sending…' : 'Send application'}</Text>
          </TouchableOpacity>
        </View>
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#FBF7F7' }, content: { paddingBottom: 60 },
  wrap: { width: '100%', maxWidth: 760, alignSelf: 'center', padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, backgroundColor: '#FBF7F7' },
  back: { color: ROSE, fontWeight: '700', marginBottom: 14, fontSize: 14 },
  h1: { fontSize: 24, fontWeight: '800', color: INK }, h2: { fontSize: 16, fontWeight: '700', color: INK, marginBottom: 6 },
  meta: { color: MUTED, marginTop: 4, marginBottom: 6 }, p: { color: INK, lineHeight: 21, marginTop: 4 },
  card: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: LINE, padding: 16, marginTop: 14 },
  label: { color: MUTED, fontSize: 13, marginTop: 12, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: LINE, borderRadius: 8, padding: 11, fontSize: 15, color: INK, backgroundColor: '#fff' },
  file: { borderWidth: 1, borderStyle: 'dashed', borderColor: ROSE, borderRadius: 8, padding: 14, alignItems: 'center', backgroundColor: '#FFF7F9' }, fileTxt: { color: ROSE, fontWeight: '600' },
  consent: { flexDirection: 'row', gap: 10, marginTop: 16, alignItems: 'flex-start' },
  box: { width: 22, height: 22, borderRadius: 5, borderWidth: 1.5, borderColor: ROSE, alignItems: 'center', justifyContent: 'center', marginTop: 1 }, boxOn: { backgroundColor: ROSE },
  consentTxt: { flex: 1, color: INK, fontSize: 13, lineHeight: 19 },
  err: { color: '#C62828', fontWeight: '600', marginTop: 12 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 14, alignItems: 'center', marginTop: 18 }, btnTxt: { color: '#fff', fontWeight: '800', fontSize: 16 },
  ok: { fontSize: 54, color: '#4CAF50' },
});
