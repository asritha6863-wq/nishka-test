import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { api, leaveAPI } from '../../services/api';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { DateInput } from '../../components/DateInput';
import { LeaveDocs, LeaveFile, DocRule } from '../../components/leave/LeaveDocs';

const LEAVE_TYPES = [
  { key: 'annual', label: 'Annual Leave', description: 'Paid vacation leave', color: '#3B82F6', icon: 'sunny-outline' },
  { key: 'sick', label: 'Sick Leave', description: 'Medical/health reasons', color: '#EF4444', icon: 'medical-outline' },
  { key: 'emergency', label: 'Emergency Leave', description: 'Urgent personal matters', color: '#F59E0B', icon: 'alert-circle-outline' },
  { key: 'unpaid', label: 'Unpaid Leave', description: 'Leave without pay', color: '#6B7280', icon: 'wallet-outline' },
];

export default function RequestLeave() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  
  const [leaveType, setLeaveType] = useState<string>('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [reason, setReason] = useState('');
  const [contactNumber, setContactNumber] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successModal, setSuccessModal] = useState(false);
  const [showDatePicker, setShowDatePicker] = useState<'start' | 'end' | null>(null);
  // pt.634 — sick leave needs the medical certificate, annual leave the ticket (HR sets the rule per leave type)
  const [rules, setRules] = useState<DocRule[]>([]);
  const [docs, setDocs] = useState<LeaveFile[]>([]);
  useEffect(() => { api.get('/leave/document-rules').then((r) => setRules(r.data?.rules || [])).catch(() => {}); }, []);
  const rule = rules.find((r) => r.leave_type === leaveType);
  const ruleOf = (key: string) => rules.find((r) => r.leave_type === key);

  // Simple date validation
  const isValidDate = (dateStr: string) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return false;
    const date = new Date(dateStr);
    return !isNaN(date.getTime());
  };

  const calculateDays = () => {
    if (!isValidDate(startDate) || !isValidDate(endDate)) return 0;
    const start = new Date(startDate);
    const end = new Date(endDate);
    if (end < start) return 0;
    return Math.ceil((end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24)) + 1;
  };

  const handleSubmit = async () => {
    setError(null);
    
    // Validation
    if (!leaveType) {
      setError('Please select a leave type');
      return;
    }
    if (!isValidDate(startDate)) {
      setError('Please enter a valid start date (DD/MM/YYYY)');
      return;
    }
    if (!isValidDate(endDate)) {
      setError('Please enter a valid end date (DD/MM/YYYY)');
      return;
    }
    if (new Date(endDate) < new Date(startDate)) {
      setError('End date cannot be before start date');
      return;
    }
    if (!reason.trim()) {
      setError('Please provide a reason for your leave');
      return;
    }
    if (rule?.need === 'send' && !docs.length) {
      setError(`Please attach the ${rule.label.toLowerCase()} — ${rule.name.toLowerCase()} cannot be sent without it`);
      return;
    }

    setSubmitting(true);
    
    try {
      await leaveAPI.createRequest({
        employee_id: user?.employee_id || '',
        leave_type: leaveType as any,
        start_date: startDate,
        end_date: endDate,
        reason: reason.trim(),
        contact_number: contactNumber.trim() || undefined,
        attachment_ids: docs.map((d) => d.file_id),
      });
      
      setSuccessModal(true);
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to submit leave request';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const days = calculateDays();

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Request Leave</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.scrollView} showsVerticalScrollIndicator={false}>
        {/* Leave Type Selection */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Leave Type</Text>
          <View style={styles.leaveTypesGrid} testID="leave-types-grid">
            {LEAVE_TYPES.map((type) => (
              <TouchableOpacity
                key={type.key}
                style={[
                  styles.leaveTypeCard,
                  leaveType === type.key && styles.leaveTypeCardSelected,
                  leaveType === type.key && { borderColor: type.color },
                ]}
                onPress={() => setLeaveType(type.key)}
                testID={`leave-type-${type.key}`}
              >
                <View style={[styles.leaveTypeIcon, { backgroundColor: type.color + '15' }]}>
                  <Ionicons name={type.icon as any} size={24} color={type.color} />
                </View>
                <Text style={styles.leaveTypeLabel}>{type.label}</Text>
                <Text style={styles.leaveTypeDesc}>{type.description}</Text>
                {!!ruleOf(type.key) && ruleOf(type.key)!.need !== 'none' && (
                  <Text style={styles.leaveTypeDoc} testID={`leave-type-doc-${type.key}`}>{ruleOf(type.key)!.label} needed</Text>
                )}
                {leaveType === type.key && (
                  <View style={[styles.selectedIndicator, { backgroundColor: type.color }]}>
                    <Ionicons name="checkmark" size={14} color="#FFF" />
                  </View>
                )}
              </TouchableOpacity>
            ))}
          </View>
        </View>

        {/* Date Selection */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Duration</Text>
          <View style={styles.dateRow}>
            <View style={styles.dateInput}>
              <Text style={styles.dateLabel}>Start Date</Text>
              <DateInput
                style={styles.dateField}
                value={startDate}
                onChangeISO={setStartDate}
                placeholderTextColor={Colors.textSecondary}
                testID="start-date-input"
              />
            </View>
            <View style={styles.dateArrow}>
              <Ionicons name="arrow-forward" size={20} color={Colors.textSecondary} />
            </View>
            <View style={styles.dateInput}>
              <Text style={styles.dateLabel}>End Date</Text>
              <DateInput
                style={styles.dateField}
                value={endDate}
                onChangeISO={setEndDate}
                placeholderTextColor={Colors.textSecondary}
                testID="end-date-input"
              />
            </View>
          </View>
          {days > 0 && (
            <View style={styles.daysPreview}>
              <Ionicons name="calendar" size={16} color={Colors.primary} />
              <Text style={styles.daysPreviewText}>{days} day{days !== 1 ? 's' : ''}</Text>
            </View>
          )}
        </View>

        {/* Reason */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Reason</Text>
          <TextInput
            style={styles.reasonInput}
            value={reason}
            onChangeText={setReason}
            placeholder="Briefly explain your reason for leave..."
            placeholderTextColor={Colors.textSecondary}
            multiline
            numberOfLines={4}
            textAlignVertical="top"
            testID="reason-input"
          />
        </View>

        {/* pt.634 — Medical certificate / ticket */}
        {!!rule && (
          <View style={styles.section} testID="leave-docs-section">
            <Text style={styles.sectionTitle} testID="leave-docs-title">{rule.label} ({rule.need === 'send' ? 'required' : rule.need === 'approve' ? 'needed for approval' : 'optional'})</Text>
            <LeaveDocs
              tid="leave-docs"
              files={docs}
              doc={{ need: rule.need, label: rule.label, count: docs.length, missing: rule.need !== 'none' && !docs.length }}
              canAdd
              canRemove
              onAdded={(f) => { setDocs((d) => [...d, f]); setError(null); }}
              onRemoved={(id) => setDocs((d) => d.filter((x) => x.file_id !== id))}
            />
          </View>
        )}

        {/* Contact Number (Optional) */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Emergency Contact (Optional)</Text>
          <TextInput
            style={styles.contactInput}
            value={contactNumber}
            onChangeText={setContactNumber}
            placeholder="Phone number during leave"
            placeholderTextColor={Colors.textSecondary}
            keyboardType="phone-pad"
            testID="contact-input"
          />
        </View>

        {/* Error Message */}
        {error && (
          <View style={styles.errorBanner}>
            <Ionicons name="alert-circle" size={18} color="#DC2626" />
            <Text style={styles.errorText}>{error}</Text>
          </View>
        )}

        {/* Submit Button */}
        <TouchableOpacity
          style={[styles.submitBtn, submitting && styles.submitBtnDisabled]}
          onPress={handleSubmit}
          disabled={submitting}
          testID="submit-leave-btn"
        >
          {submitting ? (
            <ActivityIndicator size="small" color="#FFF" />
          ) : (
            <>
              <Ionicons name="send" size={20} color="#FFF" />
              <Text style={styles.submitBtnText}>Submit Request</Text>
            </>
          )}
        </TouchableOpacity>

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Success Modal */}
      <Modal visible={successModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.successIcon}>
              <Ionicons name="checkmark-circle" size={64} color="#059669" />
            </View>
            <Text style={styles.modalTitle}>Request Submitted!</Text>
            <Text style={styles.modalText}>
              Your leave request has been submitted for approval. You will be notified once it's processed.
              {rule && rule.need !== 'none' && !docs.length ? ` Upload the ${rule.label.toLowerCase()} in My Leaves — it cannot be approved before that.` : ''}
            </Text>
            <TouchableOpacity
              style={styles.modalBtn}
              onPress={() => {
                setSuccessModal(false);
                router.back();
              }}
              testID="success-modal-ok-btn"
            >
              <Text style={styles.modalBtnText}>OK</Text>
            </TouchableOpacity>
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
  scrollView: {
    flex: 1,
    padding: 16,
  },
  section: {
    marginBottom: 24,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  leaveTypesGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  leaveTypeCard: {
    flex: 1,
    minWidth: '45%',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    borderWidth: 2,
    borderColor: 'transparent',
    position: 'relative',
  },
  leaveTypeCardSelected: {
    borderWidth: 2,
  },
  leaveTypeIcon: {
    width: 44,
    height: 44,
    borderRadius: 10,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 10,
  },
  leaveTypeLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  leaveTypeDesc: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  leaveTypeDoc: {
    fontSize: 10.5,
    fontWeight: '700',
    color: '#B45309',
    marginTop: 4,
  },
  selectedIndicator: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 22,
    height: 22,
    borderRadius: 11,
    justifyContent: 'center',
    alignItems: 'center',
  },
  dateRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  dateInput: {
    flex: 1,
  },
  dateLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  dateField: {
    backgroundColor: Colors.white,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  dateArrow: {
    marginTop: 18,
  },
  daysPreview: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 12,
    padding: 10,
    backgroundColor: Colors.primaryLight,
    borderRadius: 8,
    alignSelf: 'flex-start',
  },
  daysPreviewText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
  },
  reasonInput: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
    minHeight: 100,
  },
  contactInput: {
    backgroundColor: Colors.white,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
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
  errorText: {
    flex: 1,
    fontSize: 13,
    color: '#DC2626',
  },
  submitBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    borderRadius: 12,
    paddingVertical: 16,
    gap: 8,
  },
  submitBtnDisabled: {
    opacity: 0.6,
  },
  submitBtnText: {
    fontSize: 16,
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
    padding: 24,
    width: '100%',
    maxWidth: 340,
    alignItems: 'center',
  },
  successIcon: {
    marginBottom: 16,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  modalText: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 20,
  },
  modalBtn: {
    backgroundColor: Colors.primary,
    borderRadius: 10,
    paddingVertical: 12,
    paddingHorizontal: 40,
  },
  modalBtnText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#FFF',
  },
});
