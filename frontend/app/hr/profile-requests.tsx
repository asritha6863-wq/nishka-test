import React, { useState, useEffect, useCallback } from 'react';
import { View, Text, ScrollView, TouchableOpacity, StyleSheet, Alert, TextInput, RefreshControl, Platform } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';

type ProfileRequest = {
  request_id: string;
  employee_id: string;
  employee_name: string;
  department: string;
  branch_id: string;
  changes: Record<string, string>;
  status: string;
  reviewed_by: string;
  reviewed_at: string;
  rejection_reason: string;
  created_at: string;
};

const STATUS_CONFIG: Record<string, { bg: string; text: string; label: string }> = {
  pending: { bg: '#FEF3C7', text: '#92400E', label: 'Pending' },
  approved: { bg: '#D1FAE5', text: '#065F46', label: 'Approved' },
  rejected: { bg: '#FEE2E2', text: '#991B1B', label: 'Rejected' },
};

const FIELD_LABELS: Record<string, string> = {
  first_name: 'First Name', middle_name: 'Middle Name', last_name: 'Last Name',
  name: 'Full Name', email: 'Email', phone: 'Phone', address: 'Address',
  nationality: 'Nationality', religion: 'Religion', mother_tongue: 'Mother Tongue',
  date_of_birth: 'Date of Birth', hobbies: 'Hobbies',
  emergency_contact: 'Emergency Contact', emergency_phone: 'Emergency Phone',
  passport_number: 'Passport No.', passport_issue_date: 'Passport Issue',
  passport_expiry: 'Passport Expiry', visa_number: 'Visa No.',
  visa_issue_date: 'Visa Issue', visa_expiry: 'Visa Expiry',
};

export default function ProfileRequests() {
  const router = useRouter();
  const { user } = useAuthStore();
  const [requests, setRequests] = useState<ProfileRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [activeFilter, setActiveFilter] = useState('pending');
  const [rejectModal, setRejectModal] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [processing, setProcessing] = useState<string | null>(null);

  const loadRequests = useCallback(async () => {
    try {
      const res = await api.get(`/profile-update-requests?status=${activeFilter}`);
      setRequests(res.data || []);
    } catch (e) {
      console.error('Failed to load profile requests', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [activeFilter]);

  useEffect(() => { loadRequests(); }, [loadRequests]);

  const onRefresh = () => { setRefreshing(true); loadRequests(); };

  const [confirmApproveId, setConfirmApproveId] = useState<string | null>(null);

  const handleApprove = async (requestId: string) => {
    if (confirmApproveId !== requestId) {
      setConfirmApproveId(requestId);
      return;
    }
    setProcessing(requestId);
    setConfirmApproveId(null);
    try {
      await api.put(`/profile-update-requests/${requestId}`, {
        action: 'approve',
        reviewed_by: user?.employee_id || 'hr',
      });
      if (Platform.OS === 'web') window.alert('Request approved! Changes applied to employee profile.');
      else Alert.alert('Approved', 'Changes applied to employee profile.');
      loadRequests();
    } catch (e: any) {
      const msg = e?.response?.data?.detail || 'Failed to approve';
      if (Platform.OS === 'web') window.alert(msg);
      else Alert.alert('Error', msg);
    } finally { setProcessing(null); }
  };

  const handleReject = async (requestId: string) => {
    if (!rejectReason.trim()) {
      if (Platform.OS === 'web') window.alert('Please provide a reason for rejection.');
      else Alert.alert('Required', 'Please provide a reason for rejection.');
      return;
    }
    setProcessing(requestId);
    try {
      await api.put(`/profile-update-requests/${requestId}`, {
        action: 'reject',
        reviewed_by: user?.employee_id || 'hr',
        rejection_reason: rejectReason.trim(),
      });
      if (Platform.OS === 'web') window.alert('Request rejected.');
      else Alert.alert('Rejected', 'Request has been rejected.');
      setRejectModal(null);
      setRejectReason('');
      loadRequests();
    } catch (e: any) {
      const msg = e?.response?.data?.detail || 'Failed to reject';
      if (Platform.OS === 'web') window.alert(msg);
      else Alert.alert('Error', msg);
    } finally { setProcessing(null); }
  };

  const formatDate = (iso: string) => {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      return `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')}/${d.getFullYear()} ${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`;
    } catch { return iso; }
  };

  const pendingCount = requests.length;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.title}>Profile Edit Requests</Text>
          <Text style={styles.subtitle}>Review and manage employee profile changes</Text>
        </View>

        {/* Filter Tabs */}
        <View style={styles.filterRow}>
          {(['pending', 'approved', 'rejected'] as const).map(status => (
            <TouchableOpacity
              key={status}
              style={[styles.filterTab, activeFilter === status && styles.filterTabActive]}
              onPress={() => { setActiveFilter(status); setLoading(true); }}
              data-testid={`filter-${status}`}
            >
              <Text style={[styles.filterTabText, activeFilter === status && styles.filterTabTextActive]}>
                {status.charAt(0).toUpperCase() + status.slice(1)}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {loading ? (
          <View style={styles.emptyWrap}>
            <Text style={styles.emptyText}>Loading...</Text>
          </View>
        ) : requests.length === 0 ? (
          <View style={styles.emptyWrap}>
            <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No {activeFilter} requests</Text>
          </View>
        ) : (
          requests.map(req => {
            const config = STATUS_CONFIG[req.status] || STATUS_CONFIG.pending;
            const isRejectMode = rejectModal === req.request_id;
            return (
              <View key={req.request_id} style={styles.requestCard} data-testid={`request-${req.request_id}`}>
                {/* Header */}
                <View style={styles.cardHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.empName}>{req.employee_name || req.employee_id}</Text>
                    <Text style={styles.empMeta}>
                      ID: {req.employee_id} | {req.department || 'N/A'} | {req.branch_id || 'N/A'}
                    </Text>
                  </View>
                  <View style={[styles.statusBadge, { backgroundColor: config.bg }]}>
                    <Text style={[styles.statusText, { color: config.text }]}>{config.label}</Text>
                  </View>
                </View>

                {/* Changes */}
                <View style={styles.changesSection}>
                  <Text style={styles.changesTitle}>Requested Changes:</Text>
                  {Object.entries(req.changes || {}).map(([field, newVal]) => (
                    <View key={field} style={styles.changeRow}>
                      <Text style={styles.changeField}>{FIELD_LABELS[field] || field.replace(/_/g, ' ')}</Text>
                      <Text style={styles.changeValue}>{String(newVal)}</Text>
                    </View>
                  ))}
                </View>

                <Text style={styles.timestamp}>Submitted: {formatDate(req.created_at)}</Text>

                {/* Review info for approved/rejected */}
                {req.status !== 'pending' && req.reviewed_by && (
                  <View style={styles.reviewInfo}>
                    <Text style={styles.reviewText}>
                      {req.status === 'approved' ? 'Approved' : 'Rejected'} by {req.reviewed_by} on {formatDate(req.reviewed_at)}
                    </Text>
                    {req.rejection_reason && (
                      <Text style={styles.rejectReasonText}>Reason: {req.rejection_reason}</Text>
                    )}
                  </View>
                )}

                {/* Action Buttons - only for pending */}
                {req.status === 'pending' && !isRejectMode && (
                  <View style={styles.actionRow}>
                    {confirmApproveId === req.request_id ? (
                      <>
                        <TouchableOpacity
                          style={[styles.actionBtn, { backgroundColor: '#6B7280' }]}
                          onPress={() => setConfirmApproveId(null)}
                          data-testid={`cancel-approve-${req.request_id}`}
                        >
                          <Text style={styles.actionBtnText}>Cancel</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={[styles.actionBtn, styles.approveBtn]}
                          onPress={() => handleApprove(req.request_id)}
                          disabled={processing === req.request_id}
                          data-testid={`confirm-approve-${req.request_id}`}
                        >
                          <Ionicons name="checkmark-circle" size={18} color="#fff" />
                          <Text style={styles.actionBtnText}>
                            {processing === req.request_id ? 'Applying...' : 'Confirm Approve'}
                          </Text>
                        </TouchableOpacity>
                      </>
                    ) : (
                    <TouchableOpacity
                      style={[styles.actionBtn, styles.approveBtn]}
                      onPress={() => handleApprove(req.request_id)}
                      disabled={processing === req.request_id}
                      data-testid={`approve-${req.request_id}`}
                    >
                      <Ionicons name="checkmark-circle" size={18} color="#fff" />
                      <Text style={styles.actionBtnText}>
                        {processing === req.request_id ? 'Processing...' : 'Approve'}
                      </Text>
                    </TouchableOpacity>
                    )}
                    <TouchableOpacity
                      style={[styles.actionBtn, styles.rejectBtn]}
                      onPress={() => setRejectModal(req.request_id)}
                      disabled={processing === req.request_id}
                      data-testid={`reject-${req.request_id}`}
                    >
                      <Ionicons name="close-circle" size={18} color="#fff" />
                      <Text style={styles.actionBtnText}>Reject</Text>
                    </TouchableOpacity>
                  </View>
                )}

                {/* Reject Reason Input */}
                {isRejectMode && (
                  <View style={styles.rejectBox}>
                    <Text style={styles.rejectLabel}>Reason for Rejection:</Text>
                    <TextInput
                      style={styles.rejectInput}
                      value={rejectReason}
                      onChangeText={setRejectReason}
                      placeholder="Enter reason..."
                      placeholderTextColor={Colors.textDisabled}
                      multiline
                      autoCapitalize="sentences"
                      data-testid={`reject-reason-${req.request_id}`}
                    />
                    <View style={styles.actionRow}>
                      <TouchableOpacity
                        style={[styles.actionBtn, { backgroundColor: '#6B7280' }]}
                        onPress={() => { setRejectModal(null); setRejectReason(''); }}
                      >
                        <Text style={styles.actionBtnText}>Cancel</Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={[styles.actionBtn, styles.rejectBtn]}
                        onPress={() => handleReject(req.request_id)}
                        disabled={processing === req.request_id}
                        data-testid={`confirm-reject-${req.request_id}`}
                      >
                        <Text style={styles.actionBtnText}>
                          {processing === req.request_id ? 'Rejecting...' : 'Confirm Reject'}
                        </Text>
                      </TouchableOpacity>
                    </View>
                  </View>
                )}
              </View>
            );
          })
        )}
        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: { padding: 20, paddingBottom: 8 },
  title: { fontSize: 24, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  subtitle: { fontSize: 14, color: Colors.textSecondary },
  filterRow: { flexDirection: 'row', paddingHorizontal: 16, marginBottom: 12, gap: 8 },
  filterTab: { flex: 1, paddingVertical: 10, borderRadius: 10, backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border, alignItems: 'center' },
  filterTabActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterTabText: { fontSize: 14, fontWeight: '600', color: Colors.textSecondary },
  filterTabTextActive: { color: '#fff' },
  emptyWrap: { alignItems: 'center', paddingVertical: 60 },
  emptyText: { fontSize: 16, color: Colors.textDisabled, marginTop: 12 },
  requestCard: { backgroundColor: Colors.cardBackground, marginHorizontal: 16, marginBottom: 12, borderRadius: 14, borderWidth: 1, borderColor: Colors.border, padding: 16 },
  cardHeader: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: 12 },
  empName: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  empMeta: { fontSize: 12, color: Colors.textSecondary, marginTop: 2 },
  statusBadge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
  statusText: { fontSize: 11, fontWeight: '700', textTransform: 'uppercase' },
  changesSection: { backgroundColor: Colors.background, borderRadius: 10, padding: 12, marginBottom: 8 },
  changesTitle: { fontSize: 12, fontWeight: '700', color: Colors.textSecondary, marginBottom: 8, textTransform: 'uppercase', letterSpacing: 0.5 },
  changeRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: Colors.border },
  changeField: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500', textTransform: 'capitalize', maxWidth: '40%' },
  changeValue: { fontSize: 13, color: Colors.textPrimary, fontWeight: '600', maxWidth: '55%', textAlign: 'right' },
  timestamp: { fontSize: 11, color: Colors.textDisabled, marginBottom: 8 },
  reviewInfo: { backgroundColor: '#F3F4F6', borderRadius: 8, padding: 10, marginBottom: 8 },
  reviewText: { fontSize: 12, color: Colors.textSecondary },
  rejectReasonText: { fontSize: 12, color: '#991B1B', marginTop: 4, fontStyle: 'italic' },
  actionRow: { flexDirection: 'row', gap: 10, marginTop: 8 },
  actionBtn: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingVertical: 12, borderRadius: 10, gap: 6 },
  actionBtnText: { color: '#fff', fontSize: 14, fontWeight: '700' },
  approveBtn: { backgroundColor: '#059669' },
  rejectBtn: { backgroundColor: '#DC2626' },
  rejectBox: { backgroundColor: '#FEF2F2', borderRadius: 10, padding: 12, marginTop: 8, borderWidth: 1, borderColor: '#FECACA' },
  rejectLabel: { fontSize: 13, fontWeight: '600', color: '#991B1B', marginBottom: 6 },
  rejectInput: { backgroundColor: '#fff', borderWidth: 1, borderColor: '#FECACA', borderRadius: 8, padding: 12, fontSize: 14, color: Colors.textPrimary, minHeight: 60, textAlignVertical: 'top' },
});
