import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

// pt.479 — home banner for anyone with routed forms waiting on them
export const RouteQueueHomeCard: React.FC<{ employeeId?: string }> = ({ employeeId }) => {
  const router = useRouter();
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!employeeId) return;
    api.get(`/responses/route-queue/${employeeId}`).then((r) => setCount((r.data || []).length)).catch(() => setCount(0));
  }, [employeeId]);
  if (!count) return null;
  return (
    <TouchableOpacity style={st.card} onPress={() => router.push('/hr/route-approvals')} testID="route-queue-home-card" activeOpacity={0.85}>
      <View style={st.icon}><Ionicons name="git-branch-outline" size={20} color="#fff" /></View>
      <View style={{ flex: 1 }}>
        <Text style={st.title}>{count} form{count === 1 ? '' : 's'} awaiting your approval</Text>
        <Text style={st.sub}>Tap to approve & forward, return, or score</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color="#fff" />
    </TouchableOpacity>
  );
};

const st = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#0F766E', borderRadius: 14, padding: 14, marginHorizontal: 16, marginBottom: 14 },
  icon: { width: 36, height: 36, borderRadius: 18, backgroundColor: 'rgba(255,255,255,0.2)', alignItems: 'center', justifyContent: 'center' },
  title: { color: '#fff', fontWeight: '700', fontSize: 14 },
  sub: { color: 'rgba(255,255,255,0.85)', fontSize: 12, marginTop: 2 },
});
