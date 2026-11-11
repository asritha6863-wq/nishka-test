/** pt.353 — travelers on the trip: line status, passport block (masked for others), line-manager decision, confirm my details, e-tickets */
import React, { useState } from 'react';
import { View, Text, TouchableOpacity, Modal, ScrollView } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { st, notify, openFile, Pill, Amt, KV, CommentSheet, ddmmyyyy, dateTime, hoursText, TRAVEL_BLUE } from './shared';
import { ProfileForm, EMPTY_PROFILE, cleanProfile, Profile } from './ProfileForm';

const LINE: Record<string, [string, string]> = { pending: ['awaiting line manager', '#D97706'], approved: ['approved', '#16A34A'], removed: ['removed', '#9CA3AF'] };

function ConfirmSheet({ visible, t, trip, onClose, onDone }: { visible: boolean; t: any; trip: any; onClose: () => void; onDone: () => void }) {
  const [p, setP] = useState<Profile>({ ...EMPTY_PROFILE, ...(t.profile || {}) });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await api.post(`/travel/requests/${trip.trip_id}/lines/${t.employee_id}/confirm`, cleanProfile(p)); notify('Confirmed', 'Passport details confirmed for this trip and saved to the profile.'); onDone(); onClose(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not confirm'); } finally { setBusy(false); }
  };
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={st.overlay}>
        <View style={st.sheet} testID={`confirm-sheet-${t.employee_id}`}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 8 }}><Text style={{ fontSize: 16, fontWeight: '800', color: Colors.textPrimary, flex: 1 }}>{t.is_me ? 'Confirm my passport details' : `Passport details · ${t.name}`}</Text><TouchableOpacity onPress={onClose} testID="confirm-sheet-close"><Ionicons name="close" size={22} color={Colors.textPrimary} /></TouchableOpacity></View>
          <ScrollView style={{ maxHeight: 520 }} keyboardShouldPersistTaps="handled"><ProfileForm p={p} onChange={setP} compact testID={`cf-${t.employee_id}`} /></ScrollView>
          <TouchableOpacity style={[st.btn, { marginTop: 12 }]} onPress={save} disabled={busy} testID={`confirm-sheet-save-${t.employee_id}`}><Ionicons name="checkmark-circle-outline" size={18} color="#fff" /><Text style={st.btnTxt}>{busy ? 'Saving…' : 'Confirm — these details are correct'}</Text></TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

function TravelerLine({ t, d, reload }: { t: any; d: any; reload: () => void }) {
  const [m, setM] = useState<'approve' | 'reject' | 'send_back' | 'remove' | null>(null);
  const [confirm, setConfirm] = useState(false);
  const can = d.can || {};
  const eid = t.employee_id;
  const decide = can.decide_lines?.includes(eid);
  const canConfirm = can.confirm_lines?.includes(eid) && t.status !== 'removed';
  const canRemove = can.remove_traveler && t.status !== 'removed';
  const p = t.profile || {};
  const [lbl, color] = LINE[t.status] || [t.status, '#6B7280'];
  const curStep = t.status === 'pending' ? (t.chain || []).find((c: any) => c.status === 'pending' && t.approver_ids?.includes(c.employee_id)) : null;
  const lineLbl = curStep ? `awaiting ${curStep.label.toLowerCase()}` : lbl;
  const ground = d.travel_mode === 'ground' || d.travel_mode === 'hotel';   // pt.510 — hotel-only stays need no passport block
  const canEscalate = can.escalate_lines?.includes(eid);
  const [escalating, setEscalating] = useState(false);
  const escalate = async () => {
    setEscalating(true);
    try { await api.post(`/travel/requests/${d.trip_id}/lines/${eid}/escalate`); notify('Escalated', 'The Operations Head got a WhatsApp and can now decide this line directly.'); reload(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not escalate'); } finally { setEscalating(false); }
  };
  const go = async (comment: string) => {
    if (m === 'remove') await api.post(`/travel/requests/${d.trip_id}/remove-traveler`, { action: 'remove', comment, traveler: eid });
    else await api.post(`/travel/requests/${d.trip_id}/lines/${eid}/decide`, { action: m, comment });
    notify('Done', m === 'approve' ? `${t.name} approved` : m === 'reject' ? `${t.name} removed from the trip` : m === 'send_back' ? 'Request sent back to the requester' : `${t.name} removed`);
    reload();
  };
  return (
    <View style={[st.card, t.status === 'removed' && { opacity: 0.55 }]} testID={`traveler-${eid}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name="person-circle-outline" size={28} color={TRAVEL_BLUE} />
        <View style={{ flex: 1 }}><Text style={{ fontWeight: '800', fontSize: 14, color: Colors.textPrimary }}>{t.name}{t.is_me ? ' (me)' : ''}</Text><Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>{[eid, t.department, t.designation, t.grade && `grade ${t.grade}`].filter(Boolean).join(' · ')}</Text></View>
        <Pill text={lineLbl} color={color} testID={`traveler-line-status-${eid}`} />
      </View>
      {!!t.auto_approved && <Text style={st.hint}>{t.auto_approved}</Text>}
      {t.chain?.length > 0 && t.status !== 'removed' && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 4 }} testID={`traveler-chain-${eid}`}>
          {t.chain.map((c: any, i: number) => (
            <React.Fragment key={c.employee_id}>
              {i > 0 && <Ionicons name="chevron-forward" size={11} color="#9CA3AF" />}
              <Text style={{ fontSize: 11.5, fontWeight: c.status === 'pending' && t.approver_ids?.includes(c.employee_id) ? '800' : '600', color: c.status === 'approved' ? '#16A34A' : c.status === 'skipped' ? '#9CA3AF' : t.approver_ids?.includes(c.employee_id) ? '#D97706' : Colors.textSecondary }}>
                {c.status === 'approved' ? '✓ ' : c.status === 'skipped' ? '↷ ' : t.approver_ids?.includes(c.employee_id) ? '⏳ ' : ''}{(c.name || c.employee_id).split(' ')[0]} <Text style={{ fontWeight: '500' }}>({c.label.toLowerCase()})</Text>
                {c.current && c.waiting_hours != null && <Text style={{ fontWeight: '600', color: c.waiting_hours > (d.sla?.limit_hours || 24) ? '#DC2626' : '#6B7280' }} testID={`traveler-step-wait-${eid}`}> · {hoursText(c.waiting_hours)}{c.reminder_count ? ` · reminded ×${c.reminder_count}` : ''}{c.escalated_at ? ' · 🚨 escalated' : ''}</Text>}
              </Text>
            </React.Fragment>
          ))}
          <Ionicons name="chevron-forward" size={11} color="#9CA3AF" /><Text style={{ fontSize: 11.5, color: Colors.textSecondary }}>{d.travel_mode === 'ground' ? 'Accounts (claim)' : 'Operations Head'}</Text>
        </View>
      )}
      {curStep?.escalated_at && <View style={st.warn} testID={`traveler-escalated-${eid}`}><Text style={st.warnTxt}>Escalated to the Operations Head by {curStep.escalated_by?.name} · {dateTime(curStep.escalated_at)} — the Operations Head can decide this line directly.</Text></View>}
      {canEscalate && (
        <TouchableOpacity style={[st.btnGhost, { borderColor: '#DC2626' }]} onPress={escalate} disabled={escalating} testID={`line-escalate-${eid}`}>
          <Ionicons name="alert-circle-outline" size={16} color="#DC2626" /><Text style={[st.btnGhostTxt, { color: '#DC2626' }]}>{escalating ? 'Asking…' : `Ask the Operations Head to step in · ${(curStep?.name || '').split(' ')[0]} has not responded after ${curStep?.reminder_count} reminders`}</Text>
        </TouchableOpacity>
      )}
      {(t.decisions?.length > 1 ? t.decisions : t.decision ? [t.decision] : []).map((dec: any, i: number) => (
        <Text key={i} style={{ fontSize: 12, color: Colors.textSecondary }}>{dec.action} by {dec.by?.name} · {dateTime(dec.at)}{dec.comment ? ` — ${dec.comment}` : ''}</Text>
      ))}
      {t.status !== 'removed' && !ground && (t.confirmed
        ? <Text style={{ fontSize: 12, color: '#16A34A', fontWeight: '700' }} testID={`traveler-confirmed-${eid}`}>Passport details confirmed ✓{t.confirmed_at ? ` · ${ddmmyyyy(t.confirmed_at)}` : ''}</Text>
        : <Text style={{ fontSize: 12, color: '#B45309', fontWeight: '700' }} testID={`traveler-unconfirmed-${eid}`}>Passport details not yet confirmed by the traveler</Text>)}
      {t.missing?.length > 0 && <Text style={{ fontSize: 12, color: '#DC2626', fontWeight: '700' }} testID={`traveler-missing-${eid}`}>Missing: {t.missing.map((x: string) => x.replace(/_/g, ' ')).join(', ')}</Text>}
      {!!t.passport_warning && <View style={st.warn}><Text style={st.warnTxt}>{t.passport_warning}</Text></View>}
      {!ground && <View>
        <KV k="As per passport" v={[p.first_name, p.middle_name, p.last_name].filter(Boolean).join(' ') || undefined} />
        <KV k="Passport" v={p.passport_number ? `${p.passport_number}${p.passport_expiry ? ` · expires ${ddmmyyyy(p.passport_expiry)}` : ''}${p.nationality ? ` · ${p.nationality}` : ''}` : undefined} />
        {!p.masked && <KV k="Date of birth" v={p.dob ? ddmmyyyy(p.dob) : undefined} />}
        <KV k="Visa" v={p.visa_required ? `${p.visa_type || 'required'}${p.visa_number ? ` · ${p.visa_number}` : ''}${p.visa_expiry ? ` · expires ${ddmmyyyy(p.visa_expiry)}` : ''}` : undefined} />
        {t.exceptions?.return_date && <KV k="Returns" v={ddmmyyyy(t.exceptions.return_date)} />}
        <KV k="Hotel exception" v={t.exceptions?.hotel_note} />
        {t.advance?.amount > 0 && <KV k="Advance" v={<Amt v={t.advance.amount} cur={t.advance.currency} size={13} testID={`traveler-advance-${eid}`} />} />}
        {t.per_diem?.total > 0 && <KV k="Per diem" v={<View style={{ flexDirection: 'row', alignItems: 'baseline', gap: 4 }}><Text style={st.v}>{t.per_diem.days} d ×</Text><Amt v={t.per_diem.rate} cur={t.per_diem.currency} size={13} /><Text style={st.v}>=</Text><Amt v={t.per_diem.total} cur={t.per_diem.currency} size={13} /></View>} />}
        {t.ticket?.pnr && <KV k="Flight" v={`PNR ${t.ticket.pnr}${t.ticket.ticket_no ? ` · ticket ${t.ticket.ticket_no}` : ''}`} testID={`traveler-ticket-${eid}`} />}
      </View>}
      {t.documents?.length > 0 && t.documents.map((f: any) => (
        <TouchableOpacity key={f.file_id} style={st.row} onPress={() => openFile(f.file_id)} testID={`traveler-doc-${f.file_id}`}>
          <Ionicons name={f.kind === 'eticket' ? 'airplane-outline' : 'document-text-outline'} size={18} color={TRAVEL_BLUE} /><Text style={{ flex: 1, marginLeft: 8, fontSize: 13, color: Colors.textPrimary }}>{f.kind === 'eticket' ? 'E-ticket' : f.kind} · {f.name}</Text><Ionicons name="download-outline" size={16} color={Colors.textSecondary} />
        </TouchableOpacity>
      ))}
      {(decide || canConfirm || canRemove) && (
        <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
          {decide && <>
            <TouchableOpacity style={[st.btn, { flex: 1, backgroundColor: '#16A34A' }]} onPress={() => setM('approve')} testID={`line-approve-${eid}`}><Ionicons name="checkmark" size={16} color="#fff" /><Text style={st.btnTxt}>Approve</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btnGhost, { flex: 1 }]} onPress={() => setM('send_back')} testID={`line-sendback-${eid}`}><Text style={st.btnGhostTxt}>Send back</Text></TouchableOpacity>
            <TouchableOpacity style={[st.btnDanger, { flex: 1 }]} onPress={() => setM('reject')} testID={`line-reject-${eid}`}><Text style={st.btnDangerTxt}>Reject</Text></TouchableOpacity>
          </>}
          {canConfirm && <TouchableOpacity style={[t.confirmed ? st.btnGhost : st.btn, { flex: 1 }]} onPress={() => setConfirm(true)} testID={`line-confirm-${eid}`}><Ionicons name="id-card-outline" size={16} color={t.confirmed ? TRAVEL_BLUE : '#fff'} /><Text style={t.confirmed ? st.btnGhostTxt : st.btnTxt}>{t.is_me ? (t.confirmed ? 'Edit my details' : 'Confirm my details') : 'Check / fix details'}</Text></TouchableOpacity>}
          {canRemove && !decide && <TouchableOpacity style={st.btnDanger} onPress={() => setM('remove')} testID={`line-remove-${eid}`}><Text style={st.btnDangerTxt}>Remove</Text></TouchableOpacity>}
        </View>
      )}
      <CommentSheet visible={!!m} title={m === 'approve' ? `Approve ${t.name}` : m === 'reject' ? `Reject ${t.name}'s travel` : m === 'send_back' ? 'Send the request back' : `Remove ${t.name} from the trip`}
        hint={m === 'reject' ? 'The traveler is removed from this trip; the others continue.' : m === 'send_back' ? 'The whole request goes back to the requester to edit and resubmit.' : undefined}
        need={m !== 'approve'} danger={m === 'reject' || m === 'remove'} submitLabel={m === 'approve' ? 'Approve' : m === 'reject' ? 'Reject' : m === 'send_back' ? 'Send back' : 'Remove'} onClose={() => setM(null)} onSubmit={go} testID={`line-sheet-${eid}`} />
      {confirm && <ConfirmSheet visible t={t} trip={d} onClose={() => setConfirm(false)} onDone={reload} />}
    </View>
  );
}

export function TravelerLines({ d, reload }: { d: any; reload: () => void }) {
  const rows = [...(d.travelers || [])].sort((a, b) => (a.status === 'removed' ? 1 : 0) - (b.status === 'removed' ? 1 : 0));
  const active = rows.filter((t) => t.status !== 'removed').length;
  return (
    <>
      <Text style={st.section}>Travelers · {active}</Text>
      {rows.map((t) => <TravelerLine key={t.employee_id} t={t} d={d} reload={reload} />)}
    </>
  );
}
