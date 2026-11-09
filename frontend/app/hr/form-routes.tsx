import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Platform, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { DelegationSheet } from '../../components/forms/DelegationSheet';

export interface RouteStep { type: string; label?: string; employee_id?: string; name?: string }
export interface RouteTpl { route_id: string; name: string; description?: string; steps: RouteStep[]; summary: string }
interface Person { employee_id: string; name: string; role?: string; branch_id?: string; department?: string }

const STEP_META: Record<string, { label: string; icon: any; hint: string }> = {
  manager: { label: 'Manager', icon: 'person', hint: "the filler's store manager" },
  director: { label: 'Store head', icon: 'business', hint: "the filler's store director" },
  dept_head: { label: 'Department head', icon: 'people', hint: "head of the filler's department (set below)" },
  hr: { label: 'HR', icon: 'shield-checkmark', hint: 'any HR user' },
  person: { label: 'Named person', icon: 'at', hint: 'a specific colleague, e.g. L&D head' },
};

const confirmAsync = (title: string, msg: string) => new Promise<boolean>((res) => {
  if (Platform.OS === 'web') return res(window.confirm(`${title}\n\n${msg}`));
  Alert.alert(title, msg, [{ text: 'Cancel', style: 'cancel', onPress: () => res(false) }, { text: 'OK', onPress: () => res(true) }]);
});

export const summarize = (steps: RouteStep[]) => {
  if (!steps.length) return 'Direct to HR (no approval step)';
  const labels = steps.map((s) => s.label || s.name || STEP_META[s.type]?.label || s.type);
  return (steps[steps.length - 1].type === 'hr' ? labels : [...labels, 'HR']).join(' → ');
};

const PersonPicker: React.FC<{ people: Person[]; onPick: (p: Person) => void; onClose: () => void }> = ({ people, onPick, onClose }) => {
  const [q, setQ] = useState('');
  const list = useMemo(() => people.filter((p) => `${p.name} ${p.employee_id} ${p.department || ''}`.toLowerCase().includes(q.toLowerCase())).slice(0, 40), [people, q]);
  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <View style={st.backdrop}><View style={st.sheet}>
        <View style={st.rowBetween}><Text style={st.h2}>Pick a person</Text><TouchableOpacity onPress={onClose}><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity></View>
        <TextInput style={st.input} placeholder="Search name, ID or department" value={q} onChangeText={setQ} autoFocus testID="route-person-search" />
        <ScrollView style={{ maxHeight: 360 }}>
          {list.map((p) => (
            <TouchableOpacity key={p.employee_id} style={st.personRow} onPress={() => onPick(p)} testID={`route-person-${p.employee_id}`}>
              <Text style={st.personName}>{p.name}</Text>
              <Text style={st.muted}>#{p.employee_id} · {p.department || p.role || ''}{p.branch_id ? ` · ${p.branch_id}` : ''}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View></View>
    </Modal>
  );
};

const RouteEditor: React.FC<{ initial: RouteTpl | null; people: Person[]; onSaved: () => void; onClose: () => void }> = ({ initial, people, onSaved, onClose }) => {
  const [name, setName] = useState(initial?.name || '');
  const [description, setDescription] = useState(initial?.description || '');
  const [steps, setSteps] = useState<RouteStep[]>(initial?.steps || []);
  const [picking, setPicking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const add = (type: string) => (type === 'person' ? setPicking(true) : setSteps([...steps, { type, label: STEP_META[type].label }]));
  const move = (i: number, d: number) => { const n = [...steps]; const j = i + d; if (j < 0 || j >= n.length) return; [n[i], n[j]] = [n[j], n[i]]; setSteps(n); };
  const save = async () => {
    if (!name.trim()) { setErr('Give the route a name'); return; }
    setSaving(true); setErr(null);
    try {
      const body = { name: name.trim(), description, steps: steps.map((s) => ({ type: s.type, label: s.label, employee_id: s.employee_id })) };
      if (initial) await api.put(`/form-routes/${initial.route_id}`, body); else await api.post('/form-routes', body);
      onSaved();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save'); } finally { setSaving(false); }
  };

  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.backdrop}><View style={[st.sheet, { maxHeight: '92%' }]}>
        <View style={st.rowBetween}><Text style={st.h2}>{initial ? 'Edit route' : 'New route'}</Text><TouchableOpacity onPress={onClose} testID="route-editor-close"><Ionicons name="close" size={22} color={Colors.textSecondary} /></TouchableOpacity></View>
        <ScrollView showsVerticalScrollIndicator={false}>
          <TextInput style={st.input} placeholder="Route name, e.g. Manager → Store head → HR" value={name} onChangeText={setName} testID="route-name-input" />
          <TextInput style={st.input} placeholder="When to use it (optional)" value={description} onChangeText={setDescription} testID="route-desc-input" />
          <Text style={st.label}>The chain</Text>
          <View style={st.chainBox} testID="route-chain">
            <Text style={st.chainNode}>Employee fills</Text>
            {steps.map((s, i) => (
              <View key={i} style={st.stepRow} testID={`route-step-${i}`}>
                <Ionicons name="arrow-down" size={14} color={Colors.textSecondary} />
                <View style={st.stepCard}>
                  <Ionicons name={STEP_META[s.type]?.icon || 'person'} size={16} color={Colors.primary} />
                  <View style={{ flex: 1 }}>
                    <Text style={st.stepLabel}>{s.label || s.name}</Text>
                    <Text style={st.muted}>{i === steps.length - 1 ? 'reviews & scores (last step)' : 'approves & forwards'}{s.employee_id ? ` · #${s.employee_id}` : ''}</Text>
                  </View>
                  <TouchableOpacity onPress={() => move(i, -1)} style={st.iconBtn}><Ionicons name="chevron-up" size={16} color={Colors.textSecondary} /></TouchableOpacity>
                  <TouchableOpacity onPress={() => move(i, 1)} style={st.iconBtn}><Ionicons name="chevron-down" size={16} color={Colors.textSecondary} /></TouchableOpacity>
                  <TouchableOpacity onPress={() => setSteps(steps.filter((_, k) => k !== i))} style={st.iconBtn} testID={`route-step-remove-${i}`}><Ionicons name="trash-outline" size={16} color="#B91C1C" /></TouchableOpacity>
                </View>
              </View>
            ))}
            <Ionicons name="arrow-down" size={14} color={Colors.textSecondary} />
            <Text style={st.chainNode}>HR sees the result</Text>
          </View>
          <Text style={st.summary} testID="route-summary">{summarize(steps)}</Text>
          <Text style={st.label}>Add a step</Text>
          <View style={st.chips}>
            {Object.entries(STEP_META).map(([k, m]) => (
              <TouchableOpacity key={k} style={st.chip} onPress={() => add(k)} testID={`route-add-${k}`}>
                <Ionicons name={m.icon} size={14} color={Colors.primary} /><Text style={st.chipTxt}>{m.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
          <Text style={st.muted}>Middle steps only approve or return the form; the last step reviews and scores it. No step = direct to HR.</Text>
          {!!err && <Text style={st.err}>{err}</Text>}
          <TouchableOpacity style={[st.primary, saving && { opacity: 0.6 }]} onPress={save} disabled={saving} testID="route-save">
            <Text style={st.primaryTxt}>{saving ? 'Saving…' : 'Save route'}</Text>
          </TouchableOpacity>
          <View style={{ height: 20 }} />
        </ScrollView>
        {picking && <PersonPicker people={people} onClose={() => setPicking(false)} onPick={(p) => { setSteps([...steps, { type: 'person', employee_id: p.employee_id, name: p.name, label: p.name }]); setPicking(false); }} />}
      </View></View>
    </Modal>
  );
};

export default function FormRoutes() {
  const router = useRouter();
  const [routes, setRoutes] = useState<RouteTpl[]>([]);
  const [heads, setHeads] = useState<any[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<RouteTpl | null | 'new'>(null);
  const [headFor, setHeadFor] = useState<string | null>(null);
  const [deleg, setDeleg] = useState(false);
  const me = useAuthStore((s) => s.user);

  const load = async () => {
    try {
      const [r, h, u] = await Promise.all([api.get('/form-routes'), api.get('/form-routes/department-heads'), api.get('/users')]);
      setRoutes(r.data.routes || []); setHeads(h.data || []);
      setPeople((u.data || []).filter((x: any) => x.is_active !== false && !x.is_test_account).map((x: any) => ({ employee_id: x.employee_id, name: x.name, role: x.role, branch_id: x.branch_id, department: x.department })));
    } catch (e) { console.error(e); } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const fail = (e: any) => { const m = e?.response?.data?.detail || e?.message || 'Something went wrong'; Platform.OS === 'web' ? window.alert(m) : Alert.alert('Could not save', String(m)); };
  const remove = async (r: RouteTpl) => {
    if (!(await confirmAsync('Delete route', `Remove "${r.name}"? Forms already using it keep their copy.`))) return;
    try { await api.delete(`/form-routes/${r.route_id}`); load(); } catch (e) { fail(e); }
  };
  const setHead = async (department: string, employee_id: string | null) => {
    try { await api.put('/form-routes/department-heads', { department, employee_id }); setHeadFor(null); load(); } catch (e) { fail(e); }
  };

  return (
    <SafeAreaView style={st.container} edges={['top']}>
      <View style={st.header}><BackButton onPress={() => router.back()} /><Text style={st.title}>Review routes</Text><View style={{ width: 40 }} /></View>
      {loading ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : (
        <ScrollView contentContainerStyle={{ padding: 16 }} showsVerticalScrollIndicator={false}>
          <Text style={st.intro}>Build the chain a filled form travels before HR sees it. Pick a route when you create a form; you can change a form's route any time.</Text>
          <TouchableOpacity style={st.primary} onPress={() => setEditing('new')} testID="route-new"><Ionicons name="add" size={18} color="#fff" /><Text style={st.primaryTxt}>New route</Text></TouchableOpacity>
          <View style={st.card} testID="route-direct">
            <Text style={st.routeName}>Direct to HR</Text>
            <Text style={st.muted}>Built in — no approval step; HR sees the filled form straight away.</Text>
          </View>
          {routes.map((r) => (
            <View key={r.route_id} style={st.card} testID={`route-card-${r.route_id}`}>
              <View style={st.rowBetween}>
                <Text style={st.routeName}>{r.name}</Text>
                <View style={{ flexDirection: 'row', gap: 4 }}>
                  <TouchableOpacity onPress={() => setEditing(r)} style={st.iconBtn} testID={`route-edit-${r.route_id}`}><Ionicons name="create-outline" size={18} color={Colors.primary} /></TouchableOpacity>
                  <TouchableOpacity onPress={() => remove(r)} style={st.iconBtn} testID={`route-delete-${r.route_id}`}><Ionicons name="trash-outline" size={18} color="#B91C1C" /></TouchableOpacity>
                </View>
              </View>
              <Text style={st.summary}>{r.summary}</Text>
              {!!r.description && <Text style={st.muted}>{r.description}</Text>}
            </View>
          ))}
          <Text style={[st.label, { marginTop: 20 }]}>Department heads</Text>
          <Text style={st.muted}>Used by the "Department head" step — the head of the filler's own department.</Text>
          {heads.map((h) => (
            <TouchableOpacity key={h.department} style={st.headRow} onPress={() => setHeadFor(h.department)} testID={`dept-head-${h.department}`}>
              <Text style={st.headDept}>{h.department}</Text>
              <Text style={[st.headName, !h.head_name && { color: '#B45309' }]}>{h.head_name ? `${h.head_name} (#${h.head_employee_id})` : 'not set — tap to pick'}</Text>
            </TouchableOpacity>
          ))}
          <Text style={[st.label, { marginTop: 20 }]}>Stand-ins (approvers on leave)</Text>
          <Text style={st.muted}>Hand someone's pending and new approvals to a colleague between two dates. Approvers can also set this themselves from "Awaiting my approval".</Text>
          <TouchableOpacity style={st.headRow} onPress={() => setDeleg(true)} testID="route-delegations-open">
            <Text style={st.headDept}>Manage stand-ins</Text>
            <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
          </TouchableOpacity>
          <View style={{ height: 40 }} />
        </ScrollView>
      )}
      {editing && <RouteEditor initial={editing === 'new' ? null : editing} people={people} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />}
      {headFor && <PersonPicker people={people} onClose={() => setHeadFor(null)} onPick={(p) => setHead(headFor, p.employee_id)} />}
      {deleg && <DelegationSheet employeeId={me?.employee_id || ''} employeeName={me?.name} canPickEmployee onClose={() => setDeleg(false)} />}
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, backgroundColor: Colors.cardBackground, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  intro: { fontSize: 13, color: Colors.textSecondary, marginBottom: 12, lineHeight: 19 },
  primary: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, backgroundColor: Colors.primary, paddingVertical: 12, borderRadius: 10, marginBottom: 12 },
  primaryTxt: { color: '#fff', fontWeight: '700', fontSize: 14 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 10, borderWidth: 1, borderColor: Colors.border },
  routeName: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  summary: { fontSize: 13, color: Colors.primary, fontWeight: '600', marginTop: 6 },
  muted: { fontSize: 12, color: Colors.textSecondary, marginTop: 4 },
  label: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary, marginTop: 14, marginBottom: 6 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  iconBtn: { padding: 6 },
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.35)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 18, maxHeight: '85%' },
  h2: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, marginTop: 10, color: Colors.textPrimary },
  chainBox: { alignItems: 'center', backgroundColor: '#F8FAFC', borderRadius: 12, padding: 12, gap: 6 },
  chainNode: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, backgroundColor: '#E2E8F0', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  stepRow: { alignItems: 'center', gap: 6, width: '100%' },
  stepCard: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, width: '100%' },
  stepLabel: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: Colors.primary, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  chipTxt: { color: Colors.primary, fontWeight: '600', fontSize: 13 },
  err: { color: '#B91C1C', fontSize: 12, marginTop: 8 },
  personRow: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  personName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  headRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F1F5F9', gap: 10 },
  headDept: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary, flex: 1 },
  headName: { fontSize: 12, color: Colors.textSecondary, flexShrink: 1, textAlign: 'right' },
});
