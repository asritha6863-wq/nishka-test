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
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams, useNavigation } from 'expo-router';
import { formAPI, userAPI, departmentsAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { ROLE_FILTERS } from '../../constants/roles';
import { BackButton } from '../../components/BackButton';
import { DateInput } from '../../components/DateInput';
import { formatDateDDMMYYYY } from '../../utils/dateFormat';

import { TopBar } from '../../components/ui/TopBar';
const AVAILABLE_ROLES = ROLE_FILTERS.map((r) => ({ key: r.id, label: r.label }));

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
  const [prevAssignment, setPrevAssignment] = useState<any>(null);   // pt.482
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

  // Templates state
  const [templates, setTemplates] = useState<any[]>([]);
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [templateName, setTemplateName] = useState('');
  const [savingTemplate, setSavingTemplate] = useState(false);
  const [showTemplateList, setShowTemplateList] = useState(false);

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
      // pt.482 — after a keep / reopen recall the earlier assignment (with answers) is reused on republish
      if (['keep', 'reopen'].includes(formRes.data?.recall_mode) && Number(formRes.data?.total_submissions || 0) > 0) {
        try {
          const a = await formAPI.getAssignments(form_id as string);
          const active = (a.data || []).filter((x: any) => x.status === 'active').sort((x: any, y: any) => String(y.created_at).localeCompare(String(x.created_at)))[0];
          if (active && Array.isArray(active.assigned_to) && active.assigned_to.length) setPrevAssignment(active);
        } catch (_) {}
      }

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

      // Load templates
      try {
        const templatesRes = await formAPI.getPublishingTemplates();
        setTemplates(templatesRes.data || []);
      } catch (_) {}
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
    filtered = filtered.filter((e) => e.department === filterDepartment);
    if (selectedBranches.length > 0) {
      filtered = filtered.filter((e) => selectedBranches.includes(e.branch_id));
    }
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

  // Template actions
  const applyTemplate = (template: any) => {
    setFilterDepartment(template.department);
    setSelectedRoles(template.roles || []);
    setSelectedBranches(template.branches || []);
    setShowTemplateList(false);
  };

  const handleSaveTemplate = async () => {
    if (!templateName.trim()) {
      showAlert('Error', 'Please enter a template name');
      return;
    }
    if (filterDepartment === 'all') {
      showAlert('Error', 'Please select a department first');
      return;
    }
    setSavingTemplate(true);
    try {
      await formAPI.createPublishingTemplate(
        {
          name: templateName.trim(),
          department: filterDepartment,
          roles: selectedRoles,
          branches: selectedBranches,
        },
        user?.employee_id || ''
      );
      const templatesRes = await formAPI.getPublishingTemplates();
      setTemplates(templatesRes.data || []);
      setTemplateName('');
      setShowSaveModal(false);
      showAlert('Saved', 'Template saved successfully');
    } catch (error: any) {
      showAlert('Error', error.response?.data?.detail || 'Failed to save template');
    } finally {
      setSavingTemplate(false);
    }
  };

  const handleDeleteTemplate = async (templateId: string) => {
    try {
      await formAPI.deletePublishingTemplate(templateId);
      setTemplates(templates.filter((t) => t.template_id !== templateId));
    } catch (_) {
      showAlert('Error', 'Failed to delete template');
    }
  };

  const performPublish = async (idsOverride?: string[]) => {
    setPublishing(true);
    const ids = idsOverride || selectedEmployees;
    try {
      const startDateISO = new Date(startDate).toISOString();
      const endDateISO = new Date(endDate).toISOString();

      await formAPI.publishForm(
        form_id as string,
        {
          form_id: form_id as string,
          assigned_to: ids,
          target_departments: idsOverride ? (prevAssignment?.target_departments || []) : [filterDepartment],
          target_roles: selectedRoles.length > 0 ? selectedRoles : undefined,
          target_branches: selectedBranches.length > 0 ? selectedBranches : undefined,
          start_date: startDateISO,
          end_date: endDateISO,
        },
        user?.employee_id || ''
      );

      showAlert('Success', idsOverride ? `Form republished to the same ${ids.length} people.` : `Form published to ${ids.length} user(s)!`, () =>
        router.replace('/hr/forms')
      );
    } catch (error: any) {
      console.error('Publish error:', error);
      const detail = error.response?.data?.detail;
      const errorMsg = typeof detail === 'string' ? detail : (Array.isArray(detail) ? detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ') : (error.message || 'Failed to publish form'));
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

  const getBranchCount = (branchId: string) => {
    let list = employees.filter(
      (e) => e.department === filterDepartment && e.branch_id === branchId
    );
    if (selectedRoles.length > 0) {
      list = list.filter((e) => selectedRoles.includes(e.role));
    }
    return list.length;
  };

  const getRoleCount = (roleKey: string) => {
    let list = employees.filter(
      (e) => e.department === filterDepartment && e.role === roleKey
    );
    if (selectedBranches.length > 0) {
      list = list.filter((e) => selectedBranches.includes(e.branch_id));
    }
    return list.length;
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  const filteredEmployees = getFilteredEmployees();
  const filterSummary: string[] = [];
  if (selectedBranches.length > 0) filterSummary.push(`${selectedBranches.length} branch(es)`);
  if (selectedRoles.length > 0) filterSummary.push(`${selectedRoles.length} role(s)`);

  const canSaveTemplate = filterDepartment !== 'all';

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="Publish Form" onBack={handleBack} />

      <ScrollView style={styles.scrollView}>
        {/* pt.482 — one-tap republish to the same people after a keep / reopen recall */}
        {prevAssignment && (
          <View style={[styles.section, { paddingBottom: 0 }]}>
            <View style={[styles.formCard, { borderColor: '#7C3AED', borderWidth: 1.5, backgroundColor: '#F5F3FF' }]} testID="republish-card">
              <Text style={[styles.formTitle, { color: '#5B21B6' }]}>Republish to the same {prevAssignment.assigned_to.length} people</Text>
              <Text style={{ fontSize: 13, color: '#4C1D95', marginTop: 4, lineHeight: 18 }}>
                {form?.recall_mode === 'reopen'
                  ? `All ${prevAssignment.assigned_to.length} will be asked to review, update and resubmit — their earlier answers are kept and reopened.`
                  : `${form?.kept_submissions || 0} already submitted and keep their answers (not asked again); only the ${Math.max(prevAssignment.assigned_to.length - (form?.kept_submissions || 0), 0)} who have not filled it get a WhatsApp + notice.`}
                {' '}Uses the dates below — pick a new deadline first if needed.
              </Text>
              <TouchableOpacity
                style={{ marginTop: 12, backgroundColor: '#7C3AED', borderRadius: 10, paddingVertical: 12, alignItems: 'center' }}
                disabled={publishing}
                onPress={() => {
                  if (!startDate || !endDate || new Date(endDate) <= new Date(startDate)) { showAlert('Error', 'Pick a valid start and end date below first'); return; }
                  performPublish(prevAssignment.assigned_to.map(String));
                }}
                testID="republish-same-btn"
              >
                {publishing ? <ActivityIndicator color="#fff" /> : <Text style={{ color: '#fff', fontWeight: '700', fontSize: 15 }}>Republish to same {prevAssignment.assigned_to.length}</Text>}
              </TouchableOpacity>
              <Text style={{ fontSize: 12, color: '#6D28D9', marginTop: 8 }}>Or pick people below to add more.</Text>
            </View>
          </View>
        )}
        {/* Form Info */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Form Details</Text>
          <View style={styles.formCard}>
            <Text style={styles.formTitle} data-testid="publish-form-title">
              {form?.title}
            </Text>
            <Text style={styles.formDescription}>{form?.description}</Text>
            <View style={styles.formMeta}>
              <View style={styles.metaItem}>
                <Text style={{ fontSize: 16, color: Colors.textSecondary }}>?</Text>
                <Text style={styles.metaText}>
                  {form?.questions?.length || 0} Questions
                </Text>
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
          <DateInput
            style={styles.input}
            value={startDate}
            onChangeISO={setStartDate}
            placeholderTextColor={Colors.textDisabled}
            testID="publish-form-start-date"
          />
          <Text style={styles.label}>End Date</Text>
          <DateInput
            style={styles.input}
            value={endDate}
            onChangeISO={setEndDate}
            placeholderTextColor={Colors.textDisabled}
            testID="publish-form-end-date"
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

          {/* Saved Templates */}
          {templates.length > 0 && (
            <View style={styles.templateSection} data-testid="template-section">
              <TouchableOpacity
                style={styles.templateToggle}
                onPress={() => setShowTemplateList(!showTemplateList)}
                data-testid="template-toggle-btn"
              >
                <Text style={styles.templateToggleText}>
                  Saved Templates ({templates.length})
                </Text>
                <Text style={{ color: Colors.primary, fontSize: 14 }}>
                  {showTemplateList ? 'Hide' : 'Show'}
                </Text>
              </TouchableOpacity>
              {showTemplateList && (
                <View style={styles.templateList}>
                  {templates.map((tmpl) => (
                    <View key={tmpl.template_id} style={styles.templateCard} data-testid={`template-card-${tmpl.template_id}`}>
                      <TouchableOpacity
                        style={styles.templateInfo}
                        onPress={() => applyTemplate(tmpl)}
                        data-testid={`template-apply-${tmpl.template_id}`}
                      >
                        <Text style={styles.templateCardName}>{tmpl.name}</Text>
                        <Text style={styles.templateCardDetail}>
                          {tmpl.department}
                          {tmpl.roles?.length > 0
                            ? ` \u00B7 ${tmpl.roles.map((r: string) => r.charAt(0).toUpperCase() + r.slice(1)).join(', ')}`
                            : ''}
                          {tmpl.branches?.length > 0
                            ? ` \u00B7 ${tmpl.branches.join(', ')}`
                            : ''}
                        </Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={styles.templateDeleteBtn}
                        onPress={() => handleDeleteTemplate(tmpl.template_id)}
                        data-testid={`template-delete-${tmpl.template_id}`}
                      >
                        <Text style={styles.templateDeleteText}>X</Text>
                      </TouchableOpacity>
                    </View>
                  ))}
                </View>
              )}
            </View>
          )}

          {/* STEP 1: Department (Required) */}
          <Text style={styles.filterLabel}>Step 1: Department (Required)</Text>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={true}
            style={styles.filterContainer}
          >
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
                      <View
                        style={[
                          styles.multiChipCheck,
                          isActive && styles.multiChipCheckActive,
                        ]}
                      >
                        {isActive && (
                          <Text style={{ fontSize: 12, color: '#fff' }}>&#10003;</Text>
                        )}
                      </View>
                      <Text
                        style={[
                          styles.multiChipText,
                          isActive && styles.multiChipTextActive,
                        ]}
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
                      <View
                        style={[
                          styles.multiChipCheck,
                          isActive && styles.multiChipCheckActive,
                        ]}
                      >
                        {isActive && (
                          <Text style={{ fontSize: 12, color: '#fff' }}>&#10003;</Text>
                        )}
                      </View>
                      <Text
                        style={[
                          styles.multiChipText,
                          isActive && styles.multiChipTextActive,
                        ]}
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

          {/* Save as Template */}
          {canSaveTemplate && (
            <TouchableOpacity
              style={styles.saveTemplateBtn}
              onPress={() => setShowSaveModal(true)}
              data-testid="save-template-btn"
            >
              <Text style={styles.saveTemplateBtnText}>Save as Template</Text>
            </TouchableOpacity>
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
                      {employee.employee_id} &bull;{' '}
                      {employee.role?.toUpperCase() || 'EMPLOYEE'}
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
                {selectedRoles
                  .map((r) => r.charAt(0).toUpperCase() + r.slice(1))
                  .join(', ')}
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
                ? `${formatDateDDMMYYYY(startDate)} - ${formatDateDDMMYYYY(endDate)}`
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

      {/* Save Template Modal */}
      <Modal visible={showSaveModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent} data-testid="save-template-modal">
            <Text style={styles.modalTitle}>Save Audience Template</Text>
            <Text style={styles.modalSubtitle}>
              Save the current filters so you can reuse them later.
            </Text>

            <View style={styles.modalPreview}>
              <Text style={styles.modalPreviewLabel}>Department</Text>
              <Text style={styles.modalPreviewValue}>{filterDepartment}</Text>
              {selectedRoles.length > 0 && (
                <>
                  <Text style={styles.modalPreviewLabel}>Roles</Text>
                  <Text style={styles.modalPreviewValue}>
                    {selectedRoles
                      .map((r) => r.charAt(0).toUpperCase() + r.slice(1))
                      .join(', ')}
                  </Text>
                </>
              )}
              {selectedBranches.length > 0 && (
                <>
                  <Text style={styles.modalPreviewLabel}>Branches</Text>
                  <Text style={styles.modalPreviewValue}>
                    {selectedBranches.join(', ')}
                  </Text>
                </>
              )}
            </View>

            <Text style={styles.label}>Template Name</Text>
            <TextInput
              style={styles.input}
              value={templateName}
              onChangeText={setTemplateName}
              placeholder="e.g. All Retail Employees"
              placeholderTextColor={Colors.textDisabled}
              data-testid="template-name-input"
            />

            <View style={styles.modalActions}>
              <TouchableOpacity
                style={styles.modalCancelBtn}
                onPress={() => {
                  setShowSaveModal(false);
                  setTemplateName('');
                }}
                data-testid="template-modal-cancel-btn"
              >
                <Text style={styles.modalCancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[
                  styles.modalSaveBtn,
                  savingTemplate && { opacity: 0.6 },
                ]}
                onPress={handleSaveTemplate}
                disabled={savingTemplate}
                data-testid="template-modal-save-btn"
              >
                <Text style={styles.modalSaveText}>
                  {savingTemplate ? 'Saving...' : 'Save Template'}
                </Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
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
  scrollView: { flex: 1 },
  loadingContainer: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  section: { paddingHorizontal: 24, paddingVertical: 16 },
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
  formMeta: { flexDirection: 'row', gap: 16 },
  metaItem: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  metaText: { fontSize: 13, color: Colors.textSecondary },
  label: { fontSize: 14, color: Colors.textSecondary, marginBottom: 8, marginTop: 12 },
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
  dateInfoText: { fontSize: 13, color: Colors.info, flex: 1 },
  selectAllButton: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    backgroundColor: Colors.primary,
    borderRadius: 6,
  },
  selectAllText: { fontSize: 13, fontWeight: '600', color: Colors.white },
  selectAllButtonDisabled: { opacity: 0.5 },
  filterContainer: { marginBottom: 16 },
  filterChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: Colors.cardBackground,
    borderRadius: 20,
    marginRight: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  filterChipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterChipText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  filterChipTextActive: { color: Colors.white },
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
  requiredNoticeText: { fontSize: 13, color: Colors.warning, flex: 1 },
  showingText: { fontSize: 13, color: Colors.textSecondary, marginBottom: 8 },
  // Multi-select chips
  multiSelectContainer: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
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
  multiChipActive: { backgroundColor: '#E8F5E9', borderColor: '#4CAF50' },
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
  multiChipCheckActive: { backgroundColor: '#4CAF50', borderColor: '#4CAF50' },
  multiChipText: { fontSize: 13, fontWeight: '600', color: Colors.textSecondary },
  multiChipTextActive: { color: '#2E7D32' },
  clearFilterBtn: { alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 4, marginBottom: 8 },
  clearFilterText: { fontSize: 12, color: Colors.primary, textDecorationLine: 'underline' },
  activeFiltersBar: {
    backgroundColor: '#E3F2FD',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginBottom: 8,
  },
  activeFiltersText: { fontSize: 12, color: '#1565C0', fontWeight: '600' },
  // Templates
  templateSection: { marginBottom: 16 },
  templateToggle: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: '#FFF8E1',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#FFD54F',
  },
  templateToggleText: { fontSize: 14, fontWeight: '600', color: '#F57F17' },
  templateList: { marginTop: 8, gap: 8 },
  templateCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  templateInfo: { flex: 1, paddingHorizontal: 14, paddingVertical: 10 },
  templateCardName: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary, marginBottom: 2 },
  templateCardDetail: { fontSize: 12, color: Colors.textSecondary },
  templateDeleteBtn: {
    paddingHorizontal: 14,
    paddingVertical: 12,
    backgroundColor: '#FFEBEE',
  },
  templateDeleteText: { fontSize: 14, fontWeight: '700', color: '#C62828' },
  saveTemplateBtn: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFF8E1',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#FFD54F',
    marginBottom: 12,
  },
  saveTemplateBtnText: { fontSize: 13, fontWeight: '600', color: '#F57F17' },
  // Employee cards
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
  employeeCardSelected: { borderColor: Colors.primary, borderWidth: 2 },
  employeeInfo: { flexDirection: 'row', alignItems: 'center', flex: 1 },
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
  checkboxSelected: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  employeeDetails: { flex: 1 },
  employeeName: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary, marginBottom: 4 },
  employeeMeta: { fontSize: 12, color: Colors.textSecondary },
  // Summary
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
  summaryLabel: { fontSize: 14, color: Colors.textSecondary },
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
  publishButtonDisabled: { opacity: 0.6 },
  publishButtonText: { color: Colors.white, fontSize: 18, fontWeight: 'bold' },
  // Modal
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
  },
  modalContent: {
    backgroundColor: '#fff',
    borderRadius: 16,
    padding: 24,
    width: '100%',
    maxWidth: 440,
  },
  modalTitle: { fontSize: 18, fontWeight: 'bold', color: Colors.textPrimary, marginBottom: 4 },
  modalSubtitle: { fontSize: 13, color: Colors.textSecondary, marginBottom: 16 },
  modalPreview: {
    backgroundColor: '#F5F5F5',
    borderRadius: 10,
    padding: 12,
    marginBottom: 8,
  },
  modalPreviewLabel: { fontSize: 11, fontWeight: '700', color: Colors.textSecondary, marginTop: 6 },
  modalPreviewValue: { fontSize: 14, color: Colors.textPrimary },
  modalActions: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 20,
  },
  modalCancelBtn: {
    flex: 1,
    padding: 12,
    borderRadius: 8,
    backgroundColor: '#F5F5F5',
    alignItems: 'center',
  },
  modalCancelText: { fontSize: 14, fontWeight: '600', color: Colors.textSecondary },
  modalSaveBtn: {
    flex: 1,
    padding: 12,
    borderRadius: 8,
    backgroundColor: Colors.primary,
    alignItems: 'center',
  },
  modalSaveText: { fontSize: 14, fontWeight: '600', color: Colors.white },
});
