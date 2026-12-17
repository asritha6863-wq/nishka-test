import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, ActivityIndicator, TouchableOpacity, RefreshControl, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

import { TopBar } from '../../components/ui/TopBar';
const PRIORITY_COLORS: Record<string, string> = {
  critical: '#EF4444', high: '#F97316', medium: '#EAB308', low: '#3B82F6',
};

export default function Team() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [teamMembers, setTeamMembers] = useState<any[]>([]);
  const [teamDashboard, setTeamDashboard] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const managerRoles = ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'coo', 'chairman', 'md', 'superadmin', 'hr'];
  const isManager = managerRoles.includes(user?.role || '');

  const loadTeam = useCallback(async () => {
    if (!user) return;
    try {
      const res = await api.get(`/users/my-team/${user.employee_id}`);
      setTeamMembers(res.data);
    } catch { /* silent */ }
  }, [user]);

  const loadTeamDashboard = useCallback(async () => {
    if (!user?.employee_id || !isManager) return;
    try {
      const response = await api.get(`/tickets/team-dashboard/${user.employee_id}`);
      setTeamDashboard(response.data);
    } catch { /* silent */ }
  }, [user?.employee_id, isManager]);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      await Promise.all([loadTeam(), loadTeamDashboard()]);
      setLoading(false);
    };
    load();
  }, [loadTeam, loadTeamDashboard]);

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([loadTeam(), loadTeamDashboard()]);
    setRefreshing(false);
  };

  const getRoleBadgeColor = (role: string) => {
    const colors: Record<string, string> = {
      chairman: '#7C3AED', md: '#6D28D9', coo: '#2563EB',
      director: '#0891B2', hod: '#0D9488', manager: '#059669',
      hr: '#D97706', staff: '#6B7280', employee: '#6B7280',
      superadmin: '#DC2626',
    };
    return colors[role] || '#6B7280';
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /><Text style={styles.loadingText}>Loading team...</Text></View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        <TopBar compact title="My Team" sub={<>{teamMembers.length} team member{teamMembers.length !== 1 ? 's' : ''}</>} back={false} />

        {/* Team Summary Stats */}
        {teamDashboard && teamDashboard.team_count > 0 && (
          <View style={styles.section}>
            <View style={styles.summaryRow} data-testid="team-summary-row">
              <View style={[styles.statCard, { borderLeftColor: '#3B82F6' }]}>
                <Text style={styles.statVal}>{teamDashboard.team_count}</Text>
                <Text style={styles.statLabel}>Members</Text>
              </View>
              <View style={[styles.statCard, { borderLeftColor: '#F59E0B' }]}>
                <Text style={styles.statVal}>{teamDashboard.summary?.total_open || 0}</Text>
                <Text style={styles.statLabel}>Open Tickets</Text>
              </View>
              <View style={[styles.statCard, { borderLeftColor: '#EF4444' }]}>
                <Text style={[styles.statVal, { color: '#EF4444' }]}>{teamDashboard.summary?.total_escalated || 0}</Text>
                <Text style={styles.statLabel}>Escalated</Text>
              </View>
              <View style={[styles.statCard, { borderLeftColor: '#F97316' }]}>
                <Text style={[styles.statVal, { color: '#F97316' }]}>{teamDashboard.summary?.total_sla_breached || 0}</Text>
                <Text style={styles.statLabel}>SLA Breach</Text>
              </View>
            </View>
          </View>
        )}

        {/* SLA Breached Tickets */}
        {teamDashboard?.sla_breached_tickets?.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>
              <Ionicons name="alert-circle" size={18} color="#F97316" /> SLA Breached Tickets
            </Text>
            <View style={styles.card} data-testid="sla-breached-tickets">
              {teamDashboard.sla_breached_tickets.slice(0, 5).map((ticket: any) => (
                <TouchableOpacity
                  key={ticket.ticket_id}
                  style={styles.ticketRow}
                  onPress={() => router.push(`/tickets/${ticket.ticket_id}` as any)}
                  data-testid={`sla-ticket-${ticket.ticket_id}`}
                >
                  <View style={[styles.ticketPriority, { backgroundColor: PRIORITY_COLORS[ticket.priority] || '#6B7280' }]}>
                    <Text style={styles.ticketPriorityText}>{ticket.priority?.toUpperCase()?.charAt(0)}</Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.ticketTitle} numberOfLines={1}>{ticket.title}</Text>
                    <Text style={styles.ticketMeta}>{ticket.ticket_id} - {ticket.created_by_name}</Text>
                  </View>
                  <View style={[styles.ticketBadge, { backgroundColor: '#FEF3C7' }]}>
                    <Text style={[styles.ticketBadgeText, { color: '#F97316' }]}>SLA BREACH</Text>
                  </View>
                </TouchableOpacity>
              ))}
            </View>
          </View>
        )}

        {/* Escalated Tickets */}
        {teamDashboard?.escalated_tickets?.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>
              <Ionicons name="warning" size={18} color="#EF4444" /> Escalated Tickets
            </Text>
            <View style={styles.card} data-testid="escalated-tickets">
              {teamDashboard.escalated_tickets.slice(0, 5).map((ticket: any) => (
                <TouchableOpacity
                  key={ticket.ticket_id}
                  style={styles.ticketRow}
                  onPress={() => router.push(`/tickets/${ticket.ticket_id}` as any)}
                  data-testid={`esc-ticket-${ticket.ticket_id}`}
                >
                  <View style={[styles.ticketPriority, { backgroundColor: '#EF4444' }]}>
                    <Ionicons name="arrow-up" size={14} color="#FFF" />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.ticketTitle} numberOfLines={1}>{ticket.title}</Text>
                    <Text style={styles.ticketMeta}>{ticket.ticket_id} - {ticket.assigned_to_name || ticket.created_by_name}</Text>
                  </View>
                  <View style={[styles.ticketBadge, { backgroundColor: '#FEE2E2' }]}>
                    <Text style={[styles.ticketBadgeText, { color: '#EF4444' }]}>ESCALATED</Text>
                  </View>
                </TouchableOpacity>
              ))}
            </View>
          </View>
        )}

        {/* Team Members List */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>
            <Ionicons name="people" size={18} color={Colors.textPrimary} /> Team Members ({teamMembers.length})
          </Text>
          {teamMembers.length === 0 ? (
            <View style={styles.emptyCard}>
              <Ionicons name="people-outline" size={40} color={Colors.textSecondary} />
              <Text style={styles.emptyText}>No team members found</Text>
            </View>
          ) : (
            <View style={styles.card} data-testid="team-members-list">
              {/* If we have dashboard data, use it for badge info */}
              {teamDashboard?.team_members ? (
                teamDashboard.team_members
                  .sort((a: any, b: any) => (b.open_tickets + b.escalated + b.sla_breached) - (a.open_tickets + a.escalated + a.sla_breached))
                  .map((member: any) => (
                    <View key={member.employee_id} style={styles.memberRow} data-testid={`team-member-${member.employee_id}`}>
                      <View style={styles.memberAvatar}>
                        {member.profile_picture ? (
                          <Image source={{ uri: member.profile_picture }} style={styles.memberAvatarImg} />
                        ) : (
                          <Ionicons name="person" size={18} color={Colors.textSecondary} />
                        )}
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.memberName} numberOfLines={1}>{member.name}</Text>
                        <Text style={styles.memberMeta}>
                          {member.role?.toUpperCase()} {member.designation ? `| ${member.designation}` : ''} {member.branch_id ? `- ${member.branch_id}` : ''}
                        </Text>
                      </View>
                      <View style={styles.memberBadges}>
                        {member.open_tickets > 0 && (
                          <View style={[styles.badge, { backgroundColor: '#DBEAFE' }]}>
                            <Text style={[styles.badgeText, { color: '#2563EB' }]}>{member.open_tickets}</Text>
                          </View>
                        )}
                        {member.sla_breached > 0 && (
                          <View style={[styles.badge, { backgroundColor: '#FEF3C7' }]}>
                            <Text style={[styles.badgeText, { color: '#D97706' }]}>{member.sla_breached} SLA</Text>
                          </View>
                        )}
                        {member.escalated > 0 && (
                          <View style={[styles.badge, { backgroundColor: '#FEE2E2' }]}>
                            <Text style={[styles.badgeText, { color: '#DC2626' }]}>{member.escalated} ESC</Text>
                          </View>
                        )}
                      </View>
                    </View>
                  ))
              ) : (
                /* Fallback: simple team member list */
                teamMembers.map(member => (
                  <View key={member.employee_id} style={styles.memberRow}>
                    <View style={styles.memberAvatar}>
                      <Text style={styles.avatarText}>
                        {member.name?.split(' ').map((n: string) => n[0]).join('').slice(0, 2)}
                      </Text>
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.memberName}>{member.name}</Text>
                      <View style={styles.memberMeta2}>
                        <View style={[styles.rolePill, { backgroundColor: getRoleBadgeColor(member.role) + '20', borderColor: getRoleBadgeColor(member.role) }]}>
                          <Text style={[styles.rolePillText, { color: getRoleBadgeColor(member.role) }]}>{member.role?.toUpperCase()}</Text>
                        </View>
                        {member.designation && <Text style={styles.memberDesig}>{member.designation}</Text>}
                      </View>
                      {member.branch_id && <Text style={styles.memberBranch}>{member.branch_id}</Text>}
                    </View>
                  </View>
                ))
              )}
            </View>
          )}
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center', padding: 30 },
  loadingText: { marginTop: 8, fontSize: 14, color: Colors.textSecondary },
  header: { paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  headerTitle: { fontSize: 24, fontWeight: '700', color: Colors.textPrimary },
  headerSub: { fontSize: 13, color: Colors.textSecondary, marginTop: 2 },

  section: { paddingHorizontal: 16, marginTop: 16 },
  sectionTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary, marginBottom: 10 },
  card: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: Colors.border },

  // Summary Stats
  summaryRow: { flexDirection: 'row', gap: 8 },
  statCard: { flex: 1, backgroundColor: Colors.cardBackground, borderRadius: 10, padding: 12, borderLeftWidth: 3, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  statVal: { fontSize: 20, fontWeight: '700', color: Colors.textPrimary },
  statLabel: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },

  // Ticket rows
  ticketRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 10 },
  ticketPriority: { width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  ticketPriorityText: { color: '#FFF', fontSize: 12, fontWeight: '700' },
  ticketTitle: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  ticketMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  ticketBadge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 4 },
  ticketBadgeText: { fontSize: 9, fontWeight: '700' },

  // Member rows
  memberRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: Colors.border, gap: 10 },
  memberAvatar: { width: 36, height: 36, borderRadius: 18, backgroundColor: Colors.backgroundLight, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  memberAvatarImg: { width: 36, height: 36, borderRadius: 18 },
  avatarText: { fontSize: 13, fontWeight: '700', color: Colors.primary },
  memberName: { fontSize: 13, fontWeight: '600', color: Colors.textPrimary },
  memberMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 1 },
  memberMeta2: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 3 },
  rolePill: { paddingHorizontal: 6, paddingVertical: 1, borderRadius: 4, borderWidth: 1 },
  rolePillText: { fontSize: 9, fontWeight: '700' },
  memberDesig: { fontSize: 11, color: Colors.textSecondary },
  memberBranch: { fontSize: 10, color: Colors.textSecondary, marginTop: 2 },
  memberBadges: { flexDirection: 'row', gap: 4 },
  badge: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4 },
  badgeText: { fontSize: 10, fontWeight: '700' },

  // Empty
  emptyCard: { backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 30, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  emptyText: { fontSize: 14, color: Colors.textSecondary, marginTop: 8 },
});
