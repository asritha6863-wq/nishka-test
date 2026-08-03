/**
 * Unassigned Staff — active, sales-eligible people with NO director set.
 * These are real Reporting-Hierarchy gaps that hide a person from the target
 * grids. HR/HQ see every branch; a director sees only their own branch(es).
 * One-tap "Assign to <branch director>" closes the gap.
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { confirmDialog, showAlert } from '../../utils/dialog';

type Member = { employee_id: string; name: string; designation: string };
type BranchGroup = {
  branch: string;
  director_id: string | null;
  director_name: string | null;
  members: Member[];
  count: number;
};

export default function UnassignedStaffPage() {
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id;
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [groups, setGroups] = useState<BranchGroup[]>([]);
  const [total, setTotal] = useState(0);
  const [scope, setScope] = useState<string>('branch');
  const [canAssign, setCanAssign] = useState(false);
  const [assigning, setAssigning] = useState<string | null>(null);
  const [assigningAll, setAssigningAll] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!eid) return;
    try {
      const r = await api.get('/sales-dashboard/targets/unassigned-report', { params: { employee_id: eid } });
      setGroups(r.data?.branches || []);
      setTotal(r.data?.total || 0);
      setScope(r.data?.scope || 'branch');
      setCanAssign(!!r.data?.can_assign);
    } catch {
      setGroups([]);
      setTotal(0);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid]);

  useEffect(() => { load(); }, [load]);

  const firstName = (n?: string | null) => (n || '').split(/\s+/)[0] || 'director';

  const assign = useCallback(async (m: Member, g: BranchGroup) => {
    if (!g.director_id) return;
    const ok = await confirmDialog(
      'Assign to director?',
      `Assign ${m.name} to ${g.director_name} (${g.branch})? They'll then appear on that director's target grid.`
    );
    if (!ok) return;
    setAssigning(m.employee_id);
    try {
      const res = await api.post(
        '/sales-dashboard/targets/assign-director',
        { employee_ids: [m.employee_id], director_employee_id: g.director_id },
        { params: { assigned_by: eid } },
      );
      if (res.data?.modified > 0 || res.data?.success) {
        showAlert('Assigned', `${m.name} is now on ${g.director_name}'s team.`);
        await load();
      } else {
        showAlert('No change', 'Nothing was updated. Please refresh and try again.');
      }
    } catch (e: any) {
      showAlert('Could not assign', e?.response?.data?.detail || 'Please try again, or set it in Employee Management.');
    } finally {
      setAssigning(null);
    }
  }, [eid, load]);

  const assignAll = useCallback(async (g: BranchGroup) => {
    if (!g.director_id || g.members.length === 0) return;
    const ok = await confirmDialog(
      `Assign all ${g.count}?`,
      `Assign all ${g.count} unassigned ${g.branch} salespeople to ${g.director_name}? They'll all appear on that director's target grid.`
    );
    if (!ok) return;
    setAssigningAll(g.branch);
    try {
      const res = await api.post(
        '/sales-dashboard/targets/assign-director',
        { employee_ids: g.members.map(m => m.employee_id), director_employee_id: g.director_id },
        { params: { assigned_by: eid } },
      );
      const n = res.data?.modified ?? res.data?.matched ?? 0;
      showAlert('Branch cleared', `${n} ${g.branch} ${n === 1 ? 'person is' : 'people are'} now on ${g.director_name}'s team.`);
      await load();
    } catch (e: any) {
      showAlert('Could not assign', e?.response?.data?.detail || 'Please try again, or set it in Employee Management.');
    } finally {
      setAssigningAll(null);
    }
  }, [eid, load]);

  return (
    <SafeAreaView style={styles.container} testID="unassigned-screen">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle} testID="unassigned-title">Unassigned Staff</Text>
        <View style={[styles.countPill, total === 0 && styles.countPillOk]} testID="unassigned-total">
          <Ionicons name={total === 0 ? 'checkmark' : 'alert'} size={13} color="#fff" />
          <Text style={styles.countPillText}>{total}</Text>
        </View>
      </View>

      {loading ? (
        <View style={styles.centerFill}><ActivityIndicator size="large" color={Colors.primary} /></View>
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
        >
          <Text style={styles.subtle}>
            Active salespeople <Text style={{ fontWeight: '800' }}>not linked to a director</Text> in the Reporting Hierarchy. Assign each one so ownership is explicit and they reliably show on the right director's target grid.{scope === 'branch' ? ' Showing your branch(es) only.' : ' Company-wide.'}
          </Text>

          {total === 0 ? (
            <View style={styles.emptyCard} testID="unassigned-empty">
              <Ionicons name="checkmark-done-circle-outline" size={44} color="#16A34A" />
              <Text style={styles.emptyTitle}>All clear</Text>
              <Text style={styles.emptySub}>Every active salesperson {scope === 'branch' ? 'in your branch(es) ' : ''}has a director assigned. Nothing to fix before target season.</Text>
            </View>
          ) : groups.map(g => (
            <View key={g.branch} style={styles.branchCard} testID={`unassigned-branch-${g.branch}`}>
              <View style={styles.branchHead}>
                <Text style={styles.branchTitle}>{g.branch}</Text>
                <View style={styles.branchCountBadge}><Text style={styles.branchCountText}>{g.count}</Text></View>
                <View style={{ flex: 1 }} />
                {canAssign && g.director_id && g.count > 1 ? (
                  <TouchableOpacity
                    style={[styles.assignAllBtn, assigningAll === g.branch && { opacity: 0.5 }]}
                    disabled={assigningAll === g.branch}
                    onPress={() => assignAll(g)}
                    testID={`unassigned-assign-all-${g.branch}`}
                  >
                    <Ionicons name="people-outline" size={13} color={Colors.primary} />
                    <Text style={styles.assignAllText}>{assigningAll === g.branch ? 'Assigning…' : `Assign all ${g.count}`}</Text>
                  </TouchableOpacity>
                ) : null}
              </View>
              <Text style={styles.dirLine}>
                {g.director_id
                  ? <>Branch director: <Text style={{ fontWeight: '700', color: Colors.textPrimary }}>{g.director_name}</Text></>
                  : <Text style={{ color: '#B45309', fontWeight: '700' }}>No branch director set — assign one in Branch Management first.</Text>}
              </Text>
              {g.members.map(m => (
                <View key={m.employee_id} style={styles.memberRow} testID={`unassigned-member-${m.employee_id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.memberName} numberOfLines={1}>{m.name}</Text>
                    <Text style={styles.memberMeta} numberOfLines={1}>{m.designation || '—'}{m.employee_id ? ` · #${m.employee_id}` : ''}</Text>
                  </View>
                  {canAssign && g.director_id ? (
                    <TouchableOpacity
                      style={[styles.assignBtn, assigning === m.employee_id && { opacity: 0.5 }]}
                      disabled={assigning === m.employee_id}
                      onPress={() => assign(m, g)}
                      testID={`unassigned-assign-${m.employee_id}`}
                    >
                      <Ionicons name="person-add-outline" size={13} color="#fff" />
                      <Text style={styles.assignText}>{assigning === m.employee_id ? '…' : `To ${firstName(g.director_name)}`}</Text>
                    </TouchableOpacity>
                  ) : null}
                </View>
              ))}
            </View>
          ))}
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 16,
    paddingVertical: 12, backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle: { flex: 1, fontSize: 18, fontWeight: '800', color: Colors.textPrimary },
  countPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#DC2626', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  countPillOk: { backgroundColor: '#16A34A' },
  countPillText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  subtle: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 14, lineHeight: 18 },
  branchCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, marginBottom: 12, borderWidth: 1, borderColor: Colors.border },
  branchHead: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 2 },
  branchTitle: { fontSize: 14.5, fontWeight: '800', color: Colors.textPrimary },
  branchCountBadge: { backgroundColor: '#FEE2E2', borderRadius: 10, paddingHorizontal: 7, paddingVertical: 1 },
  branchCountText: { fontSize: 11, fontWeight: '800', color: '#B91C1C' },
  assignAllBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: '#EFF6FF', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 6, borderWidth: 1, borderColor: '#BFDBFE' },
  assignAllText: { fontSize: 11.5, fontWeight: '800', color: Colors.primary },
  dirLine: { fontSize: 11.5, color: Colors.textSecondary, marginBottom: 8 },
  memberRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 7, borderTopWidth: 1, borderTopColor: '#F1F5F9' },
  memberName: { fontSize: 13.5, fontWeight: '700', color: Colors.textPrimary },
  memberMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  assignBtn: { flexDirection: 'row', alignItems: 'center', gap: 5, backgroundColor: Colors.primary, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  assignText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  emptyCard: { alignItems: 'center', padding: 30, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  emptyTitle: { fontSize: 16, fontWeight: '800', color: Colors.textPrimary },
  emptySub: { fontSize: 12.5, color: Colors.textSecondary, textAlign: 'center', lineHeight: 18 },
});
