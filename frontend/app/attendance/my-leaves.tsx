import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { leaveAPI } from '../../services/api';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { LeaveDocs } from '../../components/leave/LeaveDocs';
import { ReturnTicket } from '../../components/leave/ReturnTicket';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
const LEAVE_TYPE_COLORS: Record<string, string> = {
  annual: '#3B82F6',
  sick: '#EF4444',
  emergency: '#F59E0B',
  unpaid: '#6B7280',
  week_off: '#0F766E',
};

const LEAVE_TYPE_LABELS: Record<string, string> = {
  annual: 'Annual Leave',
  sick: 'Sick Leave',
  emergency: 'Emergency Leave',
  unpaid: 'Unpaid Leave',
  week_off: 'Week Off',
};

const STATUS_STYLES: Record<string, { bg: string; text: string }> = {
  pending: { bg: '#FEF3C7', text: '#D97706' },
  approved: { bg: '#D1FAE5', text: '#059669' },
  rejected: { bg: '#FEE2E2', text: '#DC2626' },
  cancelled: { bg: '#F3F4F6', text: '#6B7280' },
};

export default function MyLeaves() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [leaves, setLeaves] = useState<any[]>([]);
  const [leaveBalance, setLeaveBalance] = useState<any>(null);
  const [filter, setFilter] = useState<string | null>(null);
  const [cancelModal, setCancelModal] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const res = await leaveAPI.getMyRequests(user.employee_id, filter || undefined);
      setLeaves(res.data.requests || []);
      setLeaveBalance(res.data.leave_balance);
    } catch (error) {
      console.error('Failed to load leaves:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id, filter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const handleCancel = async () => {
    if (!cancelModal || !user?.employee_id) return;
    setCancelling(true);
    
    try {
      await leaveAPI.cancelRequest(cancelModal, user.employee_id);
      setCancelModal(null);
      loadData();
    } catch (error) {
      console.error('Cancel failed:', error);
    } finally {
      setCancelling(false);
    }
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '';
    const parts = dateStr.substring(0, 10).split('-');
    if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
    return dateStr;
  };

  const filters = [
    { key: null, label: 'All' },
    { key: 'pending', label: 'Pending' },
    { key: 'approved', label: 'Approved' },
    { key: 'rejected', label: 'Rejected' },
  ];

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="My Leave Requests" right={<HeaderActions><TouchableOpacity
          style={styles.addButton}
          onPress={() => router.push('/attendance/request-leave' as any)}
          data-testid="add-leave-btn"
        >
          <Ionicons name="add" size={24} color={Colors.primary} />
        </TouchableOpacity></HeaderActions>} />

      {/* Filter Tabs */}
      <View style={styles.filterTabs}>
        {filters.map((f) => (
          <TouchableOpacity
            key={f.key || 'all'}
            style={[styles.filterTab, filter === f.key && styles.filterTabActive]}
            onPress={() => setFilter(f.key)}
            data-testid={`filter-${f.key || 'all'}`}
          >
            <Text style={[styles.filterTabText, filter === f.key && styles.filterTabTextActive]}>
              {f.label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Leave Balance Summary */}
        {leaveBalance && (
          <View style={styles.balanceCard} data-testid="leave-balance-card">
            <Text style={styles.balanceTitle}>Leave Balance</Text>
            <View style={styles.balanceGrid}>
              {Object.entries(leaveBalance).map(([type, balance]: [string, any]) => (
                <View key={type} style={styles.balanceItem} testID={`my-leaves-balance-${type}`}>
                  <View style={[styles.balanceDot, { backgroundColor: LEAVE_TYPE_COLORS[type] || '#6B7280' }]} />
                  <Text style={styles.balanceType}>{LEAVE_TYPE_LABELS[type] || type}</Text>
                  <Text style={styles.balanceValue}>
                    {type === 'week_off' ? `${balance.total - balance.used} to take` : `${balance.used}/${balance.total}`}
                  </Text>
                </View>
              ))}
            </View>
          </View>
        )}

        {/* Leave Requests List */}
        {leaves.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="calendar-outline" size={48} color={Colors.textSecondary} />
            <Text style={styles.emptyText}>No leave requests found</Text>
            <TouchableOpacity
              style={styles.emptyBtn}
              onPress={() => router.push('/attendance/request-leave' as any)}
            >
              <Text style={styles.emptyBtnText}>Request Leave</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.leavesList} data-testid="leaves-list">
            {leaves.map((leave) => {
              const statusStyle = STATUS_STYLES[leave.status] || STATUS_STYLES.pending;
              return (
                <View key={leave.leave_id} style={styles.leaveCard} data-testid={`leave-${leave.leave_id}`}>
                  <View style={styles.leaveHeader}>
                    <View style={[styles.leaveTypeBadge, { backgroundColor: LEAVE_TYPE_COLORS[leave.leave_type] + '15' }]}>
                      <Text style={[styles.leaveTypeBadgeText, { color: LEAVE_TYPE_COLORS[leave.leave_type] }]}>
                        {LEAVE_TYPE_LABELS[leave.leave_type] || leave.leave_type}
                      </Text>
                    </View>
                    <View style={[styles.statusBadge, { backgroundColor: statusStyle.bg }]}>
                      <Text style={[styles.statusBadgeText, { color: statusStyle.text }]}>
                        {leave.status.toUpperCase()}
                      </Text>
                    </View>
                  </View>
                  
                  <View style={styles.leaveDates}>
                    <Ionicons name="calendar-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.leaveDateText}>
                      {formatDate(leave.start_date)} - {formatDate(leave.end_date)}
                    </Text>
                    <Text style={styles.leaveDaysText}>({leave.days_count} day{leave.days_count !== 1 ? 's' : ''})</Text>
                  </View>
                  
                  <Text style={styles.leaveReason} numberOfLines={2}>{leave.reason}</Text>

                  {/* pt.634 — medical certificate / ticket: see it, add it while the request is open */}
                  {((leave.attachments || []).length > 0 || (leave.status === 'pending' && leave.document?.need !== 'none')) && (
                    <View style={{ marginBottom: 10 }}>
                      <LeaveDocs
                        tid={`leave-docs-${leave.leave_id}`}
                        files={leave.attachments || []}
                        doc={leave.status === 'pending' ? leave.document : null}
                        leaveId={leave.leave_id}
                        canAdd={!!leave.can_upload && (leave.status === 'pending' || leave.document?.need !== 'none')}
                        canRemove={leave.status === 'pending'}
                        onAdded={loadData}
                        onRemoved={loadData}
                      />
                    </View>
                  )}
                  {/* pt.635 — HR asked for the return ticket (never mandatory) */}
                  {!!leave.return_ticket?.asked && (
                    <View style={{ marginBottom: 10 }}>
                      <ReturnTicket tid={`leave-rt-${leave.leave_id}`} leaveId={leave.leave_id} rt={leave.return_ticket} canUpload={!!leave.can_upload} onChanged={loadData} />
                    </View>
                  )}
                  
                  {leave.rejection_reason && (
                    <View style={styles.rejectionNote}>
                      <Ionicons name="information-circle" size={14} color="#DC2626" />
                      <Text style={styles.rejectionText}>{leave.rejection_reason}</Text>
                    </View>
                  )}
                  
                  {leave.status === 'pending' && (
                    <TouchableOpacity
                      style={styles.cancelBtn}
                      onPress={() => setCancelModal(leave.leave_id)}
                      data-testid={`cancel-leave-${leave.leave_id}`}
                    >
                      <Ionicons name="close-circle-outline" size={16} color="#DC2626" />
                      <Text style={styles.cancelBtnText}>Cancel Request</Text>
                    </TouchableOpacity>
                  )}
                </View>
              );
            })}
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Cancel Confirmation Modal */}
      <Modal visible={!!cancelModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Ionicons name="alert-circle" size={48} color="#F59E0B" />
            <Text style={styles.modalTitle}>Cancel Request?</Text>
            <Text style={styles.modalText}>Are you sure you want to cancel this leave request?</Text>
            <View style={styles.modalButtons}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnSecondary]}
                onPress={() => setCancelModal(null)}
              >
                <Text style={styles.modalBtnSecondaryText}>No, Keep It</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnDanger]}
                onPress={handleCancel}
                disabled={cancelling}
              >
                {cancelling ? (
                  <ActivityIndicator size="small" color="#FFF" />
                ) : (
                  <Text style={styles.modalBtnText}>Yes, Cancel</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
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
  addButton: {
    padding: 8,
  },
  filterTabs: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    paddingVertical: 12,
    gap: 8,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  filterTab: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: '#F3F4F6',
  },
  filterTabActive: {
    backgroundColor: Colors.primary,
  },
  filterTabText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  filterTabTextActive: {
    color: '#FFF',
  },
  scrollView: {
    flex: 1,
    padding: 16,
  },
  balanceCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  balanceTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  balanceGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  balanceItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minWidth: '45%',
  },
  balanceDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  balanceType: {
    fontSize: 13,
    color: Colors.textSecondary,
    flex: 1,
  },
  balanceValue: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyText: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginTop: 12,
    marginBottom: 20,
  },
  emptyBtn: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 10,
  },
  emptyBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFF',
  },
  leavesList: {
    gap: 12,
  },
  leaveCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
  },
  leaveHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  leaveTypeBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  leaveTypeBadgeText: {
    fontSize: 12,
    fontWeight: '600',
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  statusBadgeText: {
    fontSize: 11,
    fontWeight: '700',
  },
  leaveDates: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 8,
  },
  leaveDateText: {
    fontSize: 14,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  leaveDaysText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  leaveReason: {
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  rejectionNote: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 6,
    marginTop: 8,
    padding: 10,
    backgroundColor: '#FEE2E2',
    borderRadius: 8,
  },
  rejectionText: {
    flex: 1,
    fontSize: 12,
    color: '#DC2626',
  },
  cancelBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    marginTop: 12,
    paddingVertical: 10,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  cancelBtnText: {
    fontSize: 13,
    fontWeight: '500',
    color: '#DC2626',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  modalContent: {
    backgroundColor: Colors.white,
    borderRadius: 16,
    padding: 24,
    width: '100%',
    maxWidth: 340,
    alignItems: 'center',
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 12,
    marginBottom: 8,
  },
  modalText: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginBottom: 20,
  },
  modalButtons: {
    flexDirection: 'row',
    gap: 12,
  },
  modalBtn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: 'center',
  },
  modalBtnSecondary: {
    backgroundColor: '#F3F4F6',
  },
  modalBtnSecondaryText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  modalBtnDanger: {
    backgroundColor: '#DC2626',
  },
  modalBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFF',
  },
});
