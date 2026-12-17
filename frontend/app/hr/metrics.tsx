import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useNavigation } from 'expo-router';
import { api, userAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';

import { BackButton } from '../../components/BackButton';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';
import { Ionicons } from '@expo/vector-icons';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface MetricType {
  id: string;
  name: string;
  label: string;
  icon: string;
  unit: string;
  placeholder: string;
}

const METRIC_TYPES: MetricType[] = [
  { id: 'google_review', name: 'google_review', label: 'Google Review', icon: 'star', unit: 'rating', placeholder: 'Enter rating (1-5)' },
  { id: 'lead', name: 'lead', label: 'Leads Generated', icon: 'people', unit: 'count', placeholder: 'Enter number of leads' },
  { id: 'customer_feedback', name: 'customer_feedback', label: 'Customer Feedback', icon: 'chatbubbles', unit: 'score', placeholder: 'Enter feedback score' },
  { id: 'training_hours', name: 'training_hours', label: 'Training Hours', icon: 'school', unit: 'hours', placeholder: 'Enter hours' },
  { id: 'attendance', name: 'attendance', label: 'Attendance', icon: 'calendar-outline', unit: 'percentage', placeholder: 'Enter percentage' },
];

export default function MetricsScreen() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [employees, setEmployees] = useState<any[]>([]);
  const [metrics, setMetrics] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  
  // Form state
  const [selectedEmployee, setSelectedEmployee] = useState<string>('');
  const [selectedMetricType, setSelectedMetricType] = useState<string>('google_review');
  const [metricValue, setMetricValue] = useState<string>('');
  const [metricDetails, setMetricDetails] = useState<string>('');
  const [metricDate, setMetricDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [showEmployeeList, setShowEmployeeList] = useState<boolean>(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      // Load employees
      const employeesRes = await userAPI.getAllUsers();
      setEmployees(employeesRes.data.filter((e: any) => e.role !== 'hr'));
      
      // Load recent metrics
      const metricsRes = await api.get('/metrics?limit=50');
      setMetrics(metricsRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
      showAlert('Error', 'Failed to load data');
    } finally {
      setLoading(false);
    }
  };

  const showAlert = (title: string, message: string, onOk?: () => void) => {
    if (Platform.OS === 'web') {
      window.alert(`${title}: ${message}`);
      if (onOk) onOk();
    } else {
      const Alert = require('react-native').Alert;
      Alert.alert(title, message, onOk ? [{ text: 'OK', onPress: onOk }] : undefined);
    }
  };

  const handleSubmit = async () => {
    if (!selectedEmployee) {
      showAlert('Error', 'Please select an employee');
      return;
    }
    if (!metricValue || isNaN(parseFloat(metricValue))) {
      showAlert('Error', 'Please enter a valid numeric value');
      return;
    }
    if (!metricDate) {
      showAlert('Error', 'Please select a date');
      return;
    }

    // Validation for specific metric types
    const value = parseFloat(metricValue);
    if (selectedMetricType === 'google_review' && (value < 1 || value > 5)) {
      showAlert('Error', 'Google Review rating must be between 1 and 5');
      return;
    }
    if (selectedMetricType === 'attendance' && (value < 0 || value > 100)) {
      showAlert('Error', 'Attendance must be between 0 and 100%');
      return;
    }

    setSubmitting(true);
    try {
      const employee = employees.find(e => e.employee_id === selectedEmployee);
      await api.post('/metrics', {
        employee_id: selectedEmployee,
        branch_id: employee?.branch_id || null,
        metric_type: selectedMetricType,
        value: value,
        details: metricDetails || null,
        date: new Date(metricDate).toISOString(),
      }, {
        params: { entered_by: user?.employee_id }
      });

      showAlert('Success', 'Metric added successfully!');
      
      // Reset form
      setSelectedEmployee('');
      setMetricValue('');
      setMetricDetails('');
      setShowModal(false);
      
      // Reload metrics
      loadData();
    } catch (error: any) {
      console.error('Error submitting metric:', error);
      showAlert('Error', error.response?.data?.detail || 'Failed to add metric');
    } finally {
      setSubmitting(false);
    }
  };

  const getMetricTypeInfo = (type: string): MetricType => {
    return METRIC_TYPES.find(m => m.name === type) || METRIC_TYPES[0];
  };

  const filteredEmployees = employees.filter(e => 
    e.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    e.employee_id.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const getSelectedEmployeeName = () => {
    const emp = employees.find(e => e.employee_id === selectedEmployee);
    return emp ? `${emp.name} (${emp.employee_id})` : 'Select Employee';
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="Additional Metrics" right={<HeaderActions><TouchableOpacity onPress={() => setShowModal(true)} style={styles.addButton}>
          <Ionicons name="add" size={24} color={Colors.primary} />
        </TouchableOpacity></HeaderActions>} />

      {/* Description */}
      <View style={styles.infoCard}>
        <Text style={{ fontSize: 20, color: Colors.info }}>ℹ️</Text>
        <Text style={styles.infoText}>
          Enter non-ERP metrics like Google Reviews, Leads, and other performance indicators for employees.
        </Text>
      </View>

      <ScrollView style={styles.scrollView}>
        {/* Metric Type Cards */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Add Metrics</Text>
          <View style={styles.metricTypeGrid}>
            {METRIC_TYPES.map((type) => (
              <TouchableOpacity
                key={type.id}
                style={styles.metricTypeCard}
                onPress={() => {
                  setSelectedMetricType(type.name);
                  setShowModal(true);
                }}
              >
                <View style={[styles.metricTypeIcon, { backgroundColor: Colors.primary + '20' }]}>
                  <Text style={{ fontSize: 24, color: Colors.primary }}>•</Text>
                </View>
                <Text style={styles.metricTypeLabel}>{type.label}</Text>
                <Text style={styles.metricTypeUnit}>{type.unit}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>

        {/* Recent Metrics */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Recent Entries</Text>
          {metrics.length === 0 ? (
            <View style={styles.emptyState}>
              <Ionicons name="trending-up-outline" size={24} color={Colors.textDisabled} />
              <Text style={styles.emptyStateText}>No metrics recorded yet</Text>
              <Text style={styles.emptyStateSubtext}>Tap the + button to add metrics</Text>
            </View>
          ) : (
            metrics.slice(0, 20).map((metric, index) => {
              const typeInfo = getMetricTypeInfo(metric.metric_type);
              const emp = employees.find(e => e.employee_id === metric.employee_id);
              return (
                <View key={metric.metric_id || index} style={styles.metricItem}>
                  <View style={[styles.metricIcon, { backgroundColor: Colors.primary + '20' }]}>
                    <Text style={{ fontSize: 20, color: Colors.primary }}>•</Text>
                  </View>
                  <View style={styles.metricInfo}>
                    <Text style={styles.metricEmployeeName}>{emp?.name || metric.employee_id}</Text>
                    <Text style={styles.metricType}>{typeInfo.label}</Text>
                    <Text style={styles.metricDate}>
                      {formatDateDDMMYYYY(metric.date)}
                    </Text>
                  </View>
                  <View style={styles.metricValueContainer}>
                    <Text style={styles.metricValueText}>{metric.value}</Text>
                    <Text style={styles.metricUnitText}>{typeInfo.unit}</Text>
                  </View>
                </View>
              );
            })
          )}
        </View>

        <View style={{ height: 100 }} />
      </ScrollView>

      {/* Add Metric Modal */}
      <Modal
        visible={showModal}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setShowModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Add Metric</Text>
              <TouchableOpacity onPress={() => setShowModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>

            <ScrollView style={styles.modalBody}>
              {/* Metric Type Selection */}
              <Text style={styles.label}>Metric Type</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.typeSelector}>
                {METRIC_TYPES.map((type) => (
                  <TouchableOpacity
                    key={type.id}
                    style={[
                      styles.typeChip,
                      selectedMetricType === type.name && styles.typeChipActive
                    ]}
                    onPress={() => setSelectedMetricType(type.name)}
                  >
                    <Text style={{ fontSize: 16, color: selectedMetricType === type.name ? Colors.white : Colors.textSecondary }}>•</Text>
                    <Text style={[
                      styles.typeChipText,
                      selectedMetricType === type.name && styles.typeChipTextActive
                    ]}>
                      {type.label}
                    </Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>

              {/* Employee Selection */}
              <Text style={styles.label}>Select Employee</Text>
              <TouchableOpacity 
                style={styles.employeeSelector}
                onPress={() => setShowEmployeeList(!showEmployeeList)}
              >
                <Text style={[
                  styles.employeeSelectorText,
                  !selectedEmployee && styles.employeeSelectorPlaceholder
                ]}>
                  {getSelectedEmployeeName()}
                </Text>
                <Text style={{ fontSize: 20, color: Colors.textSecondary }}>•</Text>
              </TouchableOpacity>

              {showEmployeeList && (
                <View style={styles.employeeListContainer}>
                  <TextInput
                    style={styles.searchInput}
                    placeholder="Search employees..."
                    placeholderTextColor={Colors.textDisabled}
                    value={searchQuery}
                    onChangeText={setSearchQuery}
                  />
                  <ScrollView style={styles.employeeList} nestedScrollEnabled>
                    {filteredEmployees.map((emp) => (
                      <TouchableOpacity
                        key={emp.employee_id}
                        style={[
                          styles.employeeOption,
                          selectedEmployee === emp.employee_id && styles.employeeOptionSelected
                        ]}
                        onPress={() => {
                          setSelectedEmployee(emp.employee_id);
                          setShowEmployeeList(false);
                          setSearchQuery('');
                        }}
                      >
                        <Text style={styles.employeeOptionName}>{emp.name}</Text>
                        <Text style={styles.employeeOptionId}>{emp.employee_id} - {emp.role}</Text>
                      </TouchableOpacity>
                    ))}
                  </ScrollView>
                </View>
              )}

              {/* Value Input */}
              <Text style={styles.label}>Value</Text>
              <TextInput
                style={styles.input}
                placeholder={getMetricTypeInfo(selectedMetricType).placeholder}
                placeholderTextColor={Colors.textDisabled}
                value={metricValue}
                onChangeText={setMetricValue}
                keyboardType="numeric"
              />

              {/* Date Input */}
              <Text style={styles.label}>Date</Text>
              <TextInput
                style={styles.input}
                placeholder="DD/MM/YYYY"
                placeholderTextColor={Colors.textDisabled}
                value={metricDate}
                onChangeText={setMetricDate}
              />

              {/* Details/Notes */}
              <Text style={styles.label}>Notes (Optional)</Text>
              <TextInput
                style={[styles.input, styles.textArea]}
                placeholder="Add any additional notes..."
                placeholderTextColor={Colors.textDisabled}
                value={metricDetails}
                onChangeText={setMetricDetails}
                multiline
                numberOfLines={3}
              />

              {/* Submit Button */}
              <TouchableOpacity
                style={[styles.submitButton, submitting && styles.submitButtonDisabled]}
                onPress={handleSubmit}
                disabled={submitting}
              >
                {submitting ? (
                  <ActivityIndicator color={Colors.white} />
                ) : (
                  <>
                    <Ionicons name="checkmark-circle" size={20} color={Colors.white} />
                    <Text style={styles.submitButtonText}>Add Metric</Text>
                  </>
                )}
              </TouchableOpacity>
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Floating Action Button */}
      <TouchableOpacity 
        style={styles.fab}
        onPress={() => setShowModal(true)}
      >
        <Ionicons name="add" size={24} color={Colors.white} />
      </TouchableOpacity>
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
    justifyContent: 'space-between',
    paddingHorizontal: 20,
    paddingVertical: 16,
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
  headerTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  addButton: {
    padding: 4,
  },
  infoCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.info + '15',
    marginHorizontal: 20,
    marginTop: 16,
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.info + '30',
    gap: 10,
  },
  infoText: {
    flex: 1,
    fontSize: 13,
    color: Colors.info,
    lineHeight: 18,
  },
  scrollView: {
    flex: 1,
  },
  section: {
    padding: 20,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  metricTypeGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  metricTypeCard: {
    width: '31%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  metricTypeIcon: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  metricTypeLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  metricTypeUnit: {
    fontSize: 10,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  metricItem: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  metricIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  metricInfo: {
    flex: 1,
    marginLeft: 12,
  },
  metricEmployeeName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  metricType: {
    fontSize: 12,
    color: Colors.primary,
    marginTop: 2,
  },
  metricDate: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  metricValueContainer: {
    alignItems: 'flex-end',
  },
  metricValueText: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.primary,
  },
  metricUnitText: {
    fontSize: 10,
    color: Colors.textSecondary,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyStateText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  emptyStateSubtext: {
    fontSize: 13,
    color: Colors.textDisabled,
    marginTop: 4,
  },
  fab: {
    position: 'absolute',
    right: 20,
    bottom: 30,
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 5,
    shadowColor: Colors.primary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
  },
  // Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    maxHeight: '90%',
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 20,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  modalBody: {
    padding: 20,
  },
  label: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 8,
    marginTop: 16,
  },
  typeSelector: {
    marginBottom: 8,
  },
  typeChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: Colors.cardBackground,
    borderRadius: 20,
    marginRight: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 6,
  },
  typeChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  typeChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  typeChipTextActive: {
    color: Colors.white,
  },
  employeeSelector: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 14,
  },
  employeeSelectorText: {
    fontSize: 15,
    color: Colors.textPrimary,
  },
  employeeSelectorPlaceholder: {
    color: Colors.textDisabled,
  },
  employeeListContainer: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    marginTop: 8,
    maxHeight: 200,
  },
  searchInput: {
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    color: Colors.textPrimary,
    fontSize: 14,
  },
  employeeList: {
    maxHeight: 150,
  },
  employeeOption: {
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  employeeOptionSelected: {
    backgroundColor: Colors.primary + '20',
  },
  employeeOptionName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeOptionId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 14,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  textArea: {
    minHeight: 80,
    textAlignVertical: 'top',
  },
  submitButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    borderRadius: 12,
    padding: 16,
    marginTop: 24,
    marginBottom: 40,
    gap: 8,
  },
  submitButtonDisabled: {
    opacity: 0.6,
  },
  submitButtonText: {
    fontSize: 16,
    fontWeight: 'bold',
    color: Colors.white,
  },
});
