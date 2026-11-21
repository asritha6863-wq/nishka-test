/** pt.569 — Approve all on a phone approval list (requests / POs / supplier payments): one confirm for everything, or tick some. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';

export type BulkKind = 'requisitions' | 'pos' | 'payments';
type Item = { id: string; number: string; sub: string };

export function ApproveAllBar({ kind, items, onDone }: { kind: BulkKind; items: Item[]; onDone: (msg: string) => void | Promise<void> }) {
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  if (items.length < 2) return null;
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const run = async (ids: string[] | null) => {
    const n = ids ? ids.length : items.length;
    if (!(await confirmDialog(`Approve ${n}?`, `${ids ? 'Only the ticked ones are' : 'Every one in this list is'} approved, as if you pressed Approve on each. Anything that needs a note is left for you to open.`, 'Approve'))) return;
    setBusy(true); setErr('');
    try { const r = (await api.post('/procurement/approvals/approve-all', { kind, ids: ids || undefined }, { timeout: 120000 })).data; setPicked([]); setPicking(false); await onDone(r.message || 'Approved'); }   // busy until the list has reloaded — no second tap on the old count
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not approve'); }
    finally { setBusy(false); }
  };
  return (
    <View style={s.bar} testID={`bulk-${kind}`}>
      <View style={s.row}>
        <TouchableOpacity style={s.ghost} onPress={() => { setPicking(!picking); setPicked([]); }} disabled={busy} testID={`bulk-${kind}-select`}>
          <Ionicons name={picking ? 'close' : 'checkbox-outline'} size={14} color={Colors.textPrimary} /><Text style={s.ghostTxt}>{picking ? 'Cancel' : 'Select'}</Text>
        </TouchableOpacity>
        {picking
          ? <TouchableOpacity style={[s.ok, !picked.length && { opacity: 0.5 }]} disabled={busy || !picked.length} onPress={() => run(picked)} testID={`bulk-${kind}-approve-selected`}>
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={14} color="#fff" />}<Text style={s.okTxt}>Approve {picked.length || ''} selected</Text></TouchableOpacity>
          : <TouchableOpacity style={s.ok} disabled={busy} onPress={() => run(null)} testID={`bulk-${kind}-approve-all`}>
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark-done" size={14} color="#fff" />}<Text style={s.okTxt}>Approve all {items.length}</Text></TouchableOpacity>}
      </View>
      {picking && items.map((it) => (
        <TouchableOpacity key={it.id} style={s.pick} onPress={() => toggle(it.id)} testID={`bulk-${kind}-pick-${it.number}`}>
          <Ionicons name={picked.includes(it.id) ? 'checkbox' : 'square-outline'} size={20} color={picked.includes(it.id) ? '#0F766E' : '#9CA3AF'} />
          <Text style={s.pickTxt} numberOfLines={1}><Text style={{ fontWeight: '800' }}>{it.number}</Text> · {it.sub}</Text>
        </TouchableOpacity>
      ))}
      {!!err && <Text style={s.err} testID={`bulk-${kind}-error`}>{err}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  bar: { marginTop: 8 },
  row: { flexDirection: 'row', gap: 8, flexWrap: 'wrap' },
  ghost: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff', borderRadius: 9, paddingHorizontal: 10, paddingVertical: 6 },
  ghostTxt: { fontSize: 12, fontWeight: '800', color: Colors.textPrimary },
  ok: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0F766E', borderRadius: 9, paddingHorizontal: 12, paddingVertical: 6 },
  okTxt: { fontSize: 12, fontWeight: '800', color: '#fff' },
  pick: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: '#F1F5F9' },
  pickTxt: { flex: 1, fontSize: 12.5, color: Colors.textPrimary },
  err: { fontSize: 12, fontWeight: '700', color: '#B91C1C', marginTop: 6 },
});
