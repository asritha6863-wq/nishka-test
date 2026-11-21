/** pt.572 — "Resend approval link" on a waiting request / PO: the requester, Procurement or an admin sends a fresh WhatsApp + e-mail link. */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { ddmmyyyy } from './shared';

type Last = { at?: string; by_name?: string } | null | undefined;

export function ResendApprovalCard({ title, path, last, onSent, testID }: { title: string; path: string; last: Last; onSent: () => void; testID: string }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const send = async () => {
    setBusy(true); setMsg(null);
    try { const r = (await api.post(path, {}, { timeout: 60000 })).data; setMsg({ ok: true, text: r.message }); onSent(); }
    catch (e: any) { setMsg({ ok: false, text: e?.response?.data?.detail || 'Could not send the link' }); }
    finally { setBusy(false); }
  };
  return (
    <View style={s.card} testID={testID}>
      <Text style={s.title}>{title}</Text>
      <Text style={s.sub} testID={`${testID}-last`}>{last?.at ? `Link last re-sent ${ddmmyyyy(last.at)}${last.by_name ? ` by ${last.by_name}` : ''}` : 'Link lost or expired? Send a fresh one.'}</Text>
      {!!msg && <Text style={[s.msg, !msg.ok && { color: '#B91C1C' }]} testID={`${testID}-msg`}>{msg.text}</Text>}
      <TouchableOpacity style={[s.btn, busy && { opacity: 0.6 }]} disabled={busy} onPress={send} testID={`${testID}-btn`}>
        {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="paper-plane" size={14} color="#fff" />}
        <Text style={s.btnTxt}>Resend approval link</Text>
      </TouchableOpacity>
    </View>
  );
}

const s = StyleSheet.create({
  card: { gap: 4, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FDE68A', borderRadius: 12, padding: 12, marginTop: 8 },
  title: { fontSize: 13.5, fontWeight: '800', color: '#92400E' },
  sub: { fontSize: 11.5, color: '#6B7280' },
  msg: { fontSize: 12, fontWeight: '700', color: '#047857' },
  btn: { alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#B45309', borderRadius: 9, paddingHorizontal: 12, paddingVertical: 8, marginTop: 6 },
  btnTxt: { fontSize: 12.5, fontWeight: '800', color: '#fff' },
});
