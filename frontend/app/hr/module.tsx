import React, { useCallback, useState } from 'react';
import { View, Text, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator, RefreshControl } from 'react-native';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { hrApi, errText, STATUS_COLOR, STATUS_LABEL } from '../../services/hrApi';
import { HrShell } from '../../components/hr/HrShell';
import { Card, HBar, INK, MiniBars, MUTED, Ring, ROSE, Stat } from '../../components/hr/charts';
import { tr } from '../../i18n';

const STAGES: [string, string, string][] = [['applied', 'Applied', '#2196F3'], ['shortlisted', 'Shortlisted', '#4CAF50'], ['invited', 'Invited', '#9C27B0'],
  ['interviewing', 'Interviewing', '#FF9800'], ['offered', 'Offered', '#00897B'], ['joined', 'Joined', '#2E7D32'], ['rejected', 'Rejected', '#F44336']];

export default function HrDashboard() {
  const router = useRouter();
  const [d, setD] = useState<any>(null);
  const [recent, setRecent] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(async () => {
    try {
      setErr('');
      const [dash, list] = await Promise.all([api.get('/hr/dashboard').then(r => r.data), hrApi.vacancies({ page_size: 5 })]);
      setD(dash); setRecent(list.items);
    } catch (e) { setErr(errText(e)); } finally { setRefreshing(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const hr = d?.hr;
  const req = d?.requests;
  const w = d?.waiting || {};
  const pending = (req?.by_status?.ic_review || 0) + (req?.by_status?.chairman_review || 0);
  const perDay: number[] = (hr?.applications_per_day || []).map((x: any) => x.count);
  const first = String(d?.person?.name || '').split(' ')[0];
  const maxStage = Math.max(1, ...STAGES.map(([k]) => hr?.candidates?.by_stage?.[k] || 0));
  const todo: { label: string; n: number; icon: any; to: string; color: string }[] = [
    { label: 'Requests to verify', n: w.to_verify || 0, icon: 'checkmark-done-outline', to: '/hr/vacancies?status=ic_review', color: '#FF9800' },
    { label: 'Requests for your approval', n: w.to_approve || 0, icon: 'ribbon-outline', to: '/hr/vacancies?status=chairman_review', color: '#9C27B0' },
    { label: 'Your requests returned to you', n: w.returned_to_me || 0, icon: 'arrow-undo-outline', to: '/hr/vacancies?status=returned', color: '#F57C00' },
    { label: 'Interviews waiting for you', n: w.interviews_to_do || 0, icon: 'chatbubbles-outline', to: '/hr/interviews', color: '#009688' },
    { label: 'Post placements to approve', n: w.post_approvals || 0, icon: 'git-network-outline', to: '/hr/approvals', color: '#3F51B5' },
    { label: 'Your drafts', n: w.my_drafts || 0, icon: 'create-outline', to: '/hr/vacancies?status=draft', color: '#607D8B' },
    ...(hr ? [{ label: 'Talent-pool CVs matching new jobs', n: hr.matches_waiting || 0, icon: 'sparkles-outline', to: '/hr/jobs', color: ROSE }] : []),
  ].filter(t => t.n > 0 || ['Requests to verify', 'Requests for your approval'].includes(t.label) && (t.label === 'Requests to verify' ? 'to_verify' in w : 'to_approve' in w));

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}>
        <Text style={s.hi} testID="dash-hi">{tr("Hi")}{first ? `, ${first}` : ''}, welcome back!</Text>
        <Text style={s.sub}>{tr("Your hiring performance and monitoring dashboard.")}</Text>
        {!!err && <Text style={s.err}>{err}</Text>}
        {!d && !err && <ActivityIndicator color={ROSE} style={{ marginTop: 40 }} />}

        {d && (<>
          <View style={s.grid}>
            {hr && (
              <Card style={s.ringCard}>
                <Text style={s.cap}>{tr("SHORTLIST RATE")}</Text><Text style={s.note}>{tr("The share of applicants that were shortlisted or moved further.")}</Text>
                <View style={{ alignItems: 'center', marginTop: 12 }}><Ring value={hr.shortlist_rate} color="#7E57C2" /></View>
              </Card>)}
            <Card style={s.ringCard}>
              <Text style={s.cap}>{tr("REQUEST APPROVAL RATE")}</Text><Text style={s.note}>{tr("Vacancy requests approved, out of those approved or rejected.")}</Text>
              <View style={{ alignItems: 'center', marginTop: 12 }}><Ring value={req.approval_rate} color={ROSE} /></View>
            </Card>
            {hr ? (
              <Card style={s.bigCard}>
                <Text style={s.cap}>{tr("OPEN POSITIONS")}</Text>
                <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 8, marginTop: 6 }}><Text style={s.big} testID="dash-openings">{hr.openings}</Text><Text style={s.note}>{tr("openings in")} {hr.open_jobs} open {hr.open_jobs === 1 ? 'job' : 'jobs'}</Text></View>
                <Text style={[s.note, { marginTop: 14 }]}>{tr("Applications in the last 14 days")}</Text>
                <View style={{ marginTop: 8 }}><MiniBars data={perDay} height={64} /></View>
                <View style={s.bigFoot}><View><Text style={s.footLbl}>{tr("NEW THIS WEEK")}</Text><Text style={s.footVal}>{hr.candidates.new_7_days}</Text></View>
                  <View><Text style={s.footLbl}>{tr("AVERAGE SCORE")}</Text><Text style={s.footVal}>{hr.avg_score ?? '—'}</Text></View>
                  <View><Text style={s.footLbl}>{tr("TOTAL CANDIDATES")}</Text><Text style={s.footVal}>{hr.candidates.total}</Text></View></View>
              </Card>
            ) : (
              <Card style={s.bigCard}>
                <Text style={s.cap}>{tr("YOUR VACANCY REQUESTS")}</Text>
                <Text style={s.big} testID="dash-total-requests">{req.total}</Text><Text style={s.note}>{tr("requests you can see")}</Text>
                <View style={{ marginTop: 14 }}>{(['draft', 'ic_review', 'chairman_review', 'returned', 'approved', 'rejected'] as const).map(k => <HBar key={k} label={STATUS_LABEL[k]} value={req.by_status[k] || 0} max={Math.max(1, req.total)} color={STATUS_COLOR[k]} />)}</View>
              </Card>
            )}
          </View>

          {hr && (
            <View style={s.grid}>
              <Card style={s.pipeline}>
                <Text style={s.cap}>{tr("HIRING PIPELINE")}</Text><Text style={s.note}>{tr("Candidates by stage, all open jobs.")}</Text>
                <View style={{ marginTop: 8 }}>{STAGES.map(([k, l, c]) => <HBar key={k} label={l} value={hr.candidates.by_stage[k] || 0} max={maxStage} color={c} />)}</View>
              </Card>
              <View style={s.statGrid}>
                <Stat label={tr("Applications (7 days)")} value={hr.candidates.new_7_days} note="from the Careers page and HR uploads" bars={perDay.slice(-7)} color="#2196F3" testID="dash-apps" />
                <Stat label={tr("Open jobs")} value={hr.open_jobs} note={`${hr.openings} openings`} color="#4CAF50" />
                <Stat label={tr("Requests pending")} value={pending} note="with the Internal Controller or Chairman" bars={[req.by_status.draft || 0, req.by_status.ic_review || 0, req.by_status.chairman_review || 0, req.by_status.returned || 0]} color="#FF9800" />
                {hr.employees && <Stat label={tr("Employees")} value={hr.employees.active} note={` interns ·  posts ·  left`} color="#00897B" testID="dash-employees" />}
                <Stat label={tr("Talent pool")} value={hr.talent_pool} note={`${hr.candidates.bank_only} CVs without a job`} color="#9C27B0" />
              </View>
            </View>
          )}

          <View style={s.grid}>
            <Card style={s.list}>
              <Text style={s.cap}>{tr("WAITING FOR YOU")}</Text>
              {todo.length === 0 && <Text style={[s.note, { marginTop: 10 }]}>{tr("Nothing is waiting for you.")}</Text>}
              {todo.map(t => (
                <TouchableOpacity key={tr(t.label)} style={s.todo} onPress={() => router.push(t.to as any)} testID={`todo-${t.label.split(' ')[0].toLowerCase()}`}>
                  <View style={[s.todoIcon, { backgroundColor: t.color + '22' }]}><Ionicons name={t.icon} size={18} color={t.color} /></View>
                  <Text style={s.todoTxt}>{tr(t.label)}</Text><Text style={[s.todoN, { color: t.color }]}>{t.n}</Text>
                </TouchableOpacity>
              ))}
            </Card>
            <Card style={s.list}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={s.cap}>{tr("RECENT VACANCY REQUESTS")}</Text>
                <TouchableOpacity onPress={() => router.push('/hr/vacancies' as any)}><Text style={s.link}>{tr("See all")}</Text></TouchableOpacity></View>
              {recent.length === 0 && <Text style={[s.note, { marginTop: 10 }]}>{tr("No requests yet.")}</Text>}
              {recent.map(v => (
                <TouchableOpacity key={v.vacancy_id} style={s.todo} onPress={() => router.push(`/hr/vacancies/${v.vacancy_id}` as any)}>
                  <View style={{ flex: 1 }}><Text style={s.todoTxt} numberOfLines={1}>{v.title}</Text><Text style={s.note}>{v.job_code} · {v.department}</Text></View>
                  <Text style={[s.pill, { color: STATUS_COLOR[v.status], backgroundColor: (STATUS_COLOR[v.status] || '#999') + '22' }]}>{STATUS_LABEL[v.status]}</Text>
                </TouchableOpacity>
              ))}
            </Card>
          </View>
        </>)}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 80, maxWidth: 1180, width: '100%', alignSelf: 'center' },
  hi: { fontSize: 24, fontWeight: '800', color: INK }, sub: { color: MUTED, marginTop: 3, marginBottom: 16 }, err: { color: '#C62828', fontWeight: '600', marginBottom: 10 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 14, marginBottom: 14, alignItems: 'stretch' },
  ringCard: { flexGrow: 1, flexBasis: 230, minWidth: 220 }, bigCard: { flexGrow: 2, flexBasis: 380, minWidth: 280 },
  cap: { fontSize: 11.5, fontWeight: '800', color: INK, letterSpacing: 0.8 }, note: { fontSize: 12, color: MUTED, marginTop: 4, lineHeight: 17 },
  big: { fontSize: 40, fontWeight: '800', color: INK },
  bigFoot: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: '#f0e6e9', flexWrap: 'wrap', gap: 10 },
  footLbl: { fontSize: 11.5, color: MUTED, fontWeight: '700', letterSpacing: 0.6 }, footVal: { fontSize: 17, fontWeight: '800', color: INK, marginTop: 2 },
  pipeline: { flexGrow: 1, flexBasis: 320, minWidth: 260 }, statGrid: { flexGrow: 2, flexBasis: 380, minWidth: 280, flexDirection: 'row', flexWrap: 'wrap', gap: 14 },
  list: { flexGrow: 1, flexBasis: 320, minWidth: 260 },
  todo: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#f4ecee' },
  todoIcon: { width: 32, height: 32, borderRadius: 9, alignItems: 'center', justifyContent: 'center' }, todoTxt: { flex: 1, color: INK, fontSize: 14, fontWeight: '600' }, todoN: { fontSize: 18, fontWeight: '800' },
  pill: { fontSize: 11.5, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, overflow: 'hidden' }, link: { paddingVertical: 8, color: ROSE, fontWeight: '700', fontSize: 12 },
});
