import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { formAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

export default function FormsList() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadForms = async () => {
    try {
      const response = await formAPI.getAllForms();
      setForms(response.data);
    } catch (error) {
      console.error('Error loading forms:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadForms();
  }, []);

  const onRefresh = () => {
    setRefreshing(true);
    loadForms();
  };

  const showMessage = (type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'published': return '#4CAF50';
      case 'draft': return '#FF9800';
      case 'pending_approval': return '#2196F3';
      case 'approved': return '#8BC34A';
      case 'rejected': return '#F44336';
      case 'recalled': return '#9C27B0';
      case 'archived': return '#666';
      default: return '#999';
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

  const handleSubmitForApproval = async (form: any) => {
    setActionLoading(form.form_id);
    try {
      await formAPI.submitForApproval(form.form_id, user?.employee_id || '');
      showMessage('success', `"${form.title}" submitted for COO approval`);
      loadForms();
    } catch (error: any) {
      console.error('Error submitting for approval:', error);
      showMessage('error', error.response?.data?.detail || 'Failed to submit for approval');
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
      showMessage('error', error.response?.data?.detail || 'Failed to resubmit');
    } finally {
      setActionLoading(null);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color="#D4AF37" />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color="#fff" />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>All Forms</Text>
      </View>

      {/* Message Banner */}
      {message && (
        <View style={[styles.messageBanner, message.type === 'success' ? styles.successBanner : styles.errorBanner]}>
          <Ionicons 
            name={message.type === 'success' ? 'checkmark-circle' : 'alert-circle'} 
            size={20} 
            color={message.type === 'success' ? '#4CAF50' : '#F44336'} 
          />
          <Text style={[styles.messageText, message.type === 'success' ? styles.successText : styles.errorText]}>
            {message.text}
          </Text>
        </View>
      )}

      <ScrollView
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#D4AF37" />
        }
      >
        {forms.length === 0 ? (
          <View style={styles.emptyContainer}>
            <Ionicons name="document-text-outline" size={64} color="#666" />
            <Text style={styles.emptyText}>No forms yet</Text>
            <Text style={styles.emptySubtext}>Create your first performance review form</Text>
            <TouchableOpacity
              style={styles.createButton}
              onPress={() => router.push('/hr/create-form')}
            >
              <Text style={styles.createButtonText}>Create Form</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.formsContainer}>
            {forms.map((form) => (
              <View key={form.form_id || form.id} style={styles.formCard}>
                <View style={styles.formHeader}>
                  <View style={styles.formTitleRow}>
                    <Text style={styles.formTitle}>{form.title}</Text>
                    <View style={[styles.statusBadge, { backgroundColor: getStatusColor(form.status) }]}>
                      <Text style={styles.statusText}>{getStatusLabel(form.status)}</Text>
                    </View>
                  </View>
                  <Text style={styles.formType}>{form.form_type.toUpperCase()}</Text>
                </View>

                <Text style={styles.formDescription}>{form.description}</Text>

                {/* Show rejection reason if rejected */}
                {form.status === 'rejected' && form.rejection_reason && (
                  <View style={styles.rejectionBox}>
                    <Ionicons name="alert-circle" size={16} color="#F44336" />
                    <Text style={styles.rejectionText}>Rejected: {form.rejection_reason}</Text>
                  </View>
                )}

                <View style={styles.formStats}>
                  <View style={styles.stat}>
                    <Ionicons name="help-circle-outline" size={16} color="#999" />
                    <Text style={styles.statText}>{form.questions?.length || 0} Questions</Text>
                  </View>
                </View>

                {/* Draft - Submit for Approval */}
                {form.status === 'draft' && (
                  <TouchableOpacity
                    style={[styles.actionButton, styles.submitButton]}
                    onPress={() => handleSubmitForApproval(form)}
                    disabled={actionLoading === form.form_id}
                  >
                    {actionLoading === form.form_id ? (
                      <ActivityIndicator size="small" color="#fff" />
                    ) : (
                      <>
                        <Ionicons name="paper-plane" size={16} color="#fff" />
                        <Text style={styles.actionButtonText}>Submit for Approval</Text>
                      </>
                    )}
                  </TouchableOpacity>
                )}

                {/* Pending Approval - Show waiting status */}
                {form.status === 'pending_approval' && (
                  <View style={styles.pendingInfo}>
                    <Ionicons name="time" size={16} color="#2196F3" />
                    <Text style={styles.pendingText}>Awaiting COO Approval</Text>
                  </View>
                )}

                {/* Approved - Can Publish */}
                {form.status === 'approved' && (
                  <TouchableOpacity
                    style={[styles.actionButton, styles.publishButton]}
                    onPress={() => handlePublish(form)}
                  >
                    <Ionicons name="send" size={16} color="#fff" />
                    <Text style={styles.actionButtonText}>Publish Form</Text>
                  </TouchableOpacity>
                )}

                {/* Rejected or Recalled - Can Resubmit */}
                {(form.status === 'rejected' || form.status === 'recalled') && (
                  <TouchableOpacity
                    style={[styles.actionButton, styles.resubmitButton]}
                    onPress={() => handleResubmit(form)}
                    disabled={actionLoading === form.form_id}
                  >
                    {actionLoading === form.form_id ? (
                      <ActivityIndicator size="small" color="#fff" />
                    ) : (
                      <>
                        <Ionicons name="refresh" size={16} color="#fff" />
                        <Text style={styles.actionButtonText}>Resubmit for Approval</Text>
                      </>
                    )}
                  </TouchableOpacity>
                )}

                {/* Published */}
                {form.status === 'published' && (
                  <View style={styles.publishedInfo}>
                    <Ionicons name="checkmark-circle" size={16} color="#4CAF50" />
                    <Text style={styles.publishedText}>Published</Text>
                  </View>
                )}
              </View>
            ))}
          </View>
        )}
      </ScrollView>

      <TouchableOpacity
        style={styles.fab}
        onPress={() => router.push('/hr/create-form')}
      >
        <Ionicons name="add" size={28} color="#1a1a2e" />
      </TouchableOpacity>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  backButton: {
    marginRight: 16,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#fff',
  },
  scrollView: {
    flex: 1,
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
    color: '#fff',
    marginTop: 16,
  },
  emptySubtext: {
    fontSize: 14,
    color: '#666',
    marginTop: 8,
    textAlign: 'center',
  },
  createButton: {
    backgroundColor: '#D4AF37',
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 8,
    marginTop: 24,
  },
  createButtonText: {
    color: '#1a1a2e',
    fontSize: 16,
    fontWeight: 'bold',
  },
  formsContainer: {
    padding: 24,
  },
  formCard: {
    backgroundColor: '#16213e',
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#2a3f5f',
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
    color: '#fff',
    marginRight: 12,
  },
  formType: {
    fontSize: 12,
    color: '#D4AF37',
    fontWeight: '600',
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  statusText: {
    color: '#fff',
    fontSize: 10,
    fontWeight: 'bold',
  },
  formDescription: {
    fontSize: 14,
    color: '#999',
    marginBottom: 12,
    lineHeight: 20,
  },
  formStats: {
    flexDirection: 'row',
    gap: 16,
    marginBottom: 12,
  },
  stat: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  statText: {
    fontSize: 13,
    color: '#999',
  },
  publishButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#D4AF37',
    padding: 12,
    borderRadius: 8,
    gap: 8,
    marginTop: 8,
  },
  publishButtonText: {
    color: '#1a1a2e',
    fontSize: 14,
    fontWeight: 'bold',
  },
  publishedInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 8,
  },
  publishedText: {
    color: '#4CAF50',
    fontSize: 13,
    fontWeight: '600',
  },
  fab: {
    position: 'absolute',
    bottom: 24,
    right: 24,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#D4AF37',
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
  },
  // New styles for approval workflow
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
  actionButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 12,
    borderRadius: 8,
    gap: 8,
    marginTop: 8,
  },
  submitButton: {
    backgroundColor: '#2196F3',
  },
  publishButton: {
    backgroundColor: '#D4AF37',
  },
  resubmitButton: {
    backgroundColor: '#9C27B0',
  },
  actionButtonText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: 'bold',
  },
  pendingInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 8,
    backgroundColor: '#2196F3' + '20',
    padding: 10,
    borderRadius: 8,
  },
  pendingText: {
    color: '#2196F3',
    fontSize: 13,
    fontWeight: '600',
  },
  rejectionBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: '#3E1A1A',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
  },
  rejectionText: {
    color: '#F44336',
    fontSize: 13,
    flex: 1,
  },
});