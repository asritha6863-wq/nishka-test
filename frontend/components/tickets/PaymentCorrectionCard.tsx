/** pt.329 — Payment-mode correction card on the ticket page: the structured details, who approves, the fixed owner,
 *  and the owner's "Corrected in JewelStep" action (the only way this ticket resolves). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, TextInput, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import * as Clipboard from 'expo-clipboard';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { notify } from '../assets/shared';
import { uaeDate, uaeTime } from './ticks';
import { FixPhotos, useFixPhotos, uploadFixPhotos } from './FixPhotos';
const uaeDateTime = (iso?: string | null) => (iso ? `${uaeDate(iso)}, ${uaeTime(iso)}` : '');

const AMBER = '#92400E';
const OPEN = ['open', 'approved', 'assigned', 'in_progress', 'waiting_user', 'escalated'];

export function PaymentCorrectionCard({ ticket, employeeId, isAdmin, onDone }: { ticket: any; employeeId: string; isAdmin?: boolean; onDone: () => void }) {
  const d = ticket?.payment_correction;
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const canComplete = !!d && (ticket.assigned_to === employeeId || !!isAdmin) && OPEN.includes(ticket.status) && !d.corrected;
  const again = !!d && !d.corrected && (d.attempts || []).length > 0;   // the store said "not fixed" → correct again → the store is asked again
  const fix = useFixPhotos(canComplete);   // pt.594 — BEFORE / AFTER screenshots are required to finish
  if (!d) return null;
  const complete = async () => {
    if (!fix.ready) return notify('Screenshots needed', 'Add a BEFORE and an AFTER screenshot — both are required to finish a ticket');
    setBusy(true);
    try {
      const ids = await uploadFixPhotos(ticket.ticket_id, employeeId, fix.value);
      const r = await api.post(`/payment-corrections/${ticket.ticket_id}/complete`, { note: note.trim(), ...ids });
      notify('Corrected', r.data?.message || 'Marked as corrected — the store has been asked to confirm.');
      setNote('');
      fix.clear();
      onDone();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || e?.message || 'Could not record the correction'); }
    finally { setBusy(false); }
  };
  const row = (k: string, v: any, tid: string, copy?: string) => (
    <View style={styles.r} key={k}><Text style={styles.k}>{k}</Text><Text style={styles.v} testID={tid} selectable>{v ?? '—'}</Text>
      {!!copy && <TouchableOpacity onPress={async () => { await Clipboard.setStringAsync(copy); notify('Copied', `${copy} copied — paste it in JewelStep`); }} style={styles.copy} testID={`${tid}-copy`}><Ionicons name="copy-outline" size={14} color={AMBER} /><Text style={styles.copyTxt}>Copy</Text></TouchableOpacity>}
    </View>
  );
  return (
    <View style={[styles.card, d.late && { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' }]} testID="pm-card">
      <View style={styles.head}>
        <Ionicons name="card-outline" size={16} color={d.late ? '#B91C1C' : AMBER} />
        <Text style={[styles.title, d.late && { color: '#B91C1C' }]}>Payment-mode correction · {d.tier_label}</Text>
        {d.corrected ? <View style={[styles.badge, { backgroundColor: '#047857' }]} testID="pm-corrected-badge"><Text style={styles.badgeTxt}>CORRECTED</Text></View>
          : d.late ? <View style={[styles.badge, { backgroundColor: '#B91C1C' }]} testID="pm-late-badge"><Text style={styles.badgeTxt}>LATE · FINANCE COPIED</Text></View> : null}
      </View>
      {row('Invoice / bill', `${d.invoice_no} · ${d.invoice_date_ddmm}`, 'pm-invoice', d.invoice_no)}
      {row('Amount', `AED ${Number(d.amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}`, 'pm-amount-v')}
      {row('Change', `${d.wrong_mode}  →  ${d.correct_mode}`, 'pm-change')}
      {!!d.reason && row('Reason', d.reason, 'pm-reason-v')}
      {row('Approval', `${d.approval_rule}${d.approved_at ? ` · approved ${uaeDateTime(d.approved_at)}` : ticket.status === 'pending_approval' ? ' · waiting' : ''}`, 'pm-approval')}
      {row('Corrected by', d.owner?.name ? `${d.owner.name} only — cannot be reassigned` : 'IT', 'pm-owner')}
      {(d.attempts || []).map((a: any, i: number) => (   // corrected before, the store said "not fixed" → corrected again below
        <Text key={i} style={styles.attempt} testID={`pm-attempt-${i}`}>Corrected {uaeDateTime(a.at)} by {a.by_name} — the store said it is not fixed{a.not_fixed?.by_name ? ` (${a.not_fixed.by_name})` : ''}{a.not_fixed?.reason ? `: “${a.not_fixed.reason}”` : ''}</Text>
      ))}
      {d.corrected && row('Corrected in JewelStep', `${uaeDateTime(d.corrected.at)} by ${d.corrected.by_name}${d.corrected.note ? ` — ${d.corrected.note}` : ''}`, 'pm-corrected')}
      {(d.finance_notified || []).length > 0 && <Text style={styles.fin} testID="pm-finance">Finance told: {(d.finance_notified || []).map((f: any) => f.event.replace('_', ' ')).join(', ')}</Text>}
      {canComplete && (
        <View style={styles.action} testID="pm-complete-panel">
          <Text style={styles.actionTitle}>{again ? 'Corrected it again in JewelStep?' : 'Done in JewelStep?'}</Text>
          <Text style={styles.actionHint} testID={again ? 'pm-again-hint' : undefined}>{again ? 'The store said the last correction is not right. Correct it again and record it here — the store is asked to confirm again.' : 'Record it here — the store head and Finance are told and the store confirms. Generic "Resolve" is disabled for this ticket.'}</Text>
          <TextInput style={styles.input} value={note} onChangeText={setNote} placeholder="Note (optional) — e.g. corrected on bill 24518, day-end re-run" placeholderTextColor={Colors.textDisabled} testID="pm-complete-note" />
          <FixPhotos fix={fix} />
          <TouchableOpacity style={[styles.btn, !fix.ready && { opacity: 0.55 }]} onPress={complete} disabled={busy} testID="pm-complete-btn">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="checkmark-done" size={16} color="#fff" /><Text style={styles.btnTxt}>Corrected in JewelStep — {d.wrong_mode} → {d.correct_mode}</Text></>}
          </TouchableOpacity>
        </View>
      )}
      {!canComplete && OPEN.includes(ticket.status) && !d.corrected && <Text style={styles.wait} testID="pm-waiting">Waiting for {d.owner?.name ? String(d.owner.name).split(' ')[0] : 'IT'} to correct it {again ? 'again ' : ''}in JewelStep.</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#FFFBEB', borderRadius: 12, padding: 14, marginBottom: 14 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 8, flexWrap: 'wrap' },
  title: { fontSize: 14, fontWeight: '800', color: AMBER, flex: 1 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  badgeTxt: { color: '#fff', fontSize: 10, fontWeight: '800' },
  r: { flexDirection: 'row', gap: 10, paddingVertical: 4, alignItems: 'center' },
  copy: { flexDirection: 'row', alignItems: 'center', gap: 4, borderWidth: 1, borderColor: '#FDE68A', backgroundColor: '#fff', borderRadius: 999, paddingHorizontal: 9, paddingVertical: 4 },
  copyTxt: { fontSize: 11.5, fontWeight: '800', color: AMBER },
  k: { width: 110, fontSize: 12, color: Colors.textSecondary, fontWeight: '600' },
  v: { flex: 1, fontSize: 13, color: Colors.textPrimary, fontWeight: '600' },
  fin: { fontSize: 11.5, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 4 },
  attempt: { fontSize: 11.5, color: '#B45309', backgroundColor: '#FEF3C7', borderRadius: 8, padding: 8, marginTop: 6, lineHeight: 16, fontWeight: '600' },
  action: { marginTop: 12, padding: 12, borderRadius: 10, backgroundColor: '#fff', borderWidth: 1, borderColor: '#FDE68A' },
  actionTitle: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  actionHint: { fontSize: 11.5, color: Colors.textSecondary, lineHeight: 16, marginTop: 2, marginBottom: 10 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 9, fontSize: 13, color: Colors.textPrimary, marginBottom: 10 },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#047857', borderRadius: 10, paddingVertical: 12 },
  btnTxt: { color: '#fff', fontWeight: '800', fontSize: 13 },
  wait: { fontSize: 12, color: Colors.textSecondary, fontStyle: 'italic', marginTop: 8 },
});
