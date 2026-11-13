/** pt.516 — Helpdesk entry to "Who made the most mistakes" — shown only when /helpdesk/mistakes-report/access allows it. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

export function MistakesEntry() {
  const router = useRouter();
  const [ok, setOk] = useState(false);
  useEffect(() => { api.get('/helpdesk/mistakes-report/access').then((r) => setOk(!!r.data?.allowed)).catch(() => setOk(false)); }, []);
  if (!ok) return null;
  return (
    <TouchableOpacity style={s.entry} onPress={() => router.push('/tickets/mistakes' as any)} testID="mistakes-report-entry">
      <Ionicons name="alert-circle-outline" size={22} color="#B45309" />
      <View style={{ flex: 1 }}>
        <Text style={s.title}>Mistakes report</Text>
        <Text style={s.sub}>Who made the most mistakes — JewelStep entries, payment modes, invoice corrections</Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  entry: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderRadius: 14, padding: 14, borderWidth: 1, borderColor: '#FDE68A', marginBottom: 12 },
  title: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary },
  sub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
});
