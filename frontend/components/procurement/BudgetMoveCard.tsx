/** pt.630 — the budget a request is paid from; its approvers and the Procurement team move it to another category's budget. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

export type BudgetChoice = { category_id: string; name: string };
export type BudgetMoved = { by?: { name?: string }; note?: string } | null;

export function BudgetMoveCard({ prId, name, itemCategory, moved, canMove, choices, onDone }: {
  prId: string; name: string; itemCategory?: string; moved?: BudgetMoved; canMove: boolean; choices: BudgetChoice[]; onDone: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [pick, setPick] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  if (!canMove && !moved) return null;
  const close = () => { setOpen(false); setPick(''); setErr(''); };
  const save = async () => {
    setBusy(true); setErr('');
    try { await api.post(`/procurement/requisitions/${prId}/budget`, { category_id: pick }, { timeout: 60000 }); close(); onDone(); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not change the budget'); }
    finally { setBusy(false); }
  };
  return (
    <View style={s.card} testID="pr-budget-move">
      <Text style={s.title} testID="pr-budget-paid-from">Paid from the {name} budget</Text>
      {!!moved && <Text style={s.sub} testID="pr-budget-moved-by">Item category {itemCategory || '—'} · moved by {moved.by?.name || 'an approver'}{moved.note ? ` — “${moved.note}”` : ''}</Text>}
      {canMove && !open && (
        <TouchableOpacity style={s.btn} onPress={() => setOpen(true)} testID="pr-budget-move-btn">
          <Ionicons name="swap-horizontal" size={14} color="#0F766E" />
          <Text style={s.btnTxt}>Change budget</Text>
        </TouchableOpacity>
      )}
      {open && (
        <>
          <Text style={s.sub}>Pay it from another budget — the item stays under {itemCategory || 'its category'}.</Text>
          <View style={s.chips}>
            {choices.map((c) => (
              <TouchableOpacity key={c.category_id} style={[s.chip, pick === c.category_id && s.chipOn]} onPress={() => setPick(c.category_id)} testID={`pr-budget-choice-${c.category_id}`}>
                <Text style={[s.chipTxt, pick === c.category_id && { color: '#fff' }]}>{c.name}</Text>
              </TouchableOpacity>
            ))}
          </View>
          {!!err && <Text style={s.err} testID="pr-budget-move-error">{err}</Text>}
          <View style={s.row}>
            <TouchableOpacity style={s.btn} onPress={close} testID="pr-budget-move-cancel"><Text style={s.btnTxt}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={[s.btn, s.save, (!pick || busy) && { opacity: 0.5 }]} disabled={!pick || busy} onPress={save} testID="pr-budget-move-save">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={[s.btnTxt, { color: '#fff' }]}>Use this budget</Text>}
            </TouchableOpacity>
          </View>
        </>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  card: { gap: 4, backgroundColor: '#F0FDFA', borderWidth: 1, borderColor: '#99F6E4', borderRadius: 10, padding: 10, marginTop: 8 },
  title: { fontSize: 12.5, fontWeight: '800', color: '#115E59' },
  sub: { fontSize: 11.5, color: '#475569', lineHeight: 16 },
  btn: { alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 5, borderWidth: 1, borderColor: '#0F766E', borderRadius: 9, paddingHorizontal: 11, paddingVertical: 7, marginTop: 4 },
  btnTxt: { fontSize: 12, fontWeight: '800', color: '#0F766E' },
  save: { backgroundColor: '#0F766E' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 },
  chip: { borderWidth: 1, borderColor: '#CBD5E1', backgroundColor: '#fff', borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 },
  chipOn: { backgroundColor: '#0F766E', borderColor: '#0F766E' },
  chipTxt: { fontSize: 12, fontWeight: '700', color: '#334155' },
  row: { flexDirection: 'row', gap: 8 },
  err: { fontSize: 12, fontWeight: '700', color: '#B91C1C' },
});
