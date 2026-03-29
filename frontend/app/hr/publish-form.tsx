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

const AVAILABLE_ROLES = [
  { key: 'employee', label: 'Employee' },
  { key: 'manager', label: 'Manager' },
  { key: 'hod', label: 'HOD' },
  { key: 'director', label: 'Director' },
  { key: 'hr', label: 'HR' },
  { key: 'coo', label: 'COO' },
  { key: 'md', label: 'MD' },
  { key: 'chairman', label: 'Chairman' },
];

export default function PublishForm() {
  const router = useRouter();
  const navigation = useNavigation();
  const params = useLocalSearchParams();
  const user = useAuthStore((state) => state.user);
  const { form_id } = params;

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
  const [filterDepartment, setFilterDepartment] = useState<string>('all');

  // Multi-select: branches and roles
  const [selectedBranches, setSelectedBranches] = useState<string[]>([]);
  const [selectedRoles, setSelectedRoles] = useState<string[]>([]);

  const [branches, setBranches] = useState<any[]>([]);
  const [departments, setDepartments] = useState<string[]>([]);

  // Date state
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  useEffect(() => {
    loadData();
  }, [form_id]);

  // Clear employee selections when filters change
  useEffect(() => {
    setSelectedEmployees([]);
    setSelectAll(false);
  }, [filterDepartment, selectedBranches, selectedRoles]);

  // Sync Select All checkbox with current filtered list
  useEffect(() => {
    const filteredIds = getFilteredEmployees().map((e) => e.employee_id);
    const allSelected =
      filteredIds.length > 0 && filteredIds.every((id) => selectedEmployees.includes(id));
    setSelectAll(allSelected);
  }, [selectedBranches, selectedRoles, filterDepartment, employees, selectedEmployees]);

  const loadData = async () => {
    try {
      const formRes = await formAPI.getForm(form_id as string);
      setForm(formRes.data);

      const employeesRes = await userAPI.getAllUsers();
      setEmployees(employeesRes.data);

      const uniqueBranches = [...new Set(employeesRes.data.map((e: any) => e.branch_id))];
      setBranches(uniqueBranches.filter(Boolean));

      const departmentsRes = await departmentsAPI.list(false);
      const deptNames = (departmentsRes.data || []).map((d: any) => d.name);
      setDepartments(deptNames);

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
      setSelectedEmployees(selectedEmployees.filter((id) => id !== employeeId));
    } else {
      setSelectedEmployees([...selectedEmployees, employeeId]);
    }
  };

  const toggleBranch = (branchId: string) => {
    if (selectedBranches.includes(branchId)) {
      setSelectedBranches(selectedBranches.filter((b) => b !== branchId));
    } else {
      setSelectedBranches([...selectedBranches, branchId]);
    }
  };

  const toggleRole = (roleKey: string) => {
    if (selectedRoles.includes(roleKey)) {
      setSelectedRoles(selectedRoles.filter((r) => r !== roleKey));
    } else {
      setSelectedRoles([...selectedRoles, roleKey]);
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
    if (filterDepartment === 'all') return [];

    let filtered = employees;

    // Filter by department
    filtered = filtered.filter((e) => e.department === filterDepartment);

    // Filter by selected branches (if any selected)
    if (selectedBranches.length > 0) {
      filtered = filtered.filter((e) => selectedBranches.includes(e.branch_id));
    }

    // Filter by selected roles (if any selected)
    if (selectedRoles.length > 0) {
      filtered = filtered.filter((e) => selectedRoles.includes(e.role));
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
      const startDateISO = new Date(startDate).toISOString();
      const endDateISO = new Date(endDate).toISOString();

      await formAPI.publishForm(
        form_id as string,
        {
          form_id: form_id as string,
          assigned_to: selectedEmployees,
          target_departments: [filterDepartment],
          target_roles: selectedRoles.length > 0 ? selectedRoles : undefined,
          target_branches: selectedBranches.length > 0 ? selectedBranches : undefined,
          start_date: startDateISO,
          end_date: endDateISO,
        },
        user?.employee_id || ''
      );

      showAlert('Success', `Form published to ${selectedEmployees.length} user(s)!`, () =>
        router.replace('/hr/forms')
      );
    } catch (error: any) {
      console.error('Publish error:', error);
      const errorMsg =
        error.response?.data?.detail || error.message || 'Failed to publish form';
      showAlert('Error', errorMsg);
    } finally {
      setPublishing(false);
    }
  };

  const handlePublish = async () => {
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
    await performPublish();
  };

  // Count helpers
  const getBranchCount = (branchId: string) => {
    let list = employees.filter((e) => e.department === filterDepartment && e.branch_id === branchId);
    if (selectedRoles.length > 0) {
      list = list.filter((e) => selectedRoles.includes(e.role));
    }
    return list.length;
  };

  const getRoleCount = (roleKey: string) => {
    let list = employees.filter((e) => e.department === filterDepartment && e.role === roleKey);
    if (selectedBranches.length > 0) {
      list = list.filter((e) => selectedBranches.includes(e.branch_id));
    }
    return list.length;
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

  // Build active filter summary chips
  const filterSummary: string[] = [];
  if (selectedBranches.length > 0) filterSummary.push(`${selectedBranches.length} branch(es)`);
  if (selectedRoles.length > 0) filterSummary.push(`${selectedRoles.length} role(s)`);

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <TouchableOpacity onPress={handleBack} style={styles.backButton} data-testid="publish-form-back-btn">
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>&#8592;</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Publish Form</Text>
      </View>

      <ScrollView style={styles.scrollView}>
        {/* Form Info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Form Details</Text>
          <View style={styles.formCard}>
            <Text style={styles.formTitle} data-testid="publish-form-title">{form?.title}</Text>
            <Text style={styles.formDescription}>{form?.description}</Text>
            <View style={styles.formMeta}>
              <View style={styles.metaItem}>
                <Text style={{ fontSize: 16, color: Colors.textSecondary }}>?</Text>
                <Text style={styles.metaText}>{form?.questions?.length || 0} Questions</Text>
              </View>
              <View style={styles.metaItem}>
                <Text style={{ fontSize: 16, color: Colors.textSecondary }}>T</Text>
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
            placeholder="YYYY-MM-DD"
            placeholderTextColor={Colors.textDisabled}
            data-testid="publish-form-start-date"
          />
          <Text style={styles.label}>End Date</Text>
          <TextInput
            style={styles.input}
            value={endDate}
            onChangeText={setEndDate}
            placeholder="YYYY-MM-DD"
            placeholderTextColor={Colors.textDisabled}
            data-testid="publish-form-end-date"
          />
          <View style={styles.dateInfo}>
            <Text style={{ fontSize: 16, color: Colors.info }}>i</Text>
            <Text style={styles.dateInfoText}>Forms will be locked after the end date</Text>
          </View>
        </View>

        {/* Audience Targeting */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Audience Targeting</Text>
            <TouchableOpacity
              onPress={handleSelectAll}
              style={[
                styles.selectAllButton,
                (filterDepartment === 'all' || filteredEmployees.length === 0) &&
                  styles.selectAllButtonDisabled,
              ]}
              disabled={filterDepartment === 'all' || filteredEmployees.length === 0}
              data-testid="publish-form-select-all-btn"
            >
              <Text style={styles.selectAllText}>
                {selectAll ? 'Deselect All' : 'Select All'}
              </Text>
            </TouchableOpacity>
          </View>

          {/* STEP 1: Department (Required) */}
          <Text style={styles.filterLabel}>Step 1: Department (Required)</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={true} style={styles.filterContainer}>
            {departments
              .map((dept) => ({
                name: dept,
                count: employees.filter((e) => e.department === dept).length,
              }))
              .sort((a, b) => b.count - a.count)
              .map(({ name: dept, count }) => (
                <TouchableOpacity
                  key={dept}
                  style={[
                    styles.filterChip,
                    filterDepartment === dept && styles.filterChipActive,
                  ]}
                  onPress={() => {
                    setFilterDepartment(dept);
                    setSelectedBranches([]);
                    setSelectedRoles([]);
                  }}
                  data-testid={`dept-chip-${dept}`}
                >
                  <Text
                    style={[
                      styles.filterChipText,
                      filterDepartment === dept && styles.filterChipTextActive,
                    ]}
                  >
                    {dept} ({count})
                  </Text>
                </TouchableOpacity>
              ))}
          </ScrollView>

          {filterDepartment === 'all' && (
            <View style={styles.requiredNotice}>
              <Text style={{ fontSize: 16, color: Colors.warning }}>!</Text>
              <Text style={styles.requiredNoticeText}>
                Please select a department to continue.
              </Text>
            </View>
          )}

          {/* STEP 2: Role Filter (Optional multi-select) */}
          {filterDepartment !== 'all' && (
            <>
              <Text style={styles.filterLabel}>
                Step 2: Filter by Role (Optional - select one or more)
              </Text>
              <View style={styles.multiSelectContainer} data-testid="role-filter-container">
                {AVAILABLE_ROLES.map(({ key, label }) => {
                  const count = getRoleCount(key);
                  if (count === 0) return null;
                  const isActive = selectedRoles.includes(key);
                  return (
                    <TouchableOpacity
                      key={key}
                      style={[styles.multiChip, isActive && styles.multiChipActive]}
                      onPress={() => toggleRole(key)}
                      data-testid={`role-chip-${key}`}
                    >
                      <View style={[styles.multiChipCheck, isActive && styles.multiChipCheckActive]}>
                        {isActive && <Text style={{ fontSize: 12, color: '#fff' }}>&#10003;</Text>}
                      </View>
                      <Text
                        style={[styles.multiChipText, isActive && styles.multiChipTextActive]}
                      >
                        {label} ({count})
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
              {selectedRoles.length > 0 && (
                <TouchableOpacity
                  style={styles.clearFilterBtn}
                  onPress={() => setSelectedRoles([])}
                  data-testid="clear-roles-btn"
                >
                  <Text style={styles.clearFilterText}>Clear role filter</Text>
                </TouchableOpacity>
              )}
            </>
          )}

          {/* STEP 3: Branch Filter (Optional multi-select) */}
          {filterDepartment !== 'all' && branches.length > 0 && (
            <>
              <Text style={styles.filterLabel}>
                Step 3: Filter by Branch (Optional - select one or more)
              </Text>
              <View style={styles.multiSelectContainer} data-testid="branch-filter-container">
                {branches.map((branchId) => {
                  const count = getBranchCount(branchId);
                  if (count === 0) return null;
                  const isActive = selectedBranches.includes(branchId);
                  return (
                    <TouchableOpacity
                      key={branchId}
                      style={[styles.multiChip, isActive && styles.multiChipActive]}
                      onPress={() => toggleBranch(branchId)}
                      data-testid={`branch-chip-${branchId}`}
                    >
                      <View style={[styles.multiChipCheck, isActive && styles.multiChipCheckActive]}>
                        {isActive && <Text style={{ fontSize: 12, color: '#fff' }}>&#10003;</Text>}
                      </View>
                      <Text
                        style={[styles.multiChipText, isActive && styles.multiChipTextActive]}
                      >
                        {branchId} ({count})
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
              {selectedBranches.length > 0 && (
                <TouchableOpacity
                  style={styles.clearFilterBtn}
                  onPress={() => setSelectedBranches([])}
                  data-testid="clear-branches-btn"
                >
                  <Text style={styles.clearFilterText}>Clear branch filter</Text>
                </TouchableOpacity>
              )}
            </>
          )}

          {/* Active filters summary */}
          {filterSummary.length > 0 && (
            <View style={styles.activeFiltersBar} data-testid="active-filters-bar">
              <Text style={styles.activeFiltersText}>
                Active filters: {filterSummary.join(', ')}
              </Text>
            </View>
          )}

          <Text style={styles.showingText} data-testid="showing-count-text">
            Showing {filteredEmployees.length} user(s)
            {filterDepartment !== 'all' ? ` in ${filterDepartment}` : ''}
          </Text>

          {/* Employee List */}
          {filteredEmployees.map((employee) => {
            const isSelected = selectedEmployees.includes(employee.employee_id);
            return (
              <TouchableOpacity
                key={employee.employee_id}
                style={[styles.employeeCard, isSelected && styles.employeeCardSelected]}
                onPress={() => toggleEmployee(employee.employee_id)}
                data-testid={`employee-card-${employee.employee_id}`}
              >
                <View style={styles.employeeInfo}>
                  <View style={[styles.checkbox, isSelected && styles.checkboxSelected]}>
                    {isSelected && (
                      <Text style={{ fontSize: 18, color: Colors.white }}>&#10003;</Text>
                    )}
                  </View>
                  <View style={styles.employeeDetails}>
                    <Text style={styles.employeeName}>{employee.name}</Text>
                    <Text style={styles.employeeMeta}>
                      {employee.employee_id} &bull; {employee.role?.toUpperCase() || 'EMPLOYEE'}
                      {employee.branch_id ? ` \u00B7 ${employee.branch_id}` : ''}
                    </Text>
                  </View>
                </View>
              </TouchableOpacity>
            );
          })}
        </View>

        {/* Selection Summary */}
        <View style={styles.summaryCard} data-testid="publish-form-summary">
          <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>Department:</Text>
            <Text style={styles.summaryValue}>
              {filterDepartment !== 'all' ? filterDepartment : 'Not selected'}
            </Text>
          </View>
          {selectedRoles.length > 0 && (
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Targeted Roles:</Text>
              <Text style={styles.summaryValue}>
                {selectedRoles.map((r) => r.charAt(0).toUpperCase() + r.slice(1)).join(', ')}
              </Text>
            </View>
          )}
          {selectedBranches.length > 0 && (
            <View style={styles.summaryRow}>
              <Text style={styles.summaryLabel}>Targeted Branches:</Text>
              <Text style={styles.summaryValue}>{selectedBranches.join(', ')}</Text>
            </View>
          )}
          <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>Selected Employees:</Text>
            <Text style={styles.summaryValue}>{selectedEmployees.length}</Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryLabel}>Assessment Period:</Text>
            <Text style={styles.summaryValue}>
              {startDate && endDate
                ? `${new Date(startDate).toLocaleDateString()} - ${new Date(endDate).toLocaleDateString()}`
                : 'Not set'}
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
          data-testid="publish-form-submit-btn"
        >
          <Text style={{ fontSize: 20, color: Colors.white }}>&#x1F4E4;</Text>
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
  filterLabel: {
    fontSize: 14,
    fontWeight: '600',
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
  // Multi-select chips (for branches and roles)
  multiSelectContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 8,
  },
  multiChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    backgroundColor: Colors.cardBackground,
    borderRadius: 20,
    borderWidth: 1.5,
    borderColor: Colors.border,
  },
  multiChipActive: {
    backgroundColor: '#E8F5E9',
    borderColor: '#4CAF50',
  },
  multiChipCheck: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 1.5,
    borderColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 6,
  },
  multiChipCheckActive: {
    backgroundColor: '#4CAF50',
    borderColor: '#4CAF50',
  },
  multiChipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  multiChipTextActive: {
    color: '#2E7D32',
  },
  clearFilterBtn: {
    alignSelf: 'flex-start',
    paddingHorizontal: 10,
    paddingVertical: 4,
    marginBottom: 8,
  },
  clearFilterText: {
    fontSize: 12,
    color: Colors.primary,
    textDecorationLine: 'underline',
  },
  activeFiltersBar: {
    backgroundColor: '#E3F2FD',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginBottom: 8,
  },
  activeFiltersText: {
    fontSize: 12,
    color: '#1565C0',
    fontWeight: '600',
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
    flexShrink: 1,
    textAlign: 'right',
    maxWidth: '60%',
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
