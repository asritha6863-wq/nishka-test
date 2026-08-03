/**
 * My Team — the active staff a director owns (users.director_id == director).
 * Powers the "My Team" card on the director home. Read-only roster with quick
 * jumps to that person's Performance Review and Set-Targets.
 */
import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, TouchableOpacity,
  ActivityIndicator, RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';

type Member = {
  employee_id: string;
  name: string;
  designation: string;
  role: string;
  branch: string;
  sales_eligible?: boolean;
};

export default function MyTeamPage() {
  const router = useRouter();
  const user = useAuthStore(s => s.user);
  const eid = user?.employee_id;
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [members, setMembers] = useState<Member[]>([]);
  const [dirName, setDirName] = useState('');

  const load = useCallback(async () => {
    if (!eid) return;
    try {
      const r = await api.get('/sales-dashboard/targets/my-team', { params: { employee_id: eid } });
      setMembers(r.data?.members || []);
      setDirName(r.data?.director_name || '');
    } catch {
      setMembers([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [eid]);

  useEffect(() => { load(); }, [load]);

  const initials = (n: string) =>
    n.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();

  // Group members by branch for a tidy roster.
  const byBranch: Record<string, Member[]> = {};
  for (const m of members) {
    const b = m.branch || 'Unassigned';
    (byBranch[b] = byBranch[b] || []).push(m);
  }
  const branches = Object.keys(byBranch).sort();

  return (
    <SafeAreaView style={styles.container} testID="my-team-screen">
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle} testID="my-team-title">My Team</Text>
        <View style={styles.countPill} testID="my-team-count">
          <Ionicons name="people" size={13} color="#fff" />
          <Text style={styles.countPillText}>{members.length}</Text>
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
            {dirName ? `${dirName} — ` : ''}the {members.length} active {members.length === 1 ? 'person' : 'people'} you own.
            Tap a name for quick actions.
          </Text>

          {members.length === 0 ? (
            <View style={styles.emptyCard} testID="my-team-empty">
              <Ionicons name="people-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.emptyTitle}>No team members yet</Text>
              <Text style={styles.emptySub}>Nobody is assigned to you in the Reporting Hierarchy. Ask HR to link your salespeople, or claim them from the Unassigned Staff screen.</Text>
            </View>
          ) : branches.map(branch => (
            <View key={branch} style={styles.branchBlock}>
              <Text style={styles.branchLabel} testID={`my-team-branch-${branch}`}>{branch} · {byBranch[branch].length}</Text>
              {byBranch[branch].map(m => (
                <View key={m.employee_id} style={styles.memberCard} testID={`my-team-member-${m.employee_id}`}>
                  <View style={styles.memberTop}>
                    <View style={styles.avatar}><Text style={styles.avatarText}>{initials(m.name)}</Text></View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.memberName} numberOfLines={1}>{m.name}</Text>
                      <Text style={styles.memberMeta} numberOfLines={1}>
                        {m.designation || m.role || '—'}{m.employee_id ? ` · #${m.employee_id}` : ''}
                      </Text>
                    </View>
                    {m.sales_eligible === false ? (
                      <View style={styles.nonSalesTag}><Text style={styles.nonSalesText}>no target</Text></View>
                    ) : null}
                  </View>
                  <View style={styles.actionRow}>
                    <TouchableOpacity
                      style={styles.actionBtn}
                      onPress={() => router.push({ pathname: '/director/performance-review', params: { focus_sp: m.name } })}
                      testID={`my-team-perf-${m.employee_id}`}
                    >
                      <Ionicons name="speedometer-outline" size={13} color={Colors.primary} />
                      <Text style={styles.actionText}>Performance</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={styles.actionBtn}
                      onPress={() => router.push({ pathname: '/director/employee-sales-targets', params: { focus: m.name } })}
                      testID={`my-team-target-${m.employee_id}`}
                    >
                      <Ionicons name="flag-outline" size={13} color="#C04365" />
                      <Text style={[styles.actionText, { color: '#C04365' }]}>Set target</Text>
                    </TouchableOpacity>
                  </View>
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
  countPill: { flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#0EA5E9', borderRadius: 20, paddingHorizontal: 10, paddingVertical: 4 },
  countPillText: { color: '#fff', fontWeight: '800', fontSize: 13 },
  centerFill: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  subtle: { fontSize: 12.5, color: Colors.textSecondary, marginBottom: 14, lineHeight: 18 },
  branchBlock: { marginBottom: 16 },
  branchLabel: { fontSize: 12, fontWeight: '800', color: '#0EA5E9', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 8 },
  memberCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, marginBottom: 8, borderWidth: 1, borderColor: Colors.border },
  memberTop: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: '#E0F2FE', alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: '#0369A1', fontWeight: '800', fontSize: 13 },
  memberName: { fontSize: 14.5, fontWeight: '700', color: Colors.textPrimary },
  memberMeta: { fontSize: 11.5, color: Colors.textSecondary, marginTop: 1 },
  nonSalesTag: { backgroundColor: '#F1F5F9', borderRadius: 5, paddingHorizontal: 6, paddingVertical: 2 },
  nonSalesText: { fontSize: 9.5, fontWeight: '700', color: '#64748B' },
  actionRow: { flexDirection: 'row', gap: 8, marginTop: 10 },
  actionBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, backgroundColor: '#F8FAFC', borderRadius: 8, paddingVertical: 8, borderWidth: 1, borderColor: Colors.border },
  actionText: { fontSize: 12, fontWeight: '700', color: Colors.primary },
  emptyCard: { alignItems: 'center', padding: 30, backgroundColor: Colors.cardBackground, borderRadius: 12, borderWidth: 1, borderColor: Colors.border, gap: 8 },
  emptyTitle: { fontSize: 15, fontWeight: '800', color: Colors.textPrimary },
  emptySub: { fontSize: 12.5, color: Colors.textSecondary, textAlign: 'center', lineHeight: 18 },
});
