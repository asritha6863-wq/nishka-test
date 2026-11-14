/** pt.517 / pt.519 — supplier payments on POs: Finance head approves / rejects (reason) · Accounts records the payment (bank reference + payment slip, required). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Modal, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DhText } from '../Dirham';
import { ddmmyyyy } from './shared';
import { pickDoc, postFile, Snap } from '../travel/shared';

const money = (n: number) => `AED ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`; // exact amount for approve / pay

export type PayReq = { req_id: string; number: string; po_number: string; supplier_name: string; branch?: string; kind: 'advance' | 'balance' | 'full'; pct?: number | null; amount: number; note?: string; requested_by?: { name?: string }; requested_at?: string; approved_by?: { name?: string } | null };
const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };
const kindText = (r: PayReq) => `${KIND[r.kind]}${r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''}`;

function Btn({ label, icon, onPress, tone, busy, disabled, testID }: { label: string; icon: any; onPress: () => void; tone: 'ok' | 'bad' | 'plain'; busy?: boolean; disabled?: boolean; testID: string }) {
  const fill = tone === 'ok' ? { backgroundColor: '#0F766E', borderColor: '#0F766E' } : tone === 'bad' ? { borderColor: '#B91C1C' } : { borderColor: Colors.border };
  const color = tone === 'ok' ? '#fff' : tone === 'bad' ? '#B91C1C' : Colors.textPrimary;
  return (
    <TouchableOpacity style={[s.btn, fill, disabled && { opacity: 0.5 }]} disabled={disabled} onPress={onPress} testID={testID}>
      {busy ? <ActivityIndicator size="small" color={color} /> : <Ionicons name={icon} size={14} color={color} />}<Text style={[s.btnTxt, { color }]}>{label}</Text>
    </TouchableOpacity>
  );
}

export function PaymentApprovals({ toApprove, toPay, onDone }: { toApprove: PayReq[]; toPay: PayReq[]; onDone: () => void }) {
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const [sheet, setSheet] = useState<{ mode: 'reject' | 'pay'; r: PayReq } | null>(null);
  const [text, setText] = useState('');
  const [note, setNote] = useState('');
  const [slip, setSlip] = useState<{ file_id: string; name: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  if (!toApprove.length && !toPay.length && !msg) return null;
  const call = async (r: PayReq, path: string, body: object) => {
    setBusy(r.req_id); setMsg('');
    try { const res = await api.post(`/procurement/payment-requests/${r.req_id}/${path}`, body, { timeout: 60000 }); setMsg(res.data?.message || 'Done'); setSheet(null); onDone(); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not save'); }
    finally { setBusy(''); }
  };
  const open = (mode: 'reject' | 'pay', r: PayReq) => { setText(''); setNote(''); setSlip(null); setSheet({ mode, r }); };
  const attach = async (source: 'file' | 'photo' | 'camera') => {
    const snap: Snap | null = await pickDoc(source);
    if (!snap) return;
    setUploading(true); setMsg('');
    try { const r = await postFile('/procurement/attachments', snap.uri, snap.name, snap.type); setSlip({ file_id: r.file_id, name: r.name || snap.name }); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not upload the slip'); }
    finally { setUploading(false); }
  };
  const row = (r: PayReq, pay: boolean) => (
    <View key={r.req_id} style={s.item} testID={`pay-${pay ? 'make' : 'approve'}-${r.number}`}>
      <View style={s.top}><Text style={s.num}>{r.number}</Text><Text style={s.tag}>{kindText(r)}</Text><DhText style={s.amt} text={money(r.amount)} /></View>
      <Text style={s.meta} numberOfLines={1}>{r.supplier_name} · {r.po_number}{r.branch ? ` · ${r.branch}` : ''}</Text>
      <Text style={s.meta} numberOfLines={2}>Asked by {r.requested_by?.name || '—'}{r.requested_at ? ` · ${ddmmyyyy(r.requested_at)}` : ''}{r.approved_by?.name ? ` · approved by ${r.approved_by.name}` : ''}{r.note ? ` · ${r.note}` : ''}</Text>
      <View style={s.btns}>
        {pay ? <Btn label="Mark paid" icon="checkmark-done" tone="ok" onPress={() => open('pay', r)} disabled={!!busy} testID={`pay-mark-btn-${r.number}`} /> : <>
          <Btn label="Approve" icon="checkmark" tone="ok" busy={busy === r.req_id} disabled={!!busy} onPress={() => call(r, 'approve', {})} testID={`pay-approve-btn-${r.number}`} />
          <Btn label="Reject" icon="close" tone="bad" disabled={!!busy} onPress={() => open('reject', r)} testID={`pay-reject-btn-${r.number}`} />
        </>}
      </View>
    </View>
  );
  const ok = sheet?.mode === 'pay' ? text.trim().length > 0 && !!slip : text.trim().length >= 3;
  return (
    <View style={s.card} testID="pay-approvals">
      {toApprove.length > 0 && <Text style={s.title}>{toApprove.length} supplier payment{toApprove.length === 1 ? '' : 's'} waiting for your approval</Text>}
      {toApprove.map((r) => row(r, false))}
      {toPay.length > 0 && <Text style={[s.title, toApprove.length > 0 && { marginTop: 12 }]}>{toPay.length} approved payment{toPay.length === 1 ? '' : 's'} to make</Text>}
      {toPay.map((r) => row(r, true))}
      {!!msg && <Text style={s.msg} testID="pay-approvals-msg">{msg}</Text>}
      <Modal visible={!!sheet} transparent animationType="fade" onRequestClose={() => setSheet(null)}>
        <View style={s.bg}>
          <View style={s.modal} testID={sheet?.mode === 'pay' ? 'pay-mark-modal' : 'pay-reject-modal'}>
            <Text style={s.title}>{sheet?.mode === 'pay' ? `Mark ${sheet?.r.number} as paid` : `Reject ${sheet?.r.number}`}</Text>
            <Text style={s.sub}>{sheet?.mode === 'pay' ? `${sheet && kindText(sheet.r)} to ${sheet?.r.supplier_name}. Attach the payment slip — the buyer and the supplier are told on WhatsApp and e-mail, with the slip attached.` : `It goes back to ${sheet?.r.requested_by?.name || 'the buyer'} with your reason.`}</Text>
            <TextInput style={s.input} value={text} onChangeText={setText} placeholder={sheet?.mode === 'pay' ? 'Bank / transfer reference (required)' : 'Reason (required)'} placeholderTextColor="#9CA3AF" multiline={sheet?.mode !== 'pay'} testID={sheet?.mode === 'pay' ? 'pay-mark-ref' : 'pay-reject-note'} />
            {sheet?.mode === 'pay' && <TextInput style={[s.input, { minHeight: 44 }]} value={note} onChangeText={setNote} placeholder="Note (optional)" placeholderTextColor="#9CA3AF" testID="pay-mark-note" />}
            {sheet?.mode === 'pay' && (
              <View style={{ marginTop: 10 }} testID="pay-mark-slip">
                <Text style={s.slipLbl}>Payment slip (required)</Text>
                {slip ? <Text style={s.slipName} testID="pay-mark-slip-name" numberOfLines={1}>{slip.name}</Text> : <Text style={s.slipNeed} testID="pay-mark-slip-required">Attach the PDF or a photo of the transfer before confirming.</Text>}
                <View style={s.btns}>
                  <Btn label={slip ? 'Replace file' : 'PDF / file'} icon="document-attach-outline" tone="plain" busy={uploading} disabled={uploading || !!busy} onPress={() => attach('file')} testID="pay-mark-slip-file" />
                  <Btn label="Photo" icon="image-outline" tone="plain" disabled={uploading || !!busy} onPress={() => attach('photo')} testID="pay-mark-slip-photo" />
                  <Btn label="Camera" icon="camera-outline" tone="plain" disabled={uploading || !!busy} onPress={() => attach('camera')} testID="pay-mark-slip-camera" />
                </View>
              </View>
            )}
            <View style={s.btns}>
              <Btn label="Back" icon="arrow-back" tone="plain" onPress={() => setSheet(null)} testID="pay-sheet-cancel" />
              <Btn label={sheet?.mode === 'pay' ? 'Confirm paid' : 'Reject'} icon={sheet?.mode === 'pay' ? 'checkmark-done' : 'close'} tone={sheet?.mode === 'pay' ? 'ok' : 'bad'} busy={!!busy} disabled={!ok || !!busy}
                onPress={() => sheet && (sheet.mode === 'pay' ? call(sheet.r, 'paid', { payment_ref: text.trim(), note: note.trim() || undefined, file_id: slip?.file_id }) : call(sheet.r, 'reject', { note: text.trim() }))} testID="pay-sheet-confirm" />
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: '#ECFDF5', borderRadius: 14, borderWidth: 1, borderColor: '#A7F3D0', padding: 12 },
  title: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  sub: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 4 },
  msg: { fontSize: 12, fontWeight: '700', color: '#0F766E', marginTop: 8 },
  item: { backgroundColor: '#fff', borderRadius: 10, padding: 10, marginTop: 8, borderWidth: 1, borderColor: '#A7F3D0' },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  tag: { fontSize: 10.5, fontWeight: '700', color: '#92400E', backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 1 },
  amt: { marginLeft: 'auto', fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  btns: { flexDirection: 'row', gap: 8, marginTop: 10, flexWrap: 'wrap' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderRadius: 9, paddingHorizontal: 12, paddingVertical: 7 },
  btnTxt: { fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  bg: { flex: 1, backgroundColor: 'rgba(17,24,39,0.55)', justifyContent: 'center', padding: 18 },
  modal: { backgroundColor: '#fff', borderRadius: 14, padding: 16, maxWidth: 520, width: '100%', alignSelf: 'center' },
  slipLbl: { fontSize: 12, fontWeight: '800', color: Colors.textPrimary },
  slipName: { fontSize: 12, color: '#0F766E', fontWeight: '700', marginTop: 3 },
  slipNeed: { fontSize: 11.5, color: '#B91C1C', marginTop: 3 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 10, padding: 10, minHeight: 60, fontSize: 13, color: Colors.textPrimary, textAlignVertical: 'top', marginTop: 10 },
});
