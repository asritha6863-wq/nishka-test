/** pt.646 — Procurement home: the way into Subscriptions, with how many bills wait for a tap (pt.647: shown to everyone — they can add one on the phone). */
import React, { useCallback, useState } from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';

export function SubscriptionsCard() {
  const router = useRouter();
  const [d, setD] = useState<{ can_manage_all: boolean; subscriptions: any[]; totals: { running: number; due: number } } | null>(null);
  useFocusEffect(useCallback(() => { api.get('/procurement/subscriptions', { timeout: 20000 }).then((r) => setD(r.data)).catch(() => setD(null)); }, []));
  if (!d) return null;
  const due = d.totals.due;
  return (
    <TouchableOpacity style={[s.card, !!due && { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' }]} onPress={() => router.push('/procurement/subscriptions' as any)} testID="procurement-subscriptions">
      <Ionicons name="repeat-outline" size={20} color={due ? '#B91C1C' : '#0F6E9E'} />
      <View style={{ flex: 1 }}>
        <Text style={s.title}>Subscriptions</Text>
        <Text style={s.note} testID="procurement-subscriptions-note">{!d.subscriptions.length ? 'Apps and services paid regularly — add yours' : `${d.totals.running} running · ${due ? `${due} bill${due === 1 ? '' : 's'} to raise — one tap` : 'no bill waiting'}`}</Text>
      </View>
      {!!due && <View style={s.badge}><Text style={s.badgeTxt}>{due}</Text></View>}
      <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
    </TouchableOpacity>
  );
}

const s = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.cardBackground, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 12 },
  title: { fontSize: 13.5, fontWeight: '800', color: Colors.textPrimary },
  note: { fontSize: 12, color: Colors.textSecondary, lineHeight: 17 },
  badge: { backgroundColor: '#DC2626', borderRadius: 999, minWidth: 20, height: 20, paddingHorizontal: 6, alignItems: 'center', justifyContent: 'center' },
  badgeTxt: { color: '#fff', fontSize: 11, fontWeight: '800' },
});
