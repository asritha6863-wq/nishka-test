/** pt.353 — after approval: booking summary + itinerary share · hotel voucher / attachments · changes · the bill & payment */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Share } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as DocumentPicker from 'expo-document-picker';
import Colors from '../../constants/Colors';
import { api, openAuthedUrl } from '../../services/api';
import { st, notify, openFile, postFile, apiBase, Amt, CurText, Pill, KV, Chips, ddmmyyyy, dateTime, TRAVEL_BLUE } from './shared';

const CHANGE_TYPES = [{ key: 'date_change', label: 'Date change' }, { key: 'name_correction', label: 'Name correction' }, { key: 'cancellation', label: 'Cancellation' }, { key: 'other', label: 'Other' }];
const FILE_LABEL: Record<string, string> = { voucher: 'Hotel voucher', attachment: 'Attachment', vendor_invoice: 'Vendor invoice', other: 'Document' };
const BILL_COLOR: Record<string, string> = { submitted: '#7C3AED', returned: '#D97706', paid: '#16A34A' };

function RaiseChange({ d, reload }: { d: any; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const [type, setType] = useState('date_change');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async () => {
    if (note.trim().length < 3) { notify('Error', 'Describe the change'); return; }
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/changes`, { type, note: note.trim() }); notify('Sent', 'The travel desk has been told about the change'); setOpen(false); setNote(''); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not raise the change'); } finally { setBusy(false); }
  };
  if (!open) return <TouchableOpacity style={st.btnGhost} onPress={() => setOpen(true)} testID="change-open"><Ionicons name="swap-vertical-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Raise a change / cancellation</Text></TouchableOpacity>;
  return (
    <View style={{ gap: 8, borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10 }} testID="change-form">
      <Chips options={CHANGE_TYPES} value={type} onChange={setType} testID="change-type" />
      <TextInput style={[st.input, { minHeight: 60, textAlignVertical: 'top' }]} value={note} onChangeText={setNote} multiline placeholder="What needs to change?" placeholderTextColor={Colors.textDisabled} testID="change-note" />
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={send} disabled={busy} testID="change-send"><Text style={st.btnTxt}>{busy ? 'Sending…' : 'Send to the desk'}</Text></TouchableOpacity>
        <TouchableOpacity style={st.btnGhost} onPress={() => setOpen(false)} testID="change-cancel"><Text style={st.btnGhostTxt}>Cancel</Text></TouchableOpacity>
      </View>
    </View>
  );
}

export function BookingCard({ d, reload }: { d: any; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const can = d.can || {};
  const bk = d.booking;
  const files: any[] = d.files || [];
  const changes: any[] = d.changes || [];
  const b = d.bill;
  if (!bk && !files.length && !changes.length && !b && !can.attach && !can.raise_change) return null;
  const attach = async () => {
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/*'], multiple: false, copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) return;
      setBusy(true);
      await postFile(`/travel/requests/${d.trip_id}/files?kind=attachment`, r.assets[0].uri, r.assets[0].name, r.assets[0].mimeType || 'application/pdf');
      reload();
    } catch (e: any) { notify('Upload failed', e?.response?.data?.detail || 'Could not upload'); } finally { setBusy(false); }
  };
  const share = async () => { try { await Share.share({ message: d.itinerary, title: `Itinerary ${d.number}` }); } catch { /* cancelled */ } };
  return (
    <>
      {bk && (
        <View style={st.card} testID="booking-card">
          <Text style={st.section}>Booking</Text>
          {bk.flight && <KV k="Flight" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.v}>PNR {bk.flight.pnr} · {bk.flight.airline} ·</Text><Amt v={bk.flight.cost} cur={d.currency} size={13} /></View>} testID="booking-flight" />}
          {bk.hotel && <KV k="Hotel" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.v}>{bk.hotel.name} · confirmation {bk.hotel.confirmation_no} ·</Text><Amt v={bk.hotel.cost} cur={d.currency} size={13} /></View>} testID="booking-hotel" />}
          {bk.other && <KV k="Other charges" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4 }}><Amt v={bk.other.cost} cur={d.currency} size={13} /><Text style={st.v}>{bk.other.note}</Text></View>} />}
          <KV k="Actual total" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Amt v={bk.actual_total} cur={d.currency} size={14} testID="booking-total" />{d.currency !== 'AED' && <><Text style={st.hint}>≈</Text><Amt v={bk.actual_total_aed} size={12} bold={false} color={Colors.textSecondary} /></>}</View>} />
          <KV k="Note" v={bk.note} />
          {!!d.itinerary && <>
            <View style={{ backgroundColor: '#F8FAFC', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: Colors.border }}><Text style={{ fontSize: 12, color: Colors.textPrimary, lineHeight: 18 }} testID="booking-itinerary">{d.itinerary}</Text></View>
            <TouchableOpacity style={st.btnGhost} onPress={share} testID="booking-share"><Ionicons name="share-social-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Share itinerary</Text></TouchableOpacity>
          </>}
          {can.trip_pack && <TouchableOpacity style={st.btn} onPress={() => openAuthedUrl(`${apiBase()}/travel/requests/${d.trip_id}/trip-pack.pdf`)} testID="trip-pack-btn"><Ionicons name="document-text-outline" size={16} color="#fff" /><Text style={st.btnTxt}>Download trip pack (PDF)</Text></TouchableOpacity>}
        </View>
      )}

      {(files.length > 0 || can.attach) && (
        <View style={st.card} testID="documents-card">
          <Text style={st.section}>Documents</Text>
          {files.length === 0 && <Text style={st.hint}>No shared documents yet. E-tickets appear under each traveler.</Text>}
          {files.map((f) => (
            <TouchableOpacity key={f.file_id} style={st.row} onPress={() => openFile(f.file_id)} testID={`trip-file-${f.file_id}`}>
              <Ionicons name={f.kind === 'voucher' ? 'bed-outline' : 'document-attach-outline'} size={18} color={TRAVEL_BLUE} /><View style={{ flex: 1, marginLeft: 8 }}><Text style={{ fontSize: 13, color: Colors.textPrimary }}>{FILE_LABEL[f.kind] || f.kind} · {f.name}</Text><Text style={st.hint}>{f.uploaded_by?.name} · {ddmmyyyy(f.at)}{f.note ? ` · ${f.note}` : ''}</Text></View><Ionicons name="download-outline" size={16} color={Colors.textSecondary} />
            </TouchableOpacity>
          ))}
          {can.attach && <TouchableOpacity style={st.btnGhost} onPress={attach} disabled={busy} testID="trip-attach"><Ionicons name="cloud-upload-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>{busy ? 'Uploading…' : 'Attach invitation / agenda (PDF or photo)'}</Text></TouchableOpacity>}
        </View>
      )}

      {(changes.length > 0 || can.raise_change) && (
        <View style={st.card} testID="changes-card">
          <Text style={st.section}>Changes</Text>
          {changes.map((c) => (
            <View key={c.change_id} style={st.row} testID={`change-${c.change_id}`}>
              <View style={{ flex: 1, gap: 2 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}><Text style={{ fontSize: 13, fontWeight: '800', color: Colors.textPrimary }}>{c.label}</Text><Pill text={c.status} color={c.status === 'requested' ? '#D97706' : '#6B7280'} /></View>
                <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>{c.note}</Text>
                <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4, flexWrap: 'wrap' }}><Text style={st.hint}>{c.by?.name} · {dateTime(c.at)}</Text>{c.penalty > 0 && <><Text style={[st.hint, { color: '#DC2626' }]}>· penalty</Text><Amt v={c.penalty} cur={c.currency} size={11} bold={false} color="#DC2626" /></>}{c.refund > 0 && <><Text style={[st.hint, { color: '#16A34A' }]}>· refund</Text><Amt v={c.refund} cur={c.currency} size={11} bold={false} color="#16A34A" /></>}</View>
              </View>
            </View>
          ))}
          {can.raise_change && <RaiseChange d={d} reload={reload} />}
        </View>
      )}

      {b && (
        <View style={st.card} testID="bill-card">
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Text style={[st.section, { flex: 1 }]}>Bill · {b.bill_no}</Text><Pill text={b.status === 'paid' ? 'paid' : b.status === 'returned' ? 'returned to desk' : 'with Accounts'} color={BILL_COLOR[b.status] || '#6B7280'} testID="bill-status" /></View>
          <KV k="Vendor" v={`${b.vendor_name}${b.vendor_invoice_no ? ` · inv ${b.vendor_invoice_no}` : ''}${b.invoice_date ? ` · ${ddmmyyyy(b.invoice_date)}` : ''}`} />
          <KV k="Total" v={<View style={{ gap: 2 }}><Amt v={b.total} cur={b.currency} size={15} testID="bill-total" />{b.currency !== 'AED' && <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4 }}><Text style={st.hint}>≈</Text><Amt v={b.total_aed} size={12} bold={false} color={Colors.textSecondary} /><CurText text={`· ${b.fx_rate_text}`} style={st.hint} /></View>}</View>} />
          {b.split?.length > 1 && <KV k="Split" v={<View style={{ gap: 2 }}>{b.split.map((x: any) => <View key={x.employee_id} style={{ flexDirection: 'row', justifyContent: 'space-between' }}><Text style={st.v}>{x.name}</Text><Amt v={x.amount} cur={b.currency} size={12} bold={false} /></View>)}</View>} />}
          {b.accounts && <KV k={b.status === 'paid' ? 'Paid' : 'Accounts'} v={`${b.accounts.by?.name} · ${dateTime(b.accounts.at)}${b.accounts.payment_ref ? ` · ref ${b.accounts.payment_ref}` : ''}${b.accounts.paid_on ? ` · ${ddmmyyyy(b.accounts.paid_on)}` : ''}${b.accounts.comment ? ` — ${b.accounts.comment}` : ''}`} testID="bill-accounts" />}
          <KV k="Note" v={b.note} />
        </View>
      )}
    </>
  );
}
