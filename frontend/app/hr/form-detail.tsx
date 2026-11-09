import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { BackButton } from '../../components/BackButton';
import { useAuthStore } from '../../store/authStore';
import { api, formAPI } from '../../services/api';
import { RoutePicker } from '../../components/forms/RoutePicker';
import { RecallFormSheet } from '../../components/forms/RecallFormSheet';
import { confirmDialog, showAlert } from '../../utils/dialog';

interface Question {
  id: string;
  question_text: string;
  question_type: string;
  options?: string[];
  required?: boolean;
  category?: string;
}

interface FormData {
  form_id: string;
  title: string;
  description: string;
  form_type: string;
  status: string;
  questions: Question[];
  created_by: string;
  created_at: string;
  review_route?: { name: string; summary: string; steps: any[] } | null;
}

export default function FormDetailPage() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const formId = params.form_id as string;
  const { user, hasPermission } = useAuthStore();
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<FormData | null>(null);
  const [changingRoute, setChangingRoute] = useState(false);
  const canReroute = ['hr', 'superadmin'].includes(user?.role || '') || user?.employee_id === '007' || hasPermission('hr_forms', 'update');
  const applyRoute = async (routeId: string) => {
    try {
      const r = await api.put(`/forms/${formId}/route`, { route_id: routeId === 'direct' ? null : routeId });
      setForm((f) => (f ? { ...f, review_route: r.data.review_route } : f));
      setChangingRoute(false);
      const n = Number(r.data?.pending_count || 0);
      if (n > 0) {
        // pt.481 — offer to move submissions already waiting with managers onto the new route
        const yes = await confirmDialog(
          `${n} submission${n === 1 ? '' : 's'} still waiting`,
          `Move ${n === 1 ? 'it' : 'them'} onto “${r.data.review_route?.name}” now? New submissions follow the new route either way.`,
          `Move ${n}`,
        );
        if (yes) {
          try {
            const m = await api.post(`/forms/${formId}/route/apply-pending`, {});
            showAlert('Moved', `${m.data.moved} submission${m.data.moved === 1 ? '' : 's'} now follow “${m.data.route}”.`);
          } catch (e: any) { showAlert('Could not move', e?.response?.data?.detail || 'Try again'); }
        }
      }
    } catch (e: any) { Alert.alert('Could not change route', e?.response?.data?.detail || 'Try again'); }
  };

  useEffect(() => {
    if (formId) {
      loadForm();
    } else {
      setLoading(false);
    }
  }, [formId]);

  const loadForm = async () => {
    try {
      const response = await api.get(`/forms/${formId}`);
      setForm(response.data);
      
      // Check if form has responses (to disable editing)
      if (response.data?.status === 'published') {
        try {
          const responsesRes = await api.get(`/responses/form/${formId}`);
          setHasResponses((responsesRes.data || []).length > 0);
        } catch (e) {
          setHasResponses(false);
        }
      }
    } catch (error) {
      console.error('Failed to load form:', error);
      Alert.alert('Error', 'Failed to load form details');
    } finally {
      setLoading(false);
    }
  };

  const [hasResponses, setHasResponses] = useState(false);
  // pt.483 — recall from detail
  const [recalling, setRecalling] = useState(false);
  const canRecall = ['hr', 'superadmin', 'coo', 'chairman'].includes(user?.role || '') || user?.employee_id === '007';
  
  // Can edit only if: user has permission AND form is NOT published with responses
  const canEdit = ['hr', 'superadmin', 'coo', 'chairman'].includes(user?.role || '') && 
                  !(form?.status === 'published' && hasResponses);

  const getQuestionTypeIcon = (type: string) => {
    switch (type) {
      case 'multiple_choice': return 'radio-button-on-outline';
      case 'checkbox': return 'checkbox-outline';
      case 'text': return 'text-outline';
      case 'rating': return 'star-outline';
      case 'scale': return 'options-outline';
      default: return 'help-circle-outline';
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 50 }} />
      </SafeAreaView>
    );
  }

  if (!form) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Form Not Found</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.emptyState}>
          <Ionicons name="document-outline" size={64} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>Form not found or has been deleted</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Form Details</Text>
        {canEdit && (
          <TouchableOpacity 
            onPress={() => router.push(`/hr/edit-form?form_id=${formId}`)}
            style={styles.editButton}
          >
            <Ionicons name="create-outline" size={24} color={Colors.primary} />
          </TouchableOpacity>
        )}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Form Info Card */}
        <View style={styles.formCard}>
          <View style={styles.formHeader}>
            <Text style={styles.formTitle}>{form.title}</Text>
            <View style={[styles.statusBadge, {
              backgroundColor: form.status === 'published' ? Colors.success + '20' : 
                             form.status === 'draft' ? Colors.warning + '20' : Colors.info + '20'
            }]}>
              <Text style={[styles.statusText, {
                color: form.status === 'published' ? Colors.success : 
                       form.status === 'draft' ? Colors.warning : Colors.info
              }]}>
                {form.status.toUpperCase()}
              </Text>
            </View>
          </View>
          <Text style={styles.formDescription}>{form.description || 'No description'}</Text>
          <View style={styles.formMeta}>
            <View style={styles.metaItem}>
              <Ionicons name="list-outline" size={16} color={Colors.textSecondary} />
              <Text style={styles.metaText}>{form.form_type}</Text>
            </View>
            <View style={styles.metaItem}>
              <Ionicons name="help-circle-outline" size={16} color={Colors.textSecondary} />
              <Text style={styles.metaText}>{form.questions?.length || 0} Questions</Text>
            </View>
          </View>
          {/* pt.483 — recall straight from the detail screen */}
          {form.status === 'published' && canRecall && (
            <TouchableOpacity style={{ marginTop: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: '#7C3AED', borderRadius: 10, paddingVertical: 11 }}
              onPress={() => setRecalling(true)} testID="form-detail-recall-btn">
              <Ionicons name="arrow-undo-outline" size={16} color="#fff" />
              <Text style={{ color: '#fff', fontWeight: '700', fontSize: 14 }}>Recall form</Text>
            </TouchableOpacity>
          )}
          {form.status === 'recalled' && (
            <View style={{ marginTop: 12, backgroundColor: '#F3E8FF', borderRadius: 10, padding: 10 }} testID="form-detail-recalled-box">
              <Text style={{ fontSize: 12, color: '#5B21B6', fontWeight: '600' }}>
                Recalled{(form as any).recalled_by_name ? ` by ${(form as any).recalled_by_name}` : ''}
                {(form as any).recall_mode === 'keep' ? ' · submissions kept (wording-only edits)' : (form as any).recall_mode === 'reopen' ? ' · submissions reopened for re-editing' : (form as any).recall_mode === 'reset' ? ' · started fresh' : ''}
                {(form as any).recall_reason ? ` — ${(form as any).recall_reason}` : ''}
              </Text>
              <Text style={{ fontSize: 12, color: '#6D28D9', marginTop: 4 }}>Next: Edit → Resubmit → COO approves → Publish again (from All Forms).</Text>
            </View>
          )}
          {/* pt.479 — review route */}
          <View style={{ marginTop: 12, backgroundColor: '#F8FAFC', borderRadius: 10, padding: 10 }} testID="form-route-box">
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <Ionicons name="git-branch-outline" size={16} color={Colors.primary} />
              <Text style={{ fontSize: 12, fontWeight: '700', color: Colors.textSecondary, flex: 1 }}>REVIEW ROUTE</Text>
              {canReroute && (
                <TouchableOpacity onPress={() => setChangingRoute(!changingRoute)} testID="form-route-change">
                  <Text style={{ color: Colors.primary, fontWeight: '700', fontSize: 12 }}>{changingRoute ? 'Cancel' : 'Change'}</Text>
                </TouchableOpacity>
              )}
            </View>
            <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginTop: 4 }} testID="form-route-summary">
              {form.review_route ? form.review_route.summary : 'Legacy: Manager → Director (role-based)'}
            </Text>
            {changingRoute && <RoutePicker value={form.review_route?.steps?.length ? (form.review_route as any).route_id || 'direct' : 'direct'} onChange={applyRoute} />}
          </View>
        </View>

        {/* Questions List */}
        <View style={styles.questionsSection}>
          <Text style={styles.sectionTitle}>Questions</Text>
          
          {(!form.questions || form.questions.length === 0) ? (
            <View style={styles.noQuestions}>
              <Ionicons name="help-circle-outline" size={40} color={Colors.textDisabled} />
              <Text style={styles.noQuestionsText}>No questions added yet</Text>
              {canEdit && (
                <TouchableOpacity 
                  style={styles.addQuestionsBtn}
                  onPress={() => router.push(`/hr/edit-form?form_id=${formId}`)}
                >
                  <Text style={styles.addQuestionsBtnText}>Add Questions</Text>
                </TouchableOpacity>
              )}
            </View>
          ) : (
            form.questions.map((question, index) => (
              <View key={question.id || index} style={styles.questionCard}>
                <View style={styles.questionHeader}>
                  <View style={styles.questionNumber}>
                    <Text style={styles.questionNumberText}>{index + 1}</Text>
                  </View>
                  <View style={styles.questionType}>
                    <Ionicons 
                      name={getQuestionTypeIcon(question.question_type) as any} 
                      size={16} 
                      color={Colors.primary} 
                    />
                    <Text style={styles.questionTypeText}>
                      {question.question_type.replace('_', ' ')}
                    </Text>
                  </View>
                  {question.required && (
                    <Text style={styles.requiredBadge}>Required</Text>
                  )}
                </View>
                <Text style={styles.questionText}>{question.question_text}</Text>
                {question.options && question.options.length > 0 && (
                  <View style={styles.optionsList}>
                    {question.options.map((opt, optIndex) => (
                      <View key={optIndex} style={styles.optionItem}>
                        <Ionicons 
                          name={question.question_type === 'checkbox' ? 'square-outline' : 'ellipse-outline'} 
                          size={14} 
                          color={Colors.textSecondary} 
                        />
                        <Text style={styles.optionText}>{opt}</Text>
                      </View>
                    ))}
                  </View>
                )}
                {question.category && (
                  <Text style={styles.categoryTag}>Category: {question.category}</Text>
                )}
              </View>
            ))
          )}
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
      {recalling && form && (
        <RecallFormSheet form={form} actorId={user?.employee_id || ''} onClose={() => setRecalling(false)} onDone={(res) => {
          setRecalling(false);
          const n = res?.notify || {};
          showAlert(res?.message || 'Form recalled', `Telling ${n.not_filled || 0} not filled, ${n.submitted || 0} submitted and ${n.approvers || 0} approver(s).`);
          loadForm();
        }} />
      )}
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
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  editButton: {
    padding: 8,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 12,
  },
  formTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    flex: 1,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
    marginLeft: 8,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  formMeta: {
    flexDirection: 'row',
    gap: 16,
  },
  metaItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  metaText: {
    fontSize: 13,
    color: Colors.textSecondary,
    textTransform: 'capitalize',
  },
  questionsSection: {
    flex: 1,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  noQuestions: {
    alignItems: 'center',
    paddingVertical: 40,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  noQuestionsText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  addQuestionsBtn: {
    marginTop: 16,
    paddingHorizontal: 20,
    paddingVertical: 10,
    backgroundColor: Colors.primary,
    borderRadius: 8,
  },
  addQuestionsBtnText: {
    color: '#fff',
    fontWeight: '600',
  },
  questionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  questionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 10,
    gap: 8,
  },
  questionNumber: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  questionNumberText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#fff',
  },
  questionType: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.primary + '15',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  questionTypeText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
    textTransform: 'capitalize',
  },
  requiredBadge: {
    fontSize: 10,
    color: Colors.error,
    fontWeight: '600',
    marginLeft: 'auto',
  },
  questionText: {
    fontSize: 14,
    color: Colors.textPrimary,
    fontWeight: '500',
    lineHeight: 20,
  },
  optionsList: {
    marginTop: 10,
    gap: 6,
  },
  optionItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  optionText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  categoryTag: {
    fontSize: 11,
    color: Colors.textDisabled,
    marginTop: 10,
    fontStyle: 'italic',
  },
  emptyState: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
    textAlign: 'center',
  },
});
