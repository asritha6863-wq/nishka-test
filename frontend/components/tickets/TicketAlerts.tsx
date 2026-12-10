/** pt.317 — "Alerts sent" on a ticket: every WhatsApp message behind it with its delivery tick (✓ sent · ✓✓ delivered · blue ✓✓ read · ✗ failed · ⏳ no receipt). */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { tickOf, uaeDate, uaeTime, shortName } from './ticks';

interface Row { log_id: string; name: string; employee_id?: string | null; phone_masked: string; label: string; kind?: string | null; message: string; sent_at: string; tick: string; tick_at?: string | null; error?: string | null; reason?: string | null; tick_error?: string | null }
const WA = '#128C7E';

export function TicketAlerts({ ticketId, showEmpty = false }: { ticketId: string; showEmpty?: boolean }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [conn, setConn] = useState<{ connected: boolean; hint?: string | null } | null>(null);
  const [allowed, setAllowed] = useState(true);
  const [openId, setOpenId] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { const r = await api.get('/whatsapp/delivery/for', { params: { ref_type: 'ticket', ref_id: ticketId } }); setRows(r.data.rows || []); setConn(r.data.connection); }
    catch (e: any) { if (e?.response?.status === 403) setAllowed(false); setRows([]); }
  }, [ticketId]);
  useEffect(() => { load(); }, [load]);
  if (!allowed || rows === null || (!rows.length && !showEmpty)) return null;
  return (
    <View style={styles.card} testID="ticket-alerts">
      <View style={styles.head}>
        <Ionicons name="logo-whatsapp" size={18} color={WA} />
        <Text style={styles.title}>WhatsApp alerts · {rows.length}</Text>
        <TouchableOpacity onPress={load} testID="ticket-alerts-refresh"><Ionicons name="refresh" size={16} color={WA} /></TouchableOpacity>
      </View>
      {conn && !conn.connected && <Text style={styles.hint} testID="ticket-alerts-hint">Receipts not connected — delivered / read ticks appear once e& Nexus sends message-status updates to Nishka One.</Text>}
      {!rows.length ? <Text style={styles.empty}>No WhatsApp alerts for this ticket yet.</Text> : rows.map((r) => {
        const t = tickOf(r.tick);
        const open = openId === r.log_id;
        return (
          <TouchableOpacity key={r.log_id} style={styles.row} onPress={() => setOpenId(open ? null : r.log_id)} testID={`ticket-alert-${r.log_id}`}>
            <Text style={[styles.glyph, { color: t.color }]} testID={`ticket-alert-tick-${r.log_id}`}>{t.glyph}</Text>
            <View style={{ flex: 1 }}>
              <Text style={styles.name} numberOfLines={1}>{shortName(r.name)}{r.employee_id ? <Text style={styles.eid}> #{r.employee_id}</Text> : null} <Text style={styles.kind}>· {r.kind ? r.kind.replace(/_/g, ' ') : r.label}</Text></Text>
              <Text style={styles.meta}>{t.label}{r.tick_at && r.tick !== 'sent' ? ` ${uaeTime(r.tick_at)}` : ''} · sent {uaeDate(r.sent_at)} {uaeTime(r.sent_at)} · {r.phone_masked}{r.reason || r.error || r.tick_error ? ` · ${r.reason || r.error || r.tick_error}` : ''}</Text>
              {open && <Text style={styles.msg}>{r.message}</Text>}
            </View>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: WA + '0D', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: WA + '40', gap: 6, marginBottom: 20 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: WA, flex: 1 },
  hint: { fontSize: 11.5, color: '#92400E', fontStyle: 'italic' },
  empty: { fontSize: 12.5, color: Colors.textSecondary },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 5 },
  glyph: { fontSize: 15, fontWeight: '900', width: 26, textAlign: 'center', marginTop: 1 },
  name: { fontSize: 13, fontWeight: '700', color: Colors.textPrimary },
  eid: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  kind: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  meta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  msg: { fontSize: 12, color: Colors.textPrimary, marginTop: 4, backgroundColor: '#fff', borderRadius: 8, padding: 8 },
});
