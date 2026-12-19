import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useFocusEffect } from 'expo-router';
import { BackButton } from '../../../components/BackButton';
import { openAuthedUrl } from '../../../services/api';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { hiringApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';
import { Modal } from 'react-native';

const CRIT: Record<string, string> = { communication: 'Communication', knowledge: 'Role knowledge', experience: 'Experience', attitude: 'Attitude and fit' };
const REC = [['proceed', 'Proceed to the next step', '#2E7D32'], ['hold', 'Hold: HR to decide', '#F57C00'], ['reject', 'Reject', '#C62828']] as const;
const RATE: Record<number, string> = { 1: 'Poor', 2: 'Fair', 3: 'Good', 4: 'Very good', 5: 'Excellent' };
const STEP_LABEL: Record<string, string> = { chairman: 'Chairman interview', md: 'MD interview', department_head: 'Another department head interview', offer: 'No more interviews: offer' };
const RATE_COLOR: Record<number, string> = { 1: '#C62828', 2: '#EF6C00', 3: '#9E9D24', 4: '#43A047', 5: '#1B5E20' };
const when = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', weekday: 'short', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');

/** One interview: the candidate's profile and CV, then a rating per point (Poor to Excellent), a recommendation and comments. */
export default function InterviewPage() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [d, setD] = useState<any>(null);
  const [ratings, setRatings] = useState<Record<string, number>>({});
  const [heads, setHeads] = useState<{ employee_id: string; name: string; department: string }[] | null>(null);
  const [nextHead, setNextHead] = useState('');          // '' = the head of the job's own department
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  const [setTime, setSetTime] = useState(true);          // HR sets the next round's date and time in the same step
  const [nx, setNx] = useState({ at: `${tomorrow} 10:00`, mode: 'in_person', place: '' });
  const [opts, setOpts] = useState<{ steps: { key: string; label: string }[]; department_head: any[]; chairman: any[]; md: any[] } | null>(null);
  const [step, setStep] = useState('');                  // suggested next step
  const [stepPerson, setStepPerson] = useState('');      // who they suggest for it
  const [rec, setRec] = useState('');
  const [comments, setComments] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<any>(null);
  const [done, setDone] = useState('');                  // the "Evaluation submitted" window
  const load = useCallback(async () => { try { setErr(''); setD(await hiringApi.interview(String(id))); } catch (e) { setErr(errText(e)); } }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  // HR round, candidate proceeds, next round is the Department Head one: HR chooses who takes it before sending
  const nextRound = d?.interview?.level === 'hr' ? (d.all_rounds || []).find((x: any) => x.seq > d.interview.seq && x.status === 'pending') : null;
  const askHead = !!nextRound && nextRound.level === 'department_head' && rec === 'proceed' && !d?.interview?.evaluation;
  const askTime = !!nextRound && rec === 'proceed' && !d?.interview?.evaluation;     // HR only (all_rounds is sent to HR staff)
  // the Department Head (or a later interviewer) suggests the next step and who takes it; HR confirms it
  const askStep = !!d?.interview && d.interview.level !== 'hr' && !d.interview.evaluation && rec === 'proceed';
  React.useEffect(() => { if (askStep && opts === null) hiringApi.nextStepOptions(d.interview.interview_id).then(setOpts).catch(() => setOpts({ steps: [], department_head: [], chairman: [], md: [] })); }, [askStep, opts]);
  const stepPeople: any[] = !opts || !step || step === 'offer' ? [] : (opts as any)[step] || [];
  React.useEffect(() => { if (askHead && heads === null) hiringApi.departmentHeads().then(setHeads).catch(() => setHeads([])); }, [askHead, heads]);
  React.useEffect(() => { if (nextRound?.assigned_to && !nextHead) setNextHead(nextRound.assigned_to); }, [nextRound?.assigned_to]);

  if (!d) return <HrShell><View style={{ padding: 20 }}><BackButton />{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={ROSE} style={{ marginTop: 40 }} />}</View></HrShell>;
  const c = d.candidate, iv = d.interview, ev = iv.evaluation;

  const send = async () => {
    setErr('');
    const missing = d.criteria.find((k: string) => !ratings[k]);
    if (missing) return setErr(`Choose a rating for ${CRIT[missing]}.`);
    const body: any = { recommendation: rec, comments, ratings: Object.fromEntries(d.criteria.map((k: string) => [k, ratings[k]])) };
    if (askHead && nextHead) body.next_interviewer = nextHead;
    if (askStep) {
      if (!step) return setErr('Choose the next step (sent to HR to confirm).');
      if (step === 'department_head' && !stepPerson) return setErr('Choose which department head takes the next interview.');
      body.next_step = step;
      if (stepPerson && step !== 'offer') body.next_person = stepPerson;
    }
    if (askTime && setTime) {
      if (!/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(nx.at.trim())) return setErr('Enter the next interview time as YYYY-MM-DD HH:MM, or untick "Set the time now".');
      body.next_schedule = { at: nx.at.trim().replace(' ', 'T'), mode: nx.mode, place: nx.place.trim() };
    }
    if (!rec) return setErr('Choose your recommendation.');
    if (comments.trim().length < 5) return setErr('Write your comments (at least 5 characters).');
    setBusy(true);
    try {
      const r = await hiringApi.submitEval(iv.interview_id, body);
      setSent(r); await load();
      const who = askHead ? ((heads || []).find(h => h.employee_id === nextHead)?.name || `the head of ${d.job.department}`) : '';
      setDone(r.suggestion ? `Thank you. Your suggestion (${STEP_LABEL[r.suggestion.step] || r.suggestion.step}${r.suggestion.person ? `, ${r.suggestion.person.name}` : ''}) has been sent to HR. HR will confirm it and arrange the next step.`
        : r.needs_hr_decision ? 'Thank you. HR has been told and will decide the next step.'
        : r.next ? `Thank you. ${who ? `${who} has` : 'The next interviewer has'} been told it is their turn${body.next_schedule ? `, on ${nx.at}` : ''}. HR has the result.`
        : 'Thank you. Every interview round is done; HR has the result.');
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };

  return (
    <HrShell>
      <Modal visible={!!done} transparent animationType="fade" onRequestClose={() => setDone('')}>
        <View style={s.overlay}>
          <View style={s.doneBox} testID="eval-done">
            <View style={s.tick}><Text style={s.tickTxt}>✓</Text></View>
            <Text style={s.doneTitle}>{tr('Evaluation submitted')}</Text>
            <Text style={s.doneMsg}>{done}</Text>
            <TouchableOpacity style={[s.btn, { alignSelf: 'stretch' }]} onPress={() => setDone('')} testID="eval-done-ok"><Text style={s.btnTxt}>OK</Text></TouchableOpacity>
          </View>
        </View>
      </Modal>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.head}><BackButton /><View style={{ flex: 1 }}><Text style={s.cap}>{d.job.job_code} · {iv.label.toUpperCase()}</Text><Text style={s.h1}>{c.full_name}</Text><Text style={s.note}>{d.job.title} · {d.job.department}</Text></View></View>
        {!!err && <Text style={s.err} testID="int-error">{err}</Text>}
        <Card>
          <Text style={s.cap}>WHEN</Text><Text style={s.val}>{iv.schedule?.at ? `${when(iv.schedule.at)} · ${String(iv.schedule.mode).replace('_', ' ')}${iv.schedule.place ? ' · ' + iv.schedule.place : ''}` : 'Not scheduled yet'}</Text>
        </Card>
        <Card style={{ marginTop: 12 }}>
          <Text style={s.cap}>{tr("CANDIDATE")}</Text>
          {([['Email', c.email], ['Phone', c.phone], ['Nationality', c.nationality], ['Now in', c.current_location], ['Current employer', c.current_employer], ['Notice period', c.notice_period],
            ['Expected salary', c.expected_salary ? `AED ${c.expected_salary}` : ''], ['Languages', (c.languages || []).join(', ')], ['CV score', c.cv_score != null ? `${c.cv_score} / 100` : '']] as [string, any][])
            .filter(([, v]) => v).map(([k, v]) => <View key={k} style={s.kv}><Text style={s.k}>{k}</Text><Text style={s.v}>{v}</Text></View>)}
          <TouchableOpacity style={s.btnGhost} onPress={() => openAuthedUrl(hiringApi.interviewCvUrl(iv.interview_id))} testID="int-cv"><Text style={s.btnGhostTxt}>{tr("Open the CV")}</Text></TouchableOpacity>
          <Text style={[s.cap, { marginTop: 14 }]}>{tr("FROM THE CV")}</Text><Text style={s.mono}>{c.cv_excerpt || '(no readable text)'}</Text>
        </Card>

        {(d.earlier_reviews || []).map((x: any) => (
          <Card key={x.seq} style={{ marginTop: 12 }}>
            <Text style={s.cap} testID={`earlier-review-${x.seq}`}>{String(x.label || '').toUpperCase()} · {tr('REVIEW')}</Text>
            <Text style={s.note}>{tr('By')} {x.by_name || '-'}{x.submitted_at ? ` · ${when(x.submitted_at)}` : ''}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 8 }}>
              <Text style={s.bigSm}>{x.rating || `${x.total_percent}%`}</Text>
              <Text style={[s.recPill, { backgroundColor: (REC.find(([k]) => k === x.recommendation)?.[2] || MUTED) }]}>{String(x.recommendation || '').toUpperCase()}</Text>
            </View>
            {x.ratings
              ? Object.entries(x.ratings).map(([k, v]: any) => <View key={k} style={s.kv}><Text style={s.k}>{CRIT[k]}</Text><Text style={s.v}>{RATE[v] || v}</Text></View>)
              : Object.entries(x.marks || {}).map(([k, v]: any) => <View key={k} style={s.kv}><Text style={s.k}>{CRIT[k]}</Text><Text style={s.v}>{v} / 10</Text></View>)}
            {!!x.next_step && <View style={s.kv}><Text style={s.k}>{tr('Suggested next step')}</Text><Text style={[s.v, { fontWeight: '800' }]}>{tr(STEP_LABEL[x.next_step] || x.next_step)}{x.next_person_name ? ` · ${x.next_person_name}` : ''}</Text></View>}
            {!x.next_step && !!x.chairman && <View style={s.kv}><Text style={s.k}>{tr('Chairman interview')}</Text><Text style={[s.v, { fontWeight: '800' }]}>{tr(x.chairman === 'needed' ? 'Needed' : 'Not needed')}</Text></View>}
            {!!x.comments && <><Text style={[s.cap, { marginTop: 10 }]}>{tr('COMMENTS')}</Text><Text style={s.mono}>{x.comments}</Text></>}
          </Card>
        ))}
        {ev ? (
          <Card style={{ marginTop: 12 }} >
            <Text style={s.cap}>{tr("YOUR EVALUATION")}</Text>
            <Text style={s.big}>{ev.rating || `${ev.total_percent}%`}</Text>
            {ev.ratings
              ? Object.entries(ev.ratings).map(([k, v]: any) => <View key={k} style={s.kv}><Text style={s.k}>{CRIT[k]}</Text><Text style={s.v}>{RATE[v] || v}</Text></View>)
              : Object.entries(ev.marks).map(([k, v]: any) => <View key={k} style={s.kv}><Text style={s.k}>{CRIT[k]}</Text><Text style={s.v}>{v} / 10</Text></View>)}
            <View style={s.kv}><Text style={s.k}>{tr("Recommendation")}</Text><Text style={[s.v, { fontWeight: '800' }]}>{ev.recommendation.toUpperCase()}</Text></View>
            {!!ev.next_step && <View style={s.kv}><Text style={s.k}>{tr('Suggested next step')}</Text><Text style={[s.v, { fontWeight: '800' }]}>{tr(STEP_LABEL[ev.next_step] || ev.next_step)}{ev.next_person_name ? ` · ${ev.next_person_name}` : ''}</Text></View>}
            <Text style={s.mono}>{ev.comments}</Text>
            {(sent?.needs_hr_decision || iv.decision_needed) && <Text style={tr(s.hint)}>{tr("HR will decide whether to continue.")}</Text>}
            {sent && !sent.needs_hr_decision && <Text style={s.ok}>{tr("Sent. The next person has been told it is their turn.")}</Text>}
          </Card>
        ) : d.can_submit ? (
          <Card style={{ marginTop: 12 }}>
            <Text style={s.cap}>{tr("YOUR RATING")}</Text>
            <Text style={s.note}>{tr("Choose one rating for each point: Poor, Fair, Good, Very good or Excellent.")}</Text>
            {d.criteria.map((k: string) => (
              <View key={k} style={s.rateRow}>
                <Text style={s.markLbl}>{CRIT[k]}</Text>
                <View style={s.rateBtns}>
                  {[1, 2, 3, 4, 5].map(n => (
                    <TouchableOpacity key={n} style={[s.rateBtn, ratings[k] === n && { backgroundColor: RATE_COLOR[n], borderColor: RATE_COLOR[n] }]}
                      onPress={() => setRatings({ ...ratings, [k]: n })} testID={`rate-${k}-${n}`} accessibilityRole="radio" accessibilityState={{ selected: ratings[k] === n }}>
                      <Text style={[s.rateTxt, ratings[k] === n && { color: '#fff' }]}>{tr(RATE[n])}</Text>
                    </TouchableOpacity>))}
                </View>
              </View>
            ))}
            <Text style={[s.cap, { marginTop: 14 }]}>{tr("RECOMMENDATION")}</Text>
            <View style={{ gap: 8, marginTop: 6 }}>
              {REC.map(([k, l, col]) => (
                <TouchableOpacity key={k} style={[s.rec, rec === k && { backgroundColor: col, borderColor: col }]} onPress={() => setRec(k)} testID={`rec-${k}`}>
                  <Text style={[s.recTxt, rec === k && { color: '#fff' }]}>{tr(l)}</Text></TouchableOpacity>
              ))}
            </View>
            {askHead && (
              <View testID="next-head">
                <Text style={[s.cap, { marginTop: 14 }]}>{tr("WHO TAKES THE DEPARTMENT HEAD INTERVIEW?")}</Text>
                <Text style={s.note}>{tr("The person you choose is told it is their turn as soon as you send.")}</Text>
                <View style={s.rateBtns}>
                  <TouchableOpacity style={[s.rateBtn, !nextHead && s.headOn]} onPress={() => setNextHead('')} testID="next-head-default">
                    <Text style={[s.rateTxt, !nextHead && { color: '#fff' }]}>{tr("Head of")} {d.job.department}</Text></TouchableOpacity>
                  {(heads || []).map(h => (
                    <TouchableOpacity key={h.employee_id} style={[s.rateBtn, nextHead === h.employee_id && s.headOn]} onPress={() => setNextHead(h.employee_id)} testID={`next-head-${h.employee_id}`}>
                      <Text style={[s.rateTxt, nextHead === h.employee_id && { color: '#fff' }]}>{h.name} · {h.department}</Text></TouchableOpacity>))}
                </View>
                {heads === null && <ActivityIndicator color={ROSE} style={{ marginTop: 6 }} />}
              </View>)}
            {askTime && (
              <View testID="next-time">
                <TouchableOpacity style={s.checkRow} onPress={() => setSetTime(!setTime)} testID="next-time-toggle" accessibilityRole="checkbox" accessibilityState={{ checked: setTime }}>
                  <View style={[s.check, setTime && s.headOn]}>{setTime && <Text style={{ color: '#fff', fontWeight: '800' }}>✓</Text>}</View>
                  <Text style={s.cap}>{tr("SET THE TIME OF THE")} {String(nextRound.label || '').toUpperCase()} {tr("NOW")}</Text>
                </TouchableOpacity>
                {setTime && (<>
                  <TextInput style={s.inp} value={nx.at} onChangeText={t => setNx({ ...nx, at: t })} placeholder="YYYY-MM-DD HH:MM (Dubai time)" testID="next-at" />
                  <View style={s.rateBtns}>{([['in_person', 'In person'], ['video', 'Video'], ['phone', 'Phone']] as const).map(([k, l]) => (
                    <TouchableOpacity key={k} style={[s.rateBtn, nx.mode === k && s.headOn]} onPress={() => setNx({ ...nx, mode: k })} testID={`next-mode-${k}`}>
                      <Text style={[s.rateTxt, nx.mode === k && { color: '#fff' }]}>{tr(l)}</Text></TouchableOpacity>))}</View>
                  <TextInput style={s.inp} value={nx.place} onChangeText={t => setNx({ ...nx, place: t })} placeholder={tr(nx.mode === 'in_person' ? 'Place, e.g. Head Office, Al Karama' : 'Video link or phone number')} testID="next-place" />
                  <Text style={s.note}>{tr("The candidate sees it on their candidate page; the interviewer is told with the time.")}</Text>
                </>)}
              </View>)}
            {askStep && (
              <View testID="step-ask">
                <Text style={[s.cap, { marginTop: 14 }]}>{tr("NEXT STEP")}</Text>
                <Text style={s.note}>{tr("Your suggestion goes to HR. HR confirms it, assigns the interviewer and sets the time.")}</Text>
                <View style={s.rateBtns}>
                  {([['chairman', 'Chairman interview'], ['md', 'MD interview'], ['department_head', 'Another department head'], ['offer', 'No more interviews: offer']] as const).map(([k, l]) => (
                    <TouchableOpacity key={k} style={[s.rateBtn, step === k && s.headOn]} onPress={() => { setStep(k); setStepPerson(''); }} testID={`step-${k}`}>
                      <Text style={[s.rateTxt, step === k && { color: '#fff' }]}>{tr(l)}</Text></TouchableOpacity>))}
                </View>
                {!!step && step !== 'offer' && (<>
                  <Text style={[s.note, { marginTop: 10 }]}>{tr(step === 'department_head' ? 'Who should take it?' : 'Who should take it? (optional)')}</Text>
                  {opts === null ? <ActivityIndicator color={ROSE} style={{ marginTop: 6 }} /> : !stepPeople.length ? <Text style={s.note}>{tr('Nobody has this role yet. HR will arrange it.')}</Text> : (
                    <View style={s.rateBtns}>
                      {stepPeople.map((p: any) => (
                        <TouchableOpacity key={p.employee_id} style={[s.rateBtn, stepPerson === p.employee_id && s.headOn]} onPress={() => setStepPerson(stepPerson === p.employee_id ? '' : p.employee_id)} testID={`step-person-${p.employee_id}`}>
                          <Text style={[s.rateTxt, stepPerson === p.employee_id && { color: '#fff' }]}>{p.name}{p.department ? ` · ${p.department}` : ''}</Text></TouchableOpacity>))}
                    </View>)}
                </>)}
              </View>)}
            <Text style={[s.cap, { marginTop: 14 }]}>{tr("COMMENTS")}</Text>
            <TextInput style={s.area} multiline value={comments} onChangeText={setComments} placeholder={tr("What did you see and hear?")} testID="int-comments" />
            {!!err && <Text style={[s.err, { marginTop: 14, marginBottom: 0 }]} testID="int-error-bottom">{err}</Text>}
            <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID="int-submit"><Text style={s.btnTxt}>{busy ? 'Sending…' : 'Submit evaluation'}</Text></TouchableOpacity>
            <Text style={tr(s.hint)}>{tr("Once sent, it cannot be changed.")}</Text>
          </Card>
        ) : <Card style={{ marginTop: 12 }}><Text style={s.note}>{iv.status === 'active' ? 'Only the interviewer for this round can fill in the evaluation.' : 'This interview is not open for marks.'}</Text></Card>}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 760, width: '100%', alignSelf: 'center' }, head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 },
  h1: { fontSize: 22, fontWeight: '800', color: INK }, cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8 }, note: { fontSize: 12, color: MUTED, marginTop: 3 }, val: { color: INK, fontSize: 15, marginTop: 6 },
  kv: { flexDirection: 'row', gap: 10, paddingVertical: 4 }, k: { width: 130, color: MUTED, fontSize: 13 }, v: { flex: 1, color: INK, fontSize: 14 }, mono: { color: INK, fontSize: 12, lineHeight: 18, marginTop: 6 },
  markRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 8 }, markLbl: { color: INK, fontSize: 15, fontWeight: '600' },
  rateRow: { marginTop: 12, gap: 6 }, rateBtns: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  rateBtn: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 18, paddingHorizontal: 12, paddingVertical: 7, minWidth: 64, alignItems: 'center' }, rateTxt: { color: INK, fontSize: 13, fontWeight: '700' },
  headOn: { backgroundColor: ROSE, borderColor: ROSE },
  checkRow: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 16 },
  bigSm: { fontSize: 22, fontWeight: '800', color: INK },
  recPill: { color: '#fff', fontWeight: '800', fontSize: 12, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  overlay: { flex: 1, backgroundColor: 'rgba(40,16,24,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  doneBox: { backgroundColor: '#fff', borderRadius: 18, padding: 26, width: '100%', maxWidth: 420, alignItems: 'center' },
  tick: { width: 58, height: 58, borderRadius: 29, backgroundColor: '#2E7D32', alignItems: 'center', justifyContent: 'center' },
  tickTxt: { color: '#fff', fontSize: 30, fontWeight: '800' },
  doneTitle: { fontSize: 22, fontWeight: '800', color: INK, marginTop: 12 },
  doneMsg: { color: MUTED, fontSize: 14.5, lineHeight: 21, textAlign: 'center', marginTop: 8 },
  check: { width: 22, height: 22, borderRadius: 6, borderWidth: 2, borderColor: ROSE, alignItems: 'center', justifyContent: 'center' },
  inp: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, fontSize: 15, color: INK, marginTop: 8 },
  markIn: { width: 80, borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 9, textAlign: 'center', fontSize: 16, color: INK },
  rec: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 10, padding: 12 }, recTxt: { color: INK, fontWeight: '700' },
  area: { minHeight: 100, borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, textAlignVertical: 'top', fontSize: 15, color: INK, marginTop: 6 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 14, alignItems: 'center', marginTop: 16 }, btnTxt: { color: '#fff', fontWeight: '800', fontSize: 15 },
  btnGhost: { borderWidth: 1, borderColor: ROSE, borderRadius: 10, paddingVertical: 11, alignItems: 'center', marginTop: 12 }, btnGhostTxt: { color: ROSE, fontWeight: '800' },
  big: { fontSize: 34, fontWeight: '800', color: INK, marginVertical: 4 }, hint: { color: MUTED, fontSize: 12, marginTop: 10 }, ok: { color: '#2E7D32', fontWeight: '700', marginTop: 10 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
