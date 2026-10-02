/** pt.308 — one asset in a list */
import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { Asset, STATUS_COLORS, TYPE_ICONS, fmtAED, ASSET_TEAL } from './shared';

export function AssetRow({ a }: { a: Asset }) {
  const router = useRouter();
  const who = a.assigned_to?.name || (a.pending_handover?.to?.name ? `→ ${a.pending_handover.to.name}` : '');
  return (
    <TouchableOpacity style={styles.row} onPress={() => router.push(`/it-assets/${a.asset_id}` as any)} testID={`asset-row-${a.tag}`}>
      <View style={styles.icon}><Ionicons name={TYPE_ICONS[a.type] || 'cube-outline'} size={20} color={ASSET_TEAL} /></View>
      <View style={{ flex: 1 }}>
        <View style={styles.top}>
          <Text style={styles.tag}>{a.tag}</Text>
          <Text style={[styles.status, { color: STATUS_COLORS[a.status] || Colors.textSecondary, backgroundColor: (STATUS_COLORS[a.status] || '#999') + '18' }]}>{a.status_label}</Text>
        </View>
        <Text style={styles.name} numberOfLines={1}>{[a.type_label, a.brand, a.model].filter(Boolean).join(' · ')}</Text>
        <Text style={styles.meta} numberOfLines={1}>
          {who ? `${who} · ` : ''}{a.branch || '—'}{a.serial ? ` · SN ${a.serial}` : ''}{a.purchase?.cost ? ` · ${fmtAED(a.purchase.cost)}` : ''}
          {a.warranty_status === 'expiring' ? ' · ⚠ warranty ending' : a.warranty_status === 'expired' ? ' · warranty expired' : ''}
        </Text>
      </View>
      <Ionicons name="chevron-forward" size={16} color={Colors.textDisabled} />
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, paddingHorizontal: 12, backgroundColor: Colors.cardBackground, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: Colors.border },
  icon: { width: 36, height: 36, borderRadius: 10, backgroundColor: ASSET_TEAL + '12', alignItems: 'center', justifyContent: 'center' },
  top: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  tag: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary, flex: 1 },
  status: { fontSize: 10.5, fontWeight: '700', paddingHorizontal: 7, paddingVertical: 2, borderRadius: 6, overflow: 'hidden' },
  name: { fontSize: 13, color: Colors.textPrimary, marginTop: 2 },
  meta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 2 },
});
