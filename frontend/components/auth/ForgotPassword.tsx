/** pt.318 — Forgot password: Employee ID → code by e-mail (WhatsApp only without an e-mail, pt.636) → new password (policy-checked). Returns the fresh session payload. */
import React, { useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { authAPI } from '../../services/api';
import { PasswordStrengthIndicator, passwordMeetsPolicy } from './PasswordStrengthIndicator';

type Step = 'id' | 'code' | 'password';
const errText = (e: any, fallback: string) => {
  const d = e?.response?.data?.detail;
  if (!d) return fallback;
  if (typeof d === 'string') return d;
  if (Array.isArray(d?.errors) && d.errors.length) return d.errors.join(' · ');
  return d?.message || fallback;
};

export function ForgotPassword({ initialId, onSignedIn, onCancel }: { initialId?: string; onSignedIn: (payload: any, employeeId: string) => Promise<void>; onCancel: () => void }) {
  const [step, setStep] = useState<Step>('id');
  const [id, setId] = useState(initialId || '');
  const [code, setCode] = useState('');
  const [info, setInfo] = useState<any>(null);
  const [ticket, setTicket] = useState('');
  const [pw, setPw] = useState('');
  const [pw2, setPw2] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [resendIn, setResendIn] = useState(0);
  const timer = useRef<any>(null);
  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const startTimer = (s: number) => {
    setResendIn(s);
    if (timer.current) clearInterval(timer.current);
    timer.current = setInterval(() => setResendIn((v) => { if (v <= 1) { clearInterval(timer.current); return 0; } return v - 1; }), 1000);
  };

  const sendCode = async () => {
    setErr('');
    const eid = id.trim();
    if (!eid) { setErr('Enter your Employee ID'); return; }
    if (eid.toLowerCase() !== 'superadmin' && !/^\d{3,4}$/.test(eid)) { setErr('Employee ID must be 3 to 4 digits (numbers only)'); return; }
    setBusy(true);
    try {
      const r = await authAPI.passwordResetRequest(eid);
      setInfo(r.data); setStep('code'); startTimer(45);
      if (r.data?.dev_otp) setCode(r.data.dev_otp);
    } catch (e: any) { setErr(errText(e, 'Could not send the code. Please try again.')); } finally { setBusy(false); }
  };
  const verify = async () => {
    setErr('');
    if (!/^\d{6}$/.test(code.trim())) { setErr('Enter the 6-digit code'); return; }
    setBusy(true);
    try { const r = await authAPI.passwordResetVerify(id.trim(), code.trim()); setTicket(r.data.reset_ticket); setStep('password'); }
    catch (e: any) { setErr(errText(e, 'Verification failed. Please try again.')); } finally { setBusy(false); }
  };
  const complete = async () => {
    setErr('');
    if (!passwordMeetsPolicy(pw)) { setErr('The new password does not meet the requirements below'); return; }
    if (pw !== pw2) { setErr('The two passwords do not match'); return; }
    setBusy(true);
    try { const r = await authAPI.passwordResetComplete(id.trim(), ticket, pw, pw2); await onSignedIn(r.data, id.trim()); }
    catch (e: any) { setErr(errText(e, 'Could not set the new password. Please try again.')); setBusy(false); }
  };

  return (
    <View style={styles.wrap} testID="forgot-password">
      <View style={styles.head}>
        <Ionicons name="key-outline" size={20} color={Colors.primary} />
        <Text style={styles.title}>Forgot password</Text>
      </View>
      <Text style={styles.sub} testID="forgot-step">{step === 'id' ? 'Step 1 of 3 · We will e-mail a 6-digit code to the address on your profile (WhatsApp if you have no e-mail on file).' : step === 'code' ? `Step 2 of 3 · Code sent to ${info?.masked_phone || 'your WhatsApp'}${info?.name ? ` · ${info.name}` : ''}` : 'Step 3 of 3 · Choose a new password.'}</Text>
      {!!err && <View style={styles.errBox} testID="forgot-error"><Text style={styles.errTxt}>{err}</Text></View>}

      {step === 'id' && (
        <>
          <View style={styles.inputRow}>
            <Ionicons name="person-outline" size={22} color={Colors.textPrimary} />
            <TextInput style={styles.input} placeholder="Your Employee ID" placeholderTextColor={Colors.textDisabled} value={id} autoCapitalize="none" editable={!busy}
              onChangeText={(t) => { const c = t.replace(/[^0-9]/g, ''); setId(t.toLowerCase().startsWith('s') || id.toLowerCase().startsWith('s') ? t : c.slice(0, 4)); setErr(''); }}
              onSubmitEditing={sendCode} testID="forgot-id-input" />
          </View>
          <TouchableOpacity style={[styles.cta, busy && styles.ctaOff]} onPress={sendCode} disabled={busy} testID="forgot-send-btn">
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.ctaTxt}>Send code</Text>}
          </TouchableOpacity>
        </>
      )}
      {step === 'code' && (
        <>
          <View style={styles.inputRow}>
            <Ionicons name="chatbubble-ellipses-outline" size={22} color={Colors.textPrimary} />
            <TextInput style={[styles.input, { letterSpacing: 4, fontSize: 18 }]} placeholder="6-digit code" placeholderTextColor={Colors.textDisabled} value={code} keyboardType="number-pad" maxLength={6} editable={!busy}
              onChangeText={(t) => { setCode(t.replace(/[^0-9]/g, '').slice(0, 6)); setErr(''); }} onSubmitEditing={verify} testID="forgot-code-input" />
          </View>
          {!!info?.dev_otp && <Text style={styles.dev}>Preview code (test only): {info.dev_otp}</Text>}
          <TouchableOpacity style={[styles.cta, busy && styles.ctaOff]} onPress={verify} disabled={busy} testID="forgot-verify-btn">
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.ctaTxt}>Verify code</Text>}
          </TouchableOpacity>
          <View style={styles.linksRow}>
            <TouchableOpacity onPress={() => { setStep('id'); setCode(''); setErr(''); }} testID="forgot-change-id"><Text style={styles.link}>Change ID</Text></TouchableOpacity>
            <TouchableOpacity onPress={sendCode} disabled={resendIn > 0 || busy} testID="forgot-resend"><Text style={[styles.link, resendIn > 0 && { opacity: 0.5 }]}>{resendIn > 0 ? `Resend in ${resendIn}s` : 'Resend code'}</Text></TouchableOpacity>
          </View>
        </>
      )}
      {step === 'password' && (
        <>
          <View style={styles.inputRow}>
            <Ionicons name="lock-closed-outline" size={22} color={Colors.textPrimary} />
            <TextInput style={styles.input} placeholder="New password" placeholderTextColor={Colors.textDisabled} value={pw} onChangeText={(t) => { setPw(t); setErr(''); }} secureTextEntry={!show} editable={!busy} autoCapitalize="none" testID="forgot-new-password" />
            <TouchableOpacity onPress={() => setShow(!show)} style={{ padding: 4 }} testID="forgot-toggle-show"><Ionicons name={show ? 'eye-off-outline' : 'eye-outline'} size={20} color={Colors.textPrimary} /></TouchableOpacity>
          </View>
          {pw.length > 0 && <PasswordStrengthIndicator password={pw} />}
          <View style={[styles.inputRow, { marginTop: 10 }]}>
            <Ionicons name="lock-closed-outline" size={22} color={Colors.textPrimary} />
            <TextInput style={styles.input} placeholder="Confirm new password" placeholderTextColor={Colors.textDisabled} value={pw2} onChangeText={(t) => { setPw2(t); setErr(''); }} secureTextEntry={!show} editable={!busy} autoCapitalize="none" onSubmitEditing={complete} testID="forgot-confirm-password" />
          </View>
          {pw2.length > 0 && pw !== pw2 && <Text style={styles.mismatch} testID="forgot-mismatch">Passwords do not match</Text>}
          <Text style={styles.note}>Not your date of birth, not numbers only. Every other device will be signed out.</Text>
          <TouchableOpacity style={[styles.cta, (busy || !passwordMeetsPolicy(pw) || pw !== pw2) && styles.ctaOff]} onPress={complete} disabled={busy || !passwordMeetsPolicy(pw) || pw !== pw2} testID="forgot-complete-btn">
            {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.ctaTxt}>Set new password & sign in</Text>}
          </TouchableOpacity>
        </>
      )}
      <TouchableOpacity onPress={onCancel} style={{ alignSelf: 'center', paddingVertical: 8 }} testID="forgot-cancel"><Text style={styles.link}>Back to sign in</Text></TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 18, fontWeight: '700', color: Colors.primary },
  sub: { fontSize: 12.5, color: Colors.textSecondary, lineHeight: 18 },
  errBox: { backgroundColor: '#FEF2F2', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: '#FECACA' },
  errTxt: { color: '#B91C1C', fontSize: 13, fontWeight: '600' },
  inputRow: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: Colors.border, paddingHorizontal: 14, paddingVertical: 4 },
  input: { flex: 1, fontSize: 16, color: Colors.textPrimary, paddingVertical: 12 },
  cta: { backgroundColor: Colors.primary, borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 4 },
  ctaOff: { opacity: 0.6 },
  ctaTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
  linksRow: { flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: 4 },
  link: { color: Colors.primary, fontWeight: '700', fontSize: 13 },
  dev: { fontSize: 12, color: '#B45309', fontStyle: 'italic' },
  mismatch: { color: '#dc2626', fontSize: 12, marginTop: 4 },
  note: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic' },
});
