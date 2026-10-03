/** pt.308 — Home card: the assets in MY hands + anything IT handed over that I must confirm */
import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { Asset, TYPE_ICONS, ASSET_TEAL, notify } from './shared';

export function MyAssetsCard() {
  const router = useRouter();
  const [data, setData] = useState<{ assets: Asset[]; pending: Asset[]; count: number } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(async () => {
    try { const r = await api.get('/assets/my'); setData(r.data); } catch { setData(null); }
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!data || (!data.assets.length)) return null;

  const confirm = async (a: Asset) => {
    setBusy(a.asset_id);
    try {
      await api.post(`/assets/${a.asset_id}/confirm-receipt`, { note: '' });
      notify('Received', `${a.type_label} ${a.tag} is now registered to you.`);
      load();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not confirm'); } finally { setBusy(null); }
  };

  const confirmAll = async () => {
    setBusy('all');
    try {
      const r = await api.post('/assets/confirm-all', { note: '' });
      notify('Received', `${r.data.confirmed} items are now registered to you.`);
      load();
    } catch (e: any) { notify('Error', e?.response?.data?.detail || 'Could not confirm'); } finally { setBusy(null); }
  };

  return (
    <View style={styles.card} testID="my-assets-card">
      <View style={styles.head}>
        <Ionicons name="laptop-outline" size={18} color={ASSET_TEAL} />
        <Text style={styles.title}>My assets</Text>
        <Text style={styles.count}>{data.count}</Text>
      </View>
      {data.pending.length > 1 && (
        <TouchableOpacity style={styles.allBtn} onPress={confirmAll} disabled={busy === 'all'} testID="my-assets-confirm-all">
          {busy === 'all' ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="checkmark-done-outline" size={16} color="#fff" />}
          <Text style={styles.confirmTxt}>Confirm all {data.pending.length} items received</Text>
        </TouchableOpacity>
      )}
      {data.pending.map((a) => (
        <View key={a.asset_id} style={styles.pending} testID={`my-asset-pending-${a.tag}`}>
          <Ionicons name="hand-left-outline" size={18} color="#B45309" />
          <View style={{ flex: 1 }}>
            <Text style={styles.pendingTitle}>{a.type_label} {a.tag} handed to you by {a.pending_handover?.by?.name || 'IT'}</Text>
            <Text style={styles.pendingSub}>{[a.brand, a.model].filter(Boolean).join(' ') || a.model || '—'} · please confirm it is in your hands{(a as any).pending_hours >= 48 ? ` · waiting ${Math.floor((a as any).pending_hours / 24)} days` : ''}</Text>
          </View>
          <TouchableOpacity style={styles.confirmBtn} onPress={() => confirm(a)} disabled={busy === a.asset_id} testID={`my-asset-confirm-${a.tag}`}>
            {busy === a.asset_id ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.confirmTxt}>Confirm received</Text>}
          </TouchableOpacity>
        </View>
      ))}
      {data.assets.filter((a) => a.status === 'assigned').slice(0, 5).map((a) => (
        <TouchableOpacity key={a.asset_id} style={styles.row} onPress={() => router.push(`/it-assets/${a.asset_id}` as any)} testID={`my-asset-${a.tag}`}>
          <Ionicons name={TYPE_ICONS[a.type] || 'cube-outline'} size={16} color={Colors.textSecondary} />
          <Text style={styles.rowTxt} numberOfLines={1}>{a.type_label} · {[a.brand, a.model].filter(Boolean).join(' ') || a.tag}</Text>
          <Text style={styles.rowTag}>{a.tag}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12, marginHorizontal: 16, marginBottom: 12, gap: 6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 14, fontWeight: '800', color: Colors.textPrimary },
  count: { fontSize: 13, fontWeight: '800', color: ASSET_TEAL },
  pending: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#FFFBEB', borderRadius: 10, padding: 10, borderWidth: 1, borderColor: '#FDE68A' },
  allBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: ASSET_TEAL, borderRadius: 10, paddingVertical: 10 },
  pendingTitle: { fontSize: 12.5, fontWeight: '700', color: '#92400E' },
  pendingSub: { fontSize: 11, color: '#B45309', marginTop: 1 },
  confirmBtn: { backgroundColor: '#16A34A', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  confirmTxt: { color: '#fff', fontSize: 11.5, fontWeight: '800' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  rowTxt: { flex: 1, fontSize: 12.5, color: Colors.textPrimary },
  rowTag: { fontSize: 11, color: Colors.textSecondary, fontWeight: '700' },
});
