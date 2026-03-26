import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
  ActivityIndicator,
  TextInput,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams, useNavigation } from 'expo-router';
import { formAPI, userAPI, departmentsAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';

export default function PublishForm() {
  const router = useRouter();
  const navigation = useNavigation();
  const params = useLocalSearchParams();
  const user = useAuthStore((state) => state.user);
  const { form_id } = params;

  // Safe back navigation
  const handleBack = () => {
    if (navigation.canGoBack()) {
      router.back();
    } else {
      router.replace('/(tabs)/hr');
    }
  };
  
  const [loading, setLoading] = useState(true);
  const [publishing, setPublishing] = useState(false);
  const [form, setForm] = useState<any>(null);
  const [employees, setEmployees] = useState<any[]>([]);
  const [selectedEmployees, setSelectedEmployees] = useState<string[]>([]);
  const [selectAll, setSelectAll] = useState(false);
  const [filterBranch, setFilterBranch] = useState<string>('all');
  // IMPORTANT: Nishka requirement: publish should be targeted to ONE department.
  // We keep 'all' as the initial value so HR must explicitly choose a department.
  const [filterDepartment, setFilterDepartment] = useState<string>('all');
  const isRetailDepartment = filterDepartment === 'Retail Sales' || filterDepartment === 'Retail';
  const [branches, setBranches] = useState<any[]>([]);
  const [departments, setDepartments] = useState<string[]>([]);
  
  // Date state
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  
  useEffect(() => {
    loadData();
  }, [form_id]);

  // If department changes, clear selections to ensure we never publish across departments.
  useEffect(() => {
    setSelectedEmployees([]);
    setSelectAll(false);
  }, [filterDepartment]);

  // Keep Select All state in sync with current filtered list.
  useEffect(() => {
    const filteredIds = getFilteredEmployees().map((e) => e.employee_id);
    const allSelected =
      filteredIds.length > 0 && filteredIds.every((id) => selectedEmployees.includes(id));
    setSelectAll(allSelected);
  }, [filterBranch, filterDepartment, employees, selectedEmployees]);
  
  const loadData = async () => {
    try {
      // Load form
      const formRes = await formAPI.getForm(form_id as string);
      setForm(formRes.data);
      
      // Load ALL users (not just employees) - HR needs to assign to any role
      const employeesRes = await userAPI.getAllUsers();
      setEmployees(employeesRes.data);
      
      // Extract unique branches
      const uniqueBranches = [...new Set(employeesRes.data.map((e: any) => e.branch_id))];
      setBranches(uniqueBranches.filter(Boolean));

      // Load departments (master list)
      const departmentsRes = await departmentsAPI.list(false);
      const deptNames = (departmentsRes.data || []).map((d: any) => d.name);
      setDepartments(deptNames);
      
      // Set default dates (start today, end in 30 days)
      const today = new Date();
      const futureDate = new Date(today);
      futureDate.setDate(today.getDate() + 30);
      
      setStartDate(today.toISOString().split('T')[0]);
      setEndDate(futureDate.toISOString().split('T')[0]);
      
    } catch (error) {
      console.error('Error loading data:', error);
      Alert.alert('Error', 'Failed to load form data');
    } finally {
      setLoading(false);
    }
  };
  
  const toggleEmployee = (employeeId: string) => {
    if (selectedEmployees.includes(employeeId)) {
      setSelectedEmployees(selectedEmployees.filter(id => id !== employeeId));
    } else {
      setSelectedEmployees([...selectedEmployees, employeeId]);
    }
  };
  
  const handleSelectAll = () => {
    if (filterDepartment === 'all') {
      Alert.alert('Department Required', 'Please select a department first.');
      return;
    }

    if (selectAll) {
      setSelectedEmployees([]);
      return;
    }

    const filteredEmpIds = getFilteredEmployees().map((e) => e.employee_id);
    setSelectedEmployees(filteredEmpIds);
  };
  
  const getFilteredEmployees = () => {
    // Requirement: HR must choose exactly one department when publishing.
    // Until a department is chosen, do not show/select employees.
    if (filterDepartment === 'all') return [];

    let filtered = employees;

    // Filter by department
    filtered = filtered.filter((e) => e.department === filterDepartment);

    // Filter by branch (optional refinement for Retail)
    if (filterBranch !== 'all') {
      filtered = filtered.filter((e) => e.branch_id === filterBranch);
    }

    return filtered;
  };
  
  const showAlert = (title: string, message: string, onOk?: () => void) => {
    if (Platform.OS === 'web') {
      window.alert(`${title}: ${message}`);
      if (onOk) onOk();
    } else {
      Alert.alert(title, message, onOk ? [{ text: 'OK', onPress: onOk }] : undefined);
    }
  };

  const performPublish = async () => {
    setPublishing(true);
    try {
      // Convert dates to ISO strings for proper serialization
      const startDateISO = new Date(startDate).toISOString();
      const endDateISO = new Date(endDate).toISOString();
      
      console.log('Publishing form:', {
        form_id,
        assigned_to: selectedEmployees,
        target_departments: [filterDepartment],
        start_date: startDateISO,
        end_date: endDateISO,
      });
      
      await formAPI.publishForm(
        form_id as string,
        {
          form_id: form_id as string,
          assigned_to: selectedEmployees,
          target_departments: [filterDepartment],
          start_date: startDateISO,
          end_date: endDateISO,
        },
        user?.employee_id || ''
      );
      
      // Use router.replace to force a fresh mount of the forms list page
      showAlert('Success', `Form published to ${selectedEmployees.length} user(s)!`, () => router.replace('/hr/forms'));
    } catch (error: any) {
      console.error('Publish error:', error);
      const errorMsg = error.response?.data?.detail || error.message || 'Failed to publish form';
      showAlert('Error', errorMsg);
    } finally {
      setPublishing(false);
    }
  };

  const handlePublish = async () => {
    console.log('handlePublish called');
    console.log('filterDepartment:', filterDepartment);
    console.log('selectedEmployees:', selectedEmployees.length);
    console.log('startDate:', startDate);
    console.log('endDate:', endDate);
    
    if (filterDepartment === 'all') {
      showAlert('Error', 'Please select a department before publishing');
      return;
    }

    if (selectedEmployees.length === 0) {
      showAlert('Error', 'Please select at least one employee');
      return;
    }
    
    if (!startDate || !endDate) {
      showAlert('Error', 'Please select start and end dates');
      return;
    }
    
    const start = new Date(startDate);
    const end = new Date(endDate);
    
    if (end <= start) {
      showAlert('Error', 'End date must be after start date');
      return;
    }
    
    // Directly call performPublish - the confirmation was causing issues on mobile
    // The user has already selected employees and dates, so we can proceed
    console.log('All validations passed, calling performPublish...');
    await performPublish();
  };
  
  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }
  
  const filteredEmployees = getFilteredEmployees();
  
  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={handleBack} style={styles.backButton}>
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Publish Form</Text>
      </View>
      
      <ScrollView style={styles.scrollView}>
        {/* Form Info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Form Details</Text>
          <View style={styles.formCard}>
            <Text style={styles.formTitle}>{form?.title}</Text>
            <Text style={styles.formDescription}>{form?.description}</Text>
            <View style={styles.formMeta}>
              <View style={styles.metaItem}>
                <Text style={{ fontSize: 16, color: Colors.textSecondary }}>❓</Text>
                <Text style={styles.metaText}>{form?.questions?.length || 0} Questions</Text>
              </View>
              <View style={styles.metaItem}>
                <Text style={{ fontSize: 16, color: Colors.textSecondary }}>📅</Text>
                <Text style={styles.metaText}>{form?.form_type}</Text>
              </View>
            </View>
          </View>
        </View>
        
        {/* Date Selection */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Assessment Period</Text>
          
          <Text style={styles.label}>Start Date</Text>
          <TextInput
            style={styles.input}
            value={startDate}
            onChangeText={setStartDate}
            placeholder="DD/MM/YYYY"
            placeholderTextColor={Colors.textDisabled}
          />
          
          <Text style={styles.label}>End Date</Text>
          <TextInput
            style={styles.input}
            value={endDate}
            onChangeText={setEndDate}
            placeholder="DD/MM/YYYY"
            placeholderTextColor={Colors.textDisabled}
          />
          
          <View style={styles.dateInfo}>
            <Text style={{ fontSize: 16, color: Colors.info }}>ℹ️</Text>
            <Text style={styles.dateInfoText}>
              Forms will be locked after the end date
            </Text>
          </View>
        </View>
        
        {/* Employee Selection */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Assign to Employees</Text>
            <TouchableOpacity
              onPress={handleSelectAll}
              style={[
                styles.selectAllButton,
                (filterDepartment === 'all' || filteredEmployees.length === 0) && styles.selectAllButtonDisabled,
              ]}
              disabled={filterDepartment === 'all' || filteredEmployees.length === 0}
            >
              <Text style={styles.selectAllText}>
                {selectAll ? 'Deselect All' : 'Select All'}
              </Text>
            </TouchableOpacity>
          </View>
          
          {/* Branch Filter (Retail only) */}
          {isRetailDepartment && (
            <>
              <Text style={styles.filterLabel}>Filter by Branch (Retail):</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterContainer}>
                <TouchableOpacity
                  style={[styles.filterChip, filterBranch === 'all' && styles.filterChipActive]}
                  onPress={() => setFilterBranch('all')}
                >
                  <Text style={[styles.filterChipText, filterBranch === 'all' && styles.filterChipTextActive]}>
                    All Branches ({employees.filter((e) => e.department === filterDepartment).length})
                  </Text>
                </TouchableOpacity>
                {branches.map((branchId) => {
                  const count = employees.filter((e) => e.department === filterDepartment && e.branch_id === branchId).length;
                  return (
                    <TouchableOpacity
                      key={branchId}
                      style={[styles.filterChip, filterBranch === branchId && styles.filterChipActive]}
                      onPress={() => setFilterBranch(branchId)}
                    >
                      <Text style={[styles.filterChipText, filterBranch === branchId && styles.filterChipTextActive]}>
                        {branchId} ({count})
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            </>
          )}
          
          {/* Department Filter (Required: choose one) */}
          <Text style={styles.filterLabel}>Department (Required) - Scroll to see all:</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={true} style={styles.filterContainer}>
            {departments
              .map((dept) => ({
                name: dept,
                count: employees.filter((e) => e.department === dept).length
              }))
              .sort((a, b) => b.count - a.count) // Sort by count descending
              .map(({ name: dept, count }) => (
                <TouchableOpacity
                  key={dept}
                  style={[styles.filterChip, filterDepartment === dept && styles.filterChipActive]}
                  onPress={() => setFilterDepartment(dept)}
                >
                  <Text style={[styles.filterChipText, filterDepartment === dept && styles.filterChipTextActive]}>
                    {dept} ({count})
                  </Text>
                </TouchableOpacity>
              ))}
          </ScrollView>

          {filterDepartment === 'all' && (
            <View style={styles.requiredNotice}>
              <Text style={{ fontSize: 16, color: Colors.warning }}>⚠️</Text>
              <Text style={styles.requiredNoticeText}>
                Please select a department to continue.
              </Text>
            </View>
          )}

          <Text style={styles.showingText}>
            Showing {filteredEmployees.length} user(s)
            {filterDepartment !== 'all' ? ` in ${filterDepartment}` : ''}
          </Text>
          
          {/* Employee List */}
          {filteredEmployees.map(employee => {
            const isSelected = selectedEmployees.includes(employee.employee_id);
            return (
              <TouchableOpacity
                key={employee.employee_id}
                style={[styles.employeeCard, isSelected && styles.employeeCardSelected]}
                onPress={() => toggleEmployee(employee.employee_id)}
              >
                <View style={styles.employeeInfo}>
                  <View style={[styles.checkbox, isSelected && styles.checkboxSelected]}>
                    {isSelected && <Text style={{ fontSize: 18, color: Colors.white }}>✓</Text>}
                  </View>
                  <View style={styles.employeeDetails}>
                    <Text style={styles.employeeName}>{employee.name}</Text>
                    <Text style={styles.employeeMeta}>
                      {employee.employee_id} • {employee.role?.toUpperCase() || 'EMPLOYEE'}
                      {employee.branch_id ? ` • ${employee.branch_id}` : ''}
                    </Text>
                  </View>
                </View>
                <Text style={{ fontSize: 24, color: isSelected ? Colors.primary : Colors.textDisabled }}>•</Text>
              </TouchableOpacity>
            );
          })}
        </View>
        
        {/* Selection Summary */}
        <View style={styles.summaryCard}>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>Selected Employees:</Text>
            <Text style={styles.summaryValue}>{selectedEmployees.length}</Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>Assessment Period:</Text>
            <Text style={styles.summaryValue}>
              {startDate && endDate ? `${new Date(startDate).toLocaleDateString()} - ${new Date(endDate).toLocaleDateString()}` : 'Not set'}
            </Text>
          </View>
        </View>
        
        <TouchableOpacity
          style={[
            styles.publishButton,
            (publishing || filterDepartment === 'all') && styles.publishButtonDisabled,
          ]}
          onPress={handlePublish}
          disabled={publishing || filterDepartment === 'all'}
        >
          <Text style={{ fontSize: 20, color: Colors.white }}>📤</Text>
          <Text style={styles.publishButtonText}>
            {publishing ? 'Publishing...' : 'Publish Form'}
          </Text>
        </TouchableOpacity>
      </ScrollView>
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
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 24,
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
  scrollView: {
    flex: 1,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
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
    color: Colors.primary,
    marginBottom: 16,
  },
  formCard: {
    backgroundColor: Colors.cardBackground,
    padding: 20,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  formTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  formDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 16,
    lineHeight: 20,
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
  dateInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 12,
    padding: 12,
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.info,
  },
  dateInfoText: {
    fontSize: 13,
    color: Colors.info,
    flex: 1,
  },
  selectAllButton: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    backgroundColor: Colors.primary,
    borderRadius: 6,
  },
  selectAllText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.white,
  },
  selectAllButtonDisabled: {
    opacity: 0.5,
  },
  filterContainer: {
    marginBottom: 16,
  },
  filterChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: Colors.cardBackground,
    borderRadius: 20,
    marginRight: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  filterChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterChipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  filterChipTextActive: {
    color: Colors.white,
  },
  employeeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground,
    padding: 16,
    borderRadius: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeCardSelected: {
    borderColor: Colors.primary,
    borderWidth: 2,
  },
  employeeInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  checkbox: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  checkboxSelected: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  employeeDetails: {
    flex: 1,
  },
  employeeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  employeeMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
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
    fontSize: 14,
    fontWeight: 'bold',
    color: Colors.textPrimary,
  },
  filterLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 8,
    marginTop: 8,
  },
  requiredNotice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: 12,
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.warning,
    marginBottom: 12,
  },
  requiredNoticeText: {
    fontSize: 13,
    color: Colors.warning,
    flex: 1,
  },
  showingText: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  publishButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    marginHorizontal: 24,
    marginVertical: 24,
    padding: 18,
    borderRadius: 12,
    gap: 8,
    shadowColor: Colors.primary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 4,
  },
  publishButtonDisabled: {
    opacity: 0.6,
  },
  publishButtonText: {
    color: Colors.white,
    fontSize: 18,
    fontWeight: 'bold',
  },
});