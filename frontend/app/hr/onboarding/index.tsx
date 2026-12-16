import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, ActivityIndicator } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { HrShell } from '../../../components/hr/HrShell';
import { OnboardingFile } from '../../../components/hr/OnboardingFile';
import { Card, INK, MUTED, ROSE } from '../../../components/hr/charts';
import { onboardingApi, hrApi, errText } from '../../../services/hrApi';
import { tr } from '../../../i18n';

const IND: Record<string, string> = { pending: 'In progress', submitted: 'Waiting for HR', approved: 'Approved', returned: 'Returned' };
/** HR Manager and Department Heads: the onboarding files. Everybody else: their own file. */
export default function OnboardingHome() {
  const router = useRouter();
  const [rows, setRows] = useState<any[] | null>(null);
  const [mine, setMine] = useState<any>(null);
  const [isHr, setIsHr] = useState(false);
  const [code, setCode] = useState('');
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    setErr('');
    try {
      const a = await hrApi.me(); setIsHr(!!(a.is_admin || a.is_hr_manager));
      if (a.is_admin || a.is_hr_manager || a.departments_headed.length) setRows(await onboardingApi.list()); else setRows([]);
      setMine(await onboardingApi.mine());
    } catch (e) { setErr(errText(e)); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const start = async () => { try { setErr(''); await onboardingApi.start(code.trim()); const c = code.trim().toUpperCase(); setCode(''); router.push(`/hr/onboarding/${c}` as any); } catch (e) { setErr(errText(e)); } };
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <Text style={s.h1}>{tr("Onboarding")}</Text>
        {!!err && <Text style={s.err} testID="ob-list-error">{err}</Text>}
        {!rows && !err && <ActivityIndicator color={ROSE} />}
        {mine && (<><Text style={s.h2}>{tr("My onboarding")}</Text><OnboardingFile rec={mine} reload={load} /></>)}
        {isHr && (<Card style={{ marginBottom: 12 }}><Text style={s.h2}>{tr("Start onboarding")}</Text>
          <View style={s.row}><TextInput style={[s.in, { flex: 1 }]} placeholder={tr("Employee code, e.g. EMP-0001")} autoCapitalize="characters" value={code} onChangeText={setCode} testID="ob-start-code" />
            <TouchableOpacity style={s.btn} onPress={start} testID="ob-start"><Text style={s.btnTxt}>{tr("Start")}</Text></TouchableOpacity></View></Card>)}
        {rows && rows.length > 0 && <Text style={s.h2}>{isHr ? 'All files' : 'My department'}</Text>}
        {(rows || []).map(r => (
          <TouchableOpacity key={r.employee_code} onPress={() => router.push(`/hr/onboarding/${r.employee_code}` as any)} testID={`ob-row-${r.employee_code}`}>
            <Card style={{ marginBottom: 10 }}>
              <Text style={s.name}>{r.name} <Text style={s.note}>({r.employee_code}) · {r.department}</Text></Text>
              <Text style={s.note}>{tr("Checklist")} {r.checklist_done}/{r.checklist_total} · Induction {r.induction_verified}/{r.induction_total} ({IND[r.induction_status]}) · Probation {r.probation_status || 'n/a'}{r.probation_end ? ` to ${r.probation_end}` : ''}</Text>
            </Card></TouchableOpacity>))}
        {rows && rows.length === 0 && !mine && <Text style={s.note}>{tr("Nothing here.")}</Text>}
      </ScrollView>
    </HrShell>
  );
}
const s = StyleSheet.create({
  page: { padding: 20, paddingBottom: 100, maxWidth: 820, width: '100%', alignSelf: 'center' }, h1: { fontSize: 24, fontWeight: '800', color: INK, marginBottom: 12 }, h2: { fontSize: 16, fontWeight: '800', color: INK, marginBottom: 8, marginTop: 6 },
  row: { flexDirection: 'row', gap: 10, alignItems: 'center' }, in: { borderWidth: 1, borderColor: '#e6dcdf', borderRadius: 8, padding: 10, color: INK, backgroundColor: '#fff' },
  btn: { backgroundColor: ROSE, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 18 }, btnTxt: { color: '#fff', fontWeight: '800' }, name: { fontSize: 15, fontWeight: '800', color: INK }, note: { fontSize: 12, color: MUTED, marginTop: 3, fontWeight: '400' }, err: { color: '#C62828', fontWeight: '700', marginBottom: 10 },
});
