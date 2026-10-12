/** pt.353 — Operations Head decision · withdraw · edit / submit a draft */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, notify, CommentSheet, CurText, TRAVEL_BLUE } from './shared';

type Mode = 'approve' | 'reject' | 'send_back' | 'withdraw' | null;

export function DecisionBar({ d, reload }: { d: any; reload: () => void }) {
  const router = useRouter();
  const [m, setM] = useState<Mode>(null);
  const [busy, setBusy] = useState(false);
  const can = d.can || {};
  if (!can.decide_ops && !can.withdraw && !can.edit && !can.submit) return null;
  const re = d.status === 'pending_reapproval';
  const go = async (comment: string) => {
    if (m === 'withdraw') { await api.post(`/travel/requests/${d.trip_id}/withdraw`, { comment }); notify('Withdrawn', 'Request withdrawn'); }
    else { await api.post(`/travel/requests/${d.trip_id}/decide`, { action: m, comment }); notify('Done', m === 'approve' ? (re ? 'Selection approved' : 'Approved — sent to the travel desk') : m === 'reject' ? (re ? 'Selection declined' : 'Rejected') : 'Sent back to the requester'); }
    reload();
  };
  const submitDraft = async () => {
    setBusy(true);
    try { const r = await api.post(`/travel/requests/${d.trip_id}/submit`, {}); notify('Submitted', `${r.data.number} sent for approval${r.data.warnings?.length ? `\n\n${r.data.warnings.join('\n')}` : ''}`); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not submit'); } finally { setBusy(false); }
  };
  const title: Record<string, string> = { approve: re ? 'Approve the selected option' : 'Approve the request', reject: re ? 'Decline the selection' : 'Reject the request', send_back: 'Send back to the requester', withdraw: 'Withdraw this request' };
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: can.decide_ops ? TRAVEL_BLUE : Colors.border }]} testID="decision-bar">
      {can.decide_ops && <>
        <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }} testID="ops-title">{re ? 'Re-approval needed — the selected option is above the limit or policy' : 'Operations Head approval'}</Text>
        {re && d.selection?.reapproval_reasons?.length > 0 && <CurText text={d.selection.reapproval_reasons.join('; ')} style={{ fontSize: 12.5, color: '#B45309', fontWeight: '600' }} testID="ops-reasons" />}
        <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
          <TouchableOpacity style={[st.btn, { flex: 1, backgroundColor: '#16A34A' }]} onPress={() => setM('approve')} testID="ops-approve"><Ionicons name="checkmark" size={16} color="#fff" /><Text style={st.btnTxt}>{re ? 'Approve selection' : 'Approve'}</Text></TouchableOpacity>
          {!re && <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={() => setM('send_back')} testID="ops-sendback"><Ionicons name="return-down-back-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Send back</Text></TouchableOpacity>}
          <TouchableOpacity style={[st.btnDanger, { flex: 1 }]} onPress={() => setM('reject')} testID="ops-reject"><Ionicons name="close" size={16} color="#DC2626" /><Text style={st.btnDangerTxt}>{re ? 'Decline' : 'Reject'}</Text></TouchableOpacity>
        </View>
      </>}
      {(can.edit || can.submit) && (
        <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
          {can.edit && <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={() => router.push(`/travel/new?edit=${d.trip_id}` as any)} testID="trip-edit"><Ionicons name="create-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{d.status === 'sent_back' ? 'Edit & resubmit' : 'Edit draft'}</Text></TouchableOpacity>}
          {can.submit && <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={submitDraft} disabled={busy} testID="trip-submit"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Submitting…' : 'Submit for approval'}</Text></TouchableOpacity>}
        </View>
      )}
      {can.withdraw && <TouchableOpacity onPress={() => setM('withdraw')} testID="trip-withdraw"><Text style={{ color: '#DC2626', fontWeight: '700', fontSize: 13 }}>Withdraw request</Text></TouchableOpacity>}
      <CommentSheet visible={!!m} title={m ? title[m] : ''} need={m === 'reject' || m === 'send_back'} danger={m === 'reject' || m === 'withdraw'}
        submitLabel={m === 'approve' ? 'Approve' : m === 'reject' ? (re ? 'Decline' : 'Reject') : m === 'send_back' ? 'Send back' : 'Withdraw'} onClose={() => setM(null)} onSubmit={go} testID="ops-sheet" />
    </View>
  );
}
