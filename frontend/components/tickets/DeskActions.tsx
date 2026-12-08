// pt.594 — ticket page desk for admins and Mr. Javeed: who has it now + Send reminder · Escalate now · Reassign (approve on behalf stays the page's own button).
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Modal, ScrollView, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

type Person = { employee_id: string; name: string; designation?: string };
type Act = { ok: boolean; why?: string; to?: string; level?: number };
type State = { can_act: boolean; waiting: { name: string; label: string; since_ddmm: string; hours: number | null } | null; actions: Record<string, Act>; it_people: Person[]; dept?: string };

const ask = (msg: string) => new Promise<boolean>((ok) => {
  if (Platform.OS === 'web') return ok(window.confirm(msg));
  Alert.alert('Please confirm', msg, [{ text: 'Cancel', style: 'cancel', onPress: () => ok(false) }, { text: 'Yes', onPress: () => ok(true) }]);
});
const age = (h: number | null) => (h == null ? '' : h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `${Math.round(h)} h` : `${Math.round(h / 24)} days`);

export function DeskActions({ ticketId, assignedTo, reloadKey, onDone }: { ticketId: string; assignedTo?: string; reloadKey?: string; onDone: () => void }) {
  const [s, setS] = useState<State | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState('');
  const [pick, setPick] = useState(false);
  const load = useCallback(async () => { try { setS((await api.get(`/ticket-desk/${ticketId}`)).data); } catch { setS(null); } }, [ticketId]);
  useEffect(() => { load(); }, [load, reloadKey]);
  if (!s?.can_act || !s.waiting) return null;
  const a = s.actions || {};
  const run = async (kind: 'remind' | 'escalate' | 'reassign', confirmMsg: string, extra: object = {}) => {
    if (!(await ask(confirmMsg))) return;
    setBusy(kind);
    try {
      const r = await api.post(`/ticket-desk/${ticketId}/${kind}`, { note: note.trim(), ...extra });
      notify('Done', r.data?.message || 'Done');
      setNote('');
      await load();
      onDone();
    } catch (e: any) { notify('Not done', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(''); }
  };
  // called as a function, not <Btn/>: a nested component would remount on every render and swallow taps
  const btn = ({ k, icon, label, color, onPress }: { k: string; icon: any; label: string; color: string; onPress: () => void }) => {
    const ok = !!a[k]?.ok;
    return (
      <View style={st.btnRow}>
        <TouchableOpacity style={[st.btn, { backgroundColor: ok ? color : '#E5E7EB' }]} disabled={!ok || !!busy} onPress={onPress} testID={`desk-${k}-btn`}>
          {busy === k ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name={icon} size={15} color={ok ? '#fff' : '#9CA3AF'} />}
          <Text style={[st.btnTxt, !ok && { color: '#9CA3AF' }]} numberOfLines={1}>{label}</Text>
        </TouchableOpacity>
        {!ok && !!a[k]?.why && <Text style={st.why} testID={`desk-${k}-why`}>{a[k]?.why}</Text>}
      </View>
    );
  };
  const w = s.waiting;
  return (
    <View style={st.card} testID="desk-actions">
      <Text style={st.kicker}>NOW WAITING WITH</Text>
      <Text style={st.who} testID="desk-waiting-name">{w.name}</Text>
      <Text style={st.meta}>for {w.label}{w.since_ddmm ? ` · since ${w.since_ddmm}` : ''}{w.hours != null ? ` · ${age(w.hours)}` : ''}</Text>
      <TextInput style={st.note} value={note} onChangeText={setNote} placeholder="Optional note — goes with the reminder / escalation" placeholderTextColor={Colors.textDisabled} testID="desk-note" />
      {btn({ k: 'remind', icon: 'alarm-outline', color: '#B45309', label: (w.name || '').includes(', ') ? 'Send reminder to everyone still waiting' : `Send reminder to ${(w.name || '').split(' ')[0]}`, onPress: () => run('remind', `Send a reminder to ${w.name} now?`) })}
      {btn({ k: 'escalate', icon: 'arrow-up-circle-outline', color: '#B91C1C', label: a.escalate?.to ? `Escalate now → L${a.escalate.level} · ${String(a.escalate.to).split(' ')[0]}` : 'Escalate now', onPress: () => run('escalate', 'Escalate this ticket to the next level now?') })}
      {btn({ k: 'reassign', icon: 'swap-horizontal-outline', color: '#1D4ED8', label: s.dept ? `Reassign to another ${s.dept} person` : 'Reassign to another person', onPress: () => setPick(true) })}
      <Modal visible={pick} transparent animationType="fade" onRequestClose={() => setPick(false)}>
        <View style={st.overlay}>
          <View style={st.sheet} testID="desk-reassign-sheet">
            <Text style={st.sheetTitle} testID="desk-reassign-title">{s.dept ? `Reassign within ${s.dept}` : 'Reassign to…'}</Text>
            <ScrollView style={{ maxHeight: 360 }}>
              {(s.it_people || []).filter((p) => p.employee_id !== assignedTo).map((p) => (
                <TouchableOpacity key={p.employee_id} style={st.person} testID={`desk-reassign-${p.employee_id}`}
                  onPress={() => { setPick(false); run('reassign', `Move this ticket to ${p.name}? They must press Start Work again.`, { to: p.employee_id }); }}>
                  <Text style={st.personName}>{p.name} <Text style={st.personId}>({p.employee_id})</Text></Text>
                  {!!p.designation && <Text style={st.personDes}>{p.designation}</Text>}
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity onPress={() => setPick(false)} style={st.cancel} testID="desk-reassign-cancel"><Text style={st.cancelTxt}>Cancel</Text></TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const st = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 14, padding: 14, marginTop: 12 },
  kicker: { fontSize: 10.5, fontWeight: '800', letterSpacing: 1, color: '#92400E' },
  who: { fontSize: 17, fontWeight: '800', color: Colors.textPrimary, marginTop: 2 },
  meta: { fontSize: 12, color: Colors.textSecondary, marginBottom: 10 },
  note: { borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, marginBottom: 10 },
  btnRow: { marginBottom: 8 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 8, borderRadius: 10, paddingVertical: 10, paddingHorizontal: 12 },
  btnTxt: { color: '#fff', fontWeight: '700', fontSize: 13, flexShrink: 1 },
  why: { fontSize: 11, color: Colors.textSecondary, marginTop: 3, marginLeft: 4 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'center', padding: 20 },
  sheet: { backgroundColor: '#fff', borderRadius: 16, padding: 16 },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary, marginBottom: 8 },
  person: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#F3F4F6' },
  personName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  personId: { color: Colors.textSecondary, fontWeight: '400' },
  personDes: { fontSize: 11.5, color: Colors.textSecondary },
  cancel: { alignSelf: 'flex-end', paddingVertical: 8, paddingHorizontal: 12, marginTop: 6 },
  cancelTxt: { color: Colors.primary, fontWeight: '700' },
});
