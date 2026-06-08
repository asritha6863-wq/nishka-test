import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  TextInput,
  Switch,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { Chip } from '../../components/Chip';

// Define all modules and their permissions
const MODULES = [
  {
    category: 'Administration',
    modules: [
      { key: 'user_management', name: 'User Management', permissions: ['view', 'add', 'update', 'delete'] },
      { key: 'roles_permissions', name: 'Roles & Permissions', permissions: ['view', 'add', 'update', 'delete'] },
    ]
  },
  {
    category: 'HR Management',
    modules: [
      { key: 'employees', name: 'Employees', permissions: ['view', 'add', 'update', 'delete'] },
      { key: 'departments', name: 'Departments', permissions: ['view', 'add', 'update', 'delete'] },
      { key: 'branches', name: 'Branches', permissions: ['view', 'add', 'update', 'delete'] },
      { key: 'attendance', name: 'Attendance', permissions: ['view', 'add', 'update'] },
    ]
  },
  {
    category: 'Assessment & Forms',
    modules: [
      { key: 'forms', name: 'Forms', permissions: ['view', 'add', 'update', 'delete', 'publish'] },
      { key: 'form_assignments', name: 'Form Assignments', permissions: ['view', 'add', 'update', 'delete'] },
      { key: 'responses', name: 'Responses', permissions: ['view', 'export'] },
      { key: 'appraisals', name: 'Appraisals', permissions: ['view', 'add', 'update', 'approve'] },
    ]
  },
  {
    category: 'Incentives',
    modules: [
      { key: 'scheme_incentives', name: 'Scheme Incentives', permissions: ['view', 'add', 'update', 'approve'] },
      { key: 'incentive_reports', name: 'Incentive Reports', permissions: ['view', 'export'] },
    ]
  },
  {
    category: 'Support',
    modules: [
      { key: 'helpdesk', name: 'Helpdesk Tickets', permissions: ['view', 'add', 'update', 'assign'] },
      { key: 'sop', name: 'SOP Platform', permissions: ['view', 'add', 'update', 'delete'] },
    ]
  },
  {
    category: 'Sales',
    modules: [
      { key: 'sales_dashboard', name: 'Sales Dashboard', permissions: ['view'] },
      { key: 'sales_reports', name: 'Sales Reports', permissions: ['view', 'export'] },
    ]
  },
  {
    category: 'Operations',
    modules: [
      { key: 'walk_ins', name: 'Walk-Ins', permissions: ['view', 'add', 'update', 'delete', 'export', 'approve', 'assign'] },
      { key: 'task_management', name: 'Task Management', permissions: ['view', 'add', 'update', 'delete', 'assign'] },
      { key: 'crm', name: 'CRM', permissions: ['view', 'add', 'update', 'delete', 'export'] },
    ]
  },
];

// Default role permissions
const DEFAULT_ROLE_PERMISSIONS: Record<string, Record<string, string[]>> = {
  superadmin: {
    // Full access to everything
    user_management: ['view', 'add', 'update', 'delete'],
    roles_permissions: ['view', 'add', 'update', 'delete'],
    employees: ['view', 'add', 'update', 'delete'],
    departments: ['view', 'add', 'update', 'delete'],
    branches: ['view', 'add', 'update', 'delete'],
    attendance: ['view', 'add', 'update'],
    forms: ['view', 'add', 'update', 'delete', 'publish'],
    form_assignments: ['view', 'add', 'update', 'delete'],
    responses: ['view', 'export'],
    appraisals: ['view', 'add', 'update', 'approve'],
    scheme_incentives: ['view', 'add', 'update', 'approve'],
    incentive_reports: ['view', 'export'],
    helpdesk: ['view', 'add', 'update', 'assign'],
    sop: ['view', 'add', 'update', 'delete'],
    sales_dashboard: ['view'],
    sales_reports: ['view', 'export'],
  },
  hr: {
    user_management: ['view', 'add', 'update'],
    roles_permissions: ['view'],
    employees: ['view', 'add', 'update', 'delete'],
    departments: ['view', 'add', 'update'],
    branches: ['view'],
    attendance: ['view', 'add', 'update'],
    forms: ['view', 'add', 'update', 'delete'],
    form_assignments: ['view', 'add', 'update', 'delete'],
    responses: ['view', 'export'],
    appraisals: ['view', 'add', 'update'],
    scheme_incentives: ['view', 'add', 'update'],
    incentive_reports: ['view', 'export'],
    helpdesk: ['view', 'add', 'update'],
    sop: ['view'],
    sales_dashboard: [],
    sales_reports: [],
  },
  coo: {
    user_management: ['view'],
    roles_permissions: ['view'],
    employees: ['view'],
    departments: ['view'],
    branches: ['view'],
    attendance: ['view'],
    forms: ['view', 'approve'],
    form_assignments: ['view'],
    responses: ['view', 'export'],
    appraisals: ['view', 'approve'],
    scheme_incentives: ['view', 'approve'],
    incentive_reports: ['view', 'export'],
    helpdesk: ['view'],
    sop: ['view'],
    sales_dashboard: ['view'],
    sales_reports: ['view', 'export'],
  },
  director: {
    employees: ['view'],
    forms: ['view'],
    responses: ['view'],
    appraisals: ['view'],
    scheme_incentives: ['view'],
    incentive_reports: ['view'],
    helpdesk: ['view', 'add'],
    sop: ['view'],
    sales_dashboard: ['view'],
    sales_reports: ['view'],
  },
  manager: {
    employees: ['view'],
    forms: ['view'],
    responses: ['view'],
    helpdesk: ['view', 'add'],
    sop: ['view'],
    sales_dashboard: ['view'],
  },
  employee: {
    helpdesk: ['view', 'add'],
    sop: ['view'],
    sales_dashboard: ['view'],
  },
};

// System roles that cannot be deleted
const SYSTEM_ROLES = ['superadmin', 'hr', 'coo', 'director', 'manager', 'employee', 'chairman', 'hod'];

export default function RolesPermissionsPage() {
  const router = useRouter();
  const { user, hasPermission: checkRbacPermission } = useAuthStore();
  const [activeTab, setActiveTab] = useState<'roles' | 'permissions'>('roles');
  const [loading, setLoading] = useState(true);
  const [roles, setRoles] = useState<any[]>([]);
  const [selectedRole, setSelectedRole] = useState<string>('');
  const [permissions, setPermissions] = useState<Record<string, Record<string, string[]>>>({});
  const [showAddRoleModal, setShowAddRoleModal] = useState(false);
  const [newRoleName, setNewRoleName] = useState('');
  const [cloneSource, setCloneSource] = useState<string>('');
  const [saving, setSaving] = useState(false);
  const [expandedCategories, setExpandedCategories] = useState<string[]>(['Administration', 'HR Management']);

  useEffect(() => {
    // Ensure RBAC permissions are loaded for permission guard
    if (user?.employee_id) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          useAuthStore.getState().setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {});
    }
    loadRolesAndPermissions();
  }, []);

  const loadRolesAndPermissions = async () => {
    setLoading(true);
    try {
      // Try to load from API, fallback to defaults
      try {
        const rolesRes = await api.get('/roles');
        setRoles(rolesRes.data || []);
      } catch (e) {
        // Use default system roles
        setRoles(SYSTEM_ROLES.map(r => ({ role_id: r, name: r.charAt(0).toUpperCase() + r.slice(1), is_system: true, is_active: true })));
      }

      try {
        const permRes = await api.get('/permissions');
        setPermissions(permRes.data || DEFAULT_ROLE_PERMISSIONS);
      } catch (e) {
        setPermissions(DEFAULT_ROLE_PERMISSIONS);
      }

      if (!selectedRole) {
        setSelectedRole('hr');
      }
    } catch (error) {
      console.error('Error loading roles/permissions:', error);
    } finally {
      setLoading(false);
    }
  };

  const togglePermission = (moduleKey: string, permission: string) => {
    if (!selectedRole) return;
    
    setPermissions(prev => {
      const rolePerms = prev[selectedRole] || {};
      const modulePerms = rolePerms[moduleKey] || [];
      
      const newModulePerms = modulePerms.includes(permission)
        ? modulePerms.filter(p => p !== permission)
        : [...modulePerms, permission];
      
      return {
        ...prev,
        [selectedRole]: {
          ...rolePerms,
          [moduleKey]: newModulePerms
        }
      };
    });
  };

  const hasPermission = (moduleKey: string, permission: string): boolean => {
    if (!selectedRole) return false;
    const rolePerms = permissions[selectedRole] || {};
    const modulePerms = rolePerms[moduleKey] || [];
    return modulePerms.includes(permission);
  };

  const toggleCategory = (category: string) => {
    setExpandedCategories(prev => 
      prev.includes(category) 
        ? prev.filter(c => c !== category)
        : [...prev, category]
    );
  };

  const savePermissions = async () => {
    setSaving(true);
    try {
      // Backend expects { permissions: {...} } format
      await api.post('/permissions', { permissions });
      alert('Permissions saved successfully!');
    } catch (error) {
      console.error('Error saving permissions:', error);
      alert('Failed to save permissions. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const addRole = async () => {
    if (!newRoleName.trim()) return;

    const roleKey = newRoleName.toLowerCase().replace(/\s+/g, '_');

    try {
      if (cloneSource) {
        // Clone: create the role copying the source role's permissions in one tap
        await api.post('/roles/clone', {
          source_role_id: cloneSource,
          role_id: roleKey,
          name: newRoleName,
          description: '',
        });
      } else {
        await api.post('/roles', {
          role_id: roleKey,
          name: newRoleName,
          description: '',
        });
      }

      // Refresh roles + permissions so the (cloned) permissions reflect immediately
      try {
        const [rolesRes, permRes] = await Promise.all([api.get('/roles'), api.get('/permissions')]);
        setRoles(rolesRes.data || []);
        setPermissions(permRes.data || {});
      } catch {}

      setNewRoleName('');
      setCloneSource('');
      setShowAddRoleModal(false);
      setSelectedRole(roleKey);
    } catch (error: any) {
      console.error('Error creating role:', error);
      alert(error.response?.data?.detail || 'Failed to create role');
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading roles & permissions...</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Permission guard: only superadmin or users with roles_permissions view access
  if (user?.role !== 'superadmin' && !checkRbacPermission('roles_permissions', 'view')) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <Ionicons name="lock-closed" size={48} color={Colors.primary} />
          <Text style={[styles.loadingText, { fontSize: 18, fontWeight: '700', marginTop: 16 }]}>Access Denied</Text>
          <Text style={[styles.loadingText, { marginTop: 8 }]}>You do not have permission to view Roles &amp; Permissions.</Text>
          <TouchableOpacity onPress={() => router.back()} style={{ marginTop: 20, backgroundColor: Colors.primary, paddingHorizontal: 24, paddingVertical: 10, borderRadius: 8 }}>
            <Text style={{ color: '#fff', fontWeight: '600' }}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <BackButton />
        <Text style={styles.headerTitle}>Roles & Permissions</Text>
        <TouchableOpacity onPress={savePermissions} style={styles.saveButton} disabled={saving}>
          {saving ? (
            <ActivityIndicator size="small" color={Colors.white} />
          ) : (
            <Text style={styles.saveButtonText}>Save</Text>
          )}
        </TouchableOpacity>
      </View>

      {/* Tabs */}
      <View style={styles.tabs}>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'roles' && styles.activeTab]}
          onPress={() => setActiveTab('roles')}
        >
          <Ionicons name="people-outline" size={18} color={activeTab === 'roles' ? Colors.white : Colors.text} />
          <Text style={[styles.tabText, activeTab === 'roles' && styles.activeTabText]}>Roles</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tab, activeTab === 'permissions' && styles.activeTab]}
          onPress={() => setActiveTab('permissions')}
        >
          <Ionicons name="shield-checkmark-outline" size={18} color={activeTab === 'permissions' ? Colors.white : Colors.text} />
          <Text style={[styles.tabText, activeTab === 'permissions' && styles.activeTabText]}>Permissions</Text>
        </TouchableOpacity>
      </View>

      {/* Content */}
      {activeTab === 'roles' ? (
        <ScrollView style={styles.content}>
          {/* Add Role Button */}
          <TouchableOpacity style={styles.addButton} onPress={() => setShowAddRoleModal(true)}>
            <Ionicons name="add-circle-outline" size={20} color={Colors.white} />
            <Text style={styles.addButtonText}>Add New Role</Text>
          </TouchableOpacity>

          {/* Roles List */}
          {roles.map((role, index) => (
            <TouchableOpacity
              key={role.role_id || index}
              style={[styles.roleCard, selectedRole === role.role_id && styles.roleCardSelected]}
              onPress={() => {
                setSelectedRole(role.role_id);
                setActiveTab('permissions');
              }}
            >
              <View style={styles.roleInfo}>
                <View style={[styles.roleIcon, { backgroundColor: role.is_system ? Colors.primary + '20' : Colors.success + '20' }]}>
                  <Ionicons 
                    name={role.is_system ? 'shield' : 'person'} 
                    size={20} 
                    color={role.is_system ? Colors.primary : Colors.success} 
                  />
                </View>
                <View>
                  <Text style={styles.roleName}>{role.name}</Text>
                  <Text style={styles.roleType}>{role.is_system ? 'System Role' : 'Custom Role'}</Text>
                </View>
              </View>
              <View style={styles.roleActions}>
                <Chip
                  status={role.is_active ? 'active' : 'inactive'}
                  size="sm"
                />
                <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
              </View>
            </TouchableOpacity>
          ))}
        </ScrollView>
      ) : (
        <View style={styles.permissionsContainer}>
          {/* Role Selector */}
          <View style={styles.roleSelector}>
            <Text style={styles.selectorLabel}>Select Role:</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.rolePills}>
              {roles.map((role, index) => (
                <TouchableOpacity
                  key={role.role_id || index}
                  style={[styles.rolePill, selectedRole === role.role_id && styles.rolePillSelected]}
                  onPress={() => setSelectedRole(role.role_id)}
                >
                  <Text style={[styles.rolePillText, selectedRole === role.role_id && styles.rolePillTextSelected]}>
                    {role.name}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>

          {/* Permissions Matrix */}
          <ScrollView style={styles.permissionsScroll}>
            {MODULES.map((category, catIndex) => (
              <View key={catIndex} style={styles.categoryContainer}>
                <TouchableOpacity 
                  style={styles.categoryHeader} 
                  onPress={() => toggleCategory(category.category)}
                >
                  <Ionicons 
                    name={expandedCategories.includes(category.category) ? 'chevron-down' : 'chevron-forward'} 
                    size={20} 
                    color={Colors.primary} 
                  />
                  <Text style={styles.categoryTitle}>{category.category}</Text>
                  <Text style={styles.categoryCount}>({category.modules.length})</Text>
                </TouchableOpacity>

                {expandedCategories.includes(category.category) && (
                  <View style={styles.modulesList}>
                    {category.modules.map((module, modIndex) => (
                      <View key={modIndex} style={styles.moduleRow}>
                        <Text style={styles.moduleName}>{module.name}</Text>
                        <View style={styles.permissionToggles}>
                          {module.permissions.map((perm, permIndex) => (
                            <TouchableOpacity
                              key={permIndex}
                              style={[
                                styles.permissionToggle,
                                hasPermission(module.key, perm) && styles.permissionToggleActive
                              ]}
                              onPress={() => togglePermission(module.key, perm)}
                            >
                              <Text style={[
                                styles.permissionText,
                                hasPermission(module.key, perm) && styles.permissionTextActive
                              ]}>
                                {perm.charAt(0).toUpperCase() + perm.slice(1)}
                              </Text>
                            </TouchableOpacity>
                          ))}
                        </View>
                      </View>
                    ))}
                  </View>
                )}
              </View>
            ))}
            <View style={{ height: 100 }} />
          </ScrollView>
        </View>
      )}

      {/* Add Role Modal */}
      <Modal visible={showAddRoleModal} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle} data-testid="add-role-modal-title">{cloneSource ? 'Duplicate Role' : 'Add New Role'}</Text>
            <TextInput
              style={styles.modalInput}
              placeholder="Role Name"
              value={newRoleName}
              onChangeText={setNewRoleName}
              placeholderTextColor={Colors.textSecondary}
              data-testid="new-role-name-input"
            />
            <Text style={styles.cloneLabel}>Copy permissions from (optional)</Text>
            <View style={styles.cloneChips}>
              <TouchableOpacity
                style={[styles.cloneChip, cloneSource === '' && styles.cloneChipActive]}
                onPress={() => setCloneSource('')}
                data-testid="clone-source-none">
                <Text style={[styles.cloneChipText, cloneSource === '' && styles.cloneChipTextActive]}>None (blank)</Text>
              </TouchableOpacity>
              {roles.map((r: any) => (
                <TouchableOpacity
                  key={r.role_id}
                  style={[styles.cloneChip, cloneSource === r.role_id && styles.cloneChipActive]}
                  onPress={() => setCloneSource(r.role_id)}
                  data-testid={`clone-source-${r.role_id}`}>
                  <Text style={[styles.cloneChipText, cloneSource === r.role_id && styles.cloneChipTextActive]}>{r.name}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <View style={styles.modalButtons}>
              <TouchableOpacity style={styles.modalCancelBtn} onPress={() => { setShowAddRoleModal(false); setNewRoleName(''); setCloneSource(''); }}>
                <Text style={styles.modalCancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.modalSaveBtn} onPress={addRole} data-testid="save-new-role-btn">
                <Text style={styles.modalSaveText}>{cloneSource ? 'Clone Role' : 'Add Role'}</Text>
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
    backgroundColor: '#F5F5F5',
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
    padding: 4,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.text,
  },
  saveButton: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 8,
    minWidth: 70,
    alignItems: 'center',
  },
  saveButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  tabs: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    padding: 8,
    gap: 8,
  },
  tab: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 10,
    borderRadius: 8,
    backgroundColor: '#F3F4F6',
  },
  activeTab: {
    backgroundColor: Colors.primary,
  },
  tabText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.text,
  },
  activeTabText: {
    color: Colors.white,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  addButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: Colors.success,
    padding: 12,
    borderRadius: 10,
    marginBottom: 16,
  },
  addButtonText: {
    color: Colors.white,
    fontWeight: '600',
    fontSize: 14,
  },
  roleCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.white,
    padding: 14,
    borderRadius: 10,
    marginBottom: 10,
    borderWidth: 2,
    borderColor: 'transparent',
  },
  roleCardSelected: {
    borderColor: Colors.primary,
  },
  roleInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  roleIcon: {
    width: 40,
    height: 40,
    borderRadius: 10,
    justifyContent: 'center',
    alignItems: 'center',
  },
  roleName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.text,
  },
  roleType: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  roleActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  permissionsContainer: {
    flex: 1,
  },
  roleSelector: {
    backgroundColor: Colors.white,
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  selectorLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  rolePills: {
    flexDirection: 'row',
  },
  rolePill: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: '#F3F4F6',
    marginRight: 8,
  },
  rolePillSelected: {
    backgroundColor: Colors.primary,
  },
  rolePillText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.text,
  },
  rolePillTextSelected: {
    color: Colors.white,
  },
  permissionsScroll: {
    flex: 1,
    padding: 12,
  },
  categoryContainer: {
    backgroundColor: Colors.white,
    borderRadius: 10,
    marginBottom: 12,
    overflow: 'hidden',
  },
  categoryHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    backgroundColor: Colors.primary + '10',
  },
  categoryTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.primary,
    marginLeft: 8,
  },
  categoryCount: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginLeft: 4,
  },
  modulesList: {
    padding: 8,
  },
  moduleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 10,
    paddingHorizontal: 8,
    borderBottomWidth: 1,
    borderBottomColor: '#F3F4F6',
  },
  moduleName: {
    fontSize: 13,
    color: Colors.text,
    flex: 1,
  },
  permissionToggles: {
    flexDirection: 'row',
    gap: 4,
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
    maxWidth: 200,
  },
  permissionToggle: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 4,
    backgroundColor: '#F3F4F6',
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  permissionToggleActive: {
    backgroundColor: Colors.success + '20',
    borderColor: Colors.success,
  },
  permissionText: {
    fontSize: 10,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  permissionTextActive: {
    color: Colors.success,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 20,
    width: '100%',
    maxWidth: 400,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.text,
    marginBottom: 16,
  },
  modalInput: {
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    padding: 12,
    fontSize: 14,
    marginBottom: 16,
  },
  modalButtons: {
    flexDirection: 'row',
    gap: 12,
  },
  modalCancelBtn: {
    flex: 1,
    padding: 12,
    borderRadius: 8,
    backgroundColor: '#F3F4F6',
    alignItems: 'center',
  },
  modalCancelText: {
    color: Colors.text,
    fontWeight: '600',
  },
  modalSaveBtn: {
    flex: 1,
    padding: 12,
    borderRadius: 8,
    backgroundColor: Colors.primary,
    alignItems: 'center',
  },
  modalSaveText: {
    color: Colors.white,
    fontWeight: '600',
  },
  cloneLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  cloneChips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 16,
  },
  cloneChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    backgroundColor: '#F9FAFB',
  },
  cloneChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  cloneChipText: {
    fontSize: 12,
    color: Colors.text,
    textTransform: 'capitalize',
  },
  cloneChipTextActive: {
    color: Colors.white,
    fontWeight: '600',
  },
});
