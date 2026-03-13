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
import { useRouter } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

export default function AdminSettings() {
  const router = useRouter();
  const [branches, setBranches] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showBranchModal, setShowBranchModal] = useState(false);
  const [showDeptModal, setShowDeptModal] = useState(false);
  const [branchForm, setBranchForm] = useState({ branch_id: '', name: '', location: '' });
  const [deptForm, setDeptForm] = useState({ department_id: '', name: '' });
  const [saving, setSaving] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [deleting, setDeleting] = useState<string | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      const [branchesRes, deptsRes, formsRes] = await Promise.all([
        api.get('/branches'),
        api.get('/departments'),
        api.get('/forms'),
      ]);
      setBranches(branchesRes.data);
      setDepartments(deptsRes.data);
      setForms(formsRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const deleteForm = async (formId: string, title: string) => {
    if (Platform.OS === 'web' && !window.confirm(`Delete form "${title}" and all its responses, reviews, assignments?`)) return;
    setDeleting(formId);
    try {
      await api.delete(`/forms/${formId}`);
      setForms(forms.filter(f => f.form_id !== formId));
    } catch (error: any) {
      console.error('Error deleting form:', error);
    } finally {
      setDeleting(null);
    }
  };

  const handleAddBranch = async () => {
    setSaving(true);
    try {
      await api.post('/branches', branchForm);
      setShowBranchModal(false);
      setBranchForm({ branch_id: '', name: '', location: '' });
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error adding branch');
    } finally {
      setSaving(false);
    }
  };

  const handleAddDept = async () => {
    setSaving(true);
    try {
      await api.post('/departments', deptForm);
      setShowDeptModal(false);
      setDeptForm({ department_id: '', name: '' });
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error adding department');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteBranch = async (branchId: string) => {
    if (Platform.OS === 'web' && !window.confirm('Delete this branch?')) return;
    try {
      await api.delete(`/branches/${branchId}`);
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deleting branch');
    }
  };

  const handleDeleteDept = async (deptId: string) => {
    if (Platform.OS === 'web' && !window.confirm('Delete this department?')) return;
    try {
      await api.delete(`/departments/${deptId}`);
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deleting department');
    }
  };

  const handleClearAllData = async () => {
    if (Platform.OS === 'web' && !window.confirm('This will delete ALL forms, responses, and assessments. Are you sure?')) return;
    try {
      await api.post('/admin/clear-forms');
      alert('All forms and responses cleared!');
    } catch (error) {
      alert('Error clearing data');
    }
  };

  const handleResetDatabase = async () => {
    if (Platform.OS === 'web' && !window.confirm('This will reset the entire database except users. Are you absolutely sure?')) return;
    try {
      await api.post('/admin/reset-database');
      alert('Database reset successfully!');
    } catch (error) {
      alert('Error resetting database');
    }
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

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Settings</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.content}>
        {/* Branches Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Branches / Stores</Text>
            <TouchableOpacity 
              style={styles.addBtn}
              onPress={() => setShowBranchModal(true)}
            >
              <Text style={{ fontSize: 20, color: Colors.white }}>➕</Text>
              <Text style={styles.addBtnText}>Add Branch</Text>
            </TouchableOpacity>
          </View>
          
          {branches.length === 0 ? (
            <Text style={styles.emptyText}>No branches configured</Text>
          ) : (
            branches.map((branch) => (
              <View key={branch.branch_id} style={styles.listItem}>
                <View style={styles.listItemInfo}>
                  <Text style={{ fontSize: 24, color: Colors.primary }}>🏪</Text>
                  <View style={styles.listItemText}>
                    <Text style={styles.listItemTitle}>{branch.name}</Text>
                    <Text style={styles.listItemSubtitle}>{branch.branch_id} • {branch.location}</Text>
                  </View>
                </View>
                <TouchableOpacity 
                  style={styles.deleteBtn}
                  onPress={() => handleDeleteBranch(branch.branch_id)}
                >
                  <Text style={{ fontSize: 18, color: Colors.error }}>🗑️</Text>
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>

        {/* Departments Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Departments</Text>
            <TouchableOpacity 
              style={styles.addBtn}
              onPress={() => setShowDeptModal(true)}
            >
              <Text style={{ fontSize: 20, color: Colors.white }}>➕</Text>
              <Text style={styles.addBtnText}>Add Dept</Text>
            </TouchableOpacity>
          </View>
          
          {departments.length === 0 ? (
            <Text style={styles.emptyText}>No departments configured</Text>
          ) : (
            departments.map((dept: any) => (
              <View key={dept.department_id} style={styles.listItem}>
                <View style={styles.listItemInfo}>
                  <Text style={{ fontSize: 24 }}>🏢</Text>
                  <View style={styles.listItemText}>
                    <Text style={styles.listItemTitle}>{dept.name}</Text>
                    <Text style={styles.listItemSubtitle}>{dept.department_id}</Text>
                  </View>
                </View>
                <TouchableOpacity 
                  style={styles.deleteBtn}
                  onPress={() => handleDeleteDept(dept.department_id)}
                >
                  <Text style={{ fontSize: 18, color: Colors.error }}>🗑️</Text>
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>

        {/* Danger Zone */}
        <View style={styles.dangerSection}>
          <Text style={styles.dangerTitle}>Danger Zone</Text>
          <Text style={styles.dangerDescription}>
            These actions are irreversible. Use with caution.
          </Text>
          
          <TouchableOpacity 
            style={styles.dangerButton}
            onPress={handleClearAllData}
          >
            <Text style={{ fontSize: 20, color: Colors.white }}>🗑️</Text>
            <Text style={styles.dangerButtonText}>Clear All Forms & Responses</Text>
          </TouchableOpacity>

          <TouchableOpacity 
            style={[styles.dangerButton, { backgroundColor: '#D32F2F' }]}
            onPress={handleResetDatabase}
          >
            <Text style={{ fontSize: 20, color: Colors.white }}>•</Text>
            <Text style={styles.dangerButtonText}>Reset Entire Database</Text>
          </TouchableOpacity>
        </View>

        {/* Delete Individual Forms */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Delete Individual Forms</Text>
          {forms.length === 0 ? (
            <Text style={{ color: Colors.textSecondary, textAlign: 'center', padding: 20 }}>No forms found</Text>
          ) : (
            forms.map((form: any) => (
              <View key={form.form_id} style={styles.formDeleteRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.formDeleteTitle}>{form.title}</Text>
                  <Text style={styles.formDeleteSub}>{form.form_type} | {form.status} | {form.questions?.length || 0} questions</Text>
                </View>
                <TouchableOpacity
                  style={styles.formDeleteBtn}
                  onPress={() => deleteForm(form.form_id, form.title)}
                  disabled={deleting === form.form_id}
                >
                  {deleting === form.form_id ? (
                    <ActivityIndicator size="small" color={Colors.white} />
                  ) : (
                    <Text style={{ color: Colors.white, fontSize: 12, fontWeight: '600' }}>🗑️ Delete</Text>
                  )}
                </TouchableOpacity>
              </View>
            ))
          )}
        </View>
      </ScrollView>

      {/* Branch Modal */}
      <Modal visible={showBranchModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Add Branch</Text>
            
            <Text style={styles.inputLabel}>Branch ID</Text>
            <TextInput
              style={styles.input}
              value={branchForm.branch_id}
              onChangeText={(v) => setBranchForm({ ...branchForm, branch_id: v })}
              placeholder="BR001"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Name</Text>
            <TextInput
              style={styles.input}
              value={branchForm.name}
              onChangeText={(v) => setBranchForm({ ...branchForm, name: v })}
              placeholder="Main Store"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Location</Text>
            <TextInput
              style={styles.input}
              value={branchForm.location}
              onChangeText={(v) => setBranchForm({ ...branchForm, location: v })}
              placeholder="Dubai Mall"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity 
                style={styles.cancelBtn}
                onPress={() => setShowBranchModal(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={styles.saveBtn}
                onPress={handleAddBranch}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={Colors.white} size="small" />
                ) : (
                  <Text style={styles.saveBtnText}>Add</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Department Modal */}
      <Modal visible={showDeptModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Add Department</Text>
            
            <Text style={styles.inputLabel}>Department ID</Text>
            <TextInput
              style={styles.input}
              value={deptForm.department_id}
              onChangeText={(v) => setDeptForm({ ...deptForm, department_id: v })}
              placeholder="DEPT001"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Name</Text>
            <TextInput
              style={styles.input}
              value={deptForm.name}
              onChangeText={(v) => setDeptForm({ ...deptForm, name: v })}
              placeholder="Sales"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <View style={styles.modalActions}>
              <TouchableOpacity 
                style={styles.cancelBtn}
                onPress={() => setShowDeptModal(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={styles.saveBtn}
                onPress={handleAddDept}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={Colors.white} size="small" />
                ) : (
                  <Text style={styles.saveBtnText}>Add</Text>
                )}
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
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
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
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    marginRight: 16,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  section: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  addBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: Colors.primary,
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
  },
  addBtnText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: '500',
  },
  emptyText: {
    color: Colors.textSecondary,
    textAlign: 'center',
    paddingVertical: 20,
  },
  listItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  listItemInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  listItemText: {
    flex: 1,
  },
  listItemTitle: {
    fontSize: 16,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  listItemSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  deleteBtn: {
    padding: 8,
  },
  dangerSection: {
    backgroundColor: '#FFEBEE',
    borderRadius: 12,
    padding: 16,
    marginBottom: 32,
  },
  dangerTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.error,
    marginBottom: 8,
  },
  dangerDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 16,
  },
  dangerButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.error,
    paddingVertical: 12,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginBottom: 12,
  },
  dangerButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  formDeleteRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  formDeleteTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  formDeleteSub: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  formDeleteBtn: {
    backgroundColor: Colors.error,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 6,
    marginLeft: 8,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
  },
  modalContent: {
    backgroundColor: Colors.white,
    borderRadius: 16,
    padding: 20,
    width: '90%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 20,
  },
  inputLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  input: {
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    paddingHorizontal: 12,
    paddingVertical: 12,
    borderRadius: 8,
    fontSize: 16,
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  modalActions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 12,
    marginTop: 8,
  },
  cancelBtn: {
    paddingVertical: 10,
    paddingHorizontal: 16,
  },
  cancelBtnText: {
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  saveBtn: {
    backgroundColor: Colors.primary,
    paddingVertical: 10,
    paddingHorizontal: 20,
    borderRadius: 8,
    minWidth: 80,
    alignItems: 'center',
  },
  saveBtnText: {
    color: Colors.white,
    fontWeight: '600',
  },
});
