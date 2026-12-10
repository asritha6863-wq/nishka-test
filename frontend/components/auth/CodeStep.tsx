// pt.529 — the 6-digit sign-in code after the password (admin-portal people / admins) or on a Face ID phone once a week.
// pt.636 — the code comes by e-mail (WhatsApp only without an e-mail on file); tick 'No code on this device' to skip it here for a day.
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { getDeviceInfo, saveCodeTrust } from '../../services/device';

type Props = { info: any; onVerified: (data: any) => void; onBack: () => void };

export function CodeStep({ info, onVerified, onBack }: Props) {
  const [ch, setCh] = useState<any>(info);
  const [code, setCode] = useState<string>(info?.dev_otp || '');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [wait, setWait] = useState(45);
  const timer = useRef<any>(null);
  const inFlight = useRef(false);  // auto-submit at 6 digits + a tap on Verify must not race
  const done = useRef(false);
  const [trust, setTrust] = useState(false);
  const canTrust = ch?.purpose !== 'device';
  const days = Number(ch?.app_trust_days || info?.app_trust_days || 1);

  useEffect(() => {
    timer.current = setInterval(() => setWait((s) => (s > 0 ? s - 1 : 0)), 1000);
    return () => clearInterval(timer.current);
  }, [ch?.challenge_id]);

  const to: string[] = ch?.sent_to?.length ? ch.sent_to : [ch?.masked_phone || 'your mobile'];

  const verify = async (value = code) => {
    if (value.length !== 6) { setErr('Enter the 6-digit code'); return; }
    if (inFlight.current || done.current) return;
    inFlight.current = true;
    setBusy(true); setErr('');
    try {
      const device = canTrust && trust ? await getDeviceInfo() : {};
      const res = await api.post('/signin-code/verify', { challenge_id: ch.challenge_id, code: value, trust_device: canTrust && trust, ...device });
      if (res.data?.code_trust && res.data?.user?.employee_id) await saveCodeTrust(res.data.user.employee_id, res.data.code_trust);
      done.current = true;
      onVerified(res.data);
    } catch (e: any) {
      const d = e?.response?.data?.detail;
      setErr(typeof d === 'string' ? d : 'Could not check the code. Please try again.');
      setCode('');
      if (/sign in again/i.test(String(d || ''))) setTimeout(() => { if (!done.current) onBack(); }, 1500);
    } finally { inFlight.current = false; setBusy(false); }
  };

  const resend = async () => {
    setErr('');
    try {
      const res = await api.post('/signin-code/resend', { challenge_id: ch.challenge_id });
      setCh({ ...res.data, app_trust_days: days }); setWait(45);
      if (res.data?.dev_otp) setCode(res.data.dev_otp);
    } catch (e: any) {
      const d = e?.response?.data?.detail;
      setErr(typeof d === 'string' ? d : 'Could not send a new code');
    }
  };

  return (
    <View style={s.card} testID="code-step">
      <View style={s.badge}><Ionicons name="shield-checkmark" size={26} color="#C04365" /></View>
      <Text style={s.title}>Hi {ch?.name || 'there'} — one more step</Text>
      <Text style={s.body} testID="code-step-sent">
        {ch?.purpose === 'device' ? 'Your weekly security check: we' : 'We'} sent a 6-digit code to {to.join(' and ')}. It is valid for 5 minutes.
      </Text>
      {!!ch?.dev_otp && <Text style={s.dev} testID="code-step-dev">Preview mode — not really sent. Code: {ch.dev_otp}</Text>}
      <TextInput
        style={s.input}
        value={code}
        onChangeText={(t) => { const v = t.replace(/\D/g, '').slice(0, 6); setCode(v); if (v.length === 6 && !canTrust) verify(v); }}
        keyboardType="number-pad"
        maxLength={6}
        placeholder="••••••"
        placeholderTextColor="#C9B8BD"
        autoFocus
        textContentType="oneTimeCode"
        testID="code-step-input"
      />
      {canTrust && (
        <TouchableOpacity style={s.trust} onPress={() => setTrust(!trust)} activeOpacity={0.7} testID="code-step-trust" accessibilityRole="checkbox" accessibilityState={{ checked: trust }}>
          <View testID={trust ? 'code-step-trust-on' : 'code-step-trust-off'}><Ionicons name={trust ? 'checkbox' : 'square-outline'} size={20} color={trust ? '#C04365' : '#9C8A90'} /></View>
          <Text style={s.trustTxt} testID="code-step-trust-label">Don’t ask for a code on this device for {days} day{days === 1 ? '' : 's'}</Text>
        </TouchableOpacity>
      )}
      {!!err && <Text style={s.err} testID="code-step-error">{err}</Text>}
      <TouchableOpacity style={[s.btn, busy && { opacity: 0.7 }]} onPress={() => verify()} disabled={busy} testID="code-step-verify">
        {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.btnText}>Verify & Enter</Text>}
      </TouchableOpacity>
      <View style={s.row}>
        <TouchableOpacity onPress={onBack} testID="code-step-back"><Text style={s.link}>← Back</Text></TouchableOpacity>
        <TouchableOpacity onPress={resend} disabled={wait > 0} testID="code-step-resend">
          <Text style={[s.link, wait > 0 && { color: '#B9A3AA' }]}>{wait > 0 ? `New code in ${wait}s` : 'Send a new code'}</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 18, padding: 20, gap: 10, borderWidth: 1, borderColor: '#F3E3E8' },
  badge: { alignSelf: 'center', width: 52, height: 52, borderRadius: 26, backgroundColor: '#FBEFF2', alignItems: 'center', justifyContent: 'center' },
  title: { fontSize: 17, fontWeight: '800', color: '#3B2A30', textAlign: 'center' },
  body: { fontSize: 13, color: '#6B5A60', textAlign: 'center', lineHeight: 19 },
  dev: { fontSize: 12, color: '#92400E', textAlign: 'center' },
  input: { borderWidth: 1.5, borderColor: '#E8D5DB', borderRadius: 12, paddingVertical: 12, fontSize: 24, fontWeight: '800', letterSpacing: 10, textAlign: 'center', color: '#3B2A30' },
  err: { color: '#B91C1C', fontSize: 12.5, textAlign: 'center' },
  trust: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  trustTxt: { flex: 1, fontSize: 13, color: '#4B3A40', fontWeight: '600' },
  btn: { backgroundColor: '#C04365', borderRadius: 999, paddingVertical: 14, alignItems: 'center' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 15 },
  row: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 },
  link: { color: '#C04365', fontWeight: '700', fontSize: 13 },
});
