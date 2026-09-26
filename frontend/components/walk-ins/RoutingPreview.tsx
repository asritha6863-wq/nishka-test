import React, { useEffect, useState } from 'react';
import { View, Text, TouchableOpacity, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';
import { WColors } from './constants';

// pt.293 — "Who will receive this": live routing per store, from the same code that sends.
export const RoutingPreview: React.FC<{ defaultBranch?: string; refreshKey?: any }> = ({ defaultBranch, refreshKey }) => {
  const [branches, setBranches] = useState<string[]>([]);
  const [branch, setBranch] = useState<string | null>(defaultBranch || null);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.get('/branches').then((r) => {
      const list = (r.data || []).filter((b: any) => b.is_active !== false && String(b.branch_id).toUpperCase() !== 'HO').map((b: any) => b.branch_id);
      setBranches(list);
      if ((!branch || !list.includes(branch)) && list.length) setBranch(list[0]);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (!branch) return;
    setLoading(true);
    api.get(`/walk-ins/notification-routing?branch=${encodeURIComponent(branch)}`).then((r) => setData(r.data)).catch(() => setData(null)).finally(() => setLoading(false));
  }, [branch, refreshKey]);

  return (
    <View style={{ backgroundColor: '#F8FAFC', borderRadius: 10, padding: 12, marginBottom: 10, borderWidth: 1, borderStyle: 'dashed', borderColor: '#CBD5E1' }} testID="routing-preview" data-testid="routing-preview">
      <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}>
        <Ionicons name="people-outline" size={15} color="#0F766E" />
        <Text style={{ fontSize: 13, fontWeight: '700', color: WColors.text, marginLeft: 6 }}>Who will receive this</Text>
      </View>
      <Text style={{ fontSize: 10.5, color: WColors.textLight, marginBottom: 8, lineHeight: 15 }}>
        Store roles resolve to the store's Director + Manager from Branch Management; coo / md / chairman / hr / superadmin resolve to Chairman 001 · MD 002 · 007.
      </Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
        {branches.map((b) => (
          <TouchableOpacity key={b} onPress={() => setBranch(b)} testID={`routing-branch-${b}`} data-testid={`routing-branch-${b}`}
            style={{ paddingHorizontal: 10, paddingVertical: 5, borderRadius: 12, backgroundColor: branch === b ? WColors.primary : '#fff', borderWidth: 1, borderColor: branch === b ? WColors.primary : '#E5E7EB' }}>
            <Text style={{ fontSize: 10, fontWeight: '700', color: branch === b ? '#fff' : WColors.textLight }}>{b}</Text>
          </TouchableOpacity>
        ))}
      </View>
      {loading ? <ActivityIndicator size="small" color={WColors.primary} /> : (data?.channels || []).map((ch: any) => (
        <View key={ch.key} style={{ flexDirection: 'row', paddingVertical: 5, borderTopWidth: 0.5, borderTopColor: '#E5E7EB' }} testID={`routing-${ch.key}`} data-testid={`routing-${ch.key}`}>
          <View style={{ width: 130 }}>
            <Text style={{ fontSize: 11, fontWeight: '700', color: WColors.text }}>{ch.label}</Text>
            <Text style={{ fontSize: 9, color: WColors.textLight }}>{(ch.roles || []).join(', ')}</Text>
          </View>
          <Text style={{ flex: 1, fontSize: 11, color: ch.recipients?.length ? '#0F766E' : '#DC2626', fontWeight: '600' }}>
            {ch.recipients?.length
              ? ch.recipients.map((r: any) => `${(r.name || r.employee_id).split(' ')[0]} (${r.employee_id})${r.whatsapp ? '' : ' · no #'}`).join(', ')
              : '⚠ nobody'}
          </Text>
        </View>
      ))}
    </View>
  );
};
