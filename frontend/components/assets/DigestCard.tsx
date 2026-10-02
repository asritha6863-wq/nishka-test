/** pt.309 — what the Monday IT digest would say right now + "Send now" for IT */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { Asset, ASSET_TEAL, ddmmyyyy, notify } from './shared';

export function DigestCard({ manage }: { manage: boolean }) {
  const router = useRouter();
  const [d, setD] = useState<{ warranties: Asset[]; renewals: Asset[]; last_sent?: any; enabled: boolean; hour_uae: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get('/assets/digest/status').then((r) => setD(r.data)).catch(() => setD(null));
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const items = [...d.renewals, ...d.warranties];
  const send = async () => {
    setBusy(true);
    try { const r = await api.post('/assets/digest/run', { dry_run: false }); notify('Digest sent', `Sent to ${r.data.sent} IT contact(s) — ${r.data.warranties} warranties · ${r.data.renewals} renewals.`); load(); }
    catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not send'); } finally { setBusy(false); }
  };
  return (
    <View style={styles.card} testID="asset-digest-card">
      <View style={styles.head}>
        <Ionicons name="shield-checkmark-outline" size={18} color={ASSET_TEAL} />
        <Text style={styles.title}>Monday IT digest</Text>
        <Text style={styles.meta}>{d.enabled ? `Mondays ${String(d.hour_uae).padStart(2, '0')}:00 UAE` : 'off'}</Text>
      </View>
      <Text style={styles.sub} testID="asset-digest-counts">{d.warranties.length} warrant{d.warranties.length === 1 ? 'y' : 'ies'} ending ≤ 60 days or expired · {d.renewals.length} licence / subscription renewal{d.renewals.length === 1 ? '' : 's'} due</Text>
      {items.slice(0, 6).map((a) => {
        const left = a.warranty_days_left ?? 0;
        return (
          <TouchableOpacity key={a.asset_id} style={styles.row} onPress={() => router.push(`/it-assets/${a.asset_id}` as any)} testID={`asset-digest-item-${a.tag}`}>
            <Ionicons name={a.is_license ? 'key-outline' : 'shield-outline'} size={14} color={left < 0 ? '#DC2626' : '#D97706'} />
            <Text style={styles.rowTxt} numberOfLines={1}>{a.tag} · {[a.brand, a.model].filter(Boolean).join(' ')}{a.assigned_to ? ` · ${a.assigned_to.name.split(' ')[0]}` : ''}</Text>
            <Text style={[styles.rowWhen, { color: left < 0 ? '#DC2626' : '#B45309' }]}>{left < 0 ? `overdue ${-left}d` : left === 0 ? 'today' : `${ddmmyyyy(a.purchase?.warranty_until)} · ${left}d`}</Text>
          </TouchableOpacity>
        );
      })}
      {items.length > 6 && <Text style={styles.meta}>+{items.length - 6} more in the digest</Text>}
      {manage && (
        <View style={{ flexDirection: 'row', gap: 8, marginTop: 4 }}>
          <TouchableOpacity style={styles.btn} onPress={send} disabled={busy} testID="asset-digest-send">
            {busy ? <ActivityIndicator size="small" color="#fff" /> : <><Ionicons name="paper-plane-outline" size={14} color="#fff" /><Text style={styles.btnTxt}>Send digest now</Text></>}
          </TouchableOpacity>
          {d.last_sent && <Text style={[styles.meta, { alignSelf: 'center' }]}>last: week {d.last_sent.week}</Text>}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  meta: { fontSize: 11, color: Colors.textSecondary },
  sub: { fontSize: 12, color: Colors.textSecondary },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  rowTxt: { flex: 1, fontSize: 12.5, color: Colors.textPrimary },
  rowWhen: { fontSize: 11.5, fontWeight: '700' },
  btn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: ASSET_TEAL, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 },
  btnTxt: { color: '#fff', fontSize: 12.5, fontWeight: '800' },
});
