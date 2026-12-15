// pt.594 — the store says the confirmation e-mail never arrived: IT on the ticket (or an admin / Mr. Javeed) re-sends it, 10 minutes apart.
import React, { useState } from 'react';
import { Text, StyleSheet, TouchableOpacity, ActivityIndicator, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { notify } from '../assets/shared';

export function ResendConfirmMail({ ticketId, onDone, who }: { ticketId: string; onDone: () => void; who?: string }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const send = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/ticket-confirm/${ticketId}/resend`);
      setMsg(r.data?.message || 'Re-sent');
      notify('Re-sent', r.data?.message || 'Confirmation e-mail re-sent');
      onDone();
    } catch (e: any) { notify('Not re-sent', e?.response?.data?.detail || 'Could not re-send the e-mail'); }
    finally { setBusy(false); }
  };
  return (
    <View style={s.wrap}>
      <TouchableOpacity style={s.btn} onPress={send} disabled={busy} testID="resend-confirm-mail-btn">
        {busy ? <ActivityIndicator size="small" color="#0F766E" /> : <Ionicons name="mail-unread-outline" size={16} color="#0F766E" />}
        <Text style={s.txt}>{who || 'Store'} didn't get the e-mail? Re-send it</Text>
      </TouchableOpacity>
      {!!msg && <Text style={s.msg} testID="resend-confirm-mail-msg">{msg}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { marginTop: 8, marginBottom: 12 },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start', borderWidth: 1, borderColor: '#99F6E4', backgroundColor: '#F0FDFA', borderRadius: 999, paddingVertical: 8, paddingHorizontal: 14 },
  txt: { fontSize: 12.5, fontWeight: '700', color: '#0F766E' },
  msg: { fontSize: 11.5, color: '#115E59', marginTop: 4 },
});
