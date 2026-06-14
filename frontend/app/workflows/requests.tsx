import React, { useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Platform, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { fmtGst, statusColor } from '../../constants/workflowHelpers';
import { BackButton } from '../../components/BackButton';

export default function MyRequests() {
  const router = useRouter();
  const params = useLocalSearchParams<{ tab?: string }>();
  const user = useAuthStore((s) => s.user);
  const [tab, setTab] = useState<'mine' | 'approvals'>(params.tab === 'approvals' ? 'approvals' : 'mine');
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    if (!user) return;
    setLoading(true);
    workflowAPI.listRequests(user.employee_id, tab)
      .then((r) => setItems(r.data?.requests || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [user, tab]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const TabBtn = ({ id, label, icon }: { id: 'mine' | 'approvals'; label: string; icon: string }) => (
    <TouchableOpacity
      style={[styles.tab, tab === id && styles.tabActive]}
      onPress={() => setTab(id)}
      testID={`wf-tab-${id}`}
      data-testid={`wf-tab-${id}`}
    >
      <Ionicons name={icon as any} size={16} color={tab === id ? Colors.white : Colors.textSecondary} />
      <Text style={[styles.tabText, tab === id && styles.tabTextActive]}>{label}</Text>
    </TouchableOpacity>
  );

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.back()} />
          <Text style={styles.headerTitle}>Requests</Text>
        </View>
      </View>

      <View style={styles.tabs}>
        <TabBtn id="mine" label="My Requests" icon="documents-outline" />
        <TabBtn id="approvals" label="Awaiting Me" icon="checkmark-done-outline" />
      </View>

      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 40 }}>
        {loading ? (
          <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />
        ) : items.length === 0 ? (
          <View style={styles.empty}>
            <Ionicons name="checkmark-circle-outline" size={42} color={Colors.dustyLavender} />
            <Text style={styles.emptyText}>{tab === 'mine' ? 'You have not submitted any requests yet.' : 'Nothing waiting on your approval.'}</Text>
          </View>
        ) : (
          items.map((r) => {
            const curStep = (r.steps_state || [])[r.current_step];
            return (
              <TouchableOpacity
                key={r.id}
                style={styles.card}
                onPress={() => router.push(`/workflows/request-detail?id=${r.id}` as any)}
                testID={`wf-req-${r.id}`}
                data-testid={`wf-req-${r.id}`}
              >
                <View style={{ flex: 1 }}>
                  <View style={styles.rowTop}>
                    <Text style={styles.cardTitle} numberOfLines={1}>{r.title}</Text>
                    <View style={[styles.badge, { backgroundColor: statusColor(r.status) + '22' }]}>
                      <Text style={[styles.badgeText, { color: statusColor(r.status) }]}>{(r.status || '').toUpperCase()}</Text>
                    </View>
                  </View>
                  <Text style={styles.cardSub}>{r.workflow_name} · {tab === 'approvals' ? `from ${r.submitted_by_name}` : (r.branch || '—')}</Text>
                  <Text style={styles.cardMeta}>
                    {r.status === 'pending' && curStep ? `Awaiting: ${curStep.name}` : `Updated ${fmtGst(r.updated_at)}`}
                  </Text>
                </View>
                <Ionicons name="chevron-forward" size={20} color={Colors.dustyLavender} />
              </TouchableOpacity>
            );
          })
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  tabs: { flexDirection: 'row', gap: 10, padding: 16, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  tab: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingVertical: 9, paddingHorizontal: 14, borderRadius: 20, backgroundColor: Colors.background },
  tabActive: { backgroundColor: Colors.primary },
  tabText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  tabTextActive: { color: Colors.white },
  content: { flex: 1, padding: 16 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: Colors.white, borderRadius: 12, padding: 16, marginBottom: 12, ...Platform.select({ web: { boxShadow: '0 2px 6px rgba(0,0,0,0.05)' }, default: { elevation: 1 } }) },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  cardTitle: { fontSize: 15, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  cardSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 3 },
  cardMeta: { fontSize: 12, color: Colors.dustyLavender, marginTop: 4 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  badgeText: { fontSize: 10, fontWeight: '800' },
  empty: { alignItems: 'center', marginTop: 60, gap: 12 },
  emptyText: { color: Colors.textSecondary, fontSize: 14, textAlign: 'center', paddingHorizontal: 30 },
});
