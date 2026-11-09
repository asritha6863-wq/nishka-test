import React, { useEffect, useState } from 'react';
import { Alert, Modal, Platform, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

// pt.481 — "Delegate while away": hand pending + new approvals to a colleague between two dates.
// employeeId = whose approvals; canPickEmployee = HR/007 may choose anyone.
type Person = { employee_id: string; name: string; designation?: string; branch_id?: string };

const toISO = (s: string) => { const m = s.trim().match(/^(\d{1,2})[\/-](\d{1,2})[\/-](\d{4})$/); return m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : s.trim(); };
const disp = (iso: string) => (iso && iso.length >= 10 ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : iso);
const notify = (t: string, m: string) => (Platform.OS === 'web' ? window.alert(`${t}\n${m}`) : Alert.alert(t, m));

const Picker: React.FC<{ title: string; people: Person[]; exclude?: string; onPick: (p: Person) => void; onClose: () => void }> = ({ title, people, exclude, onPick, onClose }) => {
  const [q, setQ] = useState('');
  const list = people.filter((p) => p.employee_id !== exclude && (!q || `${p.name} ${p.employee_id} ${p.designation || ''}`.toLowerCase().includes(q.toLowerCase()))).slice(0, 40);
  return (
    <Modal transparent animationType="fade" onRequestClose={onClose}>
      <View style={st.backdrop}>
        <View style={st.sheet}>
          <View style={st.rowBetween}><Text style={st.h2}>{title}</Text><TouchableOpacity onPress={onClose} testID="deleg-picker-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity></View>
          <TextInput style={st.input} placeholder="Search name or ID" placeholderTextColor={Colors.textSecondary} value={q} onChangeText={setQ} testID="deleg-picker-search" />
          <ScrollView style={{ maxHeight: 320 }}>
            {list.map((p) => (
              <TouchableOpacity key={p.employee_id} style={st.person} onPress={() => onPick(p)} testID={`deleg-pick-${p.employee_id}`}>
                <Text style={st.personName}>{p.name}</Text><Text style={st.personSub}>#{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
};

export const DelegationSheet: React.FC<{ employeeId: string; employeeName?: string; canPickEmployee?: boolean; onClose: () => void; onChanged?: () => void }> = ({ employeeId, employeeName, canPickEmployee, onClose, onChanged }) => {
  const [people, setPeople] = useState<Person[]>([]);
  const [who, setWho] = useState<Person>({ employee_id: employeeId, name: employeeName || employeeId });
  const [delegate, setDelegate] = useState<Person | null>(null);
  const [from, setFrom] = useState(''); const [to, setTo] = useState('');
  const [current, setCurrent] = useState<any[]>([]);
  const [picking, setPicking] = useState<'who' | 'delegate' | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async (eid: string) => { try { const r = await api.get('/form-routes/delegations', { params: canPickEmployee ? {} : { employee_id: eid } }); setCurrent(r.data || []); } catch { setCurrent([]); } };
  useEffect(() => { api.get('/users').then((r) => setPeople((r.data || []).filter((u: any) => u.is_active !== false && !u.is_test_account).map((u: any) => ({ employee_id: u.employee_id, name: u.name, designation: u.designation, branch_id: u.branch_id })))).catch(() => {}); load(employeeId); }, [employeeId]);

  const save = async () => {
    if (!delegate) { notify('Pick a colleague', 'Choose who should approve on your behalf.'); return; }
    const f = toISO(from), t = toISO(to);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(f) || !/^\d{4}-\d{2}-\d{2}$/.test(t)) { notify('Dates', 'Enter From and To as DD/MM/YYYY.'); return; }
    setSaving(true);
    try { await api.post('/form-routes/delegations', { employee_id: who.employee_id, delegate_id: delegate.employee_id, from_date: f, to_date: t }); setDelegate(null); setFrom(''); setTo(''); await load(who.employee_id); onChanged?.(); }
    catch (e: any) { notify('Could not save', e?.response?.data?.detail || e?.message || 'Try again'); }
    finally { setSaving(false); }
  };
  const remove = async (d: any) => { try { await api.delete(`/form-routes/delegations/${d.delegation_id}`); await load(who.employee_id); onChanged?.(); } catch (e: any) { notify('Could not remove', e?.response?.data?.detail || e?.message || ''); } };

  return (
    <Modal transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.backdrop}>
        <View style={st.sheet} testID="delegation-sheet">
          <View style={st.rowBetween}><Text style={st.h2}>Hand over approvals while away</Text><TouchableOpacity onPress={onClose} testID="delegation-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity></View>
          <Text style={st.muted}>Your pending forms, and any new ones routed to you between the dates, also appear in your colleague's queue. They act on your behalf and the trail records it.</Text>
          {canPickEmployee && (
            <TouchableOpacity style={st.field} onPress={() => setPicking('who')} testID="delegation-pick-who"><Text style={st.fieldLbl}>Whose approvals</Text><Text style={st.fieldVal}>{who.name} (#{who.employee_id})</Text></TouchableOpacity>
          )}
          <TouchableOpacity style={st.field} onPress={() => setPicking('delegate')} testID="delegation-pick-delegate"><Text style={st.fieldLbl}>Stand-in colleague</Text><Text style={[st.fieldVal, !delegate && { color: Colors.textSecondary }]}>{delegate ? `${delegate.name} (#${delegate.employee_id})` : 'Tap to choose'}</Text></TouchableOpacity>
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <View style={[st.field, { flex: 1 }]}><Text style={st.fieldLbl}>From</Text><TextInput style={st.dateInput} placeholder="DD/MM/YYYY" placeholderTextColor={Colors.textSecondary} value={from} onChangeText={setFrom} testID="delegation-from" /></View>
            <View style={[st.field, { flex: 1 }]}><Text style={st.fieldLbl}>To</Text><TextInput style={st.dateInput} placeholder="DD/MM/YYYY" placeholderTextColor={Colors.textSecondary} value={to} onChangeText={setTo} testID="delegation-to" /></View>
          </View>
          <TouchableOpacity style={[st.primary, saving && { opacity: 0.6 }]} onPress={save} disabled={saving} testID="delegation-save"><Text style={st.primaryTxt}>{saving ? 'Saving…' : 'Set stand-in'}</Text></TouchableOpacity>
          {current.length > 0 && <Text style={[st.fieldLbl, { marginTop: 14 }]}>Current</Text>}
          {current.map((d) => (
            <View key={d.delegation_id} style={st.cur} testID={`delegation-row-${d.delegation_id}`}>
              <View style={{ flex: 1 }}>
                <Text style={st.curTxt}>{canPickEmployee ? `${d.employee_name || d.employee_id} → ` : ''}{d.delegate_name || d.delegate_id}</Text>
                <Text style={st.curSub}>{disp(d.from_date)} – {disp(d.to_date)} · {d.active ? 'active now' : d.expired ? 'ended' : 'upcoming'}</Text>
              </View>
              <TouchableOpacity onPress={() => remove(d)} testID={`delegation-remove-${d.delegation_id}`}><Ionicons name="trash-outline" size={18} color="#B91C1C" /></TouchableOpacity>
            </View>
          ))}
          {picking && <Picker title={picking === 'who' ? 'Whose approvals?' : 'Who stands in?'} people={people} exclude={picking === 'delegate' ? who.employee_id : undefined}
            onPick={(p) => { if (picking === 'who') { setWho(p); load(p.employee_id); } else setDelegate(p); setPicking(null); }} onClose={() => setPicking(null)} />}
        </View>
      </View>
    </Modal>
  );
};

const st = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.background, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 18, paddingBottom: 30, maxHeight: '92%' },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 },
  h2: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  muted: { fontSize: 12, color: Colors.textSecondary, marginBottom: 12, lineHeight: 17 },
  field: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 12, marginBottom: 10 },
  fieldLbl: { fontSize: 11, color: Colors.textSecondary, fontWeight: '600', textTransform: 'uppercase', letterSpacing: 0.4 },
  fieldVal: { fontSize: 14, color: Colors.textPrimary, fontWeight: '600', marginTop: 3 },
  dateInput: { fontSize: 14, color: Colors.textPrimary, fontWeight: '600', marginTop: 3, padding: 0 },
  input: { backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, color: Colors.textPrimary, marginBottom: 8 },
  primary: { backgroundColor: Colors.primary, borderRadius: 12, padding: 14, alignItems: 'center', marginTop: 4 },
  primaryTxt: { color: '#fff', fontWeight: '700' },
  cur: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: Colors.border },
  curTxt: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  curSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  person: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  personName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  personSub: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
});
