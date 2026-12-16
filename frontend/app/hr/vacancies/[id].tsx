import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useRouter, useFocusEffect } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { hrApi, STATUS_COLOR, STATUS_LABEL, errText } from '../../../services/hrApi';
import { confirmDialog, showAlert } from '../../../utils/dialog';
import { tr } from '../../../i18n';

const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
const ACTION_LABEL: Record<string, string> = { created: 'Created', submitted: 'Submitted', edited: 'Edited', verified: 'Verified', returned: 'Returned', rejected: 'Rejected', approved: 'Approved', cancelled: 'Cancelled' };

export default function VacancyDetail() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [v, setV] = useState<any>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [ic, setIc] = useState({ salary_min: '', salary_max: '', location: '', chairman_interview: null as null | boolean });

  const load = useCallback(async () => {
    try { setErr(''); setV(await hrApi.vacancy(String(id))); } catch (e) { setErr(errText(e)); }
  }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const run = async (fn: () => Promise<any>, done?: string) => {
    setBusy(true); setErr('');
    try { await fn(); setNote(''); if (done) showAlert('Done', done); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };

  if (!v) return <HrShell><View style={s.header}><BackButton /></View>{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={Colors.primary} style={{ marginTop: 60 }} />}</HrShell>;

  const r = v.requirements || {};
  const can = v.can || {};
  const needNote = (label: string, fn: (n: string) => Promise<any>) => () => {
    if (note.trim().length < 3) { setErr('Write a note saying why.'); return; }
    run(() => fn(note.trim()), label);
  };

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}>
          <BackButton />
          <View style={{ flex: 1 }}><Text style={s.code}>{v.job_code}</Text><Text style={s.title}>{v.title}</Text></View>
          <View style={[s.badge, { backgroundColor: (STATUS_COLOR[v.status] || '#999') + '22' }]}><Text style={[s.badgeTxt, { color: STATUS_COLOR[v.status] }]}>{STATUS_LABEL[v.status] || v.status}</Text></View>
        </View>
        {!!err && <Text style={s.err}>{err}</Text>}

        <View style={s.card}>
          <Row k="Department" v={v.department} /><Row k="Raised by" v={v.requested_by_name} />
          <Row k="People needed" v={String(v.headcount)} />
          <Row k="Reason" v={v.reason === 'replacement' ? `Replacement of ${v.replacing_name}` : 'New post'} />
          <Row k="Needed by" v={v.needed_by || '-'} />
          {v.location ? <Row k="Location" v={v.location} /> : null}
          {v.salary_min != null ? <Row k="Salary range (AED)" v={`${v.salary_min.toLocaleString()} – ${v.salary_max.toLocaleString()}`} /> : null}
          {v.chairman_interview != null ? <Row k="Chairman interview" v={v.chairman_interview ? 'Yes' : 'No'} /> : null}
        </View>

        <Text style={s.section}>{tr("Job description")}</Text>
        <View style={s.card}><Text style={s.body}>{v.job_description || '—'}</Text></View>
        <Text style={s.section}>{tr("Requirements")}</Text>
        <View style={s.card}>
          <Row k="Education" v={r.education || '-'} /><Row k="Experience" v={r.experience || '-'} />
          <Row k="Minimum years" v={String(r.min_years ?? 0)} />
          <Row k="Technical skills" v={(r.technical_skills || []).join(', ') || '-'} />
          <Row k="Soft skills" v={(r.soft_skills || []).join(', ') || '-'} />
          <Row k="Languages" v={(r.languages || []).join(', ') || '-'} />
        </View>

        {v.job_id && <TouchableOpacity style={[s.btn, { marginTop: 12 }]} onPress={() => router.push('/hr/jobs' as any)}><Text style={s.btnTxt}>{tr("View the open job")}</Text></TouchableOpacity>}

        {(can.edit || can.submit) && (
          <View style={s.panel}>
            <Text style={s.panelTitle}>{tr("Your request")}</Text>
            {v.status === 'returned' && !!(v.ic_note || v.chairman_note) && <Text style={s.returned}>{tr("Returned:")} {v.chairman_note || v.ic_note}</Text>}
            <View style={s.actions}>
              <TouchableOpacity style={[s.btn, s.ghost]} onPress={() => router.push({ pathname: '/hr/vacancies/new', params: { id: v.vacancy_id } } as any)}><Text style={s.ghostTxt}>{tr("Edit")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} onPress={() => run(() => hrApi.submitVacancy(v.vacancy_id), 'Submitted to the Internal Controller.')}><Text style={s.btnTxt}>{tr("Submit")}</Text></TouchableOpacity>
            </View>
          </View>
        )}

        {can.ic_decide && (
          <View style={s.panel}>
            <Text style={s.panelTitle}>{tr("Internal Controller")}</Text>
            <Text style={tr(s.hint)}>{tr("The job description is read-only. Set the salary range, location and whether the Chairman must interview.")}</Text>
            <View style={s.two}>
              <TextInput style={[s.input, { flex: 1 }]} placeholder={tr("Min salary")} keyboardType="number-pad" value={ic.salary_min} onChangeText={t => setIc({ ...ic, salary_min: t.replace(/[^0-9.]/g, '') })} testID="ic-min" />
              <TextInput style={[s.input, { flex: 1 }]} placeholder={tr("Max salary")} keyboardType="number-pad" value={ic.salary_max} onChangeText={t => setIc({ ...ic, salary_max: t.replace(/[^0-9.]/g, '') })} testID="ic-max" />
            </View>
            <TextInput style={s.input} placeholder={tr("Location")} value={ic.location} onChangeText={t => setIc({ ...ic, location: t })} testID="ic-loc" />
            <Text style={tr(s.hint)}>{tr("Chairman interview needed?")}</Text>
            <View style={s.two}>
              {[true, false].map(b => (
                <TouchableOpacity key={String(b)} style={[s.chip, ic.chairman_interview === b && s.chipOn]} onPress={() => setIc({ ...ic, chairman_interview: b })}>
                  <Text style={[s.chipTxt, ic.chairman_interview === b && { color: '#fff' }]}>{b ? 'Yes' : 'No'}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <TextInput style={[s.input, { minHeight: 60 }]} multiline placeholder={tr("Note (required to return or reject)")} value={note} onChangeText={setNote} testID="ic-note" />
            <View style={s.actions}>
              <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="ic-verify" onPress={() => {
                if (ic.chairman_interview === null) { setErr('Choose Yes or No for the Chairman interview.'); return; }
                run(() => hrApi.icVerify(v.vacancy_id, { salary_min: parseFloat(ic.salary_min || '0'), salary_max: parseFloat(ic.salary_max || '0'), location: ic.location,
                  chairman_interview: ic.chairman_interview, note: note.trim() || null }), 'Verified.');
              }}><Text style={s.btnTxt}>{tr("Verify")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, s.warn]} disabled={busy} onPress={needNote('Returned to the requester.', n => hrApi.icReturn(v.vacancy_id, n))}><Text style={s.btnTxt}>{tr("Return")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, s.danger]} disabled={busy} onPress={needNote('Rejected.', n => hrApi.icReject(v.vacancy_id, n))}><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity>
            </View>
          </View>
        )}

        {can.chairman_decide && (
          <View style={s.panel}>
            <Text style={s.panelTitle}>{tr("Chairman")}</Text>
            <TextInput style={[s.input, { minHeight: 60 }]} multiline placeholder={tr("Note (required to return or reject)")} value={note} onChangeText={setNote} />
            <View style={s.actions}>
              <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="ch-approve" onPress={() => run(() => hrApi.chairmanApprove(v.vacancy_id, note.trim() || undefined), 'Approved. The job is open.')}><Text style={s.btnTxt}>{tr("Approve")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, s.warn]} disabled={busy} onPress={needNote('Returned to the requester.', n => hrApi.chairmanReturn(v.vacancy_id, n))}><Text style={s.btnTxt}>{tr("Return")}</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, s.danger]} disabled={busy} onPress={needNote('Rejected.', n => hrApi.chairmanReject(v.vacancy_id, n))}><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity>
            </View>
          </View>
        )}

        {can.cancel && (
          <TouchableOpacity style={s.cancel} disabled={busy} onPress={async () => { if (await confirmDialog('Cancel this request?', 'It will be closed and kept in the history.', 'Cancel request')) run(() => hrApi.cancelVacancy(v.vacancy_id)); }}>
            <Text style={s.cancelTxt}>{tr("Cancel this request")}</Text>
          </TouchableOpacity>
        )}

        <Text style={s.section}>{tr("History")}</Text>
        <View style={s.card}>
          {(v.history || []).slice().reverse().map((h: any, i: number) => (
            <View key={i} style={s.hist}>
              <Text style={s.histTop}>{ACTION_LABEL[h.action] || h.action} · {h.by_name}</Text>
              <Text style={s.histSub}>{fmt(h.at)}</Text>
              {!!h.note && <Text style={s.body}>{h.note}</Text>}
            </View>
          ))}
        </View>
      </ScrollView>
    </HrShell>
  );
}

const Row = ({ k, v }: { k: string; v: string }) => (<View style={s.row}><Text style={s.k}>{k}</Text><Text style={s.v}>{v}</Text></View>);

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 100, maxWidth: 780, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 12 },
  code: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '600' },
  title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  badge: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10 }, badgeTxt: { fontSize: 11.5, fontWeight: '700' },
  err: { color: Colors.error, marginVertical: 8, fontWeight: '600' },
  card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: Colors.border },
  section: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginTop: 18, marginBottom: 6 },
  row: { flexDirection: 'row', paddingVertical: 4, gap: 8 }, k: { width: 130, color: Colors.textSecondary, fontSize: 13 }, v: { flex: 1, color: Colors.textPrimary, fontSize: 14 },
  body: { color: Colors.textPrimary, lineHeight: 20 },
  panel: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 2, borderColor: Colors.primaryLight, marginTop: 16, gap: 8 },
  panelTitle: { fontSize: 15, fontWeight: '700', color: Colors.primary }, hint: { fontSize: 12, color: Colors.textSecondary },
  returned: { color: '#F57C00', fontWeight: '600' },
  input: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, fontSize: 15, color: Colors.textPrimary },
  two: { flexDirection: 'row', gap: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 18, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: Colors.border }, chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary }, chipTxt: { color: Colors.textPrimary },
  actions: { flexDirection: 'row', gap: 8, flexWrap: 'wrap', marginTop: 4 },
  btn: { flexGrow: 1, backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 12, paddingHorizontal: 14, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '700' }, warn: { backgroundColor: '#F57C00' }, danger: { backgroundColor: '#C62828' }, dim: { opacity: 0.6 },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary }, ghostTxt: { color: Colors.primary, fontWeight: '700' },
  cancel: { alignSelf: 'center', marginTop: 18, padding: 10 }, cancelTxt: { color: Colors.error, fontWeight: '600' },
  hist: { paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#f0e6e8' }, histTop: { fontWeight: '600', color: Colors.textPrimary }, histSub: { fontSize: 12, color: Colors.textSecondary, marginBottom: 2 },
});
