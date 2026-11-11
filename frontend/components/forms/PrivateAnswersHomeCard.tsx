import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { api } from '../../services/api';

// pt.509 — owner-only (007) banner: sealed form answers waiting to be read, then deleted
export const PrivateAnswersHomeCard: React.FC = () => {
  const router = useRouter();
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { api.get('/forms/private-answers').then((r) => setRows(r.data || [])).catch(() => setRows([])); }, []);
  if (!rows.length) return null;
  const n = rows.reduce((a, r) => a + (r.count || 0), 0);
  return (
    <TouchableOpacity style={st.card} onPress={() => router.push('/hr/private-answers')} testID="private-answers-home-card" activeOpacity={0.85}>
      <View style={st.icon}><Ionicons name="lock-closed-outline" size={18} color="#fff" /></View>
      <View style={{ flex: 1 }}>
        <Text style={st.title}>{n} private answer{n === 1 ? '' : 's'} for you only</Text>
        <Text style={st.sub} numberOfLines={1}>{rows[0].title}{rows.length > 1 ? ` +${rows.length - 1} more` : ''} · read, then delete</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color="#fff" />
    </TouchableOpacity>
  );
};

const st = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#1F2937', borderRadius: 14, padding: 14, marginHorizontal: 16, marginBottom: 14 },
  icon: { width: 36, height: 36, borderRadius: 18, backgroundColor: 'rgba(255,255,255,0.15)', alignItems: 'center', justifyContent: 'center' },
  title: { color: '#fff', fontWeight: '700', fontSize: 14 },
  sub: { color: 'rgba(255,255,255,0.8)', fontSize: 12, marginTop: 2 },
});
