import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Modal,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useNavigation } from 'expo-router';
import { formAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

interface Question {
  question_id?: string;
  question_text: string;
  question_type: string;
  max_marks: number;
  weightage: number;
  is_mandatory: boolean;
  order_index: number;
  rating_scale?: number;
  options?: string[];
}

interface Form {
  form_id: string;
  title: string;
  description: string;
  form_type: string;
  status: string;
  created_by: string;
  questions: Question[];
  created_at: string;
  approval_status?: string;
  rejection_reason?: string;
}

export default function FormApprovalScreen() {
  const router = useRouter();
  const navigation = useNavigation();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [forms, setForms] = useState<Form[]>([]);
  const [publishedForms, setPublishedForms] = useState<Form[]>([]);

  // Safe back navigation
  const handleBack = () => {
    if (navigation.canGoBack()) {
      router.back();
    } else {
      router.replace('/(tabs)');
    }
  };
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'pending' | 'published'>('pending');
  
  // Modal state
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [showRecallModal, setShowRecallModal] = useState(false);
  const [showViewModal, setShowViewModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [selectedForm, setSelectedForm] = useState<Form | null>(null);
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  
  // Edit form state
  const [editTitle, setEditTitle] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editQuestions, setEditQuestions] = useState<Question[]>([]);

  useEffect(() => {
    loadForms();
  }, []);

  const loadForms = async () => {
    try {
      setLoading(true);
      // Load pending forms
      const pendingRes = await formAPI.getPendingApprovals(user?.employee_id || '');
      setForms(pendingRes.data);
      
      // Load published forms for recall
      const allFormsRes = await formAPI.getAllForms('published');
      setPublishedForms(allFormsRes.data);
    } catch (error: any) {
      console.error('Error loading forms:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to load forms');
    } finally {
      setLoading(false);
    }
  };

  const showMessage = (type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  const handleApprove = async (form: Form) => {
    setActionLoading(form.form_id);
    try {
      await formAPI.approveForm(form.form_id, user?.employee_id || '', 'approve');
      showMessage('success', `Form "${form.title}" approved successfully!`);
      loadForms();
    } catch (error: any) {
      console.error('Error approving form:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to approve form');
    } finally {
      setActionLoading(null);
    }
  };

  const handleReject = async () => {
    if (!selectedForm || !reason.trim()) {
      showMessage('error', 'Please provide a reason for rejection');
      return;
    }
    
    setActionLoading(selectedForm.form_id);
    try {
      await formAPI.approveForm(selectedForm.form_id, user?.employee_id || '', 'reject', reason);
      showMessage('success', `Form "${selectedForm.title}" rejected`);
      setShowRejectModal(false);
      setSelectedForm(null);
      setReason('');
      loadForms();
    } catch (error: any) {
      console.error('Error rejecting form:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to reject form');
    } finally {
      setActionLoading(null);
    }
  };

  const handleRecall = async () => {
    if (!selectedForm) return;
    
    setActionLoading(selectedForm.form_id);
    try {
      const result = await formAPI.recallForm(selectedForm.form_id, user?.employee_id || '', reason);
      const data = result.data;
      showMessage('success', `Form recalled! Deleted ${data.deleted_responses} responses and ${data.deleted_assignments} assignments.`);
      setShowRecallModal(false);
      setSelectedForm(null);
      setReason('');
      loadForms();
    } catch (error: any) {
      console.error('Error recalling form:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to recall form');
    } finally {
      setActionLoading(null);
    }
  };

  const openRejectModal = (form: Form) => {
    setSelectedForm(form);
    setReason('');
    setShowRejectModal(true);
  };

  const openRecallModal = (form: Form) => {
    setSelectedForm(form);
    setReason('');
    setShowRecallModal(true);
  };

  const openViewModal = (form: Form) => {
    setSelectedForm(form);
    setShowViewModal(true);
  };

  const openEditModal = (form: Form) => {
    // Navigate to full edit form page (same as HR uses)
    router.push(`/hr/edit-form?form_id=${form.form_id}`);
  };

  const handleSaveEdit = async () => {
    if (!selectedForm) return;
    
    setActionLoading(selectedForm.form_id);
    try {
      await formAPI.updateForm(selectedForm.form_id, {
        title: editTitle,
        description: editDescription,
        questions: editQuestions,
      });
      showMessage('success', 'Form updated successfully!');
      setShowEditModal(false);
      setSelectedForm(null);
      loadForms();
    } catch (error: any) {
      console.error('Error updating form:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to update form');
    } finally {
      setActionLoading(null);
    }
  };

  const updateQuestion = (index: number, field: string, value: any) => {
    const updated = [...editQuestions];
    updated[index] = { ...updated[index], [field]: value };
    setEditQuestions(updated);
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'pending_approval': return '#FFA726';
      case 'approved': return '#4CAF50';
      case 'rejected': return '#F44336';
      case 'published': return '#2196F3';
      case 'recalled': return '#9C27B0';
      default: return Colors.textSecondary;
    }
  };

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'pending_approval': return 'Pending Approval';
      case 'approved': return 'Approved';
      case 'rejected': return 'Rejected';
      case 'published': return 'Published';
      case 'recalled': return 'Recalled';
      default: return status;
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading forms...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton onPress={handleBack} />
        <Text style={styles.headerTitle}>Form Approvals</Text>
        <TouchableOpacity onPress={loadForms} style={styles.refreshButton}>
          <Ionicons name="refresh-outline" size={24} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      {/* Message Banner */}
      {message && (
        <View style={[styles.messageBanner, message.type === 'success' ? styles.successBanner : styles.errorBanner]}>
          <Text style={{ fontSize: 20, color: message.type === 'success' ? '#4CAF50' : '#F44336' }}>•</Text>
          <Text style={[styles.messageText, message.type === 'success' ? styles.successText : styles.errorText]}>
            {message.text}
          </Text>
        </View>
      )}

      {/* Tabs */}
      <View style={styles.tabContainer}>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'pending' && styles.activeTab]}
          onPress={() => setActiveTab('pending')}
        >
          <Text style={{ fontSize: 18, color: activeTab === 'pending' ? Colors.primary : Colors.textSecondary }}>⏰</Text>
          <Text style={[styles.tabText, activeTab === 'pending' && styles.activeTabText]}>
            Pending ({forms.length})
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'published' && styles.activeTab]}
          onPress={() => setActiveTab('published')}
        >
          <Ionicons name="checkmark-circle" size={18} color={activeTab} />
          <Text style={[styles.tabText, activeTab === 'published' && styles.activeTabText]}>
            Published ({publishedForms.length})
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.scrollView}>
        {activeTab === 'pending' ? (
          forms.length === 0 ? (
            <View style={styles.emptyState}>
              <Ionicons name="checkmark-circle" size={24} color={Colors.textDisabled} />
              <Text style={styles.emptyStateTitle}>No Pending Approvals</Text>
              <Text style={styles.emptyStateText}>All forms have been reviewed</Text>
            </View>
          ) : (
            forms.map((form) => (
              <View key={form.form_id} style={styles.formCard}>
                <View style={styles.formHeader}>
                  <View style={styles.formTitleRow}>
                    <Text style={styles.formTitle}>{form.title}</Text>
                    <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) + '20' }]}>
                      <Text style={[styles.statusText, { color: getStatusColor(form.status) }]}>
                        {getStatusLabel(form.status)}
                      </Text>
                    </View>
                  </View>
                  <Text style={styles.formType}>{form.form_type.toUpperCase()}</Text>
                </View>
                
                <Text style={styles.formDescription}>{form.description}</Text>
                
                <View style={styles.formMeta}>
                  <View style={styles.metaItem}>
                    <Ionicons name="help-circle-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.metaText}>{form.questions?.length || 0} Questions</Text>
                  </View>
                  <View style={styles.metaItem}>
                    <Ionicons name="person-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.metaText}>By: {form.created_by}</Text>
                  </View>
                </View>

                {/* View & Edit Buttons */}
                <View style={styles.viewEditButtons}>
                  <TouchableOpacity
                    style={[styles.viewEditBtn, styles.viewBtn]}
                    onPress={() => openViewModal(form)}
                  >
                    <Ionicons name="eye-outline" size={16} color={Colors.textPrimary} />
                    <Text style={[styles.viewEditBtnText, { color: '#2196F3' }]}>View Form</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.viewEditBtn, styles.editBtn]}
                    onPress={() => openEditModal(form)}
                  >
                    <Ionicons name="create-outline" size={16} color={Colors.textPrimary} />
                    <Text style={[styles.viewEditBtnText, { color: '#FF9800' }]}>Edit Form</Text>
                  </TouchableOpacity>
                </View>

                <View style={styles.actionButtons}>
                  <TouchableOpacity
                    style={[styles.actionBtn, styles.approveBtn]}
                    onPress={() => handleApprove(form)}
                    disabled={actionLoading === form.form_id}
                  >
                    {actionLoading === form.form_id ? (
                      <ActivityIndicator size="small" color="#fff" />
                    ) : (
                      <>
                        <Ionicons name="checkmark" size={18} color={Colors.textPrimary} />
                        <Text style={styles.actionBtnText}>Approve</Text>
                      </>
                    )}
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.actionBtn, styles.rejectBtn]}
                    onPress={() => openRejectModal(form)}
                    disabled={actionLoading === form.form_id}
                  >
                    <Ionicons name="close" size={18} color={Colors.textPrimary} />
                    <Text style={styles.actionBtnText}>Reject</Text>
                  </TouchableOpacity>
                </View>
              </View>
            ))
          )
        ) : (
          publishedForms.length === 0 ? (
            <View style={styles.emptyState}>
              <Ionicons name="document-outline" size={24} color={Colors.textDisabled} />
              <Text style={styles.emptyStateTitle}>No Published Forms</Text>
              <Text style={styles.emptyStateText}>No forms have been published yet</Text>
            </View>
          ) : (
            publishedForms.map((form) => (
              <View key={form.form_id} style={styles.formCard}>
                <View style={styles.formHeader}>
                  <View style={styles.formTitleRow}>
                    <Text style={styles.formTitle}>{form.title}</Text>
                    <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) + '20' }]}>
                      <Text style={[styles.statusText, { color: getStatusColor(form.status) }]}>
                        {getStatusLabel(form.status)}
                      </Text>
                    </View>
                  </View>
                  <Text style={styles.formType}>{form.form_type.toUpperCase()}</Text>
                </View>
                
                <Text style={styles.formDescription}>{form.description}</Text>
                
                <View style={styles.formMeta}>
                  <View style={styles.metaItem}>
                    <Ionicons name="help-circle-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.metaText}>{form.questions?.length || 0} Questions</Text>
                  </View>
                </View>

                {/* View Form Button for Published Forms */}
                <TouchableOpacity
                  style={[styles.viewEditBtn, { marginBottom: 12, backgroundColor: '#E3F2FD', borderColor: '#2196F3' }]}
                  onPress={() => openViewModal(form)}
                >
                  <Ionicons name="eye-outline" size={16} color={Colors.textPrimary} />
                  <Text style={[styles.viewEditBtnText, { color: '#2196F3' }]}>View Form Details</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={[styles.actionBtn, styles.recallBtn, { width: '100%' }]}
                  onPress={() => openRecallModal(form)}
                  disabled={actionLoading === form.form_id}
                >
                  {actionLoading === form.form_id ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <>
                      <Text style={{ fontSize: 18 }}>•</Text>
                      <Text style={styles.actionBtnText}>Recall Form</Text>
                    </>
                  )}
                </TouchableOpacity>
              </View>
            ))
          )
        )}

        <View style={{ height: 100 }} />
      </ScrollView>

      {/* Reject Modal */}
      <Modal visible={showRejectModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Reject Form</Text>
            <Text style={styles.modalSubtitle}>{selectedForm?.title}</Text>
            
            <Text style={styles.inputLabel}>Reason for Rejection *</Text>
            <TextInput
              style={styles.textArea}
              placeholder="Please provide a reason..."
              placeholderTextColor={Colors.textDisabled}
              value={reason}
              onChangeText={setReason}
              multiline
              numberOfLines={4}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.cancelBtn]}
                onPress={() => {
                  setShowRejectModal(false);
                  setSelectedForm(null);
                  setReason('');
                }}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.confirmRejectBtn]}
                onPress={handleReject}
                disabled={!reason.trim() || actionLoading !== null}
              >
                {actionLoading ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.confirmBtnText}>Reject Form</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Recall Modal */}
      <Modal visible={showRecallModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.warningHeader}>
              <Ionicons name="warning-outline" size={24} color={Colors.textPrimary} />
              <Text style={styles.warningTitle}>Recall Form</Text>
            </View>
            <Text style={styles.modalSubtitle}>{selectedForm?.title}</Text>
            
            <View style={styles.warningBox}>
              <Text style={styles.warningText}>
                Warning: This will permanently delete ALL employee submissions and assignments for this form. This action cannot be undone!
              </Text>
            </View>
            
            <Text style={styles.inputLabel}>Reason for Recall (Optional)</Text>
            <TextInput
              style={styles.textArea}
              placeholder="Optional reason..."
              placeholderTextColor={Colors.textDisabled}
              value={reason}
              onChangeText={setReason}
              multiline
              numberOfLines={3}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.cancelBtn]}
                onPress={() => {
                  setShowRecallModal(false);
                  setSelectedForm(null);
                  setReason('');
                }}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.confirmRecallBtn]}
                onPress={handleRecall}
                disabled={actionLoading !== null}
              >
                {actionLoading ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.confirmBtnText}>Recall Form</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* View Form Modal */}
      <Modal visible={showViewModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, styles.largeModal]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>View Form</Text>
              <TouchableOpacity onPress={() => setShowViewModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <ScrollView style={styles.modalScroll}>
              <Text style={styles.viewFormTitle}>{selectedForm?.title}</Text>
              <Text style={styles.viewFormType}>{selectedForm?.form_type?.toUpperCase()}</Text>
              <Text style={styles.viewFormDescription}>{selectedForm?.description}</Text>
              
              <Text style={styles.questionsHeader}>Questions ({selectedForm?.questions?.length || 0})</Text>
              
              {selectedForm?.questions?.map((q, index) => (
                <View key={index} style={styles.questionCard}>
                  <View style={styles.questionHeader}>
                    <Text style={styles.questionNumber}>Q{index + 1}</Text>
                    <View style={styles.questionTypeBadge}>
                      <Text style={styles.questionTypeText}>{q.question_type}</Text>
                    </View>
                  </View>
                  <Text style={styles.questionText}>{q.question_text}</Text>
                  <View style={styles.questionMeta}>
                    <Text style={styles.questionMetaText}>Max Marks: {q.max_marks}</Text>
                    <Text style={styles.questionMetaText}>Weightage: {q.weightage}</Text>
                    {q.is_mandatory && <Text style={styles.mandatoryBadge}>Mandatory</Text>}
                  </View>
                </View>
              ))}
            </ScrollView>
            
            <TouchableOpacity
              style={styles.closeModalBtn}
              onPress={() => setShowViewModal(false)}
            >
              <Text style={styles.closeModalBtnText}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Edit Form Modal */}
      <Modal visible={showEditModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, styles.largeModal]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Edit Form</Text>
              <TouchableOpacity onPress={() => setShowEditModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <ScrollView style={styles.modalScroll}>
              <Text style={styles.inputLabel}>Title</Text>
              <TextInput
                style={styles.input}
                value={editTitle}
                onChangeText={setEditTitle}
                placeholder="Form title"
                placeholderTextColor={Colors.textDisabled}
              />
              
              <Text style={styles.inputLabel}>Description</Text>
              <TextInput
                style={[styles.input, styles.textArea]}
                value={editDescription}
                onChangeText={setEditDescription}
                placeholder="Form description"
                placeholderTextColor={Colors.textDisabled}
                multiline
                numberOfLines={3}
              />
              
              <Text style={styles.questionsHeader}>Questions ({editQuestions.length})</Text>
              
              {editQuestions.map((q, index) => (
                <View key={index} style={styles.editQuestionCard}>
                  <View style={styles.questionHeader}>
                    <Text style={styles.questionNumber}>Q{index + 1}</Text>
                    <View style={styles.questionTypeBadge}>
                      <Text style={styles.questionTypeText}>{q.question_type}</Text>
                    </View>
                  </View>
                  
                  <Text style={styles.inputLabel}>Question Text</Text>
                  <TextInput
                    style={styles.input}
                    value={q.question_text}
                    onChangeText={(text) => updateQuestion(index, 'question_text', text)}
                    placeholder="Question text"
                    placeholderTextColor={Colors.textDisabled}
                    multiline
                  />
                  
                  <View style={styles.questionMetaInputs}>
                    <View style={styles.metaInput}>
                      <Text style={styles.metaInputLabel}>Max Marks</Text>
                      <TextInput
                        style={styles.smallInput}
                        value={String(q.max_marks)}
                        onChangeText={(text) => updateQuestion(index, 'max_marks', parseInt(text) || 0)}
                        keyboardType="numeric"
                        placeholder="10"
                        placeholderTextColor={Colors.textDisabled}
                      />
                    </View>
                    <View style={styles.metaInput}>
                      <Text style={styles.metaInputLabel}>Weightage</Text>
                      <TextInput
                        style={styles.smallInput}
                        value={String(q.weightage)}
                        onChangeText={(text) => updateQuestion(index, 'weightage', parseFloat(text) || 1)}
                        keyboardType="numeric"
                        placeholder="1"
                        placeholderTextColor={Colors.textDisabled}
                      />
                    </View>
                  </View>
                </View>
              ))}
            </ScrollView>
            
            <View style={styles.modalActions}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.cancelBtn]}
                onPress={() => setShowEditModal(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.saveBtn]}
                onPress={handleSaveEdit}
                disabled={actionLoading !== null}
              >
                {actionLoading ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.confirmBtnText}>Save Changes</Text>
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
  loadingText: {
    color: Colors.textSecondary,
    marginTop: 12,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 20,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    marginRight: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  refreshButton: {
    padding: 4,
  },
  messageBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    marginHorizontal: 16,
    marginTop: 12,
    padding: 12,
    borderRadius: 8,
    gap: 8,
  },
  successBanner: {
    backgroundColor: '#1B5E20',
  },
  errorBanner: {
    backgroundColor: '#3E1A1A',
  },
  messageText: {
    flex: 1,
    fontSize: 14,
  },
  successText: {
    color: '#4CAF50',
  },
  errorText: {
    color: '#F44336',
  },
  tabContainer: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    paddingTop: 16,
    gap: 12,
  },
  tab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 6,
  },
  activeTab: {
    backgroundColor: Colors.primary + '20',
    borderColor: Colors.primary,
  },
  tabText: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  activeTabText: {
    color: Colors.primary,
  },
  scrollView: {
    flex: 1,
    padding: 16,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 60,
  },
  emptyStateTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 16,
  },
  emptyStateText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formHeader: {
    marginBottom: 8,
  },
  formTitleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 4,
  },
  formTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    flex: 1,
    marginRight: 8,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  formType: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '500',
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  formMeta: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 16,
    marginBottom: 16,
  },
  metaItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  metaText: {
    fontSize: 12,
    color: Colors.textSecondary,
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
    paddingVertical: 12,
    borderRadius: 8,
    gap: 6,
  },
  approveBtn: {
    backgroundColor: '#4CAF50',
  },
  rejectBtn: {
    backgroundColor: '#F44336',
  },
  recallBtn: {
    backgroundColor: '#9C27B0',
  },
  actionBtnText: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },
  // Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    width: '100%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  modalSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 20,
  },
  warningHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    marginBottom: 8,
  },
  warningTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#F44336',
  },
  warningBox: {
    backgroundColor: '#3E1A1A',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
  },
  warningText: {
    color: '#F44336',
    fontSize: 13,
    lineHeight: 18,
  },
  inputLabel: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  textArea: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    color: Colors.textPrimary,
    fontSize: 14,
    minHeight: 100,
    textAlignVertical: 'top',
  },
  modalActions: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 20,
  },
  modalBtn: {
    flex: 1,
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cancelBtn: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  cancelBtnText: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
  },
  confirmRejectBtn: {
    backgroundColor: '#F44336',
  },
  confirmRecallBtn: {
    backgroundColor: '#9C27B0',
  },
  confirmBtnText: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },
  // View & Edit button styles
  viewEditButtons: {
    flexDirection: 'row',
    gap: 10,
    marginBottom: 12,
  },
  viewEditBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 10,
    borderRadius: 8,
    gap: 6,
    borderWidth: 1,
  },
  viewBtn: {
    backgroundColor: '#2196F3' + '15',
    borderColor: '#2196F3' + '40',
  },
  editBtn: {
    backgroundColor: '#FF9800' + '15',
    borderColor: '#FF9800' + '40',
  },
  viewEditBtnText: {
    fontSize: 13,
    fontWeight: '600',
  },
  // Large modal styles
  largeModal: {
    maxWidth: 500,
    maxHeight: '90%',
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  modalScroll: {
    maxHeight: 400,
  },
  viewFormTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  viewFormType: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '600',
    marginBottom: 12,
  },
  viewFormDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 20,
    lineHeight: 20,
  },
  questionsHeader: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 12,
    marginTop: 8,
  },
  questionCard: {
    backgroundColor: Colors.background,
    borderRadius: 10,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  editQuestionCard: {
    backgroundColor: Colors.background,
    borderRadius: 10,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  questionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
    gap: 8,
  },
  questionNumber: {
    fontSize: 14,
    fontWeight: 'bold',
    color: Colors.primary,
  },
  questionTypeBadge: {
    backgroundColor: Colors.primary + '20',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
  },
  questionTypeText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  questionText: {
    fontSize: 14,
    color: Colors.textPrimary,
    marginBottom: 8,
    lineHeight: 20,
  },
  questionMeta: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    alignItems: 'center',
  },
  questionMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  mandatoryBadge: {
    fontSize: 11,
    color: '#F44336',
    fontWeight: '600',
  },
  closeModalBtn: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 16,
  },
  closeModalBtnText: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
  },
  input: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    color: Colors.textPrimary,
    fontSize: 14,
    marginBottom: 12,
  },
  questionMetaInputs: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 8,
  },
  metaInput: {
    flex: 1,
  },
  metaInputLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  smallInput: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 6,
    padding: 10,
    color: Colors.textPrimary,
    fontSize: 14,
  },
  saveBtn: {
    backgroundColor: '#4CAF50',
  },
});
