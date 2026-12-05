/** pt.613 — Helpdesk entry to the training calendar — shown only to the training planner, HR and admins. */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

export function TrainingCalendarEntry() {
  const router = useRouter();
  const [ok, setOk] = useState(false);
  useEffect(() => { api.get('/tickets/training/access').then((r) => setOk(!!r.data?.calendar)).catch(() => setOk(false)); }, []);
  if (!ok) return null;
  return (
    <TouchableOpacity style={s.entry} onPress={() => router.push('/tickets/training-calendar' as any)} testID="training-calendar-entry">
      <Ionicons name="school-outline" size={22} color="#B45309" />
      <View style={{ flex: 1 }}>
        <Text style={s.title}>Training calendar</Text>
        <Text style={s.sub}>Every planned training by date — spot two on the same day before confirming</Text>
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
