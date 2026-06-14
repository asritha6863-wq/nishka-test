import React, { useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, TextInput, Platform, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { workflowAPI } from '../../services/api';
import { fmtGst, statusColor } from '../../constants/workflowHelpers';
import { BackButton } from '../../components/BackButton';

const OWNER_IDS = ['007'];
const stepIcon: Record<string, string> = { approved: 'checkmark-circle', rejected: 'close-circle', pending: 'time', waiting: 'ellipse-outline', skipped: 'remove-circle' };

export default function RequestDetail() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const user = useAuthStore((s) => s.user);
  const [req, setReq] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    if (!user || !id) return;
    setLoading(true);
    workflowAPI.getRequest(id, user.employee_id)
      .then((r) => setReq(r.data))
      .catch(() => setReq(null))
      .finally(() => setLoading(false));
  }, [user, id]);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const canBuild = !!user && (user.role === 'superadmin' || user.role === 'hr' || OWNER_IDS.includes(user.employee_id));
  const curStep = req && req.status === 'pending' ? (req.steps_state || [])[req.current_step] : null;
  const isApprover = !!(curStep && user && ((curStep.resolved_approver_ids || []).includes(user.employee_id) || canBuild));
  const isSubmitter = !!(req && user && req.submitted_by === user.employee_id);

  const act = async (action: 'approve' | 'reject') => {
    if (!user || !req) return;
    if (action === 'reject' && !comment.trim()) {
      if (Platform.OS === 'web') window.alert('Please add a reason for rejecting.');
      return;
    }
    setBusy(true);
    try {
      await workflowAPI.actOnRequest(req.id, user.employee_id, action, comment);
      setComment('');
      load();
    } catch (e: any) {
      if (Platform.OS === 'web') window.alert(e?.response?.data?.detail || 'Action failed');
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    if (!user || !req) return;
    if (Platform.OS === 'web' && !window.confirm('Cancel this request?')) return;
    setBusy(true);
    try {
      await workflowAPI.cancelRequest(req.id, user.employee_id);
      load();
    } catch (e: any) {
      if (Platform.OS === 'web') window.alert(e?.response?.data?.detail || 'Could not cancel');
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.back()} />
          <Text style={styles.headerTitle}>Request Detail</Text>
        </View>
      </View>

      {loading ? (
        <ActivityIndicator color={Colors.primary} style={{ marginTop: 40 }} />
      ) : !req ? (
        <View style={styles.empty}><Text style={styles.emptyText}>Request not found or you don't have access.</Text></View>
      ) : (
        <ScrollView style={styles.content} contentContainerStyle={{ paddingBottom: 60 }}>
          {/* Summary */}
          <View style={styles.card}>
            <View style={styles.rowTop}>
              <Text style={styles.title}>{req.title}</Text>
              <View style={[styles.badge, { backgroundColor: statusColor(req.status) + '22' }]} testID="wf-detail-status">
                <Text style={[styles.badgeText, { color: statusColor(req.status) }]}>{(req.status || '').toUpperCase()}</Text>
              </View>
            </View>
            <Text style={styles.meta}>{req.workflow_name} · {req.request_type}</Text>
            <Text style={styles.meta}>By {req.submitted_by_name} ({req.branch || '—'}) · {fmtGst(req.created_at)}</Text>
          </View>

          {/* Form data */}
          {!!(req.form_data && Object.keys(req.form_data).length) && (
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>Details</Text>
              {Object.entries(req.form_data).map(([k, v]) => (
                <View key={k} style={styles.kv}>
                  <Text style={styles.kvKey}>{k}</Text>
                  <Text style={styles.kvVal}>{typeof v === 'boolean' ? (v ? 'Yes' : 'No') : String(v || '—')}</Text>
                </View>
              ))}
            </View>
          )}

          {/* Approval chain timeline */}
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>Approval Chain</Text>
            {(req.steps_state || []).map((s: any, i: number) => (
              <View key={s.step_id || i} style={styles.stepRow} testID={`wf-step-${i}`}>
                <Ionicons name={(stepIcon[s.status] || 'ellipse-outline') as any} size={20} color={statusColor(s.status)} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.stepName}>{s.name}</Text>
                  <Text style={styles.stepSub}>
                    Approver: {s.approver_type === 'role' ? `${s.approver_role} (${(s.resolved_approver_names || []).slice(0, 2).join(', ') || 'unassigned'})` : (s.resolved_approver_names || []).join(', ')}
                  </Text>
                  {!!s.acted_by_name && <Text style={styles.stepActed}>{s.status === 'approved' ? 'Approved' : 'Rejected'} by {s.acted_by_name} · {fmtGst(s.acted_at)}{s.comment ? ` — “${s.comment}”` : ''}</Text>}
                </View>
                <View style={[styles.badgeSm, { backgroundColor: statusColor(s.status) + '22' }]}>
                  <Text style={[styles.badgeTextSm, { color: statusColor(s.status) }]}>{(s.status || '').toUpperCase()}</Text>
                </View>
              </View>
            ))}
          </View>

          {/* Approver actions */}
          {isApprover && (
            <View style={styles.card}>
              <Text style={styles.sectionTitle}>Your Decision · {curStep?.name}</Text>
              <TextInput
                style={[styles.input, { height: 80, textAlignVertical: 'top' }]}
                value={comment}
                onChangeText={setComment}
                placeholder="Add a comment (required to reject)"
                placeholderTextColor={Colors.textDisabled}
                multiline
                testID="wf-action-comment"
                // @ts-ignore
                data-testid="wf-action-comment"
              />
              <View style={styles.actionRow}>
                <TouchableOpacity style={[styles.actBtn, { backgroundColor: Colors.success }]} disabled={busy} onPress={() => act('approve')} testID="wf-approve-btn" data-testid="wf-approve-btn">
                  {busy ? <ActivityIndicator color={Colors.white} /> : <><Ionicons name="checkmark" size={18} color={Colors.white} /><Text style={styles.actText}>Approve</Text></>}
                </TouchableOpacity>
                <TouchableOpacity style={[styles.actBtn, { backgroundColor: Colors.error }]} disabled={busy} onPress={() => act('reject')} testID="wf-reject-btn" data-testid="wf-reject-btn">
                  <Ionicons name="close" size={18} color={Colors.white} /><Text style={styles.actText}>Reject</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}

          {/* Cancel (submitter) */}
          {isSubmitter && req.status === 'pending' && (
            <TouchableOpacity style={styles.cancelBtn} disabled={busy} onPress={cancel} testID="wf-cancel-btn" data-testid="wf-cancel-btn">
              <Ionicons name="ban" size={18} color={Colors.error} />
              <Text style={styles.cancelText}>Cancel Request</Text>
            </TouchableOpacity>
          )}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 20, paddingVertical: 16, backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 20, fontWeight: '700', color: Colors.primary },
  content: { flex: 1, padding: 16 },
  card: { backgroundColor: Colors.white, borderRadius: 14, padding: 16, marginBottom: 14, ...Platform.select({ web: { boxShadow: '0 2px 8px rgba(0,0,0,0.06)' }, default: { elevation: 2 } }) },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 10, justifyContent: 'space-between' },
  title: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary, flexShrink: 1 },
  meta: { fontSize: 13, color: Colors.textSecondary, marginTop: 4 },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 12 },
  kv: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: Colors.background, gap: 12 },
  kvKey: { fontSize: 13, color: Colors.textSecondary, textTransform: 'capitalize' },
  kvVal: { fontSize: 13, color: Colors.textPrimary, fontWeight: '600', flexShrink: 1, textAlign: 'right' },
  stepRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.background },
  stepName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  stepSub: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  stepActed: { fontSize: 12, color: Colors.dustyLavender, marginTop: 3, fontStyle: 'italic' },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  badgeText: { fontSize: 10, fontWeight: '800' },
  badgeSm: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6 },
  badgeTextSm: { fontSize: 9, fontWeight: '800' },
  input: { backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14, color: Colors.textPrimary, marginBottom: 12 },
  actionRow: { flexDirection: 'row', gap: 12 },
  actBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingVertical: 13, borderRadius: 10 },
  actText: { color: Colors.white, fontWeight: '700', fontSize: 15 },
  cancelBtn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1, borderColor: Colors.error, paddingVertical: 13, borderRadius: 10 },
  cancelText: { color: Colors.error, fontWeight: '700', fontSize: 15 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 30 },
  emptyText: { color: Colors.textSecondary, fontSize: 14, textAlign: 'center' },
});
