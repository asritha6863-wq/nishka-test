import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView, ActivityIndicator } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { Colors } from '../../../constants/Colors';
import { BackButton } from '../../../components/BackButton';
import { hrApi, recruitApi, errText } from '../../../services/hrApi';
import { showAlert } from '../../../utils/dialog';
import { tr } from '../../../i18n';

const csv = (s: string) => s.split(',').map(x => x.trim()).filter(Boolean);

/** New request, or edit when ?id=... (only drafts and returned requests can be edited). */
export default function VacancyForm() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const [depts, setDepts] = useState<string[]>([]);
  const [f, setF] = useState<any>({ department: '', title: '', headcount: '1', reason: 'new', replacing_name: '', needed_by: '', manager_level: false, job_description: '',
    education: '', experience: '', technical_skills: '', soft_skills: '', languages: '', min_years: '0' });
  const [code, setCode] = useState('');
  const [tpls, setTpls] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const set = (k: string, v: string) => setF((p: any) => ({ ...p, [k]: v }));

  useEffect(() => {
    (async () => {
      try {
        const d = await hrApi.myDepartments();
        setDepts(d);
        if (!id) recruitApi.templates().then(setTpls).catch(() => {});
        if (id) {
          const v = await hrApi.vacancy(String(id));
          setCode(v.job_code);
          const r = v.requirements || {};
          setF({ department: v.department, title: v.title, headcount: String(v.headcount), reason: v.reason, replacing_name: v.replacing_name || '', needed_by: v.needed_by || '', manager_level: !!v.manager_level,
            job_description: v.job_description || '', education: r.education || '', experience: r.experience || '', technical_skills: (r.technical_skills || []).join(', '),
            soft_skills: (r.soft_skills || []).join(', '), languages: (r.languages || []).join(', '), min_years: String(r.min_years ?? 0) });
        } else if (d.length === 1) set('department', d[0]);
      } catch (e) { setErr(errText(e)); } finally { setLoading(false); }
    })();
  }, [id]);

  const useTemplate = (t: any) => {
    const r = t.requirements || {};
    setF((p: any) => ({ ...p, title: t.title, headcount: String(t.headcount), job_description: t.job_description || '', education: r.education || '', experience: r.experience || '',
      technical_skills: (r.technical_skills || []).join(', '), soft_skills: (r.soft_skills || []).join(', '), languages: (r.languages || []).join(', '), min_years: String(r.min_years ?? 0),
      department: p.department || t.department || '' }));
  };

  const body = () => ({
    department: f.department, title: f.title, headcount: parseInt(f.headcount || '1', 10) || 1, reason: f.reason,
    replacing_name: f.reason === 'replacement' ? f.replacing_name : null, needed_by: f.needed_by || null, manager_level: !!f.manager_level, job_description: f.job_description,
    requirements: { education: f.education, experience: f.experience, technical_skills: csv(f.technical_skills), soft_skills: csv(f.soft_skills),
      languages: csv(f.languages), min_years: parseFloat(f.min_years || '0') || 0 },
  });

  const save = async (submit: boolean) => {
    setBusy(true); setErr('');
    try {
      const v = id ? await hrApi.updateVacancy(String(id), body()) : await hrApi.createVacancy(body());
      if (submit) await hrApi.submitVacancy(v.vacancy_id);
      showAlert(submit ? 'Submitted' : 'Saved', submit ? `${v.job_code} is now with the Internal Controller.` : `${v.job_code} saved as a draft.`);
      router.replace(`/hr/vacancies/${v.vacancy_id}` as any);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };

  if (loading) return <HrShell><ActivityIndicator color={Colors.primary} style={{ marginTop: 60 }} /></HrShell>;

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}><BackButton /><Text style={s.title}>{id ? `Edit ${code}` : 'New vacancy request'}</Text></View>
        {!!err && <Text style={s.err}>{err}</Text>}
        {depts.length === 0 && !id && <Text style={s.err}>{tr("You do not head any department, so you cannot raise a request.")}</Text>}

        <Text style={tr(s.label)}>{tr("Department")}</Text>
        <View style={s.row}>
          {depts.map(d => (
            <TouchableOpacity key={d} disabled={!!id} style={[s.chip, f.department === d && s.chipOn]} onPress={() => set('department', d)}>
              <Text style={[s.chipTxt, f.department === d && s.chipTxtOn]}>{d}</Text>
            </TouchableOpacity>
          ))}
        </View>
        {!id && tpls.length > 0 && (<>
          <Text style={tr(s.label)}>{tr("Start from a template (optional)")}</Text>
          <View style={s.row}>{tpls.map(t => (
            <TouchableOpacity key={t.template_id} style={s.chip} onPress={() => useTemplate(t)} testID={'tpl-' + t.template_id}><Text style={s.chipTxt}>{t.title}</Text></TouchableOpacity>))}</View>
        </>)}
        <Text style={tr(s.label)}>{tr("Position title")}</Text>
        <TextInput style={s.input} value={f.title} onChangeText={v => set('title', v)} placeholder={tr("e.g. Network Engineer")} testID="vf-title" />
        <Text style={tr(s.label)}>{tr("Number of people")}</Text>
        <TextInput style={s.input} value={f.headcount} onChangeText={v => set('headcount', v.replace(/\D/g, ''))} keyboardType="number-pad" />
        <Text style={tr(s.label)}>{tr("Reason")}</Text>
        <View style={s.row}>
          {[['new', 'New post'], ['replacement', 'Replacement']].map(([k, l]) => (
            <TouchableOpacity key={k} style={[s.chip, f.reason === k && s.chipOn]} onPress={() => set('reason', k)}>
              <Text style={[s.chipTxt, f.reason === k && s.chipTxtOn]}>{tr(l)}</Text>
            </TouchableOpacity>
          ))}
        </View>
        {f.reason === 'replacement' && (<>
          <Text style={tr(s.label)}>{tr("Name of the person leaving")}</Text>
          <TextInput style={s.input} value={f.replacing_name} onChangeText={v => set('replacing_name', v)} />
        </>)}
        <Text style={tr(s.label)}>{tr("Needed by (YYYY-MM-DD)")}</Text>
        <TextInput style={s.input} value={f.needed_by} onChangeText={v => set('needed_by', v)} placeholder="2026-12-31" />

        <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 14 }} onPress={() => setF((p: any) => ({ ...p, manager_level: !p.manager_level }))} testID="vf-manager">
          <View style={{ width: 22, height: 22, borderRadius: 5, borderWidth: 1.5, borderColor: Colors.primary, alignItems: 'center', justifyContent: 'center', backgroundColor: f.manager_level ? Colors.primary : '#fff' }}>{f.manager_level && <Text style={{ color: '#fff', fontWeight: '800' }}>✓</Text>}</View>
          <Text style={{ flex: 1, color: Colors.textPrimary }}>{tr("Manager-level post (the Managing Director also interviews)")}</Text>
        </TouchableOpacity>

        <Text style={s.section}>{tr("Job description")}</Text>
        <TextInput style={[s.input, s.area]} value={f.job_description} onChangeText={v => set('job_description', v)} multiline
          placeholder={tr("What will this person do? (needed to submit, at least 10 characters)")} testID="vf-desc" />
        <Text style={tr(s.label)}>{tr("Education")}</Text>
        <TextInput style={s.input} value={f.education} onChangeText={v => set('education', v)} />
        <Text style={tr(s.label)}>{tr("Experience")}</Text>
        <TextInput style={s.input} value={f.experience} onChangeText={v => set('experience', v)} />
        <Text style={tr(s.label)}>{tr("Technical skills (comma separated)")}</Text>
        <TextInput style={s.input} value={f.technical_skills} onChangeText={v => set('technical_skills', v)} />
        <Text style={tr(s.label)}>{tr("Soft skills (comma separated)")}</Text>
        <TextInput style={s.input} value={f.soft_skills} onChangeText={v => set('soft_skills', v)} />
        <Text style={tr(s.label)}>{tr("Languages (comma separated)")}</Text>
        <TextInput style={s.input} value={f.languages} onChangeText={v => set('languages', v)} />
        <Text style={tr(s.label)}>{tr("Minimum years of experience")}</Text>
        <TextInput style={s.input} value={f.min_years} onChangeText={v => set('min_years', v.replace(/[^0-9.]/g, ''))} keyboardType="decimal-pad" />

        <View style={s.actions}>
          <TouchableOpacity style={[s.btn, s.btnGhost]} disabled={busy} onPress={() => save(false)} testID="vf-save"><Text style={s.btnGhostTxt}>{tr("Save draft")}</Text></TouchableOpacity>
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={() => save(true)} testID="vf-submit"><Text style={s.btnTxt}>{busy ? 'Please wait…' : 'Submit'}</Text></TouchableOpacity>
        </View>
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 100, maxWidth: 720, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  label: { fontSize: 13, color: Colors.textSecondary, marginTop: 12, marginBottom: 4 },
  section: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginTop: 22 },
  input: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10, fontSize: 15, color: Colors.textPrimary },
  area: { minHeight: 130, textAlignVertical: 'top' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' },
  chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipTxt: { color: Colors.textPrimary }, chipTxtOn: { color: '#fff', fontWeight: '600' },
  err: { color: Colors.error, marginVertical: 8, fontWeight: '600' },
  actions: { flexDirection: 'row', gap: 10, marginTop: 24 },
  btn: { flex: 1, backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 14, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 15 },
  btnGhost: { backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.primary },
  btnGhostTxt: { color: Colors.primary, fontWeight: '700', fontSize: 15 },
});
