import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Platform,
  KeyboardAvoidingView,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../store/authStore';
import { useRouter, useLocalSearchParams, useNavigation } from 'expo-router';
import { Colors } from '../constants/Colors';
import { api } from '../services/api';
import { formatDateDDMMYYYY } from '../utils/dateFormat';

import { BackButton } from '../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

export default function FillForm() {
  const router = useRouter();
  const navigation = useNavigation();
  const params = useLocalSearchParams();
  const user = useAuthStore((state) => state.user);
  
  // Consistent back navigation - always go to assessments tab
  const handleBack = () => {
    router.replace('/(tabs)/assessments');
  };
  
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState<any>(null);
  const [questions, setQuestions] = useState<any[]>([]);
  const [answers, setAnswers] = useState<Record<string, any>>({});
  const [comments, setComments] = useState('');
  const [message, setMessage] = useState<{ type: 'success' | 'error' | 'warning'; text: string } | null>(null);
  const [nextApprover, setNextApprover] = useState<any>(null);

  const formId = (params.formId || params.form_id) as string;
  const assignmentId = (params.assignmentId || params.assignment_id) as string;
  const responseId = (params.responseId || params.response_id) as string;
  
  const [existingResponse, setExistingResponse] = useState<any>(null);
  const [alreadySubmitted, setAlreadySubmitted] = useState(false);

  // Platform-safe alert helper that doesn't block
  const showMessage = (type: 'success' | 'error' | 'warning', text: string, autoHide: boolean = true) => {
    console.log(`[FillForm] ${type.toUpperCase()}: ${text}`);
    setMessage({ type, text });
    if (autoHide) {
      setTimeout(() => setMessage(null), 4000);
    }
  };

  useEffect(() => {
    // Only load form when user is authenticated
    if (user?.employee_id) {
      loadForm();
    }
  }, [formId, user?.employee_id]);

  const loadForm = async () => {
    if (!formId) {
      console.error('[FillForm] No formId provided');
      setLoading(false);
      return;
    }
    
    try {
      console.log('[FillForm] Loading form:', formId);
      // Get form details
      const formResponse = await api.get(`/forms/${formId}`);
      setForm(formResponse.data);

      // Get questions for this form
      const questionsResponse = await api.get(`/forms/${formId}/questions`);
      console.log('[FillForm] Questions loaded:', questionsResponse.data?.length || 0);
      setQuestions(questionsResponse.data || []);

      // Check if user has already submitted this form
      if (user?.employee_id) {
        try {
          console.log('[FillForm] Checking if user has submitted this form...', user.employee_id, user.role);
          const myFormsRes = await api.get(`/responses/my-forms?employee_id=${user.employee_id}&role=${user.role}`);
          console.log('[FillForm] My forms response:', myFormsRes.data?.length, 'forms');
          const existingForm = (myFormsRes.data || []).find((f: any) => 
            f.form?.form_id === formId && f.has_responded
          );
          
          if (existingForm) {
            console.log('[FillForm] User already submitted this form, status:', existingForm.response_status);
            setAlreadySubmitted(true);
            setExistingResponse({
              status: existingForm.response_status,
              submitted_at: existingForm.submitted_at,
              response_id: existingForm.response_id
            });
            showMessage('warning', 'You have already submitted this form', false);
          } else {
            console.log('[FillForm] User has NOT submitted this form yet');
          }
        } catch (e) {
          console.log('[FillForm] Could not check existing submissions:', e);
        }
      } else {
        console.log('[FillForm] No user logged in, skipping submission check');
      }

      // Initialize answers
      const initialAnswers: Record<string, any> = {};
      (questionsResponse.data || []).forEach((q: any) => {
        if (q.question_type === 'scoring') {
          initialAnswers[q.question_id] = '';
        } else if (q.question_type === 'rating') {
          initialAnswers[q.question_id] = 0;
        } else {
          initialAnswers[q.question_id] = '';
        }
      });
      setAnswers(initialAnswers);

      // Load next approver (pt.479 — routed forms name step 1's approver instead of the role chain)
      try {
        const routed = await api.get(`/forms/${formId}/next-approver/${user?.employee_id}`);
        if (routed.data?.routed) {
          setNextApprover({ name: routed.data.name, role: routed.data.role });
        } else {
          const approverRes = await api.get(`/next-approver/${user?.employee_id}`);
          setNextApprover(approverRes.data);
        }
      } catch (e) {}

    } catch (error: any) {
      console.error('[FillForm] Error loading form:', error);
      showMessage('error', error?.message || 'Failed to load form');
    } finally {
      setLoading(false);
    }
  };

  const handleAnswerChange = (questionId: string, value: any) => {
    setAnswers(prev => ({
      ...prev,
      [questionId]: value
    }));
  };

  const calculateTotalScore = () => {
    let total = 0;
    questions.forEach(q => {
      const maxMarks = q.max_marks || 10;
      if (q.question_type === 'scoring') {
        // Scoring: employee enters achievement %, score = (achievement/100) * max_marks
        const achievement = parseFloat(answers[q.question_id]) || 0;
        total += Math.min((achievement / 100) * maxMarks, maxMarks);
      } else if (q.question_type === 'rating') {
        // Rating: star/5 = percentage, score = (star/scale) * max_marks
        const starValue = parseFloat(answers[q.question_id]) || 0;
        const scale = q.rating_scale || 5;
        total += (starValue / scale) * maxMarks;
      } else if (q.question_type === 'multiple_choice') {
        const maxMarks = q.max_marks || 10;
        const step = maxMarks / 5;
        const marksMap: Record<string, number> = {
          'Excellent': maxMarks,
          'Very Good': Math.round((maxMarks - step) * 10) / 10,
          'Good': Math.round((maxMarks - step * 2) * 10) / 10,
          'Average': Math.round((maxMarks - step * 3) * 10) / 10,
          'Poor': Math.round(step * 10) / 10,
        };
        total += marksMap[answers[q.question_id]] || 0;
      } else if (q.question_type === 'custom_choice') {
        const opt = (q.custom_options || []).find((o: any) => o.label === answers[q.question_id]);
        const pct = opt ? (parseFloat(opt.marks) || 0) : 0;
        total += (pct / 100) * maxMarks;
      }
    });
    return Math.round(total * 10) / 10;
  };

  const handleSubmit = async () => {
    console.log('[FillForm] handleSubmit called');
    console.log('[FillForm] Questions count:', questions.length);
    console.log('[FillForm] Answers:', JSON.stringify(answers));
    
    // Validate all required questions are answered
    const unanswered = questions.filter(q => {
      const answer = answers[q.question_id];
      if (q.question_type === 'scoring') {
        return !answer || answer === '' || answer === 0;
      }
      if (q.question_type === 'rating' || q.question_type === 'number') {
        return !answer || answer === 0;
      }
      return !answer || answer.toString().trim() === '';
    });

    if (unanswered.length > 0) {
      console.log('[FillForm] Unanswered questions:', unanswered.length);
      showMessage('warning', `Please answer all questions before submitting. (${unanswered.length} remaining)`);
      return;
    }

    // Submit directly without confirmation dialog (mobile Alert.alert was causing issues)
    console.log('[FillForm] All validations passed, calling submitForm...');
    await submitForm();
  };

  const submitForm = async () => {
    console.log('[FillForm] submitForm started');
    setSubmitting(true);
    try {
      // Determine next reviewer based on user role (staff = employee, cluster/zonal_director = director)
      const userRole = user?.role === 'staff' ? 'employee' : 
                       (user?.role === 'cluster_director' || user?.role === 'zonal_director') ? 'director' : user?.role;
      let nextStatus = 'pending_manager_review';
      
      if (userRole === 'manager') {
        nextStatus = 'pending_director_review';
      } else if (userRole === 'director') {
        nextStatus = 'pending_coo_review';
      } else if (userRole === 'hod') {
        nextStatus = 'pending_coo_review';
      } else if (userRole === 'coo') {
        nextStatus = 'pending_chairman_review';
      }

      const responseData = {
        form_id: formId,
        assignment_id: assignmentId,
        employee_id: user?.employee_id,
        responder_role: 'employee',
        answers: Object.entries(answers).map(([questionId, value]) => ({
          question_id: questionId,
          value: value
        })),
        comments: comments,
        total_score: calculateTotalScore(),
        status: nextStatus,
        submitted_at: new Date().toISOString()
      };

      console.log('[FillForm] Submitting response data:', JSON.stringify(responseData));
      const result = await api.post('/responses', responseData);
      console.log('[FillForm] Submission successful:', result.data);
      
      // Update local state to show submitted status immediately
      setAlreadySubmitted(true);
      setExistingResponse({
        status: nextStatus,
        submitted_at: new Date().toISOString(),
        response_id: result.data?.response_id
      });
      
      // Show success message and navigate back with refresh
      showMessage('success', 'Assessment submitted successfully!', false);
      setTimeout(() => {
        // Navigate to HR Hub with refresh param to force data reload
        router.replace('/modules/hr-hub?refresh=' + Date.now());
      }, 1500);
    } catch (error: any) {
      console.error('[FillForm] Error submitting form:', error);
      console.error('[FillForm] Error details:', error?.response?.data);
      showMessage('error', error.response?.data?.detail || error.message || 'Failed to submit assessment');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.gold} />
          <Text style={styles.loadingText}>Loading form...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!form) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.errorContainer}>
          <Ionicons name="warning-outline" size={24} color={Colors.error} />
          <Text style={styles.errorText}>Form not found</Text>
          <TouchableOpacity style={styles.backBtn} onPress={handleBack}>
            <Text style={styles.backBtnText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // Show progress view for already submitted forms
  if (alreadySubmitted && existingResponse) {
    const getProgressSteps = () => {
      const status = existingResponse.status;
      const steps = [
        { label: 'Submitted', completed: true, icon: '✓' },
        { label: 'Manager Review', completed: status !== 'pending_manager_review' && status !== 'pending', icon: status === 'pending_manager_review' ? '⏳' : '✓' },
        { label: 'Director Review', completed: status === 'pending_coo_review' || status === 'approved', icon: status === 'pending_director_review' ? '⏳' : (status === 'pending_coo_review' || status === 'approved' ? '✓' : '○') },
        { label: 'Final Approval', completed: status === 'approved', icon: status === 'approved' ? '✓' : (status === 'pending_coo_review' ? '⏳' : '○') },
      ];
      return steps;
    };

    const getStatusMessage = () => {
      switch (existingResponse.status) {
        case 'pending_manager_review': return 'Your assessment is being reviewed by your Manager';
        case 'pending_director_review': return 'Your assessment is being reviewed by the Director';
        case 'pending_coo_review': return 'Your assessment is awaiting final COO approval';
        case 'approved': return 'Your assessment has been approved!';
        default: return 'Your assessment is in progress';
      }
    };

    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton onPress={handleBack} />
          <View style={styles.headerInfo}>
            <Text style={styles.headerTitle} numberOfLines={1}>{form.title}</Text>
            <Text style={styles.headerSubtitle}>Assessment Progress</Text>
          </View>
        </View>

        <ScrollView style={{ flex: 1, padding: 16 }}>
          {/* Status Card */}
          <View style={{ backgroundColor: existingResponse.status === 'approved' ? '#D1FAE5' : '#FEF3C7', padding: 20, borderRadius: 12, marginBottom: 24 }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: existingResponse.status === 'approved' ? '#10B981' : '#F59E0B', marginBottom: 8 }}>
              {existingResponse.status === 'approved' ? '✓ Assessment Completed' : '⏳ Assessment In Progress'}
            </Text>
            <Text style={{ fontSize: 14, color: '#666', lineHeight: 20 }}>
              {getStatusMessage()}
            </Text>
          </View>

          {/* Progress Steps */}
          <Text style={{ fontSize: 16, fontWeight: '600', marginBottom: 16, color: Colors.textPrimary }}>Progress Timeline</Text>
          <View style={{ backgroundColor: Colors.white, borderRadius: 12, padding: 16 }}>
            {getProgressSteps().map((step, index) => (
              <View key={index} style={{ flexDirection: 'row', alignItems: 'center', marginBottom: index < 3 ? 20 : 0 }}>
                <View style={{ 
                  width: 32, height: 32, borderRadius: 16, 
                  backgroundColor: step.completed ? '#10B981' : (step.icon === '⏳' ? '#F59E0B' : '#E5E7EB'),
                  justifyContent: 'center', alignItems: 'center', marginRight: 12
                }}>
                  <Text style={{ color: Colors.white, fontWeight: '700' }}>{step.icon}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={{ fontSize: 14, fontWeight: '600', color: step.completed ? '#10B981' : (step.icon === '⏳' ? '#F59E0B' : '#9CA3AF') }}>
                    {step.label}
                  </Text>
                </View>
                {index < 3 && (
                  <View style={{ position: 'absolute', left: 15, top: 32, width: 2, height: 20, backgroundColor: step.completed ? '#10B981' : '#E5E7EB' }} />
                )}
              </View>
            ))}
          </View>

          {/* Info */}
          <View style={{ marginTop: 24, padding: 16, backgroundColor: '#F3F4F6', borderRadius: 8 }}>
            <Text style={{ fontSize: 12, color: '#6B7280', textAlign: 'center' }}>
              You have already submitted this form. You cannot submit again.
            </Text>
          </View>

          <View style={{ height: 40 }} />
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView 
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={{ flex: 1 }}
      >
        {/* Header */}
        <View style={styles.header}>
          <BackButton onPress={handleBack} />
          <View style={styles.headerInfo}>
            <Text style={styles.headerTitle} numberOfLines={1}>{form.title}</Text>
            <Text style={styles.headerSubtitle}>Fill your assessment</Text>
          </View>
        </View>

        {/* Message Banner */}
        {!!message && (
          <View style={[
            styles.messageBanner,
            message.type === 'success' && styles.successBanner,
            message.type === 'error' && styles.errorBanner,
            message.type === 'warning' && styles.warningBanner,
          ]}>
            <Text style={{ fontSize: 20, color: message.type === 'success' ? Colors.success : message.type === 'warning' ? '#F57C00' : Colors.error }}>•</Text>
            <Text style={[
              styles.messageText,
              message.type === 'success' && styles.successText,
              message.type === 'error' && styles.errorText,
              message.type === 'warning' && styles.warningText,
            ]}>
              {message.text}
            </Text>
          </View>
        )}

        <ScrollView style={styles.scrollView} showsVerticalScrollIndicator={false}>
          {/* Form Info Card */}
          <View style={styles.infoCard}>
            <Text style={styles.formDescription}>{form.description || 'Complete this assessment form'}</Text>
            <View style={styles.infoRow}>
              <Ionicons name="person-outline" size={16} color={Colors.textSecondary} />
              <Text style={styles.infoText}>{user?.name} ({user?.employee_id})</Text>
            </View>
          </View>

          {/* Questions */}
          {questions.length === 0 ? (
            <View style={styles.noQuestions}>
              <Ionicons name="help-circle-outline" size={24} color={Colors.textSecondary} />
              <Text style={styles.noQuestionsText}>No questions in this form</Text>
            </View>
          ) : (
            questions.map((question, index) => (
              <View key={question.question_id} style={styles.questionCard}>
                <View style={styles.questionHeader}>
                  <Text style={styles.questionNumber}>Q{index + 1}</Text>
                  <View style={styles.maxMarks}>
                    <Text style={styles.maxMarksText}>Max: {question.max_marks || 10}</Text>
                  </View>
                </View>
                <Text style={styles.questionText}>{question.question_text}</Text>
                {!!question.question_category && (
                  <Text style={{ fontSize: 11, color: question.question_category === 'quantitative' ? '#2196F3' : '#9C27B0', marginBottom: 8, fontWeight: '600' }}>
                    {question.question_category === 'quantitative' ? 'Quantitative (Measurable)' : 'Qualitative (Non-measurable)'}
                  </Text>
                )}
                
                {/* SCORING type - Employee enters achievement % */}
                {question.question_type === 'scoring' ? (
                  <View>
                    <Text style={styles.scoringLabel}>Enter your achievement %</Text>
                    <View style={styles.scoringInputRow}>
                      <TextInput
                        style={styles.scoringInput}
                        value={answers[question.question_id]?.toString() || ''}
                        onChangeText={(text) => {
                          const num = parseFloat(text) || 0;
                          handleAnswerChange(question.question_id, Math.min(Math.max(num, 0), 200));
                        }}
                        keyboardType="decimal-pad"
                        placeholder="e.g., 80"
                        placeholderTextColor={Colors.textDisabled}
                      />
                      <Text style={styles.scoringPercent}>%</Text>
                    </View>
                    {answers[question.question_id] ? (
                      <View style={styles.scoringResult}>
                        <Text style={styles.scoringResultText}>
                          {answers[question.question_id]}% achievement = {Math.min((parseFloat(answers[question.question_id]) / 100) * (question.max_marks || 10), question.max_marks || 10).toFixed(1)} / {question.max_marks || 10} marks
                          {parseFloat(answers[question.question_id]) > 100 ? ' (capped at max)' : ''}
                        </Text>
                      </View>
                    ) : null}
                  </View>
                ) : question.question_type === 'rating' ? (
                  /* RATING type - Star rating */
                  <View>
                    <Text style={styles.scoringLabel}>Tap to rate</Text>
                    <View style={styles.starRow}>
                      {Array.from({ length: question.rating_scale || 5 }, (_, i) => i + 1).map(star => (
                        <TouchableOpacity
                          key={star}
                          onPress={() => handleAnswerChange(question.question_id, star)}
                          style={styles.starBtn}
                        >
                          <Text style={{ fontSize: 26, color: star <= (answers[question.question_id] || 0) ? '#FFD700' : '#DDD' }}>
                            {star <= (answers[question.question_id] || 0) ? '\u2605' : '\u2606'}
                          </Text>
                        </TouchableOpacity>
                      ))}
                      <Text style={styles.starValue}>{answers[question.question_id] || 0} / {question.rating_scale || 5}</Text>
                    </View>
                    {answers[question.question_id] > 0 && (
                      <View style={styles.scoringResult}>
                        <Text style={styles.scoringResultText}>
                          {answers[question.question_id]}/{question.rating_scale || 5} = {(((answers[question.question_id] || 0) / (question.rating_scale || 5)) * (question.max_marks || 10)).toFixed(1)} / {question.max_marks || 10} marks
                        </Text>
                      </View>
                    )}
                  </View>
                ) : question.question_type === 'multiple_choice' ? (
                  /* CHOICE type - Excellent=max, VeryGood=max-step, Good, Average, Poor */
                  <View>
                    <Text style={styles.scoringLabel}>Select your rating</Text>
                    {(() => {
                      const maxMarks = question.max_marks || 10;
                      const step = maxMarks / 5;
                      const options = [
                        { label: 'Excellent', marks: maxMarks },
                        { label: 'Very Good', marks: Math.round((maxMarks - step) * 10) / 10 },
                        { label: 'Good', marks: Math.round((maxMarks - step * 2) * 10) / 10 },
                        { label: 'Average', marks: Math.round((maxMarks - step * 3) * 10) / 10 },
                        { label: 'Poor', marks: Math.round(step * 10) / 10 },
                      ];
                      return options.map(opt => {
                        const isSelected = answers[question.question_id] === opt.label;
                        return (
                          <TouchableOpacity
                            key={opt.label}
                            style={[styles.choiceOption, isSelected && styles.choiceSelected]}
                            onPress={() => handleAnswerChange(question.question_id, opt.label)}
                          >
                            <View style={[styles.choiceRadio, isSelected && styles.choiceRadioSelected]} />
                            <Text style={[styles.choiceLabel, isSelected && styles.choiceLabelSelected]}>{opt.label}</Text>
                            <Text style={[styles.choiceMarks, isSelected && styles.choiceLabelSelected]}>{opt.marks} marks</Text>
                          </TouchableOpacity>
                        );
                      });
                    })()}
                    {!!answers[question.question_id] && (
                      <View style={styles.scoringResult}>
                        <Text style={styles.scoringResultText}>
                          {answers[question.question_id]} = {(() => {
                            const maxMarks = question.max_marks || 10;
                            const step = maxMarks / 5;
                            const marksMap: Record<string, number> = {Excellent:maxMarks,'Very Good':Math.round((maxMarks-step)*10)/10,Good:Math.round((maxMarks-step*2)*10)/10,Average:Math.round((maxMarks-step*3)*10)/10,Poor:Math.round(step*10)/10};
                            return marksMap[answers[question.question_id] as string] || 0;
                          })()} / {question.max_marks || 10} marks
                        </Text>
                      </View>
                    )}
                  </View>
                ) : question.question_type === 'custom_choice' ? (
                  /* CUSTOM CHOICE - HR defined options with marks */
                  <View>
                    <Text style={styles.scoringLabel}>Select an option</Text>
                    {(question.custom_options || []).map((opt: any) => {
                      const isSelected = answers[question.question_id] === opt.label;
                      return (
                        <TouchableOpacity
                          key={opt.label}
                          style={[styles.choiceOption, isSelected && styles.choiceSelected]}
                          onPress={() => handleAnswerChange(question.question_id, opt.label)}
                        >
                          <View style={[styles.choiceRadio, isSelected && styles.choiceRadioSelected]} />
                          <Text style={[styles.choiceLabel, isSelected && styles.choiceLabelSelected]}>{opt.label}</Text>
                          <Text style={[styles.choiceMarks, isSelected && styles.choiceLabelSelected]}>{((parseFloat(opt.marks)||0)/100*(question.max_marks||10)).toFixed(1)} ({opt.marks}%)</Text>
                        </TouchableOpacity>
                      );
                    })}
                    {!!answers[question.question_id] && (
                      <View style={styles.scoringResult}>
                        <Text style={styles.scoringResultText}>
                          {answers[question.question_id]} ({(question.custom_options || []).find((o: any) => o.label === answers[question.question_id])?.marks || 0}%) = {((parseFloat((question.custom_options || []).find((o: any) => o.label === answers[question.question_id])?.marks || '0') / 100) * (question.max_marks || 10)).toFixed(1)} / {question.max_marks || 10} marks
                        </Text>
                      </View>
                    )}
                  </View>
                ) : (
                  /* TEXT type */
                  <TextInput
                    style={styles.textInput}
                    value={answers[question.question_id] || ''}
                    onChangeText={(text) => handleAnswerChange(question.question_id, text)}
                    placeholder="Enter your answer..."
                    placeholderTextColor={Colors.textSecondary}
                    multiline
                    numberOfLines={3}
                  />
                )}
              </View>
            ))
          )}

          {/* Comments Section */}
          <View style={styles.commentsSection}>
            <Text style={styles.sectionTitle}>Additional Comments (Optional)</Text>
            <TextInput
              style={styles.commentsInput}
              value={comments}
              onChangeText={setComments}
              placeholder="Add any notes or comments about your performance..."
              placeholderTextColor={Colors.textSecondary}
              multiline
              numberOfLines={4}
            />
          </View>

          {/* Total Score Preview */}
          <View style={styles.totalCard}>
            <Text style={styles.totalLabel}>YOUR TOTAL SCORE</Text>
            <Text style={styles.totalValue}>{calculateTotalScore()}</Text>
          </View>

          {/* Next Approver Info */}
          {nextApprover && (
            <View style={styles.nextApproverCard}>
              <Text style={styles.nextApproverLabel}>Next Approval By:</Text>
              <Text style={styles.nextApproverName}>{nextApprover.name} ({nextApprover.role})</Text>
            </View>
          )}

          {/* Submit Button */}
          <TouchableOpacity 
            style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
            onPress={handleSubmit}
            disabled={submitting}
          >
            {submitting ? (
              <ActivityIndicator color={Colors.background} />
            ) : (
              <>
                <Ionicons name="share-outline" size={20} color={Colors.background} />
                <Text style={styles.submitButtonText}>Submit for Review</Text>
              </>
            )}
          </TouchableOpacity>

          <View style={{ height: 40 }} />
        </ScrollView>
      </KeyboardAvoidingView>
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    color: Colors.textSecondary,
    marginTop: 12,
  },
  errorContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  errorText: {
    color: Colors.textPrimary,
    fontSize: 18,
    marginTop: 16,
  },
  backBtn: {
    marginTop: 16,
    paddingHorizontal: 24,
    paddingVertical: 12,
    backgroundColor: Colors.primary,
    borderRadius: 8,
  },
  backBtnText: {
    color: Colors.white,
    fontWeight: 'bold',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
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
  headerInfo: {
    flex: 1,
    marginLeft: 8,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.primary,
  },
  headerSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  scrollView: {
    flex: 1,
    paddingHorizontal: 16,
  },
  infoCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  infoRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  infoText: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
  noQuestions: {
    alignItems: 'center',
    paddingVertical: 48,
  },
  noQuestionsText: {
    color: Colors.textSecondary,
    marginTop: 12,
  },
  questionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  questionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  questionNumber: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.gold,
    backgroundColor: Colors.gold + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  maxMarks: {
    backgroundColor: Colors.info + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  maxMarksText: {
    fontSize: 12,
    color: Colors.info,
    fontWeight: '500',
  },
  questionText: {
    fontSize: 15,
    color: Colors.textPrimary,
    lineHeight: 22,
    marginBottom: 16,
  },
  ratingInput: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  numberInput: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.gold,
    width: 80,
    textAlign: 'center',
  },
  outOf: {
    fontSize: 18,
    color: Colors.textSecondary,
  },
  scoringLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 8,
    fontWeight: '600',
  },
  scoringInputRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  scoringInput: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderWidth: 2,
    borderColor: Colors.primary,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 22,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    textAlign: 'center',
    width: 120,
  },
  scoringPercent: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.primary,
  },
  scoringResult: {
    marginTop: 8,
    backgroundColor: '#E8F5E9',
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#4CAF50',
  },
  scoringResultText: {
    fontSize: 13,
    color: '#2E7D32',
    fontWeight: '600',
  },
  starRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
  },
  starBtn: {
    padding: 2,
  },
  starValue: {
    fontSize: 14,
    fontWeight: 'bold',
    color: Colors.primary,
    marginLeft: 8,
  },
  choiceOption: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 6,
    backgroundColor: Colors.cardBackground,
  },
  choiceSelected: {
    borderColor: Colors.primary,
    backgroundColor: Colors.primaryLight,
  },
  choiceRadio: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 2,
    borderColor: Colors.border,
    marginRight: 10,
  },
  choiceRadioSelected: {
    borderColor: Colors.primary,
    backgroundColor: Colors.primary,
  },
  choiceLabel: {
    flex: 1,
    fontSize: 14,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  choiceLabelSelected: {
    color: Colors.primary,
    fontWeight: '700',
  },
  choiceMarks: {
    fontSize: 12,
    color: Colors.textSecondary,
    fontWeight: '600',
  },
  nextApproverCard: {
    backgroundColor: '#E3F2FD',
    borderRadius: 10,
    padding: 14,
    marginTop: 16,
    borderWidth: 1,
    borderColor: '#BBDEFB',
    alignItems: 'center',
  },
  nextApproverLabel: {
    fontSize: 12,
    color: '#1565C0',
  },
  nextApproverName: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#0D47A1',
    marginTop: 4,
  },
  textInput: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    minHeight: 80,
    textAlignVertical: 'top',
  },
  commentsSection: {
    marginTop: 24,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  commentsInput: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    minHeight: 100,
    textAlignVertical: 'top',
  },
  totalCard: {
    backgroundColor: Colors.gold + '15',
    borderRadius: 12,
    padding: 20,
    marginTop: 24,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: Colors.gold,
  },
  totalLabel: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.textSecondary,
    letterSpacing: 1,
  },
  totalValue: {
    fontSize: 48,
    fontWeight: 'bold',
    color: Colors.gold,
    marginTop: 8,
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    backgroundColor: '#7A4069',
    borderRadius: 12,
    paddingVertical: 16,
    marginTop: 24,
  },
  submitButtonDisabled: {
    opacity: 0.7,
  },
  submitButtonText: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.background,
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
  warningBanner: {
    backgroundColor: '#FFF3E0',
    borderWidth: 1,
    borderColor: '#F57C00' + '50',
  },
  messageText: {
    flex: 1,
    fontSize: 14,
  },
  successText: {
    color: Colors.success,
  },
  warningText: {
    color: '#F57C00',
  },
});
