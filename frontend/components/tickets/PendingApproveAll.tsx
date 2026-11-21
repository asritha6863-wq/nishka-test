/** pt.568 — Pending Approval tab: one confirm approves every ticket waiting for me, or tick some and approve only those. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';

type T = { ticket_id: string; title?: string };

export function PendingApproveAll({ tickets, renderCard, onDone }: { tickets: T[]; renderCard: (t: any) => React.ReactNode; onDone: (msg: string) => void }) {
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const run = async (ids: string[] | null) => {
    const n = ids ? ids.length : tickets.length;
    if (!(await confirmDialog(`Approve ${n} ticket${n === 1 ? '' : 's'}?`, ids ? 'Only the ticked tickets are approved — each goes on to its team.' : 'Every ticket waiting for your approval is approved — each goes on to its team.', 'Approve'))) return;
    setBusy(true); setMsg('');
    try {
      const r = (await api.post('/tickets/approve-all', ids ? { ticket_ids: ids } : {}, { timeout: 90000 })).data;
      setPicked([]); setPicking(false); onDone(r.message || 'Approved');
    } catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not approve'); }
    finally { setBusy(false); }
  };
  return (
    <View testID="pending-approve-all">
      <View style={s.bar}>
        <Text style={s.count} testID="pending-approve-count">{tickets.length} waiting for you</Text>
        <TouchableOpacity style={s.ghost} onPress={() => { setPicking(!picking); setPicked([]); }} disabled={busy} testID="pending-select-toggle">
          <Ionicons name={picking ? 'close' : 'checkbox-outline'} size={15} color={Colors.textPrimary} /><Text style={s.ghostTxt}>{picking ? 'Cancel' : 'Select'}</Text>
        </TouchableOpacity>
        {picking
          ? <TouchableOpacity style={[s.ok, !picked.length && { opacity: 0.5 }]} disabled={busy || !picked.length} onPress={() => run(picked)} testID="pending-approve-selected">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={15} color="#fff" />}<Text style={s.okTxt}>Approve {picked.length || ''} selected</Text></TouchableOpacity>
          : tickets.length > 1 && <TouchableOpacity style={s.ok} disabled={busy} onPress={() => run(null)} testID="pending-approve-all-btn">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark-done" size={15} color="#fff" />}<Text style={s.okTxt}>Approve all {tickets.length}</Text></TouchableOpacity>}
      </View>
      {!!msg && <Text style={[s.msg, { color: "#B91C1C" }]} testID="pending-approve-error">{msg}</Text>}
      {tickets.map((t) => picking ? (
        <TouchableOpacity key={t.ticket_id} style={s.pickRow} onPress={() => toggle(t.ticket_id)} testID={`pending-pick-${t.ticket_id}`}>
          <Ionicons name={picked.includes(t.ticket_id) ? 'checkbox' : 'square-outline'} size={22} color={picked.includes(t.ticket_id) ? '#0F766E' : '#9CA3AF'} />
          <View style={{ flex: 1 }} pointerEvents="none">{renderCard(t)}</View>
        </TouchableOpacity>
      ) : <React.Fragment key={t.ticket_id}>{renderCard(t)}</React.Fragment>)}
    </View>
  );
}

const s = StyleSheet.create({
  bar: { flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#ECFDF5', borderWidth: 1, borderColor: '#A7F3D0', borderRadius: 12, padding: 10, marginBottom: 10, flexWrap: 'wrap' },
  count: { flex: 1, fontSize: 13.5, fontWeight: '800', color: '#065F46' },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff', borderRadius: 9, paddingHorizontal: 10, paddingVertical: 7 },
  ghostTxt: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  ok: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0F766E', borderRadius: 9, paddingHorizontal: 12, paddingVertical: 7 },
  okTxt: { fontSize: 12.5, fontWeight: '800', color: '#fff' },
  msg: { fontSize: 12.5, fontWeight: '700', color: '#0F766E', marginBottom: 8 },
  pickRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
});
