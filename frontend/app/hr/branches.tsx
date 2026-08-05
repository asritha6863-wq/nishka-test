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
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';
import { api, branchAPI, userAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import { confirmDialog, showAlert } from '../../utils/dialog';

// Custom Select component for web compatibility
const WebSelect: React.FC<{
  value: string;
  onValueChange: (value: string) => void;
  options: { label: string; value: string }[];
  placeholder?: string;
}> = ({ value, onValueChange, options, placeholder = 'Select...' }) => {
  if (Platform.OS === 'web') {
    return (
      <select
        value={value}
        onChange={(e) => onValueChange(e.target.value)}
        style={{
          width: '100%',
          height: 50,
          backgroundColor: Colors.background,
          color: Colors.textPrimary,
          border: `1px solid ${Colors.border}`,
          borderRadius: 8,
          paddingLeft: 12,
          paddingRight: 12,
          fontSize: 14,
          outline: 'none',
          cursor: 'pointer',
        }}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    );
  }
  
  // For native platforms, use a simple touchable dropdown (basic fallback)
  const [showOptions, setShowOptions] = useState(false);
  const selectedLabel = options.find(o => o.value === value)?.label || placeholder;
  
  return (
    <View>
      <TouchableOpacity 
        style={{
          height: 50,
          backgroundColor: Colors.background,
          borderWidth: 1,
          borderColor: Colors.border,
          borderRadius: 8,
          paddingHorizontal: 12,
          justifyContent: 'center',
        }}
        onPress={() => setShowOptions(!showOptions)}
      >
        <Text style={{ color: Colors.textPrimary, fontSize: 14 }}>{selectedLabel}</Text>
      </TouchableOpacity>
      {showOptions && (
        <View style={{
          backgroundColor: Colors.cardBackground,
          borderWidth: 1,
          borderColor: Colors.border,
          borderRadius: 8,
          marginTop: 4,
          maxHeight: 200,
        }}>
          <ScrollView nestedScrollEnabled>
            {options.map((opt) => (
              <TouchableOpacity
                key={opt.value}
                style={{
                  padding: 12,
                  borderBottomWidth: 1,
                  borderBottomColor: Colors.border,
                }}
                onPress={() => {
                  onValueChange(opt.value);
                  setShowOptions(false);
                }}
              >
                <Text style={{ 
                  color: opt.value === value ? Colors.primary : Colors.textPrimary,
                  fontWeight: opt.value === value ? '600' : '400',
                }}>
                  {opt.label}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}
    </View>
  );
};

interface Branch {
  id: string;
  branch_id: string;
  name: string;
  location: string;
  manager_id?: string;
  director_id?: string;
}

interface User {
  employee_id: string;
  name: string;
  role: string;
  branch_id?: string;
  is_active?: boolean;
}

export default function BranchesScreen() {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const hasPermission = useAuthStore((s) => s.hasPermission);
  const canAdd = hasPermission('branches', 'add');
  const canEdit = hasPermission('branches', 'update');
  const canDelete = hasPermission('branches', 'delete');
  const canAssignApprovers = hasPermission('branch_assign', 'update');
  
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [allUsers, setAllUsers] = useState<User[]>([]);
  const [managers, setManagers] = useState<User[]>([]);
  const [directors, setDirectors] = useState<User[]>([]);
  const [unassigned, setUnassigned] = useState<Record<string, number>>({});
  const [assigningBranch, setAssigningBranch] = useState<string | null>(null);
  
  const [editModalVisible, setEditModalVisible] = useState(false);
  const [editingBranch, setEditingBranch] = useState<Branch | null>(null);
  const [editForm, setEditForm] = useState({
    name: '',
    location: '',
    manager_id: '',
    director_id: '',
  });
  
  const [newBranchForm, setNewBranchForm] = useState({
    branch_id: '',
    name: '',
    location: '',
  });
  const [showAddForm, setShowAddForm] = useState(false);

  const canAccess = ['hr', 'coo', 'superadmin'].includes(user?.role || '');

  const loadData = async () => {
    try {
      setLoading(true);
      const [branchesRes, usersRes] = await Promise.all([
        branchAPI.getAllBranches(),
        userAPI.getAllUsers(),
      ]);
      
      setBranches(branchesRes.data || []);
      setAllUsers(usersRes.data || []);
      
      // Allow any active user to be assigned as branch manager or director
      const activeUsers = (usersRes.data || []).filter((u: User) => u.is_active !== false);
      setManagers(activeUsers);
      setDirectors(activeUsers);
      try {
        const uc = await api.get('/branches/unassigned-counts');
        setUnassigned(uc.data || {});
      } catch (e) { /* badge is best-effort */ }
    } catch (error) {
      console.error('Error loading branches:', error);
      Alert.alert('Error', 'Failed to load branches');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (canAccess) {
      loadData();
    }
  }, [canAccess]);

  const openEditModal = (branch: Branch) => {
    setEditingBranch(branch);
    setEditForm({
      name: branch.name,
      location: branch.location,
      manager_id: branch.manager_id || '',
      director_id: branch.director_id || '',
    });
    setEditModalVisible(true);
  };

  const handleSaveEdit = async () => {
    if (!editingBranch) return;
    
    try {
      setSaving(true);
      await branchAPI.updateBranch(editingBranch.branch_id, {
        name: editForm.name,
        location: editForm.location,
        manager_id: editForm.manager_id || null,
        director_id: editForm.director_id || null,
      });
      
      Alert.alert('Success', 'Branch updated successfully');
      setEditModalVisible(false);
      loadData();
    } catch (error) {
      console.error('Error updating branch:', error);
      Alert.alert('Error', 'Failed to update branch');
    } finally {
      setSaving(false);
    }
  };

  const handleAddBranch = async () => {
    if (!newBranchForm.branch_id || !newBranchForm.name || !newBranchForm.location) {
      Alert.alert('Error', 'Please fill all required fields');
      return;
    }
    
    try {
      setSaving(true);
      await branchAPI.createBranch({
        branch_id: newBranchForm.branch_id,
        name: newBranchForm.name,
        location: newBranchForm.location,
      });
      
      Alert.alert('Success', 'Branch created successfully');
      setNewBranchForm({ branch_id: '', name: '', location: '' });
      setShowAddForm(false);
      loadData();
    } catch (error: any) {
      console.error('Error creating branch:', error);
      Alert.alert('Error', error?.response?.data?.detail || 'Failed to create branch');
    } finally {
      setSaving(false);
    }
  };

  const getUserName = (employeeId?: string) => {
    if (!employeeId) return 'Not Assigned';
    const user = allUsers.find(u => u.employee_id === employeeId);
    return user ? user.name : employeeId;
  };

  // pt.106 — One-Tap Assign: tap the amber "N unassigned" badge to instantly
  // assign every unassigned staff member in that branch to its store director.
  const oneTapAssign = async (branch: Branch, count: number) => {
    if (assigningBranch) return;
    if (!branch.director_id) {
      showAlert('No store director', `Set a Store Director for ${branch.name} first, then you can auto-assign its staff.`);
      return;
    }
    const dirName = getUserName(branch.director_id);
    const ok = await confirmDialog(
      `Assign ${count} to ${dirName}?`,
      `Assign the ${count} unassigned ${branch.name} ${count === 1 ? 'person' : 'people'} to ${dirName}? They'll then appear on that director's target grid.`,
      'Assign',
    );
    if (!ok) return;
    setAssigningBranch(branch.branch_id);
    try {
      const res = await api.post(`/branches/${encodeURIComponent(branch.branch_id)}/assign-unassigned`, null, {
        params: { employee_id: user?.employee_id },
      });
      const n = res.data?.assigned ?? 0;
      const who = res.data?.director_name || dirName;
      showAlert('Branch cleared', `${n} ${branch.name} ${n === 1 ? 'person is' : 'people are'} now assigned to ${who}.`);
      await loadData();
    } catch (e: any) {
      showAlert('Could not assign', e?.response?.data?.detail || 'Please try again, or set it in Employee Management.');
    } finally {
      setAssigningBranch(null);
    }
  };

  if (!canAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <BackButton />
          <Text style={styles.headerTitle}>Branch Management</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.textSecondary} />
          <Text style={styles.accessDeniedText}>Access Denied</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Branch Management</Text>
        {canAdd && (
          <TouchableOpacity onPress={() => setShowAddForm(!showAddForm)} style={styles.addBtn}>
            <Ionicons name={showAddForm ? "close" : "add"} size={24} color={Colors.white} />
          </TouchableOpacity>
        )}
      </View>

      {/* Info Card */}
      <View style={styles.infoCard}>
        <Ionicons name="business-outline" size={24} color={Colors.primary} />
        <View style={styles.infoContent}>
          <Text style={styles.infoTitle}>Assign Branch Approvers</Text>
          <Text style={styles.infoText}>
            Set a Manager and Director for each branch. These will be used for auto-filling approval chains.
          </Text>
        </View>
      </View>

      {/* Add Branch Form */}
      {showAddForm && (
        <View style={styles.addForm}>
          <Text style={styles.addFormTitle}>Add New Branch</Text>
          <TextInput
            style={styles.input}
            placeholder="Branch ID (e.g., BR001)"
            value={newBranchForm.branch_id}
            onChangeText={(text) => setNewBranchForm({ ...newBranchForm, branch_id: text.toUpperCase() })}
            placeholderTextColor={Colors.textSecondary}
          />
          <TextInput
            style={styles.input}
            placeholder="Branch Name"
            value={newBranchForm.name}
            onChangeText={(text) => setNewBranchForm({ ...newBranchForm, name: text.toUpperCase() })}
            placeholderTextColor={Colors.textSecondary}
          />
          <TextInput
            style={styles.input}
            placeholder="Location"
            value={newBranchForm.location}
            onChangeText={(text) => setNewBranchForm({ ...newBranchForm, location: text.toUpperCase() })}
            placeholderTextColor={Colors.textSecondary}
          />
          <TouchableOpacity 
            style={[styles.createBtn, saving && styles.btnDisabled]} 
            onPress={handleAddBranch}
            disabled={saving}
          >
            {saving ? (
              <ActivityIndicator size="small" color={Colors.white} />
            ) : (
              <Text style={styles.createBtnText}>Create Branch</Text>
            )}
          </TouchableOpacity>
        </View>
      )}

      {/* Branch List */}
      {loading ? (
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      ) : (
        <ScrollView style={styles.branchList} showsVerticalScrollIndicator={false}>
          {branches.map((branch) => (
            <TouchableOpacity 
              key={branch.branch_id} 
              style={styles.branchCard}
              onPress={() => canEdit && openEditModal(branch)}
            >
              <View style={styles.branchHeader}>
                <View style={styles.branchIcon}>
                  <Ionicons name="business" size={24} color={Colors.primary} />
                </View>
                <View style={styles.branchInfo}>
                  <Text style={styles.branchName}>{branch.name}</Text>
                  <Text style={styles.branchId}>{branch.branch_id} • {branch.location}</Text>
                  {(() => {
                    const un = unassigned[(branch.branch_id || '').toUpperCase().replace(/[^A-Z0-9]/g, '')] || 0;
                    const busy = assigningBranch === branch.branch_id;
                    return un > 0 ? (
                      <TouchableOpacity
                        style={styles.unassignedBadge}
                        onPress={() => oneTapAssign(branch, un)}
                        disabled={busy}
                        testID={`br-unassigned-${branch.branch_id}`}
                        accessibilityLabel={`Assign ${un} unassigned ${branch.name} staff`}
                      >
                        {busy ? (
                          <ActivityIndicator size="small" color="#92400E" />
                        ) : (
                          <Ionicons name="person-add-outline" size={11} color="#92400E" />
                        )}
                        <Text style={styles.unassignedBadgeTxt}>{busy ? 'Assigning…' : `${un} unassigned · tap to fix`}</Text>
                      </TouchableOpacity>
                    ) : null;
                  })()}
                </View>
                {canEdit && (
                  <TouchableOpacity style={styles.editBtn} onPress={() => openEditModal(branch)}>
                    <Ionicons name="pencil" size={18} color={Colors.warning} />
                  </TouchableOpacity>
                )}
              </View>
              
              <View style={styles.branchApprovers}>
                <View style={styles.approverRow}>
                  <Ionicons name="person-outline" size={16} color={Colors.info} />
                  <Text style={styles.approverLabel}>Manager:</Text>
                  <Text style={[styles.approverName, !branch.manager_id && styles.notAssigned]}>
                    {getUserName(branch.manager_id)}
                  </Text>
                </View>
                <View style={styles.approverRow}>
                  <Ionicons name="shield-outline" size={16} color={Colors.success} />
                  <Text style={styles.approverLabel}>Director:</Text>
                  <Text style={[styles.approverName, !branch.director_id && styles.notAssigned]}>
                    {getUserName(branch.director_id)}
                  </Text>
                </View>
              </View>
            </TouchableOpacity>
          ))}
          <View style={{ height: 40 }} />
        </ScrollView>
      )}

      {/* Edit Modal */}
      <Modal visible={editModalVisible} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Edit Branch</Text>
              <TouchableOpacity onPress={() => setEditModalVisible(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <Text style={styles.inputLabel}>Branch Name</Text>
            <TextInput
              style={styles.input}
              value={editForm.name}
              onChangeText={(text) => setEditForm({ ...editForm, name: text.toUpperCase() })}
              placeholder="Branch Name"
              placeholderTextColor={Colors.textSecondary}
            />
            
            <Text style={styles.inputLabel}>Location</Text>
            <TextInput
              style={styles.input}
              value={editForm.location}
              onChangeText={(text) => setEditForm({ ...editForm, location: text.toUpperCase() })}
              placeholder="Location"
              placeholderTextColor={Colors.textSecondary}
            />
            
            {canAssignApprovers && (
            <>
            <Text style={styles.inputLabel}>Branch Manager</Text>
            <View style={styles.pickerWrapper}>
              <WebSelect
                value={editForm.manager_id}
                onValueChange={(value) => setEditForm({ ...editForm, manager_id: value })}
                options={[
                  { label: 'Not Assigned', value: '' },
                  ...managers.map((m) => ({
                    label: `${m.name} (${m.employee_id})`,
                    value: m.employee_id,
                  })),
                ]}
                placeholder="Select Manager"
              />
            </View>
            
            <Text style={styles.inputLabel}>Branch Director</Text>
            <View style={styles.pickerWrapper}>
              <WebSelect
                value={editForm.director_id}
                onValueChange={(value) => setEditForm({ ...editForm, director_id: value })}
                options={[
                  { label: 'Not Assigned', value: '' },
                  ...directors.map((d) => ({
                    label: `${d.name} (${d.employee_id})`,
                    value: d.employee_id,
                  })),
                ]}
                placeholder="Select Director"
              />
            </View>
            </>
            )}
            
            <TouchableOpacity 
              style={[styles.saveBtn, saving && styles.btnDisabled]} 
              onPress={handleSaveEdit}
              disabled={saving}
            >
              {saving ? (
                <ActivityIndicator size="small" color={Colors.white} />
              ) : (
                <Text style={styles.saveBtnText}>Save Changes</Text>
              )}
            </TouchableOpacity>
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
  backBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  addBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  accessDeniedText: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  infoCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 16,
    marginTop: 16,
    padding: 16,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.border,
    gap: 12,
  },
  infoContent: {
    flex: 1,
  },
  infoTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  infoText: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  addForm: {
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 16,
    marginTop: 12,
    padding: 16,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.primary,
  },
  addFormTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
    marginBottom: 12,
  },
  input: {
    backgroundColor: Colors.background,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    fontSize: 14,
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  createBtn: {
    backgroundColor: Colors.primary,
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: 'center',
  },
  createBtnText: {
    color: Colors.white,
    fontSize: 14,
    fontWeight: '600',
  },
  btnDisabled: {
    opacity: 0.6,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  branchList: {
    flex: 1,
    padding: 16,
  },
  branchCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  branchHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  branchIcon: {
    width: 48,
    height: 48,
    borderRadius: 12,
    backgroundColor: Colors.primary + '15',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  branchInfo: {
    flex: 1,
  },
  branchName: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  branchId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  unassignedBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    alignSelf: 'flex-start',
    marginTop: 6,
    backgroundColor: '#FEF3C7',
    borderWidth: 1,
    borderColor: '#FBBF24',
    borderRadius: 999,
    paddingVertical: 2,
    paddingHorizontal: 8,
  },
  unassignedBadgeTxt: {
    fontSize: 10,
    fontWeight: '800',
    color: '#92400E',
  },
  editBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.warning + '20',
    alignItems: 'center',
    justifyContent: 'center',
  },
  branchApprovers: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    padding: 12,
    gap: 8,
  },
  approverRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  approverLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    width: 60,
  },
  approverName: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  notAssigned: {
    color: Colors.textSecondary,
    fontStyle: 'italic',
    fontWeight: '400',
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    width: '100%',
    maxWidth: 400,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 20,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  inputLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 6,
  },
  pickerWrapper: {
    marginBottom: 12,
  },
  saveBtn: {
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 8,
  },
  saveBtnText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: '600',
  },
});
