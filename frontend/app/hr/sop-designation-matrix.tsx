import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  TextInput,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { sopAPI, designationAPI, userAPI } from '../../services/api';

interface SOP {
  sop_code: string;
  title: string;
  category: string;
  status: string;
  roles_applicable: string[];
  designations_applicable: string[];
  assigned_employees: string[];
  seniority_filter?: string;
  requires_daily_checklist?: boolean;
}

interface Employee {
  employee_id: string;
  name: string;
  designation: string;
  branch_id: string;
  role: string;
}

const CATEGORIES = [
  { key: 'all', label: 'All' },
  { key: 'store_operations', label: 'Store Operations' },
  { key: 'sales', label: 'Sales' },
  { key: 'inventory', label: 'Inventory' },
  { key: 'security', label: 'Security' },
  { key: 'finance', label: 'Finance' },
  { key: 'hr', label: 'HR' },
  { key: 'customer_service', label: 'Customer Service' },
];

export default function SOPDesignationMatrixPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [designations, setDesignations] = useState<string[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  
  // Modal states
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [selectedSOP, setSelectedSOP] = useState<SOP | null>(null);
  const [selectedDesignations, setSelectedDesignations] = useState<string[]>([]);
  const [selectedEmployees, setSelectedEmployees] = useState<string[]>([]);
  const [seniorityFilter, setSeniorityFilter] = useState('all');
  const [employeeSearch, setEmployeeSearch] = useState('');
  
  // Add designation modal
  const [showAddDesignationModal, setShowAddDesignationModal] = useState(false);
  const [newDesignation, setNewDesignation] = useState('');

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const response = await sopAPI.getAssignmentMatrix();
      setSOPs(response.data.sops || []);
      setDesignations(response.data.designations || []);
      setEmployees(response.data.employees || []);
    } catch (error) {
      console.error('Error loading data:', error);
      Alert.alert('Error', 'Failed to load data');
    } finally {
      setLoading(false);
    }
  };

  const filteredSOPs = sops.filter(sop => {
    const matchesCategory = selectedCategory === 'all' || sop.category === selectedCategory;
    const matchesSearch = searchQuery === '' || 
      sop.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      sop.sop_code.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesCategory && matchesSearch;
  });

  const filteredEmployees = employees.filter(emp => {
    if (!employeeSearch) return true;
    return emp.name.toLowerCase().includes(employeeSearch.toLowerCase()) ||
           emp.employee_id.toLowerCase().includes(employeeSearch.toLowerCase()) ||
           (emp.designation && emp.designation.toLowerCase().includes(employeeSearch.toLowerCase()));
  });

  const openAssignModal = (sop: SOP) => {
    setSelectedSOP(sop);
    setSelectedDesignations(sop.designations_applicable || []);
    setSelectedEmployees(sop.assigned_employees || []);
    setSeniorityFilter(sop.seniority_filter || 'all');
    setEmployeeSearch('');
    setShowAssignModal(true);
  };

  const toggleDesignation = (designation: string) => {
    setSelectedDesignations(prev => 
      prev.includes(designation) 
        ? prev.filter(d => d !== designation)
        : [...prev, designation]
    );
  };

  const toggleEmployee = (employeeId: string) => {
    setSelectedEmployees(prev => 
      prev.includes(employeeId) 
        ? prev.filter(e => e !== employeeId)
        : [...prev, employeeId]
    );
  };

  const saveAssignments = async () => {
    if (!selectedSOP) return;
    
    setSaving(true);
    try {
      await sopAPI.updateAssignments(selectedSOP.sop_code, {
        designations_applicable: selectedDesignations,
        assigned_employees: selectedEmployees,
        seniority_filter: seniorityFilter,
      });
      
      // Update local state
      setSOPs(prev => prev.map(sop => 
        sop.sop_code === selectedSOP.sop_code 
          ? { ...sop, designations_applicable: selectedDesignations, assigned_employees: selectedEmployees, seniority_filter: seniorityFilter }
          : sop
      ));
      
      setShowAssignModal(false);
      Alert.alert('Success', 'SOP assignments updated successfully');
    } catch (error) {
      console.error('Error saving assignments:', error);
      Alert.alert('Error', 'Failed to save assignments');
    } finally {
      setSaving(false);
    }
  };

  const addNewDesignation = async () => {
    if (!newDesignation.trim()) {
      Alert.alert('Error', 'Please enter a designation name');
      return;
    }
    
    try {
      await designationAPI.create(newDesignation.trim(), user?.employee_id || 'HR001');
      setDesignations(prev => [...prev, newDesignation.trim()].sort());
      setNewDesignation('');
      setShowAddDesignationModal(false);
      Alert.alert('Success', 'Designation added successfully');
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to add designation');
    }
  };

  const getAssignmentCount = (sop: SOP) => {
    const designationCount = (sop.designations_applicable || []).length;
    const employeeCount = (sop.assigned_employees || []).length;
    const roleCount = (sop.roles_applicable || []).length;
    return { designationCount, employeeCount, roleCount };
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading assignment matrix...</Text>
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
        <Text style={styles.headerTitle}>SOP Assignment Matrix</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Info Banner */}
      <View style={styles.infoBanner}>
        <Ionicons name="information-circle" size={20} color={Colors.info} />
        <Text style={styles.infoText}>
          Assign SOPs to specific designations or individual employees. Tap on an SOP to configure assignments.
        </Text>
      </View>

      {/* Search & Filter */}
      <View style={styles.filterSection}>
        <View style={styles.searchBox}>
          <Ionicons name="search" size={20} color={Colors.textSecondary} />
          <TextInput
            style={styles.searchInput}
            placeholder="Search SOPs..."
            value={searchQuery}
            onChangeText={setSearchQuery}
            placeholderTextColor={Colors.textDisabled}
          />
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.categoryScroll}>
          {CATEGORIES.map(cat => (
            <TouchableOpacity
              key={cat.key}
              style={[styles.categoryChip, selectedCategory === cat.key && styles.categoryChipActive]}
              onPress={() => setSelectedCategory(cat.key)}
            >
              <Text style={[styles.categoryChipText, selectedCategory === cat.key && styles.categoryChipTextActive]}>
                {cat.label}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>

      {/* SOP List */}
      <ScrollView style={styles.sopList} contentContainerStyle={{ paddingBottom: 100 }}>
        {filteredSOPs.map(sop => {
          const counts = getAssignmentCount(sop);
          return (
            <TouchableOpacity
              key={sop.sop_code}
              style={styles.sopCard}
              onPress={() => openAssignModal(sop)}
              data-testid={`sop-card-${sop.sop_code}`}
            >
              <View style={styles.sopHeader}>
                <View style={styles.sopTitleRow}>
                  <Text style={styles.sopCode}>{sop.sop_code}</Text>
                  {sop.status === 'active' && (
                    <View style={styles.activeBadge}>
                      <Text style={styles.activeBadgeText}>Active</Text>
                    </View>
                  )}
                </View>
                <Text style={styles.sopTitle}>{sop.title}</Text>
              </View>
              
              <View style={styles.assignmentSummary}>
                <View style={styles.assignmentBadge}>
                  <Ionicons name="people" size={14} color={Colors.primary} />
                  <Text style={styles.assignmentBadgeText}>{counts.roleCount} Roles</Text>
                </View>
                <View style={styles.assignmentBadge}>
                  <Ionicons name="briefcase" size={14} color="#8B5CF6" />
                  <Text style={styles.assignmentBadgeText}>{counts.designationCount} Designations</Text>
                </View>
                <View style={styles.assignmentBadge}>
                  <Ionicons name="person" size={14} color="#10b981" />
                  <Text style={styles.assignmentBadgeText}>{counts.employeeCount} Individual</Text>
                </View>
              </View>
              
              <View style={styles.sopFooter}>
                <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
              </View>
            </TouchableOpacity>
          );
        })}
        
        {filteredSOPs.length === 0 && (
          <View style={styles.emptyState}>
            <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyStateText}>No SOPs found</Text>
          </View>
        )}
      </ScrollView>

      {/* Assignment Modal */}
      <Modal visible={showAssignModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Assign SOP</Text>
              <TouchableOpacity onPress={() => setShowAssignModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            {selectedSOP && (
              <ScrollView style={styles.modalBody}>
                <Text style={styles.modalSopTitle}>{selectedSOP.title}</Text>
                <Text style={styles.modalSopCode}>{selectedSOP.sop_code}</Text>
                
                {/* Seniority Filter */}
                <View style={styles.section}>
                  <Text style={styles.sectionTitle}>Seniority Level</Text>
                  <View style={styles.seniorityOptions}>
                    {['all', 'senior', 'junior'].map(level => (
                      <TouchableOpacity
                        key={level}
                        style={[styles.seniorityChip, seniorityFilter === level && styles.seniorityChipActive]}
                        onPress={() => setSeniorityFilter(level)}
                      >
                        <Text style={[styles.seniorityChipText, seniorityFilter === level && styles.seniorityChipTextActive]}>
                          {level.charAt(0).toUpperCase() + level.slice(1)}
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </View>

                {/* Designations */}
                <View style={styles.section}>
                  <View style={styles.sectionHeader}>
                    <Text style={styles.sectionTitle}>
                      Designations ({selectedDesignations.length} selected)
                    </Text>
                    <View style={styles.selectAllButtons}>
                      <TouchableOpacity 
                        style={styles.selectAllBtn}
                        onPress={() => setSelectedDesignations([...designations])}
                      >
                        <Text style={styles.selectAllBtnText}>Select All</Text>
                      </TouchableOpacity>
                      <TouchableOpacity 
                        style={styles.clearAllBtn}
                        onPress={() => setSelectedDesignations([])}
                      >
                        <Text style={styles.clearAllBtnText}>Clear</Text>
                      </TouchableOpacity>
                    </View>
                  </View>
                  <View style={styles.chipContainer}>
                    {designations.map(designation => (
                      <TouchableOpacity
                        key={designation}
                        style={[styles.chip, selectedDesignations.includes(designation) && styles.chipSelected]}
                        onPress={() => toggleDesignation(designation)}
                      >
                        {selectedDesignations.includes(designation) && (
                          <Ionicons name="checkmark-circle" size={16} color="#fff" />
                        )}
                        <Text style={[styles.chipText, selectedDesignations.includes(designation) && styles.chipTextSelected]}>
                          {designation}
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </View>

                {/* Individual Employees */}
                <View style={styles.section}>
                  <View style={styles.sectionHeader}>
                    <Text style={styles.sectionTitle}>
                      Individual Employees ({selectedEmployees.length} selected)
                    </Text>
                    <View style={styles.selectAllButtons}>
                      <TouchableOpacity 
                        style={styles.selectAllBtn}
                        onPress={() => setSelectedEmployees(filteredEmployees.map(e => e.employee_id))}
                      >
                        <Text style={styles.selectAllBtnText}>Select All</Text>
                      </TouchableOpacity>
                      <TouchableOpacity 
                        style={styles.clearAllBtn}
                        onPress={() => setSelectedEmployees([])}
                      >
                        <Text style={styles.clearAllBtnText}>Clear</Text>
                      </TouchableOpacity>
                    </View>
                  </View>
                  <View style={styles.employeeSearchBox}>
                    <Ionicons name="search" size={18} color={Colors.textSecondary} />
                    <TextInput
                      style={styles.employeeSearchInput}
                      placeholder="Search employees..."
                      value={employeeSearch}
                      onChangeText={setEmployeeSearch}
                      placeholderTextColor={Colors.textDisabled}
                    />
                  </View>
                  <View style={styles.employeeList}>
                    {filteredEmployees.slice(0, 20).map(emp => (
                      <TouchableOpacity
                        key={emp.employee_id}
                        style={[styles.employeeItem, selectedEmployees.includes(emp.employee_id) && styles.employeeItemSelected]}
                        onPress={() => toggleEmployee(emp.employee_id)}
                      >
                        <View style={styles.employeeInfo}>
                          <Text style={styles.employeeName}>{emp.name}</Text>
                          <Text style={styles.employeeDetails}>{emp.employee_id} • {emp.designation || emp.role}</Text>
                        </View>
                        {selectedEmployees.includes(emp.employee_id) && (
                          <Ionicons name="checkmark-circle" size={20} color="#10b981" />
                        )}
                      </TouchableOpacity>
                    ))}
                    {filteredEmployees.length > 20 && (
                      <Text style={styles.moreText}>+ {filteredEmployees.length - 20} more employees</Text>
                    )}
                  </View>
                </View>
              </ScrollView>
            )}
            
            <View style={styles.modalFooter}>
              <TouchableOpacity style={styles.cancelButton} onPress={() => setShowAssignModal(false)}>
                <Text style={styles.cancelButtonText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={[styles.saveButton, saving && styles.saveButtonDisabled]} 
                onPress={saveAssignments}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator size="small" color="#fff" />
                ) : (
                  <Text style={styles.saveButtonText}>Save Assignments</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Add Designation Modal */}
      <Modal visible={showAddDesignationModal} animationType="fade" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.smallModal}>
            <Text style={styles.modalTitle}>Add New Designation</Text>
            <TextInput
              style={styles.designationInput}
              placeholder="Enter designation name"
              value={newDesignation}
              onChangeText={setNewDesignation}
              placeholderTextColor={Colors.textDisabled}
            />
            <View style={styles.modalFooter}>
              <TouchableOpacity style={styles.cancelButton} onPress={() => setShowAddDesignationModal(false)}>
                <Text style={styles.cancelButtonText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.saveButton} onPress={addNewDesignation}>
                <Text style={styles.saveButtonText}>Add</Text>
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
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  addButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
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
  infoBanner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    padding: 12,
    backgroundColor: '#eff6ff',
    margin: 16,
    borderRadius: 8,
    gap: 8,
  },
  infoText: {
    flex: 1,
    fontSize: 13,
    color: Colors.info,
    lineHeight: 18,
  },
  filterSection: {
    paddingHorizontal: 16,
    paddingBottom: 12,
  },
  searchBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 12,
  },
  searchInput: {
    flex: 1,
    marginLeft: 8,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  categoryScroll: {
    flexDirection: 'row',
  },
  categoryChip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  categoryChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  categoryChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  categoryChipTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  sopList: {
    flex: 1,
    paddingHorizontal: 16,
  },
  sopCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopHeader: {
    marginBottom: 12,
  },
  sopTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
  },
  sopCode: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  activeBadge: {
    backgroundColor: '#d1fae5',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  activeBadgeText: {
    fontSize: 10,
    fontWeight: '600',
    color: '#059669',
  },
  sopTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  assignmentSummary: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  assignmentBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#f3f4f6',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 16,
    gap: 4,
  },
  assignmentBadgeText: {
    fontSize: 12,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  sopFooter: {
    position: 'absolute',
    right: 16,
    top: '50%',
    marginTop: -10,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 48,
  },
  emptyStateText: {
    fontSize: 16,
    color: Colors.textDisabled,
    marginTop: 12,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: Colors.background,
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    maxHeight: '90%',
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
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  modalBody: {
    padding: 16,
    maxHeight: 500,
  },
  modalSopTitle: {
    fontSize: 17,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  modalSopCode: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  section: {
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 10,
  },
  seniorityOptions: {
    flexDirection: 'row',
    gap: 8,
  },
  seniorityChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  seniorityChipActive: {
    backgroundColor: '#8B5CF6',
    borderColor: '#8B5CF6',
  },
  seniorityChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  seniorityChipTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  chipContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 4,
  },
  chipSelected: {
    backgroundColor: '#8B5CF6',
    borderColor: '#8B5CF6',
  },
  chipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  chipTextSelected: {
    color: '#fff',
    fontWeight: '600',
  },
  employeeSearchBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 10,
  },
  employeeSearchInput: {
    flex: 1,
    marginLeft: 6,
    fontSize: 14,
    color: Colors.textPrimary,
  },
  employeeList: {
    maxHeight: 200,
  },
  employeeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: 8,
    marginBottom: 6,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeItemSelected: {
    backgroundColor: '#d1fae5',
    borderColor: '#10b981',
  },
  employeeInfo: {
    flex: 1,
  },
  employeeName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeDetails: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  moreText: {
    fontSize: 12,
    color: Colors.textSecondary,
    textAlign: 'center',
    paddingVertical: 8,
  },
  modalFooter: {
    flexDirection: 'row',
    padding: 16,
    gap: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  cancelButton: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  cancelButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  saveButton: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: Colors.primary,
    alignItems: 'center',
  },
  saveButtonDisabled: {
    opacity: 0.6,
  },
  saveButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
  smallModal: {
    backgroundColor: Colors.cardBackground,
    margin: 20,
    borderRadius: 16,
    padding: 20,
  },
  designationInput: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 12,
    fontSize: 15,
    color: Colors.textPrimary,
    borderWidth: 1,
    borderColor: Colors.border,
    marginVertical: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  selectAllButtons: {
    flexDirection: 'row',
    gap: 8,
  },
  selectAllBtn: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    backgroundColor: Colors.primary + '15',
    borderRadius: 6,
  },
  selectAllBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.primary,
  },
  clearAllBtn: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    backgroundColor: Colors.backgroundLight,
    borderRadius: 6,
  },
  clearAllBtnText: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
});
