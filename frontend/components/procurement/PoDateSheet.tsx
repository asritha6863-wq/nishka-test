/** pt.546 — back-dated PO date from the phone (Vibin, 007, Tharique, SuperAdmins): never a future date, reason required.
 *  The PO's creator gets a WhatsApp + e-mail + bell to issue it. pt.548 — issued POs too: a new version, the PDF is re-sent. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, Modal, ActivityIndicator } from 'react-native';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DateInput } from '../DateInput';
import { isoToDisplayDate } from '../../utils/dateFormat';

export type DatedPo = { po_id: string; number: string; po_date?: string | null; po_date_reason?: string; created_at?: string; status?: string; version?: number;
  po_date_limit?: { days?: number; from?: string; earliest?: string; note?: string } };

const uaeToday = () => new Date(Date.now() + 4 * 3600 * 1000).toISOString().slice(0, 10);
const daysAgo = (n: number) => new Date(Date.parse(`${uaeToday()}T00:00:00Z`) - n * 86400000).toISOString().slice(0, 10);
const QUICK: [string, number][] = [['Today', 0], ['3 days ago', 3], ['5 days ago', 5], ['7 days ago', 7], ['10 days ago', 10], ['14 days ago', 14]];

export function PoDateSheet({ po, onClose, onSaved }: { po: DatedPo | null; onClose: () => void; onSaved: (cleared: boolean) => void }) {
  const [date, setDate] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  // keyed on po_id: [id].tsx passes a fresh object each render — typed values must not be reset
  useEffect(() => { if (po) { setDate(po.po_date || ''); setReason(po.po_date_reason || ''); setErr(''); } }, [po?.po_id]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!po) return null;
  const future = !!date && date > uaeToday();
  const earliest = po.po_date_limit?.earliest || '';   // pt.549 — back-date limit (Settings, SuperAdmin / 007)
  const early = !!date && !!earliest && date < earliest;
  const send = async (body: { po_date: string; reason?: string }) => {
    setBusy(true); setErr('');
    try { await api.put(`/procurement/purchase-orders/${po.po_id}/po-date`, body); onClose(); onSaved(!body.po_date); }
    catch (e: any) { setErr(e?.response?.data?.detail || 'Could not save the PO date'); } finally { setBusy(false); }
  };
  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet} testID="po-date-sheet">
          <Text style={styles.title}>PO date · {po.number}</Text>
          <Text style={styles.sub}>Printed on the PO PDF instead of today. The real date stays in the history{po.created_at ? ` — created ${isoToDisplayDate(po.created_at.slice(0, 10))}` : ''}.{!po.status || po.status === 'draft' ? ' The PO creator is told to issue it.' : ''}</Text>
          {!!po.status && po.status !== 'draft' && <Text style={styles.warn} testID="po-date-issued-note">Already {po.status.replace('_', ' ')} — saving makes version {Number(po.version || 0) + 1}. Re-send the new PDF to the supplier afterwards.</Text>}
          <Text style={styles.label}>PO date</Text>
          <DateInput value={date} onChangeISO={setDate} style={styles.input} testID="po-date-input" placeholderTextColor="#9CA3AF" />
          <View style={styles.chips}>
            {QUICK.map(([l, n]) => {
              const off = !!earliest && daysAgo(n) < earliest;
              return (
                <TouchableOpacity key={l} disabled={off} style={[styles.chip, date === daysAgo(n) && styles.chipOn, off && { opacity: 0.35 }]} onPress={() => setDate(daysAgo(n))} testID={`po-date-quick-${n}`}>
                  <Text style={[styles.chipTxt, date === daysAgo(n) && { color: '#fff' }, off && { textDecorationLine: 'line-through' }]}>{l}</Text>
                </TouchableOpacity>
              );
            })}
          </View>
          {!!po.po_date_limit?.note && <Text style={[styles.limit, early && { color: '#B91C1C' }]} testID="po-date-limit">{early ? `${isoToDisplayDate(date)} is too far back. ` : ''}{po.po_date_limit.note}. Only SuperAdmin or 007 can change this limit.</Text>}
          {future && <Text style={styles.err}>The PO date cannot be in the future</Text>}
          <Text style={styles.label}>Reason</Text>
          <TextInput style={[styles.input, { minHeight: 56, textAlignVertical: 'top' }]} value={reason} onChangeText={setReason} multiline placeholder="e.g. Supplier asked for a PO dated before shipment" placeholderTextColor="#9CA3AF" testID="po-date-reason" />
          {!!err && <Text style={styles.err} testID="po-date-error">{err}</Text>}
          <View style={styles.row}>
            {!!po.po_date && (
              <TouchableOpacity style={styles.ghost} disabled={busy} onPress={() => send({ po_date: '' })} testID="po-date-clear"><Text style={styles.ghostTxt}>Use the real date</Text></TouchableOpacity>
            )}
            <View style={{ flex: 1 }} />
            <TouchableOpacity style={styles.ghost} onPress={onClose} testID="po-date-cancel"><Text style={styles.ghostTxt}>Cancel</Text></TouchableOpacity>
            <TouchableOpacity style={[styles.primary, (busy || !date || future || early || !reason.trim()) && { opacity: 0.5 }]} disabled={busy || !date || future || early || !reason.trim()} onPress={() => send({ po_date: date, reason })} testID="po-date-save">
              {busy ? <ActivityIndicator color="#fff" size="small" /> : <Text style={styles.primaryTxt}>Save PO date</Text>}
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(17,24,39,0.45)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: Colors.cardBackground, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, gap: 4, paddingBottom: 28 },
  title: { fontSize: 16, fontWeight: '900', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16 },
  label: { fontSize: 10.5, fontWeight: '800', color: Colors.textSecondary, marginTop: 10, marginBottom: 4 },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 9, fontSize: 14, color: Colors.textPrimary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  chip: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: Colors.background },
  chipOn: { backgroundColor: '#1F2937', borderColor: '#1F2937' },
  chipTxt: { fontSize: 11.5, fontWeight: '700', color: Colors.textSecondary },
  err: { fontSize: 11.5, color: '#B91C1C', fontWeight: '700', marginTop: 6 },
  limit: { fontSize: 11, color: Colors.textSecondary, fontWeight: '700', marginTop: 6 },
  warn: { fontSize: 11.5, color: '#B45309', fontWeight: '800', marginTop: 6, backgroundColor: '#FEF3C7', borderRadius: 8, padding: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 16 },
  ghost: { paddingHorizontal: 12, paddingVertical: 10, borderRadius: 10, borderWidth: 1, borderColor: Colors.border },
  ghostTxt: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  primary: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: 10, backgroundColor: Colors.primary, minWidth: 120, alignItems: 'center' },
  primaryTxt: { fontSize: 13, fontWeight: '900', color: '#fff' },
});
