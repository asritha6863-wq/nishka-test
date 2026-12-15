import React, { useCallback, useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, ScrollView, StyleSheet, SafeAreaView } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { HrShell } from '../../components/hr/HrShell';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { hrApi, errText } from '../../services/hrApi';
import { showAlert } from '../../utils/dialog';
import { tr } from '../../i18n';

/** Admin only: who is the Internal Controller / Recruiter / Finance Director. */
export default function HrRoles() {
  const [people, setPeople] = useState<any[]>([]);
  const [avail, setAvail] = useState<{ key: string; label: string }[]>([]);
  const [eid, setEid] = useState('');
  const [sel, setSel] = useState<string[]>([]);
  const [err, setErr] = useState('');
  const load = useCallback(async () => {
    try { setErr(''); const d = await hrApi.accessList(); setPeople(d.people); setAvail(d.available); } catch (e) { setErr(errText(e)); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const toggle = (k: string) => setSel(p => (p.includes(k) ? p.filter(x => x !== k) : [...p, k]));
  const save = async (id: string, roles: string[]) => {
    try { setErr(''); await hrApi.accessSet(id.trim(), roles); showAlert('Saved', `HR roles updated for ${id}.`); setEid(''); setSel([]); load(); } catch (e) { setErr(errText(e)); }
  };
  return (
    <HrShell>
      <ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled">
        <View style={s.header}><BackButton /><Text style={s.title}>{tr("HR roles")}</Text></View>
        {!!err && <Text style={s.err}>{err}</Text>}
        <View style={s.card}>
          <Text style={s.h}>{tr("Give or change roles")}</Text>
          <TextInput style={s.input} placeholder={tr("Employee ID")} value={eid} onChangeText={setEid} autoCapitalize="none" testID="hra-eid" />
          <View style={s.row}>
            {avail.map(a => (
              <TouchableOpacity key={a.key} style={[s.chip, sel.includes(a.key) && s.chipOn]} onPress={() => toggle(a.key)}>
                <Text style={[s.chipTxt, sel.includes(a.key) && { color: '#fff' }]}>{tr(a.label)}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <TouchableOpacity style={s.btn} onPress={() => (eid.trim() ? save(eid, sel) : setErr('Enter the employee ID.'))} testID="hra-save"><Text style={s.btnTxt}>{tr("Save")}</Text></TouchableOpacity>
        </View>
        <Text style={s.h2}>{tr("People who hold an HR role")}</Text>
        {people.length === 0 && <Text style={tr(s.empty)}>{tr("Nobody yet.")}</Text>}
        {people.map(p => (
          <View key={p.employee_id} style={s.person}>
            <View style={{ flex: 1 }}>
              <Text style={s.name}>{p.name} · {p.employee_id}</Text>
              <Text style={s.sub}>{p.department || '-'} · {(p.hr_roles || []).map((r: string) => avail.find(a => a.key === r)?.label || r).join(', ')}</Text>
            </View>
            <TouchableOpacity onPress={() => { setEid(p.employee_id); setSel(p.hr_roles || []); }}><Text style={s.edit}>{tr("Edit")}</Text></TouchableOpacity>
          </View>
        ))}
      </ScrollView>
    </HrShell>
  );
}

const s = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scroll: { padding: 16, paddingBottom: 80, maxWidth: 720, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, borderWidth: 1, borderColor: Colors.border, gap: 10 },
  h: { fontWeight: '700', color: Colors.textPrimary }, h2: { fontWeight: '700', color: Colors.textPrimary, marginTop: 20, marginBottom: 8 },
  input: { backgroundColor: '#fff', borderRadius: 8, borderWidth: 1, borderColor: Colors.border, padding: 10 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 8, borderRadius: 16, borderWidth: 1, borderColor: Colors.border }, chipOn: { backgroundColor: Colors.primary, borderColor: Colors.primary }, chipTxt: { color: Colors.textPrimary },
  btn: { backgroundColor: Colors.primary, borderRadius: 10, paddingVertical: 12, alignItems: 'center' }, btnTxt: { color: '#fff', fontWeight: '700' },
  person: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  name: { fontWeight: '600', color: Colors.textPrimary }, sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 }, edit: { color: Colors.primary, fontWeight: '700' },
  err: { color: Colors.error, marginBottom: 8, fontWeight: '600' }, empty: { color: Colors.textSecondary },
});
