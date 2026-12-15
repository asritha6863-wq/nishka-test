import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { api } from '../../services/api';

/** PUBLIC page: the link in the activation / new-password e-mail. The person chooses their own password (valid 24 hours, one use). */
const INK = '#36121B', ROSE = '#C04365', MUTED = '#6f5a60', LINE = '#ead7dc';
const msg = (e: any) => { const d = e?.response?.data?.detail; return typeof d === 'string' ? d : 'Something went wrong. Please try again.'; };
const RULES: [string, (p: string) => boolean][] = [['8 or more characters', p => p.length >= 8], ['an uppercase letter', p => /[A-Z]/.test(p)], ['a lowercase letter', p => /[a-z]/.test(p)],
  ['a number', p => /\d/.test(p)], ['a special character (! @ # $ %)', p => /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(p)]];

export default function Activate() {
  const router = useRouter();
  const { token } = useLocalSearchParams<{ token: string }>();
  const [info, setInfo] = useState<any>(null);
  const [gone, setGone] = useState('');
  const [pw, setPw] = useState('');
  const [pw2, setPw2] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState(false);
  useEffect(() => { api.get(`/public/activate/${token}`).then(r => setInfo(r.data)).catch(e => setGone(msg(e))); }, [token]);

  const submit = async () => {
    setErr('');
    if (pw !== pw2) return setErr('The two passwords are not the same.');
    setBusy(true);
    try { await api.post(`/public/activate/${token}`, { password: pw }); setDone(true); } catch (e) { setErr(msg(e)); } finally { setBusy(false); }
  };

  if (gone) return <View style={s.center}><Text style={s.brand}>NISHKA</Text><View style={s.card}><Text style={s.h1}>{gone}</Text></View></View>;
  if (!info) return <View style={s.center}><ActivityIndicator color={ROSE} /></View>;
  if (done) return (
    <View style={s.center}><Text style={s.brand}>NISHKA</Text>
      <View style={s.card}><Text style={s.ok}>✓</Text><Text style={s.h1}>Your password is set</Text><Text style={s.p}>You can sign in with your login ID <Text style={{ fontWeight: '800' }}>{info.employee_id}</Text> and the new password.</Text>
        <TouchableOpacity style={s.btn} onPress={() => router.replace('/login' as any)} testID="act-signin"><Text style={s.btnTxt}>Go to sign in</Text></TouchableOpacity></View></View>);

  return (
    <View style={s.center}>
      <Text style={s.brand}>NISHKA</Text><Text style={s.tag}>MOMENTOUS JEWELLERY</Text>
      <View style={s.card}>
        <Text style={s.h1}>{info.purpose === 'activate' ? `Welcome, ${String(info.name || '').split(' ')[0]}` : 'Choose a new password'}</Text>
        <Text style={s.p}>Your login ID is <Text style={{ fontWeight: '800' }}>{info.employee_id}</Text>. {info.purpose === 'activate' ? 'Choose your password to activate your account.' : 'Choose a new password for your account.'}</Text>
        <Text style={s.label}>New password</Text>
        <TextInput style={s.in} value={pw} onChangeText={setPw} secureTextEntry={!show} autoCapitalize="none" testID="act-pw" />
        <Text style={s.label}>Type it again</Text>
        <TextInput style={s.in} value={pw2} onChangeText={setPw2} secureTextEntry={!show} autoCapitalize="none" testID="act-pw2" />
        <TouchableOpacity onPress={() => setShow(!show)}><Text style={s.link}>{show ? 'Hide' : 'Show'} the password</Text></TouchableOpacity>
        <View style={{ marginTop: 10 }}>{RULES.map(([l, ok]) => <Text key={l} style={[s.rule, ok(pw) && { color: '#2E7D32' }]}>{ok(pw) ? '✓' : '○'} {l}</Text>)}</View>
        {!!err && <Text style={s.err} testID="act-error">{err}</Text>}
        <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={submit} testID="act-submit"><Text style={s.btnTxt}>{busy ? 'Saving…' : 'Set my password'}</Text></TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 20, backgroundColor: '#FBF7F7' }, brand: { fontSize: 30, fontWeight: '800', letterSpacing: 6, color: INK }, tag: { fontSize: 11, letterSpacing: 3, color: ROSE, marginBottom: 20 },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: LINE, padding: 20, width: '100%', maxWidth: 440, marginTop: 14 }, h1: { fontSize: 21, fontWeight: '800', color: INK }, p: { color: INK, lineHeight: 21, marginTop: 8 },
  label: { color: MUTED, fontSize: 12, marginTop: 14, marginBottom: 4 }, in: { borderWidth: 1, borderColor: LINE, borderRadius: 8, padding: 11, fontSize: 15, color: INK }, link: { color: ROSE, fontWeight: '700', marginTop: 10, fontSize: 13 },
  rule: { color: MUTED, fontSize: 13, marginTop: 3 }, err: { color: '#C62828', fontWeight: '700', marginTop: 12 }, ok: { fontSize: 44, color: '#4CAF50', textAlign: 'center' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 14, alignItems: 'center', marginTop: 18 }, btnTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
});
