import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useRouter, useFocusEffect } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { openAuthedUrl } from '../../../services/api';
import { recruitApi, errText, STAGE_COLOR, STAGE_LABEL } from '../../../services/hrApi';
import { CandidatePipeline } from '../../../components/hr/CandidatePipeline';
import { tr } from '../../../i18n';

const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleString('en-GB', { timeZone: 'Asia/Dubai', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
const ACTION: Record<string, string> = { applied: 'Applied', uploaded: 'CV uploaded', edited: 'Details edited', cv_downloaded: 'CV downloaded', talent_pool_on: 'Added to talent pool',
  talent_pool_off: 'Removed from talent pool', added_from_talent_pool: 'Added from talent pool', 'stage:applied': 'Moved to Applied', 'stage:shortlisted': 'Shortlisted', 'stage:rejected': 'Rejected' };

export default function CandidatePage() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [c, setC] = useState<any>(null);
  const [note, setNote] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => { try { setErr(''); setC(await recruitApi.candidate(String(id))); } catch (e) { setErr(errText(e)); } }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const run = async (fn: () => Promise<any>) => { setBusy(true); setErr(''); try { await fn(); setNote(''); await load(); } catch (e) { setErr(errText(e)); } finally { setBusy(false); } };

  if (!c) return <HrShell><View style={s.header}><BackButton /></View>{err ? <Text style={s.err}>{err}</Text> : <ActivityIndicator color={Colors.primary} style={{ marginTop: 60 }} />}</HrShell>;
  const sc = c.score;
  const early = ['applied', 'shortlisted', 'rejected'].includes(c.stage);
  const to = (stage: string, needNote = false) => () => {
    if (needNote && note.trim().length < 3) { setErr('Write a note saying why.'); return; }
    run(() => recruitApi.setStage(c.candidate_id, stage, note.trim() || undefined));
  };

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}><BackButton />
          <View style={{ flex: 1 }}><Text style={s.title}>{c.full_name}</Text><Text style={s.sub}>{c.email}{c.phone ? ` · ${c.phone}` : ''}</Text></View>
          <View style={[s.badge, { backgroundColor: (STAGE_COLOR[c.stage] || '#999') + '22' }]}><Text style={[s.badgeTxt, { color: STAGE_COLOR[c.stage] }]}>{STAGE_LABEL[c.stage] || c.stage}</Text></View></View>
        {!!err && <Text style={s.err}>{err}</Text>}

        <View style={s.card}>
          <Row k="Job" v={c.job_title ? `${c.job_code} · ${c.job_title}` : 'CV bank (no job)'} /><Row k="Source" v={String(c.source).replace(/_/g, ' ')} />
          <Row k="Talent pool" v={c.in_talent_pool ? 'Yes' : 'No'} /><Row k="CV file" v={`${c.cv?.filename} (${Math.round((c.cv?.size || 0) / 1024)} KB)`} />
          <View style={s.actions}>
            <TouchableOpacity style={s.btn} onPress={() => openAuthedUrl(recruitApi.cvUrl(c.candidate_id))} testID="cv-open"><Text style={s.btnTxt}>{tr("Open CV")}</Text></TouchableOpacity>
            {c.job_id && <TouchableOpacity style={[s.btn, s.ghost]} onPress={() => router.push(`/hr/jobs/${c.job_id}` as any)}><Text style={s.ghostTxt}>{tr("See job ranking")}</Text></TouchableOpacity>}
          </View>
        </View>

        {sc ? (<><Text style={s.section}>{tr("CV score:")} {sc.total} / 100</Text>
          <View style={s.card}>
            {(['skills', 'experience', 'projects', 'education'] as const).map(k => (
              <View key={k} style={s.bar}><Text style={s.barLbl}>{k[0].toUpperCase() + k.slice(1)}</Text>
                <View style={s.track}><View style={[s.fill, { width: `${Math.min(100, (sc[k] / (sc.weights[k] || 1)) * 100)}%` }]} /></View>
                <Text style={s.barVal}>{sc[k]} / {sc.weights[k]}</Text></View>
            ))}
            <Text style={s.sub}>{tr("Skills found:")} {(sc.details?.skills?.found || []).join(', ') || 'none'}{'\n'}Missing: {(sc.details?.skills?.wanted || []).filter((x: string) => !(sc.details?.skills?.found || []).includes(x)).join(', ') || 'none'}</Text>
            <Text style={s.sub}>{tr("Experience found:")} {sc.details?.experience?.years_found} years (needed {sc.details?.experience?.years_needed}) · Education: {sc.details?.education?.cv_level || 'not found'}</Text>
          </View></>) : <Text style={tr(s.hint)}>{tr("This CV is not linked to a job, so it has no score yet. It is scored when it is matched with a job.")}</Text>}

        <View style={s.panel}>
          <Text style={s.panelTitle}>{tr("Decision")}</Text>
          {early ? (<>
            <TextInput style={[s.input, { minHeight: 56 }]} multiline placeholder={tr("Note (required to reject)")} value={note} onChangeText={setNote} testID="cand-note" />
            <View style={s.actions}>
              {c.stage !== 'shortlisted' && c.stage !== 'rejected' && <TouchableOpacity style={s.btn} disabled={busy} onPress={to('shortlisted')} testID="cand-shortlist"><Text style={s.btnTxt}>{tr("Shortlist")}</Text></TouchableOpacity>}
              {c.stage === 'shortlisted' && <TouchableOpacity style={[s.btn, s.ghost]} disabled={busy} onPress={to('applied')}><Text style={s.ghostTxt}>{tr("Back to Applied")}</Text></TouchableOpacity>}
              {c.stage !== 'rejected' && <TouchableOpacity style={[s.btn, s.danger]} disabled={busy} onPress={to('rejected', true)} testID="cand-reject"><Text style={s.btnTxt}>{tr("Reject")}</Text></TouchableOpacity>}
              {c.stage === 'rejected' && <TouchableOpacity style={[s.btn, s.ghost]} disabled={busy} onPress={to('applied')}><Text style={s.ghostTxt}>{tr("Reconsider")}</Text></TouchableOpacity>}
            </View></>) : <Text style={tr(s.hint)}>{tr("This candidate is in the interview process.")}</Text>}
          <TouchableOpacity style={[s.btn, s.ghost, { marginTop: 8 }]} disabled={busy} onPress={() => run(() => recruitApi.setPool(c.candidate_id, !c.in_talent_pool, note.trim() || undefined))} testID="cand-pool">
            <Text style={s.ghostTxt}>{c.in_talent_pool ? 'Remove from talent pool' : 'Keep in talent pool'}</Text></TouchableOpacity>
        </View>

        <CandidatePipeline c={c} reload={load} />

        <Text style={s.section}>{tr("CV text (first part)")}</Text>
        <View style={s.card}><Text style={s.mono}>{c.cv_excerpt || '(no readable text: this CV may be a scan)'}</Text></View>

        <Text style={s.section}>{tr("History")}</Text>
        <View style={s.card}>
          {(c.history || []).slice().reverse().map((h: any, i: number) => (
            <View key={i} style={s.hist}><Text style={s.histTop}>{ACTION[h.action] || h.action} · {h.by_name}</Text><Text style={s.sub}>{fmt(h.at)}</Text>{!!h.note && <Text style={s.body}>{h.note}</Text>}</View>
          ))}
        </View>
      </ScrollView>
    </HrShell>
  );
}

const Row = ({ k, v }: { k: string; v: string }) => (<View style={s.row}><Text style={s.k}>{k}</Text><Text style={s.v}>{v}</Text></View>);

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background }, scroll: { padding: 16, paddingBottom: 100, maxWidth: 780, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 12 }, title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2, lineHeight: 18 },
  badge: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10 }, badgeTxt: { fontSize: 11.5, fontWeight: '700' },
  card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: Colors.border, gap: 4 }, section: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, marginTop: 18, marginBottom: 6 },
  row: { flexDirection: 'row', gap: 8, paddingVertical: 3 }, k: { width: 100, color: Colors.textSecondary, fontSize: 13 }, v: { flex: 1, color: Colors.textPrimary, fontSize: 14 },
  bar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginVertical: 3 }, barLbl: { width: 78, fontSize: 13, color: Colors.textPrimary }, track: { flex: 1, height: 8, borderRadius: 4, backgroundColor: '#f0e6e8' }, fill: { height: 8, borderRadius: 4, backgroundColor: Colors.primary }, barVal: { width: 62, textAlign: 'right', fontSize: 12, color: Colors.textSecondary },
  panel: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 2, borderColor: Colors.primaryLight, marginTop: 16, gap: 8 }, panelTitle: { fontSize: 15, fontWeight: '700', color: Colors.primary },
  input: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, fontSize: 15, color: Colors.textPrimary },
  actions: { flexDirection: 'row', gap: 8, flexWrap: 'wrap', marginTop: 8 }, btn: { flexGrow: 1, backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '700' },
  ghost: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary }, ghostTxt: { color: Colors.primary, fontWeight: '700' }, danger: { backgroundColor: '#C62828' },
  hist: { paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#f0e6e8' }, histTop: { fontWeight: '600', color: Colors.textPrimary }, body: { color: Colors.textPrimary, marginTop: 2 },
  mono: { color: Colors.textPrimary, fontSize: 12, lineHeight: 18 }, hint: { color: Colors.textSecondary, fontSize: 13, marginTop: 10 }, err: { color: Colors.error, fontWeight: '600', marginBottom: 8 },
});
