/** pt.650 — a Supply Chain purchase on a ticket: the SCM head approves it with one tap → the ticket is with Procurement
 *  (Mansoor first — anyone in the Procurement team can take it over) → that person fills in the item and the price. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate, uaeTime } from './ticks';

export type PurchaseGate = {
  approved?: { by: string; by_name: string; at: string; note?: string } | null;
  owner?: { employee_id: string; name: string; at?: string; how?: string } | null;
  approver_name?: string; can_approve?: boolean; can_take_over?: boolean; can_raise?: boolean; pr_open?: boolean;
} | null | undefined;
const TEAL = '#0F766E';
const first = (n?: string) => String(n || '').split(' ')[0];
const when = (iso?: string) => (iso ? `${uaeDate(iso)}, ${uaeTime(iso)}` : '');

export function PurchaseGateCard({ ticketId, state, onRaise, onDone }: { ticketId: string; state: PurchaseGate; onRaise: () => void; onDone: () => void }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState('');
  if (!state) return null;
  const call = async (what: 'approve' | 'take-over') => {
    setBusy(what);
    try {
      const r = await api.post(`/purchase-gate/${ticketId}/${what}`, what === 'approve' ? { note: note.trim() } : {});
      notify(what === 'approve' ? 'Purchase approved' : 'Taken over', r.data?.message || 'Done');
      setNote('');
      onDone();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not save — please try again'); }
    finally { setBusy(''); }
  };
  const a = state.approved;
  if (!a) {
    return (
      <View style={styles.card} testID="purchase-gate-card">
        <View style={styles.head}><Ionicons name="cart-outline" size={17} color={TEAL} /><Text style={styles.title}>Is this a purchase?</Text></View>
        {state.can_approve ? (
          <>
            <Text style={styles.txt}>Approve it and the ticket goes to Procurement — they fill in the item and the price, get the quotation and raise the PO.</Text>
            <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="Note for Procurement (optional)" placeholderTextColor={Colors.textDisabled} testID="purchase-approve-note" />
            <TouchableOpacity style={styles.btn} onPress={() => call('approve')} disabled={!!busy} testID="purchase-approve-btn">
              {busy === 'approve' ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark-circle" size={16} color="#fff" /><Text style={styles.btnTxt}>Approve purchase — send to Procurement</Text></>}
            </TouchableOpacity>
          </>
        ) : (
          <Text style={styles.txt} testID="purchase-gate-waiting">A purchase for Supply Chain needs {first(state.approver_name) || 'the Supply Chain head'}'s approval on this ticket — then it goes to Procurement.</Text>
        )}
      </View>
    );
  }
  return (
    <View style={styles.card} testID="purchase-gate-card">
      <View style={styles.head}><Ionicons name="checkmark-done-circle" size={17} color={TEAL} /><Text style={styles.title}>Purchase approved · with Procurement</Text></View>
      <Text style={styles.txt} testID="purchase-gate-approved">Approved by {a.by_name} · {when(a.at)}{a.note ? ` — “${a.note}”` : ''}</Text>
      {!state.pr_open && (
        <Text style={styles.sub} testID="purchase-gate-owner">
          {state.owner?.name ? `${state.owner.name} has it${state.owner.how === 'took_over' ? ' (took it over)' : ''} — fills in the item and the price, then the quotation and the PO.` : 'Nobody in Procurement has it yet.'}
        </Text>
      )}
      {!!state.can_raise && (
        <TouchableOpacity style={styles.btn} onPress={onRaise} testID="purchase-raise-btn">
          <Ionicons name="create-outline" size={16} color="#fff" /><Text style={styles.btnTxt}>Fill in item & price — raise the purchase request</Text>
        </TouchableOpacity>
      )}
      {!!state.can_take_over && (
        <TouchableOpacity style={styles.ghost} onPress={() => call('take-over')} disabled={!!busy} testID="purchase-take-over-btn">
          {busy === 'take-over' ? <ActivityIndicator size="small" color={TEAL} /> : <><Ionicons name="hand-left-outline" size={15} color={TEAL} /><Text style={styles.ghostTxt}>Take over{state.owner?.name ? ` from ${first(state.owner.name)}` : ''}</Text></>}
        </TouchableOpacity>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#F0FDFA', borderRadius: 12, padding: 14, marginBottom: 14, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { fontSize: 14, fontWeight: '800', color: TEAL, flex: 1 },
  txt: { fontSize: 13, color: '#134E4A', lineHeight: 18, fontWeight: '600' },
  sub: { fontSize: 12, color: '#115E59', lineHeight: 17 },
  input: { borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#fff', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary, marginTop: 4 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: TEAL, borderRadius: 10, paddingVertical: 12, marginTop: 6 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  ghost: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#fff', borderRadius: 10, paddingVertical: 10, marginTop: 4 },
  ghostTxt: { color: TEAL, fontWeight: '800', fontSize: 13 },
});
