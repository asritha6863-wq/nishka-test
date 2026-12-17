import React, { useState, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  TextInput,
  Modal,
  ActivityIndicator,
  Platform,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams, useFocusEffect } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { Ionicons } from '@expo/vector-icons';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface User {
  employee_id: string;
  name: string;
  email?: string;
  role: string;
  department?: string;
  branch_id?: string;
  manager_id?: string;
  director_id?: string;
}

const ROLES = ['employee', 'manager', 'director', 'hod', 'hr', 'coo', 'chairman'];

export default function AdminUsers() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const [users, setUsers] = useState<User[]>([]);
  const [filteredUsers, setFilteredUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedRole, setSelectedRole] = useState<string | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [formData, setFormData] = useState({
    employee_id: '',
    name: '',
    email: '',
    role: 'employee',
    department: '',
    branch_id: '',
    manager_id: '',
    director_id: '',
    password: 'test123',
  });
  const [branches, setBranches] = useState<any[]>([]);
  const [managers, setManagers] = useState<User[]>([]);
  const [directors, setDirectors] = useState<User[]>([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    loadData();
    if (params.action === 'create') {
      setShowModal(true);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadData();
    }, [])
  );

  useEffect(() => {
    filterUsers();
  }, [searchQuery, selectedRole, users]);

  const loadData = async () => {
    try {
      const [usersRes, branchesRes] = await Promise.all([
        api.get('/users'),
        api.get('/branches'),
      ]);
      setUsers(usersRes.data);
      setBranches(branchesRes.data);
      setManagers(usersRes.data.filter((u: User) => u.role === 'manager'));
      setDirectors(usersRes.data.filter((u: User) => u.role === 'director'));
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const filterUsers = () => {
    let filtered = users;
    if (searchQuery) {
      filtered = filtered.filter(
        (u) =>
          u.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
          u.employee_id.toLowerCase().includes(searchQuery.toLowerCase())
      );
    }
    if (selectedRole) {
      filtered = filtered.filter((u) => u.role === selectedRole);
    }
    setFilteredUsers(filtered);
  };

  const handleEdit = (user: User) => {
    setEditingUser(user);
    setFormData({
      employee_id: user.employee_id,
      name: user.name,
      email: user.email || (user as any).work_email || (user as any).personal_email || '',
      role: user.role,
      department: user.department || '',
      branch_id: user.branch_id || '',
      manager_id: user.manager_id || '',
      director_id: user.director_id || '',
      password: '',
    });
    setShowModal(true);
  };

  const handleCreate = () => {
    // Redirect to comprehensive employee creation form - NO duplicate entry
    router.push('/hr/create-employee');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      if (editingUser) {
        // Only allow editing - employee_id cannot be changed
        const updateData = { ...formData };
        delete (updateData as any).employee_id; // Remove employee_id from update
        delete (updateData as any).password; // Don't update password here
        await api.put(`/users/${editingUser.employee_id}`, updateData);
      }
      setShowModal(false);
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error saving user');
    } finally {
      setSaving(false);
    }
  };

  const handleDeactivate = async (userId: string, userName: string) => {
    if (Platform.OS === 'web') {
      if (!window.confirm(`Are you sure you want to deactivate ${userName} (${userId})?\n\nThe employee record will be kept but marked as inactive.`)) {
        return;
      }
    }
    try {
      await api.delete(`/users/${userId}`); // Backend now does soft delete
      alert('User deactivated successfully');
      loadData();
    } catch (error: any) {
      alert(error.response?.data?.detail || 'Error deactivating user');
    }
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'chairman': return '#9C27B0';
      case 'coo': return '#673AB7';
      case 'hr': return '#2196F3';
      case 'hod': return '#00BCD4';
      case 'director': return '#009688';
      case 'manager': return '#4CAF50';
      case 'employee': return '#8BC34A';
      default: return Colors.textSecondary;
    }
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

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="User Management" right={<HeaderActions><TouchableOpacity onPress={handleCreate} style={styles.addButton}>
          <Ionicons name="add" size={24} color={Colors.white} />
        </TouchableOpacity></HeaderActions>} />

      {/* Search and Filter */}
      <View style={styles.filterContainer}>
        <View style={styles.searchContainer}>
          <Ionicons name="search-outline" size={20} color={Colors.textSecondary} />
          <TextInput
            style={styles.searchInput}
            placeholder="Search by name or ID..."
            value={searchQuery}
            onChangeText={setSearchQuery}
            placeholderTextColor={Colors.textSecondary}
          />
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.roleFilter}>
          <TouchableOpacity
            style={[styles.roleChip, !selectedRole && styles.roleChipActive]}
            onPress={() => setSelectedRole(null)}
          >
            <Text style={[styles.roleChipText, !selectedRole && styles.roleChipTextActive]}>
              All ({users.length})
            </Text>
          </TouchableOpacity>
          {ROLES.map((role) => (
            <TouchableOpacity
              key={role}
              style={[
                styles.roleChip,
                selectedRole === role && styles.roleChipActive,
                { borderColor: getRoleColor(role) },
              ]}
              onPress={() => setSelectedRole(selectedRole === role ? null : role)}
            >
              <Text
                style={[
                  styles.roleChipText,
                  selectedRole === role && styles.roleChipTextActive,
                  { color: selectedRole === role ? Colors.white : getRoleColor(role) },
                ]}
              >
                {role.charAt(0).toUpperCase() + role.slice(1)} (
                {users.filter((u) => u.role === role).length})
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>

      {/* User List */}
      <ScrollView
        style={styles.userList}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); loadData(); }} />
        }
      >
        {filteredUsers.map((user) => (
          <View key={user.employee_id} style={styles.userCard}>
            <View style={styles.userInfo}>
              <View style={[styles.avatar, { backgroundColor: getRoleColor(user.role) + '20' }]}>
                <Text style={[styles.avatarText, { color: getRoleColor(user.role) }]}>
                  {user.name.charAt(0).toUpperCase()}
                </Text>
              </View>
              <View style={styles.userDetails}>
                <Text style={styles.userName}>{user.name}</Text>
                <Text style={styles.userId}>{user.employee_id}</Text>
                <View style={[styles.roleBadge, { backgroundColor: getRoleColor(user.role) }]}>
                  <Text style={styles.roleBadgeText}>{user.role.toUpperCase()}</Text>
                </View>
              </View>
            </View>
            <View style={styles.userActions}>
              <TouchableOpacity style={styles.editButton} onPress={() => handleEdit(user)}>
                <Ionicons name="pencil-outline" size={18} color={Colors.textPrimary} />
              </TouchableOpacity>
              <TouchableOpacity style={styles.deactivateButton} onPress={() => handleDeactivate(user.employee_id, user.name)}>
                <Text style={{ fontSize: 18, color: '#f59e0b' }}>⏸️</Text>
              </TouchableOpacity>
            </View>
          </View>
        ))}
      </ScrollView>

      {/* Edit Modal - Only for editing existing users */}
      <Modal visible={showModal} animationType="slide" transparent>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Edit User</Text>
              <TouchableOpacity onPress={() => setShowModal(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>

            <ScrollView style={styles.modalForm}>
              {/* Employee ID - Read Only */}
              <Text style={styles.inputLabel}>Employee ID (Cannot be changed)</Text>
              <View style={[styles.input, styles.inputDisabled]}>
                <Text style={{ color: Colors.textSecondary }}>{formData.employee_id}</Text>
              </View>

              <Text style={styles.inputLabel}>Name *</Text>
              <TextInput
                style={styles.input}
                value={formData.name}
                onChangeText={(v) => setFormData({ ...formData, name: v })}
                placeholder="John Doe"
                placeholderTextColor={Colors.textSecondary}
              />

              <Text style={styles.inputLabel}>Email</Text>
              <TextInput
                style={styles.input}
                value={formData.email}
                onChangeText={(v) => setFormData({ ...formData, email: v })}
                placeholder="john@example.com"
                keyboardType="email-address"
                placeholderTextColor={Colors.textSecondary}
              />

              <Text style={styles.inputLabel}>Role *</Text>
              <View style={styles.roleSelector}>
                {ROLES.map((role) => (
                  <TouchableOpacity
                    key={role}
                    style={[
                      styles.roleSelectorItem,
                      formData.role === role && { backgroundColor: getRoleColor(role) },
                    ]}
                    onPress={() => setFormData({ ...formData, role })}
                  >
                    <Text
                      style={[
                        styles.roleSelectorText,
                        formData.role === role && { color: Colors.white },
                      ]}
                    >
                      {role.charAt(0).toUpperCase() + role.slice(1)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.inputLabel}>Branch</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                <View style={styles.branchSelector}>
                  {branches.map((branch) => (
                    <TouchableOpacity
                      key={branch.branch_id}
                      style={[
                        styles.branchItem,
                        formData.branch_id === branch.branch_id && styles.branchItemActive,
                      ]}
                      onPress={() => setFormData({ ...formData, branch_id: branch.branch_id })}
                    >
                      <Text
                        style={[
                          styles.branchItemText,
                          formData.branch_id === branch.branch_id && styles.branchItemTextActive,
                        ]}
                      >
                        {branch.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </ScrollView>

              <Text style={styles.inputLabel}>Manager</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                <View style={styles.branchSelector}>
                  <TouchableOpacity
                    style={[styles.branchItem, !formData.manager_id && styles.branchItemActive]}
                    onPress={() => setFormData({ ...formData, manager_id: '' })}
                  >
                    <Text style={[styles.branchItemText, !formData.manager_id && styles.branchItemTextActive]}>
                      None
                    </Text>
                  </TouchableOpacity>
                  {managers.map((mgr) => (
                    <TouchableOpacity
                      key={mgr.employee_id}
                      style={[
                        styles.branchItem,
                        formData.manager_id === mgr.employee_id && styles.branchItemActive,
                      ]}
                      onPress={() => setFormData({ ...formData, manager_id: mgr.employee_id })}
                    >
                      <Text
                        style={[
                          styles.branchItemText,
                          formData.manager_id === mgr.employee_id && styles.branchItemTextActive,
                        ]}
                      >
                        {mgr.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </ScrollView>

              <Text style={styles.inputLabel}>Director</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                <View style={styles.branchSelector}>
                  <TouchableOpacity
                    style={[styles.branchItem, !formData.director_id && styles.branchItemActive]}
                    onPress={() => setFormData({ ...formData, director_id: '' })}
                  >
                    <Text style={[styles.branchItemText, !formData.director_id && styles.branchItemTextActive]}>
                      None
                    </Text>
                  </TouchableOpacity>
                  {directors.map((dir) => (
                    <TouchableOpacity
                      key={dir.employee_id}
                      style={[
                        styles.branchItem,
                        formData.director_id === dir.employee_id && styles.branchItemActive,
                      ]}
                      onPress={() => setFormData({ ...formData, director_id: dir.employee_id })}
                    >
                      <Text
                        style={[
                          styles.branchItemText,
                          formData.director_id === dir.employee_id && styles.branchItemTextActive,
                        ]}
                      >
                        {dir.name}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </ScrollView>

              {!editingUser && (
                <>
                  <Text style={styles.inputLabel}>Password *</Text>
                  <TextInput
                    style={styles.input}
                    value={formData.password}
                    onChangeText={(v) => setFormData({ ...formData, password: v })}
                    placeholder="Password"
                    secureTextEntry
                    placeholderTextColor={Colors.textSecondary}
                  />
                </>
              )}
            </ScrollView>

            <View style={styles.modalActions}>
              <TouchableOpacity
                style={styles.cancelButton}
                onPress={() => setShowModal(false)}
              >
                <Text style={styles.cancelButtonText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.saveButton}
                onPress={handleSave}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={Colors.white} size="small" />
                ) : (
                  <Text style={styles.saveButtonText}>
                    {editingUser ? 'Update' : 'Create'}
                  </Text>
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
  addButton: {
    backgroundColor: Colors.primary,
    padding: 8,
    borderRadius: 8,
  },
  filterContainer: {
    padding: 16,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: 8,
    marginBottom: 12,
  },
  searchInput: {
    flex: 1,
    marginLeft: 8,
    fontSize: 16,
    color: Colors.textPrimary,
  },
  roleFilter: {
    flexDirection: 'row',
  },
  roleChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  roleChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  roleChipText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  roleChipTextActive: {
    color: Colors.white,
  },
  userList: {
    flex: 1,
    padding: 16,
  },
  userCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.white,
    padding: 16,
    borderRadius: 12,
    marginBottom: 12,
    ...Platform.select({
      web: {
        boxShadow: '0 2px 4px rgba(0,0,0,0.08)',
      },
      default: {
        elevation: 2,
      },
    }),
  },
  userInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  avatar: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 20,
    fontWeight: '700',
  },
  userDetails: {
    marginLeft: 12,
    flex: 1,
  },
  userName: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  userId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  roleBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 4,
    alignSelf: 'flex-start',
    marginTop: 4,
  },
  roleBadgeText: {
    fontSize: 10,
    fontWeight: '600',
    color: Colors.white,
  },
  userActions: {
    flexDirection: 'row',
    gap: 8,
  },
  editButton: {
    padding: 8,
    backgroundColor: '#E3F2FD',
    borderRadius: 8,
  },
  deleteButton: {
    padding: 8,
    backgroundColor: '#FFEBEE',
    borderRadius: 8,
  },
  deactivateButton: {
    padding: 8,
    backgroundColor: '#FEF3C7',
    borderRadius: 8,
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
    width: '90%',
    maxWidth: 500,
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
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  modalForm: {
    padding: 16,
  },
  inputLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
    marginTop: 16,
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
    borderWidth: 1,
    borderColor: Colors.border,
  },
  inputDisabled: {
    backgroundColor: '#F5F5F5',
    color: Colors.textSecondary,
  },
  roleSelector: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  roleSelectorItem: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  roleSelectorText: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  branchSelector: {
    flexDirection: 'row',
    gap: 8,
  },
  branchItem: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  branchItemActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  branchItemText: {
    fontSize: 14,
    color: Colors.textPrimary,
  },
  branchItemTextActive: {
    color: Colors.white,
  },
  modalActions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    padding: 16,
    gap: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  cancelButton: {
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: '#FFFFFF',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  cancelButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  saveButton: {
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: Colors.primary,
    minWidth: 100,
    alignItems: 'center',
  },
  saveButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.white,
  },
});
