/** pt.517 / pt.519 — supplier payments on POs: Finance head approves / rejects (reason) · Accounts records the payment.
 * pt.568 — one tap 'Mark paid' (recorded at once); the bank reference + payment slip are still required — the payment advice to the
 * buyer and the supplier goes only once they are added ('Add reference + slip'). 'Paid with slip' does both in one go. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Modal, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { DhText } from '../Dirham';
import { ddmmyyyy } from './shared';
import { pickDoc, postFile, Snap } from '../travel/shared';
import { ApproveAllBar } from './ApproveAllBar';

const money = (n: number, cur?: string) => `${cur || 'AED'} ${Number(n || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`; // exact amount for approve / pay

export type PayReq = { req_id: string; number: string; po_number: string; supplier_name: string; branch?: string; kind: 'advance' | 'balance' | 'full'; pct?: number | null; amount: number; currency?: string; note?: string; requested_by?: { name?: string }; requested_at?: string; approved_by?: { name?: string } | null; paid_at?: string; waiting_wd?: number };
type Mode = 'reject' | 'pay' | 'proof';
const KIND = { advance: 'Advance', balance: 'Balance', full: 'Full payment' };
const kindText = (r: PayReq) => `${KIND[r.kind]}${r.pct ? ` ${String(r.pct).replace(/\.0+$/, '')}%` : ''}`;

export function Btn({ label, icon, onPress, tone, busy, disabled, testID }: { label: string; icon: any; onPress: () => void; tone: 'ok' | 'bad' | 'plain'; busy?: boolean; disabled?: boolean; testID: string }) {
  const fill = tone === 'ok' ? { backgroundColor: '#0F766E', borderColor: '#0F766E' } : tone === 'bad' ? { borderColor: '#B91C1C' } : { borderColor: Colors.border };
  const color = tone === 'ok' ? '#fff' : tone === 'bad' ? '#B91C1C' : Colors.textPrimary;
  return (
    <TouchableOpacity style={[s.btn, fill, disabled && { opacity: 0.5 }]} disabled={disabled} onPress={onPress} testID={testID}>
      {busy ? <ActivityIndicator size="small" color={color} /> : <Ionicons name={icon} size={14} color={color} />}<Text style={[s.btnTxt, { color }]}>{label}</Text>
    </TouchableOpacity>
  );
}

function SlipPicker({ slip, uploading, busy, onAttach }: { slip: { name: string } | null; uploading: boolean; busy: boolean; onAttach: (src: 'file' | 'photo' | 'camera') => void }) {
  return (
    <View style={{ marginTop: 10 }} testID="pay-mark-slip">
      <Text style={s.slipLbl}>Payment slip (required)</Text>
      {slip ? <Text style={s.slipName} testID="pay-mark-slip-name" numberOfLines={1}>{slip.name}</Text> : <Text style={s.slipNeed} testID="pay-mark-slip-required">Attach the PDF or a photo of the transfer before confirming.</Text>}
      <View style={s.btns}>
        <Btn label={slip ? 'Replace file' : 'PDF / file'} icon="document-attach-outline" tone="plain" busy={uploading} disabled={uploading || busy} onPress={() => onAttach('file')} testID="pay-mark-slip-file" />
        <Btn label="Photo" icon="image-outline" tone="plain" disabled={uploading || busy} onPress={() => onAttach('photo')} testID="pay-mark-slip-photo" />
        <Btn label="Camera" icon="camera-outline" tone="plain" disabled={uploading || busy} onPress={() => onAttach('camera')} testID="pay-mark-slip-camera" />
      </View>
    </View>
  );
}

const SHEET: Record<Mode, { title: string; confirm: string; path: string }> = {
  reject: { title: 'Reject', confirm: 'Reject', path: 'reject' },
  pay: { title: 'Paid with slip', confirm: 'Confirm paid', path: 'paid' },
  proof: { title: 'Reference + slip', confirm: 'Save & send advice', path: 'proof' },
};

export function PaymentApprovals({ toApprove, toPay, toProof = [], onDone, onBulk }: { toApprove: PayReq[]; toPay: PayReq[]; toProof?: PayReq[]; onDone: () => void; onBulk?: (msg: string) => void | Promise<void> }) {
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const [sheet, setSheet] = useState<{ mode: Mode; r: PayReq } | null>(null);
  const [text, setText] = useState('');
  const [note, setNote] = useState('');
  const [slip, setSlip] = useState<{ file_id: string; name: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  if (!toApprove.length && !toPay.length && !toProof.length && !msg) return null;
  const call = async (r: PayReq, path: string, body: object) => {
    setBusy(r.req_id); setMsg('');
    try { const res = await api.post(`/procurement/payment-requests/${r.req_id}/${path}`, body, { timeout: 60000 }); setMsg(res.data?.message || 'Done'); setSheet(null); onDone(); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not save'); }
    finally { setBusy(''); }
  };
  const open = (mode: Mode, r: PayReq) => { setText(''); setNote(''); setSlip(null); setMsg(''); setSheet({ mode, r }); };
  const attach = async (source: 'file' | 'photo' | 'camera') => {
    const snap: Snap | null = await pickDoc(source);
    if (!snap) return;
    setUploading(true); setMsg('');
    try { const r = await postFile('/procurement/attachments', snap.uri, snap.name, snap.type); setSlip({ file_id: r.file_id, name: r.name || snap.name }); }
    catch (e: any) { setMsg(e?.response?.data?.detail || 'Could not upload the slip'); }
    finally { setUploading(false); }
  };
  const row = (r: PayReq, kind: 'approve' | 'make' | 'proof') => (
    <View key={r.req_id} style={[s.item, kind === 'proof' && s.itemProof]} testID={`pay-${kind}-${r.number}`}>
      <View style={s.top}><Text style={s.num}>{r.number}</Text><Text style={s.tag}>{kindText(r)}</Text><DhText style={s.amt} text={money(r.amount, r.currency)} /></View>
      <Text style={s.meta} numberOfLines={1}>{r.supplier_name} · {r.po_number}{r.branch ? ` · ${r.branch}` : ''}</Text>
      <Text style={s.meta} numberOfLines={2}>{kind === 'proof' ? `Marked paid ${ddmmyyyy(r.paid_at)} — the payment advice waits for the reference + slip` : `Asked by ${r.requested_by?.name || '—'}${r.requested_at ? ` · ${ddmmyyyy(r.requested_at)}` : ''}${r.approved_by?.name ? ` · approved by ${r.approved_by.name}` : ''}${r.note ? ` · ${r.note}` : ''}`}</Text>
      {typeof r.waiting_wd === 'number' && kind !== 'proof' && <Text style={[s.wait, r.waiting_wd >= 5 ? s.red : r.waiting_wd >= 3 ? s.amber : null]} testID={`pay-wait-${r.number}`}>Waiting {r.waiting_wd} working day{r.waiting_wd === 1 ? '' : 's'}</Text>}
      <View style={s.btns}>
        {kind === 'make' && <>
          <Btn label="Mark paid" icon="checkmark-done" tone="ok" busy={busy === r.req_id} disabled={!!busy} onPress={() => call(r, 'paid', { later: true })} testID={`pay-mark-btn-${r.number}`} />
          <Btn label="Paid with slip" icon="document-attach-outline" tone="plain" disabled={!!busy} onPress={() => open('pay', r)} testID={`pay-slip-now-btn-${r.number}`} />
        </>}
        {kind === 'proof' && <Btn label="Add reference + slip" icon="attach" tone="ok" disabled={!!busy} onPress={() => open('proof', r)} testID={`pay-proof-btn-${r.number}`} />}
        {kind === 'approve' && <>
          <Btn label="Approve" icon="checkmark" tone="ok" busy={busy === r.req_id} disabled={!!busy} onPress={() => call(r, 'approve', {})} testID={`pay-approve-btn-${r.number}`} />
          <Btn label="Reject" icon="close" tone="bad" disabled={!!busy} onPress={() => open('reject', r)} testID={`pay-reject-btn-${r.number}`} />
        </>}
      </View>
    </View>
  );
  const withSlip = sheet?.mode !== 'reject';
  const ok = withSlip ? text.trim().length > 0 && !!slip : text.trim().length >= 3;
  const meta = sheet ? SHEET[sheet.mode] : null;
  return (
    <View style={s.card} testID="pay-approvals">
      {toApprove.length > 0 && <Text style={s.title}>{toApprove.length} supplier payment{toApprove.length === 1 ? '' : 's'} waiting for your approval</Text>}
      <ApproveAllBar kind="payments" items={toApprove.map((r) => ({ id: r.req_id, number: r.number, sub: `${r.supplier_name} · ${money(r.amount, r.currency)}` }))} onDone={(m) => (onBulk ? onBulk(m) : (setMsg(m), onDone()))} />
      {toApprove.map((r) => row(r, 'approve'))}
      {toPay.length > 0 && <Text style={[s.title, toApprove.length > 0 && { marginTop: 12 }]} testID="pay-make-title">{toPay.length} approved payment{toPay.length === 1 ? '' : 's'} to make</Text>}
      {toPay.length > 0 && <Text style={s.sub}>Tap “Mark paid” the moment the transfer is done — then add the bank reference + slip so the buyer and the supplier get the payment advice.</Text>}
      {toPay.map((r) => row(r, 'make'))}
      {toProof.length > 0 && <Text style={[s.title, { marginTop: 12 }]} testID="pay-proof-title">{toProof.length} paid — reference + slip still to add</Text>}
      {toProof.map((r) => row(r, 'proof'))}
      {!!msg && <Text style={s.msg} testID="pay-approvals-msg">{msg}</Text>}
      <Modal visible={!!sheet} transparent animationType="fade" onRequestClose={() => setSheet(null)}>
        <View style={s.bg}>
          <View style={s.modal} testID={sheet?.mode === 'reject' ? 'pay-reject-modal' : 'pay-mark-modal'}>
            <Text style={s.title}>{meta?.title} · {sheet?.r.number}</Text>
            <Text style={s.sub}>{withSlip ? `${sheet && kindText(sheet.r)} to ${sheet?.r.supplier_name}. The buyer and the supplier are told on WhatsApp and e-mail, with the slip attached.` : `It goes back to ${sheet?.r.requested_by?.name || 'the buyer'} with your reason.`}</Text>
            <TextInput style={s.input} value={text} onChangeText={setText} placeholder={withSlip ? 'Bank / transfer reference (required)' : 'Reason (required)'} placeholderTextColor="#9CA3AF" multiline={!withSlip} testID={withSlip ? 'pay-mark-ref' : 'pay-reject-note'} />
            {withSlip && <TextInput style={[s.input, { minHeight: 44 }]} value={note} onChangeText={setNote} placeholder="Note (optional)" placeholderTextColor="#9CA3AF" testID="pay-mark-note" />}
            {withSlip && <SlipPicker slip={slip} uploading={uploading} busy={!!busy} onAttach={attach} />}
            {!!msg && <Text style={[s.msg, { color: '#B91C1C' }]} testID="pay-sheet-msg">{msg}</Text>}
            <View style={s.btns}>
              <Btn label="Back" icon="arrow-back" tone="plain" onPress={() => setSheet(null)} testID="pay-sheet-cancel" />
              <Btn label={meta?.confirm || ''} icon={withSlip ? 'checkmark-done' : 'close'} tone={withSlip ? 'ok' : 'bad'} busy={!!busy} disabled={!ok || !!busy}
                onPress={() => sheet && meta && call(sheet.r, meta.path, withSlip ? { payment_ref: text.trim(), note: note.trim() || undefined, file_id: slip?.file_id } : { note: text.trim() })} testID="pay-sheet-confirm" />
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
  itemProof: { borderColor: '#FCD34D', backgroundColor: '#FFFBEB' },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  num: { fontSize: 13, fontWeight: '800', color: Colors.textPrimary },
  tag: { fontSize: 10.5, fontWeight: '700', color: '#92400E', backgroundColor: '#FEF3C7', borderRadius: 6, paddingHorizontal: 6, paddingVertical: 1 },
  amt: { marginLeft: 'auto', fontSize: 12.5, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 3 },
  wait: { fontSize: 11, fontWeight: '800', color: '#0F766E', marginTop: 4 },
  amber: { color: '#B45309' },
  red: { color: '#B91C1C' },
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
