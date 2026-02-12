import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  TextInput,
  Alert,
  Modal,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { assessmentAPI } from '../../services/api';

export default function Assessments() {
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [assessments, setAssessments] = useState<any[]>([]);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedAssessment, setSelectedAssessment] = useState<any>(null);
  const [editMode, setEditMode] = useState(false);

  // Form state
  const [formData, setFormData] = useState({
    month: new Date().getMonth() + 1,
    year: new Date().getFullYear(),
    quantitative: {
      gold_jewellery_sales: '',
      studded_jewellery_sales: '',
      investment_scheme: '',
      converting_sales: '',
      after_sales_service: '',
    },
    qualitative: {
      team_player: '',
      behavior: '',
      communication: '',
    },
    employee_comments: '',
  });

  const loadAssessments = async () => {
    if (!user) return;

    try {
      const response = await assessmentAPI.getEmployeeAssessments(user.employee_id);
      setAssessments(response.data);
    } catch (error) {
      console.error('Error loading assessments:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadAssessments();
  }, [user]);

  const onRefresh = () => {
    setRefreshing(true);
    loadAssessments();
  };

  const getMonthName = (month: number) => {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return months[month - 1];
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'approved': return '#4CAF50';
      case 'submitted': return '#FF9800';
      case 'rejected': return '#F44336';
      default: return '#666';
    }
  };

  const handleCreateAssessment = async () => {
    try {
      const data = {
        employee_id: user?.employee_id,
        month: formData.month,
        year: formData.year,
        quantitative: {
          gold_jewellery_sales: parseFloat(formData.quantitative.gold_jewellery_sales) || 0,
          studded_jewellery_sales: parseFloat(formData.quantitative.studded_jewellery_sales) || 0,
          investment_scheme: parseFloat(formData.quantitative.investment_scheme) || 0,
          converting_sales: parseFloat(formData.quantitative.converting_sales) || 0,
          after_sales_service: parseFloat(formData.quantitative.after_sales_service) || 0,
        },
        qualitative: {
          team_player: parseFloat(formData.qualitative.team_player) || 0,
          behavior: parseFloat(formData.qualitative.behavior) || 0,
          communication: parseFloat(formData.qualitative.communication) || 0,
        },
        employee_comments: formData.employee_comments,
      };

      await assessmentAPI.createAssessment(data);
      Alert.alert('Success', 'Assessment created successfully');
      setShowCreateModal(false);
      resetForm();
      loadAssessments();
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create assessment');
    }
  };

  const handleSubmitAssessment = async (id: string) => {
    Alert.alert(
      'Submit Assessment',
      'Are you sure you want to submit this assessment? You won\'t be able to edit it after submission.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Submit',
          onPress: async () => {
            try {
              await assessmentAPI.submitAssessment(id);
              Alert.alert('Success', 'Assessment submitted for review');
              loadAssessments();
            } catch (error: any) {
              Alert.alert('Error', error.response?.data?.detail || 'Failed to submit assessment');
            }
          },
        },
      ]
    );
  };

  const resetForm = () => {
    setFormData({
      month: new Date().getMonth() + 1,
      year: new Date().getFullYear(),
      quantitative: {
        gold_jewellery_sales: '',
        studded_jewellery_sales: '',
        investment_scheme: '',
        converting_sales: '',
        after_sales_service: '',
      },
      qualitative: {
        team_player: '',
        behavior: '',
        communication: '',
      },
      employee_comments: '',
    });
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
        <Text style={styles.headerTitle}>My Assessments</Text>
        {/* Only show add button for roles that can fill self-assessments */}
        {/* HR and COO create forms via HR Panel, Chairman/MD only review */}
        {!['hr', 'coo', 'chairman'].includes(user?.role || '') && (
          <TouchableOpacity
            style={styles.addButton}
            onPress={() => setShowCreateModal(true)}
          >
            <Ionicons name="add" size={24} color="#1a1a2e" />
          </TouchableOpacity>
        )}
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#D4AF37" />
        }
      >
        {assessments.length === 0 ? (
          <View style={styles.emptyContainer}>
            <Ionicons name="document-text-outline" size={64} color="#666" />
            <Text style={styles.emptyText}>No assessments yet</Text>
            <Text style={styles.emptySubtext}>
              {['hr', 'coo'].includes(user?.role || '') 
                ? 'Create assessment forms from HR Panel'
                : ['chairman'].includes(user?.role || '')
                  ? 'Assessments pending review will appear here'
                  : 'Your assigned assessments will appear here'}
            </Text>
          </View>
        ) : (
          assessments.map((assessment) => (
            <View key={assessment.id} style={styles.assessmentCard}>
              <View style={styles.cardHeader}>
                <View>
                  <Text style={styles.cardMonth}>{getMonthName(assessment.month)} {assessment.year}</Text>
                  <Text style={styles.cardScore}>Score: {assessment.total_score}/100</Text>
                </View>
                <View style={[styles.statusBadge, { backgroundColor: getStatusColor(assessment.status) }]}>
                  <Text style={styles.statusText}>{assessment.status.toUpperCase()}</Text>
                </View>
              </View>

              <View style={styles.scoreBreakdown}>
                <View style={styles.scoreItem}>
                  <Text style={styles.scoreLabel}>Quantitative</Text>
                  <Text style={styles.scoreValue}>{assessment.quantitative_total}/70</Text>
                </View>
                <View style={styles.scoreItem}>
                  <Text style={styles.scoreLabel}>Qualitative</Text>
                  <Text style={styles.scoreValue}>{assessment.qualitative_total}/30</Text>
                </View>
              </View>

              {assessment.status === 'draft' && (
                <TouchableOpacity
                  style={styles.submitButton}
                  onPress={() => handleSubmitAssessment(assessment.id)}
                >
                  <Text style={styles.submitButtonText}>Submit for Review</Text>
                </TouchableOpacity>
              )}

              {assessment.ai_insights && (
                <View style={styles.insightsContainer}>
                  <Text style={styles.insightsTitle}>AI Insights</Text>
                  <Text style={styles.insightsText}>{assessment.ai_insights}</Text>
                </View>
              )}

              {assessment.manager_comments && (
                <View style={styles.commentsContainer}>
                  <Text style={styles.commentsTitle}>Manager Feedback</Text>
                  <Text style={styles.commentsText}>{assessment.manager_comments}</Text>
                </View>
              )}
            </View>
          ))
        )}
      </ScrollView>

      {/* Create Assessment Modal */}
      <Modal
        visible={showCreateModal}
        animationType="slide"
        transparent
        onRequestClose={() => setShowCreateModal(false)}
      >
        <KeyboardAvoidingView
          behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
          style={styles.modalContainer}
        >
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>New Assessment</Text>
              <TouchableOpacity onPress={() => setShowCreateModal(false)}>
                <Ionicons name="close" size={28} color="#fff" />
              </TouchableOpacity>
            </View>

            <ScrollView style={styles.modalScroll}>
              {/* Period Selection */}
              <Text style={styles.sectionTitle}>Period</Text>
              <View style={styles.periodRow}>
                <View style={styles.periodInput}>
                  <Text style={styles.inputLabel}>Month</Text>
                  <TextInput
                    style={styles.input}
                    value={formData.month.toString()}
                    onChangeText={(text) => setFormData({ ...formData, month: parseInt(text) || 1 })}
                    keyboardType="number-pad"
                    placeholder="1-12"
                    placeholderTextColor="#666"
                  />
                </View>
                <View style={styles.periodInput}>
                  <Text style={styles.inputLabel}>Year</Text>
                  <TextInput
                    style={styles.input}
                    value={formData.year.toString()}
                    onChangeText={(text) => setFormData({ ...formData, year: parseInt(text) || 2025 })}
                    keyboardType="number-pad"
                    placeholder="2025"
                    placeholderTextColor="#666"
                  />
                </View>
              </View>

              {/* Quantitative Metrics */}
              <Text style={styles.sectionTitle}>Quantitative (70 marks)</Text>
              
              <Text style={styles.inputLabel}>Gold Jewellery Sales (out of 15)</Text>
              <TextInput
                style={styles.input}
                value={formData.quantitative.gold_jewellery_sales}
                onChangeText={(text) => setFormData({
                  ...formData,
                  quantitative: { ...formData.quantitative, gold_jewellery_sales: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-15"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>Studded Jewellery Sales (out of 15)</Text>
              <TextInput
                style={styles.input}
                value={formData.quantitative.studded_jewellery_sales}
                onChangeText={(text) => setFormData({
                  ...formData,
                  quantitative: { ...formData.quantitative, studded_jewellery_sales: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-15"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>Investment Scheme (out of 15)</Text>
              <TextInput
                style={styles.input}
                value={formData.quantitative.investment_scheme}
                onChangeText={(text) => setFormData({
                  ...formData,
                  quantitative: { ...formData.quantitative, investment_scheme: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-15"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>Converting Sales (out of 15)</Text>
              <TextInput
                style={styles.input}
                value={formData.quantitative.converting_sales}
                onChangeText={(text) => setFormData({
                  ...formData,
                  quantitative: { ...formData.quantitative, converting_sales: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-15"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>After Sales Service (out of 10)</Text>
              <TextInput
                style={styles.input}
                value={formData.quantitative.after_sales_service}
                onChangeText={(text) => setFormData({
                  ...formData,
                  quantitative: { ...formData.quantitative, after_sales_service: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-10"
                placeholderTextColor="#666"
              />

              {/* Qualitative Metrics */}
              <Text style={styles.sectionTitle}>Qualitative (30 marks)</Text>

              <Text style={styles.inputLabel}>Team Player (out of 10)</Text>
              <TextInput
                style={styles.input}
                value={formData.qualitative.team_player}
                onChangeText={(text) => setFormData({
                  ...formData,
                  qualitative: { ...formData.qualitative, team_player: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-10"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>Behavior (out of 10)</Text>
              <TextInput
                style={styles.input}
                value={formData.qualitative.behavior}
                onChangeText={(text) => setFormData({
                  ...formData,
                  qualitative: { ...formData.qualitative, behavior: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-10"
                placeholderTextColor="#666"
              />

              <Text style={styles.inputLabel}>Communication (out of 10)</Text>
              <TextInput
                style={styles.input}
                value={formData.qualitative.communication}
                onChangeText={(text) => setFormData({
                  ...formData,
                  qualitative: { ...formData.qualitative, communication: text },
                })}
                keyboardType="decimal-pad"
                placeholder="0-10"
                placeholderTextColor="#666"
              />

              {/* Comments */}
              <Text style={styles.inputLabel}>Your Comments</Text>
              <TextInput
                style={[styles.input, styles.textArea]}
                value={formData.employee_comments}
                onChangeText={(text) => setFormData({ ...formData, employee_comments: text })}
                multiline
                numberOfLines={4}
                placeholder="Share your achievements and notes..."
                placeholderTextColor="#666"
              />

              <TouchableOpacity
                style={styles.createButton}
                onPress={handleCreateAssessment}
              >
                <Text style={styles.createButtonText}>Create Assessment</Text>
              </TouchableOpacity>
            </ScrollView>
          </View>
        </KeyboardAvoidingView>
      </Modal>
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
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 24,
    paddingVertical: 16,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
  },
  addButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: '#D4AF37',
    alignItems: 'center',
    justifyContent: 'center',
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
  emptyContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    paddingTop: 100,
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
  },
  assessmentCard: {
    backgroundColor: '#16213e',
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 16,
  },
  cardMonth: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#fff',
  },
  cardScore: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#D4AF37',
    marginTop: 4,
  },
  statusBadge: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  statusText: {
    color: '#fff',
    fontSize: 11,
    fontWeight: 'bold',
  },
  scoreBreakdown: {
    flexDirection: 'row',
    gap: 16,
    marginBottom: 16,
  },
  scoreItem: {
    flex: 1,
    backgroundColor: '#1a1a2e',
    padding: 12,
    borderRadius: 8,
  },
  scoreLabel: {
    fontSize: 12,
    color: '#999',
    marginBottom: 4,
  },
  scoreValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#fff',
  },
  submitButton: {
    backgroundColor: '#D4AF37',
    padding: 14,
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 8,
  },
  submitButtonText: {
    color: '#1a1a2e',
    fontSize: 16,
    fontWeight: 'bold',
  },
  insightsContainer: {
    backgroundColor: '#1a1a2e',
    padding: 12,
    borderRadius: 8,
    marginTop: 12,
  },
  insightsTitle: {
    fontSize: 14,
    fontWeight: 'bold',
    color: '#D4AF37',
    marginBottom: 8,
  },
  insightsText: {
    fontSize: 13,
    color: '#ccc',
    lineHeight: 20,
  },
  commentsContainer: {
    backgroundColor: '#1a1a2e',
    padding: 12,
    borderRadius: 8,
    marginTop: 12,
  },
  commentsTitle: {
    fontSize: 14,
    fontWeight: 'bold',
    color: '#4CAF50',
    marginBottom: 8,
  },
  commentsText: {
    fontSize: 13,
    color: '#ccc',
    lineHeight: 20,
  },
  modalContainer: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#16213e',
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    height: '90%',
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 24,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#fff',
  },
  modalScroll: {
    flex: 1,
    padding: 24,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#D4AF37',
    marginTop: 16,
    marginBottom: 12,
  },
  periodRow: {
    flexDirection: 'row',
    gap: 12,
  },
  periodInput: {
    flex: 1,
  },
  inputLabel: {
    fontSize: 14,
    color: '#999',
    marginBottom: 8,
    marginTop: 12,
  },
  input: {
    backgroundColor: '#1a1a2e',
    borderWidth: 1,
    borderColor: '#2a3f5f',
    borderRadius: 8,
    padding: 12,
    color: '#fff',
    fontSize: 16,
  },
  textArea: {
    height: 100,
    textAlignVertical: 'top',
  },
  createButton: {
    backgroundColor: '#D4AF37',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 24,
    marginBottom: 32,
  },
  createButtonText: {
    color: '#1a1a2e',
    fontSize: 18,
    fontWeight: 'bold',
  },
});