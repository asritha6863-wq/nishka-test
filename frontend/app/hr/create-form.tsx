import React, { useState } from 'react';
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
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { formAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

interface Question {
  question_text: string;
  question_type: string;
  max_marks: string;
  weightage: string;
  is_mandatory: boolean;
  rating_scale?: string;
  options?: string[];
}

type SuccessState = {
  show: boolean;
  message: string;
};

export default function CreateForm() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(false);
  const [successState, setSuccessState] = useState<SuccessState>({ show: false, message: '' });
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    form_type: 'monthly',
  });
  
  const [questions, setQuestions] = useState<Question[]>([{
    question_text: '',
    question_type: 'text',
    max_marks: '',
    weightage: '1',
    is_mandatory: true,
  }]);

  const addQuestion = () => {
    setQuestions([...questions, {
      question_text: '',
      question_type: 'text',
      max_marks: '',
      weightage: '1',
      is_mandatory: true,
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
    newQuestions[index] = { ...newQuestions[index], [field]: value };
    setQuestions(newQuestions);
  };

  const handleCreate = async () => {
    // Clear previous messages
    setErrorMessage(null);
    
    // Validation
    if (!formData.title || !formData.description) {
      setErrorMessage('Please fill form title and description');
      return;
    }

    const invalidQuestions = questions.filter(
      q => !q.question_text || !q.max_marks
    );
    if (invalidQuestions.length > 0) {
      setErrorMessage('Please fill all question details');
      return;
    }

    setLoading(true);
    try {
      // Transform questions for API
      const transformedQuestions = questions.map((q, index) => ({
        question_text: q.question_text,
        question_type: q.question_type,
        max_marks: parseFloat(q.max_marks),
        weightage: parseFloat(q.weightage),
        is_mandatory: q.is_mandatory,
        order_index: index,
        ...(q.question_type === 'rating' && { rating_scale: parseInt(q.rating_scale || '5') }),
        ...(q.question_type === 'multiple_choice' && { options: q.options || [] }),
      }));

      const payload = {
        ...formData,
        questions: transformedQuestions,
      };

      console.log('Creating form with payload:', JSON.stringify(payload));
      await formAPI.createForm(payload, user?.employee_id || '');
      console.log('Form created successfully');
      
      // Show success and redirect after a short delay
      setSuccessState({ show: true, message: 'Form created successfully! Redirecting...' });
      setTimeout(() => {
        router.replace('/hr/forms');
      }, 1500);
    } catch (error: any) {
      console.error('Form creation error:', error);
      setErrorMessage(error.response?.data?.detail || 'Failed to create form');
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color="#fff" />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Create New Form</Text>
      </View>

      {/* Success Message */}
      {successState.show && (
        <View style={styles.successBanner}>
          <Ionicons name="checkmark-circle" size={24} color="#4CAF50" />
          <Text style={styles.successText}>{successState.message}</Text>
        </View>
      )}

      {/* Error Message */}
      {errorMessage && (
        <View style={styles.errorBanner}>
          <Ionicons name="alert-circle" size={24} color="#F44336" />
          <Text style={styles.errorText}>{errorMessage}</Text>
          <TouchableOpacity onPress={() => setErrorMessage(null)}>
            <Ionicons name="close" size={20} color="#F44336" />
          </TouchableOpacity>
        </View>
      )}

      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        style={styles.keyboardView}
      >
        <ScrollView style={styles.scrollView}>
          {/* Form Details */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Form Details</Text>
            
            <Text style={styles.label}>Title *</Text>
            <TextInput
              style={styles.input}
              value={formData.title}
              onChangeText={(text) => setFormData({ ...formData, title: text })}
              placeholder="e.g., January 2025 Performance Review"
              placeholderTextColor="#666"
            />

            <Text style={styles.label}>Description *</Text>
            <TextInput
              style={[styles.input, styles.textArea]}
              value={formData.description}
              onChangeText={(text) => setFormData({ ...formData, description: text })}
              placeholder="Brief description of this review"
              placeholderTextColor="#666"
              multiline
              numberOfLines={3}
            />

            <Text style={styles.label}>Form Type *</Text>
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

          {/* Questions */}
          <View style={styles.section}>
            <View style={styles.sectionHeader}>
              <Text style={styles.sectionTitle}>Questions</Text>
              <TouchableOpacity onPress={addQuestion} style={styles.addButton}>
                <Ionicons name="add-circle" size={28} color="#D4AF37" />
              </TouchableOpacity>
            </View>

            {questions.map((question, index) => (
              <View key={index} style={styles.questionCard}>
                <View style={styles.questionHeader}>
                  <Text style={styles.questionNumber}>Question {index + 1}</Text>
                  {questions.length > 1 && (
                    <TouchableOpacity onPress={() => removeQuestion(index)}>
                      <Ionicons name="close-circle" size={24} color="#F44336" />
                    </TouchableOpacity>
                  )}
                </View>

                <Text style={styles.label}>Question Text *</Text>
                <TextInput
                  style={styles.input}
                  value={question.question_text}
                  onChangeText={(text) => updateQuestion(index, 'question_text', text)}
                  placeholder="Enter your question"
                  placeholderTextColor="#666"
                />

                <Text style={styles.label}>Question Type</Text>
                <View style={styles.typeButtons}>
                  {['text', 'rating', 'multiple_choice'].map(type => (
                    <TouchableOpacity
                      key={type}
                      style={[
                        styles.smallTypeButton,
                        question.question_type === type && styles.typeButtonActive,
                      ]}
                      onPress={() => updateQuestion(index, 'question_type', type)}
                    >
                      <Text style={[
                        styles.smallTypeButtonText,
                        question.question_type === type && styles.typeButtonTextActive,
                      ]}>
                        {type === 'multiple_choice' ? 'Choice' : type.charAt(0).toUpperCase() + type.slice(1)}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>

                {question.question_type === 'rating' && (
                  <>
                    <Text style={styles.label}>Rating Scale</Text>
                    <TextInput
                      style={styles.input}
                      value={question.rating_scale || '5'}
                      onChangeText={(text) => updateQuestion(index, 'rating_scale', text)}
                      placeholder="e.g., 5 (for 1-5 scale)"
                      placeholderTextColor="#666"
                      keyboardType="number-pad"
                    />
                  </>
                )}

                <View style={styles.row}>
                  <View style={styles.halfInput}>
                    <Text style={styles.label}>Max Marks *</Text>
                    <TextInput
                      style={styles.input}
                      value={question.max_marks}
                      onChangeText={(text) => updateQuestion(index, 'max_marks', text)}
                      placeholder="20"
                      placeholderTextColor="#666"
                      keyboardType="decimal-pad"
                    />
                  </View>
                  <View style={styles.halfInput}>
                    <Text style={styles.label}>Weightage</Text>
                    <TextInput
                      style={styles.input}
                      value={question.weightage}
                      onChangeText={(text) => updateQuestion(index, 'weightage', text)}
                      placeholder="1.0"
                      placeholderTextColor="#666"
                      keyboardType="decimal-pad"
                    />
                  </View>
                </View>

                <TouchableOpacity
                  style={styles.checkboxRow}
                  onPress={() => updateQuestion(index, 'is_mandatory', !question.is_mandatory)}
                >
                  <Ionicons
                    name={question.is_mandatory ? 'checkbox' : 'square-outline'}
                    size={24}
                    color="#D4AF37"
                  />
                  <Text style={styles.checkboxLabel}>Mandatory Question</Text>
                </TouchableOpacity>
              </View>
            ))}
          </View>

          <TouchableOpacity
            style={[styles.createButton, loading && styles.createButtonDisabled]}
            onPress={handleCreate}
            disabled={loading}
          >
            {loading ? (
              <View style={styles.loadingRow}>
                <ActivityIndicator size="small" color="#1a1a2e" />
                <Text style={[styles.createButtonText, { marginLeft: 8 }]}>Creating...</Text>
              </View>
            ) : (
              <Text style={styles.createButtonText}>Create Form</Text>
            )}
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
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
  keyboardView: {
    flex: 1,
  },
  scrollView: {
    flex: 1,
  },
  section: {
    paddingHorizontal: 24,
    paddingVertical: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#D4AF37',
    marginBottom: 16,
  },
  addButton: {
    padding: 4,
  },
  label: {
    fontSize: 14,
    color: '#999',
    marginBottom: 8,
    marginTop: 12,
  },
  input: {
    backgroundColor: '#16213e',
    borderWidth: 1,
    borderColor: '#2a3f5f',
    borderRadius: 8,
    padding: 12,
    color: '#fff',
    fontSize: 16,
  },
  textArea: {
    height: 80,
    textAlignVertical: 'top',
  },
  typeButtons: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 8,
  },
  typeButton: {
    flex: 1,
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    backgroundColor: '#16213e',
    borderWidth: 1,
    borderColor: '#2a3f5f',
    alignItems: 'center',
  },
  typeButtonActive: {
    backgroundColor: '#D4AF37',
    borderColor: '#D4AF37',
  },
  typeButtonText: {
    color: '#999',
    fontSize: 14,
    fontWeight: '600',
  },
  typeButtonTextActive: {
    color: '#1a1a2e',
  },
  smallTypeButton: {
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
    backgroundColor: '#16213e',
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  smallTypeButtonText: {
    color: '#999',
    fontSize: 12,
    fontWeight: '600',
  },
  questionCard: {
    backgroundColor: '#16213e',
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#2a3f5f',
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
    color: '#fff',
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
  },
  checkboxLabel: {
    marginLeft: 8,
    fontSize: 14,
    color: '#fff',
  },
  createButton: {
    backgroundColor: '#D4AF37',
    marginHorizontal: 24,
    marginVertical: 24,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  createButtonDisabled: {
    opacity: 0.6,
  },
  createButtonText: {
    color: '#1a1a2e',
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
    backgroundColor: '#1B5E20',
    marginHorizontal: 24,
    marginTop: 16,
    padding: 12,
    borderRadius: 8,
    gap: 8,
  },
  successText: {
    color: '#4CAF50',
    fontSize: 14,
    fontWeight: '600',
    flex: 1,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#3E1A1A',
    marginHorizontal: 24,
    marginTop: 16,
    padding: 12,
    borderRadius: 8,
    gap: 8,
  },
  errorText: {
    color: '#F44336',
    fontSize: 14,
    fontWeight: '600',
    flex: 1,
  },
});