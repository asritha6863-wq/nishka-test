import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import { openAuthedUrl } from '../../services/api';
import { hiringApi, errText } from '../../services/hrApi';
import { Card, INK, MUTED, ROSE } from './charts';
import { tr } from '../../i18n';
import { EMPLOYEE_KINDS } from './employeeKinds';
import { useHrAccess } from './HrShell';
import { CandidateMessages } from './CandidateMessages';

const DAY = 86400000;
const iso = (d: number) => new Date(Date.now() + d * DAY).toISOString().slice(0, 10);
const when = (s?: string) => (s ? new Date(s).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');
const REC_COLOR: Record<string, string> = { proceed: '#2E7D32', hold: '#F57C00', reject: '#C62828' };
const ST: Record<string, string> = { pending: 'Later', active: 'Their turn', done: 'Done', skipped: 'Skipped' };
const RATE_WORD: Record<number, string> = { 1: 'Poor', 2: 'Fair', 3: 'Good', 4: 'Very good', 5: 'Excellent' };
const CRIT_SHORT: Record<string, string> = { communication: 'Communication', knowledge: 'Knowledge', experience: 'Experience', attitude: 'Attitude' };
const OFFER_LABEL: Record<string, string> = { sent: 'sent, waiting for the candidate', accepted: 'accepted by the candidate', signed_uploaded: 'signed copy uploaded', signed: 'signed copy checked',
  declined: 'declined', withdrawn: 'withdrawn by HR', superseded: 'replaced' };
const DOC_STATE: Record<string, { label: string; color: string; bg: string }> = {
  pending: { label: 'To check', color: '#8a6100', bg: '#FFF4DC' }, approved: { label: 'Approved', color: '#2E7D32', bg: '#E8F5E9' }, reupload: { label: 'New upload asked', color: '#C62828', bg: '#FDECEA' },
};

const STEP_LABEL: Record<string, string> = { chairman: 'Chairman interview', md: 'MD interview', department_head: 'Another department head interview', offer: 'No more interviews: go to the offer' };

/** The interviewer passed the candidate on and suggested the next step: HR confirms it as suggested, or chooses another step / person. */
function NextStepPanel({ r, busy, run }: { r: any; busy: boolean; run: (fn: () => Promise<any>) => Promise<any>; candidateId?: string }) {
  const ev = r.evaluation;
  const [change, setChange] = useState(false);
  const [step, setStep] = useState<string>(ev.next_step);
  const [person, setPerson] = useState<string>(ev.next_person || '');
  const [opts, setOpts] = useState<any>(null);
  useEffect(() => { if (change && !opts) hiringApi.nextStepOptions(r.interview_id).then(setOpts).catch(() => setOpts({ department_head: [], chairman: [], md: [] })); }, [change, opts, r.interview_id]);
  const people: any[] = !opts || step === 'offer' ? [] : opts[step] || [];
  const send = (st: string, p?: string) => run(() => hiringApi.confirmNextStep(r.interview_id, st, p || null));
  return (
    <View style={[s.form, { borderColor: ROSE }]} testID={`next-step-panel-${r.seq}`}>
      <Text style={[s.v, { fontWeight: '800' }]}>{tr('Next step suggested by')} {ev.by_name}</Text>
      <Text style={[s.note, { color: INK, fontWeight: '700' }]}>{tr(STEP_LABEL[ev.next_step] || ev.next_step)}{ev.next_person_name ? ` · ${ev.next_person_name}` : ''}</Text>
      {!change ? (
        <View style={s.chips}>
          <TouchableOpacity style={[s.btn, s.flex, busy && s.dim]} disabled={busy} testID="next-step-accept" onPress={() => send(ev.next_step, ev.next_person)}>
            <Text style={s.btnTxt}>{tr(ev.next_step === 'offer' ? 'Confirm: go to the offer' : 'Confirm and assign')}</Text></TouchableOpacity>
          <TouchableOpacity style={[s.ghost, { marginTop: 10 }]} onPress={() => setChange(true)} testID="next-step-change"><Text style={s.ghostTxt}>{tr('Choose something else')}</Text></TouchableOpacity>
        </View>
      ) : (<>
        <View style={s.chips}>
          {Object.keys(STEP_LABEL).map(k => (
            <TouchableOpacity key={k} style={[s.chip, step === k && s.chipOn]} onPress={() => { setStep(k); setPerson(''); }} testID={`hr-step-${k}`}>
              <Text style={[s.chipTxt, step === k && { color: '#fff' }]}>{tr(STEP_LABEL[k])}</Text></TouchableOpacity>))}
        </View>
        {step !== 'offer' && (opts === null ? <Text style={s.note}>…</Text> : (
          <View style={s.chips}>
            {people.map(p => (
              <TouchableOpacity key={p.employee_id} style={[s.chip, person === p.employee_id && s.chipOn]} onPress={() => setPerson(person === p.employee_id ? '' : p.employee_id)} testID={`hr-step-person-${p.employee_id}`}>
                <Text style={[s.chipTxt, person === p.employee_id && { color: '#fff' }]}>{p.name}{p.department ? ` · ${p.department}` : ''}</Text></TouchableOpacity>))}
            {!people.length && <Text style={s.note}>{tr('Nobody has this role yet.')}</Text>}
          </View>))}
        <View style={s.chips}>
          <TouchableOpacity style={[s.btn, s.flex, (busy || (step === 'department_head' && !person)) && s.dim]} disabled={busy || (step === 'department_head' && !person)} testID="next-step-save"
            onPress={() => send(step, person)}><Text style={s.btnTxt}>{tr(step === 'offer' ? 'Go to the offer' : 'Assign this step')}</Text></TouchableOpacity>
          <TouchableOpacity style={[s.ghost, { marginTop: 10 }]} onPress={() => setChange(false)}><Text style={s.ghostTxt}>{tr('Back')}</Text></TouchableOpacity>
        </View>
      </>)}
      <Text style={s.note}>{tr('After you confirm, set the time of the next interview with "Set the time".')}</Text>
    </View>
  );
}

/** Everything after "shortlisted": invitation, the candidate's form and documents, interviews, offer, joining. */
export function CandidatePipeline({ c, reload }: { c: any; reload: () => void }) {
  const access = useHrAccess();
  const [p, setP] = useState<any>(null);
  const [rounds, setRounds] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState('');
  const [sch, setSch] = useState<any>(null);       // round being scheduled
  const [pick, setPick] = useState('');            // Department Head round whose interviewer HR is choosing
  type Person = { employee_id: string; name: string; department: string };
  const [heads, setHeads] = useState<Person[] | null>(null);      // department heads (Department Head round)
  const [hrPeople, setHrPeople] = useState<Person[] | null>(null); // HR Managers and recruiters (HR round)
  const pickLevel = rounds.find(x => x.interview_id === pick)?.level;
  useEffect(() => {
    if (pickLevel === 'department_head' && heads === null) hiringApi.departmentHeads().then(setHeads).catch((e) => { setHeads([]); setErr(errText(e)); });
    if (pickLevel === 'hr' && hrPeople === null) hiringApi.hrStaff().then(setHrPeople).catch((e) => { setHrPeople([]); setErr(errText(e)); });
  }, [pickLevel, heads, hrPeople]);
  const [rank, setRank] = useState<{ rank: number; total: number } | null>(null);
  const doneRounds = rounds.filter(x => x.status === 'done').length;
  useEffect(() => {
    if (!c.job_id || !doneRounds) { setRank(null); return; }
    hiringApi.interviewRanking(c.job_id).then(r => { const me = r.items.find((x: any) => x.candidate_id === c.candidate_id); setRank(me ? { rank: me.rank, total: r.total } : null); }).catch(() => setRank(null));
  }, [c.job_id, c.candidate_id, doneRounds]);
  const [dec, setDec] = useState<any>(null);       // round awaiting a decision
  const [note, setNote] = useState('');
  const [redo, setRedo] = useState('');            // document HR is asking to upload again
  const [remark, setRemark] = useState('');
  const [offer, setOffer] = useState({ position_title: '', salary_monthly: '', allowances: '', start_date: iso(21), probation_months: '6', valid_until: iso(7) });
  const [join, setJoin] = useState({ joining_date: iso(0), kind: 'employee' });

  const load = useCallback(async () => {
    if (!c.job_id) return;
    try { const [a, b] = await Promise.all([hiringApi.portal(c.candidate_id), hiringApi.rounds(c.candidate_id)]); setP(a); setRounds(b); } catch (e) { setErr(errText(e)); }
  }, [c.candidate_id, c.job_id, c.stage]);
  useEffect(() => { load(); }, [load]);

  const run = async (fn: () => Promise<any>) => { setBusy(true); setErr(''); try { const r = await fn(); await load(); reload(); return r; } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  if (!c.job_id) return null;
  const st = c.stage, off = c.offer;
  const canInvite = ['applied', 'shortlisted', 'invited'].includes(st);
  const canStart = st === 'invited' && p?.application_submitted_at && rounds.length === 0;
  const taken = ['accepted', 'signed_uploaded', 'signed'].includes(off?.status);
  const draft = c.offer_draft;
  const canOffer = c.interview_complete && ['interviewing', 'offered'].includes(st) && !taken && !draft;
  const canJoin = st === 'offered' && taken;
  const manager = !!(access?.is_hr_manager || access?.is_admin);

  return (
    <View>
      {!!err && <Text style={s.err} testID="pipe-error">{err}</Text>}

      {canInvite && (
        <Card style={s.card}>
          <Text style={s.cap}>{tr("CANDIDATE PORTAL")}</Text>
          <Text style={s.note}>{st === 'invited' ? `Invited ${when(p?.invited_at)}. ${p?.last_login_at ? `Last opened ${when(p.last_login_at)}.` : 'Not opened yet.'}` : 'Send a private link. The candidate fills the form, uploads documents and follows the interview steps.'}</Text>
          <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="pipe-invite"
            onPress={() => run(async () => { const r = await hiringApi.invite(c.candidate_id); setLink(r.link); })}><Text style={s.btnTxt}>{st === 'invited' ? 'Send a new invitation' : 'Invite to the portal'}</Text></TouchableOpacity>
          {!!link && <TouchableOpacity onPress={() => Clipboard.setStringAsync(link)}><Text style={s.link} testID="pipe-link">{tr("Invitation sent. Copy the link ›")}</Text></TouchableOpacity>}
        </Card>
      )}

      {p?.invited && <CandidateMessages candidateId={c.candidate_id} closed={st === 'withdrawn'} />}
      {p?.invited && (
        <Card style={s.card}>
          <Text style={s.cap}>{tr("APPLICATION FORM")} {p.application_submitted_at ? '· SENT' : '· NOT SENT YET'}</Text>
          {Object.entries(p.application || {}).map(([k, v]: any) => <View key={k} style={s.kv}><Text style={s.k}>{k.replace(/_/g, ' ')}</Text><Text style={s.v}>{Array.isArray(v) ? v.join(', ') : String(v)}</Text></View>)}
          <Text style={[s.cap, { marginTop: 12 }]}>{tr("DOCUMENTS (")}{p.documents.length})</Text>
          {p.documents.length === 0 && <Text style={s.note}>{tr("None yet.")}</Text>}
          {(p.documents_pending || []).filter((x: any) => x.reason === 'missing').length > 0 && (
            <Text style={s.note}>{tr("Not uploaded yet:")} {p.documents_pending.filter((x: any) => x.reason === 'missing').map((x: any) => x.label).join(', ')}</Text>)}
          {p.documents.map((d: any) => (
            <View key={d.doc_id} style={s.docBox}>
              <View style={s.doc}>
                <TouchableOpacity style={{ flex: 1 }} onPress={() => openAuthedUrl(hiringApi.docUrl(c.candidate_id, d.doc_id))} testID={`doc-${d.type}`}>
                  <Text style={s.v}>{d.label || d.type.replace(/_/g, ' ')} · {d.filename}{d.replaces ? '  (new upload)' : ''}</Text>
                  <Text style={s.link}>{tr("Open")}</Text></TouchableOpacity>
                <Text style={[s.state, { color: DOC_STATE[d.state]?.color, backgroundColor: DOC_STATE[d.state]?.bg }]} testID={`doc-state-${d.doc_id}`}>{tr(DOC_STATE[d.state]?.label || d.state)}</Text>
              </View>
              {d.state === 'reupload' && !!d.review?.remark && <Text style={s.note}>{tr("Asked:")} {d.review.remark} · {d.review.by_name}</Text>}
              {d.state === 'approved' && !!d.review?.by_name && <Text style={s.note}>{tr("Approved by")} {d.review.by_name} · {when(d.review.at)}</Text>}
              {!['joined', 'rejected', 'withdrawn'].includes(st) && (redo === d.doc_id ? (
                <View style={s.form}>
                  <TextInput style={s.in} value={remark} onChangeText={setRemark} placeholder={tr("Message for the candidate, e.g. The scan is blurred, please upload a clear copy")} testID={`doc-remark-${d.doc_id}`} />
                  <View style={s.chips}>
                    <TouchableOpacity style={[s.btn, s.flex, busy && s.dim]} disabled={busy} testID={`doc-send-${d.doc_id}`}
                      onPress={() => run(async () => { await hiringApi.reviewDocument(c.candidate_id, d.doc_id, 'reupload', remark.trim()); setRedo(''); setRemark(''); })}><Text style={s.btnTxt}>{tr("Ask for a new upload")}</Text></TouchableOpacity>
                    <TouchableOpacity style={[s.ghost, { marginTop: 10 }]} onPress={() => { setRedo(''); setRemark(''); }}><Text style={s.ghostTxt}>{tr("Cancel")}</Text></TouchableOpacity>
                  </View>
                </View>
              ) : (
                <View style={s.chips}>
                  {d.state !== 'approved' && <TouchableOpacity style={[s.chip, s.okChip, busy && s.dim]} disabled={busy} testID={`doc-approve-${d.doc_id}`}
                    onPress={() => run(() => hiringApi.reviewDocument(c.candidate_id, d.doc_id, 'approve'))}><Text style={[s.chipTxt, { color: '#fff' }]}>{tr("Approve")}</Text></TouchableOpacity>}
                  {d.state !== 'reupload' && <TouchableOpacity style={s.chip} disabled={busy} testID={`doc-redo-${d.doc_id}`}
                    onPress={() => { setRedo(d.doc_id); setRemark(''); }}><Text style={s.chipTxt}>{tr("Ask again")}</Text></TouchableOpacity>}
                </View>))}
            </View>
          ))}
        </Card>
      )}

      {(canStart || rounds.length > 0) && (
        <Card style={s.card}>
          <Text style={s.cap}>{tr("INTERVIEWS")}</Text>
          {!!rank && <Text style={[s.note, { fontWeight: '800', color: ROSE }]} testID="pipe-rank">{tr('Rank')} {rank.rank} {tr('of')} {rank.total} {tr('interviewed for this job')}</Text>}
          {canStart && <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} onPress={() => run(() => hiringApi.startInterviews(c.candidate_id))} testID="pipe-start"><Text style={s.btnTxt}>{tr("Start the interviews")}</Text></TouchableOpacity>}
          {rounds.map(r => (
            <View key={r.interview_id} style={s.round} testID={`round-${r.seq}`}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}><Text style={s.v}>{r.seq}. {tr(r.label)}</Text>
                <Text style={[s.pill, r.status === 'active' && { color: ROSE }]}>{ST[r.status]}</Text></View>
              {r.schedule?.at && <Text style={s.note}>{when(r.schedule.at)} · {String(r.schedule.mode).replace('_', ' ')}{r.schedule.place ? ` · ${r.schedule.place}` : ''}</Text>}
              {r.evaluation && (<View style={s.ev}>
                <Text style={[s.v, { fontWeight: '800', color: REC_COLOR[r.evaluation.recommendation] }]}>{r.evaluation.recommendation.toUpperCase()} · {r.evaluation.rating || `${r.evaluation.total_percent}%`} · {r.evaluation.by_name}</Text>
                {!!r.evaluation.ratings && <Text style={s.note}>{Object.entries(r.evaluation.ratings).map(([k, v]: any) => `${CRIT_SHORT[k] || k}: ${RATE_WORD[v] || v}`).join(' · ')}</Text>}
                {!!r.evaluation.chairman && <Text style={[s.note, { fontWeight: '700' }]} testID={`round-chair-${r.seq}`}>{tr('Chairman interview suggested')}: {tr(r.evaluation.chairman === 'needed' ? 'Needed' : 'Not needed')}</Text>}
                <Text style={s.note}>{r.evaluation.comments}</Text></View>)}
              {['hr', 'department_head'].includes(r.level) && (
                <Text style={s.note} testID={`round-interviewer-${r.seq}`}>{tr('Interviewer')}: {r.assigned_name ? `${r.assigned_name}${r.assigned_department ? ` (${r.assigned_department})` : ''}`
                  : tr(r.level === 'hr' ? 'any HR Manager or recruiter' : "the head of the job's department")}</Text>)}
              {['hr', 'department_head'].includes(r.level) && ['pending', 'active'].includes(r.status) && (
                <TouchableOpacity onPress={() => setPick(pick === r.interview_id ? '' : r.interview_id)} testID={`pick-${r.seq}`}>
                  <Text style={s.link}>{tr(r.level === 'hr' ? 'Choose who takes the HR interview' : 'Choose the department head')}</Text></TouchableOpacity>)}
              {pick === r.interview_id && (() => { const list = r.level === 'hr' ? hrPeople : heads; return (
                <View style={s.form} testID="pick-list">
                  {list === null ? <Text style={s.note}>…</Text> : !list.length ? <Text style={s.note}>{tr(r.level === 'hr' ? 'Nobody has the HR Manager role or the Recruiter HR role yet.' : 'No department has a head yet. Set the heads in the Departments master.')}</Text> : (
                    <View style={s.chips}>
                      {list.map(hd => (
                        <TouchableOpacity key={hd.employee_id} style={[s.chip, r.assigned_to === hd.employee_id && s.chipOn, busy && s.dim]} disabled={busy} testID={`pick-${hd.employee_id}`}
                          onPress={() => run(async () => { await hiringApi.setInterviewer(r.interview_id, hd.employee_id); setPick(''); })}>
                          <Text style={[s.chipTxt, r.assigned_to === hd.employee_id && { color: '#fff' }]}>{hd.name} · {hd.department}</Text>
                        </TouchableOpacity>))}
                    </View>)}
                  {!!r.assigned_to && <TouchableOpacity disabled={busy} onPress={() => run(async () => { await hiringApi.setInterviewer(r.interview_id, null); setPick(''); })} testID="pick-clear">
                    <Text style={s.link}>{tr(r.level === 'hr' ? 'Back to any HR Manager or recruiter' : "Back to the head of the job's department")}</Text></TouchableOpacity>}
                </View>); })()}
              {['pending', 'active'].includes(r.status) && <TouchableOpacity onPress={() => {
                const o = r.schedule || {};
                setSch(sch?.interview_id === r.interview_id ? null : { interview_id: r.interview_id, at: o.at ? o.at.slice(0, 16).replace('T', ' ') : `${iso(2)} 10:00`, mode: o.mode || 'in_person', place: o.place || '',
                  map_url: o.map_url || '', contact_name: o.contact_name || '', contact_phone: o.contact_phone || '', directions: o.directions || '' });
              }} testID={`sched-${r.seq}`}><Text style={s.link}>{r.schedule?.at ? 'Change the time' : 'Set the time'}</Text></TouchableOpacity>}
              {sch?.interview_id === r.interview_id && (
                <View style={s.form}>
                  <TextInput style={s.in} value={sch.at} onChangeText={t => setSch({ ...sch, at: t })} placeholder={tr("YYYY-MM-DD HH:MM (Dubai time)")} testID="sched-at" />
                  <View style={s.chips}>{['in_person', 'video', 'phone'].map(m => <TouchableOpacity key={m} style={[s.chip, sch.mode === m && s.chipOn]} onPress={() => setSch({ ...sch, mode: m })}><Text style={[s.chipTxt, sch.mode === m && { color: '#fff' }]}>{m.replace('_', ' ')}</Text></TouchableOpacity>)}</View>
                  <TextInput style={s.in} value={sch.place} onChangeText={t => setSch({ ...sch, place: t })} placeholder={tr(sch.mode === 'in_person' ? 'Address, e.g. Nishka Jewellery Head Office, Al Karama, Dubai' : 'Video link or phone number')} testID="sched-place" />
                  {sch.mode === 'in_person' && <TextInput style={s.in} value={sch.map_url} onChangeText={t => setSch({ ...sch, map_url: t })} placeholder={tr('Google Maps link (optional)')} autoCapitalize="none" testID="sched-map" />}
                  <View style={s.chips}>
                    <TextInput style={[s.in, s.flex]} value={sch.contact_name} onChangeText={t => setSch({ ...sch, contact_name: t })} placeholder={tr('Ask for (name)')} testID="sched-contact" />
                    <TextInput style={[s.in, s.flex]} value={sch.contact_phone} onChangeText={t => setSch({ ...sch, contact_phone: t })} placeholder={tr('Contact phone')} keyboardType="phone-pad" testID="sched-phone" />
                  </View>
                  <TextInput style={s.in} value={sch.directions} onChangeText={t => setSch({ ...sch, directions: t })} placeholder={tr('For the candidate: floor, parking, what to bring')} testID="sched-directions" />
                  <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="sched-save" onPress={async () => { const ok = await run(() => hiringApi.schedule(sch.interview_id, { at: sch.at, mode: sch.mode, place: sch.place,
                    map_url: sch.map_url, contact_name: sch.contact_name, contact_phone: sch.contact_phone, directions: sch.directions })); if (ok) setSch(null); }}><Text style={s.btnTxt}>{tr("Save and tell the candidate")}</Text></TouchableOpacity>
                </View>)}
              {r.decision_needed && r.evaluation?.recommendation === 'proceed' && !!r.evaluation?.next_step && (
                <NextStepPanel r={r} busy={busy} run={run} candidateId={c.candidate_id} />)}
              {r.decision_needed && !(r.evaluation?.recommendation === 'proceed' && r.evaluation?.next_step) && (
                <View style={s.form}>
                  <Text style={[s.note, { color: '#F57C00', fontWeight: '700' }]}>{tr("The interviewer said")} {r.evaluation?.recommendation?.toUpperCase()}. HR decides.</Text>
                  <TextInput style={s.in} value={note} onChangeText={setNote} placeholder={tr("Note (required)")} testID="dec-note" />
                  <View style={s.chips}>
                    <TouchableOpacity style={[s.btn, s.flex]} disabled={busy} testID="dec-continue" onPress={() => run(async () => { await hiringApi.decide(r.interview_id, 'continue', note); setNote(''); })}><Text style={s.btnTxt}>{tr("Continue")}</Text></TouchableOpacity>
                    <TouchableOpacity style={[s.btn, s.flex, { backgroundColor: '#C62828' }]} disabled={busy} testID="dec-reject" onPress={() => run(async () => { await hiringApi.decide(r.interview_id, 'reject', note); setNote(''); })}><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity>
                  </View>
                </View>)}
            </View>
          ))}
          {st === 'interviewing' && rounds.length > 0 && (() => {
            const ch = rounds.find(x => x.level === 'chairman');
            const live = !!ch && ['pending', 'active'].includes(ch.status);
            if (ch?.status === 'done') return null;
            return (
              <View style={[s.chips, { marginTop: 10 }]} testID="chair-hr">
                {live
                  ? <TouchableOpacity style={[s.chip, busy && s.dim]} disabled={busy} testID="chair-skip" onPress={() => run(() => hiringApi.chairmanRound(c.candidate_id, 'skip', 'Skipped by HR'))}>
                      <Text style={s.chipTxt}>{tr('Skip the Chairman interview')}</Text></TouchableOpacity>
                  : <TouchableOpacity style={[s.chip, busy && s.dim]} disabled={busy} testID="chair-add" onPress={() => run(() => hiringApi.chairmanRound(c.candidate_id, 'add', 'Added by HR'))}>
                      <Text style={s.chipTxt}>{tr('Add a Chairman interview')}</Text></TouchableOpacity>}
              </View>);
          })()}
          {c.interview_complete && <Text style={[s.note, { color: '#2E7D32', fontWeight: '700', marginTop: 8 }]}>{tr("Every round is done.")}</Text>}
        </Card>
      )}

      {(canOffer || off || draft) && (
        <Card style={s.card}>
          <Text style={s.cap}>OFFER</Text>
          {!!draft && (
            <View style={s.draft} testID="offer-draft">
              <Text style={s.v}>{tr("Waiting for the HR Manager's approval")}</Text>
              <Text style={s.note}>{draft.position_title} · AED {Number(draft.salary_monthly).toLocaleString()} / month{draft.allowances ? ` · ${draft.allowances}` : ''} · starts {draft.start_date} · probation {draft.probation_months} month(s) · valid until {draft.valid_until}</Text>
              <Text style={s.note}>{tr("Prepared by")} {draft.drafted_by_name} · {when(draft.drafted_at)}</Text>
              {manager ? (<>
                <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} onPress={() => run(() => hiringApi.approveOffer(c.candidate_id))} testID="offer-approve">
                  <Text style={s.btnTxt}>{tr("Approve and send to the candidate")}</Text></TouchableOpacity>
                <TextInput style={[s.in, { marginTop: 8 }]} value={note} onChangeText={setNote} placeholder={tr("To send it back: what should change?")} testID="offer-return-note" />
                <TouchableOpacity style={[s.ghost, { marginTop: 8, alignItems: 'center' }]} disabled={busy} onPress={() => run(async () => { await hiringApi.returnOffer(c.candidate_id, note.trim()); setNote(''); })} testID="offer-return">
                  <Text style={s.ghostTxt}>{tr("Send back")}</Text></TouchableOpacity>
              </>) : <Text style={s.note}>{tr("The HR Manager has been told. The offer goes to the candidate once approved.")}</Text>}
            </View>)}
          {off && off.status !== 'superseded' && (<View>
            <Text style={s.v}>{off.position_title} · AED {Number(off.salary_monthly).toLocaleString()} / month · starts {off.start_date}</Text>
            <Text style={s.note}>{tr("Version")} {off.version} · status: <Text style={{ fontWeight: '800', color: INK }}>{OFFER_LABEL[off.status] || String(off.status).replace('_', ' ')}</Text> · valid until {off.valid_until}{off.declined_reason ? ` · declined: ${off.declined_reason}` : ''}</Text>
            {!!off.approval?.by_name && <Text style={s.note}>{off.approval.own ? tr('Sent by the HR Manager') : `${tr('Approved by')} ${off.approval.by_name}`} · {when(off.approval.at)}{off.accepted_at ? ` · ${tr('accepted')} ${when(off.accepted_at)}` : ''}</Text>}
            <View style={s.chips}>
              <TouchableOpacity style={s.ghost} onPress={() => openAuthedUrl(hiringApi.offerLetterUrl(c.candidate_id))} testID="offer-letter"><Text style={s.ghostTxt}>{tr("Offer letter")}</Text></TouchableOpacity>
              {['signed_uploaded', 'signed'].includes(off.status) && <TouchableOpacity style={s.ghost} onPress={() => openAuthedUrl(hiringApi.signedUrl(c.candidate_id))} testID="offer-signed"><Text style={s.ghostTxt}>{tr("Signed offer")}</Text></TouchableOpacity>}
              {off.status === 'signed_uploaded' && <TouchableOpacity style={s.btn} disabled={busy} onPress={() => run(() => hiringApi.verifySigned(c.candidate_id))} testID="offer-verify"><Text style={s.btnTxt}>{tr("Signed offer checked")}</Text></TouchableOpacity>}
            </View></View>)}
          {canOffer && (
            <View style={s.form}>
              <Text style={s.k}>{off && off.status === 'sent' ? 'Send a new version (replaces the one above)' : 'Send the offer'}</Text>
              <TextInput style={s.in} value={offer.position_title} onChangeText={t => setOffer({ ...offer, position_title: t })} placeholder={tr("Position title (leave empty for the job title)")} />
              <TextInput style={s.in} value={offer.salary_monthly} onChangeText={t => setOffer({ ...offer, salary_monthly: t.replace(/[^0-9.]/g, '') })} placeholder={tr("Monthly salary (AED)")} keyboardType="decimal-pad" testID="offer-salary" />
              <TextInput style={s.in} value={offer.allowances} onChangeText={t => setOffer({ ...offer, allowances: t })} placeholder={tr("Allowances and benefits")} />
              <TextInput style={s.in} value={offer.start_date} onChangeText={t => setOffer({ ...offer, start_date: t })} placeholder={tr("Start date YYYY-MM-DD")} testID="offer-start" />
              <TextInput style={s.in} value={offer.valid_until} onChangeText={t => setOffer({ ...offer, valid_until: t })} placeholder={tr("Offer valid until YYYY-MM-DD")} />
              <TextInput style={s.in} value={offer.probation_months} onChangeText={t => setOffer({ ...offer, probation_months: t.replace(/\D/g, '') })} placeholder={tr("Probation (months)")} keyboardType="number-pad" />
              <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="offer-send"
                onPress={() => run(() => hiringApi.makeOffer(c.candidate_id, { ...offer, salary_monthly: parseFloat(offer.salary_monthly || '0'), probation_months: parseInt(offer.probation_months || '0', 10), position_title: offer.position_title || null }))}><Text style={s.btnTxt}>{manager ? tr("Create the letter and send") : tr("Send to the HR Manager for approval")}</Text></TouchableOpacity>
            </View>)}
        </Card>
      )}

      {canJoin && (
        <Card style={s.card}>
          <Text style={s.cap}>{tr("JOINING")}</Text>
          <TextInput style={s.in} value={join.joining_date} onChangeText={t => setJoin({ ...join, joining_date: t })} placeholder={tr("Joining date YYYY-MM-DD")} testID="join-date" />
          <View style={s.chips}>{EMPLOYEE_KINDS.map(k => <TouchableOpacity key={k.key} style={[s.chip, join.kind === k.key && s.chipOn]} onPress={() => setJoin({ ...join, kind: k.key })} testID={`join-kind-${k.key}`}><Text style={[s.chipTxt, join.kind === k.key && { color: '#fff' }]}>{tr(k.label)}</Text></TouchableOpacity>)}</View>
          <TouchableOpacity style={[s.btn, busy && s.dim]} disabled={busy} testID="join-confirm" onPress={() => run(() => hiringApi.join(c.candidate_id, join))}><Text style={s.btnTxt}>{tr("Mark as joined (creates the employee record)")}</Text></TouchableOpacity>
        </Card>
      )}
      {st === 'joined' && <Card style={s.card}><Text style={[s.v, { color: '#2E7D32', fontWeight: '800' }]}>{tr("Joined. The employee record was created.")}</Text></Card>}
    </View>
  );
}

const s = StyleSheet.create({
  card: { marginTop: 14 }, cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8 }, note: { fontSize: 12, color: MUTED, marginTop: 4, lineHeight: 17 },
  kv: { flexDirection: 'row', gap: 8, paddingVertical: 3 }, k: { width: 130, color: MUTED, fontSize: 12, textTransform: 'capitalize' }, v: { flex: 1, color: INK, fontSize: 13 },
  doc: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8, paddingTop: 8 }, link: { paddingVertical: 8, color: ROSE, fontWeight: '800', marginTop: 6 },
  docBox: { paddingBottom: 10, borderBottomWidth: 1, borderBottomColor: '#f4ecee' }, state: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10, overflow: 'hidden' },
  okChip: { backgroundColor: '#2E7D32', borderColor: '#2E7D32' },
  draft: { backgroundColor: '#FFF4DC', borderRadius: 8, padding: 10, marginTop: 8, borderLeftWidth: 4, borderLeftColor: '#F57C00' },
  round: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#f4ecee' }, pill: { fontSize: 11.5, fontWeight: '800', color: MUTED }, ev: { backgroundColor: '#FBF7F8', borderRadius: 8, padding: 8, marginTop: 6 },
  form: { marginTop: 8, gap: 8 }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, fontSize: 14, color: INK, backgroundColor: '#fff' },
  chips: { flexDirection: 'row', gap: 8, flexWrap: 'wrap', marginTop: 8 }, chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: '#e6dcdf' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, textTransform: 'capitalize' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 12, paddingHorizontal: 14, alignItems: 'center', marginTop: 10 }, btnTxt: { color: '#fff', fontWeight: '800' }, flex: { flex: 1 }, dim: { opacity: 0.6 },
  ghost: { borderWidth: 1, borderColor: ROSE, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 14 }, ghostTxt: { color: ROSE, fontWeight: '800' }, err: { color: '#C62828', fontWeight: '700', marginTop: 10 },
});
