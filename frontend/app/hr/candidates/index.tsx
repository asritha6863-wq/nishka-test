import React, { useCallback, useRef, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator, Platform } from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { recruitApi, errText, STAGE_COLOR, STAGE_LABEL } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const STAGES = ['all', 'applied', 'shortlisted', 'invited', 'interviewing', 'offered', 'on_hold', 'joined', 'rejected', 'withdrawn'];

export default function Candidates() {
  const router = useRouter();
  const { job_id, upload_job, q: urlQ } = useLocalSearchParams<{ job_id?: string; upload_job?: string; q?: string }>();
  const targetJob = (upload_job || job_id || '') as string;
  const [stage, setStage] = useState('all');
  const [q, setQ] = useState(String(urlQ || ''));
  const [minScore, setMinScore] = useState('');
  const [data, setData] = useState<any>({ items: [], total: 0, counts: {} });
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<any>(null);
  const [pool, setPool] = useState(false);
  const inputRef = useRef<any>(null);
  const sent = useRef<Record<string, { file: any; name: string }>>({});     // the files of the last upload, so one can be sent again with a typed name / email
  const [typed, setTyped] = useState<Record<string, { full_name: string; email: string }>>({});

  const load = useCallback(async (p = 1, st = stage, query = q, ms = minScore) => {
    try {
      setErr('');
      const params: any = { page: p, page_size: 20, sort: 'score' };
      if (job_id) params.job_id = job_id;
      if (st !== 'all') params.stage = st;
      if (query.trim()) params.q = query.trim();
      if (ms) params.min_score = parseFloat(ms);
      setData(await recruitApi.candidates(params)); setPage(p);
    } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
  }, [job_id, stage, q, minScore]);
  useFocusEffect(useCallback(() => { load(1); }, [load]));

  const send = async (files: { file: any; name: string }[]) => {
    if (!files.length) return;
    setBusy(true); setErr(''); setResults(null); setTyped({});
    sent.current = Object.fromEntries(files.map(f => [f.name, f]));
    try {
      const fd = new FormData();
      files.forEach(f => (Platform.OS === 'web' ? fd.append('files', f.file, f.name) : fd.append('files', f.file as any)));
      if (targetJob) fd.append('job_id', targetJob);
      if (pool) fd.append('talent_pool', 'true');
      setResults(await recruitApi.upload(fd)); await load(1);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  // a CV with no readable name or email: HR types them and only that file is sent again
  const addTyped = async (r: any) => {
    const f = sent.current[r.file]; const v = typed[r.file] || { full_name: r.full_name || '', email: '' };
    if (!f) { setErr('Choose the file again to add it.'); return; }
    setBusy(true); setErr('');
    try {
      const fd = new FormData();
      if (Platform.OS === 'web') fd.append('files', f.file, f.name); else fd.append('files', f.file as any);
      fd.append('entries', JSON.stringify({ [r.file]: { full_name: v.full_name.trim(), email: v.email.trim() } }));
      if (targetJob) fd.append('job_id', targetJob);
      if (pool) fd.append('talent_pool', 'true');
      const out = await recruitApi.upload(fd);
      const row = out.results[0];
      setResults((cur: any) => {
        const list = cur.results.map((x: any) => (x.file === r.file ? row : x));
        return { ...cur, results: list, created: list.filter((x: any) => x.status === 'created').length, failed: list.filter((x: any) => x.status === 'failed').length, duplicates: list.filter((x: any) => x.status === 'duplicate').length };
      });
      await load(1);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const setField = (file: string, k: 'full_name' | 'email', val: string, base?: string) => setTyped(cur => ({ ...cur, [file]: { full_name: cur[file]?.full_name ?? base ?? '', email: cur[file]?.email ?? '', [k]: val } }));
  const pick = async () => {
    if (Platform.OS === 'web') { inputRef.current?.click(); return; }
    const r = await DocumentPicker.getDocumentAsync({ multiple: true, copyToCacheDirectory: true,
      type: ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'] });
    if (r.canceled) return;
    send(r.assets.map(a => ({ file: { uri: a.uri, name: a.name, type: a.mimeType || 'application/octet-stream' }, name: a.name })));
  };
  const pages = Math.max(1, Math.ceil((data.total || 0) / 20));

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}><BackButton /><Text style={s.title}>{tr("Candidates")}</Text>
          <TouchableOpacity style={s.btn} onPress={pick} disabled={busy} testID="cand-upload"><Text style={s.btnTxt}>{busy ? 'Uploading…' : 'Upload CVs'}</Text></TouchableOpacity></View>
        {Platform.OS === 'web' && React.createElement('input', { ref: inputRef, type: 'file', multiple: true, accept: '.pdf,.docx', style: { display: 'none' }, 'data-testid': 'cand-file-input',
          onChange: (ev: any) => { const fl = Array.from(ev.target.files || []) as File[]; ev.target.value = ''; send(fl.map(f => ({ file: f, name: f.name }))); } })}
        <Text style={tr(s.hint)}>{targetJob ? 'New CVs go to this job.' : 'New CVs go to the CV bank (no job).'} Up to 30 files, PDF or DOCX, 5 MB each. Name and email are read from the CV. If one is missing, you can type it after the upload.</Text>
        <TouchableOpacity onPress={() => setPool(!pool)} style={s.row}><View style={[s.box, pool && s.boxOn]}>{pool && <Text style={{ color: '#fff' }}>✓</Text>}</View><Text style={tr(s.hint)}>{tr("Also keep them in the talent pool")}</Text></TouchableOpacity>

        {!!err && <Text style={s.err}>{err}</Text>}
        {results && (
          <View style={s.res} testID="upload-results">
            <Text style={s.resTitle}>{results.created} added · {results.duplicates} already there · {results.failed} failed</Text>
            {results.results.map((r: any, i: number) => (
              <View key={i}>
                <Text style={[s.resLine, r.status === 'failed' && { color: Colors.error }]}>{r.status === 'created' ? '✓' : r.status === 'duplicate' ? '=' : '✗'} {r.file}{r.full_name ? ` → ${r.full_name}` : ''}{r.email && r.status === 'created' ? ` · ${r.email}` : ''}{r.reason ? ` (${r.reason})` : ''}</Text>
                {r.status === 'failed' && !!r.needs && (
                  <View style={s.manual} testID={`manual-${i}`}>
                    <TextInput style={s.mInput} placeholder="Full name" value={typed[r.file]?.full_name ?? r.full_name ?? ''} onChangeText={v => setField(r.file, 'full_name', v, r.full_name)} testID={`manual-name-${i}`} />
                    <TextInput style={s.mInput} placeholder="Email address" autoCapitalize="none" keyboardType="email-address" value={typed[r.file]?.email ?? ''} onChangeText={v => setField(r.file, 'email', v, r.full_name)} testID={`manual-email-${i}`} />
                    {(r.emails_found || []).length > 0 && (
                      <View style={s.mChips}>{(r.emails_found as string[]).map(e => (
                        <TouchableOpacity key={e} style={s.mChip} onPress={() => setField(r.file, 'email', e, r.full_name)}><Text style={s.mChipTxt}>{e}</Text></TouchableOpacity>))}</View>)}
                    <TouchableOpacity style={[s.btn, busy && { opacity: 0.5 }]} disabled={busy} onPress={() => addTyped(r)} testID={`manual-add-${i}`}><Text style={s.btnTxt}>Add this candidate</Text></TouchableOpacity>
                  </View>)}
              </View>
            ))}
          </View>
        )}

        <TextInput style={s.search} placeholder={tr("Search name, email, job")} value={q} onChangeText={setQ} onSubmitEditing={() => load(1)} returnKeyType="search" testID="cand-search" />
        <View style={s.row}><Text style={tr(s.hint)}>{tr("Minimum score")}</Text><TextInput style={s.min} keyboardType="number-pad" value={minScore} onChangeText={t => setMinScore(t.replace(/\D/g, ''))} onSubmitEditing={() => load(1)} /></View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 10 }}>
          {STAGES.map(st => {
            const n = st === 'all' ? Object.values<number>(data.counts || {}).reduce((a, b) => a + b, 0) : (data.counts || {})[st] || 0;
            return <TouchableOpacity key={st} style={[s.chip, stage === st && s.chipOn]} onPress={() => { setStage(st); load(1, st); }} testID={`cand-tab-${st}`}>
              <Text style={[s.chipTxt, stage === st && { color: '#fff' }]}>{st === 'all' ? 'All' : STAGE_LABEL[st]}{n ? ` (${n})` : ''}</Text></TouchableOpacity>;
          })}
        </ScrollView>

        {loading && <ActivityIndicator color={Colors.primary} />}
        {!loading && data.items.length === 0 && <Text style={tr(s.empty)}>{tr("No candidates found.")}</Text>}
        {data.items.map((c: any) => (
          <TouchableOpacity key={c.candidate_id} style={s.card} onPress={() => router.push(`/hr/candidates/${c.candidate_id}` as any)} testID={`cand-${c.candidate_id}`}>
            <View style={{ flex: 1 }}><Text style={s.name}>{c.full_name}</Text><Text style={s.sub}>{c.email}</Text>
              <Text style={s.sub}>{c.job_title ? `${c.job_code} · ${c.job_title}` : 'CV bank (no job)'}{c.in_talent_pool ? ' · talent pool' : ''}</Text></View>
            <View style={{ alignItems: 'flex-end' }}><Text style={s.score}>{c.score ? c.score.total : '—'}</Text><Text style={[s.stage, { color: STAGE_COLOR[c.stage] }]}>{STAGE_LABEL[c.stage] || c.stage}</Text></View>
          </TouchableOpacity>
        ))}
        {pages > 1 && <View style={s.pager}>
          <TouchableOpacity disabled={page <= 1} onPress={() => load(page - 1)}><Text style={[s.pg, page <= 1 && { opacity: 0.3 }]}>{tr("‹ Previous")}</Text></TouchableOpacity>
          <Text style={s.sub}>{tr("Page")} {page} of {pages}</Text>
          <TouchableOpacity disabled={page >= pages} onPress={() => load(page + 1)}><Text style={[s.pg, page >= pages && { opacity: 0.3 }]}>{tr("Next ›")}</Text></TouchableOpacity></View>}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  manual: { backgroundColor: '#FDF3F6', borderRadius: 10, padding: 10, marginVertical: 6, gap: 8, borderWidth: 1, borderColor: Colors.border },
  mInput: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 8, padding: 10, fontSize: 14 },
  mChips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 }, mChip: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary, borderRadius: 14, paddingHorizontal: 10, paddingVertical: 4 }, mChipTxt: { color: Colors.primary, fontSize: 12 },
  container: { flex: 1, backgroundColor: Colors.background }, scroll: { padding: 16, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 10 }, title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  btn: { backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 14, paddingVertical: 9 }, btnTxt: { color: '#fff', fontWeight: '700' },
  hint: { color: Colors.textSecondary, fontSize: 12, lineHeight: 17 }, row: { flexDirection: 'row', alignItems: 'center', gap: 8, marginVertical: 6 },
  box: { width: 20, height: 20, borderRadius: 4, borderWidth: 1.5, borderColor: Colors.primary, alignItems: 'center', justifyContent: 'center' }, boxOn: { backgroundColor: Colors.primary },
  search: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, marginTop: 10 },
  min: { width: 70, backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 6, textAlign: 'center' },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff', marginRight: 8 }, chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary }, chipTxt: { color: Colors.textPrimary, fontSize: 13 },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border, gap: 10 },
  name: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  score: { fontSize: 20, fontWeight: '800', color: Colors.textPrimary }, stage: { fontSize: 11.5, fontWeight: '700' },
  res: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: Colors.border, marginTop: 10 }, resTitle: { fontWeight: '700', color: Colors.textPrimary, marginBottom: 6 }, resLine: { fontSize: 12, color: Colors.textPrimary, marginTop: 2 },
  pager: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 10 }, pg: { color: Colors.primary, fontWeight: '600' },
  err: { color: Colors.error, fontWeight: '600', marginVertical: 8 }, empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 24 },
});
