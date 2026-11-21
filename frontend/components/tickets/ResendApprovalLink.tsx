/** pt.569 — anyone who can see a ticket waiting for approval sends the approver a fresh WhatsApp + e-mail link (and the app bell). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { ddmmyyyy } from '../procurement/shared';

type T = { ticket_id: string; status: string; pending_approval_by?: string | null; pending_approval_by_name?: string | null; approval_resent?: { at?: string; by_name?: string } | null };

export function ResendApprovalLink({ ticket, me, onSent }: { ticket: T; me: string; onSent: () => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  if (ticket.status !== 'pending_approval' || !ticket.pending_approval_by || ticket.pending_approval_by === me) return null;
  const name = ticket.pending_approval_by_name || ticket.pending_approval_by;
  const last = ticket.approval_resent;
  const send = async () => {
    setBusy(true); setMsg(null);
    try { const r = (await api.post(`/tickets/${ticket.ticket_id}/resend-approval`, {}, { timeout: 60000 })).data; setMsg({ ok: true, text: r.message }); onSent(); }
    catch (e: any) { setMsg({ ok: false, text: e?.response?.data?.detail || 'Could not send the link' }); }
    finally { setBusy(false); }
  };
  return (
    <View style={s.card} testID="ticket-resend-approval">
      <View style={{ flex: 1 }}>
        <Text style={s.title}>Waiting for {name}'s approval</Text>
        <Text style={s.sub} testID="ticket-resend-last">{last?.at ? `Link last re-sent ${ddmmyyyy(last.at)}${last.by_name ? ` by ${last.by_name}` : ''}` : 'Link lost or expired? Send a fresh one.'}</Text>
        {!!msg && <Text style={[s.msg, !msg.ok && { color: '#B91C1C' }]} testID="ticket-resend-msg">{msg.text}</Text>}
      </View>
      <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID="ticket-resend-approval-btn">
        {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="paper-plane" size={14} color="#fff" />}
        <Text style={s.btnTxt}>Resend approval link</Text>
      </TouchableOpacity>
    </View>
  );
}

const s = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginHorizontal: 16, marginTop: 12 },
  title: { fontSize: 13.5, fontWeight: '800', color: '#92400E' },
  sub: { fontSize: 11.5, color: '#6B7280', marginTop: 2 },
  msg: { fontSize: 12, fontWeight: '700', color: '#047857', marginTop: 4 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#B45309', borderRadius: 9, paddingHorizontal: 12, paddingVertical: 8 },
  btnTxt: { fontSize: 12.5, fontWeight: '800', color: '#fff' },
});
