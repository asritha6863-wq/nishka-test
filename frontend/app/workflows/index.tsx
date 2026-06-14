import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { BackButton } from '../../components/BackButton';

const OWNER_IDS = ['007'];

export default function WorkflowsHub() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [pending, setPending] = useState(0);
  const canBuild = !!user && (user.role === 'superadmin' || user.role === 'hr' || OWNER_IDS.includes(user.employee_id));

  const loadPending = useCallback(() => {
    if (!user) return;
    workflowAPI.pendingCount(user.employee_id)
      .then((r) => setPending(r.data?.count || 0))
      .catch(() => {});
  }, [user]);

  useFocusEffect(useCallback(() => { loadPending(); }, [loadPending]));
  useEffect(() => { loadPending(); }, [loadPending]);

  const cards = [
    { key: 'new', title: 'New Request', desc: 'Start a request and route it for approval', icon: 'add-circle', color: Colors.primary, route: '/workflows/submit', show: true },
    { key: 'approvals', title: 'My Approvals', desc: 'Requests waiting on your decision', icon: 'checkmark-done-circle', color: '#2196F3', route: '/workflows/requests?tab=approvals', badge: pending, show: true },
    { key: 'mine', title: 'My Requests', desc: 'Track requests you have submitted', icon: 'documents', color: '#9C27B0', route: '/workflows/requests?tab=mine', show: true },
    { key: 'build', title: 'Build Workflows', desc: 'Design request forms, approval chains & automations', icon: 'git-branch', color: '#FF9800', route: '/workflows/builder', show: canBuild },
  ].filter((c) => c.show);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.back()} />
          <View>
            <Text style={styles.headerTitle}>Workflows</Text>
            <Text style={styles.headerSub}>Requests & Approvals</Text>
          </View>
        </View>
        <Ionicons name="git-branch" size={26} color={Colors.primary} />
      </View>

      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 40 }}>
        <View style={styles.grid}>
          {cards.map((c) => (
            <TouchableOpacity
              key={c.key}
              style={styles.card}
              onPress={() => router.push(c.route as any)}
              testID={`wf-hub-${c.key}`}
              data-testid={`wf-hub-${c.key}`}
            >
              <View style={[styles.iconWrap, { backgroundColor: c.color + '20' }]}>
                <Ionicons name={c.icon as any} size={28} color={c.color} />
                {!!c.badge && c.badge > 0 && (
                  <View style={styles.badge} data-testid={`wf-hub-${c.key}-badge`}>
                    <Text style={styles.badgeText}>{c.badge}</Text>
                  </View>
                )}
              </View>
              <Text style={styles.cardTitle}>{c.title}</Text>
              <Text style={styles.cardDesc}>{c.desc}</Text>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.white,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 22, fontWeight: '700', color: Colors.primary },
  headerSub: { fontSize: 13, color: Colors.textSecondary },
  content: { flex: 1, padding: 20 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 16 },
  card: {
    flex: 1, minWidth: 260, backgroundColor: Colors.white, borderRadius: 16, padding: 20,
    ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.08)' }, default: { elevation: 2 } }),
  },
  iconWrap: { width: 56, height: 56, borderRadius: 14, alignItems: 'center', justifyContent: 'center', marginBottom: 14 },
  badge: {
    position: 'absolute', top: -6, right: -6, backgroundColor: Colors.error, borderRadius: 11,
    minWidth: 22, height: 22, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 5,
  },
  badgeText: { color: Colors.white, fontSize: 12, fontWeight: '700' },
  cardTitle: { fontSize: 17, fontWeight: '700', color: Colors.textPrimary, marginBottom: 4 },
  cardDesc: { fontSize: 13, color: Colors.textSecondary, lineHeight: 18 },
});
