import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet } from 'react-native';
import { useRouter } from 'expo-router';
import { BackButton } from '../../../components/BackButton';
import { HrShell } from '../../../components/hr/HrShell';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { peopleApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';
import { EMPLOYEE_KINDS } from '../../../components/hr/employeeKinds';

const FIELDS: [string, string, string?][] = [['full_name', 'Full name'], ['email', 'Email'], ['designation', 'Designation'], ['joining_date', 'Joining date (YYYY-MM-DD)'], ['phone', 'Phone'],
  ['nationality', 'Nationality'], ['date_of_birth', 'Date of birth (YYYY-MM-DD)'], ['passport_number', 'Passport number'], ['passport_expiry', 'Passport expiry (YYYY-MM-DD)']];

export default function NewEmployee() {
  const router = useRouter();
  const [meta, setMeta] = useState<any>({ departments: [], visa_statuses: [] });
  const [f, setF] = useState<any>({ kind: 'employee', department: '', visa_status: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { peopleApi.meta().then(setMeta).catch(e => setErr(errText(e))); }, []);
  const set = (k: string, v: string) => setF((p: any) => ({ ...p, [k]: v }));
  const save = async () => {
    setBusy(true); setErr('');
    try {
      const body: any = {};
      Object.entries(f).forEach(([k, v]) => { if (v !== '' && v != null) body[k] = v; });
      const e = await peopleApi.create(body);
      router.replace(`/hr/employees/${e.employee_code}` as any);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.head}><BackButton /><Text style={s.h1}>{tr("Add a person to the register")}</Text></View>
        <Card>
          {!!err && <Text style={s.err} testID="emp-error">{err}</Text>}
          <Text style={tr(s.label)}>{tr("Category")}</Text>
          <View style={s.row}>{EMPLOYEE_KINDS.map(k => <TouchableOpacity key={k.key} style={[s.chip, f.kind === k.key && s.chipOn]} onPress={() => set('kind', k.key)} testID={`ne-kind-${k.key}`}><Text style={[s.chipTxt, f.kind === k.key && { color: '#fff' }]}>{tr(k.label)}</Text></TouchableOpacity>)}</View>
          <Text style={tr(s.label)}>{tr("Department")}</Text>
          <View style={s.row}>{meta.departments.map((d: string) => <TouchableOpacity key={d} style={[s.chip, f.department === d && s.chipOn]} onPress={() => set('department', d)} testID={`dep-${d}`}><Text style={[s.chipTxt, f.department === d && { color: '#fff' }]}>{d}</Text></TouchableOpacity>)}</View>
          {FIELDS.map(([k, l]) => (<View key={k}><Text style={tr(s.label)}>{tr(l)}</Text><TextInput style={s.in} value={f[k] || ''} onChangeText={v => set(k, v)} autoCapitalize={k === 'email' ? 'none' : 'sentences'} testID={`ne-${k}`} /></View>))}
          <Text style={tr(s.label)}>{tr("Visa status")}</Text>
          <View style={s.row}>{meta.visa_statuses.map((v: string) => <TouchableOpacity key={v} style={[s.chip, f.visa_status === v && s.chipOn]} onPress={() => set('visa_status', f.visa_status === v ? '' : v)}><Text style={[s.chipTxt, f.visa_status === v && { color: '#fff' }]}>{v}</Text></TouchableOpacity>)}</View>
          <Text style={tr(s.label)}>{tr("Notes")}</Text>
          <TextInput style={[s.in, { minHeight: 70, textAlignVertical: 'top' }]} multiline value={f.notes || ''} onChangeText={v => set('notes', v)} />
          <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={save} testID="emp-save"><Text style={s.btnTxt}>{busy ? 'Saving…' : 'Add to the register'}</Text></TouchableOpacity>
          <Text style={s.note}>{tr("The code is given automatically by category, for example")} {EMPLOYEE_KINDS.find(k => k.key === f.kind)?.prefix || 'NJ-'}001.</Text>
        </Card>
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 720, width: '100%', alignSelf: 'center' }, head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 }, h1: { fontSize: 22, fontWeight: '800', color: INK },
  label: { fontSize: 12, color: MUTED, marginTop: 14, marginBottom: 5 }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, fontSize: 15, color: INK, backgroundColor: '#fff' },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 }, chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 13, paddingVertical: 7, borderRadius: 16, borderWidth: 1, borderColor: '#e6dcdf' }, chipOn: { backgroundColor: ROSE, borderColor: ROSE }, chipTxt: { color: INK, textTransform: 'capitalize', fontSize: 13 },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 14, alignItems: 'center', marginTop: 20 }, btnTxt: { color: '#fff', fontWeight: '800' }, note: { color: MUTED, fontSize: 12, marginTop: 10 }, err: { color: '#C62828', fontWeight: '700', marginBottom: 6 },
});
