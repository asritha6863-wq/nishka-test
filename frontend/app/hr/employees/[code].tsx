import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useFocusEffect, useRouter } from 'expo-router';
import * as Clipboard from 'expo-clipboard';
import { BackButton } from '../../../components/BackButton';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { peopleApi, exitsApi, errText } from '../../../services/hrApi';
import { confirmDialog } from '../../../utils/dialog';
import { tr } from '../../../i18n';

const EDIT: [string, string][] = [['full_name', 'Full name'], ['email', 'Email'], ['designation', 'Designation'], ['phone', 'Phone'], ['nationality', 'Nationality'], ['passport_number', 'Passport number'],
  ['passport_expiry', 'Passport expiry'], ['joining_date', 'Joining date']];
const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
const iso0 = () => new Date().toISOString().slice(0, 10);

export default function EmployeePage() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const router = useRouter();
  const [e, setE] = useState<any>(null);
  const [meta, setMeta] = useState<any>(null);
  const [f, setF] = useState<any>({});
  const [loginId, setLoginId] = useState('');
  const [link, setLink] = useState('');
  const [leave, setLeave] = useState<any>(null);
  const [err, setErr] = useState('');
  const [ok, setOk] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setErr('');
      const [x, m] = await Promise.all([peopleApi.get(String(code)), peopleApi.meta()]);
      setE(x); setMeta(m); setF({ ...x }); setLoginId(i => i || m.next_login_id);
    } catch (er) { setErr(errText(er)); }
  }, [code]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>, msg?: string) => { setBusy(true); setErr(''); setOk(''); try { const r = await fn(); if (msg) setOk(msg); await load(); return r; } catch (er) { setErr(errText(er)); } finally { setBusy(false); } };

  if (!e) return <HrShell><View style={{ padding: 20 }}><BackButton />{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={ROSE} style={{ marginTop: 40 }} />}</View></HrShell>;
  const left = e.status === 'left';
  const lg = e.login;

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.head}><BackButton /><View style={{ flex: 1 }}><Text style={s.cap}>{e.employee_code} · {e.kind.toUpperCase()}</Text><Text style={s.h1}>{e.full_name}</Text><Text style={s.note}>{e.designation || '-'} · {e.department}</Text></View>
          <Text style={[s.pill, left && { color: '#C62828', backgroundColor: '#FDECEA' }]}>{left ? 'Left' : 'Active'}</Text></View>
        {!!err && <Text style={s.err} testID="emp-error">{err}</Text>}
        {!!ok && <Text style={s.ok} testID="emp-ok">{ok}</Text>}

        <Card>
          <Text style={s.cap}>{tr("DETAILS")}</Text>
          {EDIT.map(([k, l]) => (<View key={k}><Text style={tr(s.label)}>{tr(l)}</Text>
            <TextInput style={[s.in, left && { opacity: 0.6 }]} editable={!left} value={String(f[k] ?? '')} onChangeText={v => setF({ ...f, [k]: v })} testID={`ed-${k}`} /></View>))}
          <Text style={tr(s.label)}>{tr("Visa status")}</Text>
          <View style={s.row}>{meta.visa_statuses.map((v: string) => <TouchableOpacity key={v} disabled={left} style={[s.chip, f.visa_status === v && s.chipOn]} onPress={() => setF({ ...f, visa_status: v })}><Text style={[s.chipTxt, f.visa_status === v && { color: '#fff' }]}>{v}</Text></TouchableOpacity>)}</View>
          <Text style={tr(s.label)}>{tr("Notes")}</Text>
          <TextInput style={[s.in, { minHeight: 64, textAlignVertical: 'top' }]} multiline editable={!left} value={String(f.notes ?? '')} onChangeText={v => setF({ ...f, notes: v })} />
          {!left && <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="emp-update" onPress={() => run(() => peopleApi.update(e.employee_code, Object.fromEntries([...EDIT.map(([k]) => k), 'visa_status', 'notes'].filter(k => f[k] !== undefined && f[k] !== null && f[k] !== '').map(k => [k, f[k]]))), 'Saved.')}><Text style={s.btnTxt}>{tr("Save changes")}</Text></TouchableOpacity>}
        </Card>

        <Card style={{ marginTop: 14 }}>
          <Text style={s.cap}>{tr("ERP LOGIN")}</Text>
          {!lg && !left && (<>
            <Text style={s.note}>{tr("No login yet. The person gets an email with a link to set their own password (valid for 24 hours).")}</Text>
            <Text style={tr(s.label)}>{tr("Login ID (3 or 4 digits)")}</Text>
            <TextInput style={s.in} value={loginId} onChangeText={t => setLoginId(t.replace(/\D/g, '').slice(0, 4))} keyboardType="number-pad" testID="login-id" />
            <View style={s.row}>
              <TouchableOpacity style={[s.btn, { flex: 1 }, busy && s.dim]} disabled={busy} testID="login-create" onPress={() => run(async () => { const r = await peopleApi.createLogin(e.employee_code, loginId); setLink(r.link); }, 'Login created and the activation email was sent.')}><Text style={s.btnTxt}>{tr("Create login")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.ghost, { flex: 1 }, busy && s.dim]} disabled={busy} testID="login-link" onPress={() => run(() => peopleApi.linkLogin(e.employee_code, loginId), 'Existing login linked.')}><Text style={s.ghostTxt}>{tr("Link existing login")}</Text></TouchableOpacity>
            </View></>)}
          {lg && (<>
            <Text style={s.v}>Login ID <Text style={{ fontWeight: '800' }}>{lg.employee_id}</Text> · {lg.waiting_for_activation ? 'waiting for the person to activate' : lg.active ? 'active' : 'switched off'}</Text>
            {lg.link_pending && <Text style={s.note}>{tr("A link is waiting (")}{lg.link_purpose === 'activate' ? 'activation' : 'new password'}), valid until {fmt(lg.link_expires_at)}.</Text>}
            {lg.locked_role ? <Text style={s.note}>{tr("This is an Admin, Chairman or MD account. Its password cannot be reset or re-sent here.")}</Text> : !left && (
              <View style={s.row}>
                {lg.waiting_for_activation
                  ? <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="login-resend" onPress={() => run(async () => { const r = await peopleApi.resend(e.employee_code); setLink(r.link); }, 'A new activation email was sent.')}><Text style={s.btnTxt}>{tr("Resend the activation link")}</Text></TouchableOpacity>
                  : <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="login-reset" onPress={() => run(async () => { const r = await peopleApi.resetPassword(e.employee_code); setLink(r.link); }, 'A set-password email was sent.')}><Text style={s.btnTxt}>{tr("Send a new password link")}</Text></TouchableOpacity>}
              </View>)}
          </>)}
          {!!link && <TouchableOpacity onPress={() => Clipboard.setStringAsync(link)}><Text style={s.link} testID="login-link-copy">{tr("Copy the link (use it if the email does not arrive) ›")}</Text></TouchableOpacity>}
        </Card>

        {(e.assignments || []).length > 0 && <Card style={{ marginTop: 14 }}><Text style={s.cap}>POST</Text>
          {e.assignments.map((a: any) => <Text key={a.assignment_id} style={s.v}>{a.post_title} · {a.status === 'pending' ? 'waiting for approval' : 'in the post'}</Text>)}</Card>}

        {!left && e.status === 'active' && (
          <Card style={{ marginTop: 14 }}>
            <Text style={s.cap}>{tr("EXIT AND INTERNSHIP")}</Text>
            <TouchableOpacity onPress={() => router.push('/hr/exits' as any)} testID="emp-exits"><Text style={s.link}>{tr("Open exits (resignation, clearance)…")}</Text></TouchableOpacity>
            {e.kind === 'intern' && <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="emp-convert" onPress={async () => { if (await confirmDialog('Make this intern a permanent employee?', 'A new NJ- code is created. The intern record is kept.')) run(async () => { const n = await exitsApi.convert(e.employee_code, iso0()); router.replace('/hr/employees/' + n.employee_code as any); }, 'Converted to employee'); }}><Text style={s.btnTxt}>{tr("Convert to employee")}</Text></TouchableOpacity>}
          </Card>)}

        {!left && (
          <Card style={{ marginTop: 14 }}>
            <Text style={s.cap}>{tr("LEAVING THE COMPANY")}</Text>
            {!leave ? <TouchableOpacity onPress={() => setLeave({ left_date: iso0(), reason: '', deactivate_login: true })} testID="leave-open"><Text style={s.linkRed}>{tr("Mark as left…")}</Text></TouchableOpacity> : (<>
              <Text style={tr(s.label)}>{tr("Last working day (YYYY-MM-DD)")}</Text><TextInput style={s.in} value={leave.left_date} onChangeText={t => setLeave({ ...leave, left_date: t })} testID="leave-date" />
              <Text style={tr(s.label)}>{tr("Reason")}</Text><TextInput style={s.in} value={leave.reason} onChangeText={t => setLeave({ ...leave, reason: t })} testID="leave-reason" />
              {!!e.user_id && <TouchableOpacity style={s.check} onPress={() => setLeave({ ...leave, deactivate_login: !leave.deactivate_login })}><View style={[s.box, leave.deactivate_login && s.boxOn]}>{leave.deactivate_login && <Text style={{ color: '#fff' }}>✓</Text>}</View><Text style={s.v}>{tr("Switch off the ERP login")}</Text></TouchableOpacity>}
              <TouchableOpacity style={[s.btn, { backgroundColor: '#C62828' }, busy && s.dim]} disabled={busy} testID="leave-confirm"
                onPress={async () => { if (await confirmDialog('Mark as left?', 'The record is kept. Their posts end and the login is switched off if you chose that.', 'Mark as left')) { await run(() => peopleApi.leave(e.employee_code, leave), 'Marked as left.'); setLeave(null); } }}><Text style={s.btnTxt}>{tr("Mark as left")}</Text></TouchableOpacity></>)}
          </Card>)}
        {left && <Card style={{ marginTop: 14 }}><Text style={s.cap}>LEFT</Text><Text style={s.v}>{e.left_date} · {e.left_reason}</Text></Card>}

        <Text style={[s.cap, { marginTop: 22, marginBottom: 6 }]}>{tr("HISTORY")}</Text>
        <Card>{(e.history || []).slice().reverse().map((h: any, i: number) => (
          <View key={i} style={s.hist}><Text style={s.v}>{String(h.action).replace(/_/g, ' ')} · {h.by_name}</Text><Text style={s.note}>{fmt(h.at)}{h.note ? ` · ${h.note}` : ''}</Text></View>))}</Card>
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 780, width: '100%', alignSelf: 'center' }, head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 },
  h1: { fontSize: 22, fontWeight: '800', color: INK }, cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8 }, note: { fontSize: 12, color: MUTED, marginTop: 4, lineHeight: 17 }, v: { color: INK, fontSize: 14, marginTop: 6 },
  label: { fontSize: 12, color: MUTED, marginTop: 12, marginBottom: 4 }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, fontSize: 15, color: INK, backgroundColor: '#fff' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 }, chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 13, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: '#e6dcdf' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, textTransform: 'capitalize', fontSize: 13 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, paddingHorizontal: 14, alignItems: 'center', marginTop: 14 }, btnTxt: { color: '#fff', fontWeight: '800' }, dim: { opacity: 0.6 },
  ghost: { borderWidth: 1, borderColor: ROSE, borderRadius: 10, paddingVertical: 12, paddingHorizontal: 14, alignItems: 'center', marginTop: 14 }, ghostTxt: { color: ROSE, fontWeight: '800' },
  link: { paddingVertical: 8, color: ROSE, fontWeight: '700', marginTop: 12 }, linkRed: { color: '#C62828', fontWeight: '700', marginTop: 8 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginBottom: 10 },
  pill: { fontSize: 11.5, fontWeight: '800', color: '#2E7D32', backgroundColor: '#E8F5E9', paddingHorizontal: 9, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  check: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 12 }, box: { width: 20, height: 20, borderRadius: 4, borderWidth: 1.5, borderColor: ROSE, alignItems: 'center', justifyContent: 'center' }, boxOn: { backgroundColor: ROSE },
  hist: { paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#f4ecee' },
});
