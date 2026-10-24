import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Alert, TextInput } from 'react-native';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

// pt.416 — my shift swap requests (incoming to accept / decline, outgoing to follow / withdraw); pt.418 `manage` = store manager approves / rejects
export type Swap = { swap_id: string; branch?: string; requester: string; requester_name: string; colleague: string; colleague_name: string; my_date: string; their_date: string; status: string; reason?: string; reject_reason?: string; decline_reason?: string; role: string; can: Record<string, boolean>; labels: Record<string, Record<string, string>> };

const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); };
const STATUS: Record<string, [string, string]> = { pending_colleague: ['#92400E', 'waiting for colleague'], pending_manager: ['#92400E', 'awaiting store manager'], approved: ['#047857', 'approved · roster updated'], rejected: ['#B91C1C', 'rejected by manager'], declined: ['#64748B', 'declined'], cancelled: ['#64748B', 'withdrawn'], expired: ['#64748B', 'expired — day passed'] };

export function SwapList({ swaps, employeeId, onChanged, manage }: { swaps: Swap[]; employeeId: string; onChanged: () => void; manage?: boolean }) {
  const [rejecting, setRejecting] = React.useState<string | null>(null);
  const [reason, setReason] = React.useState('');
  if (!swaps.length) return null;
  const go = async (sw: Swap, action: string, r = '') => {
    try { await api.post(`/duty-roster/swaps/${sw.swap_id}/${action}`, { employee_id: employeeId, reason: r }); setRejecting(null); setReason(''); onChanged(); }
    catch (e: any) { const d = e?.response?.data?.detail; Alert.alert('Not possible', typeof d === 'string' ? d : 'Please try again'); }
  };
  const act = (sw: Swap, action: string) => {
    if (action === 'accept') Alert.alert('Accept swap?', 'Your store manager still has to approve it.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Accept', onPress: () => go(sw, 'accept') }]);
    else if (action === 'decline') Alert.alert('Decline swap?', '', [{ text: 'Back', style: 'cancel' }, { text: 'Decline', style: 'destructive', onPress: () => go(sw, 'decline') }]);
    else if (action === 'approve') Alert.alert('Approve swap?', 'Both staff get the updated duty on WhatsApp and in the app.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Approve', onPress: () => go(sw, 'approve') }]);
    else go(sw, action);
  };
  return (
    <View style={styles.card} testID="swap-list">
      {!manage && <Text style={styles.title}>Shift swaps</Text>}
      {swaps.map((sw) => {
        const me = sw.role === 'requester'; const other = me ? sw.colleague_name : sw.requester_name; const st = STATUS[sw.status] || ['#64748B', sw.status];
        const myNew = sw.labels?.[sw.my_date === sw.their_date ? 'my_date' : (me ? 'their_date' : 'my_date')]?.[employeeId];
        const same = sw.my_date === sw.their_date;
        return (
          <View key={sw.swap_id} style={styles.row} testID={`swap-row-${sw.swap_id}`}>
            <Text style={styles.head}>{manage ? `${sw.requester_name} ↔ ${sw.colleague_name}` : me ? `You ↔ ${other}` : `${other} ↔ you`} · {dd(sw.my_date)}{!same ? ` / ${dd(sw.their_date)}` : ''}</Text>
            {manage ? (
              <Text style={styles.sub}>{dd(sw.my_date)}: {sw.requester_name.split(' ')[0]} → <Text style={{ fontWeight: '700' }}>{sw.labels?.my_date?.[sw.requester] || '—'}</Text>, {sw.colleague_name.split(' ')[0]} → <Text style={{ fontWeight: '700' }}>{sw.labels?.my_date?.[sw.colleague] || '—'}</Text>{!same ? `\n${dd(sw.their_date)}: ${sw.requester_name.split(' ')[0]} → ${sw.labels?.their_date?.[sw.requester] || '—'}, ${sw.colleague_name.split(' ')[0]} → ${sw.labels?.their_date?.[sw.colleague] || '—'}` : ''}{sw.reason ? `\nReason: ${sw.reason}` : ''}</Text>
            ) : (
              <Text style={styles.sub}>{me ? 'You' : 'You would'} take <Text style={{ fontWeight: '700' }}>{myNew || '—'}</Text>{sw.reason ? ` · ${sw.reason}` : ''}</Text>
            )}
            <Text style={[styles.status, { color: st[0] }]} testID={`swap-status-${sw.swap_id}`}>{st[1]}{sw.reject_reason ? ` — ${sw.reject_reason}` : ''}</Text>
            <View style={styles.actions}>
              {sw.can.accept && <TouchableOpacity style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => act(sw, 'accept')} testID={`swap-accept-${sw.swap_id}`}><Text style={styles.btnText}>Accept</Text></TouchableOpacity>}
              {sw.can.decline && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => act(sw, 'decline')} testID={`swap-decline-${sw.swap_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Decline</Text></TouchableOpacity>}
              {sw.can.cancel && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => act(sw, 'cancel')} testID={`swap-cancel-${sw.swap_id}`}><Text style={[styles.btnText, { color: '#64748B' }]}>Withdraw</Text></TouchableOpacity>}
              {sw.can.approve && <TouchableOpacity style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => act(sw, 'approve')} testID={`swap-approve-${sw.swap_id}`}><Text style={styles.btnText}>Approve</Text></TouchableOpacity>}
              {sw.can.reject && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => setRejecting(rejecting === sw.swap_id ? null : sw.swap_id)} testID={`swap-reject-${sw.swap_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Reject</Text></TouchableOpacity>}
            </View>
            {rejecting === sw.swap_id && (
              <View style={styles.rejectBox}>
                <TextInput value={reason} onChangeText={setReason} placeholder="Reason for rejecting (required)" style={styles.input} testID={`swap-reject-reason-${sw.swap_id}`} />
                <TouchableOpacity disabled={!reason.trim()} onPress={() => go(sw, 'reject', reason.trim())} style={[styles.btn, { backgroundColor: '#B91C1C', opacity: reason.trim() ? 1 : 0.5 }]} testID={`swap-reject-send-${sw.swap_id}`}><Text style={styles.btnText}>Send</Text></TouchableOpacity>
              </View>
            )}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: '#fff', borderRadius: 14, borderWidth: 1, borderColor: '#E2E8F0', padding: 12, marginBottom: 14 },
  title: { fontSize: 13, fontWeight: '800', color: '#334155', marginBottom: 4 },
  row: { paddingVertical: 8, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  head: { fontSize: 13.5, fontWeight: '700', color: '#1E293B' },
  sub: { fontSize: 12, color: '#475569', marginTop: 2, lineHeight: 17 },
  status: { fontSize: 11.5, fontWeight: '700', marginTop: 3 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 8, flexWrap: 'wrap' },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 7, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  rejectBox: { flexDirection: 'row', gap: 8, alignItems: 'center', marginTop: 8 },
  input: { flex: 1, borderWidth: 1, borderColor: '#E2E8F0', borderRadius: 10, padding: 9, fontSize: 13, color: '#1E293B' },
});
