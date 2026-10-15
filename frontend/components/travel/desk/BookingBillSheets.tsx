/** pt.354 — travel desk on the phone: record the booking (PNR · tickets · hotel confirmation · costs) and the bill to Accounts */
import React, { useMemo, useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { DateInput } from '../../DateInput';
import { st, notify, Field, Row, Chips, Amt, CurName, CurText, TRAVEL_BLUE, postFile } from '../shared';
import { TicketReader } from './DeskAssist';

const num = (v: any) => (v === '' || v == null ? 0 : Number(v) || 0);
const Num = ({ v, set, testID, ph }: { v: any; set: (x: string) => void; testID: string; ph?: string }) => (
  <TextInput style={st.input} value={String(v ?? '')} onChangeText={(x) => set(x.replace(/[^\d.]/g, ''))} keyboardType="decimal-pad" placeholder={ph} placeholderTextColor={Colors.textDisabled} testID={testID} />
);
const Txt = ({ v, set, testID, ph, multi }: { v: any; set: (x: string) => void; testID: string; ph?: string; multi?: boolean }) => (
  <TextInput style={[st.input, multi && { minHeight: 56, textAlignVertical: 'top' }]} value={String(v ?? '')} onChangeText={set} placeholder={ph} placeholderTextColor={Colors.textDisabled} multiline={!!multi} testID={testID} />
);
const Sheet = ({ visible, title, onClose, children, testID }: { visible: boolean; title: string; onClose: () => void; children: React.ReactNode; testID: string }) => (
  <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
    <View style={st.overlay}>
      <View style={[st.sheet, { maxHeight: '94%' }]} testID={testID}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}><Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{title}</Text><TouchableOpacity onPress={onClose} testID={`${testID}-close`}><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity></View>
        {children}
      </View>
    </View>
  </Modal>
);

export function BookingSheet({ d, visible, onClose, onDone }: { d: any; visible: boolean; onClose: () => void; onDone: () => void }) {
  const sel = d.selection || {};
  const fo = (d.options?.flight || []).find((o: any) => o.option_id === sel.flight_option_id);
  const hoo = (d.options?.hotel || []).find((o: any) => o.option_id === sel.hotel_option_id);
  const bk = d.booking || {};
  const lines = (d.travelers || []).filter((t: any) => t.status !== 'removed');
  const [f, setF] = useState<any>({ pnr: bk.flight?.pnr || '', airline: bk.flight?.airline || fo?.airline || '', fcost: bk.flight?.cost ?? fo?.total ?? '', conf: bk.hotel?.confirmation_no || '', hname: bk.hotel?.name || hoo?.name || '', hcost: bk.hotel?.cost ?? hoo?.total ?? '', other: bk.other?.cost ?? '', onote: bk.other?.note || '', note: bk.note || '',
    tickets: Object.fromEntries(lines.map((t: any) => [t.employee_id, t.ticket?.ticket_no || ''])) });
  const set = (k: string) => (v: any) => setF((x: any) => ({ ...x, [k]: v }));
  const [busy, setBusy] = useState(false);
  const [readDoc, setReadDoc] = useState<{ file: { uri: string; name: string; type: string }; kind: 'eticket' | 'voucher'; traveler?: string | null } | null>(null);
  const [flags, setFlags] = useState<Record<string, string>>({});
  const onTicket = (r: any, file: { uri: string; name: string; type: string }) => {
    const hotelOnly = r.kind === 'voucher' || (r.hotel?.confirmation_no && !r.pnr);
    if (!hotelOnly && d.flight?.required) {
      const byId: Record<string, any> = Object.fromEntries((r.matches || []).map((m: any) => [m.employee_id, m]));
      setF((x: any) => ({ ...x, pnr: r.pnr || x.pnr, airline: r.airline || x.airline, fcost: !r.currency_differs && r.flight_cost != null ? r.flight_cost : x.fcost,
        tickets: Object.fromEntries(lines.map((t: any) => [t.employee_id, byId[t.employee_id]?.ticket_no || x.tickets[t.employee_id] || ''])) }));
      setFlags(Object.fromEntries((r.matches || []).filter((m: any) => m.match !== 'exact').map((m: any) => [m.employee_id, m.warning])));
    }
    if (r.hotel?.confirmation_no && d.hotel?.required) setF((x: any) => ({ ...x, conf: r.hotel.confirmation_no, hname: r.hotel.name || x.hname, hcost: !r.currency_differs && r.hotel.cost != null ? r.hotel.cost : x.hcost }));
    const one = (r.matches || []).filter((m: any) => m.ticket_no);
    setReadDoc(hotelOnly ? { file, kind: 'voucher' } : { file, kind: 'eticket', traveler: one.length === 1 ? one[0].employee_id : null });
  };
  const total = num(f.fcost) + num(f.hcost) + num(f.other);
  const save = async () => {
    const body: any = { other_cost: f.other === '' ? null : num(f.other), other_note: f.onote, note: f.note };
    if (d.flight?.required) body.flight = { pnr: f.pnr, airline: f.airline, cost: f.fcost === '' ? null : num(f.fcost), tickets: lines.map((t: any) => ({ employee_id: t.employee_id, ticket_no: f.tickets[t.employee_id] || '' })) };
    if (d.hotel?.required) body.hotel = { confirmation_no: f.conf, name: f.hname, cost: f.hcost === '' ? null : num(f.hcost) };
    setBusy(true);
    try {
      await api.post(`/travel/requests/${d.trip_id}/book`, body);
      let attached = false;
      if (readDoc && (readDoc.kind === 'voucher' || readDoc.traveler)) {
        try { await postFile(`/travel/requests/${d.trip_id}/files?kind=${readDoc.kind}${readDoc.traveler ? `&traveler=${readDoc.traveler}` : ''}`, readDoc.file.uri, readDoc.file.name, readDoc.file.type); attached = true; } catch { attached = false; }
      }
      notify('Booked', attached ? 'Booking recorded and the document attached' : 'Booking recorded — now upload the e-tickets / voucher'); onDone(); onClose(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not record the booking'); } finally { setBusy(false); }
  };
  return (
    <Sheet visible={visible} title={`Record booking · ${d.number}`} onClose={onClose} testID="book-sheet">
      <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 8 }} keyboardShouldPersistTaps="handled">
        <TicketReader d={d} onParsed={onTicket} />
        {d.flight?.required && <>
          <Text style={st.section}>Flight</Text>
          <Row style={{ gap: 8 }}><Field label="PNR" required><Txt v={f.pnr} set={set('pnr')} testID="book-pnr" ph="ABC123" /></Field><Field label="Airline"><Txt v={f.airline} set={set('airline')} testID="book-airline" /></Field></Row>
          <Field label="Flight cost (total)"><Num v={f.fcost} set={set('fcost')} testID="book-fcost" /></Field>
          {lines.map((t: any) => <Field key={t.employee_id} label={`Ticket no · ${t.name}`} hint={flags[t.employee_id] ? <Text style={{ color: '#B91C1C', fontWeight: '700' }} testID={`book-name-flag-${t.employee_id}`}>{flags[t.employee_id]}</Text> : undefined}><Txt v={f.tickets[t.employee_id]} set={(v) => setF((x: any) => ({ ...x, tickets: { ...x.tickets, [t.employee_id]: v } }))} testID={`book-ticket-${t.employee_id}`} ph="176-1234567890" /></Field>)}
        </>}
        {d.hotel?.required && <>
          <Text style={st.section}>Hotel</Text>
          <Row style={{ gap: 8 }}><Field label="Confirmation no" required><Txt v={f.conf} set={set('conf')} testID="book-hotel-conf" /></Field><Field label="Hotel"><Txt v={f.hname} set={set('hname')} testID="book-hotel-name" /></Field></Row>
          <Field label="Hotel cost (total)"><Num v={f.hcost} set={set('hcost')} testID="book-hcost" /></Field>
        </>}
        <Text style={st.section}>Other</Text>
        <Row style={{ gap: 8 }}><Field label="Other charges"><Num v={f.other} set={set('other')} testID="book-other" /></Field><Field label="What for"><Txt v={f.onote} set={set('onote')} testID="book-other-note" ph="Visa fee · transfer" /></Field></Row>
        <Field label="Note to the traveler"><Txt v={f.note} set={set('note')} testID="book-note" multi /></Field>
        <View style={{ flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'baseline', gap: 6 }}><Text style={st.hint}>Actual total</Text><Amt v={total} cur={d.currency} size={16} testID="book-total" /></View>
      </ScrollView>
      <TouchableOpacity style={[st.btn, { marginTop: 8 }]} onPress={save} disabled={busy} testID="book-save"><Ionicons name="checkmark-circle-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Saving…' : 'Save booking'}</Text></TouchableOpacity>
    </Sheet>
  );
}

const TAX = [{ key: 'none', label: 'No tax' }, { key: 'VAT', label: 'VAT' }, { key: 'GST', label: 'GST' }];

export function BillSheet({ d, me, visible, onClose, onDone }: { d: any; me: any; visible: boolean; onClose: () => void; onDone: () => void }) {
  const bk = d.booking || {};
  const prev = d.bill || {};
  const [f, setF] = useState<any>({ vendor: prev.vendor_name || '', inv: prev.vendor_invoice_no || '', date: prev.invoice_date || '', currency: prev.currency || d.currency, flight: prev.flight_cost ?? bk.flight?.cost ?? '', hotel: prev.hotel_cost ?? bk.hotel?.cost ?? '', other: prev.other_cost ?? bk.other?.cost ?? '', onote: prev.other_note || bk.other?.note || '', tax_type: prev.tax_type || 'none', tax: prev.tax_amount ?? '', note: '' });
  const set = (k: string) => (v: any) => setF((x: any) => ({ ...x, [k]: v }));
  const [busy, setBusy] = useState(false);
  const penalties = useMemo(() => (d.changes || []).reduce((a: number, c: any) => a + num(c.penalty) - num(c.refund), 0), [d.changes]);
  const total = num(f.flight) + num(f.hotel) + num(f.other) + penalties + (f.tax_type !== 'none' ? num(f.tax) : 0);
  const send = async () => {
    if (!f.vendor.trim()) { notify('Missing', 'Vendor / agency name is required'); return; }
    setBusy(true);
    try {
      await api.post(`/travel/requests/${d.trip_id}/bill`, { vendor_name: f.vendor, vendor_invoice_no: f.inv, invoice_date: f.date || null, currency: f.currency, flight_cost: f.flight === '' ? null : num(f.flight), hotel_cost: f.hotel === '' ? null : num(f.hotel), other_cost: f.other === '' ? null : num(f.other), other_note: f.onote, tax_type: f.tax_type, tax_amount: num(f.tax), note: f.note });
      notify('Submitted', 'Bill sent to Accounts'); onDone(); onClose();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not submit the bill'); } finally { setBusy(false); }
  };
  return (
    <Sheet visible={visible} title={`${prev.status === 'returned' ? 'Resubmit bill' : 'Bill to Accounts'} · ${d.number}`} onClose={onClose} testID="bill-sheet">
      <ScrollView contentContainerStyle={{ gap: 10, paddingBottom: 8 }} keyboardShouldPersistTaps="handled">
        {prev.status === 'returned' && <View style={st.warn}><Text style={st.warnTxt}>Returned by Accounts: {prev.accounts?.comment}</Text></View>}
        <Field label="Vendor / agency" required><Txt v={f.vendor} set={set('vendor')} testID="bill-vendor" /></Field>
        <Row style={{ gap: 8 }}><Field label="Vendor invoice no"><Txt v={f.inv} set={set('inv')} testID="bill-invoice-no" /></Field><Field label="Invoice date"><DateInput value={f.date} onChangeISO={set('date')} style={st.input} testID="bill-invoice-date" /></Field></Row>
        <Field label="Currency">
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>{(me?.currencies || [{ code: 'AED' }, { code: 'INR' }, { code: 'USD' }]).map((c: any) => (
            <TouchableOpacity key={c.code} onPress={() => set('currency')(c.code)} style={[st.chip, f.currency === c.code && st.chipOn]} testID={`bill-currency-${c.code}`}><CurName cur={c.code} size={12.5} color={f.currency === c.code ? '#fff' : TRAVEL_BLUE} /></TouchableOpacity>
          ))}</View>
        </Field>
        <Row style={{ gap: 8 }}><Field label="Flight"><Num v={f.flight} set={set('flight')} testID="bill-flight" /></Field><Field label="Hotel"><Num v={f.hotel} set={set('hotel')} testID="bill-hotel" /></Field><Field label="Other"><Num v={f.other} set={set('other')} testID="bill-other" /></Field></Row>
        <Field label="Other — what for"><Txt v={f.onote} set={set('onote')} testID="bill-other-note" /></Field>
        <Field label="Tax"><Chips options={TAX} value={f.tax_type} onChange={set('tax_type')} testID="bill-tax-type" /></Field>
        {f.tax_type !== 'none' && <Field label={`${f.tax_type} amount`}><Num v={f.tax} set={set('tax')} testID="bill-tax" /></Field>}
        {penalties !== 0 && <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Text style={st.hint}>Change penalties / refunds included:</Text><Amt v={penalties} cur={f.currency} size={12} bold={false} /></View>}
        <Field label="Note to Accounts"><Txt v={f.note} set={set('note')} testID="bill-note" multi /></Field>
        <View style={{ alignItems: 'flex-end', gap: 2 }}><View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 6 }}><Text style={st.hint}>Bill total</Text><Amt v={total} cur={f.currency} size={17} testID="bill-total-preview" /></View>{f.currency !== 'AED' && <CurText text={me?.fx_text?.[f.currency] || ''} style={st.hint} />}</View>
      </ScrollView>
      <TouchableOpacity style={[st.btn, { marginTop: 8 }]} onPress={send} disabled={busy} testID="bill-submit"><Ionicons name="receipt-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Submitting…' : 'Submit bill to Accounts'}</Text></TouchableOpacity>
    </Sheet>
  );
}
