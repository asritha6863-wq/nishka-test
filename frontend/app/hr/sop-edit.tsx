import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  ActivityIndicator,
  Alert,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

interface SOPStep {
  step_no: number;
  step_title: string;
  step_description: string;
  attachment_url?: string;
}

interface SOPForm {
  sop_code: string;
  title: string;
  category: string;
  department: string;
  country_scope: string;
  description: string;
  steps: SOPStep[];
  roles_applicable: string[];
  status: string;
  version: string;
}

const CATEGORIES = [
  { key: 'store_operations', label: 'Store Operations' },
  { key: 'sales', label: 'Sales' },
  { key: 'inventory', label: 'Inventory' },
  { key: 'security', label: 'Security' },
  { key: 'finance', label: 'Finance' },
  { key: 'hr', label: 'HR' },
  { key: 'customer_service', label: 'Customer Service' },
];

const DEPARTMENTS = [
  'Retail', 'Sales', 'Inventory', 'Security', 'Finance', 'HR', 
  'Customer Service', 'Operations', 'Warehouse', 'Head Office'
];

const COUNTRIES = ['Global', 'UAE', 'India'];

const ROLES = ['employee', 'manager', 'director', 'hr', 'coo', 'hod'];

const STATUSES = [
  { key: 'draft', label: 'Draft', color: '#9ca3af' },
  { key: 'pending_approval', label: 'Pending Approval', color: '#f59e0b' },
  { key: 'active', label: 'Active', color: '#10b981' },
  { key: 'rejected', label: 'Rejected', color: '#ef4444' },
  { key: 'archived', label: 'Archived', color: '#6b7280' },
];

const APPROVER_ROLES = ['coo', 'chairman', 'director'];

export default function SOPEditPage() {
  const router = useRouter();
  const params = useLocalSearchParams<{ sop_code?: string }>();
  const user = useAuthStore((state) => state.user);
  const isAuthLoading = useAuthStore((state) => state.isLoading);
  const isEditing = !!params.sop_code;
  
  const [loading, setLoading] = useState(isEditing);
  const [saving, setSaving] = useState(false);
  const [submittingForApproval, setSubmittingForApproval] = useState(false);
  const [approvers, setApprovers] = useState<any[]>([]);
  const [selectedApprover, setSelectedApprover] = useState<string>('');
  const [showApprovalModal, setShowApprovalModal] = useState(false);
  const [form, setForm] = useState<SOPForm>({
    sop_code: '',
    title: '',
    category: 'store_operations',
    department: 'Retail',
    country_scope: 'Global',
    description: '',
    steps: [{ step_no: 1, step_title: '', step_description: '' }],
    roles_applicable: ['employee', 'manager'],
    status: 'draft',
    version: '1.0',
  });
  const [sopDetails, setSOPDetails] = useState<any>(null); // Full SOP data including approval info

  useEffect(() => {
    if (isEditing) {
      loadSOP();
    }
    loadApprovers();
  }, [params.sop_code]);

  const loadApprovers = async () => {
    try {
      const response = await api.get('/users');
      const validApprovers = response.data.filter((u: any) => 
        APPROVER_ROLES.includes(u.role)
      );
      setApprovers(validApprovers);
    } catch (error) {
      console.error('Failed to load approvers:', error);
    }
  };

  const loadSOP = async () => {
    try {
      const response = await api.get(`/sops/${params.sop_code}`);
      setForm(response.data);
      setSOPDetails(response.data);
    } catch (error) {
      console.error('Failed to load SOP:', error);
      Alert.alert('Error', 'Failed to load SOP');
      router.back();
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    // Validation
    if (!form.sop_code.trim()) {
      Alert.alert('Error', 'SOP Code is required');
      return;
    }
    if (!form.title.trim()) {
      Alert.alert('Error', 'Title is required');
      return;
    }
    if (!form.description.trim()) {
      Alert.alert('Error', 'Description is required');
      return;
    }
    if (form.steps.length === 0 || !form.steps[0].step_title.trim()) {
      Alert.alert('Error', 'At least one step is required');
      return;
    }

    console.log('Saving SOP:', form.sop_code);
    setSaving(true);
    try {
      const dataToSave = {
        ...form,
        created_by: user?.employee_id,
      };
      
      if (isEditing) {
        await api.put(`/sops/${params.sop_code}`, dataToSave);
        Alert.alert('Success', 'SOP updated successfully');
      } else {
        console.log('Creating new SOP...');
        const response = await api.post('/sops', dataToSave);
        console.log('SOP created:', response.data);
        Alert.alert('Success', 'SOP created successfully as Draft. Submit for approval when ready.');
      }
      // Use replace instead of back to navigate to SOPs list
      router.replace('/(tabs)/sops');
    } catch (error: any) {
      console.error('Failed to save SOP:', error);
      Alert.alert('Error', error.response?.data?.detail || 'Failed to save SOP');
    } finally {
      setSaving(false);
    }
  };

  const handleSubmitForApproval = async () => {
    if (!selectedApprover) {
      Alert.alert('Error', 'Please select an approver');
      return;
    }
    
    setSubmittingForApproval(true);
    try {
      await api.post('/sops/submit-for-approval', {
        sop_code: form.sop_code,
        approver_id: selectedApprover,
        submitted_by: user?.employee_id
      });
      
      Alert.alert('Success', 'SOP submitted for approval');
      setShowApprovalModal(false);
      router.replace('/(tabs)/sops');
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to submit for approval');
    } finally {
      setSubmittingForApproval(false);
    }
  };

  const handleDelete = async () => {
    Alert.alert(
      'Delete SOP',
      'Are you sure you want to delete this SOP? This action cannot be undone.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: async () => {
            try {
              await api.delete(`/sops/${params.sop_code}`);
              Alert.alert('Success', 'SOP deleted successfully');
              router.back();
            } catch (error) {
              Alert.alert('Error', 'Failed to delete SOP');
            }
          }
        }
      ]
    );
  };

  const addStep = () => {
    setForm({
      ...form,
      steps: [
        ...form.steps,
        { step_no: form.steps.length + 1, step_title: '', step_description: '' }
      ]
    });
  };

  const removeStep = (index: number) => {
    if (form.steps.length <= 1) return;
    const newSteps = form.steps.filter((_, i) => i !== index).map((step, i) => ({
      ...step,
      step_no: i + 1
    }));
    setForm({ ...form, steps: newSteps });
  };

  const updateStep = (index: number, field: string, value: string) => {
    const newSteps = [...form.steps];
    newSteps[index] = { ...newSteps[index], [field]: value };
    setForm({ ...form, steps: newSteps });
  };

  const toggleRole = (role: string) => {
    const roles = form.roles_applicable.includes(role)
      ? form.roles_applicable.filter(r => r !== role)
      : [...form.roles_applicable, role];
    setForm({ ...form, roles_applicable: roles });
  };

  // Show loading while auth is being checked
  if (isAuthLoading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={{ marginTop: 12, color: Colors.textSecondary }}>Loading...</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Check authorization after auth is loaded
  if (!['hr', 'superadmin', 'coo'].includes(user?.role || '')) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
            <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
          </TouchableOpacity>
          <Text style={styles.headerTitle}>Access Denied</Text>
        </View>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.error} />
          <Text style={styles.accessDeniedText}>
            You don't have permission to manage SOPs.
          </Text>
        </View>
      </SafeAreaView>
    );
  }

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>
          {isEditing ? 'Edit SOP' : 'Create New SOP'}
        </Text>
        {isEditing && (
          <TouchableOpacity onPress={handleDelete} style={styles.deleteButton}>
            <Ionicons name="trash-outline" size={22} color={Colors.error} />
          </TouchableOpacity>
        )}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Basic Info Section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Basic Information</Text>
          
          <Text style={styles.label}>SOP Code *</Text>
          <TextInput
            style={[styles.input, isEditing && styles.inputDisabled]}
            value={form.sop_code}
            onChangeText={(text) => setForm({ ...form, sop_code: text.toUpperCase() })}
            placeholder="e.g., SOP-STORE-001"
            placeholderTextColor={Colors.textSecondary}
            editable={!isEditing}
          />

          <Text style={styles.label}>Title *</Text>
          <TextInput
            style={styles.input}
            value={form.title}
            onChangeText={(text) => setForm({ ...form, title: text })}
            placeholder="SOP Title"
            placeholderTextColor={Colors.textSecondary}
          />

          <Text style={styles.label}>Description *</Text>
          <TextInput
            style={[styles.input, styles.textArea]}
            value={form.description}
            onChangeText={(text) => setForm({ ...form, description: text })}
            placeholder="Brief description of this SOP"
            placeholderTextColor={Colors.textSecondary}
            multiline
            numberOfLines={4}
          />
        </View>

        {/* Classification Section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Classification</Text>
          
          <Text style={styles.label}>Category</Text>
          <View style={styles.chipContainer}>
            {CATEGORIES.map((cat) => (
              <TouchableOpacity
                key={cat.key}
                style={[
                  styles.chip,
                  form.category === cat.key && styles.chipActive
                ]}
                onPress={() => setForm({ ...form, category: cat.key })}
              >
                <Text style={[
                  styles.chipText,
                  form.category === cat.key && styles.chipTextActive
                ]}>
                  {cat.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Department</Text>
          <View style={styles.selectWrapper}>
            {Platform.OS === 'web' ? (
              <select
                value={form.department}
                onChange={(e: any) => setForm({ ...form, department: e.target.value })}
                style={styles.webSelect as any}
              >
                {DEPARTMENTS.map((dept) => (
                  <option key={dept} value={dept}>{dept}</option>
                ))}
              </select>
            ) : (
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                {DEPARTMENTS.map((dept) => (
                  <TouchableOpacity
                    key={dept}
                    style={[
                      styles.chip,
                      form.department === dept && styles.chipActive
                    ]}
                    onPress={() => setForm({ ...form, department: dept })}
                  >
                    <Text style={[
                      styles.chipText,
                      form.department === dept && styles.chipTextActive
                    ]}>
                      {dept}
                    </Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
            )}
          </View>

          <Text style={styles.label}>Country Scope</Text>
          <View style={styles.chipContainer}>
            {COUNTRIES.map((country) => (
              <TouchableOpacity
                key={country}
                style={[
                  styles.chip,
                  form.country_scope === country && styles.chipActive
                ]}
                onPress={() => setForm({ ...form, country_scope: country })}
              >
                <Text style={[
                  styles.chipText,
                  form.country_scope === country && styles.chipTextActive
                ]}>
                  {country}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Applicable Roles</Text>
          <View style={styles.chipContainer}>
            {ROLES.map((role) => (
              <TouchableOpacity
                key={role}
                style={[
                  styles.chip,
                  form.roles_applicable.includes(role) && styles.chipActive
                ]}
                onPress={() => toggleRole(role)}
              >
                <Text style={[
                  styles.chipText,
                  form.roles_applicable.includes(role) && styles.chipTextActive
                ]}>
                  {role}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Status</Text>
          <View style={styles.chipContainer}>
            {STATUSES.map((status) => (
              <TouchableOpacity
                key={status.key}
                style={[
                  styles.chip,
                  form.status === status.key && styles.chipActive,
                  status.key === 'active' && form.status === status.key && styles.chipActiveGreen
                ]}
                onPress={() => setForm({ ...form, status: status.key })}
              >
                <Text style={[
                  styles.chipText,
                  form.status === status.key && styles.chipTextActive
                ]}>
                  {status.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Version</Text>
          <TextInput
            style={[styles.input, { width: 120 }]}
            value={form.version}
            onChangeText={(text) => setForm({ ...form, version: text })}
            placeholder="1.0"
            placeholderTextColor={Colors.textSecondary}
          />
        </View>

        {/* Steps Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Procedure Steps</Text>
            <TouchableOpacity onPress={addStep} style={styles.addStepBtn}>
              <Ionicons name="add-circle-outline" size={20} color={Colors.primary} />
              <Text style={styles.addStepText}>Add Step</Text>
            </TouchableOpacity>
          </View>

          {form.steps.map((step, index) => (
            <View key={index} style={styles.stepCard}>
              <View style={styles.stepHeader}>
                <View style={styles.stepNumber}>
                  <Text style={styles.stepNumberText}>{step.step_no}</Text>
                </View>
                <Text style={styles.stepLabel}>Step {step.step_no}</Text>
                {form.steps.length > 1 && (
                  <TouchableOpacity 
                    onPress={() => removeStep(index)}
                    style={styles.removeStepBtn}
                  >
                    <Ionicons name="close-circle" size={22} color={Colors.error} />
                  </TouchableOpacity>
                )}
              </View>
              
              <TextInput
                style={styles.stepInput}
                value={step.step_title}
                onChangeText={(text) => updateStep(index, 'step_title', text)}
                placeholder="Step Title"
                placeholderTextColor={Colors.textSecondary}
              />
              
              <TextInput
                style={[styles.stepInput, styles.stepTextArea]}
                value={step.step_description}
                onChangeText={(text) => updateStep(index, 'step_description', text)}
                placeholder="Detailed description of this step..."
                placeholderTextColor={Colors.textSecondary}
                multiline
                numberOfLines={3}
              />
            </View>
          ))}
        </View>

        {/* Save Button */}
        <TouchableOpacity
          style={[styles.saveButton, saving && styles.saveButtonDisabled]}
          onPress={handleSave}
          disabled={saving}
          testID="save-sop-button"
        >
          {saving ? (
            <ActivityIndicator size="small" color={Colors.white} />
          ) : (
            <>
              <Ionicons name="checkmark-circle-outline" size={22} color={Colors.white} />
              <Text style={styles.saveButtonText}>
                {isEditing ? 'Update SOP' : 'Save as Draft'}
              </Text>
            </>
          )}
        </TouchableOpacity>

        {/* Submit for Approval Button - Only show for draft/rejected SOPs */}
        {isEditing && (form.status === 'draft' || form.status === 'rejected') && (
          <TouchableOpacity
            style={styles.submitApprovalButton}
            onPress={() => setShowApprovalModal(true)}
          >
            <Ionicons name="send-outline" size={20} color={Colors.white} />
            <Text style={styles.submitApprovalButtonText}>Submit for Approval</Text>
          </TouchableOpacity>
        )}

        {/* Approval Status Banner */}
        {isEditing && sopDetails && (
          <View style={[
            styles.approvalBanner,
            { backgroundColor: STATUSES.find(s => s.key === form.status)?.color + '20' || '#f3f4f6' }
          ]}>
            <View style={[
              styles.approvalStatusDot,
              { backgroundColor: STATUSES.find(s => s.key === form.status)?.color || '#9ca3af' }
            ]} />
            <View style={styles.approvalBannerContent}>
              <Text style={styles.approvalStatusText}>
                Status: {STATUSES.find(s => s.key === form.status)?.label || form.status}
              </Text>
              {sopDetails.approver_id && (
                <Text style={styles.approvalInfo}>
                  Approver: {approvers.find(a => a.employee_id === sopDetails.approver_id)?.name || sopDetails.approver_id}
                </Text>
              )}
              {sopDetails.rejection_reason && (
                <Text style={styles.rejectionReason}>
                  Rejection reason: {sopDetails.rejection_reason}
                </Text>
              )}
            </View>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Submit for Approval Modal */}
      <Modal
        visible={showApprovalModal}
        animationType="fade"
        transparent={true}
        onRequestClose={() => setShowApprovalModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Submit for Approval</Text>
              <TouchableOpacity onPress={() => setShowApprovalModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <View style={styles.modalBody}>
              <Text style={styles.modalSubtitle}>
                Select an approver for "{form.title}"
              </Text>
              
              <Text style={styles.label}>Select Approver *</Text>
              {approvers.length === 0 ? (
                <Text style={styles.noApproversText}>No approvers available</Text>
              ) : (
                <View style={styles.approverList}>
                  {approvers.map((approver) => (
                    <TouchableOpacity
                      key={approver.employee_id}
                      style={[
                        styles.approverOption,
                        selectedApprover === approver.employee_id && styles.approverOptionSelected
                      ]}
                      onPress={() => setSelectedApprover(approver.employee_id)}
                    >
                      <View style={styles.approverInfo}>
                        <Text style={styles.approverName}>{approver.name}</Text>
                        <Text style={styles.approverRole}>{approver.role.toUpperCase()}</Text>
                      </View>
                      {selectedApprover === approver.employee_id && (
                        <Ionicons name="checkmark-circle" size={22} color={Colors.primary} />
                      )}
                    </TouchableOpacity>
                  ))}
                </View>
              )}
              
              <View style={styles.modalButtons}>
                <TouchableOpacity
                  style={styles.modalCancelButton}
                  onPress={() => setShowApprovalModal(false)}
                >
                  <Text style={styles.modalCancelButtonText}>Cancel</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.modalSubmitButton, submittingForApproval && { opacity: 0.6 }]}
                  onPress={handleSubmitForApproval}
                  disabled={submittingForApproval || !selectedApprover}
                >
                  {submittingForApproval ? (
                    <ActivityIndicator size="small" color={Colors.white} />
                  ) : (
                    <Text style={styles.modalSubmitButtonText}>Submit</Text>
                  )}
                </TouchableOpacity>
              </View>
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
    backgroundColor: Colors.background,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    backgroundColor: Colors.cardBackground,
  },
  backButton: {
    padding: 8,
    marginRight: 8,
  },
  headerTitle: {
    flex: 1,
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  deleteButton: {
    padding: 8,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  accessDeniedText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 16,
    textAlign: 'center',
  },
  section: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  label: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
    marginBottom: 6,
    marginTop: 12,
  },
  input: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  inputDisabled: {
    backgroundColor: Colors.border,
    color: Colors.textSecondary,
  },
  textArea: {
    height: 100,
    textAlignVertical: 'top',
  },
  selectWrapper: {
    marginTop: 4,
  },
  webSelect: {
    width: '100%',
    height: 48,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  chipContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 4,
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    backgroundColor: Colors.white,
  },
  chipActive: {
    backgroundColor: Colors.primary,
  },
  chipActiveGreen: {
    backgroundColor: Colors.success,
    borderColor: Colors.success,
  },
  chipText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.primary,
    textTransform: 'capitalize',
  },
  chipTextActive: {
    color: Colors.white,
  },
  addStepBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  addStepText: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
  stepCard: {
    backgroundColor: Colors.background,
    borderRadius: 10,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  stepHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  stepNumber: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: Colors.primary,
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 10,
  },
  stepNumberText: {
    color: Colors.white,
    fontSize: 13,
    fontWeight: '700',
  },
  stepLabel: {
    flex: 1,
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  removeStepBtn: {
    padding: 4,
  },
  stepInput: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  stepTextArea: {
    height: 80,
    textAlignVertical: 'top',
  },
  saveButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 16,
    borderRadius: 12,
    gap: 8,
  },
  saveButtonDisabled: {
    opacity: 0.6,
  },
  saveButtonText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: '600',
  },
  // Approval workflow styles
  submitApprovalButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#f59e0b',
    paddingVertical: 14,
    borderRadius: 12,
    gap: 8,
    marginTop: 12,
  },
  submitApprovalButtonText: {
    color: Colors.white,
    fontSize: 15,
    fontWeight: '600',
  },
  approvalBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    padding: 14,
    borderRadius: 10,
    marginTop: 16,
    gap: 10,
  },
  approvalStatusDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginTop: 4,
  },
  approvalBannerContent: {
    flex: 1,
  },
  approvalStatusText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  approvalInfo: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  rejectionReason: {
    fontSize: 12,
    color: '#dc2626',
    marginTop: 6,
    fontStyle: 'italic',
  },
  // Modal styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    width: '100%',
    maxWidth: 400,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.25,
    shadowRadius: 12,
    elevation: 8,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  modalBody: {
    padding: 16,
  },
  modalSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  noApproversText: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontStyle: 'italic',
    textAlign: 'center',
    padding: 20,
  },
  approverList: {
    gap: 8,
    marginTop: 8,
  },
  approverOption: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    backgroundColor: Colors.background,
  },
  approverOptionSelected: {
    borderColor: Colors.primary,
    backgroundColor: Colors.primary + '10',
  },
  approverInfo: {
    flex: 1,
  },
  approverName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  approverRole: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '500',
    marginTop: 2,
  },
  modalButtons: {
    flexDirection: 'row',
    gap: 12,
    marginTop: 20,
  },
  modalCancelButton: {
    flex: 1,
    padding: 14,
    borderRadius: 10,
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  modalCancelButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  modalSubmitButton: {
    flex: 1,
    padding: 14,
    borderRadius: 10,
    backgroundColor: '#f59e0b',
    alignItems: 'center',
  },
  modalSubmitButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.white,
  },
});
