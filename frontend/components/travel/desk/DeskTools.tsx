/** pt.372 — "Desk tools" card on the trip page (desk / Ops Head / Accounts / admins):
 *  quick search links · pre-booking checklist with "Ready to book" · passenger details to clipboard · quote request to vendors · fare memory
 *  pt.425 — "Book with an agency": one agency, full booking request in the text (no documents attached). */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, TextInput, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, confirmAsk, dateTime, Chips, TRAVEL_BLUE } from '../shared';
import { useDeskContext, FareMemory, openLink } from './DeskAssist';
import { BestPick } from './BestPick';

const ST_ICON: Record<string, { name: any; color: string }> = { ok: { name: 'checkmark-circle', color: '#15803D' }, warn: { name: 'alert-circle', color: '#B45309' }, fail: { name: 'close-circle', color: '#B91C1C' }, info: { name: 'information-circle-outline', color: '#9CA3AF' } };

function Checklist({ d, chk, canEdit, onChanged }: { d: any; chk: any; canEdit: boolean; onChanged: () => void }) {
  const [open, setOpen] = useState(chk.fails > 0);
  const [busy, setBusy] = useState(false);
  const toggle = async () => {
    if (!chk.ready && chk.fails > 0 && !(await confirmAsk(`${chk.fails} item(s) still fail. Mark as ready to book anyway?`))) return;
    setBusy(true);
    try { await api.post(`/travel/requests/${d.trip_id}/checklist/ready`, { ready: !chk.ready }); notify(chk.ready ? 'Cleared' : 'Ready to book', chk.ready ? 'Ready flag removed' : 'Marked ready — recorded in the timeline'); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not update'); } finally { setBusy(false); }
  };
  const summary = chk.fails ? `${chk.fails} fail${chk.warns ? ` · ${chk.warns} to check` : ''}` : chk.warns ? `${chk.warns} to check` : 'all clear';
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 6 }} testID="desk-checklist">
      <TouchableOpacity style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }} onPress={() => setOpen((v) => !v)} testID="desk-checklist-toggle">
        <Ionicons name="list-circle-outline" size={18} color={Colors.textSecondary} />
        <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>Pre-booking checklist</Text>
        <Text style={{ fontSize: 12, fontWeight: '800', color: chk.fails ? '#B91C1C' : chk.warns ? '#B45309' : '#15803D' }} testID="desk-checklist-summary">{summary}</Text>
        <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={Colors.textSecondary} />
      </TouchableOpacity>
      {chk.ready && <Text style={{ fontSize: 12, color: '#15803D', fontWeight: '700' }} testID="desk-ready-pill">✓ Ready to book · {chk.ready.by?.name} · {dateTime(chk.ready.at)}</Text>}
      {open && (chk.items || []).map((it: any) => { const ic = ST_ICON[it.status] || ST_ICON.info; return (
        <View key={it.key} style={{ flexDirection: 'row', gap: 6, alignItems: 'flex-start' }} testID={`chk-${it.key}`}>
          <Ionicons name={ic.name} size={15} color={ic.color} style={{ marginTop: 1 }} />
          <Text style={{ flex: 1, fontSize: 12, color: Colors.textPrimary }}>{it.traveler ? <Text style={{ color: Colors.textSecondary }}>{it.traveler} · </Text> : null}<Text style={{ fontWeight: '700' }}>{it.label}</Text>{it.detail ? <Text style={{ color: Colors.textSecondary }}> — {it.detail}</Text> : null}</Text>
        </View>); })}
      {canEdit && <TouchableOpacity style={chk.ready ? st.btnGhost : [st.btn, { backgroundColor: '#15803D' }]} onPress={toggle} disabled={busy} testID="desk-ready-toggle"><Ionicons name={chk.ready ? 'close-outline' : 'checkmark-done-outline'} size={16} color={chk.ready ? TRAVEL_BLUE : '#fff'} /><Text style={chk.ready ? st.btnGhostTxt : st.btnTxt}>{chk.ready ? 'Clear ready flag' : 'Ready to book'}</Text></TouchableOpacity>}
    </View>
  );
}

function Passengers({ d, canEdit }: { d: any; canEdit: boolean }) {
  const [pax, setPax] = useState<any>(null);
  const [rfq, setRfq] = useState(false);
  const [pick, setPick] = useState<string[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any[] | null>(null);
  const load = async () => { if (pax) return pax; const r = (await api.get(`/travel/requests/${d.trip_id}/passenger-details`)).data; setPax(r); setText(r.rfq_text); setPick(r.vendors.filter((v: any) => v.email || v.phone).map((v: any) => v.name)); return r; };
  const copy = async () => { try { const r = await load(); await Clipboard.setStringAsync(r.clipboard_text); notify('Copied', `Passenger details for ${r.travelers.length} traveler(s) — paste to the agency`); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not copy'); } };
  const openRfq = async () => { try { await load(); setResult(null); setRfq(true); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not load'); } };
  const send = async () => {
    setBusy(true);
    try { const r = (await api.post(`/travel/requests/${d.trip_id}/rfq`, { vendors: pick, text })).data; setResult(r.sent); notify('RFQ sent', `Sent to ${r.sent.length} vendor(s)`); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not send the RFQ'); } finally { setBusy(false); }
  };
  const vendors = pax?.vendors || [];
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 8 }} testID="desk-passengers">
      <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary }}>Passenger details</Text>
      <Text style={st.hint}>Name as per passport · DOB · passport no. & expiry · nationality · FFN · meal / seat</Text>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={copy} testID="pax-copy"><Ionicons name="copy-outline" size={16} color={TRAVEL_BLUE} /><Text style={st.btnGhostTxt}>Copy for the agency</Text></TouchableOpacity>
        {canEdit && <TouchableOpacity style={[st.btn, { flex: 1 }]} onPress={() => (rfq ? setRfq(false) : openRfq())} testID="rfq-open"><Ionicons name="send-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{rfq ? 'Hide request' : 'Send quote request'}</Text></TouchableOpacity>}
      </View>
      {rfq && pax && <View style={{ gap: 8 }} testID="rfq-form">
        {vendors.length ? <>
          <Text style={st.label}>Vendors (Travel → Agencies)</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {vendors.map((v: any) => { const ok = v.email || v.phone; const on = pick.includes(v.name); return (
              <TouchableOpacity key={v.name} disabled={!ok} onPress={() => setPick((p) => (on ? p.filter((x) => x !== v.name) : [...p, v.name]))} style={{ paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: on ? TRAVEL_BLUE : Colors.border, backgroundColor: on ? '#DBEAFE' : '#fff', opacity: ok ? 1 : 0.5 }} testID={`rfq-vendor-${v.name}`}>
                <Text style={{ fontSize: 12, fontWeight: '700', color: on ? TRAVEL_BLUE : Colors.textPrimary }}>{v.name}{v.email ? ' ✉' : ''}{v.phone ? ' ☎' : ''}{!ok ? ' · no contact' : ''}</Text>
              </TouchableOpacity>); })}
          </View>
        </> : <Text style={{ fontSize: 12, color: '#B45309' }}>No agencies with an e-mail / WhatsApp number yet — add them under Travel → Agencies.</Text>}
        <TextInput style={[st.input, { minHeight: 140, textAlignVertical: 'top', fontSize: 12 }]} value={text} onChangeText={setText} multiline testID="rfq-text" />
        {result && result.map((r) => <Text key={r.vendor} style={{ fontSize: 12, color: Colors.textPrimary }} testID="rfq-result"><Text style={{ fontWeight: '700' }}>{r.vendor}</Text>{r.email ? ` · e-mail ${r.email_status}` : ''}{r.phone ? ` · WhatsApp ${r.whatsapp_status}` : ''}</Text>)}
        <TouchableOpacity style={st.btn} onPress={send} disabled={busy || !pick.length} testID="rfq-send"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : `Send RFQ to ${pick.length} vendor(s)`}</Text></TouchableOpacity>
      </View>}
      {pax?.rfq_sent?.length > 0 && <Text style={st.hint} testID="rfq-history">RFQ sent {pax.rfq_sent.map((r: any) => `${dateTime(r.at)} to ${r.vendors.join(', ')}`).join(' · ')}</Text>}
    </View>
  );
}

function TicketInbox({ d, reload }: { d: any; reload: () => void }) {
  const entries: any[] = d.ticket_inbox || [];
  const [busy, setBusy] = useState('');
  const [edits, setEdits] = useState<Record<string, any>>({});
  if (!entries.length) return null;
  const confirm = async (e: any) => {
    const ed = edits[e.inbox_id] || {};
    const pnr = (ed.pnr ?? e.pnr ?? '').trim();
    if (!pnr && !(e.hotel?.confirmation_no)) { notify('PNR needed', 'Type the PNR from the e-mail before confirming'); return; }
    if (!(await confirmAsk(`Book ${d.number} from this e-mail?\n\nPNR ${pnr || '—'} · ${(e.matches || []).filter((m: any) => m.ticket_no).length}/${(e.matches || []).length} ticket numbers. The travelers will be told.`))) return;
    setBusy(e.inbox_id);
    try {
      const tickets = (e.matches || []).map((m: any) => ({ employee_id: m.employee_id, ticket_no: (ed.tickets?.[m.employee_id] ?? m.ticket_no) || '', cost: m.cost }));
      await api.post(`/travel/requests/${d.trip_id}/ticket-inbox/${e.inbox_id}/confirm`, { pnr, tickets });
      notify('Booked', `${d.number} booked from the agency e-mail`); reload();
    } catch (er: any) { notify('Could not book', er?.response?.data?.detail || 'Please try again'); } finally { setBusy(''); }
  };
  const dismiss = async (e: any) => {
    if (!(await confirmAsk('Not a ticket for this trip? The files stay on the trip as plain attachments.'))) return;
    setBusy(e.inbox_id);
    try { await api.post(`/travel/requests/${d.trip_id}/ticket-inbox/${e.inbox_id}/dismiss`, {}); reload(); } catch (er: any) { notify('Error', er?.response?.data?.detail || 'Please try again'); } finally { setBusy(''); }
  };
  const open = entries.filter((e) => e.status === 'new');
  const done = entries.filter((e) => e.status !== 'new');
  return (
    <View style={{ borderWidth: 1, borderColor: open.length ? '#F59E0B' : Colors.border, borderRadius: 12, padding: 10, gap: 8, backgroundColor: open.length ? '#FFFBEB' : undefined }} testID="desk-ticket-inbox">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name="ticket-outline" size={18} color={open.length ? '#B45309' : Colors.textSecondary} />
        <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>E-tickets from the agency{open.length ? ` · ${open.length} to confirm` : ''}</Text>
      </View>
      {open.map((e) => {
        const ed = edits[e.inbox_id] || {};
        return (
          <View key={e.inbox_id} style={{ gap: 6, borderTopWidth: 1, borderTopColor: '#FDE68A', paddingTop: 8 }} testID={`ticket-inbox-${e.inbox_id}`}>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>{dateTime(e.at)} · from {e.sender || '?'}{e.subject ? ` · “${e.subject}”` : ''}</Text>
            {!!e.note && <Text style={st.hint}>{e.note}</Text>}
            <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
              <Text style={st.label}>PNR</Text>
              <TextInput style={[st.input, { flex: 1, paddingVertical: 6 }]} value={ed.pnr ?? e.pnr ?? ''} onChangeText={(t) => setEdits((x) => ({ ...x, [e.inbox_id]: { ...ed, pnr: t.toUpperCase() } }))} placeholder="PNR" placeholderTextColor={Colors.textDisabled} autoCapitalize="characters" testID={`ticket-inbox-${e.inbox_id}-pnr`} />
              {!!e.airline && <Text style={{ fontSize: 12, color: Colors.textPrimary }}>{e.airline}</Text>}
            </View>
            {(e.matches || []).map((m: any) => (
              <View key={m.employee_id} style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
                <Text style={{ fontSize: 12.5, color: Colors.textPrimary, flex: 1 }} numberOfLines={1}>{m.name}{m.match !== 'exact' ? ` · ${m.match === 'missing' ? 'not on document' : 'name differs'}` : ''}</Text>
                <TextInput style={[st.input, { width: 150, paddingVertical: 6, fontSize: 12 }]} value={ed.tickets?.[m.employee_id] ?? m.ticket_no ?? ''} onChangeText={(t) => setEdits((x) => ({ ...x, [e.inbox_id]: { ...ed, tickets: { ...(ed.tickets || {}), [m.employee_id]: t } } }))} placeholder="Ticket no" placeholderTextColor={Colors.textDisabled} testID={`ticket-inbox-${e.inbox_id}-ticket-${m.employee_id}`} />
              </View>
            ))}
            {!!e.hotel?.confirmation_no && <Text style={{ fontSize: 12.5, color: Colors.textPrimary }}>Hotel {e.hotel.name || ''} · confirmation {e.hotel.confirmation_no}</Text>}
            {e.files?.length > 0 && <Text style={st.hint}>Attached: {e.files.map((f: any) => f.name).join(', ')} — released to the travelers once confirmed</Text>}
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <TouchableOpacity style={[st.btn, { flex: 1 }, busy === e.inbox_id && { opacity: 0.5 }]} disabled={busy === e.inbox_id} onPress={() => confirm(e)} testID={`ticket-inbox-${e.inbox_id}-confirm`}><Ionicons name="checkmark-circle-outline" size={16} color="#fff" /><Text style={st.btnTxt}>Confirm booking</Text></TouchableOpacity>
              <TouchableOpacity style={[st.btnGhost, busy === e.inbox_id && { opacity: 0.5 }]} disabled={busy === e.inbox_id} onPress={() => dismiss(e)} testID={`ticket-inbox-${e.inbox_id}-dismiss`}><Text style={st.btnGhostTxt}>Not a ticket</Text></TouchableOpacity>
            </View>
          </View>
        );
      })}
      {done.length > 0 && <Text style={st.hint} testID="ticket-inbox-history">{done.map((e) => `${dateTime(e.at)} · PNR ${e.pnr || '—'} · ${e.status === 'auto_booked' ? 'booked automatically' : e.status === 'confirmed' ? `confirmed by ${e.decided_by?.name?.split(' ')[0] || 'desk'}` : 'dismissed'}`).join('\n')}</Text>}
    </View>
  );
}

function BookWithAgency({ d }: { d: any }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<any>(null);
  const [vendor, setVendor] = useState('');
  const [extra, setExtra] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const load = async () => { const r = (await api.get(`/travel/requests/${d.trip_id}/booking-order`)).data; setData(r); setText(r.text); const first = r.vendors.find((v: any) => v.email || v.phone); if (first && !vendor) setVendor(first.name); return r; };
  const toggle = async () => { if (open) { setOpen(false); return; } try { await load(); setResult(null); setOpen(true); } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not prepare the booking request'); } };
  const send = async () => {
    const who = vendor || extra.trim();
    if (!who) { notify('Pick an agency', 'Choose one agency or type its e-mail'); return; }
    if (!(await confirmAsk(`Send the booking request for ${d.number} to ${who}?\n\nPassenger details go in the text — no passport copies are attached.`))) return;
    setBusy(true);
    try { const r = (await api.post(`/travel/requests/${d.trip_id}/booking-order`, { vendor, extra_email: vendor ? '' : extra.trim(), text })).data; setResult(r.sent); notify('Booking request sent', `${r.sent.vendor} — ${r.sent.email_status ? `e-mail ${r.sent.email_status}` : ''}${r.sent.whatsapp_status ? ` · WhatsApp ${r.sent.whatsapp_status}` : ''}`); await load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not send the booking request'); } finally { setBusy(false); }
  };
  const vendors = data?.vendors || [];
  return (
    <View style={{ borderWidth: 1, borderColor: Colors.border, borderRadius: 12, padding: 10, gap: 8 }} testID="desk-booking-order">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name="airplane-outline" size={18} color={Colors.textSecondary} />
        <Text style={{ fontWeight: '800', fontSize: 13.5, color: Colors.textPrimary, flex: 1 }}>Book with an agency</Text>
        <TouchableOpacity style={[st.btnGhost, { paddingVertical: 7, paddingHorizontal: 10 }]} onPress={toggle} testID="booking-order-open"><Text style={st.btnGhostTxt}>{open ? 'Hide' : 'Prepare'}</Text></TouchableOpacity>
      </View>
      <Text style={st.hint}>One agency gets the full booking request by e-mail / WhatsApp — route, dates, chosen flight & hotel, passenger details as per passport. Documents are never attached.</Text>
      {open && data && <View style={{ gap: 8 }} testID="booking-order-form">
        {!data.has_selection && <View style={st.warn}><Text style={st.warnTxt}>No option has been selected yet — the agency will be asked to book as per the requirements, not a specific quote.</Text></View>}
        {data.missing?.length > 0 && <View style={st.warn}><Text style={st.warnTxt}>Passport details missing: {data.missing.map((m: any) => `${m.name} (${m.missing.join(', ')})`).join(' · ')}</Text></View>}
        <Text style={st.label}>Agency (one)</Text>
        {vendors.length ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          {vendors.map((v: any) => { const ok = v.email || v.phone; const on = vendor === v.name; return (
            <TouchableOpacity key={v.name} disabled={!ok} onPress={() => { setVendor(on ? '' : v.name); if (!on) setExtra(''); }} style={{ paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: on ? TRAVEL_BLUE : Colors.border, backgroundColor: on ? '#DBEAFE' : '#fff', opacity: ok ? 1 : 0.5 }} testID={`booking-order-vendor-${v.name}`}>
              <Text style={{ fontSize: 12, fontWeight: '700', color: on ? TRAVEL_BLUE : Colors.textPrimary }}>{on ? '● ' : ''}{v.name}{v.email ? ' ✉' : ''}{v.phone ? ' ☎' : ''}{!ok ? ' · no contact' : ''}</Text>
            </TouchableOpacity>); })}
        </View> : <Text style={{ fontSize: 12, color: '#B45309' }}>No agencies yet — add them under Travel → Agencies, or type an e-mail below.</Text>}
        <TextInput style={st.input} value={extra} onChangeText={(t) => { setExtra(t); if (t) setVendor(''); }} placeholder="…or the agency's e-mail" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" keyboardType="email-address" testID="booking-order-email" />
        <TextInput style={[st.input, { minHeight: 180, textAlignVertical: 'top', fontSize: 12 }]} value={text} onChangeText={setText} multiline testID="booking-order-text" />
        {result && <Text style={{ fontSize: 12, color: Colors.textPrimary }} testID="booking-order-result"><Text style={{ fontWeight: '700' }}>{result.vendor}</Text>{result.email ? ` · e-mail ${result.email_status}` : ''}{result.phone ? ` · WhatsApp ${result.whatsapp_status}` : ''}</Text>}
        <TouchableOpacity style={[st.btn, (busy || (!vendor && !extra.trim())) && { opacity: 0.5 }]} onPress={send} disabled={busy || (!vendor && !extra.trim())} testID="booking-order-send"><Ionicons name="paper-plane-outline" size={16} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Sending…' : `Send booking request${vendor ? ` to ${vendor}` : ''}`}</Text></TouchableOpacity>
      </View>}
      {data?.sent?.length > 0 && <Text style={st.hint} testID="booking-order-history">Sent {data.sent.map((r: any) => `${dateTime(r.at)} to ${r.vendor} (${r.by?.name?.split(' ')[0] || ''})`).join(' · ')}</Text>}
    </View>
  );
}

export function DeskTools({ d, reload }: { d: any; reload: () => void }) {
  const can = d.can || {};
  const show = can.desk || can.upload_docs || can.nudge_log;
  const { ctx, reload: reloadCtx } = useDeskContext(d.trip_id, !!show);
  if (!show || !ctx) return null;
  return (
    <View style={[st.card, { borderLeftWidth: 4, borderLeftColor: TRAVEL_BLUE, gap: 10 }]} testID="desk-tools">
      <Text style={st.section}>Desk tools</Text>
      <BestPick ctx={ctx} />
      {ctx.links?.length > 0 && <View style={{ gap: 4 }} testID="desk-links">
        <Text style={st.label}>Search · pre-filled with route, dates, {ctx.policy?.travelers} pax</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
          {ctx.links.map((l: any) => (
            <TouchableOpacity key={l.key} onPress={() => openLink(l.url)} style={{ flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999, borderWidth: 1, borderColor: Colors.border, backgroundColor: '#fff' }} testID={`desk-link-${l.key}`}>
              <Ionicons name={l.kind === 'hotel' ? 'bed-outline' : l.kind === 'flight' ? 'airplane-outline' : 'open-outline'} size={13} color={TRAVEL_BLUE} /><Text style={{ fontSize: 12, fontWeight: '700', color: TRAVEL_BLUE }}>{l.name}</Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>}
      {ctx.quote_inbox?.new > 0 && <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#ECFDF5', borderRadius: 10, padding: 8 }} testID="desk-quote-inbox"><Ionicons name="mail-unread-outline" size={16} color="#047857" /><Text style={{ fontSize: 12.5, color: Colors.textPrimary, flex: 1 }}><Text style={{ fontWeight: '800' }}>{ctx.quote_inbox.new} quote{ctx.quote_inbox.new > 1 ? 's' : ''} received by e-mail</Text> — open Enter options → Use these options</Text></View>}
      <Checklist d={d} chk={ctx.checklist} canEdit={!!ctx.can_edit} onChanged={() => { reloadCtx(); reload(); }} />
      {can.reveal_pii && <Passengers d={d} canEdit={!!ctx.can_edit} />}
      {!!ctx.can_edit && <TicketInbox d={d} reload={reload} />}
      {can.reveal_pii && !!ctx.can_edit && !['draft', 'pending_line_manager', 'pending_operations_head', 'sent_back', 'rejected', 'cancelled', 'paid', 'bill_submitted'].includes(d.status) && <BookWithAgency d={d} />}
      <FareMemory fm={ctx.fare_memory} cur={d.currency} />
    </View>
  );
}
