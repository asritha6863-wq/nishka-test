/** pt.585 — SuperAdmin / 007 only: delete a test or mistaken ticket (backup kept, restorable from the desk; the number goes to the next new ticket). */
import React, { useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator, Modal, TextInput, Platform, Alert } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

export function DeleteTicket({ ticketId, onDeleted }: { ticketId: string; onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState('');
  const [reason, setReason] = useState('Test ticket');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const ok = confirm.trim().toUpperCase() === ticketId.toUpperCase() && reason.trim().length >= 3;
  const go = async () => {
    setBusy(true); setErr('');
    try {
      const r = (await api.post(`/tickets/${ticketId}/delete`, { confirm: confirm.trim(), reason: reason.trim() })).data;
      setOpen(false);
      if (Platform.OS === 'web') window.alert(r.message); else Alert.alert('Ticket deleted', r.message);
      onDeleted();
    } catch (e: any) { setErr(e?.response?.data?.detail || 'Could not delete the ticket'); } finally { setBusy(false); }
  };
  return (
    <>
      <TouchableOpacity style={s.open} onPress={() => { setConfirm(''); setErr(''); setOpen(true); }} testID="ticket-delete-btn">
        <Ionicons name="trash-outline" size={15} color="#B91C1C" />
        <Text style={s.openTxt}>Delete this ticket (test / mistake)</Text>
      </TouchableOpacity>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <View style={s.back}>
          <View style={s.box} testID="ticket-delete-modal">
            <Text style={s.title}>Delete {ticketId}?</Text>
            <Text style={s.sub}>It disappears from every list, dashboard and bell. A backup copy is kept (the SuperAdmin can restore it from the desk → Ticketing Dashboard) and the number {ticketId} goes to the next new ticket.</Text>
            <Text style={s.label}>Type the ticket number to confirm</Text>
            <TextInput value={confirm} onChangeText={setConfirm} placeholder={ticketId} autoCapitalize="characters" style={s.input} testID="ticket-delete-confirm" />
            <Text style={s.label}>Why?</Text>
            <TextInput value={reason} onChangeText={setReason} style={s.input} testID="ticket-delete-reason" />
            {!!err && <Text style={s.err} testID="ticket-delete-error">{err}</Text>}
            <View style={s.row}>
              <TouchableOpacity style={s.cancel} onPress={() => setOpen(false)} testID="ticket-delete-cancel"><Text style={s.cancelTxt}>Cancel</Text></TouchableOpacity>
              <TouchableOpacity style={[s.del, (!ok || busy) && { opacity: 0.5 }]} disabled={!ok || busy} onPress={go} testID="ticket-delete-submit">
                {busy ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="trash" size={14} color="#fff" />}
                <Text style={s.delTxt}>Delete ticket</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </>
  );
}

const s = StyleSheet.create({
  open: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, marginHorizontal: 16, marginTop: 12, paddingVertical: 11, borderRadius: 10, borderWidth: 1, borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  openTxt: { color: '#B91C1C', fontWeight: '700', fontSize: 13 },
  back: { flex: 1, backgroundColor: 'rgba(15,23,42,0.45)', alignItems: 'center', justifyContent: 'center', padding: 20 },
  box: { width: '100%', maxWidth: 440, backgroundColor: '#fff', borderRadius: 16, padding: 18 },
  title: { fontSize: 17, fontWeight: '800', color: '#991B1B' },
  sub: { fontSize: 12.5, color: '#4B5563', marginTop: 6, lineHeight: 18 },
  label: { fontSize: 12, fontWeight: '700', color: '#374151', marginTop: 14, marginBottom: 6 },
  input: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: '#111827' },
  err: { color: '#B91C1C', fontSize: 12.5, marginTop: 10 },
  row: { flexDirection: 'row', justifyContent: 'flex-end', gap: 10, marginTop: 18 },
  cancel: { paddingHorizontal: 16, paddingVertical: 10, borderRadius: 10, backgroundColor: '#F3F4F6' },
  cancelTxt: { fontWeight: '700', color: '#374151' },
  del: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 16, paddingVertical: 10, borderRadius: 10, backgroundColor: '#B91C1C' },
  delTxt: { fontWeight: '800', color: '#fff' },
});
