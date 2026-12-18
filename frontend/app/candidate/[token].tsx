import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, Platform } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import { api } from '../../services/api';

/** PUBLIC page (no staff login): the candidate's private page. Opened with the secret link from the invitation e-mail,
 *  then a one-time code sent to the candidate's e-mail address. */
const INK = '#36121B', ROSE = '#C04365', MUTED = '#6f5a60', LINE = '#ead7dc';
const msg = (e: any, fb = 'Something went wrong. Please try again.') => { const d = e?.response?.data?.detail; return typeof d === 'string' ? d : fb; };
const when = (s?: string) => (s ? new Date(s).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', weekday: 'long', day: '2-digit', month: 'long', hour: '2-digit', minute: '2-digit' }) + ' (Dubai time)' : '');
const DOC_LABEL: Record<string, string> = { passport: 'Passport', visa: 'Visa', emirates_id: 'Emirates ID', photo: 'Passport-size photo', certificate: 'Certificate', experience_letter: 'Experience letter', other: 'Other' };
const FIELDS: [string, string, string?][] = [['phone', 'Phone number'], ['nationality', 'Nationality'], ['date_of_birth', 'Date of birth (YYYY-MM-DD)'], ['current_location', 'Where do you live now?'],
  ['current_employer', 'Current employer'], ['notice_period', 'Notice period (e.g. 30 days)'], ['expected_salary', 'Expected monthly salary (AED)', 'num'], ['passport_number', 'Passport number'],
  ['passport_expiry', 'Passport expiry (YYYY-MM-DD)'], ['address', 'Address'], ['education', 'Education (degrees, schools, years)'], ['work_experience', 'Work experience (employers, roles, years)'],
  ['emergency_contact_name', 'Emergency contact name'], ['emergency_contact_phone', 'Emergency contact phone']];
const VISA = ['none', 'visit', 'employment', 'residence', 'cancelled', 'other'];
type Tab = 'form' | 'docs' | 'interviews' | 'offer';

export default function CandidatePortal() {
  const { token } = useLocalSearchParams<{ token: string }>();
  const [hello, setHello] = useState<any>(null);
  const [gone, setGone] = useState('');
  const [sess, setSess] = useState('');
  const [code, setCode] = useState('');
  const [sent, setSent] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [tab, setTab] = useState<Tab>('form');
  const [form, setForm] = useState<any>({});
  const [docType, setDocType] = useState('passport');
  const replaceRef = useRef('');                       // the document HR asked to upload again (a ref: the file picker calls back later)
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState('');
  const [err, setErr] = useState('');
  const [okMsg, setOkMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<any>(null);
  const signRef = useRef<any>(null);
  const base = `/public/candidate/${token}`;
  const H = useCallback(() => ({ headers: { 'X-Portal-Session': sess } }), [sess]);

  useEffect(() => {
    api.get(`${base}/hello`).then(r => setHello(r.data)).catch(e => setGone(msg(e, 'This link is not valid.')));
    if (Platform.OS === 'web' && typeof window !== 'undefined') { const s = window.sessionStorage.getItem(`ps-${token}`); if (s) setSess(s); }
  }, [token]);

  const load = useCallback(async () => {
    if (!sess) return;
    try { const r = await api.get(`${base}/me`, H()); setMe(r.data); setForm((f: any) => (Object.keys(f).length ? f : { ...(r.data.application || {}) })); }
    catch (e: any) { if (e?.response?.status === 401) { setSess(''); setMe(null); } else setErr(msg(e)); }
  }, [sess, base]);
  useEffect(() => { load(); }, [load]);

  const act = async (fn: () => Promise<any>, ok?: string) => { setBusy(true); setErr(''); setOkMsg(''); try { await fn(); if (ok) setOkMsg(ok); await load(); } catch (e) { setErr(msg(e)); } finally { setBusy(false); } };

  const sendCode = () => act(async () => { const r = await api.post(`${base}/send-code`); setSent(r.data); });
  const verify = () => act(async () => {
    const r = await api.post(`${base}/verify`, { code: code.trim() });
    setSess(r.data.session);
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.sessionStorage.setItem(`ps-${token}`, r.data.session);
  });

  const pickDoc = (target: 'doc' | 'signed') => {
    if (Platform.OS === 'web') { (target === 'doc' ? fileRef : signRef).current?.click(); return; }
    DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true, type: ['application/pdf', 'image/*'] }).then(r => {
      if (r.canceled || !r.assets?.[0]) return; const a = r.assets[0]; upload(target, { uri: a.uri, name: a.name, type: a.mimeType || 'application/octet-stream' }, a.name);
    });
  };
  const upload = (target: 'doc' | 'signed', file: any, name: string) => act(async () => {
    const fd = new FormData();
    if (target === 'doc') fd.append('doc_type', docType);
    if (target === 'doc' && replaceRef.current) fd.append('replaces', replaceRef.current);
    if (Platform.OS === 'web') fd.append('file', file, name); else fd.append('file', file);
    await api.post(`${base}/${target === 'doc' ? 'documents' : 'offer/signed'}`, fd, { ...H(), headers: { ...H().headers, 'Content-Type': 'multipart/form-data' }, timeout: 120000 });
    replaceRef.current = '';
  }, target === 'doc' ? 'Document uploaded. HR will check it.' : 'Thank you. HR received your signed offer.');
  const uploadAgain = (d: any) => { setDocType(d.type); replaceRef.current = d.doc_id; pickDoc('doc'); };

  const download = async (path: string, name: string) => {
    try {
      const r = await api.get(`${base}/${path}`, { ...H(), responseType: 'blob' });
      if (Platform.OS === 'web') { const u = URL.createObjectURL(r.data); const a = document.createElement('a'); a.href = u; a.download = name; a.click(); URL.revokeObjectURL(u); }
    } catch (e) { setErr(msg(e)); }
  };

  const save = () => act(async () => {
    const body: any = {};
    FIELDS.forEach(([k, , t]) => { if (form[k] !== undefined && form[k] !== '') body[k] = t === 'num' ? parseFloat(form[k]) : form[k]; });
    if (form.visa_status) body.visa_status = form.visa_status;
    if (form.languages) body.languages = Array.isArray(form.languages) ? form.languages : String(form.languages).split(',').map((x: string) => x.trim()).filter(Boolean);
    await api.put(`${base}/application`, body, H());
  }, 'Saved.');
  const submit = () => act(async () => { await save2(); await api.post(`${base}/application/submit`, {}, H()); }, 'Your application form was sent to HR.');
  const save2 = async () => {
    const body: any = {};
    FIELDS.forEach(([k, , t]) => { if (form[k] !== undefined && form[k] !== '') body[k] = t === 'num' ? parseFloat(form[k]) : form[k]; });
    if (form.visa_status) body.visa_status = form.visa_status;
    if (form.languages) body.languages = Array.isArray(form.languages) ? form.languages : String(form.languages).split(',').map((x: string) => x.trim()).filter(Boolean);
    await api.put(`${base}/application`, body, H());
  };

  // ------------------------------------------------------------------ screens
  if (gone) return <View style={s.center}><Text style={s.h1}>{gone}</Text></View>;
  if (!hello) return <View style={s.center}><ActivityIndicator color={ROSE} /></View>;

  if (!sess || !me) {
    return (
      <View style={s.center}>
        <Text style={s.brand}>NISHKA</Text><Text style={s.tag}>MOMENTOUS JEWELLERY</Text>
        <View style={s.card}>
          <Text style={s.h1}>Hi {hello.name}</Text>
          <Text style={s.p}>Your private page for <Text style={{ fontWeight: '800' }}>{hello.job_title}</Text>. To keep it private we send a one-time code to {hello.email_hint}.</Text>
          {!sent ? (
            <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} onPress={sendCode} testID="cp-send"><Text style={s.btnTxt}>Email me a code</Text></TouchableOpacity>
          ) : (<>
            <Text style={s.ok}>We sent a 6-digit code to {sent.email_hint}. It works for {sent.valid_minutes} minutes.</Text>
            {!!sent.dev_code && <Text style={s.dev} testID="cp-dev-code">Test mode: your code is {sent.dev_code}</Text>}
            <TextInput style={[s.in, { letterSpacing: 6, fontSize: 22, textAlign: 'center' }]} value={code} onChangeText={t => setCode(t.replace(/\D/g, '').slice(0, 6))} keyboardType="number-pad" placeholder="000000" testID="cp-code" />
            <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy || code.length < 6} onPress={verify} testID="cp-verify"><Text style={s.btnTxt}>Open my page</Text></TouchableOpacity>
            <TouchableOpacity onPress={sendCode} disabled={busy}><Text style={s.link}>Send the code again</Text></TouchableOpacity>
          </>)}
          {!!err && <Text style={s.err} testID="cp-error">{err}</Text>}
        </View>
      </View>
    );
  }

  const offer = me.offer;
  const tabs: [Tab, string][] = [['form', 'Application'], ['docs', 'Documents'], ['interviews', 'Interviews'], ['offer', 'Offer']];
  const tabsShown = tabs.filter(([k]) => k !== 'offer' || offer);
  const closed = ['rejected', 'withdrawn'].includes(me.stage);

  return (
    <ScrollView style={s.page} contentContainerStyle={{ paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
      <View style={s.top}><Text style={s.brand2}>NISHKA</Text><Text style={s.topSub}>Candidate page</Text></View>
      <View style={s.wrap}>
        <Text style={s.h1} testID="cp-title">{me.full_name}</Text>
        <Text style={s.muted}>{me.job_title} · {me.department}</Text>
        {!!me.status?.label && (
          <View style={s.statusBox} testID="cp-status"><Text style={s.statusLbl}>Your status: {me.status.label}</Text><Text style={s.muted}>{me.status.message}</Text></View>)}
        {closed && <View style={s.banner}><Text style={s.bannerTxt}>{me.stage === 'withdrawn' ? 'You declined the offer. Thank you for your time.' : 'Thank you for your time. We will not take your application further.'}</Text></View>}
        <View style={s.tabs}>{tabsShown.map(([k, l]) => <TouchableOpacity key={k} style={[s.tab, tab === k && s.tabOn]} onPress={() => { setTab(k); setErr(''); setOkMsg(''); }} testID={`cp-tab-${k}`}><Text style={[s.tabTxt, tab === k && { color: '#fff' }]}>{l}</Text></TouchableOpacity>)}</View>
        {!!err && <Text style={s.err} testID="cp-error">{err}</Text>}
        {!!okMsg && <Text style={s.ok} testID="cp-ok">{okMsg}</Text>}

        {tab === 'form' && (
          <View style={s.card}>
            <Text style={s.h2}>Application form {me.application_submitted_at ? '(sent)' : ''}</Text>
            {FIELDS.map(([k, l, t]) => (<View key={k}><Text style={s.label}>{l}</Text>
              <TextInput style={s.in} value={String(form[k] ?? '')} onChangeText={v => setForm({ ...form, [k]: t === 'num' ? v.replace(/[^0-9.]/g, '') : v })} keyboardType={t === 'num' ? 'decimal-pad' : 'default'} testID={`f-${k}`} /></View>))}
            <Text style={s.label}>Visa status</Text>
            <View style={s.chips}>{VISA.map(v => <TouchableOpacity key={v} style={[s.chip, form.visa_status === v && s.chipOn]} onPress={() => setForm({ ...form, visa_status: v })}><Text style={[s.chipTxt, form.visa_status === v && { color: '#fff' }]}>{v}</Text></TouchableOpacity>)}</View>
            <Text style={s.label}>Languages (comma separated)</Text>
            <TextInput style={s.in} value={Array.isArray(form.languages) ? form.languages.join(', ') : String(form.languages ?? '')} onChangeText={v => setForm({ ...form, languages: v })} />
            {me.required_documents.length > 0 && <Text style={s.hint}>Still to upload: {me.required_documents.map((d: string) => DOC_LABEL[d]).join(', ')} (Documents tab).</Text>}
            {!closed && <View style={s.row}>
              <TouchableOpacity style={[s.btnGhost, busy && s.dim]} disabled={busy} onPress={save} testID="cp-save"><Text style={s.btnGhostTxt}>Save</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, { flex: 1 }, busy && s.dim]} disabled={busy} onPress={submit} testID="cp-submit"><Text style={s.btnTxt}>Send to HR</Text></TouchableOpacity></View>}
          </View>)}

        {tab === 'docs' && (
          <View style={s.card}>
            <Text style={s.h2}>Documents</Text>
            <Text style={s.hint}>PDF, JPG or PNG, up to 5 MB each. Passport and photo are required.</Text>
            <View style={s.chips}>{me.document_types.map((d: string) => <TouchableOpacity key={d} style={[s.chip, docType === d && s.chipOn]} onPress={() => setDocType(d)} testID={`dt-${d}`}><Text style={[s.chipTxt, docType === d && { color: '#fff' }]}>{DOC_LABEL[d]}</Text></TouchableOpacity>)}</View>
            {!closed && <TouchableOpacity style={s.file} onPress={() => { replaceRef.current = ''; pickDoc('doc'); }} disabled={busy} testID="cp-upload"><Text style={s.fileTxt}>Upload {DOC_LABEL[docType].toLowerCase()}</Text></TouchableOpacity>}
            {Platform.OS === 'web' && React.createElement('input', { ref: fileRef, type: 'file', accept: '.pdf,.jpg,.jpeg,.png', style: { display: 'none' }, 'data-testid': 'cp-doc-input',
              onChange: (ev: any) => { const f = ev.target.files?.[0]; ev.target.value = ''; if (f) upload('doc', f, f.name); } })}
            {(me.documents_pending || []).length > 0 && (
              <View style={s.pending} testID="cp-pending">
                <Text style={s.pendingT}>Still needed</Text>
                {me.documents_pending.map((p: any, i: number) => (
                  <Text key={i} style={s.p}>• {p.label}: {p.reason === 'missing' ? 'not uploaded yet' : `please upload again. ${p.remark || ''}`}</Text>))}
              </View>)}
            {me.documents.length === 0 && <Text style={s.muted}>Nothing uploaded yet.</Text>}
            {me.documents.map((d: any) => (
              <View key={d.doc_id} style={s.docRow}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
                  <Text style={[s.p, { flex: 1 }]}>{d.label || DOC_LABEL[d.type] || d.type} · {d.filename}</Text>
                  <Text style={[s.docState, d.state === 'approved' ? s.stOk : d.state === 'reupload' ? s.stBad : s.stWait]} testID={`cp-doc-state-${d.doc_id}`}>
                    {d.state === 'approved' ? 'Approved' : d.state === 'reupload' ? 'Upload again' : 'Being checked'}</Text>
                </View>
                {d.state === 'reupload' && (<>
                  {!!d.remark && <Text style={s.remark}>HR: {d.remark}</Text>}
                  {!closed && <TouchableOpacity style={[s.btnGhost, busy && s.dim]} disabled={busy} onPress={() => uploadAgain(d)} testID={`cp-redo-${d.doc_id}`}>
                    <Text style={s.btnGhostTxt}>Upload again</Text></TouchableOpacity>}
                </>)}
              </View>))}
          </View>)}

        {tab === 'interviews' && (
          <View style={s.card}>
            <Text style={s.h2}>Interview steps</Text>
            {me.interviews.length === 0 && <Text style={s.muted}>HR will set up your interviews after they read your application form.</Text>}
            {me.interviews.map((i: any) => (
              <View key={i.seq} style={s.step}><View style={[s.dot, i.status === 'done' && { backgroundColor: '#4CAF50' }, ['scheduled', 'to_schedule'].includes(i.status) && { backgroundColor: ROSE }]} />
                <View style={{ flex: 1 }}><Text style={s.stepT}>{i.seq}. {i.label}</Text>
                  <Text style={s.muted}>{i.status === 'done' ? 'Completed' : i.status === 'skipped' ? 'Not needed' : i.status === 'scheduled' ? `${when(i.at)} · ${String(i.mode).replace('_', ' ')}${i.place ? ' · ' + i.place : ''}` : i.status === 'to_schedule' ? 'HR will confirm the time' : 'Comes later'}</Text></View></View>))}
          </View>)}

        {tab === 'offer' && offer && (
          <View style={s.card}>
            <Text style={s.h2}>Your offer</Text>
            {([['Position', offer.position_title], ['Monthly salary', `AED ${Number(offer.salary_monthly).toLocaleString()}`], ['Allowances', offer.allowances], ['Start date', offer.start_date],
              ['Probation', `${offer.probation_months} month(s)`], ['Valid until', offer.valid_until]] as [string, any][]).filter(([, v]) => v).map(([k, v]) => <View key={k} style={s.kv}><Text style={s.k}>{k}</Text><Text style={s.v}>{v}</Text></View>)}
            <TouchableOpacity style={s.btnGhost} onPress={() => download('offer/letter', 'Nishka-offer.pdf')} testID="cp-letter"><Text style={s.btnGhostTxt}>Download the offer letter</Text></TouchableOpacity>
            {offer.status === 'sent' && !closed && (
              <TouchableOpacity style={[s.btn, { backgroundColor: '#2E7D32' }, busy && s.dim]} disabled={busy} testID="cp-accept"
                onPress={() => act(async () => { await api.post(`${base}/offer/accept`, {}, H()); }, 'Thank you for accepting! HR will confirm your joining.')}>
                <Text style={s.btnTxt}>Accept the offer</Text></TouchableOpacity>)}
            {['sent', 'accepted'].includes(offer.status) && !closed && (<>
              <Text style={s.hint}>{offer.status === 'accepted' ? 'You accepted the offer. If HR asks for it, you can also upload a signed copy here.' : 'You can also sign the letter and upload it here (PDF, JPG or PNG).'}</Text>
              <TouchableOpacity style={[s.btnGhost, busy && s.dim]} disabled={busy} onPress={() => pickDoc('signed')} testID="cp-signed"><Text style={s.btnGhostTxt}>Upload the signed offer</Text></TouchableOpacity>
              {Platform.OS === 'web' && React.createElement('input', { ref: signRef, type: 'file', accept: '.pdf,.jpg,.jpeg,.png', style: { display: 'none' }, 'data-testid': 'cp-signed-input',
                onChange: (ev: any) => { const f = ev.target.files?.[0]; ev.target.value = ''; if (f) upload('signed', f, f.name); } })}
              {offer.status !== 'sent' ? null : !declining ? <TouchableOpacity onPress={() => setDeclining(true)}><Text style={s.linkRed}>I do not accept this offer</Text></TouchableOpacity> : (
                <View style={{ marginTop: 10 }}><TextInput style={s.in} value={reason} onChangeText={setReason} placeholder="Please tell us why" testID="cp-reason" />
                  <TouchableOpacity style={[s.btn, { backgroundColor: '#C62828' }]} disabled={busy} onPress={() => act(async () => { await api.post(`${base}/offer/decline`, { reason }, H()); })} testID="cp-decline"><Text style={s.btnTxt}>Decline the offer</Text></TouchableOpacity></View>)}
            </>)}
            {offer.status === 'accepted' && <Text style={s.ok} testID="cp-accepted">You accepted this offer{offer.accepted_at ? ` on ${when(offer.accepted_at)}` : ''}. HR will confirm your joining.</Text>}
            {['signed_uploaded', 'signed'].includes(offer.status) && <Text style={s.ok}>{offer.status === 'signed' ? 'Your signed offer was checked by HR. Welcome to Nishka!' : 'We have your signed offer. HR will confirm and contact you about joining.'}</Text>}
          </View>)}
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#FBF7F7' }, wrap: { width: '100%', maxWidth: 720, alignSelf: 'center', padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 20, backgroundColor: '#FBF7F7' },
  brand: { fontSize: 30, fontWeight: '800', letterSpacing: 6, color: INK }, tag: { fontSize: 11, letterSpacing: 3, color: ROSE, marginBottom: 22 },
  top: { backgroundColor: INK, paddingVertical: 14, paddingHorizontal: 18, flexDirection: 'row', alignItems: 'baseline', gap: 12 }, brand2: { color: '#fff', fontSize: 20, fontWeight: '800', letterSpacing: 4 }, topSub: { color: '#D98CA0', fontSize: 12 },
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: LINE, padding: 18, width: '100%', maxWidth: 560, marginTop: 14, gap: 4 },
  h1: { fontSize: 22, fontWeight: '800', color: INK }, h2: { fontSize: 17, fontWeight: '800', color: INK, marginBottom: 6 }, p: { color: INK, lineHeight: 21, marginTop: 6 }, muted: { color: MUTED, fontSize: 13, marginTop: 3 },
  label: { color: MUTED, fontSize: 12, marginTop: 12, marginBottom: 4 }, in: { borderWidth: 1, borderColor: LINE, borderRadius: 8, padding: 11, fontSize: 15, color: INK, backgroundColor: '#fff', marginTop: 8 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 14, paddingHorizontal: 16, alignItems: 'center', marginTop: 14 }, btnTxt: { color: '#fff', fontWeight: '800', fontSize: 15 }, dim: { opacity: 0.6 },
  btnGhost: { borderWidth: 1, borderColor: ROSE, borderRadius: 10, paddingVertical: 13, paddingHorizontal: 18, alignItems: 'center', marginTop: 14 }, btnGhostTxt: { color: ROSE, fontWeight: '800' },
  row: { flexDirection: 'row', gap: 10 }, link: { color: ROSE, fontWeight: '700', marginTop: 14, textAlign: 'center' }, linkRed: { color: '#C62828', fontWeight: '700', marginTop: 18, textAlign: 'center' },
  err: { color: '#C62828', fontWeight: '700', marginTop: 12 }, ok: { color: '#2E7D32', fontWeight: '700', marginTop: 12, lineHeight: 20 }, dev: { color: '#8a6d00', backgroundColor: '#FFF6D6', padding: 8, borderRadius: 8, marginTop: 10, fontWeight: '700' },
  hint: { color: MUTED, fontSize: 12, marginTop: 10, lineHeight: 18 }, banner: { backgroundColor: '#F3E5E8', borderRadius: 10, padding: 12, marginTop: 12 }, bannerTxt: { color: INK, fontWeight: '600' },
  tabs: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 14 }, tab: { paddingHorizontal: 16, paddingVertical: 9, borderRadius: 18, borderWidth: 1, borderColor: LINE, backgroundColor: '#fff' }, tabOn: { backgroundColor: ROSE, borderColor: ROSE }, tabTxt: { color: INK, fontWeight: '600' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 }, chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: LINE }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, fontSize: 13, textTransform: 'capitalize' },
  file: { borderWidth: 1, borderStyle: 'dashed', borderColor: ROSE, borderRadius: 10, padding: 16, alignItems: 'center', backgroundColor: '#FFF7F9', marginTop: 14 }, fileTxt: { color: ROSE, fontWeight: '700' },
  docRow: { paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: '#f4ecee' },
  docState: { fontSize: 12, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10, overflow: 'hidden', marginTop: 6 },
  stOk: { color: '#2E7D32', backgroundColor: '#E8F5E9' }, stBad: { color: '#C62828', backgroundColor: '#FDECEA' }, stWait: { color: '#8a6100', backgroundColor: '#FFF4DC' },
  remark: { color: INK, backgroundColor: '#FFF7F9', borderLeftWidth: 3, borderLeftColor: ROSE, padding: 8, marginTop: 6, borderRadius: 4 },
  pending: { backgroundColor: '#FFF4DC', borderRadius: 10, padding: 12, marginTop: 12 }, pendingT: { color: '#8a6100', fontWeight: '800' },
  statusBox: { backgroundColor: '#fff', borderRadius: 12, borderWidth: 1, borderColor: LINE, padding: 12, marginTop: 12 }, statusLbl: { color: ROSE, fontWeight: '800', fontSize: 15 }, step: { flexDirection: 'row', gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#f4ecee' },
  dot: { width: 14, height: 14, borderRadius: 7, backgroundColor: '#D9C9CE', marginTop: 4 }, stepT: { color: INK, fontWeight: '700', fontSize: 15 },
  kv: { flexDirection: 'row', gap: 10, paddingVertical: 5 }, k: { width: 120, color: MUTED, fontSize: 13 }, v: { flex: 1, color: INK, fontSize: 14 },
});
