import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../../store/authStore';
import { useRouter, useFocusEffect } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { RouteApprovals, QueueItem } from '../../components/forms/RouteApprovals';
import { api } from '../../services/api';
import { Ionicons } from '@expo/vector-icons';
import { Chip } from '../../components/Chip';

import { TopBar } from '../../components/ui/TopBar';
// Status colors
const getStatusColor = (status: string) => {
  switch (status?.toLowerCase()) {
    case 'completed':
    case 'approved':
      return Colors.success;
    case 'pending':
      return Colors.warning;
    case 'submitted':
    case 'pending_manager_review':
    case 'pending_director_review':
    case 'pending_coo_review':
    case 'pending_chairman_review':
    case 'in_progress':
      return Colors.info;
    case 'rejected':
    case 'returned':
      return Colors.error;
    case 'in_route':
      return Colors.info;
    case 'draft':
      return Colors.textSecondary;
    default:
      return Colors.textSecondary;
  }
};

// Status display text
const getStatusText = (status: string) => {
  switch (status?.toLowerCase()) {
    case 'pending':
      return 'NOT FILLED';
    case 'returned':
      return 'RETURNED – UPDATE';
    case 'in_route':
      return 'UNDER REVIEW';
    case 'in_progress':
      return 'IN PROGRESS';
    case 'submitted':
      return 'SUBMITTED';
    case 'pending_manager_review':
      return 'UNDER REVIEW';
    case 'pending_director_review':
      return 'UNDER REVIEW';
    case 'pending_coo_review':
      return 'UNDER REVIEW';
    case 'pending_chairman_review':
      return 'UNDER REVIEW';
    case 'completed':
      return 'COMPLETED';
    case 'approved':
      return 'APPROVED';
    case 'rejected':
      return 'REJECTED';
    default:
      return status?.toUpperCase() || 'UNKNOWN';
  }
};

export default function Assessments() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [assignedForms, setAssignedForms] = useState<any[]>([]);
  const [pendingReviews, setPendingReviews] = useState<any[]>([]);
  const [routeQueue, setRouteQueue] = useState<QueueItem[]>([]);  // pt.479 — forms routed to me for approval / final scoring
  const [activeTab, setActiveTab] = useState<'my' | 'review'>('my');

  // Check if user can review others' assessments (anyone named on a route also gets the tab)
  const isReviewerRole = ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'coo', 'chairman', 'hr'].includes(user?.role || '');
  const canReview = isReviewerRole || routeQueue.length > 0;
  useEffect(() => { if (!canReview && activeTab === 'review') setActiveTab('my'); }, [canReview, activeTab]);  // pt.479 — never strand on an empty tab

  const loadAssignedForms = async () => {
    if (!user) return;

    try {
      // Get forms assigned to this user
      const response = await api.get(`/forms/assigned/${user.employee_id}`);
      setAssignedForms(response.data || []);
    } catch (error: any) {
      console.error('Error loading assigned forms:', error);
      // If endpoint doesn't exist yet, show empty state
      setAssignedForms([]);
    }
  };

  const loadRouteQueue = async () => {
    if (!user) return;
    try { setRouteQueue((await api.get(`/responses/route-queue/${user.employee_id}`)).data || []); } catch { setRouteQueue([]); }
  };

  const loadPendingReviews = async () => {
    if (!user || !isReviewerRole) return;

    try {
      const response = await api.get(`/responses/pending/${user.employee_id}`);
      setPendingReviews(response.data || []);
    } catch (error: any) {
      console.error('Error loading pending reviews:', error);
      setPendingReviews([]);
    }
  };

  const loadData = async () => {
    await Promise.all([loadAssignedForms(), loadPendingReviews(), loadRouteQueue()]);
    setLoading(false);
    setRefreshing(false);
  };

  useEffect(() => {
    loadData();
  }, [user]);

  // Reload data when screen comes into focus (e.g., after submitting a form)
  useFocusEffect(
    useCallback(() => {
      if (user) {
        loadData();
      }
    }, [user])
  );

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const handleOpenForm = (form: any) => {
    // If already submitted, don't allow re-submission - just show status
    const status = form.status?.toLowerCase();
    if (status && status !== 'pending' && status !== 'returned') {  // pt.479 — a returned form is refilled
      // Already submitted - don't open fill-form
      return;
    }
    // Navigate to form filling screen (only for pending forms)
    router.push({
      pathname: '/fill-form',
      params: { 
        formId: form.form_id || form.id,
        assignmentId: form.assignment_id,
      }
    });
  };

  const handleReviewForm = (review: any) => {
    // Navigate to review screen with the employee's response data
    const employeeResponseId = review.employee_response?.response_id || review.response_id;
    console.log('Navigating to review with:', {
      employeeResponseId,
      employeeId: review.employee?.employee_id,
      formId: review.form?.form_id || review.form?.id
    });
    router.push({
      pathname: '/review-form',
      params: {
        responseId: employeeResponseId,
        employeeId: review.employee?.employee_id,
        formId: review.form?.form_id || review.form?.id,
      }
    });
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading assessments...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="Assessments" back={false} />

      {/* Director Quick Actions */}
      {user?.role === 'director' && (
        <View style={{ paddingHorizontal: 16, gap: 8, marginTop: 12 }}>
          <TouchableOpacity
            style={styles.directorAction}
            onPress={() => router.push('/director/distribute-targets')}
            data-testid="distribute-targets-btn"
          >
            <View style={styles.directorActionIcon}>
              <Ionicons name="locate-outline" size={22} color={Colors.primary} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.directorActionTitle}>Distribute Targets</Text>
              <Text style={styles.directorActionSub}>Assign store targets to your team</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>›</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.directorAction}
            onPress={() => router.push('/hr/score-dashboard')}
            data-testid="score-dashboard-btn"
          >
            <View style={[styles.directorActionIcon, { backgroundColor: '#9C27B0' + '15' }]}>
              <Ionicons name="bar-chart-outline" size={22} color={Colors.textPrimary} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.directorActionTitle}>Score Dashboard</Text>
              <Text style={styles.directorActionSub}>View team performance scores</Text>
            </View>
            <Text style={{ fontSize: 20, color: Colors.textSecondary }}>›</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Tab Switcher for reviewers */}
      {canReview && (
        <View style={styles.tabContainer}>
          <TouchableOpacity
            style={[styles.tab, activeTab === 'my' && styles.activeTab]}
            onPress={() => setActiveTab('my')}
          >
            <Ionicons name="document-outline" size={18} color={activeTab} />
            <Text style={[styles.tabText, activeTab === 'my' && styles.activeTabText]}>
              My Forms
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.tab, activeTab === 'review' && styles.activeTab]}
            onPress={() => setActiveTab('review')}
          >
            <Ionicons name="checkmark-circle" size={18} color={activeTab} />
            <Text style={[styles.tabText, activeTab === 'review' && styles.activeTabText]}>
              Pending Review
            </Text>
            {(pendingReviews.length + routeQueue.length) > 0 && (
              <View style={styles.badge}>
                <Text style={styles.badgeText}>{pendingReviews.length + routeQueue.length}</Text>
              </View>
            )}
          </TouchableOpacity>
        </View>
      )}

      <ScrollView
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />
        }
      >
        {/* My Forms Tab */}
        {activeTab === 'my' && (
          <>
            {assignedForms.length === 0 ? (
              <View style={styles.emptyContainer}>
                <Ionicons name="document-outline" size={24} color={Colors.textSecondary} />
                <Text style={styles.emptyText}>No forms assigned</Text>
                <Text style={styles.emptySubtext}>
                  Forms published by HR will appear here for you to fill
                </Text>
              </View>
            ) : (
              assignedForms.map((form, index) => (
                <TouchableOpacity
                  key={form.assignment_id || index}
                  style={styles.formCard}
                  onPress={() => handleOpenForm(form)}
                >
                  <View style={styles.formCardHeader}>
                    <View style={styles.formIcon}>
                      <Ionicons name="document-outline" size={24} color={Colors.primary} />
                    </View>
                    <View style={styles.formInfo}>
                      <Text style={styles.formTitle}>{form.form_title || form.title || 'Assessment Form'}</Text>
                      <Text style={styles.formPeriod}>
                        {form.period || `${form.month}/${form.year}` || 'Current Period'}
                      </Text>
                    </View>
                    <Chip
                      status={form.status}
                      label={getStatusText(form.status || 'pending')}
                    />
                  </View>
                  
                  {form.due_date && (
                    <View style={styles.dueDate}>
                      <Ionicons name="calendar-outline" size={14} color={Colors.textSecondary} />
                      <Text style={styles.dueDateText}>Due: {(() => { try { const d = new Date(form.due_date); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; } catch { return ''; } })()}</Text>
                    </View>
                  )}

                  {form.status === 'returned' && !!form.returned_comment && (
                    <Text style={{ fontSize: 12, color: Colors.error, marginTop: 6 }} testID={`returned-comment-${form.assignment_id}`}>Returned: {form.returned_comment}</Text>
                  )}
                  <View style={styles.formCardFooter}>
                    {form.status === 'pending' || form.status === 'returned' ? (
                      <>
                        <Text style={[styles.tapToFill, { color: Colors.primary, fontWeight: 'bold' }]}>
                          Tap to fill form
                        </Text>
                        <Text style={{ fontSize: 20, color: Colors.primary }}>›</Text>
                      </>
                    ) : (
                      <View style={styles.statusTracker}>
                        <View style={styles.trackerRow}>
                          <View style={[styles.trackerDot, styles.trackerDotDone]} />
                          <Text style={[styles.trackerLabel, styles.trackerLabelDone]}>Submitted</Text>
                          <View style={[styles.trackerLine, 
                            ['pending_manager_review','pending_director_review','pending_coo_review','pending_chairman_review','completed','approved'].includes(form.status) ? styles.trackerLineDone : null
                          ]} />
                          <View style={[styles.trackerDot, 
                            ['pending_manager_review','pending_director_review','pending_coo_review','pending_chairman_review','completed','approved'].includes(form.status) ? styles.trackerDotActive : null
                          ]} />
                          <Text style={[styles.trackerLabel,
                            form.status === 'pending_manager_review' ? styles.trackerLabelActive : 
                            ['pending_director_review','pending_coo_review','pending_chairman_review','completed','approved'].includes(form.status) ? styles.trackerLabelDone : null
                          ]}>Manager</Text>
                          <View style={[styles.trackerLine,
                            ['pending_director_review','pending_coo_review','pending_chairman_review','completed','approved'].includes(form.status) ? styles.trackerLineDone : null
                          ]} />
                          <View style={[styles.trackerDot,
                            ['pending_director_review','pending_coo_review','pending_chairman_review','completed','approved'].includes(form.status) ? styles.trackerDotActive : null
                          ]} />
                          <Text style={[styles.trackerLabel,
                            form.status === 'pending_director_review' ? styles.trackerLabelActive :
                            ['completed','approved'].includes(form.status) ? styles.trackerLabelDone : null
                          ]}>Director</Text>
                          <View style={[styles.trackerLine,
                            ['completed','approved'].includes(form.status) ? styles.trackerLineDone : null
                          ]} />
                          <View style={[styles.trackerDot,
                            ['completed','approved'].includes(form.status) ? styles.trackerDotDone : null
                          ]} />
                          <Text style={[styles.trackerLabel,
                            ['completed','approved'].includes(form.status) ? styles.trackerLabelDone : null
                          ]}>Done</Text>
                        </View>
                      </View>
                    )}
                  </View>
                </TouchableOpacity>
              ))
            )}
          </>
        )}

        {/* Pending Review Tab */}
        {activeTab === 'review' && canReview && (
          <>
            <RouteApprovals items={routeQueue} actorId={user?.employee_id || ''} onChanged={loadData}
              onReview={(it) => router.push({ pathname: '/review-form', params: { responseId: it.response_id, employeeId: it.employee?.employee_id, formId: it.form?.form_id } })} />
            {pendingReviews.length === 0 && routeQueue.length > 0 ? null : pendingReviews.length === 0 ? (
              <View style={styles.emptyContainer}>
                <Ionicons name="checkmark-circle" size={24} color={Colors.textSecondary} />
                <Text style={styles.emptyText}>No pending reviews</Text>
                <Text style={styles.emptySubtext}>
                  Assessments submitted by your team will appear here for review
                </Text>
              </View>
            ) : (
              pendingReviews.map((review, index) => (
                <TouchableOpacity
                  key={review.response_id || index}
                  style={styles.reviewCard}
                  onPress={() => handleReviewForm(review)}
                >
                  <View style={styles.reviewCardHeader}>
                    <View style={styles.employeeAvatar}>
                      <Text style={styles.avatarText}>
                        {(review.employee_name || review.employee?.name || 'U').charAt(0)}
                      </Text>
                    </View>
                    <View style={styles.reviewInfo}>
                      <Text style={styles.employeeName}>
                        {review.employee_name || review.employee?.name || 'Unknown Employee'}
                      </Text>
                      <Text style={styles.employeeId}>
                        {review.employee_id || review.employee?.employee_id}
                      </Text>
                    </View>
                    <View style={styles.pendingBadge}>
                      <Text style={styles.pendingText}>PENDING</Text>
                    </View>
                  </View>

                  <View style={styles.reviewDetails}>
                    <View style={styles.reviewDetailItem}>
                      <Ionicons name="document-outline" size={16} color={Colors.textSecondary} />
                      <Text style={styles.reviewDetailText}>
                        {review.form?.title || review.form_title || 'Assessment Form'}
                      </Text>
                    </View>
                    {review.submitted_at && (
                      <View style={styles.reviewDetailItem}>
                        <Text style={{ fontSize: 16, color: Colors.textSecondary }}>⏰</Text>
                        <Text style={styles.reviewDetailText}>
                          Submitted: {(() => { try { const d = new Date(review.submitted_at); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; } catch { return ''; } })()}
                        </Text>
                      </View>
                    )}
                  </View>

                  <View style={styles.reviewCardFooter}>
                    <Text style={styles.tapToReview}>Tap to review</Text>
                    <Text style={{ fontSize: 20, color: Colors.primary }}>›</Text>
                  </View>
                </TouchableOpacity>
              ))
            )}
          </>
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
  header: {
    paddingHorizontal: 24,
    paddingVertical: 16,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  directorAction: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.primary + '30',
    gap: 12,
  },
  directorActionIcon: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: Colors.primary + '15',
    alignItems: 'center',
    justifyContent: 'center',
  },
  directorActionTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  directorActionSub: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  tabContainer: {
    flexDirection: 'row',
    paddingHorizontal: 24,
    marginBottom: 16,
    marginTop: 16,
    gap: 12,
  },
  tab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 12,
    borderRadius: 12,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  activeTab: {
    borderColor: Colors.primary,
    backgroundColor: Colors.primaryLight,
  },
  tabText: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  activeTabText: {
    color: Colors.primary,
    fontWeight: 'bold',
  },
  badge: {
    backgroundColor: Colors.error,
    borderRadius: 10,
    minWidth: 20,
    height: 20,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 6,
  },
  badgeText: {
    color: Colors.white,
    fontSize: 11,
    fontWeight: 'bold',
  },
  scrollView: {
    flex: 1,
    paddingHorizontal: 24,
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
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingTop: 80,
  },
  emptyText: {
    fontSize: 18,
    color: Colors.textPrimary,
    marginTop: 16,
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
    textAlign: 'center',
    paddingHorizontal: 32,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  formCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  formIcon: {
    width: 48,
    height: 48,
    borderRadius: 12,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  formInfo: {
    flex: 1,
    marginLeft: 12,
  },
  formTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  formPeriod: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
  },
  statusText: {
    fontSize: 11,
    fontWeight: 'bold',
  },
  dueDate: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  dueDateText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  formCardFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  tapToFill: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
  statusTracker: {
    flex: 1,
  },
  trackerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
  },
  trackerDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: Colors.border,
  },
  trackerDotDone: {
    backgroundColor: Colors.success,
  },
  trackerDotActive: {
    backgroundColor: Colors.warning,
    width: 12,
    height: 12,
    borderRadius: 6,
  },
  trackerLine: {
    width: 16,
    height: 2,
    backgroundColor: Colors.border,
  },
  trackerLineDone: {
    backgroundColor: Colors.success,
  },
  trackerLabel: {
    fontSize: 9,
    color: Colors.textDisabled,
    marginHorizontal: 2,
  },
  trackerLabelDone: {
    color: Colors.success,
    fontWeight: '600',
  },
  trackerLabelActive: {
    color: Colors.warning,
    fontWeight: 'bold',
  },
  reviewCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  reviewCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  employeeAvatar: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.white,
  },
  reviewInfo: {
    flex: 1,
    marginLeft: 12,
  },
  employeeName: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  employeeId: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  pendingBadge: {
    backgroundColor: Colors.warning + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
  },
  pendingText: {
    fontSize: 11,
    fontWeight: 'bold',
    color: Colors.warning,
  },
  reviewDetails: {
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
    gap: 8,
  },
  reviewDetailItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  reviewDetailText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  reviewCardFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  tapToReview: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
});
