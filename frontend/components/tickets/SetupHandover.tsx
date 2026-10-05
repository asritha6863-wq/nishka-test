/** pt.317 — IT setup ticket hand-over: IT seals the login details to the requester; the requester opens them and confirms receipt in one tap. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator, Modal, ScrollView, Platform, Share } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate, uaeTime, shortName } from './ticks';

export interface HandoverMeta { version: number; sealed: boolean; systems: string[]; count: number; sent_at: string; by: string; by_name: string; for_employee_id: string; received_at?: string | null; visible_until?: string | null; viewed_at?: string | null; note_public?: string | null; password_changed_at?: string | null }
interface Cred { system: string; username?: string | null; secret?: string | null; link?: string | null; note?: string | null }
const TEAL = '#0F766E';
const emptyRow = (): Cred => ({ system: '', username: '', secret: '', link: '', note: '' });

const copy = async (v: string) => {
  try {
    if (Platform.OS === 'web' && typeof navigator !== 'undefined' && (navigator as any).clipboard) { await (navigator as any).clipboard.writeText(v); notify('Copied', 'Copied to clipboard'); }
    else await Share.share({ message: v });
  } catch { /* ignore */ }
};

export function SetupHandover({ ticket, meId, isITSide, checklistDone, onChanged }: { ticket: any; meId: string; isITSide: boolean; checklistDone: boolean; onChanged: () => void }) {
  const meta: HandoverMeta | null = ticket.handover_meta || null;
  const isRequester = ticket.created_by === meId;
  const status: string = ticket.status;
  const resolvable = ['in_progress', 'waiting_user', 'assigned', 'approved', 'open', 'escalated'].includes(status);
  const awaiting = status === 'pending_confirmation' || status === 'resolved';
  const [open, setOpen] = useState(false);
  const [notes, setNotes] = useState('');
  const [note, setNote] = useState('');
  const [rows, setRows] = useState<Cred[]>([emptyRow()]);
  const [busy, setBusy] = useState(false);
  const [revealed, setRevealed] = useState<{ credentials: Cred[]; note: string; visible_until?: string | null } | null>(null);
  const [hiddenMsg, setHiddenMsg] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');

  const submit = async () => {
    setBusy(true);
    try {
      await api.post(`/tickets/${ticket.ticket_id}/setup-handover`, { resolution_notes: notes, credentials: rows.filter((r) => r.system.trim()), note });
      setOpen(false); setNotes(''); setNote(''); setRows([emptyRow()]);
      notify('Handed over', `${shortName(ticket.created_by_name)} has been told — the ticket closes once they confirm receipt.`);
      onChanged();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Hand-over failed'); } finally { setBusy(false); }
  };
  const reveal = async () => {
    setBusy(true);
    try { const r = await api.get(`/tickets/${ticket.ticket_id}/setup-handover`); setRevealed(r.data); setHiddenMsg(null); }
    catch (e: any) { setHiddenMsg(e?.response?.data?.detail || 'Could not open the details'); } finally { setBusy(false); }
  };
  const confirm = async () => {
    setBusy(true);
    try { await api.post(`/tickets/${ticket.ticket_id}/setup-handover/confirm`, {}); notify('Thank you', 'Receipt confirmed — the ticket is closed.'); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not confirm'); } finally { setBusy(false); }
  };
  const reject = async () => {
    if (reason.trim().length < 3) { notify('Tell IT', 'Say what is missing so IT can fix it'); return; }
    setBusy(true);
    try { await api.post(`/tickets/${ticket.ticket_id}/reject-resolution?rejected_by=${meId}&reason=${encodeURIComponent(reason.trim())}`); setRejecting(false); setReason(''); notify('Sent back', 'IT has been told what is missing.'); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not send back'); } finally { setBusy(false); }
  };
  const passwordChanged = async () => {
    setBusy(true);
    try { await api.post(`/tickets/${ticket.ticket_id}/setup-handover/password-changed`, {}); setRevealed(null); notify('Thank you', 'IT has been told — the temporary login is retired and the sealed details are now hidden.'); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not record it'); } finally { setBusy(false); }
  };

  const expired = !!meta?.visible_until && meta.visible_until < new Date().toISOString();
  const pwChanged = !!meta?.password_changed_at;

  return (
    <View style={{ gap: 10 }}>
      {/* IT side */}
      {isITSide && resolvable && (
        <View style={styles.card} testID="handover-it">
          <View style={styles.head}><Ionicons name="lock-closed-outline" size={18} color={TEAL} /><Text style={styles.title}>Hand-over</Text></View>
          {checklistDone ? (
            <TouchableOpacity style={[styles.cta, { backgroundColor: TEAL }]} onPress={() => setOpen(true)} testID="handover-btn">
              <Ionicons name="key-outline" size={18} color="#fff" /><Text style={styles.ctaTxt}>Hand over & resolve</Text>
            </TouchableOpacity>
          ) : (
            <View style={styles.locked} testID="handover-locked"><Ionicons name="lock-closed" size={14} color="#92400E" /><Text style={styles.lockedTxt}>Tick every checklist item to unlock the hand-over.</Text></View>
          )}
          <Text style={styles.hint}>Login details you enter here are sealed — only {shortName(ticket.created_by_name) || 'the requester'} can open them, and only in the app.</Text>
        </View>
      )}
      {isITSide && meta && (
        <View style={styles.card} testID="handover-meta">
          <View style={styles.head}><Ionicons name={meta.received_at ? 'checkmark-done-circle' : 'hourglass-outline'} size={18} color={meta.received_at ? '#16A34A' : TEAL} /><Text style={styles.title}>{meta.received_at ? 'Hand-over received' : 'Hand-over sent'}</Text></View>
          <Text style={styles.body}>{meta.sealed ? `${meta.count} login detail${meta.count !== 1 ? 's' : ''} sealed (${meta.systems.join(', ')})` : 'No login details — plain hand-over'} for {shortName(ticket.created_by_name)} · {uaeDate(meta.sent_at)} {uaeTime(meta.sent_at)} by {shortName(meta.by_name)}{meta.version > 1 ? ` · v${meta.version}` : ''}</Text>
          <Text style={styles.meta} testID="handover-meta-state">{meta.received_at ? `Confirmed ${uaeDate(meta.received_at)} ${uaeTime(meta.received_at)}` : meta.viewed_at ? `Opened ${uaeDate(meta.viewed_at)} ${uaeTime(meta.viewed_at)} — awaiting confirmation` : 'Not opened yet — awaiting confirmation'}</Text>
          {pwChanged && <View style={styles.pwDone} testID="handover-pw-changed-it"><Ionicons name="shield-checkmark" size={14} color="#166534" /><Text style={styles.pwDoneTxt}>Temporary login retired — {shortName(ticket.created_by_name)} changed the password on {uaeDate(meta.password_changed_at)} {uaeTime(meta.password_changed_at)}.</Text></View>}
          {awaiting && (
            <TouchableOpacity style={[styles.cta, { backgroundColor: '#fff', borderWidth: 1, borderColor: TEAL }]} onPress={() => setOpen(true)} testID="handover-correct">
              <Ionicons name="refresh" size={16} color={TEAL} /><Text style={[styles.ctaTxt, { color: TEAL }]}>Send a correction</Text>
            </TouchableOpacity>
          )}
        </View>
      )}

      {/* Requester side */}
      {isRequester && meta && (
        <View style={[styles.card, { borderColor: '#16A34A66', backgroundColor: '#F0FDF4' }]} testID="handover-card">
          <View style={styles.head}><Ionicons name="gift-outline" size={18} color="#166534" /><Text style={[styles.title, { color: '#166534' }]}>{status === 'closed' ? 'Setup received' : 'Your setup is ready'}</Text></View>
          <Text style={styles.body}>{meta.sealed ? `IT sealed ${meta.count} login detail${meta.count !== 1 ? 's' : ''} for you (${meta.systems.join(', ')}).` : 'IT has finished the setup.'} {ticket.resolution_notes ? `“${ticket.resolution_notes}”` : ''}</Text>
          {!!meta.note_public && <Text style={styles.body}>{meta.note_public}</Text>}
          {meta.sealed && !revealed && !expired && !pwChanged && (
            <TouchableOpacity style={[styles.cta, { backgroundColor: '#166534' }]} onPress={reveal} disabled={busy} testID="handover-reveal">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="eye-outline" size={18} color="#fff" /><Text style={styles.ctaTxt}>View my login details</Text></>}
            </TouchableOpacity>
          )}
          {!!hiddenMsg && !pwChanged && <Text style={styles.hidden} testID="handover-hidden">{hiddenMsg}</Text>}
          {meta.sealed && expired && !hiddenMsg && !pwChanged && <Text style={styles.hidden} testID="handover-hidden">These details were hidden on {uaeDate(meta.visible_until)} — ask IT to re-send them if you still need them.</Text>}
          {meta.sealed && pwChanged && <View style={styles.pwDone} testID="handover-pw-changed"><Ionicons name="shield-checkmark" size={14} color="#166534" /><Text style={styles.pwDoneTxt}>You changed the password on {uaeDate(meta.password_changed_at)} — the temporary login is retired and the details are hidden.</Text></View>}
          {revealed && (
            <View style={{ gap: 8 }} testID="handover-revealed">
              {revealed.credentials.map((c, i) => (
                <View key={i} style={styles.cred} testID={`handover-cred-${i}`}>
                  <Text style={styles.credSys}>{c.system}</Text>
                  {!!c.username && <Row label="User" value={c.username} onCopy={() => copy(c.username!)} testID={`handover-copy-user-${i}`} />}
                  {!!c.secret && <Row label="Password" value={c.secret} mono onCopy={() => copy(c.secret!)} testID={`handover-copy-secret-${i}`} />}
                  {!!c.link && <Row label="Link" value={c.link} onCopy={() => copy(c.link!)} testID={`handover-copy-link-${i}`} />}
                  {!!c.note && <Text style={styles.meta}>{c.note}</Text>}
                </View>
              ))}
              {!!revealed.note && <Text style={styles.body}>{revealed.note}</Text>}
              {!!revealed.visible_until && <Text style={styles.meta}>Visible until {uaeDate(revealed.visible_until)}</Text>}
            </View>
          )}
          {awaiting && !rejecting && (
            <>
              <TouchableOpacity style={[styles.cta, { backgroundColor: '#16A34A' }]} onPress={confirm} disabled={busy} testID="handover-confirm">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark-circle" size={18} color="#fff" /><Text style={styles.ctaTxt}>Confirm receipt</Text></>}
              </TouchableOpacity>
              <TouchableOpacity onPress={() => setRejecting(true)} testID="handover-reject"><Text style={styles.link}>Something’s missing — send back to IT</Text></TouchableOpacity>
            </>
          )}
          {awaiting && rejecting && (
            <View style={{ gap: 6 }}>
              <TextInput style={styles.input} value={reason} onChangeText={setReason} placeholder="What is missing? e.g. the Tally user does not open" placeholderTextColor={Colors.textDisabled} testID="handover-reject-reason" />
              <View style={{ flexDirection: 'row', gap: 8, justifyContent: 'flex-end' }}>
                <TouchableOpacity style={[styles.btn, { backgroundColor: '#E5E7EB' }]} onPress={() => setRejecting(false)}><Text style={[styles.btnTxt, { color: Colors.textPrimary }]}>Back</Text></TouchableOpacity>
                <TouchableOpacity style={[styles.btn, { backgroundColor: '#DC2626' }]} onPress={reject} disabled={busy} testID="handover-reject-send"><Text style={styles.btnTxt}>Send back</Text></TouchableOpacity>
              </View>
            </View>
          )}
          {status === 'closed' && !!meta.received_at && <Text style={styles.meta} testID="handover-received">Confirmed {uaeDate(meta.received_at)} {uaeTime(meta.received_at)}{meta.sealed && meta.visible_until && !pwChanged ? ` · details visible until ${uaeDate(meta.visible_until)}` : ''}</Text>}
          {meta.sealed && !pwChanged && (revealed || !!meta.viewed_at || !!meta.received_at) && (
            <View style={styles.pwAsk} testID="handover-pw-ask">
              <Text style={styles.pwAskTxt}>Once you have signed in and set your own password, tap below — IT is told the temporary login is retired and the sealed details are hidden.</Text>
              <TouchableOpacity style={[styles.cta, { backgroundColor: '#fff', borderWidth: 1, borderColor: '#166534' }]} onPress={passwordChanged} disabled={busy} testID="handover-pw-changed-btn">
                <Ionicons name="shield-checkmark-outline" size={18} color="#166534" /><Text style={[styles.ctaTxt, { color: '#166534' }]}>I changed my password</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      )}

      {/* IT: hand-over form */}
      <Modal visible={open} animationType="slide" transparent>
        <View style={styles.overlay}>
          <View style={styles.sheet} testID="handover-modal">
            <View style={styles.head}>
              <Text style={[styles.title, { fontSize: 16, color: Colors.textPrimary }]}>Hand over to {shortName(ticket.created_by_name)}</Text>
              <TouchableOpacity onPress={() => setOpen(false)} testID="handover-close"><Ionicons name="close" size={24} color={Colors.textPrimary} /></TouchableOpacity>
            </View>
            <ScrollView style={{ maxHeight: 520 }} keyboardShouldPersistTaps="handled">
              <Text style={styles.lbl}>What was done *</Text>
              <TextInput style={[styles.input, { minHeight: 70, textAlignVertical: 'top' }]} value={notes} onChangeText={setNotes} multiline placeholder="e.g. Zoho Books users created for Accounts; Tally licence activated" placeholderTextColor={Colors.textDisabled} testID="handover-notes" />
              <Text style={[styles.lbl, { marginTop: 10 }]}>Login details (sealed to the requester)</Text>
              {rows.map((r, i) => (
                <View key={i} style={styles.credEdit} testID={`handover-row-${i}`}>
                  <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center' }}>
                    <TextInput style={[styles.input, { flex: 1 }]} value={r.system} onChangeText={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, system: v } : x)))} placeholder="System / app — e.g. Zoho Books" placeholderTextColor={Colors.textDisabled} testID={`handover-system-${i}`} />
                    {rows.length > 1 && <TouchableOpacity onPress={() => setRows(rows.filter((_, j) => j !== i))} testID={`handover-remove-${i}`}><Ionicons name="trash-outline" size={18} color="#DC2626" /></TouchableOpacity>}
                  </View>
                  <View style={{ flexDirection: 'row', gap: 6 }}>
                    <TextInput style={[styles.input, { flex: 1 }]} value={r.username || ''} onChangeText={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, username: v } : x)))} placeholder="Username / e-mail" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID={`handover-username-${i}`} />
                    <TextInput style={[styles.input, { flex: 1 }]} value={r.secret || ''} onChangeText={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, secret: v } : x)))} placeholder="Temporary password / key" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID={`handover-secret-${i}`} />
                  </View>
                  <TextInput style={styles.input} value={r.link || ''} onChangeText={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, link: v } : x)))} placeholder="Login link (optional)" placeholderTextColor={Colors.textDisabled} autoCapitalize="none" testID={`handover-link-${i}`} />
                </View>
              ))}
              <TouchableOpacity style={styles.addRow} onPress={() => setRows([...rows, emptyRow()])} testID="handover-add-row"><Ionicons name="add-circle-outline" size={16} color={TEAL} /><Text style={{ color: TEAL, fontWeight: '800', fontSize: 12.5 }}>Another system</Text></TouchableOpacity>
              <Text style={[styles.lbl, { marginTop: 10 }]}>Note for the requester (optional)</Text>
              <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="e.g. Change the password at first login" placeholderTextColor={Colors.textDisabled} testID="handover-note" />
              <Text style={styles.hint}>They get an app alert and a WhatsApp nudge (no details in the message) and confirm receipt in one tap. Details stay visible to them for 7 days after confirming.</Text>
            </ScrollView>
            <TouchableOpacity style={[styles.cta, { backgroundColor: TEAL, marginTop: 10, opacity: notes.trim().length < 3 ? 0.5 : 1 }]} onPress={submit} disabled={busy || notes.trim().length < 3} testID="handover-submit">
              {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="lock-closed" size={16} color="#fff" /><Text style={styles.ctaTxt}>Seal & hand over</Text></>}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function Row({ label, value, mono, onCopy, testID }: { label: string; value: string; mono?: boolean; onCopy: () => void; testID: string }) {
  return (
    <View style={styles.credRow}>
      <Text style={styles.credLbl}>{label}</Text>
      <Text style={[styles.credVal, mono && { fontFamily: Platform.OS === 'web' ? 'monospace' : undefined, letterSpacing: 0.5 }]} selectable>{value}</Text>
      <TouchableOpacity onPress={onCopy} testID={testID}><Ionicons name="copy-outline" size={16} color={TEAL} /></TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: TEAL + '0D', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: TEAL + '40', gap: 8 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: TEAL, flex: 1 },
  body: { fontSize: 13, color: Colors.textPrimary, lineHeight: 18 },
  meta: { fontSize: 11.5, color: Colors.textSecondary },
  hint: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 4 },
  hidden: { fontSize: 12.5, color: '#92400E', fontWeight: '600' },
  pwDone: { flexDirection: 'row', gap: 6, alignItems: 'flex-start', backgroundColor: '#DCFCE7', borderRadius: 8, padding: 8 },
  pwDoneTxt: { flex: 1, fontSize: 12, color: '#166534', fontWeight: '600', lineHeight: 17 },
  pwAsk: { gap: 6, marginTop: 4, borderTopWidth: 1, borderTopColor: '#BBF7D0', paddingTop: 8 },
  pwAskTxt: { fontSize: 12, color: '#166534', lineHeight: 17 },
  cta: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 12, borderRadius: 10 },
  ctaTxt: { color: '#fff', fontWeight: '800', fontSize: 14 },
  locked: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#FEF3C7', borderRadius: 8, padding: 10 },
  lockedTxt: { fontSize: 12.5, color: '#92400E', fontWeight: '600', flex: 1 },
  link: { color: '#B45309', fontSize: 12.5, fontWeight: '700', textAlign: 'center', paddingVertical: 4 },
  cred: { backgroundColor: '#fff', borderRadius: 10, padding: 10, gap: 4, borderWidth: 1, borderColor: '#BBF7D0' },
  credSys: { fontSize: 13, fontWeight: '800', color: '#166534' },
  credRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  credLbl: { width: 68, fontSize: 11.5, color: Colors.textSecondary },
  credVal: { flex: 1, fontSize: 13.5, color: Colors.textPrimary, fontWeight: '600' },
  credEdit: { gap: 6, backgroundColor: '#F8FAFC', borderRadius: 10, padding: 8, marginBottom: 6, borderWidth: 1, borderColor: Colors.border },
  addRow: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingVertical: 6 },
  lbl: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: Colors.border, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary, backgroundColor: '#fff' },
  btn: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: 8, minWidth: 90, alignItems: 'center' },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 12.5 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, paddingBottom: 30 },
});
