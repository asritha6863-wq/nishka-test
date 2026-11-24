// pt.595 — IT asks one more leader to approve (Mr. Mansoor → a cluster head / COO / department head); shows who it waits for + past decisions.
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

type Leader = { employee_id: string; name: string; designation?: string; branch?: string };
type Ex = { state: string; approver_id: string; approver_name: string; requested_by_name: string; requested_at: string; note: string; decided_by_name?: string; decided_at?: string; reason?: string };
const ddmm = (iso?: string) => { if (!iso) return ''; const d = new Date(iso); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`; };

export function ExtraApproval({ ticket, onDone }: { ticket: any; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [leaders, setLeaders] = useState<Leader[] | null>(null);
  const [q, setQ] = useState('');
  const [pick, setPick] = useState<Leader | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const ex: Ex | null = ticket?.extra_approval?.state === 'waiting' ? ticket.extra_approval : null;
  const hist: Ex[] = ticket?.extra_approvals || [];
  const can = !!ticket?.can_ask_extra;
  if (!ex && !hist.length && !can) return null;

  const start = async () => {
    setOpen(true); setPick(null); setNote(''); setQ('');
    if (leaders) return;
    try { setLeaders((await api.get(`/tickets/${ticket.ticket_id}/extra-approval/leaders`)).data?.leaders || []); }
    catch (e: any) { setOpen(false); notify('Not available', e?.response?.data?.detail || 'Please try again'); }
  };
  const send = async () => {
    if (!pick) return notify('Pick a leader', 'Choose who should approve');
    if (note.trim().length < 5) return notify('Add a reason', 'Say why one more approval is needed');
    setBusy(true);
    try {
      const r = await api.post(`/tickets/${ticket.ticket_id}/extra-approval`, { approver_id: pick.employee_id, note: note.trim() });
      setOpen(false);
      notify('Asked', r.data?.message || 'Done');
      onDone();
    } catch (e: any) { notify('Not sent', e?.response?.data?.detail || 'Please try again'); }
    finally { setBusy(false); }
  };
  const ql = q.trim().toLowerCase();
  const shown = (leaders || []).filter((l) => !ql || `${l.name} ${l.employee_id} ${l.designation} ${l.branch}`.toLowerCase().includes(ql)).slice(0, 80);

  return (
    <View style={st.card} testID="extra-approval">
      {ex && (
        <View style={st.wait} testID="extra-approval-waiting">
          <Text style={st.kicker}>WAITING FOR ONE MORE APPROVAL</Text>
          <Text style={st.who}>{ex.approver_name}</Text>
          <Text style={st.meta}>Asked by {ex.requested_by_name} · {ddmm(ex.requested_at)}</Text>
          {!!ex.note && <Text style={st.note}>“{ex.note}”</Text>}
        </View>
      )}
      {hist.map((h, i) => (
        <View key={i} style={st.hist} testID={`extra-approval-hist-${i}`}>
          <Ionicons name={h.state === 'approved' ? 'checkmark-circle' : 'close-circle'} size={15} color={h.state === 'approved' ? '#047857' : '#B91C1C'} />
          <Text style={st.histTxt}>
            Extra approval {h.state} by {h.decided_by_name || h.approver_name} · {ddmm(h.decided_at)}{h.reason ? ` · ${h.reason}` : ''}
            <Text style={st.meta}>{`\nAsked by ${h.requested_by_name}: ${h.note}`}</Text>
          </Text>
        </View>
      ))}
      {can && (
        <TouchableOpacity style={st.ask} onPress={start} testID="extra-approval-ask-btn">
          <Ionicons name="person-add-outline" size={15} color="#fff" />
          <Text style={st.askTxt}>Ask one more approval</Text>
        </TouchableOpacity>
      )}
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <View style={st.overlay}>
          <View style={st.sheet} testID="extra-approval-sheet">
            <Text style={st.sheetTitle}>Ask one more approval</Text>
            <Text style={st.meta}>The ticket waits for the person you pick, then comes straight back to {ticket?.assigned_to_name || 'IT'}. If they reject, it closes as rejected.</Text>
            <TextInput style={st.input} value={q} onChangeText={setQ} placeholder="Search name, ID, store…" placeholderTextColor={Colors.textDisabled} testID="extra-approval-search" />
            <ScrollView style={{ maxHeight: 260 }}>
              {!leaders && <ActivityIndicator color={Colors.primary} style={{ marginVertical: 16 }} />}
              {shown.map((l) => (
                <TouchableOpacity key={l.employee_id} style={[st.person, pick?.employee_id === l.employee_id && st.personOn]} onPress={() => setPick(l)} testID={`extra-approval-leader-${l.employee_id}`}>
                  <Text style={st.personName}>{l.name} <Text style={st.personId}>({l.employee_id})</Text></Text>
                  <Text style={st.personDes}>{[l.designation, l.branch].filter(Boolean).join(' · ')}</Text>
                </TouchableOpacity>
              ))}
              {!!leaders && !shown.length && <Text style={[st.meta, { padding: 10 }]}>Nobody matches.</Text>}
            </ScrollView>
            <TextInput style={[st.input, { minHeight: 60 }]} value={note} onChangeText={setNote} multiline placeholder="Why one more approval is needed (e.g. costly laptop)" placeholderTextColor={Colors.textDisabled} testID="extra-approval-note" />
            <View style={st.row}>
              <TouchableOpacity onPress={() => setOpen(false)} style={st.cancel} testID="extra-approval-cancel"><Text style={st.cancelTxt}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity onPress={send} disabled={busy} style={[st.ask, { marginTop: 0, opacity: pick ? 1 : 0.5 }]} testID="extra-approval-send">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={st.askTxt}>{pick ? `Ask ${pick.name.split(' ')[0]}` : 'Ask'}</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const st = StyleSheet.create({
  card: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E9D5FF', borderRadius: 14, padding: 14, marginTop: 12, marginBottom: 12 },
  wait: { backgroundColor: '#FAF5FF', borderRadius: 10, padding: 10, marginBottom: 8 },
  kicker: { fontSize: 10.5, fontWeight: '800', letterSpacing: 1, color: '#6D28D9' },
  who: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary, marginTop: 2 },
  meta: { fontSize: 12, color: Colors.textSecondary },
  note: { fontSize: 12.5, color: '#4C1D95', marginTop: 4, fontStyle: 'italic' },
  hist: { flexDirection: 'row', gap: 6, paddingVertical: 5, alignItems: 'flex-start' },
  histTxt: { flex: 1, fontSize: 12.5, color: Colors.textPrimary, fontWeight: '600' },
  ask: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#6D28D9', borderRadius: 10, paddingVertical: 10, paddingHorizontal: 14, marginTop: 6 },
  askTxt: { color: '#fff', fontWeight: '700', fontSize: 13 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.4)', justifyContent: 'center', padding: 20 },
  sheet: { backgroundColor: '#fff', borderRadius: 16, padding: 16, maxWidth: 560, width: '100%', alignSelf: 'center' },
  sheetTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13, color: Colors.textPrimary, marginVertical: 8 },
  person: { paddingVertical: 9, paddingHorizontal: 8, borderBottomWidth: 1, borderBottomColor: '#F3F4F6', borderRadius: 8 },
  personOn: { backgroundColor: '#EDE9FE' },
  personName: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary },
  personId: { color: Colors.textSecondary, fontWeight: '400' },
  personDes: { fontSize: 11.5, color: Colors.textSecondary },
  row: { flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', gap: 10 },
  cancel: { paddingVertical: 8, paddingHorizontal: 12 },
  cancelTxt: { color: Colors.primary, fontWeight: '700' },
});
