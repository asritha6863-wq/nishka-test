import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { attendanceAPI, leaveAPI } from '../../services/api';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';

export default function TeamAttendance() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [teamData, setTeamData] = useState<any>(null);
  const [pendingLeaves, setPendingLeaves] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'today' | 'leaves'>('today');

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const [teamRes, leavesRes] = await Promise.all([
        attendanceAPI.getTeamAttendance(user.employee_id),
        leaveAPI.getPendingApprovals(user.employee_id),
      ]);
      
      setTeamData(teamRes.data);
      setPendingLeaves(leavesRes.data.requests || []);
    } catch (error) {
      console.error('Failed to load team data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const formatTime = (isoString: string | null) => {
    if (!isoString) return '--:--';
    const date = new Date(isoString);
    return date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Dubai' });
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '';
    const parts = dateStr.substring(0, 10).split('-');
    if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
    return dateStr;
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Team Attendance</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Summary Row */}
      <View style={styles.summaryRow}>
        <View style={[styles.summaryItem, { backgroundColor: '#D1FAE5' }]}>
          <Text style={[styles.summaryValue, { color: '#059669' }]}>{teamData?.present_count || 0}</Text>
          <Text style={styles.summaryLabel}>Present</Text>
        </View>
        <View style={[styles.summaryItem, { backgroundColor: '#FEE2E2' }]}>
          <Text style={[styles.summaryValue, { color: '#DC2626' }]}>{teamData?.absent_count || 0}</Text>
          <Text style={styles.summaryLabel}>Absent</Text>
        </View>
        <View style={[styles.summaryItem, { backgroundColor: '#FEF3C7' }]}>
          <Text style={[styles.summaryValue, { color: '#D97706' }]}>{pendingLeaves.length}</Text>
          <Text style={styles.summaryLabel}>Pending</Text>
        </View>
      </View>

      {/* Tabs */}
      <View style={styles.tabs}>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'today' && styles.tabActive]}
          onPress={() => setActiveTab('today')}
          testID="team-tab-today"
        >
          <Text style={[styles.tabText, activeTab === 'today' && styles.tabTextActive]}>
            Today's Status
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'leaves' && styles.tabActive]}
          onPress={() => setActiveTab('leaves')}
          testID="team-tab-leaves"
        >
          <Text style={[styles.tabText, activeTab === 'leaves' && styles.tabTextActive]}>
            Leave Requests ({pendingLeaves.length})
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
        showsVerticalScrollIndicator={false}
      >
        {activeTab === 'today' ? (
          /* Today's Attendance List */
          <View style={styles.list} data-testid="team-attendance-list">
            {teamData?.team_members?.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="people-outline" size={48} color={Colors.textSecondary} />
                <Text style={styles.emptyText}>No team members found</Text>
              </View>
            ) : (
              teamData?.team_members?.map((member: any) => (
                <View key={member.employee_id} style={styles.memberCard} data-testid={`member-${member.employee_id}`}>
                  <View style={styles.memberAvatar}>
                    {member.profile_picture ? (
                      <Image source={{ uri: member.profile_picture }} style={styles.avatarImage} />
                    ) : (
                      <Ionicons name="person" size={20} color={Colors.textSecondary} />
                    )}
                  </View>
                  
                  <View style={styles.memberInfo}>
                    <Text style={styles.memberName}>{member.name}</Text>
                    <Text style={styles.memberDesignation}>{member.designation || 'Employee'}</Text>
                    
                    {member.status === 'present' && (
                      <View style={styles.timesRow}>
                        <View style={styles.timeChip}>
                          <Ionicons name="log-in-outline" size={12} color="#059669" />
                          <Text style={styles.timeChipText}>{formatTime(member.check_in_time)}</Text>
                        </View>
                        {member.check_out_time && (
                          <View style={styles.timeChip}>
                            <Ionicons name="log-out-outline" size={12} color="#DC2626" />
                            <Text style={styles.timeChipText}>{formatTime(member.check_out_time)}</Text>
                          </View>
                        )}
                        {member.working_hours && (
                          <Text style={styles.hoursText}>{member.working_hours}h</Text>
                        )}
                        {member.geo_flag && (
                          <View style={[styles.timeChip, { backgroundColor: '#FEF3C7' }]} testID={`team-geo-flag-${member.employee_id}`}>
                            <Ionicons name="location-outline" size={12} color="#92400E" />
                            <Text style={[styles.timeChipText, { color: '#92400E' }]}>{member.geo_label}{member.geo_distance_m ? ` · ${Math.round(member.geo_distance_m)} m` : ''}</Text>
                          </View>
                        )}
                      </View>
                    )}
                  </View>
                  
                  <View style={[
                    styles.statusIndicator,
                    { backgroundColor: member.status === 'present' ? '#059669' : '#DC2626' }
                  ]}>
                    <Text style={styles.statusIndicatorText}>
                      {member.status === 'present' ? 'IN' : 'OUT'}
                    </Text>
                  </View>
                </View>
              ))
            )}
          </View>
        ) : (
          /* Pending Leave Requests */
          <View style={styles.list} data-testid="pending-leaves-list">
            {pendingLeaves.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="checkmark-circle-outline" size={48} color={Colors.textSecondary} />
                <Text style={styles.emptyText}>No pending leave requests</Text>
              </View>
            ) : (
              pendingLeaves.map((leave) => (
                <TouchableOpacity
                  key={leave.leave_id}
                  style={styles.leaveCard}
                  onPress={() => router.push(`/attendance/approve/${leave.leave_id}` as any)}
                  data-testid={`leave-request-${leave.leave_id}`}
                >
                  <View style={styles.leaveHeader}>
                    <Text style={styles.leaveName}>{leave.employee_name}</Text>
                    <View style={[styles.leaveTypeBadge, { 
                      backgroundColor: leave.leave_type === 'annual' ? '#DBEAFE' : 
                                       leave.leave_type === 'sick' ? '#FEE2E2' : 
                                       leave.leave_type === 'emergency' ? '#FEF3C7' : '#F3F4F6'
                    }]}>
                      <Text style={[styles.leaveTypeBadgeText, {
                        color: leave.leave_type === 'annual' ? '#2563EB' : 
                               leave.leave_type === 'sick' ? '#DC2626' : 
                               leave.leave_type === 'emergency' ? '#D97706' : '#6B7280'
                      }]}>
                        {leave.leave_type?.toUpperCase()}
                      </Text>
                    </View>
                  </View>
                  
                  <View style={styles.leaveDates}>
                    <Ionicons name="calendar-outline" size={14} color={Colors.textSecondary} />
                    <Text style={styles.leaveDateText}>
                      {formatDate(leave.start_date)} - {formatDate(leave.end_date)}
                    </Text>
                    <Text style={styles.leaveDaysText}>({leave.days_count} days)</Text>
                  </View>
                  
                  <Text style={styles.leaveReason} numberOfLines={1}>{leave.reason}</Text>
                  {!!leave.document && (leave.document.missing || leave.document.count > 0) && (
                    <Text style={{ fontSize: 12, fontWeight: '700', marginTop: 4, color: leave.document.missing ? '#B91C1C' : '#047857' }} testID={`leave-doc-flag-${leave.leave_id}`}>
                      {leave.document.missing ? `${leave.document.label} missing — cannot be approved yet` : `${leave.document.label} attached (${leave.document.count})`}
                    </Text>
                  )}
                  {leave.ticket_check?.state === 'mismatch' && (
                    <Text style={{ fontSize: 12, fontWeight: '700', marginTop: 2, color: '#B91C1C' }} testID={`leave-ticket-flag-${leave.leave_id}`}>
                      Ticket dates differ from the leave — check before approving
                    </Text>
                  )}
                  
                  <View style={styles.leaveActions}>
                    <Text style={styles.tapToReview}>Tap to review →</Text>
                  </View>
                </TouchableOpacity>
              ))
            )}
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.white,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  summaryRow: {
    flexDirection: 'row',
    padding: 16,
    gap: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  summaryItem: {
    flex: 1,
    alignItems: 'center',
    paddingVertical: 12,
    borderRadius: 10,
  },
  summaryValue: {
    fontSize: 24,
    fontWeight: '700',
  },
  summaryLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  tabs: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tab: {
    flex: 1,
    paddingVertical: 14,
    alignItems: 'center',
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
  },
  tabActive: {
    borderBottomColor: Colors.primary,
  },
  tabText: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  tabTextActive: {
    color: Colors.primary,
    fontWeight: '600',
  },
  scrollView: {
    flex: 1,
    padding: 16,
  },
  list: {
    gap: 10,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  memberCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 14,
  },
  memberAvatar: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: '#F3F4F6',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 12,
    overflow: 'hidden',
  },
  avatarImage: {
    width: 44,
    height: 44,
  },
  memberInfo: {
    flex: 1,
  },
  memberName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  memberDesignation: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  timesRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 6,
  },
  timeChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: '#F3F4F6',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 4,
  },
  timeChipText: {
    fontSize: 11,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  hoursText: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  statusIndicator: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 6,
  },
  statusIndicatorText: {
    fontSize: 11,
    fontWeight: '700',
    color: '#FFF',
  },
  leaveCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 14,
  },
  leaveHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  leaveName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  leaveTypeBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 4,
  },
  leaveTypeBadgeText: {
    fontSize: 10,
    fontWeight: '700',
  },
  leaveDates: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 6,
  },
  leaveDateText: {
    fontSize: 13,
    color: Colors.textPrimary,
  },
  leaveDaysText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  leaveReason: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  leaveActions: {
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    paddingTop: 10,
    alignItems: 'flex-end',
  },
  tapToReview: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '500',
  },
});
