/** pt.516 — purchase orders whose approval box is mine (Checked and Verified by → Approved by, in turn): Approve · Reject (reason) · PDF. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Modal, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';
import { DhText } from '../Dirham';
import { money, ddmmyyyy } from './shared';
import { ApproveAllBar } from './ApproveAllBar';
import { DownloadOnly } from '../DownloadOnly';

export type PoToApprove = { po_id: string; number: string; pr_number?: string; branch: string; supplier?: { name?: string }; total: number; lines: { description: string; qty: number; unit?: string }[]; line_count: number; my_label: string; asked_at?: string; prepared_by?: string };

export function PoApprovals({ rows, onDone, onBulk, canPoDocs }: { rows: PoToApprove[]; onDone: () => void; onBulk?: (msg: string) => void | Promise<void>; canPoDocs?: boolean }) {
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const [reject, setReject] = useState<PoToApprove | null>(null);
  const [note, setNote] = useState('');
  if (!rows.length) return null;
  const decide = async (po: PoToApprove, action: 'approve' | 'reject', reason = '') => {
    setBusy(po.po_id); setMsg('');
    try { const r = await api.post(`/procurement/purchase-orders/${po.po_id}/approval/${action}`, { note: reason || undefined }, { timeout: 60000 }); setMsg(r.data?.message || 'Done'); setReject(null); setNote(''); onDone(); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not save your decision'); }
    finally { setBusy(''); }
  };
  return (
    <View style={s.card} testID="po-approvals">
      <Text style={s.title}>{rows.length} purchase order{rows.length === 1 ? '' : 's'} waiting for your approval</Text>
      <Text style={s.sub}>Each signature box approves in turn — the PO goes to the supplier only after the last one.</Text>
      <ApproveAllBar kind="pos" items={rows.map((po) => ({ id: po.po_id, number: po.number, sub: `${po.supplier?.name || 'Supplier'} · ${money(po.total)}` }))} onDone={(m) => (onBulk ? onBulk(m) : (setMsg(m), onDone()))} />
      {!!msg && <Text style={s.msg} testID="po-approvals-msg">{msg}</Text>}
      {rows.map((po) => (
        <View key={po.po_id} style={s.item} testID={`po-approve-${po.number}`}>
          <View style={s.top}>
            <Text style={s.num}>{po.number}</Text>
            <Text style={s.branch}>{po.branch}</Text>
            <DhText style={s.amt} text={money(po.total)} />
          </View>
          <Text style={s.meta} numberOfLines={1}>{po.supplier?.name || 'Supplier'} · your box: <Text style={{ fontWeight: '800', color: '#92400E' }}>{po.my_label}</Text></Text>
          <Text style={s.lines} numberOfLines={2}>{po.lines.map((l) => `${l.description} × ${l.qty}`).join(' · ')}{po.line_count > po.lines.length ? ` … +${po.line_count - po.lines.length}` : ''}</Text>
          <Text style={s.meta}>Prepared by {po.prepared_by || '—'}{po.asked_at ? ` · asked ${ddmmyyyy(po.asked_at)}` : ''}</Text>
          <View style={s.btns}>
            <TouchableOpacity style={[s.btn, { backgroundColor: '#0F766E', borderColor: '#0F766E' }]} disabled={!!busy} onPress={() => decide(po, 'approve')} testID={`po-approve-btn-${po.number}`}>
              {busy === po.po_id ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark" size={14} color="#fff" />}<Text style={[s.btnTxt, { color: '#fff' }]}>Approve</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[s.btn, { borderColor: '#B91C1C' }]} disabled={!!busy} onPress={() => { setNote(''); setReject(po); }} testID={`po-reject-btn-${po.number}`}>
              <Ionicons name="close" size={14} color="#B91C1C" /><Text style={[s.btnTxt, { color: '#B91C1C' }]}>Reject</Text>
            </TouchableOpacity>
            <DownloadOnly allow={!!canPoDocs}><TouchableOpacity style={[s.btn, { borderColor: Colors.border }]} onPress={() => openAuthedUrl(`${api.defaults.baseURL}/procurement/purchase-orders/${po.po_id}/pdf`, true)} testID={`po-pdf-btn-${po.number}`}>
              <Ionicons name="document-text-outline" size={14} color={Colors.textPrimary} /><Text style={s.btnTxt}>PDF</Text>
            </TouchableOpacity></DownloadOnly>
          </View>
        </View>
      ))}
      <Modal visible={!!reject} transparent animationType="fade" onRequestClose={() => setReject(null)}>
        <View style={s.bg}>
          <View style={s.modal} testID="po-reject-modal">
            <Text style={s.title}>Reject {reject?.number}</Text>
            <Text style={s.sub}>It goes back to {reject?.prepared_by || 'the preparer'} with your reason; after the fix every box approves again.</Text>
            <TextInput style={s.input} value={note} onChangeText={setNote} placeholder="Reason (required)" placeholderTextColor="#9CA3AF" multiline testID="po-reject-note" />
            <View style={s.btns}>
              <TouchableOpacity style={[s.btn, { borderColor: Colors.border }]} onPress={() => setReject(null)} testID="po-reject-cancel"><Text style={s.btnTxt}>Back</Text></TouchableOpacity>
              <TouchableOpacity style={[s.btn, { backgroundColor: '#B91C1C', borderColor: '#B91C1C' }, note.trim().length < 3 && { opacity: 0.5 }]} disabled={note.trim().length < 3 || !!busy} onPress={() => reject && decide(reject, 'reject', note.trim())} testID="po-reject-confirm">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Text style={[s.btnTxt, { color: '#fff' }]}>Reject</Text>}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#FFFBEB', borderRadius: 14, borderWidth: 1, borderColor: '#FDE68A', padding: 12 },
  title: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
  msg: { fontSize: 12, fontWeight: '700', color: '#0F766E', marginTop: 8 },
  item: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: '#FDE68A' },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  branch: { fontSize: 10.5, fontWeight: '700', color: '#0F6E9E', backgroundColor: '#E4F1F8', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 1 },
  amt: { marginLeft: 'auto', fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  lines: { fontSize: 12, color: Colors.textPrimary, marginTop: 4 },
  btns: { flexDirection: 'row', gap: 8, marginTop: 10, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 9, paddingHorizontal: 12, paddingVertical: 7 },
  btnTxt: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  bg: { flex: 1, backgroundColor: 'rgba(17,24,39,0.55)', justifyContent: 'center', padding: 18 },
  modal: { backgroundColor: '#fff', borderRadius: 14, padding: 16, maxWidth: 520, width: '100%', alignSelf: 'center' },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 70, fontSize: 13, color: Colors.textPrimary, textAlignVertical: 'top', marginTop: 10 },
});
