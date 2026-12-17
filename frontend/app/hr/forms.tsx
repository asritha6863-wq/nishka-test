import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Platform,
  Linking,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useFocusEffect, useNavigation } from 'expo-router';
import { formAPI, api, authedUrl } from '../../services/api';
import { confirmDialog } from '../../utils/dialog';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { RecallFormSheet } from '../../components/forms/RecallFormSheet';
import { Ionicons } from '@expo/vector-icons';
import { DownloadOnly } from '../../components/DownloadOnly';

import { TopBar } from '../../components/ui/TopBar';
export default function FormsList() {
  const router = useRouter();
  const navigation = useNavigation();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Safe back navigation
  const handleBack = () => {
    if (navigation.canGoBack()) {
      router.back();
    } else {
      router.replace('/(tabs)/hr');
    }
  };

  const loadForms = async () => {
    try {
      console.log('Loading forms...');
      const response = await formAPI.getAllForms(undefined, user?.employee_id);
      console.log('Forms loaded:', response.data.length);
      setForms(response.data);
    } catch (error) {
      console.error('Error loading forms:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  // Load forms on mount
  useEffect(() => {
    loadForms();
  }, []);

  // Reload forms whenever the screen is focused (returns from publish, etc.)
  useFocusEffect(
    useCallback(() => {
      console.log('Forms screen focused - reloading forms');
      loadForms();
    }, [])
  );

  const onRefresh = () => {
    setRefreshing(true);
    loadForms();
  };

  const showMessage = (type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  // pt.482 — recall (HR / SuperAdmin / COO / Chairman / 007)
  const [recallFor, setRecallFor] = useState<any>(null);
  const canRecall = ['hr', 'superadmin', 'coo', 'chairman'].includes(user?.role || '') || user?.employee_id === '007';
  const onRecalled = (res: any) => {
    setRecallFor(null);
    const n = res?.notify || {};
    showMessage('success', `${res?.message || 'Form recalled'} · telling ${n.not_filled || 0} not filled, ${n.submitted || 0} submitted, ${n.approvers || 0} approvers`);
    loadForms();
  };
  // pt.484 — HR / SuperAdmin / COO may delete any form (soft: a copy is kept in the trash)
  const deleteForm = async (form: any) => {
    let subs = 0;
    try { const d = await api.get(`/forms/${form.form_id}`); subs = Number(d.data?.total_submissions || 0); } catch (_) {}
    const ok = await confirmDialog(
      `Delete “${form.title}”?`,
      subs > 0
        ? `${subs} submission${subs === 1 ? '' : 's'} and all reviews will be deleted with it. If you only want to fix and re-issue the form, use Recall instead. This cannot be undone from the app.`
        : 'The form and its assignments will be deleted. This cannot be undone from the app.',
      'Delete',
    );
    if (!ok) return;
    try {
      const r = await formAPI.deleteForm(form.form_id);
      showMessage('success', `Deleted “${form.title}”${r.data?.deleted_responses ? ` · ${r.data.deleted_responses} submission(s) removed` : ''}`);
      loadForms();
    } catch (e: any) {
      showMessage('error', e?.response?.data?.detail || 'Could not delete the form');
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'published': return Colors.success;
      case 'draft': return Colors.warning;
      case 'pending_approval': return Colors.info;
      case 'approved': return '#8BC34A';
      case 'rejected': return Colors.error;
      case 'recalled': return '#9C27B0';
      case 'archived': return Colors.textDisabled;
      default: return Colors.textDisabled;
    }
  };

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'pending_approval': return 'PENDING';
      case 'approved': return 'APPROVED';
      case 'rejected': return 'REJECTED';
      case 'recalled': return 'RECALLED';
      default: return status.toUpperCase();
    }
  };

  const handlePublish = (form: any) => {
    router.push(`/hr/publish-form?form_id=${form.form_id}`);
  };

  const handleEdit = (form: any) => {
    router.push(`/hr/edit-form?form_id=${form.form_id}`);
  };

  const handleDownload = (form: any) => {
    const url = authedUrl(`${api.defaults.baseURL}/reports/download-submissions/${form.form_id}`);
    if (Platform.OS === 'web') {
      window.open(url, '_blank');
    } else {
      Linking.openURL(url);
    }
  };

  const handleSubmitForApproval = async (form: any) => {
    setActionLoading(form.form_id);
    try {
      await formAPI.submitForApproval(form.form_id, user?.employee_id || '');
      showMessage('success', `"${form.title}" submitted for COO approval`);
      loadForms();
    } catch (error: any) {
      console.error('Error submitting for approval:', error);
      const detail = error.response?.data?.detail;
      const errorMsg = typeof detail === 'string' ? detail : (Array.isArray(detail) ? detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ') : 'Failed to submit for approval');
      showMessage('error', errorMsg);
    } finally {
      setActionLoading(null);
    }
  };

  const handleResubmit = async (form: any) => {
    setActionLoading(form.form_id);
    try {
      await formAPI.resubmitForm(form.form_id, user?.employee_id || '');
      showMessage('success', `"${form.title}" resubmitted for approval`);
      loadForms();
    } catch (error: any) {
      console.error('Error resubmitting form:', error);
      const detail = error.response?.data?.detail;
      const errorMsg = typeof detail === 'string' ? detail : (Array.isArray(detail) ? detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ') : 'Failed to resubmit');
      showMessage('error', errorMsg);
    } finally {
      setActionLoading(null);
    }
  };

  const handleApproveForm = async (form: any) => {
    setActionLoading(form.form_id);
    try {
      await formAPI.approveForm(form.form_id, user?.employee_id || '', 'approve');
      showMessage('success', `"${form.title}" approved successfully!`);
      loadForms();
    } catch (error: any) {
      console.error('Error approving form:', error);
      const detail = error.response?.data?.detail;
      const errorMsg = typeof detail === 'string' ? detail : (Array.isArray(detail) ? detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ') : 'Failed to approve form');
      showMessage('error', errorMsg);
    } finally {
      setActionLoading(null);
    }
  };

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
      <TopBar compact title="All Forms" onBack={handleBack} />

      {/* Message Banner */}
      {message && (
        <View style={[styles.messageBanner, message.type === 'success' ? styles.successBanner : styles.errorBanner]}>
          <Text style={{ fontSize: 20, color: message.type === 'success' ? Colors.success : Colors.error }}>•</Text>
          <Text style={[styles.messageText, message.type === 'success' ? styles.successText : styles.errorText]}>
            {message.text}
          </Text>
        </View>
      )}

      <ScrollView
        style={styles.scrollView}
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />
        }
      >
        {forms.length === 0 ? (
          <View style={styles.emptyContainer}>
            <Ionicons name="document-outline" size={24} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No forms yet</Text>
            <Text style={styles.emptySubtext}>Create your first performance review form</Text>
            <TouchableOpacity
              style={styles.createButton}
              onPress={() => router.push('/hr/create-form')}
              data-testid="create-form-empty-btn"
            >
              <Text style={styles.createButtonText}>Create Form</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.formsContainer}>
            {forms.map((form) => (
              <TouchableOpacity 
                key={form.form_id || form.id} 
                style={styles.formCard} 
                data-testid={`form-card-${form.form_id}`}
                onPress={() => {
                  // For published forms, go to responses page; otherwise go to details
                  if (form.status === 'published') {
                    router.push(`/hr/form-responses?form_id=${form.form_id}`);
                  } else {
                    router.push(`/hr/form-detail?form_id=${form.form_id}`);
                  }
                }}
                activeOpacity={0.7}
              >
                <View style={styles.formHeader}>
                  <View style={styles.formTitleRow}>
                    <Text style={styles.formTitle}>{form.title}</Text>
                    <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) }]}>
                      <Text style={styles.statusText}>{getStatusLabel(form.status)}</Text>
                    </View>
                    {canRecall && (
                      <TouchableOpacity onPress={() => deleteForm(form)} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} style={{ marginLeft: 6, padding: 4 }} testID={`delete-form-${form.form_id}`}>
                        <Ionicons name="trash-outline" size={18} color="#B91C1C" />
                      </TouchableOpacity>
                    )}
                  </View>
                  <Text style={styles.formType}>{form.form_type.toUpperCase()}</Text>
                </View>

                <Text style={styles.formDescription}>{form.description}</Text>

                {/* Show rejection reason if rejected */}
                {form.status === 'rejected' && form.rejection_reason && (
                  <View style={styles.rejectionBox}>
                    <Ionicons name="warning-outline" size={16} color={Colors.error} />
                    <Text style={styles.rejectionText}>Rejected: {form.rejection_reason}</Text>
                  </View>
                )}

                {/* Show recall reason if recalled */}
                {form.status === 'recalled' && (
                  <View style={styles.recallBox} testID={`recall-box-${form.form_id}`}>
                    <Ionicons name="warning-outline" size={16} color={Colors.textPrimary} />
                    <Text style={styles.recallText}>
                      Recalled{form.recalled_by_name ? ` by ${form.recalled_by_name}` : ''}
                      {form.recall_mode === 'keep' ? ` · ${form.recall_counts?.submitted ?? ''} submissions kept — wording-only edits` : form.recall_mode === 'reopen' ? ` · ${form.recall_counts?.reopened ?? ''} submissions reopened for re-editing` : form.recall_mode === 'reset' ? ' · started fresh (submissions deleted)' : ''}
                      {form.recall_reason ? ` — ${form.recall_reason}` : ''}
                    </Text>
                  </View>
                )}

                <View style={styles.formStats}>
                  <View style={styles.stat}>
                    <Ionicons name="help-circle-outline" size={16} color={Colors.textSecondary} />
                    <Text style={styles.statText}>{form.questions?.length || 0} Questions</Text>
                  </View>
                </View>
                
                {/* Action Links Row - Wrapped */}
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
                  {/* View Responses Link - for published forms */}
                  {form.status === 'published' && (
                    <TouchableOpacity 
                      style={{ backgroundColor: Colors.success + '15', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}
                      onPress={(e) => {
                        e.stopPropagation();
                        router.push(`/hr/form-responses?form_id=${form.form_id}`);
                      }}
                      data-testid={`view-responses-btn-${form.form_id}`}
                    >
                      <Text style={{ fontSize: 12, color: Colors.success, fontWeight: '600' }}>View Responses</Text>
                    </TouchableOpacity>
                  )}
                  <TouchableOpacity 
                    style={{ backgroundColor: Colors.primary + '15', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}
                    onPress={(e) => {
                      e.stopPropagation();
                      router.push(`/hr/form-detail?form_id=${form.form_id}`);
                    }}
                    data-testid={`view-details-btn-${form.form_id}`}
                  >
                    <Text style={{ fontSize: 12, color: Colors.primary, fontWeight: '600' }}>View Details</Text>
                  </TouchableOpacity>
                </View>

                {/* Draft - Submit for Approval */}
                {form.status === 'draft' && (
                  <View style={styles.actionRow}>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.editButton]}
                      onPress={() => handleEdit(form)}
                      data-testid={`edit-draft-btn-${form.form_id}`}
                    >
                      <Ionicons name="create-outline" size={16} color={Colors.white} />
                      <Text style={styles.actionButtonText}>Edit</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.submitButton, { flex: 2 }]}
                      onPress={() => handleSubmitForApproval(form)}
                      disabled={actionLoading === form.form_id}
                      data-testid={`submit-approval-btn-${form.form_id}`}
                    >
                      {actionLoading === form.form_id ? (
                        <ActivityIndicator size="small" color={Colors.white} />
                      ) : (
                        <>
                          <Text style={{ fontSize: 16, color: Colors.white }}>•</Text>
                          <Text style={styles.actionButtonText}>Submit for Approval</Text>
                        </>
                      )}
                    </TouchableOpacity>
                  </View>
                )}

                {/* Pending Approval - Show waiting status with Edit option */}
                {form.status === 'pending_approval' && (
                  <View style={styles.actionRow}>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.editButton]}
                      onPress={() => handleEdit(form)}
                      data-testid={`edit-pending-btn-${form.form_id}`}
                    >
                      <Ionicons name="create-outline" size={16} color={Colors.white} />
                      <Text style={styles.actionButtonText}>Edit</Text>
                    </TouchableOpacity>
                    {/* COO/Chairman can approve directly from list */}
                    {['coo', 'chairman', 'superadmin'].includes(user?.role || '') ? (
                      <TouchableOpacity
                        style={[styles.actionButton, styles.approveButtonGreen, { flex: 2 }]}
                        onPress={() => handleApproveForm(form)}
                        disabled={actionLoading === form.form_id}
                        data-testid={`approve-btn-${form.form_id}`}
                      >
                        {actionLoading === form.form_id ? (
                          <ActivityIndicator size="small" color={Colors.white} />
                        ) : (
                          <>
                            <Ionicons name="checkmark-circle" size={16} color={Colors.white} />
                            <Text style={styles.actionButtonText}>Approve</Text>
                          </>
                        )}
                      </TouchableOpacity>
                    ) : (
                      <View style={[styles.pendingInfo, { flex: 2 }]}>
                        <Text style={{ fontSize: 16, color: Colors.info }}>⏰</Text>
                        <Text style={styles.pendingText}>Awaiting COO Approval</Text>
                      </View>
                    )}
                  </View>
                )}

                {/* Approved - Can ONLY Publish (no Edit after COO approval) */}
                {form.status === 'approved' && (
                  <View style={styles.actionRow}>
                    <View style={[styles.approvedBadge, { flex: 1, marginRight: 8 }]}>
                      <Ionicons name="checkmark-circle" size={16} color="#4CAF50" />
                      <Text style={{ fontSize: 12, color: '#4CAF50', fontWeight: '600' }}>COO Approved</Text>
                    </View>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.publishButton, { flex: 2 }]}
                      onPress={() => handlePublish(form)}
                      data-testid={`publish-btn-${form.form_id}`}
                    >
                      <Ionicons name="share-outline" size={16} color={Colors.white} />
                      <Text style={styles.actionButtonText}>Publish Form</Text>
                    </TouchableOpacity>
                  </View>
                )}

                {/* Rejected or Recalled - Can Edit AND Resubmit */}
                {(form.status === 'rejected' || form.status === 'recalled') && (
                  <View style={styles.actionRow}>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.editButton]}
                      onPress={() => handleEdit(form)}
                      data-testid={`edit-btn-${form.form_id}`}
                    >
                      <Ionicons name="create-outline" size={16} color={Colors.white} />
                      <Text style={styles.actionButtonText}>Edit</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={[styles.actionButton, styles.resubmitButton, { flex: 2 }]}
                      onPress={() => handleResubmit(form)}
                      disabled={actionLoading === form.form_id}
                      data-testid={`resubmit-btn-${form.form_id}`}
                    >
                      {actionLoading === form.form_id ? (
                        <ActivityIndicator size="small" color={Colors.white} />
                      ) : (
                        <>
                          <Ionicons name="refresh-outline" size={16} color={Colors.white} />
                          <Text style={styles.actionButtonText}>Resubmit</Text>
                        </>
                      )}
                    </TouchableOpacity>
                  </View>
                )}

                {/* Published */}
                {form.status === 'published' && (
                  <View style={styles.actionRow}>
                    <View style={styles.publishedInfo}>
                      <Ionicons name="checkmark-circle" size={16} color={Colors.success} />
                      <Text style={styles.publishedText}>Published</Text>
                    </View>
                    {canRecall && (
                      <TouchableOpacity
                        style={[styles.actionButton, { backgroundColor: '#7C3AED' }]}
                        onPress={() => setRecallFor(form)}
                        data-testid={`recall-btn-${form.form_id}`}
                        testID={`recall-btn-${form.form_id}`}
                      >
                        <Ionicons name="arrow-undo-outline" size={16} color={Colors.white} />
                        <Text style={styles.actionButtonText}>Recall</Text>
                      </TouchableOpacity>
                    )}
                    <DownloadOnly><TouchableOpacity
                      style={[styles.actionButton, styles.downloadButton]}
                      onPress={() => handleDownload(form)}
                      data-testid={`download-btn-${form.form_id}`}
                    >
                      <Text style={{ fontSize: 14, color: Colors.white }}>⬇️</Text>
                      <Text style={styles.actionButtonText}>Download</Text>
                    </TouchableOpacity></DownloadOnly>
                  </View>
                )}

                {/* Download for any non-published status that has submissions */}
                {form.status !== 'published' && form.status !== 'draft' && (
                  <DownloadOnly><TouchableOpacity
                    style={[styles.downloadStandalone]}
                    onPress={() => handleDownload(form)}
                    data-testid={`download-btn-${form.form_id}`}
                  >
                    <Text style={{ fontSize: 14 }}>⬇️</Text>
                    <Text style={styles.downloadStandaloneText}>Download Report</Text>
                  </TouchableOpacity></DownloadOnly>
                )}
              </TouchableOpacity>
            ))}
          </View>
        )}
      </ScrollView>

      <TouchableOpacity
        style={styles.fab}
        onPress={() => router.push('/hr/create-form')}
        data-testid="create-form-fab"
      >
        <Ionicons name="add" size={24} color={Colors.white} />
      </TouchableOpacity>
      {recallFor && <RecallFormSheet form={recallFor} actorId={user?.employee_id || ''} onClose={() => setRecallFor(null)} onDone={onRecalled} />}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    marginRight: 16,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  scrollView: {
    flex: 1,
  },
  scrollContent: {
    paddingBottom: 100,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingTop: 100,
    paddingHorizontal: 24,
  },
  emptyText: {
    fontSize: 18,
    color: Colors.textPrimary,
    marginTop: 16,
    fontWeight: '600',
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
    textAlign: 'center',
  },
  createButton: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 8,
    marginTop: 24,
  },
  createButtonText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: 'bold',
  },
  formsContainer: {
    padding: 20,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 8,
    elevation: 2,
  },
  formHeader: {
    marginBottom: 12,
  },
  formTitleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 8,
  },
  formTitle: {
    flex: 1,
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginRight: 12,
  },
  formType: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '600',
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  statusText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: 'bold',
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
    lineHeight: 20,
  },
  formStats: {
    flexDirection: 'row',
    gap: 16,
    marginBottom: 12,
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  stat: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  viewDetailsLink: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 6,
    backgroundColor: Colors.primary + '15',
  },
  viewDetailsText: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '600',
  },
  statText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  actionRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 8,
  },
  actionButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 12,
    borderRadius: 8,
    gap: 8,
    flex: 1,
  },
  editButton: {
    backgroundColor: Colors.textSecondary,
  },
  submitButton: {
    backgroundColor: Colors.info,
  },
  publishButton: {
    backgroundColor: Colors.primary,
    marginTop: 8,
  },
  resubmitButton: {
    backgroundColor: '#9C27B0',
  },
  approveButtonGreen: {
    backgroundColor: '#4CAF50',
  },
  actionButtonText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: 'bold',
  },
  downloadButton: {
    backgroundColor: '#00796B',
  },
  downloadStandalone: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    marginTop: 8,
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#00796B',
    backgroundColor: '#E0F2F1',
  },
  downloadStandaloneText: {
    color: '#00796B',
    fontSize: 13,
    fontWeight: '600',
  },
  pendingInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 8,
    backgroundColor: Colors.info + '15',
    padding: 10,
    borderRadius: 8,
  },
  approvedBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    backgroundColor: '#E8F5E9',
    padding: 10,
    borderRadius: 8,
  },
  pendingText: {
    color: Colors.info,
    fontSize: 13,
    fontWeight: '600',
  },
  publishedInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 8,
  },
  publishedText: {
    color: Colors.success,
    fontSize: 13,
    fontWeight: '600',
  },
  rejectionBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: '#FFEBEE',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.error + '30',
  },
  rejectionText: {
    color: Colors.error,
    fontSize: 13,
    flex: 1,
  },
  recallBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: '#F3E5F5',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#9C27B0' + '30',
  },
  recallText: {
    color: '#9C27B0',
    fontSize: 13,
    flex: 1,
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
    backgroundColor: '#E8F5E9',
    borderWidth: 1,
    borderColor: Colors.success + '50',
  },
  errorBanner: {
    backgroundColor: '#FFEBEE',
    borderWidth: 1,
    borderColor: Colors.error + '50',
  },
  messageText: {
    flex: 1,
    fontSize: 14,
  },
  successText: {
    color: Colors.success,
  },
  errorText: {
    color: Colors.error,
  },
  fab: {
    position: 'absolute',
    bottom: 24,
    right: 24,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
  },
});
