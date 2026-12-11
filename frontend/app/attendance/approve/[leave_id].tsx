import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../../store/authStore';
import { api, leaveAPI } from '../../../services/api';
import Colors from '../../../constants/Colors';

import { BackButton } from '../../../components/BackButton';
import { LeaveDocs } from '../../../components/leave/LeaveDocs';
import { ReturnTicket } from '../../../components/leave/ReturnTicket';
import { useConfirmSheet } from '../../../components/ConfirmSheet';

const LEAVE_TYPE_COLORS: Record<string, string> = {
  annual: '#3B82F6',
  sick: '#EF4444',
  emergency: '#F59E0B',
  unpaid: '#6B7280',
};

const LEAVE_TYPE_LABELS: Record<string, string> = {
  annual: 'Annual Leave',
  sick: 'Sick Leave',
  emergency: 'Emergency Leave',
  unpaid: 'Unpaid Leave',
};

export default function ApproveLeave() {
  const router = useRouter();
  const { leave_id } = useLocalSearchParams();
  const user = useAuthStore((state) => state.user);
  
  const [loading, setLoading] = useState(true);
  const [leave, setLeave] = useState<any>(null);
  const [employee, setEmployee] = useState<any>(null);
  const [processing, setProcessing] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successAction, setSuccessAction] = useState<string | null>(null);
  const { confirm, element: confirmSheet } = useConfirmSheet();

  useEffect(() => {
    loadLeaveDetails();
  }, [leave_id]);

  const loadLeaveDetails = async () => {
    if (!leave_id) return;
    
    try {
      // Get leave details from pending approvals
      const res = await leaveAPI.getPendingApprovals(user?.employee_id || '');
      const found = res.data.requests?.find((l: any) => l.leave_id === leave_id);
      
      if (!found) {
        setError('Leave request not found');
        setLoading(false);
        return;
      }
      
      setLeave(found);
      
      // Get employee details
      try {
        const empRes = await api.get(`/users/${found.employee_id}`);
        setEmployee(empRes.data);
      } catch (e) {
        // Employee details optional
      }
    } catch (error) {
      console.error('Failed to load leave details:', error);
      setError('Failed to load leave request');
    } finally {
      setLoading(false);
    }
  };

  const handleApprove = async () => {
    if (!user?.employee_id || !leave_id) return;
    const tc = leave?.ticket_check;   // pt.637 — ticket dates differ from the leave: seen, and confirmed when HR's setting asks for it
    let ack = false;
    if (tc?.state === 'mismatch' && tc?.confirm) {
      const why = (tc.reasons || []).join('; ');
      ack = await confirm({
        title: 'Ticket dates differ from the leave',
        lead: `${why.charAt(0).toUpperCase()}${why.slice(1)}.`,
        tail: `${tc.text} · leave ${formatDate(leave.start_date)} → ${formatDate(leave.end_date)}. Approve the leave anyway?`,
        confirmLabel: 'Approve anyway',
        cancelLabel: 'Go back',
      });
      if (!ack) return;
    }
    setProcessing(true);
    setError(null);
    
    try {
      await leaveAPI.processLeave(leave_id as string, user.employee_id, 'approve', undefined, ack);
      setSuccessAction('approved');
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to approve leave';
      setError(msg);
    } finally {
      setProcessing(false);
    }
  };

  const handleReject = async () => {
    if (!user?.employee_id || !leave_id) return;
    if (!rejectReason.trim()) {
      setError('Please provide a reason for rejection');
      return;
    }
    
    setProcessing(true);
    setError(null);
    
    try {
      await leaveAPI.processLeave(leave_id as string, user.employee_id, 'reject', rejectReason.trim());
      setShowRejectModal(false);
      setSuccessAction('rejected');
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to reject leave';
      setError(msg);
    } finally {
      setProcessing(false);
    }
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

  if (error && !leave) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Leave Request</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.errorContainer}>
          <Ionicons name="alert-circle" size={48} color="#DC2626" />
          <Text style={styles.errorText}>{error}</Text>
          <TouchableOpacity style={styles.errorBtn} onPress={() => router.back()}>
            <Text style={styles.errorBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  if (successAction) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.successContainer}>
          <View style={[styles.successIcon, { backgroundColor: successAction === 'approved' ? '#D1FAE5' : '#FEE2E2' }]}>
            <Ionicons 
              name={successAction === 'approved' ? 'checkmark-circle' : 'close-circle'} 
              size={64} 
              color={successAction === 'approved' ? '#059669' : '#DC2626'} 
            />
          </View>
          <Text style={styles.successTitle}>
            Leave Request {successAction === 'approved' ? 'Approved' : 'Rejected'}
          </Text>
          <Text style={styles.successText}>
            {leave?.employee_name}'s leave request has been {successAction}.
          </Text>
          <TouchableOpacity style={styles.successBtn} onPress={() => router.back()}>
            <Text style={styles.successBtnText}>Done</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Review Leave</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.scrollView} showsVerticalScrollIndicator={false}>
        {/* Employee Info Card */}
        <View style={styles.employeeCard} data-testid="employee-card">
          <View style={styles.employeeAvatar}>
            {employee?.profile_picture ? (
              <View style={styles.avatarImage} />
            ) : (
              <Ionicons name="person" size={28} color={Colors.textSecondary} />
            )}
          </View>
          <View style={styles.employeeInfo}>
            <Text style={styles.employeeName}>{leave?.employee_name || employee?.name}</Text>
            <Text style={styles.employeeDesignation}>{employee?.designation || employee?.role || 'Employee'}</Text>
            <Text style={styles.employeeId}>ID: {leave?.employee_id}</Text>
          </View>
        </View>

        {/* Leave Details Card */}
        <View style={styles.detailsCard} data-testid="leave-details-card">
          <View style={styles.detailsHeader}>
            <View style={[styles.leaveTypeBadge, { backgroundColor: LEAVE_TYPE_COLORS[leave?.leave_type] + '15' }]}>
              <Ionicons 
                name={leave?.leave_type === 'annual' ? 'sunny' : 
                      leave?.leave_type === 'sick' ? 'medical' : 
                      leave?.leave_type === 'emergency' ? 'alert-circle' : 'wallet'} 
                size={18} 
                color={LEAVE_TYPE_COLORS[leave?.leave_type]} 
              />
              <Text style={[styles.leaveTypeBadgeText, { color: LEAVE_TYPE_COLORS[leave?.leave_type] }]}>
                {LEAVE_TYPE_LABELS[leave?.leave_type] || leave?.leave_type}
              </Text>
            </View>
            <View style={styles.daysBadge}>
              <Text style={styles.daysBadgeText}>{leave?.days_count} day{leave?.days_count !== 1 ? 's' : ''}</Text>
            </View>
          </View>

          <View style={styles.datesSection}>
            <View style={styles.dateBlock}>
              <Text style={styles.dateLabel}>From</Text>
              <Text style={styles.dateValue}>{formatDate(leave?.start_date)}</Text>
            </View>
            <View style={styles.dateArrow}>
              <Ionicons name="arrow-forward" size={18} color={Colors.textSecondary} />
            </View>
            <View style={styles.dateBlock}>
              <Text style={styles.dateLabel}>To</Text>
              <Text style={styles.dateValue}>{formatDate(leave?.end_date)}</Text>
            </View>
          </View>

          <View style={styles.reasonSection}>
            <Text style={styles.reasonLabel}>Reason</Text>
            <Text style={styles.reasonText}>{leave?.reason}</Text>
          </View>

          {leave?.contact_number && (
            <View style={styles.contactSection}>
              <Ionicons name="call-outline" size={16} color={Colors.textSecondary} />
              <Text style={styles.contactText}>{leave?.contact_number}</Text>
            </View>
          )}
        </View>

        {/* pt.634 — medical certificate / ticket: no document, no approval */}
        {((leave?.attachments || []).length > 0 || leave?.document?.need !== 'none') && !!leave?.document && (
          <View style={styles.detailsCard} testID="leave-documents-card">
            <Text style={styles.reasonLabel} testID="leave-documents-title">{leave.document.label}</Text>
            <LeaveDocs
              tid="approve-docs"
              files={leave.attachments || []}
              doc={leave.document}
              leaveId={leave.leave_id}
              who={(leave.employee_name || '').split(' ')[0] || 'the employee'}
              canAdd={!!leave.can_upload}
              onAdded={loadLeaveDetails}
            />
          </View>
        )}

        {/* pt.635 — return ticket: HR may ask for it before approval; it never blocks the approval */}
        {(!!leave?.return_ticket?.asked || !!leave?.return_ticket?.can_ask) && (
          <View style={styles.detailsCard} testID="return-ticket-card">
            <Text style={styles.reasonLabel}>Return ticket</Text>
            <ReturnTicket tid="approve-rt" leaveId={leave.leave_id} rt={leave.return_ticket} who={(leave.employee_name || '').split(' ')[0]} onChanged={loadLeaveDetails} />
          </View>
        )}

        {/* pt.637 — the travel dates read from the ticket: the approver sees the warning HR sees, before approving */}
        {!!leave?.ticket_check && leave.ticket_check.state !== 'none' && (
          <TicketCheck tc={leave.ticket_check} leaveSpan={`${formatDate(leave.start_date)} → ${formatDate(leave.end_date)}`} />
        )}

        {/* Error Message */}
        {error && (
          <View style={styles.errorBanner}>
            <Ionicons name="alert-circle" size={18} color="#DC2626" />
            <Text style={styles.errorBannerText}>{error}</Text>
          </View>
        )}

        {/* Action Buttons */}
        <View style={styles.actionButtons}>
          <TouchableOpacity
            style={[styles.actionBtn, styles.rejectBtn]}
            onPress={() => setShowRejectModal(true)}
            disabled={processing}
            testID="reject-btn"
          >
            <Ionicons name="close" size={20} color="#DC2626" />
            <Text style={styles.rejectBtnText}>Reject</Text>
          </TouchableOpacity>
          
          <TouchableOpacity
            style={[styles.actionBtn, styles.approveBtn, (processing || !!leave?.document?.missing) && styles.actionBtnDisabled]}
            onPress={handleApprove}
            disabled={processing || !!leave?.document?.missing}
            testID="approve-btn"
          >
            {processing ? (
              <ActivityIndicator size="small" color="#FFF" />
            ) : (
              <>
                <Ionicons name="checkmark" size={20} color="#FFF" />
                <Text style={styles.approveBtnText}>Approve</Text>
              </>
            )}
          </TouchableOpacity>
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Reject Reason Modal */}
      <Modal visible={showRejectModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Reject Leave Request</Text>
            <Text style={styles.modalSubtext}>Please provide a reason for rejection</Text>
            
            <TextInput
              style={styles.modalInput}
              value={rejectReason}
              onChangeText={setRejectReason}
              placeholder="Enter reason..."
              placeholderTextColor={Colors.textSecondary}
              multiline
              numberOfLines={3}
              textAlignVertical="top"
              data-testid="reject-reason-input"
            />
            
            <View style={styles.modalButtons}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnSecondary]}
                onPress={() => {
                  setShowRejectModal(false);
                  setRejectReason('');
                  setError(null);
                }}
              >
                <Text style={styles.modalBtnSecondaryText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.modalBtnDanger, processing && styles.actionBtnDisabled]}
                onPress={handleReject}
                disabled={processing}
                data-testid="confirm-reject-btn"
              >
                {processing ? (
                  <ActivityIndicator size="small" color="#FFF" />
                ) : (
                  <Text style={styles.modalBtnText}>Reject</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
      {confirmSheet}
    </SafeAreaView>
  );
}

const TC_LOOK: Record<string, { bg: string; fg: string; icon: any; title: string }> = {
  mismatch: { bg: '#FEF2F2', fg: '#B91C1C', icon: 'warning', title: 'Ticket dates differ from the leave' },
  ok: { bg: '#ECFDF5', fg: '#047857', icon: 'checkmark-circle', title: 'Ticket dates are within the leave' },
  unread: { bg: '#FFFBEB', fg: '#92400E', icon: 'eye-outline', title: 'Ticket dates could not be read' },
  reading: { bg: '#F8FAFC', fg: '#64748B', icon: 'time-outline', title: 'Reading the ticket dates…' },
};

function TicketCheck({ tc, leaveSpan }: { tc: any; leaveSpan: string }) {
  const look = TC_LOOK[tc.state] || TC_LOOK.reading;
  return (
    <View style={[styles.detailsCard, { backgroundColor: look.bg, borderWidth: 1, borderColor: look.fg + '33' }]} testID="ticket-check-card" accessibilityLabel={`ticket-check-${tc.state}`}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <Ionicons name={look.icon} size={18} color={look.fg} />
        <Text style={{ flex: 1, fontSize: 14, fontWeight: '800', color: look.fg }} testID="ticket-check-title">{look.title}</Text>
      </View>
      {tc.state === 'mismatch' && (tc.reasons || []).map((r: string, i: number) => (
        <Text key={i} style={{ fontSize: 13, color: '#7F1D1D', marginTop: 6, lineHeight: 19 }} testID={`ticket-check-reason-${i}`}>• {r.charAt(0).toUpperCase() + r.slice(1)}</Text>
      ))}
      {tc.state === 'unread' && <Text style={{ fontSize: 13, color: '#78350F', marginTop: 6, lineHeight: 19 }} testID="ticket-check-note">Please open the ticket above and compare its travel dates with the leave yourself.</Text>}
      {(tc.state === 'mismatch' || tc.state === 'ok') && (
        <Text style={{ fontSize: 12.5, color: '#475569', marginTop: 8 }} testID="ticket-check-text">{tc.text} · leave {leaveSpan}</Text>
      )}
      {tc.state === 'mismatch' && <Text style={{ fontSize: 12, color: '#64748B', marginTop: 6 }} testID="ticket-check-hint">You can still approve — this is a warning only. HR sees it too.</Text>}
    </View>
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
  errorContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  errorText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 12,
    textAlign: 'center',
  },
  errorBtn: {
    marginTop: 20,
    paddingHorizontal: 24,
    paddingVertical: 12,
    backgroundColor: Colors.primary,
    borderRadius: 10,
  },
  errorBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#FFF',
  },
  successContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  successIcon: {
    width: 100,
    height: 100,
    borderRadius: 50,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 20,
  },
  successTitle: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  successText: {
    fontSize: 15,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginBottom: 24,
  },
  successBtn: {
    paddingHorizontal: 40,
    paddingVertical: 14,
    backgroundColor: Colors.primary,
    borderRadius: 10,
  },
  successBtnText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#FFF',
  },
  scrollView: {
    flex: 1,
    padding: 16,
  },
  employeeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  employeeAvatar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#F3F4F6',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 14,
  },
  avatarImage: {
    width: 56,
    height: 56,
    borderRadius: 28,
  },
  employeeInfo: {
    flex: 1,
  },
  employeeName: {
    fontSize: 17,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  employeeDesignation: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  detailsCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  detailsHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  leaveTypeBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  leaveTypeBadgeText: {
    fontSize: 14,
    fontWeight: '600',
  },
  daysBadge: {
    backgroundColor: '#F3F4F6',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  daysBadgeText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  datesSection: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F9FAFB',
    borderRadius: 10,
    padding: 14,
    marginBottom: 16,
  },
  dateBlock: {
    flex: 1,
  },
  dateLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  dateValue: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  dateArrow: {
    paddingHorizontal: 12,
  },
  reasonSection: {
    marginBottom: 12,
  },
  reasonLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  reasonText: {
    fontSize: 15,
    color: Colors.textPrimary,
    lineHeight: 22,
  },
  contactSection: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  contactText: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FEE2E2',
    padding: 12,
    borderRadius: 10,
    marginBottom: 16,
    gap: 8,
  },
  errorBannerText: {
    flex: 1,
    fontSize: 13,
    color: '#DC2626',
  },
  actionButtons: {
    flexDirection: 'row',
    gap: 12,
  },
  actionBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    borderRadius: 12,
    gap: 8,
  },
  actionBtnDisabled: {
    opacity: 0.6,
  },
  rejectBtn: {
    backgroundColor: '#FEE2E2',
  },
  rejectBtnText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#DC2626',
  },
  approveBtn: {
    backgroundColor: '#059669',
  },
  approveBtnText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#FFF',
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
    padding: 20,
    width: '100%',
    maxWidth: 360,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  modalSubtext: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  modalInput: {
    backgroundColor: '#F9FAFB',
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
    minHeight: 80,
    marginBottom: 16,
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
