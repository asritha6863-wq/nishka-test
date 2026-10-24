import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity, Alert } from 'react-native';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

// pt.416 — my shift swap requests (incoming to accept / decline, outgoing to follow / withdraw)
export type Swap = { swap_id: string; requester: string; requester_name: string; colleague: string; colleague_name: string; my_date: string; their_date: string; status: string; reason?: string; reject_reason?: string; decline_reason?: string; role: string; can: Record<string, boolean>; labels: Record<string, Record<string, string>> };

const dd = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0'); };
const STATUS: Record<string, [string, string]> = { pending_colleague: ['#92400E', 'waiting for colleague'], pending_manager: ['#92400E', 'awaiting store manager'], approved: ['#047857', 'approved · roster updated'], rejected: ['#B91C1C', 'rejected by manager'], declined: ['#64748B', 'declined'], cancelled: ['#64748B', 'withdrawn'], expired: ['#64748B', 'expired — day passed'] };

export function SwapList({ swaps, employeeId, onChanged }: { swaps: Swap[]; employeeId: string; onChanged: () => void }) {
  if (!swaps.length) return null;
  const act = async (sw: Swap, action: string) => {
    const go = async (reason = '') => {
      try { await api.post(`/duty-roster/swaps/${sw.swap_id}/${action}`, { employee_id: employeeId, reason }); onChanged(); }
      catch (e: any) { const d = e?.response?.data?.detail; Alert.alert('Not possible', typeof d === 'string' ? d : 'Please try again'); }
    };
    if (action === 'accept') Alert.alert('Accept swap?', 'Your store manager still has to approve it.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Accept', onPress: () => go() }]);
    else if (action === 'decline') Alert.alert('Decline swap?', '', [{ text: 'Back', style: 'cancel' }, { text: 'Decline', style: 'destructive', onPress: () => go() }]);
    else go();
  };
  return (
    <View style={styles.card} testID="swap-list">
      <Text style={styles.title}>Shift swaps</Text>
      {swaps.map((sw) => {
        const me = sw.role === 'requester'; const other = me ? sw.colleague_name : sw.requester_name; const st = STATUS[sw.status] || ['#64748B', sw.status];
        const myNew = sw.labels?.[sw.my_date === sw.their_date ? 'my_date' : (me ? 'their_date' : 'my_date')]?.[employeeId];
        return (
          <View key={sw.swap_id} style={styles.row} testID={`swap-row-${sw.swap_id}`}>
            <Text style={styles.head}>{me ? `You ↔ ${other}` : `${other} ↔ you`} · {dd(sw.my_date)}{sw.their_date !== sw.my_date ? ` / ${dd(sw.their_date)}` : ''}</Text>
            <Text style={styles.sub}>{me ? 'You' : 'You would'} take <Text style={{ fontWeight: '700' }}>{myNew || '—'}</Text>{sw.reason ? ` · ${sw.reason}` : ''}</Text>
            <Text style={[styles.status, { color: st[0] }]} testID={`swap-status-${sw.swap_id}`}>{st[1]}{sw.reject_reason ? ` — ${sw.reject_reason}` : ''}</Text>
            <View style={styles.actions}>
              {sw.can.accept && <TouchableOpacity style={[styles.btn, { backgroundColor: '#047857' }]} onPress={() => act(sw, 'accept')} testID={`swap-accept-${sw.swap_id}`}><Text style={styles.btnText}>Accept</Text></TouchableOpacity>}
              {sw.can.decline && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => act(sw, 'decline')} testID={`swap-decline-${sw.swap_id}`}><Text style={[styles.btnText, { color: '#B91C1C' }]}>Decline</Text></TouchableOpacity>}
              {sw.can.cancel && <TouchableOpacity style={[styles.btn, styles.btnOutline]} onPress={() => act(sw, 'cancel')} testID={`swap-cancel-${sw.swap_id}`}><Text style={[styles.btnText, { color: '#64748B' }]}>Withdraw</Text></TouchableOpacity>}
            </View>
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
  sub: { fontSize: 12, color: '#475569', marginTop: 2 },
  status: { fontSize: 11.5, fontWeight: '700', marginTop: 3 },
  actions: { flexDirection: 'row', gap: 8, marginTop: 8 },
  btn: { borderRadius: 999, paddingHorizontal: 14, paddingVertical: 7, backgroundColor: Colors.primary },
  btnOutline: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#E2E8F0' },
  btnText: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
});
