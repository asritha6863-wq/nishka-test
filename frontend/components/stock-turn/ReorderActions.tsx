/**
 * pt.279 — Procurement shortcuts on a Stock Turn category row.
 * Slow / overstocked categories get "Raise PR" (opens New Requisition prefilled with the
 * stock-turn figures) and "Hold reorders" (a note stored per store+category that is shown
 * on the row and flagged on any PR raised for it). Only the procurement team / admins can
 * act; everyone else just sees an existing hold note.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, Modal, TextInput, StyleSheet, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import { showAlert, confirmDialog } from '../../utils/dialog';

export interface Hold { hold_id: string; branch: string; category: string; note: string; by: string; by_name?: string; at: string; until?: string | null }

export function useReorderHolds() {
  const [holds, setHolds] = useState<Hold[]>([]);
  const [canManage, setCanManage] = useState(false);
  const reload = useCallback(async () => {
    try {
      const r = (await api.get('/procurement/reorder-holds', { timeout: 15000 })).data;
      setHolds(r.holds || []); setCanManage(!!r.can_manage);
    } catch { setHolds([]); setCanManage(false); }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  const holdFor = useCallback((branch: string, category: string) =>
    holds.find((h) => h.branch === String(branch).toUpperCase() && h.category === String(category).toUpperCase()), [holds]);
  return { holds, canManage, reload, holdFor };
}

/** Category-level health used for the shortcut: slow = turn below ½ goal, overstock = avg stock above the proposal. */
export function categoryFlags(c: any, unit: 'wt' | 'pcs', goal: number) {
  const turn = unit === 'wt' ? c.stock_turn_wt : c.stock_turn_pcs;
  const avg = unit === 'wt' ? c.avg_stock_wt : c.avg_stock_pcs;
  const prop = unit === 'wt' ? c.proposal_stock_wt : c.proposal_stock_pcs;
  const slow = turn != null && turn < (goal || 4) * 0.5;
  const overstock = !!prop && prop > 0 && !!avg && avg > prop;
  return { turn, avg, prop, slow, overstock };
}

const fmtDDMMYYYY = (iso?: string) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');

interface Props { branch: string; row: any; unit: 'wt' | 'pcs'; goal: number; fromISO: string; toISO: string; hold?: Hold; canManage: boolean; onChanged: () => void }

export function ReorderActions({ branch, row, unit, goal, fromISO, toISO, hold, canManage, onChanged }: Props) {
  const router = useRouter();
  const [noteOpen, setNoteOpen] = useState(false);
  const [note, setNote] = useState('');
  const [until, setUntil] = useState('');
  const [busy, setBusy] = useState(false);
  const f = categoryFlags(row, unit, goal);
  if (!hold && !(canManage && (f.slow || f.overstock))) return null;
  const u = row.unit || (unit === 'wt' ? 'g' : 'pcs');
  const status = f.slow && f.overstock ? 'Slow + overstocked' : f.slow ? 'Slow' : f.overstock ? 'Overstocked' : 'On hold';
  const num = (v: any, d = 1) => (v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));

  const raisePR = () => router.push({
    pathname: '/procurement/new-requisition',
    params: {
      branch, stock_category: row.category, line: `Stock review – ${row.category}`,
      justification: `Stock Turn ${fmtDDMMYYYY(fromISO)}–${fmtDDMMYYYY(toISO)} · ${row.category} @ ${branch}: turn ${num(f.turn, 2)}× vs goal ${num(goal, 1)}× (${status.toLowerCase()}); avg stock ${num(f.avg)} ${u} vs proposal ${num(f.prop)} ${u}; sold ${num(unit === 'wt' ? row.sales_wt : row.sales_pcs)} ${u}.`,
      turn: String(f.turn ?? ''), goal: String(goal ?? ''), avg_stock: String(f.avg ?? ''), proposal: String(f.prop ?? ''), unit: u, from: fromISO, to: toISO, status,
    },
  } as any);

  const saveHold = async () => {
    let untilISO: string | null = null;
    if (until.trim()) {
      const m = until.trim().match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/);
      if (!m) { showAlert('Check the date', 'Hold-until must be DD/MM/YYYY.'); return; }
      untilISO = `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`;
    }
    setBusy(true);
    try {
      await api.post('/procurement/reorder-holds', { branch, category: row.category, note: note.trim(), until: untilISO }, { timeout: 15000 });
      setNoteOpen(false); setNote(''); setUntil(''); onChanged();
    } catch (e: any) { showAlert('Could not set the hold', e?.response?.data?.detail || 'Please try again.'); }
    finally { setBusy(false); }
  };
  const release = async () => {
    if (!hold || !(await confirmDialog('Release hold?', `Reorders for ${row.category} at ${branch} will be allowed again.`, 'Release'))) return;
    setBusy(true);
    try { await api.delete(`/procurement/reorder-holds/${hold.hold_id}`, { timeout: 15000 }); onChanged(); }
    catch (e: any) { showAlert('Could not release the hold', e?.response?.data?.detail || 'Please try again.'); }
    finally { setBusy(false); }
  };

  return (
    <View style={[s.wrap, hold && s.wrapHold]} testID={`st-reorder-${branch}-${row.category}`}>
      <Ionicons name={hold ? 'pause-circle' : 'cart-outline'} size={14} color={hold ? '#B45309' : '#0F6E9E'} />
      <View style={{ flex: 1 }}>
        <Text style={[s.title, hold && { color: '#92400E' }]} testID={`st-reorder-status-${branch}-${row.category}`}>
          {hold ? `Reorders on hold · ${hold.by_name || hold.by} · ${fmtDDMMYYYY(hold.at)}` : `${status} — procurement action`}
          {!!hold?.until && <Text style={{ color: '#B45309' }} testID={`st-hold-until-${branch}-${row.category}`}> · till {fmtDDMMYYYY(hold.until)}</Text>}
        </Text>
        {!!hold?.note && <Text style={s.note} testID={`st-hold-note-${branch}-${row.category}`}>“{hold.note}”</Text>}
      </View>
      {canManage && (
        <View style={s.btns}>
          <TouchableOpacity style={s.btn} onPress={raisePR} disabled={busy} testID={`st-raise-pr-${branch}-${row.category}`}>
            <Ionicons name="add-circle-outline" size={13} color="#0F6E9E" /><Text style={s.btnTxt}>Raise PR</Text>
          </TouchableOpacity>
          {hold ? (
            <TouchableOpacity style={[s.btn, s.btnAmber]} onPress={release} disabled={busy} testID={`st-release-hold-${branch}-${row.category}`}>
              {busy ? <ActivityIndicator size="small" color="#92400E" /> : <><Ionicons name="play-circle-outline" size={13} color="#92400E" /><Text style={[s.btnTxt, { color: '#92400E' }]}>Release</Text></>}
            </TouchableOpacity>
          ) : (
            <TouchableOpacity style={[s.btn, s.btnAmber]} onPress={() => setNoteOpen(true)} disabled={busy} testID={`st-hold-${branch}-${row.category}`}>
              <Ionicons name="pause-circle-outline" size={13} color="#92400E" /><Text style={[s.btnTxt, { color: '#92400E' }]}>Hold reorders</Text>
            </TouchableOpacity>
          )}
        </View>
      )}
      <Modal visible={noteOpen} transparent animationType="fade" onRequestClose={() => setNoteOpen(false)}>
        <View style={s.overlay}>
          <View style={s.card} testID="st-hold-modal">
            <Text style={s.cardTitle}>Hold reorders · {row.category}</Text>
            <Text style={s.cardSub}>{branch} · turn {num(f.turn, 2)}× vs goal {num(goal, 1)}× · avg {num(f.avg)} {u} vs proposal {num(f.prop)} {u}</Text>
            <TextInput style={s.input} value={note} onChangeText={setNote} multiline placeholder="Why are reorders on hold? (shown on the row and on any PR for this category)" placeholderTextColor="#9CA3AF" testID="st-hold-note-input" />
            <TextInput style={[s.input, { minHeight: 0 }]} value={until} onChangeText={setUntil} placeholder="Hold until DD/MM/YYYY (optional — lifts itself the day after)" placeholderTextColor="#9CA3AF" keyboardType="numbers-and-punctuation" testID="st-hold-until-input" />
            <View style={s.cardBtns}>
              <TouchableOpacity style={s.cancel} onPress={() => setNoteOpen(false)} testID="st-hold-cancel"><Text style={s.cancelTxt}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity style={s.confirm} onPress={saveHold} disabled={busy} testID="st-hold-confirm">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={s.confirmTxt}>Put on hold</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: '#EFF6FF', borderTopWidth: 1, borderTopColor: '#DBEAFE' },
  wrapHold: { backgroundColor: '#FFFBEB', borderTopColor: '#FDE68A' },
  title: { fontSize: 11, fontWeight: '700', color: '#1E40AF' },
  note: { fontSize: 11, color: '#92400E', marginTop: 1, fontStyle: 'italic' },
  btns: { flexDirection: 'row', gap: 6 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 9, paddingVertical: 5, borderRadius: 999, borderWidth: 1, borderColor: '#BFDBFE', backgroundColor: '#fff' },
  btnAmber: { borderColor: '#FDE68A' },
  btnTxt: { fontSize: 11, fontWeight: '800', color: '#0F6E9E' },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 20 },
  card: { backgroundColor: '#fff', borderRadius: 16, padding: 16, gap: 8 },
  cardTitle: { fontSize: 15, fontWeight: '800', color: '#1A1A2E' },
  cardSub: { fontSize: 11.5, color: '#64748B' },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, padding: 10, minHeight: 70, fontSize: 13, color: '#1A1A2E', textAlignVertical: 'top' },
  cardBtns: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8, marginTop: 4 },
  cancel: { paddingHorizontal: 14, paddingVertical: 9, borderRadius: 10 },
  cancelTxt: { fontSize: 13, fontWeight: '700', color: '#64748B' },
  confirm: { paddingHorizontal: 14, paddingVertical: 9, borderRadius: 10, backgroundColor: '#B45309', minWidth: 110, alignItems: 'center' },
  confirmTxt: { fontSize: 13, fontWeight: '800', color: '#fff' },
});
