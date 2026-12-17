import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
  ActivityIndicator,
  RefreshControl,
  TextInput,
  Modal,
  Image,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useNavigation, useLocalSearchParams } from 'expo-router';
import { userAPI, branchAPI, departmentsAPI, api } from '../../services/api';
import Colors from '../../constants/Colors';
import * as ImagePicker from 'expo-image-picker';
import { Picker } from '@react-native-picker/picker';
import { SearchableDropdown } from '../../components/SearchableDropdown';
import { personTag } from '../../constants/roles';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { canViewFullProfiles } from '../../utils/privacy';
import { QuickProfileCard } from '../../components/QuickProfileCard';
import { MessageComposer } from '../../components/MessageComposer';

import { BackButton } from '../../components/BackButton';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
interface User {
  id: string;
  employee_id: string;
  name: string;
  email: string;
  role: string;
  department?: string;
  branch_id?: string;
  manager_id?: string;
  director_id?: string;
  hod_id?: string;
  profile_picture?: string;
  reviewer_1?: string;
  reviewer_2?: string;
  reviewer_3?: string;
}

export default function ManageUsers() {
  const router = useRouter();
  const params = useLocalSearchParams<{ edit?: string }>();
  const navigation = useNavigation();
  const currentUser = useAuthStore((state) => state.user);
  const hasPermission = useAuthStore((state) => state.hasPermission);
  const setPermissions = useAuthStore((state) => state.setPermissions);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // RBAC permission helpers
  // pt.288 — full records (edit / reset / deactivate) only for the profile allow-list (007, JIJI 110, SuperAdmin).
  const fullAccess = canViewFullProfiles(currentUser);
  const canView = currentUser?.role === 'superadmin' || hasPermission('user_management', 'view') || hasPermission('employees', 'view');
  const canEdit = fullAccess && (currentUser?.role === 'superadmin' || hasPermission('user_management', 'update') || hasPermission('employees', 'update'));
  const canResetPassword = fullAccess && (currentUser?.role === 'superadmin' || hasPermission('user_management', 'update'));
  const canDeactivate = fullAccess && (currentUser?.role === 'superadmin' || hasPermission('user_management', 'delete'));
  const canAdd = fullAccess && (currentUser?.role === 'superadmin' || hasPermission('user_management', 'add') || hasPermission('employees', 'add'));
  const [quickUser, setQuickUser] = useState<User | null>(null);
  const [msgUser, setMsgUser] = useState<User | null>(null);
  const onUserPress = (u: User) => { if (fullAccess) openEditModal(u); else setQuickUser(u); };

  // Safe back navigation
  const handleBack = () => {
    if (navigation.canGoBack()) {
      router.back();
    } else {
      router.replace('/(tabs)/hr');
    }
  };
  const [users, setUsers] = useState<User[]>([]);
  const [filteredUsers, setFilteredUsers] = useState<User[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedRole, setSelectedRole] = useState<string | null>(null);
  
  // Edit Modal State
  const [editModalVisible, setEditModalVisible] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [editForm, setEditForm] = useState({
    name: '',
    email: '',
    role: '',
    department: '',
    branch_id: '',
    profile_picture: null as string | null,
    reviewer_1: '',
    reviewer_2: '',
    reviewer_3: '',
  });
  const [saving, setSaving] = useState(false);
  
  // Module permissions state
  const [moduleOverrides, setModuleOverrides] = useState<Record<string, boolean>>({});
  const [roleModules, setRoleModules] = useState<Record<string, boolean>>({});
  
  // Quick Branch Assignment Modal State
  const [branchModalVisible, setBranchModalVisible] = useState(false);
  const [branchAssignUser, setBranchAssignUser] = useState<User | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  
  // Password Reset Modal State
  const [passwordResetModalVisible, setPasswordResetModalVisible] = useState(false);
  const [resetUser, setResetUser] = useState<User | null>(null);
  const [resettingPassword, setResettingPassword] = useState(false);
  const [tempPassword, setTempPassword] = useState<string | null>(null);
  const [tempPasswordHasDob, setTempPasswordHasDob] = useState(true);
  
  // Reference data
  const [departments, setDepartments] = useState<string[]>([]);
  const [branches, setBranches] = useState<any[]>([]);
  const [allUsers, setAllUsers] = useState<User[]>([]);
  const [mastersData, setMastersData] = useState<Record<string, string[]>>({});

  useEffect(() => {
    // Fetch RBAC permissions on mount
    if (currentUser?.employee_id) {
      api.get(`/user-rbac/${currentUser.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {});
    }
    loadData();
  }, []);

  // Auto-open edit modal when navigated with ?edit=employee_id
  useEffect(() => {
    if (params.edit && allUsers.length > 0) {
      const userToEdit = allUsers.find(u => u.employee_id === params.edit);
      if (userToEdit) openEditModal(userToEdit);
    }
  }, [params.edit, allUsers]);

  useEffect(() => {
    filterUsers();
  }, [users, searchQuery, selectedRole]);

  const loadData = async () => {
    try {
      const [usersRes, deptRes, branchRes, mastersRes] = await Promise.all([
        userAPI.getAllUsers(),
        departmentsAPI.list(false),
        branchAPI.getAllBranches(),
        api.get('/masters'),
      ]);
      
      setUsers(usersRes.data);
      setAllUsers(usersRes.data); // Store all users for reviewer dropdowns
      setDepartments((deptRes.data || []).map((d: any) => d.name));
      setBranches(branchRes.data);
      // Parse masters data
      const masters = mastersRes.data || {};
      const parsed: Record<string, string[]> = {};
      for (const [key, items] of Object.entries(masters)) {
        if (Array.isArray(items)) {
          parsed[key] = (items as any[]).map((x: any) => x.value || '').filter(Boolean).sort();
        }
      }
      setMastersData(parsed);
    } catch (error) {
      console.error('Error loading users:', error);
      Alert.alert('Error', 'Failed to load users');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const filterUsers = () => {
    let filtered = [...users];

    // Branch-scoped directors (store/cluster/zonal) only see employees in their
    // own branch(es). Admins/superadmin/HR/COO/etc. see everyone (unchanged).
    const cu: any = currentUser || {};
    const scopedRoles = ['director', 'cluster_director', 'zonal_director'];
    if (scopedRoles.includes(cu.role) && !cu.is_admin) {
      const rawBranches = (Array.isArray(cu.assigned_branches) && cu.assigned_branches.length)
        ? cu.assigned_branches
        : (cu.branch_id ? [cu.branch_id] : []);
      const myBranches = rawBranches.map((b: string) => (b || '').trim().toUpperCase()).filter(Boolean);
      if (myBranches.length) {
        filtered = filtered.filter(u => myBranches.includes((u.branch_id || '').trim().toUpperCase()));
      }
    }

    // Search filter
    if (searchQuery.trim()) {
      const query = searchQuery.toLowerCase();
      filtered = filtered.filter(u =>
        (u.name || '').toLowerCase().includes(query) ||
        (u.employee_id || '').toLowerCase().includes(query) ||
        (u.email || '').toLowerCase().includes(query)
      );
    }
    
    // Role filter
    if (selectedRole) {
      filtered = filtered.filter(u => u.role === selectedRole);
    }
    
    setFilteredUsers(filtered);
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const openEditModal = async (user: User) => {
    setEditingUser(user);
    setEditForm({
      name: user.name,
      email: user.email,
      role: user.role || 'employee',
      department: user.department || '',
      branch_id: user.branch_id || '',
      profile_picture: user.profile_picture || null,
      reviewer_1: user.reviewer_1 || '',
      reviewer_2: user.reviewer_2 || '',
      reviewer_3: user.reviewer_3 || '',
      designation: user.designation || '',
      mobile_number: user.mobile_number || '',
      date_of_birth: user.date_of_birth || '',
      gender: user.gender || '',
      nationality: user.nationality || '',
      emergency_contact_name: user.emergency_contact_name || '',
      emergency_contact_number: user.emergency_contact_number || '',
      passport_number: user.passport_number || '',
      passport_expiry: user.passport_expiry || '',
      visa_number: user.visa_number || '',
      visa_expiry: user.visa_expiry || '',
      emirates_id: user.emirates_id || '',
      emirates_id_expiry: user.emirates_id_expiry || '',
      date_of_joining: user.date_of_joining || '',
    });
    // Load module permissions
    try {
      const [myModRes, overrideRes] = await Promise.all([
        api.get(`/my-modules/${user.employee_id}`),
        api.get(`/employee-permissions/${user.employee_id}`)
      ]);
      setRoleModules(myModRes.data?.modules || {});
      setModuleOverrides(overrideRes.data?.modules || {});
    } catch (e) { console.error('Failed to load permissions:', e); }
    setEditModalVisible(true);
  };

  // Get branch manager and director for auto-assignment
  const getBranchApprovers = (branchId: string) => {
    // First check if the branch has explicit manager/director assigned
    const branch = branches.find(b => b.branch_id === branchId);
    
    let branchManager = null;
    let branchDirector = null;
    
    // Use branch's assigned manager/director if available
    if (branch?.manager_id) {
      branchManager = allUsers.find(u => u.employee_id === branch.manager_id);
    }
    if (branch?.director_id) {
      branchDirector = allUsers.find(u => u.employee_id === branch.director_id);
    }
    
    // Fall back to finding users by branch_id and role
    if (!branchManager) {
      branchManager = allUsers.find(u => u.branch_id === branchId && u.role === 'manager');
    }
    if (!branchDirector) {
      branchDirector = allUsers.find(u => u.branch_id === branchId && u.role === 'director');
    }
    
    return { manager: branchManager, director: branchDirector };
  };

  // Auto-fill approval chain based on user's branch
  const autoFillApprovalChain = () => {
    if (!editingUser?.branch_id) {
      Alert.alert('No Branch', 'This user is not assigned to any branch. Please assign a branch first.');
      return;
    }
    
    const { manager, director } = getBranchApprovers(editingUser.branch_id);
    
    if (!manager && !director) {
      Alert.alert('No Approvers Found', `No manager or director found for branch ${editingUser.branch_id}`);
      return;
    }
    
    // Don't assign the user as their own reviewer
    const newReviewer1 = manager && manager.employee_id !== editingUser.employee_id 
      ? manager.employee_id : '';
    const newReviewer2 = director && director.employee_id !== editingUser.employee_id 
      ? director.employee_id : '';
    
    setEditForm({
      ...editForm,
      reviewer_1: newReviewer1,
      reviewer_2: newReviewer2,
    });
    
    // Show confirmation
    let message = 'Approval chain set:\n';
    if (newReviewer1) message += `• Reviewer 1: ${manager?.name} (Manager)\n`;
    if (newReviewer2) message += `• Reviewer 2: ${director?.name} (Director)`;
    if (!newReviewer1 && !newReviewer2) {
      message = 'Could not auto-fill: User is the manager/director of this branch.';
    }
    
    if (Platform.OS === 'web') {
      alert(message);
    } else {
      Alert.alert('Auto-Fill Complete', message);
    }
  };

  // Quick Branch Assignment functions
  const openBranchModal = (user: User) => {
    setBranchAssignUser(user);
    setSelectedBranchId(user.branch_id || '');
    setBranchModalVisible(true);
  };

  const handleQuickBranchAssign = async () => {
    if (!branchAssignUser) return;
    
    try {
      setSaving(true);
      
      // Get branch approvers for auto-fill
      const { manager, director } = getBranchApprovers(selectedBranchId);
      
      // Prepare update data
      const updateData: any = {
        branch_id: selectedBranchId || null,
      };
      
      // Auto-fill approval chain if branch has designated approvers
      if (selectedBranchId && (manager || director)) {
        if (manager && manager.employee_id !== branchAssignUser.employee_id) {
          updateData.reviewer_1 = manager.employee_id;
        }
        if (director && director.employee_id !== branchAssignUser.employee_id) {
          updateData.reviewer_2 = director.employee_id;
        }
      }
      
      await userAPI.updateUser(branchAssignUser.employee_id, updateData);
      
      let successMsg = `Branch updated to ${selectedBranchId || 'None'}`;
      if (updateData.reviewer_1 || updateData.reviewer_2) {
        successMsg += '\n\nApproval chain auto-filled:';
        if (updateData.reviewer_1) successMsg += `\n• Reviewer 1: ${manager?.name}`;
        if (updateData.reviewer_2) successMsg += `\n• Reviewer 2: ${director?.name}`;
      }
      
      if (Platform.OS === 'web') {
        alert(successMsg);
      } else {
        Alert.alert('Success', successMsg);
      }
      
      setBranchModalVisible(false);
      loadData();
    } catch (error: any) {
      console.error('Error updating branch:', error);
      Alert.alert('Error', error?.response?.data?.detail || 'Failed to update branch');
    } finally {
      setSaving(false);
    }
  };

  const getBranchName = (branchId?: string) => {
    if (!branchId) return 'No Branch';
    const branch = branches.find(b => b.branch_id === branchId);
    return branch ? branch.name : branchId;
  };

  const pickImage = async () => {
    try {
      const permissionResult = await ImagePicker.requestMediaLibraryPermissionsAsync();
      
      if (!permissionResult.granted) {
        Alert.alert('Permission Required', 'Please allow access to photos to upload a profile picture.');
        return;
      }

      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images,
        allowsEditing: true,
        aspect: [1, 1],
        quality: 0.5,
        base64: true,
      });

      if (!result.canceled && result.assets[0]) {
        const asset = result.assets[0];
        
        if (asset.base64 && asset.base64.length > 700000) {
          Alert.alert('Image Too Large', 'Please select a smaller image (under 500KB).');
          return;
        }
        
        const base64Image = `data:image/jpeg;base64,${asset.base64}`;
        setEditForm({ ...editForm, profile_picture: base64Image });
      }
    } catch (error) {
      console.error('Error picking image:', error);
      Alert.alert('Error', 'Failed to select image');
    }
  };

  const removeImage = () => {
    setEditForm({ ...editForm, profile_picture: null });
  };

  const handleSaveUser = async () => {
    if (!editingUser) return;
    
    if (!(editForm.name || '').trim()) {
      Alert.alert('Error', 'Name is required');
      return;
    }

    setSaving(true);
    try {
      await userAPI.updateUser(editingUser.employee_id, {
        name: editForm.name,
        email: editForm.email,
        role: editForm.role || undefined,
        department: editForm.department || undefined,
        branch_id: editForm.branch_id || undefined,
        profile_picture: editForm.profile_picture || undefined,
        reviewer_1: editForm.reviewer_1 || undefined,
        reviewer_2: editForm.reviewer_2 || undefined,
        reviewer_3: editForm.reviewer_3 || undefined,
        designation: editForm.designation || undefined,
        mobile_number: editForm.mobile_number || undefined,
        date_of_birth: editForm.date_of_birth || undefined,
        gender: editForm.gender || undefined,
        nationality: editForm.nationality || undefined,
        emergency_contact_name: editForm.emergency_contact_name || undefined,
        emergency_contact_number: editForm.emergency_contact_number || undefined,
        passport_number: editForm.passport_number || undefined,
        passport_expiry: editForm.passport_expiry || undefined,
        visa_number: editForm.visa_number || undefined,
        visa_expiry: editForm.visa_expiry || undefined,
        emirates_id: editForm.emirates_id || undefined,
        emirates_id_expiry: editForm.emirates_id_expiry || undefined,
        date_of_joining: editForm.date_of_joining || undefined,
      });
      
      // Save module permission overrides if any were changed
      if (Object.keys(moduleOverrides).length > 0) {
        await api.put(`/employee-permissions/${editingUser.employee_id}?updated_by=${currentUser?.employee_id || 'system'}`, {
          modules: moduleOverrides
        });
      } else {
        // Clear overrides if all were removed
        await api.delete(`/employee-permissions/${editingUser.employee_id}`).catch(() => {});
      }
      
      Alert.alert('Success', 'User updated successfully');
      setEditModalVisible(false);
      loadData(); // Refresh list
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to update user');
    } finally {
      setSaving(false);
    }
  };

  const handleDeactivateUser = (user: User) => {
    const confirmAction = () => {
      // For now, we'll use delete. In production, you might want a soft-delete/deactivate
      userAPI.deleteUser(user.employee_id)
        .then(() => {
          Alert.alert('Success', `${user.name} has been deactivated`);
          loadData();
        })
        .catch((error: any) => {
          Alert.alert('Error', error.response?.data?.detail || 'Failed to deactivate user');
        });
    };

    if (Platform.OS === 'web') {
      if (window.confirm(`Are you sure you want to deactivate ${user.name}? This action cannot be undone.`)) {
        confirmAction();
      }
    } else {
      Alert.alert(
        'Deactivate User',
        `Are you sure you want to deactivate ${user.name}? This action cannot be undone.`,
        [
          { text: 'Cancel', style: 'cancel' },
          { text: 'Deactivate', style: 'destructive', onPress: confirmAction },
        ]
      );
    }
  };

  const handleResetPassword = async () => {
    if (!resetUser || !currentUser) return;
    
    setResettingPassword(true);
    try {
      const response = await api.post('/admin-reset-to-default', {
        employee_id: resetUser.employee_id,
        requested_by: currentUser.employee_id
      });
      
      setTempPassword(response.data.default_password);
      setTempPasswordHasDob(!!response.data.has_dob);
    } catch (error: any) {
      Alert.alert('Error', error.response?.data?.detail || 'Failed to reset password');
      setPasswordResetModalVisible(false);
    } finally {
      setResettingPassword(false);
    }
  };

  const openPasswordResetModal = (user: User) => {
    setResetUser(user);
    setTempPassword(null);
    setPasswordResetModalVisible(true);
  };

  const closePasswordResetModal = () => {
    setPasswordResetModalVisible(false);
    setResetUser(null);
    setTempPassword(null);
  };

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'chairman': return '#FFD700';
      case 'coo': return '#FF6B6B';
      case 'director': return '#4ECDC4';
      case 'hod': return '#9B59B6';
      case 'manager': return '#3498DB';
      case 'hr': return '#E74C3C';
      case 'employee': return '#95A5A6';
      default: return '#666';
    }
  };

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map(n => n[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  const roles = ['employee', 'manager', 'director', 'hod', 'hr', 'coo', 'chairman'];

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  // Permission guard: block users with no view access
  if (!canView) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <Ionicons name="lock-closed" size={48} color={Colors.primary} />
          <Text style={{ fontSize: 18, fontWeight: '700', marginTop: 16, color: Colors.textPrimary }}>Access Denied</Text>
          <Text style={{ marginTop: 8, color: Colors.textSecondary, textAlign: 'center' }}>You don't have permission to manage users.</Text>
          <TouchableOpacity onPress={handleBack} style={{ marginTop: 20, backgroundColor: Colors.primary, paddingHorizontal: 24, paddingVertical: 10, borderRadius: 8 }}>
            <Text style={{ color: '#fff', fontWeight: '600' }}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="Manage Users" onBack={handleBack} right={<HeaderActions>{canAdd ? (
          <TouchableOpacity onPress={() => router.push('/hr/create-employee')} style={styles.addButton}>
            <Ionicons name="add" size={24} color={Colors.primary} />
          </TouchableOpacity>
        ) : <View style={styles.addButton} />}</HeaderActions>} />

      {/* Search & Filter */}
      <View style={styles.filterSection}>
        <View style={styles.searchContainer}>
          <Ionicons name="search-outline" size={20} color={Colors.textPrimary} />
          <TextInput
            style={styles.searchInput}
            placeholder="Search by name, ID, or email..."
            placeholderTextColor="#666"
            value={searchQuery}
            onChangeText={setSearchQuery}
          />
          {searchQuery.length > 0 && (
            <TouchableOpacity onPress={() => setSearchQuery('')}>
              <Ionicons name="close-circle" size={20} color={Colors.textPrimary} />
            </TouchableOpacity>
          )}
        </View>
        
        {/* Role Filter */}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.roleFilter}>
          <TouchableOpacity
            style={[styles.roleChip, !selectedRole && styles.roleChipActive]}
            onPress={() => setSelectedRole(null)}
          >
            <Text style={[styles.roleChipText, !selectedRole && styles.roleChipTextActive]}>
              All ({users.length})
            </Text>
          </TouchableOpacity>
          {roles.map(role => {
            const count = users.filter(u => u.role === role).length;
            if (count === 0) return null;
            return (
              <TouchableOpacity
                key={role}
                style={[styles.roleChip, selectedRole === role && styles.roleChipActive]}
                onPress={() => setSelectedRole(selectedRole === role ? null : role)}
              >
                <Text style={[styles.roleChipText, selectedRole === role && styles.roleChipTextActive]}>
                  {role.charAt(0).toUpperCase() + role.slice(1)} ({count})
                </Text>
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      </View>

      {/* User List */}
      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        <Text style={styles.resultsText}>{filteredUsers.length} users found</Text>
        
        {filteredUsers.map(user => (
          <TouchableOpacity
            key={user.employee_id || user.id}
            style={styles.userCard}
            onPress={() => onUserPress(user)}
            activeOpacity={0.7}
            testID={`user-card-${user.employee_id}`}
            data-testid={`user-card-${user.employee_id}`}
          >
            {/* Profile Picture or Initials */}
            {user.profile_picture ? (
              <Image source={{ uri: user.profile_picture }} style={styles.avatar} />
            ) : (
              <View style={[styles.avatarPlaceholder, { backgroundColor: getRoleColor(user.role) }]}>
                <Text style={styles.avatarText}>{getInitials(user.name)}</Text>
              </View>
            )}
            
            {/* User Info */}
            <View style={styles.userInfo}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <Text style={styles.userName}>{user.name}</Text>
                <Text style={{ fontSize: 11, color: Colors.primary, fontWeight: '700' }}>#{user.employee_id}</Text>
              </View>
              {fullAccess && !!user.email && <Text style={styles.userEmail}>{user.email}</Text>}
              {!fullAccess && !!user.designation && <Text style={styles.userEmail}>{user.designation}</Text>}
              <View style={styles.userMeta}>
                <View style={[styles.roleBadge, { backgroundColor: getRoleColor(user.role) }]}>
                  <Text style={styles.roleBadgeText}>{user.role.toUpperCase()}</Text>
                </View>
                {user.department && (
                  <Text style={styles.userDepartment}>{user.department}</Text>
                )}
              </View>
              {/* Branch Quick Assign */}
              <TouchableOpacity 
                style={styles.branchQuickAssign}
                onPress={() => canEdit ? openBranchModal(user) : onUserPress(user)}
              >
                <Ionicons name="business-outline" size={14} color={user.branch_id ? Colors.primary : '#999'} />
                <Text style={[
                  styles.branchQuickText,
                  !user.branch_id && styles.branchQuickTextEmpty
                ]}>
                  {getBranchName(user.branch_id)}
                </Text>
                <Ionicons name="chevron-forward" size={14} color="#999" />
              </TouchableOpacity>
            </View>
            
            {/* Actions - RBAC gated */}
            <View style={styles.userActions}>
              {canEdit && (
              <TouchableOpacity
                style={styles.actionBtn}
                onPress={() => openEditModal(user)}
              >
                <Ionicons name="pencil-outline" size={18} color={Colors.primary} />
              </TouchableOpacity>
              )}
              {canResetPassword && (
              <TouchableOpacity
                style={[styles.actionBtn, styles.actionBtnKey]}
                onPress={() => openPasswordResetModal(user)}
                data-testid={`password-reset-btn-${user.employee_id}`}
              >
                <Ionicons name="key-outline" size={18} color="#f59e0b" />
              </TouchableOpacity>
              )}
              {canDeactivate && (
              <TouchableOpacity
                style={[styles.actionBtn, styles.actionBtnDanger]}
                onPress={() => handleDeactivateUser(user)}
                data-testid={`deactivate-btn-${user.employee_id}`}
              >
                <Ionicons name="person-remove-outline" size={18} color="#ef4444" />
              </TouchableOpacity>
              )}
            </View>
          </TouchableOpacity>
        ))}
        
        <View style={{ height: 40 }} />
      </ScrollView>

      <QuickProfileCard user={quickUser} branchName={quickUser ? getBranchName(quickUser.branch_id) : ''} onClose={() => setQuickUser(null)}
        onMessage={quickUser && quickUser.employee_id !== currentUser?.employee_id ? (u) => { setQuickUser(null); setMsgUser(u as User); } : undefined} />
      <MessageComposer to={msgUser} onClose={() => setMsgUser(null)} />

      {/* Edit Modal */}
      <Modal
        visible={editModalVisible}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setEditModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Edit Employee</Text>
              <TouchableOpacity onPress={() => setEditModalVisible(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <ScrollView style={styles.modalBody}>
              {/* Employee ID (Read-only) */}
              <Text style={styles.label}>Employee ID</Text>
              <View style={styles.readOnlyField}>
                <Text style={styles.readOnlyText}>{editingUser?.employee_id}</Text>
              </View>
              
              {/* Profile Picture */}
              <Text style={styles.label}>Profile Picture</Text>
              <View style={styles.profilePictureSection}>
                {editForm.profile_picture ? (
                  <View style={styles.profilePreviewContainer}>
                    <Image source={{ uri: editForm.profile_picture }} style={styles.profilePreview} />
                    <TouchableOpacity style={styles.removeImageBtn} onPress={removeImage}>
                      <Ionicons name="close-circle" size={24} color={Colors.textPrimary} />
                    </TouchableOpacity>
                  </View>
                ) : (
                  <TouchableOpacity style={styles.uploadBtn} onPress={pickImage}>
                    <Ionicons name="camera-outline" size={24} color={Colors.primary} />
                    <Text style={styles.uploadBtnText}>Upload Photo</Text>
                  </TouchableOpacity>
                )}
              </View>
              
              {/* Name */}
              <Text style={styles.label}>Full Name *</Text>
              <TextInput
                style={styles.input}
                value={editForm.name}
                onChangeText={(text) => setEditForm({ ...editForm, name: text })}
                placeholder="Employee name"
                placeholderTextColor="#666"
              />
              
              {/* Email */}
              <Text style={styles.label}>Email *</Text>
              <TextInput
                style={styles.input}
                value={editForm.email}
                onChangeText={(text) => setEditForm({ ...editForm, email: text })}
                placeholder="Employee email"
                placeholderTextColor="#666"
                keyboardType="email-address"
                autoCapitalize="none"
              />
              
              {/* Designation */}
              <SearchableDropdown
                label="Designation"
                options={(mastersData.designation || []).map(d => ({ label: d, value: d }))}
                selectedValue={editForm.designation || ''}
                onSelect={(val) => setEditForm({ ...editForm, designation: val })}
                placeholder="-- Select Designation --"
                testID="designation-dropdown"
              />
              
              {/* Personal Information Section */}
              <Text style={[styles.label, { marginTop: 24, fontSize: 16, fontWeight: '600', color: Colors.primary }]}>
                Personal Information
              </Text>
              
              {/* Mobile Number */}
              <Text style={styles.label}>Mobile Number</Text>
              <TextInput
                style={styles.input}
                value={editForm.mobile_number || ''}
                onChangeText={(text) => setEditForm({ ...editForm, mobile_number: text })}
                placeholder="Mobile number"
                placeholderTextColor="#666"
                keyboardType="phone-pad"
              />
              
              {/* Date of Birth */}
              <Text style={styles.label}>Date of Birth</Text>
              <TextInput
                style={styles.input}
                value={editForm.date_of_birth || ''}
                onChangeText={(text) => setEditForm({ ...editForm, date_of_birth: text })}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#666"
              />
              
              {/* Gender */}
              <SearchableDropdown
                label="Gender"
                options={[{ label: 'Male', value: 'male' }, { label: 'Female', value: 'female' }]}
                selectedValue={editForm.gender || ''}
                onSelect={(val) => setEditForm({ ...editForm, gender: val })}
                placeholder="-- Select Gender --"
                testID="gender-dropdown"
              />
              
              {/* Nationality */}
              <SearchableDropdown
                label="Nationality"
                options={(mastersData.nationality || []).map(n => ({ label: n, value: n }))}
                selectedValue={editForm.nationality || ''}
                onSelect={(val) => setEditForm({ ...editForm, nationality: val })}
                placeholder="-- Select Nationality --"
                testID="nationality-dropdown"
              />
              
              {/* Emergency Contact */}
              <Text style={[styles.label, { marginTop: 24, fontSize: 16, fontWeight: '600', color: Colors.primary }]}>
                Emergency Contact
              </Text>
              
              <Text style={styles.label}>Emergency Contact Name</Text>
              <TextInput
                style={styles.input}
                value={editForm.emergency_contact_name || ''}
                onChangeText={(text) => setEditForm({ ...editForm, emergency_contact_name: text })}
                placeholder="Emergency contact name"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Emergency Contact Number</Text>
              <TextInput
                style={styles.input}
                value={editForm.emergency_contact_number || ''}
                onChangeText={(text) => setEditForm({ ...editForm, emergency_contact_number: text })}
                placeholder="Emergency contact number"
                placeholderTextColor="#666"
                keyboardType="phone-pad"
              />
              
              {/* Documents Section */}
              <Text style={[styles.label, { marginTop: 24, fontSize: 16, fontWeight: '600', color: Colors.primary }]}>
                Documents & Visa
              </Text>
              
              <Text style={styles.label}>Passport Number</Text>
              <TextInput
                style={styles.input}
                value={editForm.passport_number || ''}
                onChangeText={(text) => setEditForm({ ...editForm, passport_number: text })}
                placeholder="Passport number"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Passport Expiry</Text>
              <TextInput
                style={styles.input}
                value={editForm.passport_expiry || ''}
                onChangeText={(text) => setEditForm({ ...editForm, passport_expiry: text })}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Visa Number</Text>
              <TextInput
                style={styles.input}
                value={editForm.visa_number || ''}
                onChangeText={(text) => setEditForm({ ...editForm, visa_number: text })}
                placeholder="Visa number"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Visa Expiry</Text>
              <TextInput
                style={styles.input}
                value={editForm.visa_expiry || ''}
                onChangeText={(text) => setEditForm({ ...editForm, visa_expiry: text })}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Emirates ID</Text>
              <TextInput
                style={styles.input}
                value={editForm.emirates_id || ''}
                onChangeText={(text) => setEditForm({ ...editForm, emirates_id: text })}
                placeholder="Emirates ID number"
                placeholderTextColor="#666"
              />
              
              <Text style={styles.label}>Emirates ID Expiry</Text>
              <TextInput
                style={styles.input}
                value={editForm.emirates_id_expiry || ''}
                onChangeText={(text) => setEditForm({ ...editForm, emirates_id_expiry: text })}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#666"
              />
              
              {/* Employment Section */}
              <Text style={[styles.label, { marginTop: 24, fontSize: 16, fontWeight: '600', color: Colors.primary }]}>
                Employment Details
              </Text>
              
              <Text style={styles.label}>Date of Joining</Text>
              <TextInput
                style={styles.input}
                value={editForm.date_of_joining || ''}
                onChangeText={(text) => setEditForm({ ...editForm, date_of_joining: text })}
                placeholder="DD/MM/YYYY"
                placeholderTextColor="#666"
              />
              
              {/* Role */}
              <SearchableDropdown
                label="Role"
                options={['employee', 'manager', 'hod', 'director', 'hr', 'coo', 'md', 'chairman', 'superadmin'].map(r => ({ label: r.toUpperCase(), value: r }))}
                selectedValue={editForm.role}
                onSelect={(val) => setEditForm({ ...editForm, role: val })}
                testID="role-dropdown"
              />
              
              {/* Department */}
              <SearchableDropdown
                label="Department"
                options={departments.map(d => ({ label: d, value: d }))}
                selectedValue={editForm.department}
                onSelect={(val) => setEditForm({ ...editForm, department: val })}
                placeholder="-- Select Department --"
                testID="department-dropdown"
              />
              
              {/* Branch / Location */}
              <SearchableDropdown
                label="Branch / Location"
                options={branches.map(b => ({ label: b.name, value: b.branch_id }))}
                selectedValue={editForm.branch_id}
                onSelect={(val) => setEditForm({ ...editForm, branch_id: val })}
                placeholder="-- Select Branch --"
                testID="branch-dropdown"
              />
              
              {/* Approval Chain Section */}
              <Text style={[styles.label, { marginTop: 24, fontSize: 16, fontWeight: '600', color: Colors.primary }]}>
                Approval Chain
              </Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8 }}>
                Define who will review this employee's performance forms
              </Text>
              
              {/* Auto-fill from Branch Button */}
              {editingUser?.branch_id && (
                <TouchableOpacity 
                  style={styles.autoFillBtn}
                  onPress={autoFillApprovalChain}
                >
                  <Ionicons name="flash-outline" size={16} color={Colors.white} />
                  <Text style={styles.autoFillBtnText}>
                    Auto-fill from Branch ({editingUser.branch_id})
                  </Text>
                </TouchableOpacity>
              )}
              
              {/* Reviewer 1 */}
              <SearchableDropdown
                label="Reviewer 1 (First Level)"
                options={allUsers
                  .filter(u => u.employee_id !== editingUser?.employee_id && u.role !== 'employee')
                  .map(u => ({ label: personTag(u), value: u.employee_id }))}
                selectedValue={editForm.reviewer_1}
                onSelect={(val) => setEditForm({ ...editForm, reviewer_1: val })}
                placeholder="-- None --"
                testID="reviewer1-dropdown"
              />
              
              {/* Reviewer 2 */}
              <SearchableDropdown
                label="Reviewer 2 (Second Level)"
                options={allUsers
                  .filter(u => u.employee_id !== editingUser?.employee_id && u.employee_id !== editForm.reviewer_1 && u.role !== 'employee')
                  .map(u => ({ label: personTag(u), value: u.employee_id }))}
                selectedValue={editForm.reviewer_2}
                onSelect={(val) => setEditForm({ ...editForm, reviewer_2: val })}
                placeholder="-- None --"
                testID="reviewer2-dropdown"
              />
              
              {/* Reviewer 3 */}
              <SearchableDropdown
                label="Reviewer 3 (Final Level - Optional)"
                options={allUsers
                  .filter(u => u.employee_id !== editingUser?.employee_id && u.employee_id !== editForm.reviewer_1 && u.employee_id !== editForm.reviewer_2 && u.role !== 'employee')
                  .map(u => ({ label: personTag(u), value: u.employee_id }))}
                selectedValue={editForm.reviewer_3}
                onSelect={(val) => setEditForm({ ...editForm, reviewer_3: val })}
                placeholder="-- None --"
                testID="reviewer3-dropdown"
              />
              
              {/* Preview Approval Chain */}
              {(editForm.reviewer_1 || editForm.reviewer_2 || editForm.reviewer_3) && (
                <View style={styles.approvalChainPreview}>
                  <Text style={styles.approvalChainTitle}>📋 Approval Flow Preview</Text>
                  <View style={styles.approvalChainFlow}>
                    {/* Employee */}
                    <View style={styles.approvalChainNode}>
                      <View style={[styles.approvalChainBadge, { backgroundColor: '#95A5A6' }]}>
                        <Ionicons name="person-outline" size={24} color={Colors.textPrimary} />
                      </View>
                      <Text style={styles.approvalChainNodeText}>{editForm.name || editingUser?.name || 'Employee'}</Text>
                      <Text style={styles.approvalChainNodeRole}>{editingUser?.role?.toUpperCase() || 'EMPLOYEE'}</Text>
                    </View>
                    
                    {/* Arrow to Reviewer 1 */}
                    {editForm.reviewer_1 && (
                      <>
                        <View style={styles.approvalChainArrow}>
                          <Text style={styles.approvalChainArrowText}>→</Text>
                        </View>
                        <View style={styles.approvalChainNode}>
                          <View style={[styles.approvalChainBadge, { backgroundColor: '#3498DB' }]}>
                            <Text style={styles.approvalChainBadgeText}>1️⃣</Text>
                          </View>
                          <Text style={styles.approvalChainNodeText}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_1)?.name || 'Reviewer 1'}
                          </Text>
                          <Text style={styles.approvalChainNodeRole}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_1)?.role?.toUpperCase() || 'REVIEWER'}
                          </Text>
                        </View>
                      </>
                    )}
                    
                    {/* Arrow to Reviewer 2 */}
                    {editForm.reviewer_2 && (
                      <>
                        <View style={styles.approvalChainArrow}>
                          <Text style={styles.approvalChainArrowText}>→</Text>
                        </View>
                        <View style={styles.approvalChainNode}>
                          <View style={[styles.approvalChainBadge, { backgroundColor: '#9B59B6' }]}>
                            <Text style={styles.approvalChainBadgeText}>2️⃣</Text>
                          </View>
                          <Text style={styles.approvalChainNodeText}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_2)?.name || 'Reviewer 2'}
                          </Text>
                          <Text style={styles.approvalChainNodeRole}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_2)?.role?.toUpperCase() || 'REVIEWER'}
                          </Text>
                        </View>
                      </>
                    )}
                    
                    {/* Arrow to Reviewer 3 */}
                    {editForm.reviewer_3 && (
                      <>
                        <View style={styles.approvalChainArrow}>
                          <Text style={styles.approvalChainArrowText}>→</Text>
                        </View>
                        <View style={styles.approvalChainNode}>
                          <View style={[styles.approvalChainBadge, { backgroundColor: '#E74C3C' }]}>
                            <Text style={styles.approvalChainBadgeText}>3️⃣</Text>
                          </View>
                          <Text style={styles.approvalChainNodeText}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_3)?.name || 'Reviewer 3'}
                          </Text>
                          <Text style={styles.approvalChainNodeRole}>
                            {allUsers.find(u => u.employee_id === editForm.reviewer_3)?.role?.toUpperCase() || 'REVIEWER'}
                          </Text>
                        </View>
                      </>
                    )}
                    
                    {/* Final - Completed */}
                    <View style={styles.approvalChainArrow}>
                      <Text style={styles.approvalChainArrowText}>→</Text>
                    </View>
                    <View style={styles.approvalChainNode}>
                      <View style={[styles.approvalChainBadge, { backgroundColor: '#27AE60' }]}>
                        <Ionicons name="checkmark-circle" size={24} color={Colors.textPrimary} />
                      </View>
                      <Text style={styles.approvalChainNodeText}>Completed</Text>
                      <Text style={styles.approvalChainNodeRole}>APPROVED</Text>
                    </View>
                  </View>
                </View>
              )}
              
              {/* Role & Branch Info (Read-only) */}
              <View style={styles.infoBox}>
                <Text style={{ fontSize: 18, color: Colors.info }}>ℹ️</Text>
                <Text style={styles.infoText}>
                  Role: {editingUser?.role?.toUpperCase()} • Branch: {getBranchName(editingUser?.branch_id)}
                </Text>
              </View>
            
            {/* Module Permissions Section */}
            <View style={{ paddingHorizontal: 20, paddingTop: 16, borderTopWidth: 1, borderTopColor: '#f0f0f0' }}>
              <Text style={[styles.label, { fontSize: 16, fontWeight: '600', color: '#7C3AED', marginBottom: 4 }]}>
                Module Permissions
              </Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 12 }}>
                Toggle ON/OFF to override role defaults for this employee
              </Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {[
                  { key: 'sales', label: 'Sales Dashboard' },
                  { key: 'forms', label: 'Forms & Approvals' },
                  { key: 'hr_team', label: 'HR & Team' },
                  { key: 'sop', label: 'SOP' },
                  { key: 'incentives', label: 'Incentives' },
                  { key: 'attendance', label: 'Attendance' },
                  { key: 'tasks', label: 'Tasks' },
                  { key: 'tickets', label: 'Helpdesk' },
                  { key: 'appraisals', label: 'Appraisals' },
                  { key: 'quarterly', label: 'Quarterly' },
                  { key: 'workflows', label: 'Workflows' },
                  { key: 'reports', label: 'Reports' },
                  { key: 'incidents', label: 'Incidents' },
                ].map(mod => {
                  const hasOverride = mod.key in moduleOverrides;
                  const isEnabled = hasOverride ? moduleOverrides[mod.key] : (roleModules[mod.key] ?? false);
                  return (
                    <TouchableOpacity
                      key={mod.key}
                      data-testid={`module-toggle-${mod.key}`}
                      style={{
                        flexDirection: 'row', alignItems: 'center',
                        paddingHorizontal: 12, paddingVertical: 8,
                        borderRadius: 20, borderWidth: 1.5,
                        borderColor: hasOverride ? '#7C3AED' : '#ddd',
                        backgroundColor: isEnabled ? (hasOverride ? '#F3E8FF' : '#f0fdf0') : '#fff',
                        minWidth: '45%',
                      }}
                      onPress={() => {
                        const newOverrides = { ...moduleOverrides };
                        if (hasOverride && newOverrides[mod.key] === !roleModules[mod.key]) {
                          // Toggling back to role default - remove override
                          delete newOverrides[mod.key];
                        } else {
                          newOverrides[mod.key] = !isEnabled;
                        }
                        setModuleOverrides(newOverrides);
                      }}
                    >
                      <View style={{
                        width: 18, height: 18, borderRadius: 4,
                        backgroundColor: isEnabled ? '#22c55e' : '#e5e7eb',
                        marginRight: 8, alignItems: 'center', justifyContent: 'center',
                      }}>
                        {isEnabled && <Ionicons name="checkmark" size={12} color="#fff" />}
                      </View>
                      <Text style={{ fontSize: 13, color: isEnabled ? '#111' : '#888', fontWeight: hasOverride ? '700' : '400' }}>
                        {mod.label}
                      </Text>
                      {hasOverride && <Text style={{ fontSize: 9, color: '#7C3AED', marginLeft: 4 }}>CUSTOM</Text>}
                    </TouchableOpacity>
                  );
                })}
              </View>
              {Object.keys(moduleOverrides).length > 0 && (
                <TouchableOpacity
                  style={{ marginTop: 8, alignSelf: 'flex-start' }}
                  onPress={() => setModuleOverrides({})}
                >
                  <Text style={{ fontSize: 12, color: '#7C3AED', textDecorationLine: 'underline' }}>
                    Reset to role defaults
                  </Text>
                </TouchableOpacity>
              )}
            </View>
            </ScrollView>
            
            {/* Modal Actions */}
            <View style={styles.modalActions}>
              <TouchableOpacity
                style={styles.cancelBtn}
                onPress={() => setEditModalVisible(false)}
              >
                <Text style={styles.cancelBtnText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.saveBtn, saving && styles.saveBtnDisabled]}
                onPress={handleSaveUser}
                disabled={saving}
              >
                <Text style={styles.saveBtnText}>{saving ? 'Saving...' : 'Save Changes'}</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Quick Branch Assignment Modal */}
      <Modal
        visible={branchModalVisible}
        animationType="fade"
        transparent={true}
        onRequestClose={() => setBranchModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxHeight: '80%' }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Assign Branch</Text>
              <TouchableOpacity onPress={() => setBranchModalVisible(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <ScrollView style={{ padding: 16 }} showsVerticalScrollIndicator={true}>
              {/* User Info */}
              <View style={styles.branchModalUserInfo}>
                <Ionicons name="person-circle-outline" size={40} color={Colors.primary} />
                <View style={{ marginLeft: 12, flex: 1 }}>
                  <Text style={styles.branchModalUserName}>{branchAssignUser?.name}</Text>
                  <Text style={styles.branchModalUserId}>{branchAssignUser?.employee_id}</Text>
                </View>
              </View>
              
              {/* Current Branch */}
              <Text style={styles.label}>Current Branch</Text>
              <View style={styles.readOnlyField}>
                <Ionicons name="business-outline" size={18} color="#666" />
                <Text style={[styles.readOnlyText, { marginLeft: 8 }]}>
                  {getBranchName(branchAssignUser?.branch_id)}
                </Text>
              </View>
              
              {/* Select New Branch */}
              <Text style={[styles.label, { marginTop: 16 }]}>Select Branch</Text>
              <View style={styles.branchSelectWrapper}>
                {Platform.OS === 'web' ? (
                  <select
                    value={selectedBranchId}
                    onChange={(e: any) => setSelectedBranchId(e.target.value)}
                    style={{
                      width: '100%',
                      height: 50,
                      backgroundColor: '#F5F5F5',
                      color: '#333',
                      border: '1px solid #E0E0E0',
                      borderRadius: 8,
                      paddingLeft: 12,
                      paddingRight: 12,
                      fontSize: 14,
                      outline: 'none',
                      cursor: 'pointer',
                    }}
                  >
                    <option value="">No Branch</option>
                    {branches.map((b) => (
                      <option key={b.branch_id} value={b.branch_id}>
                        {b.name} ({b.branch_id})
                      </option>
                    ))}
                  </select>
                ) : (
                  <ScrollView style={{ maxHeight: 150 }}>
                    <TouchableOpacity
                      style={[
                        styles.branchOption,
                        selectedBranchId === '' && styles.branchOptionSelected
                      ]}
                      onPress={() => setSelectedBranchId('')}
                    >
                      <Text style={styles.branchOptionText}>No Branch</Text>
                      {selectedBranchId === '' && <Ionicons name="checkmark" size={20} color={Colors.primary} />}
                    </TouchableOpacity>
                    {branches.map((b) => (
                      <TouchableOpacity
                        key={b.branch_id}
                        style={[
                          styles.branchOption,
                          selectedBranchId === b.branch_id && styles.branchOptionSelected
                        ]}
                        onPress={() => setSelectedBranchId(b.branch_id)}
                      >
                        <View>
                          <Text style={styles.branchOptionText}>{b.name}</Text>
                          <Text style={styles.branchOptionId}>{b.branch_id}</Text>
                        </View>
                        {selectedBranchId === b.branch_id && <Ionicons name="checkmark" size={20} color={Colors.primary} />}
                      </TouchableOpacity>
                    ))}
                  </ScrollView>
                )}
              </View>
              
              {/* Auto-fill Info */}
              {selectedBranchId && (
                <View style={styles.branchAutoFillInfo}>
                  <Ionicons name="flash" size={16} color={Colors.primary} />
                  <Text style={styles.branchAutoFillText}>
                    Approval chain will be auto-filled from branch approvers
                  </Text>
                </View>
              )}
              
              {/* Save Button */}
              <TouchableOpacity
                style={[styles.saveButton, saving && { opacity: 0.6 }]}
                onPress={handleQuickBranchAssign}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator size="small" color="#FFF" />
                ) : (
                  <Text style={styles.saveButtonText}>Save & Auto-fill Chain</Text>
                )}
              </TouchableOpacity>
            </ScrollView>
          </View>
        </View>
      </Modal>

      {/* Password Reset Modal */}
      <Modal
        visible={passwordResetModalVisible}
        animationType="fade"
        transparent={true}
        onRequestClose={closePasswordResetModal}
      >
        <View style={styles.modalOverlay}>
          <View style={[styles.modalContent, { maxWidth: 400 }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Reset Password</Text>
              <TouchableOpacity onPress={closePasswordResetModal}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            <View style={{ padding: 16 }}>
              {/* User Info */}
              <View style={styles.branchModalUserInfo}>
                <Ionicons name="person-circle-outline" size={40} color={Colors.primary} />
                <View style={{ marginLeft: 12, flex: 1 }}>
                  <Text style={styles.branchModalUserName}>{resetUser?.name}</Text>
                  <Text style={styles.branchModalUserId}>{resetUser?.employee_id}</Text>
                </View>
              </View>
              
              {tempPassword ? (
                // Show temporary password
                <View>
                  <View style={styles.successBanner}>
                    <Ionicons name="checkmark-circle" size={24} color="#10b981" />
                    <Text style={styles.successText}>Password reset successfully!</Text>
                  </View>
                  
                  <Text style={styles.label}>{tempPasswordHasDob ? 'Default password (Date of Birth, DDMMYYYY)' : 'Default password (no Date of Birth on record)'}</Text>
                  <View style={styles.tempPasswordBox}>
                    <Text style={styles.tempPasswordText} selectable data-testid="reset-default-password">{tempPassword}</Text>
                    <TouchableOpacity 
                      onPress={() => {
                        if (Platform.OS === 'web' && navigator.clipboard) {
                          navigator.clipboard.writeText(tempPassword);
                          Alert.alert('Copied', 'Password copied to clipboard');
                        }
                      }}
                      style={styles.copyButton}
                    >
                      <Ionicons name="copy-outline" size={20} color={Colors.primary} />
                    </TouchableOpacity>
                  </View>
                  
                  <View style={styles.warningBox}>
                    <Ionicons name="warning" size={18} color="#f59e0b" />
                    <Text style={styles.warningText}>
                      {tempPasswordHasDob
                        ? 'The employee signs in with their date of birth and must set a new password immediately — the default stops working after that.'
                        : 'No date of birth on record, so the default is "1". Add their DOB in Edit so the default becomes their birthday. They must set a new password immediately after signing in.'}
                    </Text>
                  </View>
                  
                  <TouchableOpacity
                    style={styles.saveButton}
                    onPress={closePasswordResetModal}
                  >
                    <Text style={styles.saveButtonText}>Done</Text>
                  </TouchableOpacity>
                </View>
              ) : (
                // Confirm reset
                <View>
                  <View style={styles.warningBox}>
                    <Ionicons name="warning" size={18} color="#f59e0b" />
                    <Text style={styles.warningText}>
                      This resets {resetUser?.name}'s password to their date of birth (DDMMYYYY) and unlocks the account. They will be required to set a new password as soon as they sign in.
                    </Text>
                  </View>
                  
                  <View style={styles.passwordRequirements}>
                    <Text style={styles.passwordReqTitle}>New password requirements:</Text>
                    <Text style={styles.passwordReqItem}>• At least 8 characters</Text>
                    <Text style={styles.passwordReqItem}>• One uppercase letter (A-Z)</Text>
                    <Text style={styles.passwordReqItem}>• One lowercase letter (a-z)</Text>
                    <Text style={styles.passwordReqItem}>• One number (0-9)</Text>
                    <Text style={styles.passwordReqItem}>• One special character (!@#$%^&*)</Text>
                  </View>
                  
                  <View style={{ flexDirection: 'row', gap: 12, marginTop: 16 }}>
                    <TouchableOpacity
                      style={[styles.cancelButton, { flex: 1 }]}
                      onPress={closePasswordResetModal}
                    >
                      <Text style={styles.cancelButtonText}>Cancel</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={[styles.saveButton, { flex: 1, backgroundColor: '#f59e0b' }, resettingPassword && { opacity: 0.6 }]}
                      onPress={handleResetPassword}
                      disabled={resettingPassword}
                    >
                      {resettingPassword ? (
                        <ActivityIndicator size="small" color="#FFF" />
                      ) : (
                        <Text style={styles.saveButtonText}>Reset Password</Text>
                      )}
                    </TouchableOpacity>
                  </View>
                </View>
              )}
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
    flex: 1,
    fontSize: 20,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginLeft: 8,
  },
  addButton: {
    padding: 8,
  },
  filterSection: {
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 8,
  },
  searchInput: {
    flex: 1,
    color: Colors.textPrimary,
    fontSize: 14,
  },
  roleFilter: {
    marginTop: 12,
  },
  roleChip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    backgroundColor: Colors.cardBackground,
    borderRadius: 20,
    marginRight: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  roleChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  roleChipText: {
    color: Colors.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },
  roleChipTextActive: {
    color: Colors.background,
  },
  scrollView: {
    flex: 1,
    paddingHorizontal: 16,
  },
  resultsText: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginVertical: 12,
  },
  userCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  avatar: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 2,
    borderColor: Colors.primary,
  },
  avatarPlaceholder: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    color: Colors.textPrimary,
    fontWeight: 'bold',
    fontSize: 14,
  },
  userInfo: {
    flex: 1,
    marginLeft: 12,
  },
  userName: {
    color: Colors.textPrimary,
    fontWeight: '600',
    fontSize: 13,
  },
  userEmail: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginTop: 2,
  },
  userMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 6,
    gap: 8,
  },
  roleBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 4,
  },
  roleBadgeText: {
    color: Colors.textPrimary,
    fontSize: 10,
    fontWeight: 'bold',
  },
  userDepartment: {
    color: '#666',
    fontSize: 11,
  },
  userActions: {
    flexDirection: 'row',
    gap: 8,
  },
  actionBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.background,
    alignItems: 'center',
    justifyContent: 'center',
  },
  actionBtnDanger: {
    backgroundColor: 'rgba(244, 67, 54, 0.1)',
  },
  // Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.8)',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: Colors.cardBackground,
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
    flex: 1,
  },
  label: {
    color: Colors.textSecondary,
    fontSize: 13,
    marginBottom: 8,
    marginTop: 16,
  },
  readOnlyField: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  readOnlyText: {
    color: '#666',
    fontSize: 14,
  },
  input: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    padding: 12,
    color: Colors.textPrimary,
    fontSize: 14,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  profilePictureSection: {
    alignItems: 'flex-start',
  },
  profilePreviewContainer: {
    position: 'relative',
  },
  profilePreview: {
    width: 80,
    height: 80,
    borderRadius: 40,
    borderWidth: 3,
    borderColor: Colors.primary,
  },
  removeImageBtn: {
    position: 'absolute',
    top: -4,
    right: -4,
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
  },
  uploadBtn: {
    width: 80,
    height: 80,
    borderRadius: 40,
    borderWidth: 2,
    borderColor: Colors.border,
    borderStyle: 'dashed',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.background,
  },
  uploadBtnText: {
    color: Colors.primary,
    fontSize: 10,
    fontWeight: '600',
    marginTop: 4,
  },
  departmentPicker: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  dropdownContainer: {
    marginBottom: 4,
  },
  pickerWrapper: {
    borderWidth: 2,
    borderColor: '#e2e8f0',
    borderRadius: 10,
    backgroundColor: '#fff',
    marginBottom: 4,
    overflow: 'hidden',
  },
  picker: {
    height: 48,
    width: '100%',
    fontSize: 14,
    color: '#111',
  },
  deptChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: Colors.background,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  deptChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  deptChipText: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  deptChipTextActive: {
    color: Colors.background,
    fontWeight: '600',
  },
  infoBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.background,
    padding: 12,
    borderRadius: 8,
    marginTop: 16,
    gap: 8,
  },
  infoText: {
    color: Colors.info,
    fontSize: 12,
  },
  modalActions: {
    flexDirection: 'row',
    padding: 20,
    gap: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  cancelBtn: {
    flex: 1,
    paddingVertical: 14,
    borderRadius: 10,
    backgroundColor: Colors.background,
    alignItems: 'center',
  },
  cancelBtnText: {
    color: Colors.textSecondary,
    fontWeight: '600',
  },
  saveBtn: {
    flex: 2,
    paddingVertical: 14,
    borderRadius: 10,
    backgroundColor: Colors.primary,
    alignItems: 'center',
  },
  saveBtnDisabled: {
    opacity: 0.6,
  },
  saveBtnText: {
    color: Colors.background,
    fontWeight: 'bold',
  },
  reviewerScrollView: {
    marginBottom: 12,
  },
  reviewerPicker: {
    flexDirection: 'row',
    gap: 8,
    paddingVertical: 4,
  },
  reviewerChip: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: Colors.background,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  reviewerChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  reviewerChipText: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  reviewerChipTextActive: {
    color: Colors.background,
    fontWeight: '600',
  },
  autoFillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.info,
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 8,
    marginBottom: 16,
    gap: 8,
  },
  autoFillBtnText: {
    color: Colors.white,
    fontSize: 13,
    fontWeight: '600',
  },
  // Approval Chain Preview Styles
  approvalChainPreview: {
    marginTop: 24,
    backgroundColor: '#F8F9FA',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  approvalChainTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
    textAlign: 'center',
  },
  approvalChainFlow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  approvalChainNode: {
    alignItems: 'center',
    minWidth: 80,
    padding: 8,
  },
  approvalChainBadge: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 6,
  },
  approvalChainBadgeText: {
    fontSize: 18,
  },
  approvalChainNodeText: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
    maxWidth: 80,
  },
  approvalChainNodeRole: {
    fontSize: 9,
    color: Colors.textSecondary,
    marginTop: 2,
    textAlign: 'center',
  },
  approvalChainArrow: {
    paddingHorizontal: 4,
  },
  approvalChainArrowText: {
    fontSize: 20,
    color: Colors.primary,
    fontWeight: 'bold',
  },
  // Quick Branch Assignment Styles
  branchQuickAssign: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 6,
    paddingVertical: 4,
    paddingHorizontal: 8,
    backgroundColor: '#F5F5F5',
    borderRadius: 6,
    alignSelf: 'flex-start',
    gap: 4,
  },
  branchQuickText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
    marginHorizontal: 4,
  },
  branchQuickTextEmpty: {
    color: '#999',
    fontStyle: 'italic',
  },
  branchModalUserInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    backgroundColor: '#F5F5F5',
    borderRadius: 12,
    marginBottom: 16,
  },
  branchModalUserName: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  branchModalUserId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  branchSelectWrapper: {
    backgroundColor: '#F5F5F5',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#E0E0E0',
    overflow: 'hidden',
  },
  branchOption: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#E0E0E0',
  },
  branchOptionSelected: {
    backgroundColor: Colors.primary + '15',
  },
  branchOptionText: {
    fontSize: 14,
    color: Colors.textPrimary,
    fontWeight: '500',
  },
  branchOptionId: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  branchAutoFillInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    padding: 10,
    backgroundColor: Colors.primary + '10',
    borderRadius: 8,
    gap: 8,
  },
  branchAutoFillText: {
    fontSize: 12,
    color: Colors.primary,
    flex: 1,
  },
  // Password Reset Modal Styles
  actionBtnKey: {
    backgroundColor: '#fef3c7',
  },
  successBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#d1fae5',
    padding: 12,
    borderRadius: 8,
    marginBottom: 16,
    gap: 8,
  },
  successText: {
    color: '#10b981',
    fontWeight: '600',
    fontSize: 14,
  },
  tempPasswordBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#f3f4f6',
    padding: 16,
    borderRadius: 8,
    marginTop: 8,
    borderWidth: 1,
    borderColor: '#e5e7eb',
  },
  tempPasswordText: {
    flex: 1,
    fontSize: 18,
    fontFamily: Platform.OS === 'web' ? 'monospace' : 'Courier',
    fontWeight: '600',
    color: '#1f2937',
    letterSpacing: 1,
  },
  copyButton: {
    padding: 8,
    backgroundColor: Colors.primary + '15',
    borderRadius: 6,
  },
  warningBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: '#fef3c7',
    padding: 12,
    borderRadius: 8,
    marginTop: 16,
    gap: 8,
  },
  warningText: {
    flex: 1,
    fontSize: 13,
    color: '#92400e',
    lineHeight: 18,
  },
  passwordRequirements: {
    backgroundColor: '#f9fafb',
    padding: 12,
    borderRadius: 8,
    marginTop: 16,
  },
  passwordReqTitle: {
    fontSize: 13,
    fontWeight: '600',
    color: '#374151',
    marginBottom: 8,
  },
  passwordReqItem: {
    fontSize: 12,
    color: '#6b7280',
    marginLeft: 4,
    marginBottom: 4,
  },
  cancelButton: {
    padding: 14,
    borderRadius: 8,
    alignItems: 'center',
    backgroundColor: '#f3f4f6',
    borderWidth: 1,
    borderColor: '#e5e7eb',
  },
  cancelButtonText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#374151',
  },
});
