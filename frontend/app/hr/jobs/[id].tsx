import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useRouter, useFocusEffect } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { hrApi, recruitApi, hiringApi, errText, STAGE_COLOR, STAGE_LABEL, HrAccess } from '../../../services/hrApi';
import { showAlert } from '../../../utils/dialog';
import { tr } from '../../../i18n';

type Tab = 'ranking' | 'interviews' | 'matches' | 'weights';

/** HR checks the approved job before it goes on the careers site: title, location, description, then Publish. Published jobs can still be edited. */
function PublishPanel({ job, busy, onSave, onPublish }: { job: any; busy: boolean; onSave: (b: { title: string; location: string; description: string }) => void; onPublish: () => void }) {
  const ready = job.status === 'ready';
  const [open, setOpen] = useState(ready);
  const [title, setTitle] = useState(job.title || '');
  const [location, setLocation] = useState(job.location || '');
  const [description, setDescription] = useState(job.description || '');
  const changed = title !== (job.title || '') || location !== (job.location || '') || description !== (job.description || '');
  if (!ready && job.status !== 'open') return null;
  return (
    <View style={[s.panel, ready && s.readyPanel, { marginBottom: 12 }]} testID="job-publish-panel">
      <TouchableOpacity onPress={() => setOpen(!open)} style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }} testID="job-publish-toggle">
        <View style={{ flex: 1 }}>
          <Text style={s.name}>{ready ? tr('Ready to publish') : tr('On the careers site')}</Text>
          <Text style={s.sub}>{ready ? tr('Approved. Check the job description, then publish it to the careers site. Candidates can apply only after that.')
            : tr('Candidates can see and apply for this job. You can still correct the text.')}</Text>
        </View>
        <Text style={s.link}>{open ? tr('Hide') : tr('Edit')}</Text>
      </TouchableOpacity>
      {open && (<>
        <Text style={s.wLbl}>{tr('Job title')}</Text>
        <TextInput style={s.input} value={title} onChangeText={setTitle} testID="job-edit-title" />
        <Text style={s.wLbl}>{tr('Location')}</Text>
        <TextInput style={s.input} value={location} onChangeText={setLocation} testID="job-edit-location" />
        <Text style={s.wLbl}>{tr('Job description (shown on the careers site)')}</Text>
        <TextInput style={[s.input, { minHeight: 160, textAlignVertical: 'top' }]} multiline value={description} onChangeText={setDescription} testID="job-edit-description" />
        <View style={s.actions}>
          <TouchableOpacity style={[s.btn, s.ghost, (!changed || busy) && { opacity: 0.5 }]} disabled={!changed || busy} onPress={() => onSave({ title, location, description })} testID="job-edit-save">
            <Text style={s.ghostTxt}>{tr('Save changes')}</Text></TouchableOpacity>
          {ready && <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} testID="job-publish"
            onPress={() => (changed ? onSave({ title, location, description }) : onPublish())}>
            <Text style={s.btnTxt}>{changed ? tr('Save first') : tr('Publish to careers')}</Text></TouchableOpacity>}
        </View>
      </>)}
    </View>
  );
}
/** HR marks whether the position needs a Chairman / management interview. Applies to candidates whose interviews have not started yet. */
function InterviewPanel({ job, busy, onSet }: { job: any; busy: boolean; onSet: (on: boolean) => void }) {
  if (!['ready', 'open'].includes(job.status)) return null;
  const on = (job.interview_levels || []).includes('chairman');
  return (
    <View style={[s.panel, { marginBottom: 12 }]} testID="job-interview-panel">
      <Text style={s.name}>{tr('Interview rounds')}</Text>
      <Text style={s.sub}>{(job.interview_levels || []).map((l: string) => l.replace(/_/g, ' ')).join(' → ')}</Text>
      <View style={s.actions}>
        <TouchableOpacity style={[s.btn, !on && s.ghost, busy && { opacity: 0.6 }]} disabled={busy || on} onPress={() => onSet(true)} testID="job-chairman-on">
          <Text style={on ? s.btnTxt : s.ghostTxt}>{tr('Chairman interview needed')}</Text></TouchableOpacity>
        <TouchableOpacity style={[s.btn, on && s.ghost, busy && { opacity: 0.6 }]} disabled={busy || !on} onPress={() => onSet(false)} testID="job-chairman-off">
          <Text style={!on ? s.btnTxt : s.ghostTxt}>{tr('No Chairman interview')}</Text></TouchableOpacity>
      </View>
      <Text style={s.sub}>{tr('A change applies to candidates whose interviews have not started yet.')}</Text>
    </View>
  );
}
const W = ['skills', 'experience', 'projects', 'education'] as const;

export default function JobPage() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [me, setMe] = useState<HrAccess | null>(null);
  const [job, setJob] = useState<any>(null);
  const [rank, setRank] = useState<any[]>([]);
  const [matches, setMatches] = useState<any[]>([]);
  const [ivRank, setIvRank] = useState<any[]>([]);          // candidates in order of their interview ratings
  const [w, setW] = useState<Record<string, string>>({});
  const [tab, setTab] = useState<Tab>('ranking');
  const [rejected, setRejected] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (inc = rejected) => {
    try {
      setErr('');
      const [j, r, m] = await Promise.all([recruitApi.job(String(id)), recruitApi.ranking(String(id), inc), recruitApi.matches(String(id))]);
      setJob(j); setRank(r.items); setMatches(m.items);
      hiringApi.interviewRanking(String(id)).then(x => setIvRank(x.items)).catch(() => setIvRank([]));
      setW(Object.fromEntries(W.map(k => [k, String(j.scoring_weights?.[k] ?? 0)])));
    } catch (e) { setErr(errText(e)); }
  }, [id, rejected]);
  useFocusEffect(useCallback(() => { hrApi.me().then(setMe).catch(() => {}); load(); }, [load]));

  const total = W.reduce((a, k) => a + (parseFloat(w[k] || '0') || 0), 0);
  const act = async (fn: () => Promise<any>, ok?: string) => { setBusy(true); setErr(''); try { await fn(); if (ok) showAlert('Done', ok); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };
  const manager = !!me && (me.is_admin || me.is_hr_manager);

  if (!job) return <HrShell><View style={s.header}><BackButton /></View>{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={Colors.primary} style={{ marginTop: 60 }} />}</HrShell>;
  const fresh = matches.filter(m => m.status === 'suggested').length;

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}>
          <BackButton />
          <View style={{ flex: 1 }}><Text style={s.code}>{job.job_code} · {String(job.status).toUpperCase()}</Text><Text style={s.title}>{job.title}</Text>
            <Text style={s.sub}>{job.department} · {job.location || '-'} · interviews: {(job.interview_levels || []).join(' → ').replace(/_/g, ' ')}</Text></View>
        </View>
        {!!err && <Text style={s.err}>{err}</Text>}
        <PublishPanel job={job} busy={busy} onSave={(b) => act(() => recruitApi.editJob(job.job_id, b), 'Saved.')}
          onPublish={() => act(() => recruitApi.publishJob(job.job_id), 'Published. The job is now on the careers site.')} />
        <InterviewPanel job={job} busy={busy} onSet={(on) => act(() => recruitApi.editJob(job.job_id, { chairman_interview: on }), on ? 'Chairman interview added.' : 'Chairman interview removed.')} />
        <View style={s.actions}>
          <TouchableOpacity style={s.btn} onPress={() => router.push({ pathname: '/hr/candidates', params: { upload_job: job.job_id } } as any)} testID="job-upload"><Text style={s.btnTxt}>{tr("Upload CVs")}</Text></TouchableOpacity>
          {manager && job.status !== 'ready' && <TouchableOpacity style={[s.btn, s.ghost]} disabled={busy} onPress={() => act(() => recruitApi.jobStatus(job.job_id, job.status === 'open' ? 'closed' : 'open'))}>
            <Text style={s.ghostTxt}>{job.status === 'open' ? 'Close job' : 'Reopen job'}</Text></TouchableOpacity>}
        </View>
        <View style={s.tabs}>
          {([['ranking', `CV ranking (${rank.length})`], ['interviews', `Interview ranking (${ivRank.length})`], ['matches', `Talent matches (${fresh})`], ['weights', 'Score weights']] as [Tab, string][]).map(([k, l]) => (
            <TouchableOpacity key={k} style={[s.tab, tab === k && s.tabOn]} onPress={() => setTab(k)} testID={`jt-${k}`}><Text style={[s.tabTxt, tab === k && { color: '#fff' }]}>{tr(l)}</Text></TouchableOpacity>
          ))}
        </View>

        {tab === 'ranking' && (<>
          <TouchableOpacity onPress={() => { setRejected(!rejected); load(!rejected); }}><Text style={s.link}>{rejected ? 'Hide rejected' : 'Show rejected'}</Text></TouchableOpacity>
          {rank.length === 0 && <Text style={tr(s.empty)}>{tr("No candidates yet.")}</Text>}
          {rank.map(c => (
            <TouchableOpacity key={c.candidate_id} style={s.card} onPress={() => router.push(`/hr/candidates/${c.candidate_id}` as any)} testID={`rank-${c.rank}`}>
              <Text style={s.rank}>#{c.rank}</Text>
              <View style={{ flex: 1 }}><Text style={s.name}>{c.full_name}</Text><Text style={s.sub}>{c.email}</Text>
                <Text style={s.sub}>{tr("Skills")} {c.score?.skills} · Exp {c.score?.experience} · Projects {c.score?.projects} · Edu {c.score?.education}</Text></View>
              <View style={{ alignItems: 'flex-end' }}><Text style={s.score}>{c.score?.total ?? '-'}</Text>
                <Text style={[s.stage, { color: STAGE_COLOR[c.stage] }]}>{STAGE_LABEL[c.stage] || c.stage}</Text></View>
            </TouchableOpacity>
          ))}
        </>)}

        {tab === 'interviews' && (<>
          <Text style={tr(s.hint)}>{tr("Candidates in order of their interview ratings so far (average of the finished rounds). Open one to set the next interview.")}</Text>
          {ivRank.length === 0 && <Text style={tr(s.empty)}>{tr("No interview has been rated yet.")}</Text>}
          {ivRank.map(c => (
            <TouchableOpacity key={c.candidate_id} style={s.card} onPress={() => router.push(`/hr/candidates/${c.candidate_id}` as any)} testID={`ivrank-${c.rank}`}>
              <Text style={s.rank}>#{c.rank}</Text>
              <View style={{ flex: 1 }}><Text style={s.name}>{c.full_name}</Text>
                {c.rounds.map((x: any, i: number) => <Text key={i} style={s.sub}>{x.label}: {x.rating} · {String(x.recommendation).toUpperCase()}</Text>)}</View>
              <View style={{ alignItems: 'flex-end' }}><Text style={s.score}>{c.rating}</Text>
                <Text style={[s.stage, { color: STAGE_COLOR[c.stage] }]}>{STAGE_LABEL[c.stage] || c.stage}</Text></View>
            </TouchableOpacity>
          ))}
        </>)}

        {tab === 'matches' && (<>
          <Text style={tr(s.hint)}>{tr("Saved CVs (talent pool and CV bank) that fit this job. Add the ones you want to consider.")}</Text>
          {matches.length === 0 && <Text style={tr(s.empty)}>{tr("No matching saved CVs.")}</Text>}
          {matches.map(m => (
            <View key={m.candidate_id} style={s.card}>
              <View style={{ flex: 1 }}><Text style={s.name}>{m.full_name}</Text><Text style={s.sub}>{m.email}</Text><Text style={s.sub}>{tr("Skills found:")} {(m.score?.details?.skills?.found || []).join(', ') || '-'}</Text></View>
              <View style={{ alignItems: 'flex-end', gap: 6 }}><Text style={s.score}>{m.score?.total}</Text>
                {m.status === 'added' ? <Text style={s.stage}>{tr("Added")}</Text> :
                  <TouchableOpacity style={s.small} disabled={busy} onPress={() => act(() => recruitApi.addMatch(job.job_id, m.candidate_id), `${m.full_name} was added to this job.`)}><Text style={s.smallTxt}>{tr("Add to job")}</Text></TouchableOpacity>}
              </View>
            </View>
          ))}
        </>)}

        {tab === 'weights' && (
          <View style={s.panel}>
            <Text style={tr(s.hint)}>{tr("How a CV is marked out of 100 for this job. The four numbers must add up to 100. Saving re-scores every candidate.")}</Text>
            {W.map(k => (
              <View key={k} style={s.wRow}><Text style={s.wLbl}>{k[0].toUpperCase() + k.slice(1)}</Text>
                <TextInput style={s.wIn} keyboardType="number-pad" value={w[k]} onChangeText={t => setW({ ...w, [k]: t.replace(/[^0-9.]/g, '') })} testID={`w-${k}`} /></View>
            ))}
            <Text style={[s.sub, { color: Math.abs(total - 100) < 0.001 ? Colors.success : Colors.error, fontWeight: '700' }]}>{tr("Total:")} {total}</Text>
            <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} testID="w-save"
              onPress={() => act(() => recruitApi.setWeights(job.job_id, Object.fromEntries(W.map(k => [k, parseFloat(w[k] || '0') || 0]))), 'Weights saved and candidates re-scored.')}>
              <Text style={s.btnTxt}>{tr("Save weights")}</Text></TouchableOpacity>
          </View>
        )}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  code: { fontSize: 11.5, color: Colors.textSecondary, fontWeight: '700' }, title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  actions: { flexDirection: 'row', gap: 8, marginBottom: 12, flexWrap: 'wrap' },
  btn: { backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 16, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '700' },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary }, ghostTxt: { color: Colors.primary, fontWeight: '700' },
  tabs: { flexDirection: 'row', gap: 6, marginBottom: 12, flexWrap: 'wrap' },
  tab: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' }, tabOn: { backgroundColor: Colors.primary, borderColor: Colors.primary }, tabTxt: { color: Colors.textPrimary, fontSize: 13 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border, gap: 10 },
  rank: { fontSize: 16, fontWeight: '800', color: Colors.primary, width: 34 }, name: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  score: { fontSize: 20, fontWeight: '800', color: Colors.textPrimary }, stage: { fontSize: 11.5, fontWeight: '700' },
  small: { backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6 }, smallTxt: { color: '#fff', fontWeight: '700', fontSize: 12 },
  panel: { backgroundColor: '#fff', borderRadius: 10, padding: 14, borderWidth: 1, borderColor: Colors.border, gap: 10 },
  readyPanel: { borderColor: '#F59E0B', backgroundColor: '#FFFBEB' },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 10, fontSize: 15, backgroundColor: '#fff', color: Colors.textPrimary },
  wRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, wLbl: { fontSize: 15, color: Colors.textPrimary },
  wIn: { width: 80, borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 8, textAlign: 'right', fontSize: 16 },
  hint: { color: Colors.textSecondary, fontSize: 13, marginBottom: 8, lineHeight: 19 }, link: { paddingVertical: 8, color: Colors.primary, fontWeight: '700', marginBottom: 10 },
  err: { color: Colors.error, fontWeight: '600', marginBottom: 8 }, empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 24 },
});
