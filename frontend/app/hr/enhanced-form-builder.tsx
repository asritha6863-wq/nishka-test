import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TextInput,
  TouchableOpacity,
  Alert,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { formAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';

// Product categories for Nishka Jewellery
const PRODUCT_CATEGORIES = [
  { id: 'gold', name: 'Gold', unit: 'grams', hasGP: true },
  { id: 'diamond', name: 'Diamond', unit: 'aed' },
  { id: 'precia', name: 'Precia', unit: 'grams' },
  { id: 'uncut', name: 'Uncut Diamond', unit: 'grams' },
  { id: 'platinum', name: 'Platinum', unit: 'grams' },
  { id: 'silver', name: 'Silver', unit: 'grams' },
  { id: 'scheme', name: 'Scheme', unit: 'numbers' },
  { id: 'leads', name: 'Customer Leads', unit: 'numbers' },
  { id: 'google_reviews', name: 'Google Reviews', unit: 'numbers' },
];

const EXPENSE_CATEGORIES = [
  { id: 'marketing', name: 'Marketing Budget' },
  { id: 'salary', name: 'Salary Budget' },
  { id: 'rent', name: 'Rent' },
  { id: 'tea_refreshment', name: 'Tea & Refreshments' },
];

interface Question {
  question_text: string;
  question_type: string;
  product_category?: string;
  measurement_unit?: string;
  max_marks: string;
  weightage: string;
  is_mandatory: boolean;
  rating_scale?: string;
  options?: string[];
  cap_percentage?: string;
  optimal_min?: string;
  optimal_max?: string;
  overspend_max?: string;
  overspend_marks_percentage?: string;
}

export default function EnhancedFormBuilder() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<'sales' | 'expense' | 'qualitative'>('sales');
  
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    form_type: 'monthly',
  });
  
  const [questions, setQuestions] = useState<Question[]>([]);
  
  // Quick add all sales targets
  const addAllSalesTargets = () => {
    const salesQuestions: Question[] = [];
    
    PRODUCT_CATEGORIES.forEach((category) => {
      // Main product target
      salesQuestions.push({
        question_text: `${category.name} Sales Target`,
        question_type: 'sales_target',
        product_category: category.id,
        measurement_unit: category.unit,
        max_marks: category.id === 'gold' || category.id === 'diamond' ? '15' : '10',
        weightage: '1.0',
        is_mandatory: true,
        cap_percentage: '120',
      });
      
      // Add GP for gold
      if (category.hasGP) {
        salesQuestions.push({
          question_text: `${category.name} Gross Profit (GP) Target`,
          question_type: 'gp_target',
          product_category: `${category.id}_gp`,
          measurement_unit: 'aed',
          max_marks: '10',
          weightage: '1.0',
          is_mandatory: true,
          cap_percentage: '120',
        });
      }
    });
    
    setQuestions([...questions, ...salesQuestions]);
    Alert.alert('Success', `Added ${salesQuestions.length} sales target questions!`);
  };
  
  // Quick add all expense targets
  const addAllExpenseTargets = () => {
    const expenseQuestions: Question[] = EXPENSE_CATEGORIES.map((category) => ({
      question_text: `${category.name} - Actual Spend`,
      question_type: 'expense_target',
      product_category: category.id,
      measurement_unit: 'aed',
      max_marks: '5',
      weightage: '1.0',
      is_mandatory: true,
      optimal_min: '90',
      optimal_max: '100',
      overspend_max: '150',
      overspend_marks_percentage: '75',
    }));
    
    setQuestions([...questions, ...expenseQuestions]);
    Alert.alert('Success', `Added ${expenseQuestions.length} expense questions!`);
  };
  
  // Add custom question
  const addCustomQuestion = () => {
    setQuestions([...questions, {
      question_text: '',
      question_type: 'text',
      max_marks: '',
      weightage: '1.0',
      is_mandatory: true,
    }]);
  };
  
  const removeQuestion = (index: number) => {
    const newQuestions = questions.filter((_, i) => i !== index);
    setQuestions(newQuestions);
  };
  
  const updateQuestion = (index: number, field: string, value: any) => {
    const newQuestions = [...questions];
    newQuestions[index] = { ...newQuestions[index], [field]: value };
    setQuestions(newQuestions);
  };
  
  const calculateTotalMarks = () => {
    return questions.reduce((sum, q) => sum + (parseFloat(q.max_marks) || 0), 0);
  };
  
  const handleCreate = async () => {
    // Validation
    if (!formData.title || !formData.description) {
      Alert.alert('Error', 'Please fill form title and description');
      return;
    }
    
    if (questions.length === 0) {
      Alert.alert('Error', 'Please add at least one question');
      return;
    }
    
    const invalidQuestions = questions.filter(q => !q.question_text || !q.max_marks);
    if (invalidQuestions.length > 0) {
      Alert.alert('Error', 'Please fill all question details');
      return;
    }
    
    const totalMarks = calculateTotalMarks();
    if (totalMarks !== 100) {
      Alert.alert(
        'Warning',
        `Total marks is ${totalMarks}. It should ideally be 100 for proper scoring. Continue anyway?`,
        [
          { text: 'Cancel', style: 'cancel' },
          { text: 'Continue', onPress: () => createForm() },
        ]
      );
    } else {
      createForm();
    }
  };
  
  const createForm = async () => {
    setLoading(true);
    try {
      const transformedQuestions = questions.map((q, index) => ({
        question_text: q.question_text,
        question_type: q.question_type,
        max_marks: parseFloat(q.max_marks),
        weightage: parseFloat(q.weightage),
        is_mandatory: q.is_mandatory,
        order_index: index,
        ...(q.product_category && { product_category: q.product_category }),
        ...(q.measurement_unit && { measurement_unit: q.measurement_unit }),
        ...(q.question_type === 'rating' && { rating_scale: parseInt(q.rating_scale || '5') }),
        ...(q.question_type === 'multiple_choice' && { options: q.options || [] }),
        ...(q.cap_percentage && { cap_percentage: parseFloat(q.cap_percentage) }),
        ...(q.optimal_min && { optimal_min: parseFloat(q.optimal_min) }),
        ...(q.optimal_max && { optimal_max: parseFloat(q.optimal_max) }),
        ...(q.overspend_max && { overspend_max: parseFloat(q.overspend_max) }),
        ...(q.overspend_marks_percentage && { overspend_marks_percentage: parseFloat(q.overspend_marks_percentage) }),
      }));
      
      const payload = {
        ...formData,
        questions: transformedQuestions,
      };
      
      await formAPI.createForm(payload, user?.employee_id || '');
      Alert.alert('Success', 'Performance form created successfully!');
      router.back();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create form');
    } finally {
      setLoading(false);
    }
  };
  
  const getSalesQuestions = () => questions.filter(q => 
    q.question_type === 'sales_target' || q.question_type === 'gp_target'
  );
  
  const getExpenseQuestions = () => questions.filter(q => 
    q.question_type === 'expense_target'
  );
  
  const getQualitativeQuestions = () => questions.filter(q => 
    q.question_type === 'text' || q.question_type === 'rating' || q.question_type === 'multiple_choice'
  );
  
  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name=\"arrow-back\" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Enhanced Form Builder</Text>
      </View>
      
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
              placeholder=\"e.g., February 2025 Performance Review\"
              placeholderTextColor={Colors.textDisabled}
            />
            
            <Text style={styles.label}>Description *</Text>
            <TextInput
              style={[styles.input, styles.textArea]}
              value={formData.description}
              onChangeText={(text) => setFormData({ ...formData, description: text })}
              placeholder=\"Brief description of this review\"
              placeholderTextColor={Colors.textDisabled}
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
          
          {/* Quick Add Sections */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Quick Add Questions</Text>
            
            <TouchableOpacity style={styles.quickAddButton} onPress={addAllSalesTargets}>
              <Ionicons name=\"flash\" size={20} color={Colors.white} />
              <Text style={styles.quickAddText}>Add All 9 Sales Targets (+ Gold GP)</Text>
            </TouchableOpacity>
            
            <TouchableOpacity style={styles.quickAddButton} onPress={addAllExpenseTargets}>
              <Ionicons name=\"wallet\" size={20} color={Colors.white} />
              <Text style={styles.quickAddText}>Add All 4 Expense Targets</Text>
            </TouchableOpacity>
            
            <TouchableOpacity style={styles.quickAddButtonOutline} onPress={addCustomQuestion}>
              <Ionicons name=\"add\" size={20} color={Colors.primary} />
              <Text style={styles.quickAddTextOutline}>Add Custom Question</Text>
            </TouchableOpacity>
          </View>
          
          {/* Total Marks Summary */}
          <View style={styles.summaryCard}>
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Total Questions:</Text>
              <Text style={styles.summaryValue}>{questions.length}</Text>
            </View>
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Total Marks:</Text>
              <Text style={[
                styles.summaryValue,
                calculateTotalMarks() === 100 ? styles.summaryValueGood : styles.summaryValueWarning
              ]}>
                {calculateTotalMarks()}/100
              </Text>
            </View>
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Sales Targets:</Text>
              <Text style={styles.summaryValue}>{getSalesQuestions().length}</Text>
            </View>
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Expense Targets:</Text>
              <Text style={styles.summaryValue}>{getExpenseQuestions().length}</Text>
            </View>
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Qualitative:</Text>
              <Text style={styles.summaryValue}>{getQualitativeQuestions().length}</Text>
            </View>
          </View>
          
          {/* Questions List with Tabs */}
          <View style={styles.section}>
            <View style={styles.tabContainer}>
              <TouchableOpacity
                style={[styles.tab, activeTab === 'sales' && styles.tabActive]}
                onPress={() => setActiveTab('sales')}
              >
                <Text style={[styles.tabText, activeTab === 'sales' && styles.tabTextActive]}>
                  Sales ({getSalesQuestions().length})
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.tab, activeTab === 'expense' && styles.tabActive]}
                onPress={() => setActiveTab('expense')}
              >
                <Text style={[styles.tabText, activeTab === 'expense' && styles.tabTextActive]}>
                  Expense ({getExpenseQuestions().length})
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.tab, activeTab === 'qualitative' && styles.tabActive]}
                onPress={() => setActiveTab('qualitative')}
              >
                <Text style={[styles.tabText, activeTab === 'qualitative' && styles.tabTextActive]}>
                  Custom ({getQualitativeQuestions().length})
                </Text>
              </TouchableOpacity>
            </View>
            
            {/* Display filtered questions */}
            {activeTab === 'sales' && getSalesQuestions().map((q, index) => {
              const actualIndex = questions.indexOf(q);
              return (
                <View key={actualIndex} style={styles.questionCard}>
                  <View style={styles.questionHeader}>
                    <Text style={styles.questionTitle}>{q.question_text}</Text>
                    <TouchableOpacity onPress={() => removeQuestion(actualIndex)}>
                      <Ionicons name=\"close-circle\" size={24} color={Colors.error} />
                    </TouchableOpacity>
                  </View>
                  <View style={styles.questionDetails}>
                    <Text style={styles.questionDetail}>Type: {q.question_type}</Text>
                    <Text style={styles.questionDetail}>Marks: {q.max_marks}</Text>
                    <Text style={styles.questionDetail}>Cap: {q.cap_percentage}%</Text>
                  </View>
                </View>
              );
            })}
            
            {activeTab === 'expense' && getExpenseQuestions().map((q, index) => {
              const actualIndex = questions.indexOf(q);
              return (
                <View key={actualIndex} style={styles.questionCard}>
                  <View style={styles.questionHeader}>
                    <Text style={styles.questionTitle}>{q.question_text}</Text>
                    <TouchableOpacity onPress={() => removeQuestion(actualIndex)}>
                      <Ionicons name=\"close-circle\" size={24} color={Colors.error} />
                    </TouchableOpacity>
                  </View>
                  <View style={styles.questionDetails}>
                    <Text style={styles.questionDetail}>Type: {q.question_type}</Text>
                    <Text style={styles.questionDetail}>Marks: {q.max_marks}</Text>
                    <Text style={styles.questionDetail}>Optimal: {q.optimal_min}-{q.optimal_max}%</Text>
                  </View>
                </View>
              );
            })}
            
            {activeTab === 'qualitative' && getQualitativeQuestions().length === 0 && (
              <View style={styles.emptyState}>
                <Ionicons name=\"document-text-outline\" size={48} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No custom questions yet</Text>
                <TouchableOpacity style={styles.emptyButton} onPress={addCustomQuestion}>
                  <Text style={styles.emptyButtonText}>Add Custom Question</Text>
                </TouchableOpacity>
              </View>
            )}
          </View>
          
          <TouchableOpacity
            style={[styles.createButton, loading && styles.createButtonDisabled]}
            onPress={handleCreate}
            disabled={loading}
          >
            <Text style={styles.createButtonText}>
              {loading ? 'Creating Form...' : 'Create Performance Form'}
            </Text>
          </TouchableOpacity>
        </ScrollView>
      </KeyboardAvoidingView>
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
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    marginRight: 16,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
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
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.primary,
    marginBottom: 16,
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
    gap: 8,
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
  quickAddButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    padding: 16,
    borderRadius: 12,
    marginBottom: 12,
    gap: 8,
  },
  quickAddText: {
    color: Colors.white,
    fontSize: 15,
    fontWeight: '600',
  },
  quickAddButtonOutline: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'transparent',
    borderWidth: 2,
    borderColor: Colors.primary,
    padding: 16,
    borderRadius: 12,
    gap: 8,
  },
  quickAddTextOutline: {
    color: Colors.primary,
    fontSize: 15,
    fontWeight: '600',
  },
  summaryCard: {
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 24,
    padding: 20,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 16,
  },
  summaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  summaryLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  summaryValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  summaryValueGood: {
    color: Colors.success,
  },
  summaryValueWarning: {
    color: Colors.warning,
  },
  tabContainer: {
    flexDirection: 'row',
    gap: 8,
    marginBottom: 16,
  },
  tab: {
    flex: 1,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  tabActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  tabText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '600',
  },
  tabTextActive: {
    color: Colors.white,
  },
  questionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  questionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 12,
  },
  questionTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginRight: 8,
  },
  questionDetails: {
    flexDirection: 'row',
    gap: 16,
  },
  questionDetail: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
    marginBottom: 16,
  },
  emptyButton: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 20,
    paddingVertical: 10,
    borderRadius: 8,
  },
  emptyButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  createButton: {
    backgroundColor: Colors.primary,
    marginHorizontal: 24,
    marginVertical: 24,
    padding: 18,
    borderRadius: 12,
    alignItems: 'center',
    shadowColor: Colors.primary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 4,
  },
  createButtonDisabled: {
    opacity: 0.6,
  },
  createButtonText: {
    color: Colors.white,
    fontSize: 18,
    fontWeight: 'bold',
  },
});