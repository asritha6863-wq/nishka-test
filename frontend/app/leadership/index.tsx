// pt.628 — Leadership Reports (Home tile, Permission Center line 'Leadership Reports'): the three leadership screens in one place.
import React from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';

const REPORTS = [
  { key: 'gp-alerts', icon: 'alert-circle-outline', color: '#DC2626', title: 'GP Alerts Centre', sub: 'Gold gross-profit anomalies and month-on-month trends', route: '/leadership/gp-alerts' },
  { key: 'gold-analysis', icon: 'analytics-outline', color: '#B45309', title: 'Gold Sales Analysis', sub: 'GP % by branch, purity and year', route: '/leadership/gold-analysis' },
  { key: 'discount-leaderboard', icon: 'trophy-outline', color: '#7C2D12', title: 'Discount Leaderboard', sub: 'Who gives the most discount, by salesperson', route: '/leadership/discount-leaderboard' },
];

export default function LeadershipReportsScreen() {
  const router = useRouter();
  return (
    <SafeAreaView style={s.safe} edges={['top']}>
      <View style={s.header}>
        <BackButton />
        <Text style={s.title}>Leadership Reports</Text>
      </View>
      <ScrollView contentContainerStyle={s.body} testID="leadership-reports">
        {REPORTS.map((r) => (
          <TouchableOpacity key={r.key} style={s.item} onPress={() => router.push(r.route as any)} testID={`leadership-report-${r.key}`}>
            <View style={[s.icon, { backgroundColor: r.color + '14' }]}><Ionicons name={r.icon as any} size={22} color={r.color} /></View>
            <View style={{ flex: 1 }}>
              <Text style={s.itemTitle}>{r.title}</Text>
              <Text style={s.itemSub}>{r.sub}</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
          </TouchableOpacity>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  body: { padding: 16, paddingBottom: 40 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, backgroundColor: '#fff', borderWidth: 1, borderColor: Colors.border, borderRadius: 14, padding: 14, marginBottom: 10 },
  icon: { width: 42, height: 42, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  itemTitle: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary },
  itemSub: { fontSize: 12.5, color: Colors.textSecondary, marginTop: 2 },
});
