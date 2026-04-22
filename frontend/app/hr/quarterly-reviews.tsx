import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

interface QuarterlyForm {
  form_id: string;
  title: string;
  quarter: string;
  year: number;
  status: string;
  questions: any[];
  created_at: string;
}

const QUARTERS = ['Q1', 'Q2', 'Q3', 'Q4'];

export default function QuarterlyReviews() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [forms, setForms] = useState<QuarterlyForm[]>([]);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [selectedQuarter, setSelectedQuarter] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newFormTitle, setNewFormTitle] = useState('');
  const [creating, setCreating] = useState(false);

  const years = [2024, 2025, 2026];

  useEffect(() => {
    loadForms();
  }, [selectedYear]);

  const loadForms = async () => {
    setLoading(true);
    try {
      const res = await api.get(`/forms?form_type=quarterly&year=${selectedYear}`);
      setForms(res.data || []);
    } catch (error) {
      console.error('Error loading quarterly forms:', error);
      setForms([]);
    } finally {
      setLoading(false);
    }
  };

  const getCurrentQuarter = () => {
    const month = new Date().getMonth();
    if (month < 3) return 'Q1';
    if (month < 6) return 'Q2';
    if (month < 9) return 'Q3';
    return 'Q4';
  };

  const getQuarterStatus = (quarter: string) => {
    const form = forms.find(f => f.quarter === quarter);
    if (!form) return 'not_created';
    return form.status;
  };

  const getQuarterColor = (status: string) => {
    switch (status) {
      case 'published': return Colors.success;
      case 'approved': return Colors.info;
      case 'pending': return Colors.warning;
      case 'draft': return '#9E9E9E';
      default: return Colors.border;
    }
  };

  const handleCreateForm = async (quarter: string) => {
    if (!newFormTitle.trim()) {
      Alert.alert('Error', 'Please enter a form title');
      return;
    }

    if (!user?.employee_id) {
      Alert.alert('Error', 'User not authenticated');
      return;
    }

    setCreating(true);
    try {
      const res = await api.post(`/forms?created_by=${user.employee_id}`, {
        title: newFormTitle || `${quarter} ${selectedYear} Performance Review`,
        description: `Quarterly performance review for ${quarter} ${selectedYear}`,
        form_type: 'quarterly',
        quarter: quarter,
        year: selectedYear,
        quantitative_weightage: 30,
        qualitative_weightage: 70, // Default weightage for quarterly reviews
        questions: [],
        status: 'draft',
      });
      
      Alert.alert('Success', 'Quarterly form created! Add questions to complete it.');
      setShowCreateModal(false);
      setNewFormTitle('');
      setSelectedQuarter(null);
      
      // Navigate to edit form to add questions
      router.push(`/hr/edit-form?form_id=${res.data.form_id}`);
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to create form');
    } finally {
      setCreating(false);
    }
  };

  const navigateToForm = (form: QuarterlyForm) => {
    if (form.status === 'draft') {
      router.push(`/hr/edit-form?form_id=${form.form_id}`);
    } else {
      router.push(`/hr/publish-form?form_id=${form.form_id}`);
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading Quarterly Reviews...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <View>
          <Text style={styles.headerTitle}>Quarterly Performance Reviews</Text>
          <Text style={styles.headerSubtitle}>Comprehensive Performance Assessments</Text>
        </View>
      </View>

      {/* Year Selector */}
      <View style={styles.yearSelector}>
        {years.map(year => (
          <TouchableOpacity
            key={year}
            style={[styles.yearBtn, selectedYear === year && styles.yearBtnActive]}
            onPress={() => setSelectedYear(year)}
          >
            <Text style={[styles.yearBtnText, selectedYear === year && styles.yearBtnTextActive]}>
              {year}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Info Card */}
        <View style={styles.infoCard}>
          <Ionicons name="clipboard-outline" size={24} color={Colors.textPrimary} />
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={styles.infoTitle}>About Quarterly Reviews</Text>
            <Text style={styles.infoText}>
              Quarterly reviews assess overall performance including both measurable targets and 
              behavioral competencies like communication, teamwork, and leadership. These are conducted every 3 months.
            </Text>
          </View>
        </View>

        {/* Quarters Grid */}
        <Text style={styles.sectionTitle}>📅 {selectedYear} Quarters</Text>
        
        <View style={styles.quartersGrid}>
          {QUARTERS.map(quarter => {
            const status = getQuarterStatus(quarter);
            const form = forms.find(f => f.quarter === quarter);
            const isCurrent = quarter === getCurrentQuarter() && selectedYear === new Date().getFullYear();
            
            return (
              <TouchableOpacity
                key={quarter}
                style={[
                  styles.quarterCard,
                  isCurrent && styles.quarterCardCurrent,
                  status !== 'not_created' && { borderColor: getQuarterColor(status) }
                ]}
                onPress={() => {
                  if (form) {
                    navigateToForm(form);
                  } else {
                    setSelectedQuarter(quarter);
                    setNewFormTitle(`${quarter} ${selectedYear} Performance Review`);
                    setShowCreateModal(true);
                  }
                }}
              >
                <View style={[styles.quarterBadge, { backgroundColor: getQuarterColor(status) }]}>
                  <Text style={styles.quarterBadgeText}>{quarter}</Text>
                </View>
                
                <Text style={styles.quarterPeriod}>
                  {quarter === 'Q1' && 'Jan - Mar'}
                  {quarter === 'Q2' && 'Apr - Jun'}
                  {quarter === 'Q3' && 'Jul - Sep'}
                  {quarter === 'Q4' && 'Oct - Dec'}
                </Text>
                
                {isCurrent && (
                  <View style={styles.currentBadge}>
                    <Text style={styles.currentBadgeText}>CURRENT</Text>
                  </View>
                )}
                
                <Text style={styles.quarterStatus}>
                  {status === 'not_created' ? '➕ Create' : 
                   status === 'draft' ? '📝 Draft' :
                   status === 'pending' ? '⏳ Pending' :
                   status === 'approved' ? '✅ Approved' :
                   status === 'published' ? '📢 Published' : status}
                </Text>
                
                {form && (
                  <Text style={styles.formTitle} numberOfLines={1}>
                    {form.title}
                  </Text>
                )}
              </TouchableOpacity>
            );
          })}
        </View>

        {/* Existing Forms List */}
        {forms.length > 0 && (
          <>
            <Text style={styles.sectionTitle}>📄 All Quarterly Forms</Text>
            {forms.map(form => (
              <TouchableOpacity
                key={form.form_id}
                style={styles.formCard}
                onPress={() => navigateToForm(form)}
              >
                <View style={{ flex: 1 }}>
                  <Text style={styles.formCardTitle}>{form.title}</Text>
                  <Text style={styles.formCardMeta}>
                    {form.quarter} {form.year} • {form.questions?.length || 0} questions
                  </Text>
                </View>
                <View style={[styles.statusBadge, { backgroundColor: getQuarterColor(form.status) }]}>
                  <Text style={styles.statusBadgeText}>{form.status.toUpperCase()}</Text>
                </View>
              </TouchableOpacity>
            ))}
          </>
        )}

        <View style={{ height: 100 }} />
      </ScrollView>

      {/* Create Modal */}
      {showCreateModal && (
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Create {selectedQuarter} Review</Text>
            <Text style={styles.modalSubtitle}>
              This will create a performance review form with both quantitative and qualitative questions
            </Text>
            
            <Text style={styles.label}>Form Title</Text>
            <TextInput
              style={styles.input}
              value={newFormTitle}
              onChangeText={setNewFormTitle}
              placeholder="Enter form title"
              placeholderTextColor={Colors.textDisabled}
            />
            
            <View style={styles.modalButtons}>
              <TouchableOpacity
                style={[styles.modalBtn, styles.cancelBtn]}
                onPress={() => {
                  setShowCreateModal(false);
                  setSelectedQuarter(null);
                }}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, styles.createBtn]}
                onPress={() => handleCreateForm(selectedQuarter!)}
                disabled={creating}
              >
                {creating ? (
                  <ActivityIndicator size="small" color={Colors.white} />
                ) : (
                  <Text style={styles.createBtnText}>Create Form</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    marginRight: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.primary,
  },
  headerSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  yearSelector: {
    flexDirection: 'row',
    padding: 16,
    gap: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  yearBtn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 10,
    backgroundColor: Colors.background,
    alignItems: 'center',
  },
  yearBtnActive: {
    backgroundColor: Colors.primary,
  },
  yearBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  yearBtnTextActive: {
    color: Colors.white,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  infoCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: '#E3F2FD',
    padding: 16,
    borderRadius: 12,
    marginBottom: 24,
  },
  infoTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: '#1976D2',
    marginBottom: 4,
  },
  infoText: {
    fontSize: 12,
    color: '#1976D2',
    lineHeight: 18,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  quartersGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 24,
  },
  quarterCard: {
    width: '48%',
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: Colors.border,
  },
  quarterCardCurrent: {
    borderColor: Colors.primary,
    backgroundColor: Colors.primary + '08',
  },
  quarterBadge: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
    marginBottom: 8,
  },
  quarterBadgeText: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.white,
  },
  quarterPeriod: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  currentBadge: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 4,
    marginBottom: 8,
  },
  currentBadgeText: {
    fontSize: 9,
    fontWeight: '700',
    color: Colors.white,
  },
  quarterStatus: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  formTitle: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  formCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    padding: 16,
    borderRadius: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formCardTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  formCardMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusBadgeText: {
    fontSize: 10,
    fontWeight: '700',
    color: Colors.white,
  },
  modalOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  modalContent: {
    backgroundColor: Colors.white,
    borderRadius: 16,
    padding: 24,
    width: '100%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  modalSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 24,
  },
  label: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  input: {
    backgroundColor: Colors.background,
    borderRadius: 10,
    padding: 14,
    fontSize: 14,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 24,
  },
  modalButtons: {
    flexDirection: 'row',
    gap: 12,
  },
  modalBtn: {
    flex: 1,
    paddingVertical: 14,
    borderRadius: 10,
    alignItems: 'center',
  },
  cancelBtn: {
    backgroundColor: Colors.background,
  },
  cancelBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  createBtn: {
    backgroundColor: Colors.primary,
  },
  createBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.white,
  },
});
