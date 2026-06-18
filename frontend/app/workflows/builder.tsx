import React, { useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, Platform, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { statusColor } from '../../constants/workflowHelpers';
import { BackButton } from '../../components/BackButton';

const OWNER_IDS = ['007'];

export default function WorkflowBuilderList() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const canBuild = !!user && (user.role === 'superadmin' || user.role === 'hr' || OWNER_IDS.includes(user.employee_id));

  const load = useCallback(() => {
    if (!user || !canBuild) { setLoading(false); return; }
    setLoading(true);
    workflowAPI.listDefinitions(user.employee_id, true)
      .then((r) => setItems(r.data?.definitions || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [user, canBuild]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const toggleStatus = async (w: any, next: string) => {
    if (!user) return;
    setBusy(w.id);
    try {
      await workflowAPI.setStatus(w.id, user.employee_id, next);
      load();
    } catch {
      if (Platform.OS === 'web') window.alert('Could not update status');
    } finally {
      setBusy(null);
    }
  };

  const duplicate = async (w: any) => {
    if (!user) return;
    setBusy(w.id);
    try {
      const r = await workflowAPI.getDefinition(w.id, user.employee_id);
      const d = r.data || {};
      const body = {
        employee_id: user.employee_id,
        name: `${d.name || w.name} (Copy)`,
        description: d.description || '',
        request_type: d.request_type || 'General Request',
        icon: d.icon || 'git-branch',
        status: 'draft',
        form_fields: d.form_fields || [],
        steps: d.steps || [],
        automation_rules: d.automation_rules || [],
        canvas: d.canvas || {},
        submit_roles: d.submit_roles || [],
      };
      const res = await workflowAPI.createDefinition(body);
      const newId = res.data?.id;
      load();
      if (newId) router.push(`/workflows/edit?id=${newId}` as any);
    } catch (e: any) {
      if (Platform.OS === 'web') window.alert(e?.response?.data?.detail || 'Could not duplicate workflow');
    } finally {
      setBusy(null);
    }
  };

  if (!canBuild) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.denied}>
          <Ionicons name="lock-closed" size={28} color={Colors.error} />
          <Text style={styles.deniedText}>Only SuperAdmin or HR can build workflows.</Text>
          <TouchableOpacity style={styles.primaryBtn} onPress={() => router.back()}>
            <Text style={styles.primaryBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.back()} />
          <View>
            <Text style={styles.headerTitle}>Workflow Builder</Text>
            <Text style={styles.headerSub}>{items.length} workflow{items.length === 1 ? '' : 's'}</Text>
          </View>
        </View>
        <TouchableOpacity
          style={styles.newBtn}
          onPress={() => router.push('/workflows/edit' as any)}
          testID="wf-new-btn"
          data-testid="wf-new-btn"
        >
          <Ionicons name="add" size={20} color={Colors.white} />
          <Text style={styles.newBtnText}>New Workflow</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 40 }}>
        {loading ? (
          <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />
        ) : items.length === 0 ? (
          <View style={styles.empty}>
            <Ionicons name="git-branch-outline" size={42} color={Colors.dustyLavender} />
            <Text style={styles.emptyText}>No workflows yet. Create your first one.</Text>
          </View>
        ) : (
          items.map((w) => (
            <View key={w.id} style={styles.card} testID={`wf-def-${w.id}`} data-testid={`wf-def-${w.id}`}>
              <View style={{ flex: 1 }}>
                <View style={styles.rowTop}>
                  <Text style={styles.cardTitle}>{w.name}</Text>
                  <View style={[styles.badge, { backgroundColor: statusColor(w.status) + '22' }]}>
                    <Text style={[styles.badgeText, { color: statusColor(w.status) }]}>{(w.status || '').toUpperCase()}</Text>
                  </View>
                </View>
                <Text style={styles.cardSub}>{w.request_type} · {(w.steps || []).length} step(s) · {w.request_count || 0} request(s)</Text>
                {!!w.description && <Text style={styles.cardDesc}>{w.description}</Text>}
              </View>
              <View style={styles.actions}>
                {busy === w.id && (
                  <View style={styles.busyWrap} testID={`wf-row-busy-${w.id}`} data-testid={`wf-row-busy-${w.id}`}>
                    <ActivityIndicator size="small" color={Colors.primary} />
                    <Text style={styles.busyText}>Working…</Text>
                  </View>
                )}
                <TouchableOpacity
                  style={styles.actionBtn}
                  disabled={busy === w.id}
                  onPress={() => router.push(`/workflows/edit?id=${w.id}` as any)}
                  testID={`wf-edit-${w.id}`}
                  data-testid={`wf-edit-${w.id}`}
                >
                  <Ionicons name="create-outline" size={18} color={Colors.primary} />
                  <Text style={styles.actionText}>Edit</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.actionBtn, { backgroundColor: '#EDE7F6' }]}
                  disabled={busy === w.id}
                  onPress={() => duplicate(w)}
                  testID={`wf-duplicate-${w.id}`}
                  data-testid={`wf-duplicate-${w.id}`}
                >
                  <Ionicons name="copy-outline" size={16} color={Colors.dustyLavender} />
                  <Text style={[styles.actionText, { color: Colors.dustyLavender }]}>Duplicate</Text>
                </TouchableOpacity>
                {w.status !== 'active' ? (
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: '#E8F5E9' }]}
                    disabled={busy === w.id}
                    onPress={() => toggleStatus(w, 'active')}
                    testID={`wf-activate-${w.id}`}
                    data-testid={`wf-activate-${w.id}`}
                  >
                    <Ionicons name="play" size={16} color={Colors.success} />
                    <Text style={[styles.actionText, { color: Colors.success }]}>Activate</Text>
                  </TouchableOpacity>
                ) : (
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: '#FFF3E0' }]}
                    disabled={busy === w.id}
                    onPress={() => toggleStatus(w, 'archived')}
                    testID={`wf-archive-${w.id}`}
                    data-testid={`wf-archive-${w.id}`}
                  >
                    <Ionicons name="archive-outline" size={16} color={Colors.warning} />
                    <Text style={[styles.actionText, { color: Colors.warning }]}>Archive</Text>
                  </TouchableOpacity>
                )}
              </View>
            </View>
          ))
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.white,
    borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 8,
  },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12, flexShrink: 1 },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  headerSub: { fontSize: 13, color: Colors.textSecondary },
  newBtn: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: Colors.primary, paddingVertical: 10, paddingHorizontal: 14, borderRadius: 10 },
  newBtnText: { color: Colors.white, fontWeight: '700', fontSize: 14 },
  content: { flex: 1, padding: 20 },
  card: {
    flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.white, borderRadius: 14, padding: 16, marginBottom: 14, gap: 12,
    ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }, default: { elevation: 2 } }),
  },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 10, flexWrap: 'wrap' },
  cardTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  cardSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 4 },
  cardDesc: { fontSize: 13, color: Colors.textSecondary, marginTop: 6 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  badgeText: { fontSize: 10, fontWeight: '800' },
  actions: { justifyContent: 'center', gap: 8 },
  busyWrap: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 8, paddingHorizontal: 12 },
  busyText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  actionBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: Colors.primaryLighter + '55', paddingVertical: 8, paddingHorizontal: 12, borderRadius: 8 },
  actionText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  empty: { alignItems: 'center', marginTop: 60, gap: 12 },
  emptyText: { color: Colors.textSecondary, fontSize: 14 },
  denied: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14, padding: 30 },
  deniedText: { fontSize: 15, color: Colors.textSecondary, textAlign: 'center' },
  primaryBtn: { backgroundColor: Colors.primary, paddingVertical: 12, paddingHorizontal: 24, borderRadius: 10 },
  primaryBtnText: { color: Colors.white, fontWeight: '700' },
});
