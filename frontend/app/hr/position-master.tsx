import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { hrApi, HrAccess, recruitApi, errText } from '../../services/hrApi';
import { tr } from '../../i18n';

const csv = (s: string) => s.split(',').map(x => x.trim()).filter(Boolean);
const EMPTY = { title: '', department: '', headcount: '1', job_description: '', education: '', experience: '', technical_skills: '', soft_skills: '', languages: '', min_years: '0' };

/** Position Master: job templates. HR Manager / Admin edit them, recruiters read, department heads pick one when raising a request. */
export default function PositionMaster() {
  const [me, setMe] = useState<HrAccess | null>(null);
  const [items, setItems] = useState<any[]>([]);
  const [f, setF] = useState<any>(EMPTY);
  const [editId, setEditId] = useState('');
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState('');
  const canEdit = !!me && (me.is_admin || me.is_hr_manager);
  const load = useCallback(async () => { try { setErr(''); setItems(await recruitApi.templates({ include_inactive: true })); } catch (e) { setErr(errText(e)); } }, []);
  useFocusEffect(useCallback(() => { hrApi.me().then(setMe).catch(() => {}); load(); }, [load]));
  const set = (k: string, v: string) => setF((p: any) => ({ ...p, [k]: v }));

  const edit = (t: any) => {
    const r = t.requirements || {};
    setEditId(t.template_id); setOpen(true);
    setF({ title: t.title, department: t.department || '', headcount: String(t.headcount), job_description: t.job_description || '', education: r.education || '', experience: r.experience || '',
      technical_skills: (r.technical_skills || []).join(', '), soft_skills: (r.soft_skills || []).join(', '), languages: (r.languages || []).join(', '), min_years: String(r.min_years ?? 0) });
  };
  const save = async () => {
    try {
      setErr('');
      const body = { title: f.title, department: f.department || null, headcount: parseInt(f.headcount || '1', 10) || 1, job_description: f.job_description, education: f.education,
        experience: f.experience, technical_skills: csv(f.technical_skills), soft_skills: csv(f.soft_skills), languages: csv(f.languages), min_years: parseFloat(f.min_years || '0') || 0 };
      if (editId) await recruitApi.updateTemplate(editId, body); else await recruitApi.createTemplate(body);
      setF(EMPTY); setEditId(''); setOpen(false); load();
    } catch (e) { setErr(errText(e)); }
  };

  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}><BackButton /><Text style={s.title}>{tr("Position master")}</Text>
          {canEdit && <TouchableOpacity style={s.btn} onPress={() => { setEditId(''); setF(EMPTY); setOpen(!open); }} testID="pm-new"><Text style={s.btnTxt}>{open ? 'Close' : '+ New'}</Text></TouchableOpacity>}</View>
        <Text style={tr(s.hint)}>{tr("Ready-made job descriptions. A department head can start a vacancy request from one.")}</Text>
        {!!err && <Text style={s.err}>{err}</Text>}
        {open && canEdit && (
          <View style={s.card}>
            <Text style={s.lbl}>{tr("Position title")}</Text><TextInput style={s.in} value={f.title} onChangeText={v => set('title', v)} testID="pm-title" />
            <Text style={s.lbl}>{tr("Department (leave empty for all)")}</Text><TextInput style={s.in} value={f.department} onChangeText={v => set('department', v)} autoCapitalize="characters" />
            <Text style={s.lbl}>{tr("People usually needed")}</Text><TextInput style={s.in} value={f.headcount} onChangeText={v => set('headcount', v.replace(/\D/g, ''))} keyboardType="number-pad" />
            <Text style={s.lbl}>{tr("Job description")}</Text><TextInput style={[s.in, { minHeight: 100, textAlignVertical: 'top' }]} multiline value={f.job_description} onChangeText={v => set('job_description', v)} />
            <Text style={s.lbl}>{tr("Education")}</Text><TextInput style={s.in} value={f.education} onChangeText={v => set('education', v)} />
            <Text style={s.lbl}>{tr("Experience")}</Text><TextInput style={s.in} value={f.experience} onChangeText={v => set('experience', v)} />
            <Text style={s.lbl}>{tr("Technical skills (comma separated)")}</Text><TextInput style={s.in} value={f.technical_skills} onChangeText={v => set('technical_skills', v)} />
            <Text style={s.lbl}>{tr("Soft skills (comma separated)")}</Text><TextInput style={s.in} value={f.soft_skills} onChangeText={v => set('soft_skills', v)} />
            <Text style={s.lbl}>{tr("Languages (comma separated)")}</Text><TextInput style={s.in} value={f.languages} onChangeText={v => set('languages', v)} />
            <Text style={s.lbl}>{tr("Minimum years")}</Text><TextInput style={s.in} value={f.min_years} onChangeText={v => set('min_years', v.replace(/[^0-9.]/g, ''))} keyboardType="decimal-pad" />
            <TouchableOpacity style={[s.btn, { marginTop: 14, alignItems: 'center' }]} onPress={save} testID="pm-save"><Text style={s.btnTxt}>{editId ? 'Save changes' : 'Create template'}</Text></TouchableOpacity>
          </View>
        )}
        {items.length === 0 && <Text style={tr(s.empty)}>{tr("No templates yet.")}</Text>}
        {items.map(t => (
          <View key={t.template_id} style={[s.card, !t.active && { opacity: 0.55 }]}>
            <Text style={s.name}>{t.title}{!t.active ? '  (switched off)' : ''}</Text>
            <Text style={s.sub}>{t.department || 'All departments'} · {t.headcount} {t.headcount === 1 ? 'person' : 'people'} · {(t.requirements?.technical_skills || []).join(', ') || 'no skills listed'}</Text>
            {canEdit && <View style={s.row}>
              <TouchableOpacity onPress={() => edit(t)}><Text style={s.link}>{tr("Edit")}</Text></TouchableOpacity>
              <TouchableOpacity onPress={async () => { await recruitApi.templateActive(t.template_id, !t.active); load(); }}><Text style={s.link}>{t.active ? 'Switch off' : 'Switch on'}</Text></TouchableOpacity></View>}
          </View>
        ))}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background }, scroll: { padding: 16, paddingBottom: 100, maxWidth: 720, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 8 }, title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  btn: { backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 14, paddingVertical: 9 }, btnTxt: { color: '#fff', fontWeight: '700' },
  hint: { color: Colors.textSecondary, fontSize: 13, marginBottom: 10 }, card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: Colors.border, marginTop: 10 },
  lbl: { fontSize: 12, color: Colors.textSecondary, marginTop: 10, marginBottom: 3 }, in: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 9, fontSize: 15, color: Colors.textPrimary },
  name: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 3 }, row: { flexDirection: 'row', gap: 18, marginTop: 10 }, link: { paddingVertical: 8, color: Colors.primary, fontWeight: '700' },
  err: { color: Colors.error, fontWeight: '600' }, empty: { color: Colors.textSecondary, textAlign: 'center', marginTop: 24 },
});
