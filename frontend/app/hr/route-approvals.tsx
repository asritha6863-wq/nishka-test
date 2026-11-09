import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { RouteApprovals } from '../../components/forms/RouteApprovals';

// pt.479 — "Forms awaiting your approval": reachable by every role (managers / directors / HR have no Assessments tab)
export default function RouteApprovalsScreen() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!user?.employee_id) return;
    try { const r = await api.get(`/responses/route-queue/${user.employee_id}`); setItems(r.data || []); }
    catch { setItems([]); }
    finally { setLoading(false); }
  }, [user?.employee_id]);

  useEffect(() => { load(); }, [load]);

  return (
    <SafeAreaView style={st.safe} edges={['top']}>
      <View style={st.header}>
        <BackButton />
        <Text style={st.title}>Awaiting my approval</Text>
        <View style={{ width: 40 }} />
      </View>
      <ScrollView contentContainerStyle={st.body} refreshControl={<RefreshControl refreshing={false} onRefresh={load} />} testID="route-approvals-screen">
        {loading ? <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} /> : items.length ? (
          <RouteApprovals items={items} actorId={user?.employee_id || ''} onChanged={load}
            onReview={(it) => router.push({ pathname: '/review-form', params: { responseId: it.response_id, formId: it.form?.form_id } })} />
        ) : (
          <View style={st.empty} testID="route-approvals-empty">
            <Ionicons name="checkmark-done-circle-outline" size={44} color={Colors.textSecondary} />
            <Text style={st.emptyTitle}>Nothing waiting on you</Text>
            <Text style={st.emptyTxt}>Forms routed to you for approval will appear here.</Text>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  safe: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border },
  title: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary },
  body: { padding: 16, paddingBottom: 40 },
  empty: { alignItems: 'center', marginTop: 60, paddingHorizontal: 24 },
  emptyTitle: { marginTop: 12, fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  emptyTxt: { marginTop: 4, fontSize: 13, color: Colors.textSecondary, textAlign: 'center' },
});
