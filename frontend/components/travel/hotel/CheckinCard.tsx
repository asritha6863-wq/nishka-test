/** pt.511 — check-in WhatsApp the day before (10:00 UAE): when it goes, what it says; the desk can send it now */
import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../../constants/Colors';
import { api } from '../../../services/api';
import { st, notify, ddmmyyyy, dateTime } from '../shared';

export function CheckinCard({ d }: { d: any }) {
  const [c, setC] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const booked = !!d.booking?.hotel && ['booked', 'bill_submitted', 'paid'].includes(d.status);
  const load = () => api.get(`/travel/requests/${d.trip_id}/checkin-reminder`).then((r) => setC(r.data)).catch(() => setC(null));
  useEffect(() => { if (booked) load(); }, [booked, d.status]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!booked || !c?.eligible) return null;
  const send = async () => {
    setBusy(true);
    try { const r = await api.post(`/travel/requests/${d.trip_id}/checkin-reminder`); notify('Sent', `Check-in WhatsApp to ${r.data.sent.map((x: any) => x.name).join(', ') || 'nobody'}`); load(); }
    catch (e: any) { notify('Could not send', e?.response?.data?.detail || 'Please try again'); } finally { setBusy(false); }
  };
  const when = c.sent ? `Sent ${dateTime(c.sent.at)} to ${(c.sent.to || []).map((t: any) => `${t.name} (${t.whatsapp || '—'})`).join(', ')}`
    : !c.enabled ? 'Switched off in Travel settings' : `Goes at ${String(c.hour).padStart(2, '0')}:00 UAE on ${ddmmyyyy(c.due_on)} to ${(c.to || []).map((t: any) => t.name).join(', ') || 'the guests'}`;
  return (
    <View style={[st.card, { gap: 6, borderLeftWidth: 4, borderLeftColor: '#16A34A' }]} testID="checkin-card">
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}><Ionicons name="logo-whatsapp" size={16} color="#16A34A" /><Text style={[st.section, { marginBottom: 0 }]}>Check-in WhatsApp</Text></View>
      <Text style={st.hint} testID="checkin-when">{when}</Text>
      {!!c.text && <Text style={{ fontSize: 12, color: Colors.textPrimary, backgroundColor: '#F0FDF4', borderRadius: 10, padding: 10, lineHeight: 18 }} testID="checkin-text">{c.text}</Text>}
      {c.can_send && <TouchableOpacity style={[st.btnGhost, busy && { opacity: 0.6 }]} onPress={send} disabled={busy} testID="checkin-send"><Ionicons name="send-outline" size={15} color="#16A34A" /><Text style={st.btnGhostTxt}>{busy ? 'Sending…' : c.sent ? 'Send again now' : 'Send now'}</Text></TouchableOpacity>}
    </View>
  );
}
