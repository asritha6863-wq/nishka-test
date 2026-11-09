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

import { BackButton } from '../components/BackButton';
import { RouteHistory } from '../components/forms/RouteHistory';
import { Ionicons } from '@expo/vector-icons';

export default function ReviewForm() {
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
  const [responseData, setResponseData] = useState<any>(null);
  const [form, setForm] = useState<any>(null);
  const [questions, setQuestions] = useState<any[]>([]);
  const [employeeInfo, setEmployeeInfo] = useState<any>(null);
  const [managerReview, setManagerReview] = useState<any>(null);
  const [directorReview, setDirectorReview] = useState<any>(null);
  const [nextApprover, setNextApprover] = useState<any>(null);
  const [reviewerAnswers, setReviewerAnswers] = useState<Record<string, any>>({});
  const [reviewerComments, setReviewerComments] = useState('');
  const [message, setMessage] = useState<{ type: 'success' | 'error' | 'warning'; text: string } | null>(null);

  const responseId = (params.response_id || params.responseId) as string;
  const employeeId = params.employeeId as string;

  // Platform-safe message helper
  const showMessage = (type: 'success' | 'error' | 'warning', text: string, autoHide: boolean = true) => {
    console.log(`[ReviewForm] ${type.toUpperCase()}: ${text}`);
    setMessage({ type, text });
    if (autoHide) {
      setTimeout(() => setMessage(null), 4000);
    }
  };

  useEffect(() => {
    loadReviewData();
  }, [responseId]);

  const loadReviewData = async () => {
    try {
      console.log('[ReviewForm] Loading review data for responseId:', responseId);
      // Get response details
      const responseRes = await api.get(`/responses/${responseId}`);
      console.log('[ReviewForm] Response data:', responseRes.data);
      
      // CHECK: If response is already approved/completed, block access
      const status = responseRes.data.status?.toLowerCase();
      if (status === 'approved' || status === 'completed') {
        showMessage('error', 'This assessment has already been approved and finalized.', false);
        setTimeout(() => router.replace('/(tabs)/assessments'), 2000);
        setLoading(false);
        return;
      }
      
      setResponseData(responseRes.data);

      // Get form details
      const formRes = await api.get(`/forms/${responseRes.data.form_id}`);
      setForm(formRes.data);

      // Get questions
      const questionsRes = await api.get(`/forms/${responseRes.data.form_id}/questions`);
      console.log('[ReviewForm] Questions:', questionsRes.data?.length);
      setQuestions(questionsRes.data || []);

      // Get employee info
      const employeeRes = await api.get(`/users/${employeeId || responseRes.data.employee_id}`);
      setEmployeeInfo(employeeRes.data);

      // Load previous reviews (manager review for director, etc.)
      let existingReviews: any[] = [];
      try {
        const reviewsRes = await api.get(`/responses/${responseId}/reviews`);
        existingReviews = reviewsRes.data || [];
        const mgrReview = existingReviews.find((r: any) => r.reviewer_role === 'manager');
        const dirReview = existingReviews.find((r: any) => r.reviewer_role === 'director');
        if (mgrReview) setManagerReview(mgrReview);
        if (dirReview) setDirectorReview(dirReview);
      } catch (e) {
        console.log('[ReviewForm] No previous reviews found');
      }
      
      // CHECK: If current user has already reviewed this response, block re-review
      const userRole = user?.role?.toLowerCase();
      const userAlreadyReviewed = existingReviews.some(
        (r: any) => r.reviewer_id === user?.employee_id || r.reviewer_role === userRole
      );
      if (userAlreadyReviewed) {
        showMessage('error', 'You have already reviewed this assessment.', false);
        setTimeout(() => router.replace('/(tabs)/assessments'), 2000);
        setLoading(false);
        return;
      }

      // Load next approver name
      try {
        const empId = employeeId || responseRes.data.employee_id;
        const empUser = await api.get(`/users/${empId}`);
        const approverRes = await api.get(`/next-approver/${user?.employee_id}`);
        setNextApprover(approverRes.data);
      } catch (e) {}

      // Initialize reviewer answers with employee's answers (except for text questions)
      const initialAnswers: Record<string, any> = {};
      const questionList = questionsRes.data || [];
      (responseRes.data.answers || []).forEach((a: any) => {
        // Find the question type
        const question = questionList.find((q: any) => q.question_id === a.question_id);
        // For text questions, don't pre-fill - reviewer needs to rate, not copy text
        if (question?.question_type === 'text') {
          initialAnswers[a.question_id] = ''; // Empty for reviewer to enter rating
        } else {
          // Handle both .value and .answer formats
          initialAnswers[a.question_id] = a.value !== undefined ? a.value : a.answer;
        }
      });
      setReviewerAnswers(initialAnswers);

    } catch (error: any) {
      console.error('[ReviewForm] Error loading review data:', error);
      showMessage('error', error?.message || 'Failed to load review data');
    } finally {
      setLoading(false);
    }
  };

  const handleReviewerAnswerChange = (questionId: string, value: any) => {
    setReviewerAnswers(prev => ({
      ...prev,
      [questionId]: value
    }));
  };

  const calculateTotalScore = () => {
    let total = 0;
    questions.forEach(q => {
      const maxMarks = q.max_marks || 10;
      if (q.question_type === 'scoring') {
        const achievement = parseFloat(reviewerAnswers[q.question_id]) || 0;
        total += Math.min((achievement / 100) * maxMarks, maxMarks);
      } else if (q.question_type === 'rating') {
        const starValue = parseFloat(reviewerAnswers[q.question_id]) || 0;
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
        total += marksMap[reviewerAnswers[q.question_id]] || 0;
      } else if (q.question_type === 'custom_choice') {
        const opt = (q.custom_options || []).find((o: any) => o.label === reviewerAnswers[q.question_id]);
        const pct = opt ? (parseFloat(opt.marks) || 0) : 0;
        total += (pct / 100) * maxMarks;
      } else if (q.question_type === 'text') {
        // Text questions: Reviewer rates the quality of text answer (0-100%)
        const rating = parseFloat(reviewerAnswers[q.question_id]) || 0;
        total += Math.min((rating / 100) * maxMarks, maxMarks);
      }
    });
    return Math.round(total * 10) / 10;
  };

  const getEmployeeAnswer = (questionId: string) => {
    const answer = responseData?.answers?.find((a: any) => a.question_id === questionId);
    // The answer could be stored as .value or .answer depending on submission format
    // Check both and return the first valid one
    const val = answer?.value !== undefined ? answer?.value : answer?.answer;
    return val !== undefined && val !== null ? val : '-';
  };

  const getNextStatus = () => {
    // Determine next status based on the assessed employee's custom reviewer chain
    // The backend determines the actual status, but we display to match expected flow
    const reviewerRole = user?.role;
    const currentReviewerId = user?.employee_id;

    // Check if employee has custom reviewers configured
    const reviewer1 = employeeInfo?.reviewer_1;
    const reviewer2 = employeeInfo?.reviewer_2;
    const reviewer3 = employeeInfo?.reviewer_3;

    // Custom reviewer workflow: match backend logic (lines 4985-4992 of server.py)
    if (reviewer1 || reviewer2 || reviewer3) {
      if (currentReviewerId === reviewer1 && reviewer2) {
        return 'pending_director_review';  // Go to reviewer_2
      } else if (currentReviewerId === reviewer2 && reviewer3) {
        return 'pending_coo_review';  // Go to reviewer_3
      } else {
        return 'approved';  // Final reviewer done
      }
    }

    // Default role-based workflow (when no custom reviewers)
    const assessedRole = employeeInfo?.role || 'employee';
    
    if (assessedRole === 'employee') {
      // Employee: manager -> director -> DONE
      if (reviewerRole === 'manager') {
        return 'pending_director_review';
      }
      return 'approved';
    } else if (assessedRole === 'manager') {
      // Manager: director -> coo -> DONE
      if (reviewerRole === 'director') {
        return 'pending_coo_review';
      }
      return 'approved';
    } else if (['director', 'hod', 'hr'].includes(assessedRole)) {
      // Director/HOD/HR: coo -> chairman -> DONE
      if (reviewerRole === 'coo') {
        return 'pending_chairman_review';
      }
      return 'approved';
    }
    
    return 'approved';
  };

  const getNextReviewerLabel = () => {
    const nextStatus = getNextStatus();
    switch (nextStatus) {
      case 'pending_director_review':
        return 'Retail Director';
      case 'pending_coo_review':
        return 'COO';
      case 'pending_chairman_review':
        return 'Chairman/MD';
      case 'approved':
        return 'Final Approval';
      default:
        return 'Next Reviewer';
    }
  };

  const handleSubmitReview = async () => {
    if (!reviewerComments.trim()) {
      showMessage('warning', 'Please add your review comments before submitting.');
      return;
    }

    // Submit directly without confirmation dialog (mobile Alert.alert was causing issues)
    console.log('[ReviewForm] Submitting review...');
    await submitReview();
  };

  const submitReview = async () => {
    setSubmitting(true);
    try {
      const nextStatus = getNextStatus();

      const reviewData = {
        response_id: responseId,
        reviewer_id: user?.employee_id,
        reviewer_role: user?.role,
        reviewer_answers: Object.entries(reviewerAnswers).map(([questionId, value]) => ({
          question_id: questionId,
          value: value
        })),
        reviewer_comments: reviewerComments,
        reviewer_total_score: calculateTotalScore(),
        next_status: nextStatus,
        reviewed_at: new Date().toISOString()
      };

      console.log('[ReviewForm] Review data:', JSON.stringify(reviewData));
      await api.post(`/responses/${responseId}/review`, reviewData);
      
      const successMsg = nextStatus === 'approved' 
        ? 'Assessment has been approved!' 
        : `Review submitted. Sent to ${getNextReviewerLabel()}.`;
      
      showMessage('success', successMsg, false);
      setTimeout(() => {
        router.replace('/(tabs)/assessments');
      }, 1500);
    } catch (error: any) {
      console.error('[ReviewForm] Error submitting review:', error);
      showMessage('error', error.response?.data?.detail || error.message || 'Failed to submit review');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading review...</Text>
        </View>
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
            <Text style={styles.headerTitle}>Review Assessment</Text>
            <Text style={styles.headerSubtitle}>{form?.title || 'Assessment Form'}</Text>
          </View>
        </View>

        {/* Message Banner */}
        {message && (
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
          {/* Employee Info Card */}
          <View style={styles.employeeCard}>
            <View style={styles.employeeAvatar}>
              <Text style={styles.avatarText}>
                {(employeeInfo?.name || 'U').charAt(0)}
              </Text>
            </View>
            <View style={styles.employeeDetails}>
              <Text style={styles.employeeName}>{employeeInfo?.name || 'Unknown'}</Text>
              <Text style={styles.employeeId}>{employeeInfo?.employee_id}</Text>
              <Text style={styles.employeeRole}>{employeeInfo?.role?.toUpperCase()} • {employeeInfo?.department || 'N/A'}</Text>
            </View>
          </View>

          {/* Legend */}
          <View style={styles.legend}>
            <View style={styles.legendItem}>
              <View style={[styles.legendDot, { backgroundColor: Colors.info }]} />
              <Text style={styles.legendText}>Employee</Text>
            </View>
            {managerReview && (
              <View style={styles.legendItem}>
                <View style={[styles.legendDot, { backgroundColor: Colors.warning }]} />
                <Text style={styles.legendText}>Manager</Text>
              </View>
            )}
            {directorReview && (
              <View style={styles.legendItem}>
                <View style={[styles.legendDot, { backgroundColor: '#2196F3' }]} />
                <Text style={styles.legendText}>Director</Text>
              </View>
            )}
            <View style={styles.legendItem}>
              <View style={[styles.legendDot, { backgroundColor: Colors.primary }]} />
              <Text style={styles.legendText}>Your Rating</Text>
            </View>
          </View>

          {/* Questions with Side-by-Side Ratings */}
          {questions.map((question, index) => {
            const mgrAnswer = managerReview?.reviewer_answers?.find((a: any) => a.question_id === question.question_id);
            return (
            <View key={question.question_id} style={styles.questionCard}>
              <View style={styles.questionHeader}>
                <Text style={styles.questionNumber}>Q{index + 1}</Text>
                <View style={styles.maxMarks}>
                  <Text style={styles.maxMarksText}>Max: {question.max_marks || 10}</Text>
                </View>
              </View>
              <Text style={styles.questionText}>{question.question_text}</Text>
              
              {(question.question_type === 'rating' || question.question_type === 'number' || question.question_type === 'scoring' || question.question_type === 'multiple_choice' || question.question_type === 'custom_choice') ? (
                question.question_type === 'custom_choice' || question.question_type === 'multiple_choice' ? (
                  /* VERTICAL LAYOUT for custom_choice/multiple_choice - prevents text overflow */
                  <View style={{ gap: 12 }}>
                    {/* Employee's Answer */}
                    <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.primary + '15', borderRadius: 8, padding: 10 }}>
                      <Text style={{ fontSize: 12, color: Colors.textSecondary, width: 70 }}>Employee:</Text>
                      <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.primary, flex: 1 }}>{getEmployeeAnswer(question.question_id)}</Text>
                    </View>
                    
                    {/* Manager's Answer */}
                    {managerReview && (
                      <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.warning + '15', borderRadius: 8, padding: 10 }}>
                        <Text style={{ fontSize: 12, color: Colors.textSecondary, width: 70 }}>Manager:</Text>
                        <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.warning, flex: 1 }}>{mgrAnswer?.value ?? '-'}</Text>
                      </View>
                    )}
                    
                    {/* Director's Answer */}
                    {directorReview && (() => {
                      const dirAnswer = directorReview?.reviewer_answers?.find((a: any) => a.question_id === question.question_id);
                      return (
                        <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: '#2196F315', borderRadius: 8, padding: 10 }}>
                          <Text style={{ fontSize: 12, color: Colors.textSecondary, width: 70 }}>Director:</Text>
                          <Text style={{ fontSize: 13, fontWeight: '600', color: '#2196F3', flex: 1 }}>{dirAnswer?.value ?? '-'}</Text>
                        </View>
                      );
                    })()}
                    
                    {/* Your Rating - Options List */}
                    <View style={{ marginTop: 4 }}>
                      <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>Your Rating:</Text>
                      {question.question_type === 'multiple_choice' ? (
                        <View style={{ gap: 6 }}>
                          {(() => {
                            const mx = question.max_marks || 10;
                            const st = mx / 5;
                            const opts = [{l:'Excellent',m:mx},{l:'Very Good',m:Math.round((mx-st)*10)/10},{l:'Good',m:Math.round((mx-st*2)*10)/10},{l:'Average',m:Math.round((mx-st*3)*10)/10},{l:'Poor',m:Math.round(st*10)/10}];
                            return opts.map(opt => (
                              <TouchableOpacity key={opt.l} onPress={() => handleReviewerAnswerChange(question.question_id, opt.l)}
                                style={{paddingVertical:10,paddingHorizontal:12,borderRadius:8,flexDirection:'row',justifyContent:'space-between',alignItems:'center',
                                  backgroundColor: reviewerAnswers[question.question_id]===opt.l ? Colors.primary : Colors.background,
                                  borderWidth:1, borderColor: reviewerAnswers[question.question_id]===opt.l ? Colors.primary : Colors.border}}>
                                <Text style={{fontSize:13,color: reviewerAnswers[question.question_id]===opt.l ? '#fff' : Colors.textPrimary,fontWeight:'600'}}>
                                  {opt.l}
                                </Text>
                                <Text style={{fontSize:12,color: reviewerAnswers[question.question_id]===opt.l ? '#fff' : Colors.primary,fontWeight:'bold'}}>
                                  {opt.m}
                                </Text>
                              </TouchableOpacity>
                            ));
                          })()}
                        </View>
                      ) : (
                        <View style={{ gap: 6 }}>
                          {(question.custom_options||[]).map((opt: any) => {
                            const calcMarks = ((parseFloat(opt.marks)||0)/100*(question.max_marks||10)).toFixed(1);
                            return (
                              <TouchableOpacity key={opt.label} onPress={() => handleReviewerAnswerChange(question.question_id, opt.label)}
                                style={{paddingVertical:10,paddingHorizontal:12,borderRadius:8,flexDirection:'row',justifyContent:'space-between',alignItems:'center',
                                  backgroundColor: reviewerAnswers[question.question_id]===opt.label ? Colors.primary : Colors.background,
                                  borderWidth:1, borderColor: reviewerAnswers[question.question_id]===opt.label ? Colors.primary : Colors.border}}>
                                <Text style={{fontSize:13,color: reviewerAnswers[question.question_id]===opt.label ? '#fff' : Colors.textPrimary,fontWeight:'600', flex: 1}}>
                                  {opt.label}
                                </Text>
                                <Text style={{fontSize:12,color: reviewerAnswers[question.question_id]===opt.label ? '#fff' : Colors.primary,fontWeight:'bold', marginLeft: 8}}>
                                  {calcMarks}
                                </Text>
                              </TouchableOpacity>
                            );
                          })}
                        </View>
                      )}
                    </View>
                  </View>
                ) : (
                /* HORIZONTAL LAYOUT for rating/number/scoring */
                <View style={styles.ratingsRow}>
                  {/* Employee's Rating */}
                  <View style={styles.ratingColumn}>
                    <Text style={styles.ratingLabel}>Employee</Text>
                    <View style={[styles.ratingBox, styles.employeeRatingBox]}>
                      <Text style={styles.ratingValue}>{getEmployeeAnswer(question.question_id)}{question.question_type === 'scoring' ? '%' : ''}</Text>
                    </View>
                    {question.question_type === 'scoring' && (
                      <Text style={{fontSize:9,color:Colors.textSecondary,textAlign:'center'}}>
                        ={Math.min(((parseFloat(getEmployeeAnswer(question.question_id))||0)/100)*(question.max_marks||10), question.max_marks||10).toFixed(1)} marks
                      </Text>
                    )}
                  </View>
                  
                  {/* Manager's Rating */}
                  {managerReview && (
                    <View style={styles.ratingColumn}>
                      <Text style={styles.ratingLabel}>Manager</Text>
                      <View style={[styles.ratingBox, { borderColor: Colors.warning, backgroundColor: Colors.warning + '10' }]}>
                        <Text style={[styles.ratingValue, { color: Colors.warning }]}>{mgrAnswer?.value ?? '-'}{question.question_type === 'scoring' && mgrAnswer?.value ? '%' : ''}</Text>
                      </View>
                    </View>
                  )}

                  {/* Director's Rating */}
                  {directorReview && (() => {
                    const dirAnswer = directorReview?.reviewer_answers?.find((a: any) => a.question_id === question.question_id);
                    return (
                      <View style={styles.ratingColumn}>
                        <Text style={styles.ratingLabel}>Director</Text>
                        <View style={[styles.ratingBox, { borderColor: '#2196F3', backgroundColor: '#2196F310' }]}>
                          <Text style={[styles.ratingValue, { color: '#2196F3' }]}>{dirAnswer?.value ?? '-'}{question.question_type === 'scoring' && dirAnswer?.value ? '%' : ''}</Text>
                        </View>
                      </View>
                    );
                  })()}
                  
                  {/* Reviewer's Input */}
                  <View style={[styles.ratingColumn, { flex: 1.5 }]}>
                    <Text style={styles.ratingLabel}>Your Rating</Text>
                    {question.question_type === 'scoring' ? (
                      <View>
                        <TextInput
                          style={[styles.ratingBox, styles.reviewerRatingBox]}
                          value={reviewerAnswers[question.question_id]?.toString() || ''}
                          onChangeText={(text) => {
                            const val = parseFloat(text) || 0;
                            handleReviewerAnswerChange(question.question_id, val);
                          }}
                          keyboardType="decimal-pad"
                          placeholder="Achievement %"
                          placeholderTextColor={Colors.textSecondary}
                          maxLength={6}
                        />
                        <Text style={{fontSize:8,color:Colors.primary,textAlign:'center'}}>
                          ={Math.min(((parseFloat(reviewerAnswers[question.question_id])||0)/100)*(question.max_marks||10), question.max_marks||10).toFixed(1)}
                        </Text>
                      </View>
                    ) : question.question_type === 'rating' ? (
                      <View>
                        <TextInput
                          style={[styles.ratingBox, styles.reviewerRatingBox]}
                          value={reviewerAnswers[question.question_id]?.toString() || ''}
                          onChangeText={(text) => handleReviewerAnswerChange(question.question_id, Math.min(parseFloat(text)||0, question.rating_scale||5))}
                          keyboardType="decimal-pad"
                          placeholder={`/${question.rating_scale||5}`}
                          placeholderTextColor={Colors.textSecondary}
                        />
                        <Text style={{fontSize:8,color:Colors.primary,textAlign:'center'}}>
                          {reviewerAnswers[question.question_id]||0}/{question.rating_scale||5}
                        </Text>
                      </View>
                    ) : (
                      <TextInput
                        style={[styles.ratingBox, styles.reviewerRatingBox, {fontSize:11}]}
                        value={reviewerAnswers[question.question_id]?.toString() || ''}
                        onChangeText={(text) => handleReviewerAnswerChange(question.question_id, text)}
                        placeholder="Answer"
                        placeholderTextColor={Colors.textSecondary}
                      />
                    )}
                  </View>
                </View>
                )
              ) : (
                <View style={styles.textAnswers}>
                  <View style={styles.textAnswerBox}>
                    <Text style={styles.textAnswerLabel}>Employee's Answer:</Text>
                    <Text style={styles.textAnswerValue}>{getEmployeeAnswer(question.question_id)}</Text>
                    <View style={{marginTop: 8, padding: 8, backgroundColor: '#F5F5F5', borderRadius: 6}}>
                      <Text style={{fontSize: 11, color: Colors.textSecondary, fontStyle: 'italic'}}>
                        Employee Score: <Text style={{fontWeight: 'bold', color: Colors.info}}>N/A</Text> (Text questions are rated by reviewers only)
                      </Text>
                    </View>
                  </View>
                  
                  {/* Previous Reviewers' Ratings for Text Questions */}
                  {managerReview && (
                    <View style={{marginTop: 12, padding: 10, backgroundColor: Colors.warning + '10', borderRadius: 8, borderWidth: 1, borderColor: Colors.warning}}>
                      <Text style={{fontSize: 12, fontWeight: '600', color: Colors.warning, marginBottom: 4}}>Manager's Rating:</Text>
                      <Text style={{fontSize: 16, fontWeight: '700', color: Colors.warning}}>
                        {mgrAnswer?.value ? `${mgrAnswer.value}% = ${((parseFloat(mgrAnswer.value) || 0) / 100 * (question.max_marks || 10)).toFixed(1)} / ${question.max_marks || 10} marks` : 'N/A'}
                      </Text>
                    </View>
                  )}
                  
                  {directorReview && (() => {
                    const dirAnswer = directorReview?.reviewer_answers?.find((a: any) => a.question_id === question.question_id);
                    return (
                      <View style={{marginTop: 8, padding: 10, backgroundColor: '#2196F310', borderRadius: 8, borderWidth: 1, borderColor: '#2196F3'}}>
                        <Text style={{fontSize: 12, fontWeight: '600', color: '#2196F3', marginBottom: 4}}>Director's Rating:</Text>
                        <Text style={{fontSize: 16, fontWeight: '700', color: '#2196F3'}}>
                          {dirAnswer?.value ? `${dirAnswer.value}% = ${((parseFloat(dirAnswer.value) || 0) / 100 * (question.max_marks || 10)).toFixed(1)} / ${question.max_marks || 10} marks` : 'N/A'}
                        </Text>
                      </View>
                    );
                  })()}
                  
                  {/* Reviewer's Rating for Text Questions */}
                  <View style={{marginTop: 12}}>
                    <Text style={[styles.ratingLabel, {marginBottom: 8}]}>Your Rating (0-100%)</Text>
                    <View style={{flexDirection: 'row', alignItems: 'center', gap: 12}}>
                      <TextInput
                        style={[styles.ratingBox, styles.reviewerRatingBox, {flex: 1, maxWidth: 100}]}
                        value={reviewerAnswers[question.question_id]?.toString() || ''}
                        onChangeText={(text) => {
                          const val = parseFloat(text) || 0;
                          handleReviewerAnswerChange(question.question_id, Math.min(val, 100));
                        }}
                        keyboardType="decimal-pad"
                        placeholder="0-100%"
                        placeholderTextColor={Colors.textSecondary}
                        maxLength={5}
                      />
                      <Text style={{fontSize: 12, color: Colors.primary}}>
                        = {((parseFloat(reviewerAnswers[question.question_id]) || 0) / 100 * (question.max_marks || 10)).toFixed(1)} / {question.max_marks || 10} marks
                      </Text>
                    </View>
                  </View>
                </View>
              )}
            </View>
            );
          })}

          {/* Employee's Comments */}
          {responseData?.comments && (
            <View style={styles.employeeCommentsSection}>
              <Text style={styles.sectionTitle}>Employee's Comments</Text>
              <View style={styles.employeeCommentsBox}>
                <Text style={styles.employeeCommentsText}>{responseData.comments}</Text>
              </View>
            </View>
          )}

          {/* pt.481 — approval trail for routed forms */}
          {responseData?.route && <RouteHistory responseId={responseId} />}

          {/* Manager's Comments - Show to Director/COO/Chairman */}
          {managerReview?.reviewer_comments && (
            <View style={styles.employeeCommentsSection}>
              <Text style={[styles.sectionTitle, { color: Colors.warning }]}>Manager's Review</Text>
              <View style={[styles.employeeCommentsBox, { borderLeftWidth: 4, borderLeftColor: Colors.warning }]}>
                <Text style={styles.employeeCommentsText}>{managerReview.reviewer_comments}</Text>
                <View style={{ marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: Colors.border }}>
                  <Text style={{ fontSize: 11, color: Colors.textSecondary }}>
                    Reviewed by: <Text style={{ fontWeight: '600', color: Colors.warning }}>{managerReview.reviewer_name || managerReview.reviewer_id || 'Manager'}</Text>
                  </Text>
                  {managerReview.reviewer_total_score !== undefined && (
                    <Text style={{ fontSize: 11, color: Colors.textSecondary, marginTop: 2 }}>
                      Manager's Score: <Text style={{ fontWeight: '700', color: Colors.warning }}>{managerReview.reviewer_total_score}</Text>
                    </Text>
                  )}
                </View>
              </View>
            </View>
          )}

          {/* Reviewer Comments Section */}
          <View style={styles.reviewerCommentsSection}>
            <Text style={styles.sectionTitle}>Your Review Comments *</Text>
            <TextInput
              style={styles.reviewerCommentsInput}
              value={reviewerComments}
              onChangeText={setReviewerComments}
              placeholder="Add your feedback and comments for this assessment..."
              placeholderTextColor={Colors.textSecondary}
              multiline
              numberOfLines={4}
            />
          </View>

          {/* Score Comparison Card - All Levels */}
          <View style={styles.scoreCard}>
            <Text style={styles.scoreCardTitle}>SCORE COMPARISON</Text>
            <View style={[styles.scoreRow, { flexWrap: 'wrap', justifyContent: 'center' }]}>
              {/* Employee's Score */}
              <View style={[styles.scoreItem, { minWidth: 80 }]}>
                <Text style={styles.scoreLabel}>Employee</Text>
                <Text style={[styles.scoreValue, { color: Colors.primary, fontSize: 24 }]}>
                  {responseData?.total_score || 0}
                </Text>
                <Text style={{fontSize: 8, color: Colors.textSecondary, textAlign: 'center'}}>
                  (self score)
                </Text>
              </View>
              
              {/* Manager's Score */}
              {managerReview && (
                <>
                  <View style={styles.scoreDivider} />
                  <View style={[styles.scoreItem, { minWidth: 80 }]}>
                    <Text style={[styles.scoreLabel, { color: Colors.warning }]}>Manager</Text>
                    <Text style={[styles.scoreValue, { color: Colors.warning, fontSize: 24 }]}>
                      {managerReview?.reviewer_total_score || 0}
                    </Text>
                    <Text style={{fontSize: 8, color: Colors.textSecondary, textAlign: 'center'}}>
                      ({managerReview?.reviewer_name || managerReview?.reviewer_id})
                    </Text>
                  </View>
                </>
              )}
              
              {/* Director's Score */}
              {directorReview && (
                <>
                  <View style={styles.scoreDivider} />
                  <View style={[styles.scoreItem, { minWidth: 80 }]}>
                    <Text style={[styles.scoreLabel, { color: '#2196F3' }]}>Director</Text>
                    <Text style={[styles.scoreValue, { color: '#2196F3', fontSize: 24 }]}>
                      {directorReview?.reviewer_total_score || 0}
                    </Text>
                    <Text style={{fontSize: 8, color: Colors.textSecondary, textAlign: 'center'}}>
                      ({directorReview?.reviewer_name || directorReview?.reviewer_id})
                    </Text>
                  </View>
                </>
              )}
              
              {/* Your Score (Current Reviewer) */}
              <View style={styles.scoreDivider} />
              <View style={[styles.scoreItem, { minWidth: 80 }]}>
                <Text style={[styles.scoreLabel, { color: Colors.gold }]}>Your Score</Text>
                <Text style={[styles.scoreValue, { color: Colors.gold, fontSize: 24 }]}>
                  {calculateTotalScore()}
                </Text>
                <Text style={{fontSize: 8, color: Colors.textSecondary, textAlign: 'center'}}>
                  (current)
                </Text>
              </View>
            </View>
          </View>

          {/* Next Step Info */}
          <View style={styles.nextStepCard}>
            <Text style={{ fontSize: 24, color: Colors.info }}>•</Text>
            <View style={styles.nextStepInfo}>
              <Text style={styles.nextStepLabel}>Next Step:</Text>
              <Text style={styles.nextStepValue}>{getNextReviewerLabel()}</Text>
            </View>
          </View>

          {/* Next Approver */}
          {nextApprover && getNextStatus() !== 'approved' && (
            <View style={{backgroundColor:'#E3F2FD',borderRadius:10,padding:14,marginBottom:12,borderWidth:1,borderColor:'#BBDEFB',alignItems:'center'}}>
              <Text style={{fontSize:12,color:'#1565C0'}}>Next Approval By:</Text>
              <Text style={{fontSize:16,fontWeight:'bold',color:'#0D47A1',marginTop:4}}>{nextApprover.name} ({nextApprover.role})</Text>
            </View>
          )}

          {/* Submit Button */}
          <TouchableOpacity 
            style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
            onPress={handleSubmitReview}
            disabled={submitting}
          >
            {submitting ? (
              <ActivityIndicator color={Colors.background} />
            ) : (
              <>
                <Ionicons name="checkmark-circle" size={20} color={Colors.background} />
                <Text style={styles.submitButtonText}>
                  {getNextStatus() === 'approved' ? 'Approve & Finalize' : 'Submit Review'}
                </Text>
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
  employeeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeAvatar: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.white,
  },
  employeeDetails: {
    marginLeft: 16,
    flex: 1,
  },
  employeeName: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  employeeId: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeRole: {
    fontSize: 12,
    color: Colors.gold,
    marginTop: 4,
  },
  legend: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 24,
    marginTop: 16,
    marginBottom: 8,
  },
  legendItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  legendDot: {
    width: 12,
    height: 12,
    borderRadius: 6,
  },
  legendText: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  questionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.border,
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
  ratingsRow: {
    flexDirection: 'row',
    gap: 12,
    flexWrap: 'wrap',
  },
  ratingColumn: {
    flex: 1,
    alignItems: 'center',
    minWidth: 70,
  },
  ratingLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  ratingBox: {
    width: '100%',
    height: 56,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  employeeRatingBox: {
    backgroundColor: Colors.primary + '30',
  },
  reviewerRatingBox: {
    backgroundColor: Colors.gold + '30',
    borderWidth: 2,
    borderColor: Colors.gold,
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  ratingValue: {
    fontSize: 24,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  textAnswers: {
    gap: 12,
  },
  textAnswerBox: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderRadius: 8,
    padding: 12,
  },
  textAnswerLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  textAnswerValue: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
  employeeCommentsSection: {
    marginTop: 24,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  employeeCommentsBox: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeCommentsText: {
    fontSize: 14,
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  reviewerCommentsSection: {
    marginTop: 24,
  },
  reviewerCommentsInput: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 2,
    borderColor: Colors.gold,
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    minHeight: 100,
    textAlignVertical: 'top',
  },
  scoreCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 20,
    marginTop: 24,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  scoreCardTitle: {
    fontSize: 12,
    fontWeight: 'bold',
    color: Colors.textSecondary,
    letterSpacing: 1,
    marginBottom: 16,
  },
  scoreRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  scoreItem: {
    flex: 1,
    alignItems: 'center',
  },
  scoreLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  scoreValue: {
    fontSize: 36,
    fontWeight: 'bold',
  },
  scoreDivider: {
    width: 2,
    height: 50,
    backgroundColor: Colors.border,
    marginHorizontal: 20,
  },
  nextStepCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: Colors.info + '15',
    borderRadius: 12,
    padding: 16,
    marginTop: 16,
    borderWidth: 1,
    borderColor: Colors.info + '40',
  },
  nextStepInfo: {
    flex: 1,
  },
  nextStepLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  nextStepValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.info,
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
  errorText: {
    color: Colors.error,
  },
  warningText: {
    color: '#F57C00',
  },
});
