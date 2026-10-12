/** pt.354 — travel desk & Accounts actions on the phone: options · booking · e-tickets / voucher / vendor invoice · changes & cancellation · bill · clear / return */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { DateInput } from '../../DateInput';
import { st, notify, postFile, Chips, Field, CommentSheet, TRAVEL_BLUE } from '../shared';
import { OptionsEditor } from './OptionsEditor';
import { BookingSheet, BillSheet } from './BookingBillSheets';

const num = (v: any) => (v === '' || v == null ? 0 : Number(v) || 0);
const CHANGE_TYPES = [{ key: 'date_change', label: 'Date change' }, { key: 'name_correction', label: 'Name correction' }, { key: 'cancellation', label: 'Cancel trip' }, { key: 'other', label: 'Other' }];

const Btn = ({ icon, label, onPress, ghost, danger, testID, disabled }: { icon: any; label: string; onPress: () => void; ghost?: boolean; danger?: boolean; testID: string; disabled?: boolean }) => (
  <TouchableOpacity style={[danger ? st.btnDanger : ghost ? st.btnGhost : st.btn, { flexGrow: 1, flexBasis: '45%' }, disabled && { opacity: 0.5 }]} onPress={onPress} disabled={disabled} testID={testID}>
    <Ionicons name={icon} size={16} color={danger ? '#DC2626' : ghost ? TRAVEL_BLUE : '#fff'} /><Text style={danger ? st.btnDangerTxt : ghost ? st.btnGhostTxt : st.btnTxt}>{label}</Text>
  </TouchableOpacity>
);

function Uploader({ d, reload }: { d: any; reload: () => void }) {
  const [kind, setKind] = useState<'eticket' | 'voucher' | 'vendor_invoice' | 'other'>('eticket');
  const [eid, setEid] = useState<string>((d.travelers || []).find((t: any) => t.status !== 'removed')?.employee_id || '');
  const [busy, setBusy] = useState(false);
  const lines = (d.travelers || []).filter((t: any) => t.status !== 'removed');
  const pick = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(true);
      const q = `kind=${kind}` + (kind === 'eticket' ? `&traveler=${eid}` : '');
      await postFile(`/travel/requests/${d.trip_id}/files?${q}`, r.assets[0].uri, r.assets[0].name, r.assets[0].mimeType || 'application/pdf');
      notify('Uploaded', kind === 'eticket' ? 'E-ticket shared with the traveler' : 'Document uploaded'); reload();
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload'); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 8, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10 }} testID="desk-uploader">
      <Text style={st.label}>Upload document</Text>
      <Chips options={[{ key: 'eticket', label: 'E-ticket' }, { key: 'voucher', label: 'Hotel voucher' }, { key: 'vendor_invoice', label: 'Vendor invoice' }, { key: 'other', label: 'Other' }]} value={kind} onChange={(k) => setKind(k as any)} testID="desk-upload-kind" />
      {kind === 'eticket' && lines.length > 1 && <Chips options={lines.map((t: any) => ({ key: t.employee_id, label: t.name.split(' ')[0] }))} value={eid} onChange={setEid} testID="desk-upload-traveler" />}
      <TouchableOpacity style={st.btnGhost} onPress={pick} disabled={busy} testID="desk-upload-pick"><Ionicons name="cloud-upload-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{busy ? 'Uploading…' : 'Choose PDF / photo & upload'}</Text></TouchableOpacity>
    </View>
  );
}

function ChangeForm({ d, reload, onClose }: { d: any; reload: () => void; onClose: () => void }) {
  const [type, setType] = useState(d.can?.cancel ? 'date_change' : 'other');
  const [note, setNote] = useState('');
  const [penalty, setPenalty] = useState('');
  const [refund, setRefund] = useState('');
  const [busy, setBusy] = useState(false);
  const types = CHANGE_TYPES.filter((t) => t.key !== 'cancellation' || d.can?.cancel);
  const send = async () => {
    if (note.trim().length < 3) { notify('Missing', type === 'cancellation' ? 'Give the cancellation reason' : 'Describe the change'); return; }
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/changes`, { type, note: note.trim(), penalty: num(penalty), refund: num(refund) }); notify('Recorded', type === 'cancellation' ? 'Trip cancelled' : 'Change recorded'); reload(); onClose(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not record'); } finally { setBusy(false); }
  };
  return (
    <View style={{ gap: 8, borderWidth: 1, borderColor: type === 'cancellation' ? '#FCA5A5' : Colors.border, borderRadius: 12, padding: 10 }} testID="desk-change-form">
      <Chips options={types} value={type} onChange={setType} testID="desk-change-type" />
      <TextInput style={[st.input, { minHeight: 56, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholder={type === 'cancellation' ? 'Reason for cancelling' : 'What changed?'} placeholderTextColor={Colors.textDisabled} testID="desk-change-note" />
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Field label="Penalty"><TextInput style={st.input} value={penalty} onChangeText={(x) => setPenalty(x.replace(/[^\d.]/g, ''))} keyboardType="decimal-pad" placeholderTextColor={Colors.textDisabled} testID="desk-change-penalty" /></Field>
        <Field label="Refund"><TextInput style={st.input} value={refund} onChangeText={(x) => setRefund(x.replace(/[^\d.]/g, ''))} keyboardType="decimal-pad" placeholderTextColor={Colors.textDisabled} testID="desk-change-refund" /></Field>
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity style={[type === 'cancellation' ? st.btnDanger : st.btn, { flex: 1 }]} onPress={send} disabled={busy} testID="desk-change-send"><Text style={type === 'cancellation' ? st.btnDangerTxt : st.btnTxt}>{busy ? 'Saving…' : type === 'cancellation' ? 'Cancel the trip' : 'Record change'}</Text></TouchableOpacity>
        <TouchableOpacity style={st.btnGhost} onPress={onClose} testID="desk-change-close"><Text style={st.btnGhostTxt}>Close</Text></TouchableOpacity>
      </View>
    </View>
  );
}

function AccountsBar({ d, reload }: { d: any; reload: () => void }) {
  const [mode, setMode] = useState<'paid' | 'return' | null>(null);
  const [ref, setRef] = useState('');
  const [paidOn, setPaidOn] = useState('');
  const go = async (comment: string) => {
    if (mode === 'paid' && !ref.trim()) throw { response: { data: { detail: 'Payment reference is required' } } };
    await api.post(`/travel/requests/${d.trip_id}/bill/decide`, { action: mode, comment, payment_ref: ref.trim(), paid_on: paidOn || null });
    notify('Done', mode === 'paid' ? 'Bill cleared — trip closed' : 'Bill returned to the travel desk'); reload();
  };
  return (
    <View style={{ gap: 8 }} testID="accounts-bar">
      <Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>Accounts · bill {d.bill?.bill_no}</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Field label="Payment reference" required><TextInput style={st.input} value={ref} onChangeText={setRef} placeholder="TRF-2026-…" placeholderTextColor={Colors.textDisabled} testID="acc-payment-ref" /></Field>
        <Field label="Paid on"><DateInput value={paidOn} onChangeISO={setPaidOn} style={st.input} testID="acc-paid-on" /></Field>
      </View>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity style={[st.btn, { flex: 1, backgroundColor: '#16A34A' }]} onPress={() => setMode('paid')} testID="acc-paid-btn"><Ionicons name="checkmark-done-outline" size={16} color="#fff" /><Text style={st.btnTxt}>Mark paid</Text></TouchableOpacity>
        <TouchableOpacity style={[st.btnDanger, { flex: 1 }]} onPress={() => setMode('return')} testID="acc-return-btn"><Ionicons name="return-down-back-outline" size={16} color="#DC2626" /><Text style={st.btnDangerTxt}>Return to desk</Text></TouchableOpacity>
      </View>
      <CommentSheet visible={!!mode} title={mode === 'paid' ? `Mark ${d.bill?.bill_no} as paid` : 'Return the bill to the travel desk'} hint={mode === 'paid' ? `Reference: ${ref || '—'}` : 'Tell the desk what to correct.'} need={mode === 'return'} danger={mode === 'return'} submitLabel={mode === 'paid' ? 'Mark paid' : 'Return'} onClose={() => setMode(null)} onSubmit={go} testID="acc-sheet" />
    </View>
  );
}

export function DeskPanel({ d, me, reload }: { d: any; me: any; reload: () => void }) {
  const can = d.can || {};
  const [sheet, setSheet] = useState<'options' | 'book' | 'bill' | null>(null);
  const [upload, setUpload] = useState(false);
  const [change, setChange] = useState(false);
  const show = can.options || can.book || can.upload_docs || can.changes || can.cancel || can.submit_bill || can.accounts_decide;
  if (!show) return null;
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: '#7C3AED' }]} testID="desk-panel">
      <Text style={st.section}>{can.accounts_decide && !can.options && !can.book ? 'Accounts' : 'Travel desk'}</Text>
      {(can.options || can.book || can.upload_docs || can.changes || can.cancel || can.submit_bill) && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {can.options && <Btn icon="list-outline" label={d.options?.sent_at ? 'Resend options' : 'Enter options'} onPress={() => setSheet('options')} testID="desk-options-btn" />}
          {can.book && <Btn icon="airplane-outline" label={d.booking ? 'Update booking' : 'Record booking'} onPress={() => setSheet('book')} ghost={!!d.booking} testID="desk-book-btn" disabled={d.status === 'pending_reapproval'} />}
          {can.upload_docs && <Btn icon="cloud-upload-outline" label={upload ? 'Hide upload' : 'Upload e-ticket / voucher'} onPress={() => setUpload((s) => !s)} ghost testID="desk-upload-btn" />}
          {(can.changes || can.cancel) && <Btn icon="swap-vertical-outline" label={change ? 'Hide change' : can.cancel ? 'Change / cancel' : 'Record change'} onPress={() => setChange((s) => !s)} ghost testID="desk-change-btn" />}
          {can.submit_bill && <Btn icon="receipt-outline" label={d.bill?.status === 'returned' ? 'Resubmit bill' : 'Bill to Accounts'} onPress={() => setSheet('bill')} testID="desk-bill-btn" />}
        </View>
      )}
      {d.status === 'pending_reapproval' && can.book && <Text style={st.hint}>Waiting for the Operations Head to re-approve the selection before booking.</Text>}
      {upload && can.upload_docs && <Uploader d={d} reload={reload} />}
      {change && (can.changes || can.cancel) && <ChangeForm d={d} reload={reload} onClose={() => setChange(false)} />}
      {can.accounts_decide && <AccountsBar d={d} reload={reload} />}
      {sheet === 'options' && <OptionsEditor d={d} visible onClose={() => setSheet(null)} onDone={reload} />}
      {sheet === 'book' && <BookingSheet d={d} visible onClose={() => setSheet(null)} onDone={reload} />}
      {sheet === 'bill' && <BillSheet d={d} me={me} visible onClose={() => setSheet(null)} onDone={reload} />}
    </View>
  );
}
