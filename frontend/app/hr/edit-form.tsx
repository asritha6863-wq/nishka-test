import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TextInput,
  TouchableOpacity,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams, useNavigation } from 'expo-router';
import { formAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface CustomOption {
  label: string;
  marks: string;
}

interface Question {
  question_id?: string;
  question_text: string;
  question_type: string;
  question_category: string;
  max_marks: string;
  weightage: string;
  is_mandatory: boolean;
  rating_scale?: string;
  options?: string[];
  custom_options?: CustomOption[];
  order_index?: number;
}

type SuccessState = {
  show: boolean;
  message: string;
};

export default function EditForm() {
  const router = useRouter();
  const { form_id } = useLocalSearchParams<{ form_id: string }>();
  const user = useAuthStore((state) => state.user);
  
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [successState, setSuccessState] = useState<SuccessState>({ show: false, message: '' });
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [kept, setKept] = useState(0);   // pt.482 — answers kept → wording-only edits
  
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    form_type: 'monthly',
    quantitative_weightage: '70',
    qualitative_weightage: '30',
  });
  
  const [questions, setQuestions] = useState<Question[]>([]);
  const [originalFormStatus, setOriginalFormStatus] = useState<string>('');

  // Load form data
  useEffect(() => {
    const loadForm = async () => {
      if (!form_id) {
        setErrorMessage('No form ID provided');
        setLoading(false);
        return;
      }
      
      try {
        const response = await formAPI.getForm(form_id);
        const form = response.data;
        
        setFormData({
          title: form.title || '',
          description: form.description || '',
          form_type: form.form_type || 'monthly',
          quantitative_weightage: String(form.quantitative_weightage ?? 70),
          qualitative_weightage: String(form.qualitative_weightage ?? 30),
        });
        
        setOriginalFormStatus(form.status);
        setKept(['published', 'recalled'].includes(form.status) ? Number(form.kept_submissions || 0) : 0);   // pt.482
        
        // Transform questions for editing
        const transformedQuestions: Question[] = (form.questions || []).map((q: any) => {
          // Handle custom_options - ensure they are properly initialized for custom_choice questions
          let customOpts: CustomOption[] | undefined = undefined;
          if (q.question_type === 'custom_choice') {
            if (q.custom_options && q.custom_options.length > 0) {
              customOpts = q.custom_options.map((o: any) => ({ 
                label: o.label || '', 
                marks: String(o.marks ?? '') 
              }));
            } else {
              // Initialize with default empty options for custom_choice type
              customOpts = [{ label: '', marks: '' }, { label: '', marks: '' }];
            }
          }
          
          return {
            question_id: q.question_id,
            question_text: q.question_text || '',
            question_type: q.question_type || 'rating',
            question_category: q.question_category || 'quantitative',
            max_marks: String(q.max_marks || ''),
            weightage: String(q.weightage || ''),
            is_mandatory: q.is_mandatory !== false,
            rating_scale: q.rating_scale ? String(q.rating_scale) : '5',
            options: q.options || [],
            custom_options: customOpts,
            order_index: q.order_index,
          };
        });
        
        setQuestions(transformedQuestions.length > 0 ? transformedQuestions : [{
          question_text: '',
          question_type: 'rating',
          question_category: 'quantitative',
          max_marks: '',
          weightage: '',
          is_mandatory: true,
          rating_scale: '5',
        }]);
        
      } catch (error: any) {
        console.error('Error loading form:', error);
        setErrorMessage(error.response?.data?.detail || 'Failed to load form');
      } finally {
        setLoading(false);
      }
    };
    
    loadForm();
  }, [form_id]);

  const handleWeightageChange = (field: 'quantitative_weightage' | 'qualitative_weightage', value: string) => {
    // Limit input to 0-100
    let numValue = parseFloat(value) || 0;
    if (numValue > 100) numValue = 100;
    if (numValue < 0) numValue = 0;
    
    const otherField = field === 'quantitative_weightage' ? 'qualitative_weightage' : 'quantitative_weightage';
    const otherValue = Math.max(0, 100 - numValue);
    setFormData({ ...formData, [field]: String(numValue), [otherField]: String(otherValue) });
  };

  const getUsedWeightage = (category: string, excludeIndex?: number) => {
    return questions.reduce((sum, q, i) => {
      if (q.question_category === category && i !== excludeIndex) {
        return sum + (parseFloat(q.weightage) || 0);
      }
      return sum;
    }, 0);
  };

  const getRemainingWeightage = (category: string, excludeIndex?: number) => {
    return 100 - getUsedWeightage(category, excludeIndex);
  };

  const getQuestionMaxMarks = (question: Question) => {
    const totalMarks = 100;
    const categoryPct = question.question_category === 'quantitative' 
      ? parseFloat(formData.quantitative_weightage || '0')
      : parseFloat(formData.qualitative_weightage || '0');
    const categoryMarks = (categoryPct / 100) * totalMarks;
    const questionWeightPct = parseFloat(question.weightage || '0');
    return (questionWeightPct / 100) * categoryMarks;
  };

  const addQuestion = () => {
    const quantRemaining = getRemainingWeightage('quantitative');
    const qualRemaining = getRemainingWeightage('qualitative');
    const autoCategory = quantRemaining >= qualRemaining ? 'quantitative' : 'qualitative';
    const remaining = autoCategory === 'quantitative' ? quantRemaining : qualRemaining;
    
    setQuestions([...questions, {
      question_text: '',
      question_type: 'rating',
      question_category: autoCategory,
      max_marks: '',
      weightage: remaining > 0 ? String(Math.min(remaining, 100)) : '',
      is_mandatory: true,
      rating_scale: '5',
    }]);
  };

  const removeQuestion = (index: number) => {
    if (questions.length > 1) {
      const newQuestions = questions.filter((_, i) => i !== index);
      setQuestions(newQuestions);
    }
  };

  const updateQuestion = (index: number, field: string, value: any) => {
    const newQuestions = [...questions];
    
    // Limit weightage to 0-100
    if (field === 'weightage') {
      let numValue = parseFloat(value) || 0;
      if (numValue > 100) numValue = 100;
      if (numValue < 0) numValue = 0;
      value = String(numValue);
    }
    
    newQuestions[index] = { ...newQuestions[index], [field]: value };
    if (field === 'question_type' && value === 'custom_choice' && !newQuestions[index].custom_options?.length) {
      newQuestions[index].custom_options = [{ label: '', marks: '' }, { label: '', marks: '' }];
    }
    setQuestions(newQuestions);
  };

  const handleSave = async () => {
    setErrorMessage(null);
    
    if (!formData.title || !formData.description) {
      setErrorMessage('Please fill form title and description');
      return;
    }

    // Validate that Quantitative + Qualitative = 100%
    const quantWeight = parseFloat(formData.quantitative_weightage) || 0;
    const qualWeight = parseFloat(formData.qualitative_weightage) || 0;
    const totalWeight = quantWeight + qualWeight;
    if (Math.abs(totalWeight - 100) > 0.1) {
      setErrorMessage(`Quantitative (${quantWeight}%) + Qualitative (${qualWeight}%) must equal 100% (currently ${totalWeight}%)`);
      return;
    }

    const invalidQuestions = questions.filter(q => !q.question_text || !q.weightage);
    if (invalidQuestions.length > 0) {
      setErrorMessage('Please fill all question text and weightage');
      return;
    }

    // Validate weightages tally to 100% per category
    const quantUsed = getUsedWeightage('quantitative');
    const qualUsed = getUsedWeightage('qualitative');
    const hasQuantQuestions = questions.some(q => q.question_category === 'quantitative');
    const hasQualQuestions = questions.some(q => q.question_category === 'qualitative');

    if (quantWeight > 0 && !hasQuantQuestions) {
      setErrorMessage(`Quantitative weightage is ${quantWeight}% but no quantitative questions added`);
      return;
    }
    if (qualWeight > 0 && !hasQualQuestions) {
      setErrorMessage(`Qualitative weightage is ${qualWeight}% but no qualitative questions added`);
      return;
    }

    if (hasQuantQuestions && Math.abs(quantUsed - 100) > 0.1) {
      setErrorMessage(`Quantitative weightages must total 100% (currently ${quantUsed.toFixed(1)}%)`);
      return;
    }
    if (hasQualQuestions && Math.abs(qualUsed - 100) > 0.1) {
      setErrorMessage(`Qualitative weightages must total 100% (currently ${qualUsed.toFixed(1)}%)`);
      return;
    }

    // Validate custom_choice questions have options filled
    const badCustom = questions.filter(q => q.question_type === 'custom_choice' && (!q.custom_options?.length || q.custom_options.some((o: any) => !o.label.trim() || !o.marks)));
    if (badCustom.length > 0) {
      setErrorMessage('Custom Options: fill all option names AND percentage values');
      return;
    }

    // Validate custom_choice options total 100%
    const customQuestions = questions.filter(q => q.question_type === 'custom_choice');
    for (const q of customQuestions) {
      const optionsTotal = (q.custom_options || []).reduce((sum, opt) => sum + (parseFloat(opt.marks) || 0), 0);
      if (Math.abs(optionsTotal - 100) > 0.1) {
        setErrorMessage(`Question "${q.question_text}": Custom options must total 100% (currently ${optionsTotal.toFixed(1)}%)`);
        return;
      }
    }

    setSaving(true);
    try {
      const transformedQuestions = questions.map((q, index) => ({
        question_id: q.question_id,
        question_text: q.question_text,
        question_type: q.question_type,
        question_category: q.question_category,
        max_marks: getQuestionMaxMarks(q),
        weightage: parseFloat(q.weightage),
        is_mandatory: q.is_mandatory,
        order_index: index,
        ...(q.question_type === 'rating' && { rating_scale: parseInt(q.rating_scale || '5') }),
        ...(q.question_type === 'multiple_choice' && { options: q.options || [] }),
        ...(q.question_type === 'custom_choice' && { custom_options: (q.custom_options || []).map((o: any) => ({ label: o.label, marks: parseFloat(o.marks) || 0 })) }),
      }));

      const payload = {
        title: formData.title,
        description: formData.description,
        quantitative_weightage: parseFloat(formData.quantitative_weightage),
        qualitative_weightage: parseFloat(formData.qualitative_weightage),
        questions: transformedQuestions,
      };

      // Retry up to 2 times for network issues
      let lastError;
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          await formAPI.updateForm(form_id!, payload);
          setSuccessState({ show: true, message: 'Form updated successfully! Redirecting...' });
          setTimeout(() => { router.replace('/hr/forms'); }, 1500);
          return;
        } catch (retryError: any) {
          lastError = retryError;
          if (attempt < 2) await new Promise(r => setTimeout(r, 1000));
        }
      }
      throw lastError;
    } catch (error: any) {
      console.error('Form update error:', error);
      setErrorMessage(error.response?.data?.detail || 'Failed to update form');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading form...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Edit Form" right={<HeaderActions><View style={styles.headerContent}>
          
          {originalFormStatus && (
            <View style={[styles.statusBadge, { backgroundColor: getStatusColor(originalFormStatus) }]}>
              <Text style={styles.statusText}>{originalFormStatus.toUpperCase()}</Text>
            </View>
          )}
        </View></HeaderActions>} />

      {/* Success Message */}
      {successState.show && (
        <View style={styles.successBanner}>
          <Ionicons name="checkmark-circle" size={20} color={Colors.textPrimary} />
          <Text style={styles.successText}>{successState.message}</Text>
        </View>
      )}

      {/* Error Message */}
      {errorMessage && (
        <View style={styles.errorBanner}>
          <Ionicons name="warning-outline" size={20} color={Colors.textPrimary} />
          <Text style={styles.errorText}>{errorMessage}</Text>
          <TouchableOpacity onPress={() => setErrorMessage(null)}>
            <Ionicons name="close" size={18} color={Colors.error} />
          </TouchableOpacity>
        </View>
      )}
      {kept > 0 && (
        <View style={[styles.errorBanner, { backgroundColor: '#FFFBEB' }]} testID="edit-form-kept-banner">
          <Ionicons name="lock-closed-outline" size={20} color="#B45309" />
          <Text style={[styles.errorText, { color: '#92400E' }]}>
            {kept} submission{kept === 1 ? '' : 's'} kept — you can change wording, instructions and order only. Question types, marks, options and the number of questions are locked. Recall with “Start fresh” to restructure.
          </Text>
        </View>
      )}

      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={styles.keyboardView}
      >
        <ScrollView style={styles.scrollView} contentContainerStyle={styles.scrollContent}>
          {/* Form Details */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Form Details</Text>
            
            <Text style={styles.label}>Title *</Text>
            <TextInput
              style={styles.input}
              value={formData.title}
              onChangeText={(text) => setFormData({ ...formData, title: text })}
              placeholder="e.g., January 2025 Performance Review"
              placeholderTextColor={Colors.textDisabled}
            />

            <Text style={styles.label}>Description *</Text>
            <TextInput
              style={[styles.input, styles.textArea]}
              value={formData.description}
              onChangeText={(text) => setFormData({ ...formData, description: text })}
              placeholder="Brief description of this review"
              placeholderTextColor={Colors.textDisabled}
              multiline
              numberOfLines={3}
            />

            <Text style={styles.label}>Form Type</Text>
            <View style={styles.typeButtons}>
              {['monthly', 'quarterly', 'annual'].map(type => (
                <TouchableOpacity
                  key={type}
                  style={[
                    styles.typeButton,
                    formData.form_type === type && styles.typeButtonActive,
                  ]}
                  onPress={() => setFormData({ ...formData, form_type: type })}
                >
                  <Text style={[
                    styles.typeButtonText,
                    formData.form_type === type && styles.typeButtonTextActive,
                  ]}>
                    {type.charAt(0).toUpperCase() + type.slice(1)}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
          </View>

          {/* Aspect Weightage */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Aspect Weightage</Text>
            <Text style={[styles.label, { marginTop: 0 }]}>
              Set the overall weightage split between measurable and non-measurable aspects. Must total 100%.
            </Text>
            <View style={styles.weightageRow}>
              <View style={styles.weightageItem}>
                <Text style={styles.weightageLabel}>Quantitative %</Text>
                <TextInput
                  style={[styles.input, styles.weightageInput]}
                  value={formData.quantitative_weightage}
                  onChangeText={(text) => handleWeightageChange('quantitative_weightage', text)}
                  placeholder="70"
                  placeholderTextColor={Colors.textDisabled}
                  keyboardType="number-pad"
                />
                <Text style={styles.weightageHint}>Measurable (Sales, Targets)</Text>
              </View>
              <View style={styles.weightageItem}>
                <Text style={styles.weightageLabel}>Qualitative %</Text>
                <TextInput
                  style={[styles.input, styles.weightageInput]}
                  value={formData.qualitative_weightage}
                  onChangeText={(text) => handleWeightageChange('qualitative_weightage', text)}
                  placeholder="30"
                  placeholderTextColor={Colors.textDisabled}
                  keyboardType="number-pad"
                />
                <Text style={styles.weightageHint}>Non-measurable (Behavior)</Text>
              </View>
            </View>
          </View>

          {/* Questions */}
          <View style={styles.section}>
            <Text style={[styles.sectionTitle, { marginBottom: 4 }]}>Questions</Text>
            {/* Weightage Summary */}
            <View style={{ flexDirection: 'row', gap: 8, marginBottom: 12, flexWrap: 'wrap' }}>
              <View style={{ backgroundColor: '#E3F2FD', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 }}>
                <Text style={{ fontSize: 11, color: '#1565C0', fontWeight: '600' }}>
                  Quant: {getUsedWeightage('quantitative').toFixed(0)}% / 100%
                </Text>
              </View>
              <View style={{ backgroundColor: '#F3E5F5', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 }}>
                <Text style={{ fontSize: 11, color: '#7B1FA2', fontWeight: '600' }}>
                  Qual: {getUsedWeightage('qualitative').toFixed(0)}% / 100%
                </Text>
              </View>
              <View style={{ backgroundColor: questions.length > 0 ? '#E8F5E9' : '#FFF3E0', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 4 }}>
                <Text style={{ fontSize: 11, color: questions.length > 0 ? '#2E7D32' : '#E65100', fontWeight: '600' }}>
                  {questions.length} questions
                </Text>
              </View>
            </View>

            {questions.map((question, index) => (
              <View key={index} style={styles.questionCard}>
                <View style={styles.questionHeader}>
                  <Text style={styles.questionNumber}>Question {index + 1}</Text>
                  {questions.length > 1 && (
                    <TouchableOpacity 
                      onPress={() => removeQuestion(index)}
                      style={styles.deleteButton}
                    >
                      <Text style={{ fontSize: 14, color: Colors.white }}>🗑️ Delete</Text>
                    </TouchableOpacity>
                  )}
                </View>

                <Text style={styles.label}>Question Text *</Text>
                <TextInput
                  style={styles.input}
                  value={question.question_text}
                  onChangeText={(text) => updateQuestion(index, 'question_text', text)}
                  placeholder="Enter your question"
                  placeholderTextColor={Colors.textDisabled}
                />

                <Text style={styles.label}>Question Category</Text>
                <View style={styles.typeButtons}>
                  {(['quantitative', 'qualitative'] as const).map(cat => (
                    <TouchableOpacity
                      key={cat}
                      style={[
                        styles.categoryButton,
                        question.question_category === cat && (cat === 'quantitative' ? styles.categoryQuantActive : styles.categoryQualActive),
                      ]}
                      onPress={() => updateQuestion(index, 'question_category', cat)}
                    >
                      <Text style={[
                        styles.smallTypeButtonText,
                        question.question_category === cat && styles.typeButtonTextActive,
                      ]}>
                        {cat === 'quantitative' ? 'Quantitative (Measurable)' : 'Qualitative (Non-measurable)'}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                <Text style={styles.label}>Answer Type</Text>
                <View style={styles.typeButtons}>
                  {[
                    { key: 'scoring', label: 'Scoring (%)' },
                    { key: 'rating', label: 'Star Rating' },
                    { key: 'multiple_choice', label: 'Rating Scale' },
                    { key: 'custom_choice', label: 'Custom Options' },
                    { key: 'text', label: 'Text' },
                  ].map(type => (
                    <TouchableOpacity
                      key={type.key}
                      style={[
                        styles.smallTypeButton,
                        question.question_type === type.key && styles.typeButtonActive,
                      ]}
                      onPress={() => updateQuestion(index, 'question_type', type.key)}
                    >
                      <Text style={[
                        styles.smallTypeButtonText,
                        question.question_type === type.key && styles.typeButtonTextActive,
                      ]}>
                        {type.label}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                {question.question_type === 'scoring' && (
                  <View style={styles.scoringHint}>
                    <Text style={styles.scoringHintText}>
                      Employee enters achievement % (e.g., 80). Score = 80% of {getQuestionMaxMarks(question).toFixed(1)} marks. Capped at 100%.
                    </Text>
                  </View>
                )}

                {question.question_type === 'multiple_choice' && (
                  <View style={styles.scoringHint}>
                    <Text style={[styles.scoringHintText, { fontWeight: '700', marginBottom: 4 }]}>Employee will see these options:</Text>
                    {(() => {
                      const maxM = getQuestionMaxMarks(question);
                      const step = maxM / 5;
                      return [
                        { label: 'Excellent', marks: maxM },
                        { label: 'Very Good', marks: Math.round((maxM - step) * 10) / 10 },
                        { label: 'Good', marks: Math.round((maxM - step * 2) * 10) / 10 },
                        { label: 'Average', marks: Math.round((maxM - step * 3) * 10) / 10 },
                        { label: 'Poor', marks: Math.round(step * 10) / 10 },
                      ].map(opt => (
                        <Text key={opt.label} style={styles.scoringHintText}>
                          {opt.label} = {opt.marks.toFixed(1)} marks
                        </Text>
                      ));
                    })()}
                  </View>
                )}

                {question.question_type === 'custom_choice' && (
                  <View>
                    <Text style={[styles.label, { marginTop: 8 }]}>Define Options (Name + % of marks)</Text>
                    {(question.custom_options || [{ label: '', marks: '' }]).map((opt: any, optIdx: number) => (
                      <View key={optIdx} style={styles.customOptionRow}>
                        <TextInput
                          style={[styles.input, { flex: 2, marginRight: 6, fontSize: 13, paddingVertical: 8 }]}
                          value={opt.label}
                          onChangeText={(text) => {
                            const opts = [...(question.custom_options || [{ label: '', marks: '' }])];
                            opts[optIdx] = { ...opts[optIdx], label: text };
                            updateQuestion(index, 'custom_options', opts);
                          }}
                          placeholder="Option name"
                          placeholderTextColor={Colors.textDisabled}
                        />
                        <TextInput
                          style={[styles.input, { width: 60, marginRight: 4, textAlign: 'center', fontSize: 13, paddingVertical: 8 }]}
                          value={String(opt.marks || '')}
                          onChangeText={(text) => {
                            const opts = [...(question.custom_options || [{ label: '', marks: '' }])];
                            opts[optIdx] = { ...opts[optIdx], marks: text };
                            updateQuestion(index, 'custom_options', opts);
                          }}
                          placeholder="%"
                          placeholderTextColor={Colors.textDisabled}
                          keyboardType="decimal-pad"
                        />
                        <Text style={{ fontSize: 12, color: Colors.textSecondary, marginRight: 4 }}>%</Text>
                        {(question.custom_options || []).length > 1 && (
                          <TouchableOpacity onPress={() => {
                            const opts = [...(question.custom_options || [])];
                            opts.splice(optIdx, 1);
                            updateQuestion(index, 'custom_options', opts);
                          }}>
                            <Ionicons name="close" size={16} color={Colors.error} />
                          </TouchableOpacity>
                        )}
                      </View>
                    ))}
                    <TouchableOpacity style={styles.addOptionBtn} onPress={() => {
                      const opts = [...(question.custom_options || [{ label: '', marks: '' }])];
                      opts.push({ label: '', marks: '' });
                      updateQuestion(index, 'custom_options', opts);
                    }}>
                      <Text style={{ color: Colors.primary, fontWeight: '600', fontSize: 12 }}>+ Add Option</Text>
                    </TouchableOpacity>
                  </View>
                )}

                {question.question_type === 'rating' && (
                  <>
                    <Text style={styles.label}>Rating Scale</Text>
                    <TextInput
                      style={styles.input}
                      value={question.rating_scale || '5'}
                      onChangeText={(text) => updateQuestion(index, 'rating_scale', text)}
                      placeholder="e.g., 5 (for 1-5 scale)"
                      placeholderTextColor={Colors.textDisabled}
                      keyboardType="number-pad"
                    />
                  </>
                )}

                <View style={styles.row}>
                  <View style={styles.halfInput}>
                    <Text style={styles.label}>Weightage %</Text>
                    <TextInput
                      style={styles.input}
                      value={question.weightage}
                      onChangeText={(text) => updateQuestion(index, 'weightage', text)}
                      placeholder="e.g., 20"
                      placeholderTextColor={Colors.textDisabled}
                      keyboardType="decimal-pad"
                    />
                    <Text style={[styles.calculatedHint, { color: getRemainingWeightage(question.question_category, index) < 0 ? Colors.error : Colors.textSecondary }]}>
                      Remaining: {getRemainingWeightage(question.question_category, index).toFixed(0)}% of {question.question_category}
                    </Text>
                  </View>
                  <View style={styles.halfInput}>
                    <Text style={styles.label}>Auto Marks</Text>
                    <View style={[styles.input, styles.calculatedMarksBox]}>
                      <Text style={styles.calculatedMarksText}>
                        {getQuestionMaxMarks(question).toFixed(1)}
                      </Text>
                    </View>
                    <Text style={styles.calculatedHint}>
                      {question.weightage || '0'}% of {question.question_category === 'quantitative' ? formData.quantitative_weightage : formData.qualitative_weightage} = {getQuestionMaxMarks(question).toFixed(1)} marks
                    </Text>
                  </View>
                </View>

                <TouchableOpacity
                  style={styles.checkboxRow}
                  onPress={() => updateQuestion(index, 'is_mandatory', !question.is_mandatory)}
                >
                  <View style={[
                    styles.checkbox,
                    question.is_mandatory && styles.checkboxChecked,
                  ]}>
                    {question.is_mandatory && (
                      <Ionicons name="checkmark" size={14} color={Colors.white} />
                    )}
                  </View>
                  <Text style={styles.checkboxLabel}>Mandatory Question</Text>
                </TouchableOpacity>
              </View>
            ))}

            {/* Add Question Button - At Bottom */}
            <TouchableOpacity onPress={addQuestion} style={styles.addQuestionBtn}>
              <Ionicons name="add" size={20} color={Colors.primary} />
              <Text style={styles.addQuestionText}>Add New Question</Text>
            </TouchableOpacity>
          </View>

          <TouchableOpacity
            style={[styles.saveButton, saving && styles.saveButtonDisabled]}
            onPress={handleSave}
            disabled={saving}
          >
            {saving ? (
              <View style={styles.loadingRow}>
                <ActivityIndicator size="small" color={Colors.white} />
                <Text style={[styles.saveButtonText, { marginLeft: 8 }]}>Saving...</Text>
              </View>
            ) : (
              <>
                <Ionicons name="save-outline" size={18} color={Colors.textPrimary} />
                <Text style={styles.saveButtonText}>Save Changes</Text>
              </>
            )}
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const getStatusColor = (status: string) => {
  switch (status) {
    case 'published': return Colors.success;
    case 'draft': return Colors.warning;
    case 'pending_approval': return Colors.info;
    case 'approved': return '#8BC34A';
    case 'rejected': return Colors.error;
    case 'recalled': return '#9C27B0';
    default: return Colors.textDisabled;
  }
};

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
    marginTop: 12,
    fontSize: 16,
    color: Colors.textSecondary,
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
  headerContent: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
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
  keyboardView: {
    flex: 1,
  },
  scrollView: {
    flex: 1,
  },
  scrollContent: {
    paddingBottom: 40,
  },
  section: {
    paddingHorizontal: 20,
    paddingVertical: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.primary,
    marginBottom: 16,
  },
  customOptionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 8,
  },
  addOptionBtn: {
    padding: 10,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.primary,
    borderStyle: 'dashed',
    borderRadius: 8,
  },
  addButton: {
    padding: 4,
  },
  addQuestionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 2,
    borderColor: Colors.primary,
    borderStyle: 'dashed',
  },
  addQuestionText: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.primary,
  },
  weightageRow: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 12,
  },
  weightageItem: {
    flex: 1,
  },
  weightageLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 6,
  },
  weightageInput: {
    textAlign: 'center',
    fontSize: 20,
    fontWeight: 'bold',
  },
  weightageHint: {
    fontSize: 11,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 4,
  },
  calculatedMarksBox: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    justifyContent: 'center',
    alignItems: 'center',
  },
  calculatedMarksText: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.primary,
  },
  calculatedHint: {
    fontSize: 10,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  categoryButton: {
    flex: 1,
    paddingVertical: 8,
    paddingHorizontal: 8,
    borderRadius: 6,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  categoryQuantActive: {
    backgroundColor: '#2196F3',
    borderColor: '#2196F3',
  },
  categoryQualActive: {
    backgroundColor: '#9C27B0',
    borderColor: '#9C27B0',
  },
  scoringHint: {
    backgroundColor: '#E3F2FD',
    borderRadius: 8,
    padding: 10,
    marginTop: 8,
    borderWidth: 1,
    borderColor: '#BBDEFB',
  },
  scoringHintText: {
    fontSize: 12,
    color: '#1565C0',
    lineHeight: 18,
  },
  label: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 8,
    marginTop: 12,
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    color: Colors.textPrimary,
    fontSize: 16,
  },
  textArea: {
    height: 80,
    textAlignVertical: 'top',
  },
  typeButtons: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 8,
  },
  typeButton: {
    flex: 1,
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  typeButtonActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  typeButtonText: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
  },
  typeButtonTextActive: {
    color: Colors.white,
  },
  smallTypeButton: {
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  smallTypeButtonText: {
    color: Colors.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },
  questionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 2,
  },
  questionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  questionNumber: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  row: {
    flexDirection: 'row',
    gap: 12,
  },
  halfInput: {
    flex: 1,
  },
  checkboxRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    paddingVertical: 8,
  },
  checkbox: {
    width: 24,
    height: 24,
    borderRadius: 4,
    borderWidth: 2,
    borderColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
  },
  checkboxChecked: {
    backgroundColor: Colors.primary,
  },
  checkboxLabel: {
    marginLeft: 10,
    fontSize: 14,
    color: Colors.textPrimary,
  },
  deleteButton: {
    backgroundColor: Colors.error,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 6,
  },
  saveButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    marginHorizontal: 20,
    marginVertical: 24,
    padding: 16,
    borderRadius: 12,
    gap: 8,
  },
  saveButtonDisabled: {
    opacity: 0.6,
  },
  saveButtonText: {
    color: Colors.white,
    fontSize: 18,
    fontWeight: 'bold',
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
  },
  successBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#E8F5E9',
    marginHorizontal: 20,
    marginTop: 16,
    padding: 12,
    borderRadius: 8,
    gap: 8,
    borderWidth: 1,
    borderColor: Colors.success,
  },
  successText: {
    color: Colors.success,
    fontSize: 14,
    fontWeight: '600',
    flex: 1,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFEBEE',
    marginHorizontal: 20,
    marginTop: 16,
    padding: 12,
    borderRadius: 8,
    gap: 8,
    borderWidth: 1,
    borderColor: Colors.error,
  },
  errorText: {
    color: Colors.error,
    fontSize: 14,
    fontWeight: '600',
    flex: 1,
  },
});
