/** pt.308 — on a Helpdesk ticket: the asset(s) bought for it — IT hands over, the requester confirms receipt */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { Asset, STATUS_COLORS, TYPE_ICONS, ASSET_TEAL, notify } from './shared';

export function TicketAssetsCard({ ticketId, meId, isITSide, onChanged }: { ticketId: string; meId: string; isITSide: boolean; onChanged: () => void }) {
  const [rows, setRows] = useState<Asset[] | null>(null);
  const [creator, setCreator] = useState<{ employee_id: string; name: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { const r = await api.get(`/assets/for-ticket/${ticketId}`); setRows(r.data?.assets || []); setCreator(r.data?.creator || null); } catch { setRows([]); }
  }, [ticketId]);
  useEffect(() => { load(); }, [load]);
  if (!rows || !rows.length) return null;

  const act = async (a: Asset, path: string, body: any, ok: string) => {
    setBusy(a.asset_id);
    try { await api.post(`/it-assets/${a.asset_id}/${path}`, body); notify('Done', ok); await load(); onChanged(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Failed'); } finally { setBusy(null); }
  };

  return (
    <View style={styles.card} testID="ticket-assets-card">
      <Text style={styles.title}>Asset for this ticket</Text>
      {rows.map((a) => {
        const mine = a.pending_handover?.to?.employee_id === meId;
        return (
          <View key={a.asset_id} style={styles.row} testID={`ticket-asset-${a.tag}`}>
            <Ionicons name={TYPE_ICONS[a.type] || 'cube-outline'} size={20} color={ASSET_TEAL} />
            <View style={{ flex: 1 }}>
              <Text style={styles.tag}>{a.tag} <Text style={[styles.status, { color: STATUS_COLORS[a.status] || Colors.textSecondary }]}>· {a.status_label}</Text></Text>
              <Text style={styles.meta} numberOfLines={2}>{[a.type_label, a.brand, a.model].filter(Boolean).join(' · ')}{a.purchase?.po_number ? ` · ${a.purchase.po_number}` : ''}</Text>
              {a.status === 'pending_receipt' && <Text style={styles.meta}>Handed to {a.pending_handover?.to?.name} — awaiting confirmation</Text>}
              {a.status === 'assigned' && <Text style={styles.meta}>Registered to {a.assigned_to?.name}</Text>}
            </View>
            {a.status === 'in_stock' && isITSide && creator?.employee_id && (
              <TouchableOpacity style={[styles.btn, { backgroundColor: ASSET_TEAL }]} disabled={busy === a.asset_id}
                onPress={() => act(a, 'assign', { to_employee_id: creator.employee_id, note: `Helpdesk ${ticketId}` }, `${a.tag} handed to ${creator.name} — they confirm receipt next.`)} testID={`ticket-asset-handover-${a.tag}`}>
                {busy === a.asset_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Hand over to {creator.name.split(' ')[0]}</Text>}
              </TouchableOpacity>
            )}
            {a.status === 'pending_receipt' && mine && (
              <TouchableOpacity style={[styles.btn, { backgroundColor: '#16A34A' }]} disabled={busy === a.asset_id}
                onPress={() => act(a, 'confirm-receipt', { note: '' }, `${a.tag} is now registered to you. Ticket closed.`)} testID={`ticket-asset-confirm-${a.tag}`}>
                {busy === a.asset_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.btnTxt}>Confirm received</Text>}
              </TouchableOpacity>
            )}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: ASSET_TEAL + '0D', borderRadius: 12, padding: 12, borderWidth: 1, borderColor: ASSET_TEAL + '40', gap: 8 },
  title: { fontSize: 13, fontWeight: '800', color: ASSET_TEAL },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  tag: { fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  status: { fontSize: 12, fontWeight: '700' },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  btn: { borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, minWidth: 90, alignItems: 'center' },
  btnTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
});
