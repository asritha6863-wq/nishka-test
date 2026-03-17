import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Switch,
  Alert,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { api } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { Ionicons } from '@expo/vector-icons';

// Module definitions with display names and icons
const MODULE_DEFINITIONS = [
  { key: 'sales', name: 'Sales Dashboard', icon: 'trending-up-outline', description: 'View sales metrics & performance' },
  { key: 'forms', name: 'Forms & Reviews', icon: 'document-text-outline', description: 'Performance assessment forms' },
  { key: 'hr_team', name: 'HR & Team', icon: 'people-outline', description: 'Manage employees & hierarchy' },
  { key: 'incentives', name: 'Incentives', icon: 'trophy-outline', description: 'Targets, rewards & bonuses' },
  { key: 'attendance', name: 'Attendance', icon: 'calendar-outline', description: 'Time tracking & leave' },
  { key: 'tasks', name: 'Task Management', icon: 'checkbox-outline', description: 'Assign & track tasks' },
  { key: 'tickets', name: 'Support Tickets', icon: 'ticket-outline', description: 'Internal helpdesk' },
  { key: 'appraisals', name: 'Appraisals', icon: 'ribbon-outline', description: 'Annual reviews' },
  { key: 'quarterly', name: 'Quarterly Reviews', icon: 'stats-chart-outline', description: 'Quarterly assessments' },
  { key: 'workflows', name: 'Workflow Builder', icon: 'git-network-outline', description: 'Custom approval flows' },
  { key: 'reports', name: 'Reports & Analytics', icon: 'pie-chart-outline', description: 'Data insights' },
  { key: 'incidents', name: 'Incident Reports', icon: 'warning-outline', description: 'Workplace incidents' },
];

// Role definitions with display names
const ROLES = [
  { key: 'employee', name: 'Employee', color: '#95A5A6' },
  { key: 'manager', name: 'Manager', color: '#3498DB' },
  { key: 'director', name: 'Director', color: '#4ECDC4' },
  { key: 'hr', name: 'HR', color: '#E74C3C' },
  { key: 'hod', name: 'HOD', color: '#9B59B6' },
  { key: 'coo', name: 'COO', color: '#FF6B6B' },
  { key: 'chairman', name: 'Chairman', color: '#FFD700' },
];

interface PermissionsData {
  [role: string]: {
    modules: { [key: string]: boolean };
    updated_by: string | null;
    updated_at: string | null;
  };
}

export default function ModuleSettings() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [permissions, setPermissions] = useState<PermissionsData>({});
  const [hasChanges, setHasChanges] = useState(false);
  const [selectedRole, setSelectedRole] = useState<string>('employee');

  // Check if user has permission to access this page
  const canAccess = ['hr', 'coo', 'superadmin'].includes(user?.role || '');

  const loadPermissions = useCallback(async () => {
    try {
      setLoading(true);
      const response = await api.get('/module-permissions');
      setPermissions(response.data);
    } catch (error) {
      console.error('Error loading permissions:', error);
      Alert.alert('Error', 'Failed to load module permissions');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (canAccess) {
      loadPermissions();
    }
  }, [canAccess, loadPermissions]);

  const handleToggle = (role: string, moduleKey: string, value: boolean) => {
    setPermissions((prev) => ({
      ...prev,
      [role]: {
        ...prev[role],
        modules: {
          ...prev[role]?.modules,
          [moduleKey]: value,
        },
      },
    }));
    setHasChanges(true);
  };

  const handleSaveRole = async (role: string) => {
    try {
      setSaving(true);
      const modules = permissions[role]?.modules || {};
      
      await api.put(`/module-permissions/${role}?updated_by=${user?.employee_id}`, {
        modules,
      });
      
      // Show success message
      if (Platform.OS === 'web') {
        alert(`Permissions saved for ${role.toUpperCase()}`);
      } else {
        Alert.alert('Success', `Permissions saved for ${role.toUpperCase()}`);
      }
      
      setHasChanges(false);
      loadPermissions(); // Reload to get updated_by/at
    } catch (error) {
      console.error('Error saving permissions:', error);
      Alert.alert('Error', 'Failed to save permissions');
    } finally {
      setSaving(false);
    }
  };

  const handleResetRole = async (role: string) => {
    const confirmReset = () => {
      return new Promise<boolean>((resolve) => {
        if (Platform.OS === 'web') {
          resolve(window.confirm(`Reset ${role.toUpperCase()} permissions to defaults?`));
        } else {
          Alert.alert(
            'Reset Permissions',
            `Reset ${role.toUpperCase()} permissions to defaults?`,
            [
              { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
              { text: 'Reset', style: 'destructive', onPress: () => resolve(true) },
            ]
          );
        }
      });
    };

    const confirmed = await confirmReset();
    if (!confirmed) return;

    try {
      setSaving(true);
      await api.post(`/module-permissions/reset/${role}?reset_by=${user?.employee_id}`);
      
      if (Platform.OS === 'web') {
        alert(`Permissions reset for ${role.toUpperCase()}`);
      } else {
        Alert.alert('Success', `Permissions reset for ${role.toUpperCase()}`);
      }
      
      loadPermissions();
    } catch (error) {
      console.error('Error resetting permissions:', error);
      Alert.alert('Error', 'Failed to reset permissions');
    } finally {
      setSaving(false);
    }
  };

  if (!canAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.header}>
          <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
            <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
          </TouchableOpacity>
          <Text style={styles.headerTitle}>Module Access Settings</Text>
          <View style={{ width: 40 }} />
        </View>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.textSecondary} />
          <Text style={styles.accessDeniedText}>Access Denied</Text>
          <Text style={styles.accessDeniedSubtext}>
            Only HR, COO, and SuperAdmin can access this page.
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
          <Text style={styles.loadingText}>Loading permissions...</Text>
        </View>
      </SafeAreaView>
    );
  }

  const currentRolePermissions = permissions[selectedRole]?.modules || {};
  const roleInfo = ROLES.find((r) => r.key === selectedRole);

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Module Access Settings</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Description Card */}
      <View style={styles.descriptionCard}>
        <Ionicons name="shield-checkmark" size={24} color={Colors.primary} />
        <View style={styles.descriptionContent}>
          <Text style={styles.descriptionTitle}>Control Module Visibility</Text>
          <Text style={styles.descriptionText}>
            Enable or disable platform modules for each role. SuperAdmin always has full access.
          </Text>
        </View>
      </View>

      {/* Role Tabs */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        style={styles.roleTabsContainer}
        contentContainerStyle={styles.roleTabsContent}
      >
        {ROLES.map((role) => (
          <TouchableOpacity
            key={role.key}
            style={[
              styles.roleTab,
              selectedRole === role.key && styles.roleTabActive,
              { borderColor: role.color },
            ]}
            onPress={() => setSelectedRole(role.key)}
            data-testid={`role-tab-${role.key}`}
          >
            <View
              style={[
                styles.roleIndicator,
                { backgroundColor: selectedRole === role.key ? role.color : 'transparent' },
              ]}
            />
            <Text
              style={[
                styles.roleTabText,
                selectedRole === role.key && { color: role.color, fontWeight: '700' },
              ]}
            >
              {role.name}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {/* Module List */}
      <ScrollView style={styles.moduleList} contentContainerStyle={styles.moduleListContent}>
        <View style={styles.roleHeader}>
          <View style={[styles.roleBadge, { backgroundColor: roleInfo?.color }]}>
            <Text style={styles.roleBadgeText}>{selectedRole.toUpperCase()}</Text>
          </View>
          <Text style={styles.roleSubtext}>
            {permissions[selectedRole]?.updated_by
              ? `Last updated by ${permissions[selectedRole].updated_by}`
              : 'Using default settings'}
          </Text>
        </View>

        {MODULE_DEFINITIONS.map((module) => (
          <View key={module.key} style={styles.moduleRow} data-testid={`module-row-${module.key}`}>
            <View style={styles.moduleInfo}>
              <View style={styles.moduleIconWrap}>
                <Ionicons name={module.icon as any} size={20} color={Colors.primary} />
              </View>
              <View style={styles.moduleDetails}>
                <Text style={styles.moduleName}>{module.name}</Text>
                <Text style={styles.moduleDescription}>{module.description}</Text>
              </View>
            </View>
            <Switch
              value={currentRolePermissions[module.key] ?? false}
              onValueChange={(value) => handleToggle(selectedRole, module.key, value)}
              trackColor={{ false: Colors.border, true: Colors.primaryLight }}
              thumbColor={currentRolePermissions[module.key] ? Colors.primary : '#f4f3f4'}
              ios_backgroundColor={Colors.border}
            />
          </View>
        ))}

        {/* Action Buttons */}
        <View style={styles.actionButtons}>
          <TouchableOpacity
            style={[styles.saveButton, saving && styles.buttonDisabled]}
            onPress={() => handleSaveRole(selectedRole)}
            disabled={saving}
            data-testid="save-permissions-btn"
          >
            {saving ? (
              <ActivityIndicator size="small" color={Colors.white} />
            ) : (
              <>
                <Ionicons name="save-outline" size={20} color={Colors.white} />
                <Text style={styles.saveButtonText}>Save Changes</Text>
              </>
            )}
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.resetButton, saving && styles.buttonDisabled]}
            onPress={() => handleResetRole(selectedRole)}
            disabled={saving}
            data-testid="reset-permissions-btn"
          >
            <Ionicons name="refresh-outline" size={20} color={Colors.warning} />
            <Text style={styles.resetButtonText}>Reset to Defaults</Text>
          </TouchableOpacity>
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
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
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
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
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 20,
  },
  accessDeniedText: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 16,
  },
  accessDeniedSubtext: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
    textAlign: 'center',
  },
  descriptionCard: {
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
  descriptionContent: {
    flex: 1,
  },
  descriptionTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  descriptionText: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  roleTabsContainer: {
    maxHeight: 60,
    marginTop: 16,
  },
  roleTabsContent: {
    paddingHorizontal: 16,
    gap: 10,
  },
  roleTab: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 2,
    borderColor: Colors.border,
    gap: 8,
  },
  roleTabActive: {
    backgroundColor: Colors.whisperWhite,
  },
  roleIndicator: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  roleTabText: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  moduleList: {
    flex: 1,
    marginTop: 16,
  },
  moduleListContent: {
    paddingHorizontal: 16,
  },
  roleHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
    gap: 12,
  },
  roleBadge: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  roleBadgeText: {
    color: Colors.white,
    fontSize: 12,
    fontWeight: '700',
  },
  roleSubtext: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  moduleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground,
    padding: 16,
    borderRadius: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  moduleInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
    gap: 12,
  },
  moduleIconWrap: {
    width: 40,
    height: 40,
    borderRadius: 10,
    backgroundColor: Colors.primaryLight + '30',
    alignItems: 'center',
    justifyContent: 'center',
  },
  moduleDetails: {
    flex: 1,
  },
  moduleName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 2,
  },
  moduleDescription: {
    fontSize: 11,
    color: Colors.textSecondary,
  },
  actionButtons: {
    marginTop: 20,
    gap: 12,
  },
  saveButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    borderRadius: 12,
    gap: 8,
  },
  saveButtonText: {
    color: Colors.white,
    fontSize: 16,
    fontWeight: '600',
  },
  resetButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
    paddingVertical: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: Colors.warning,
    gap: 8,
  },
  resetButtonText: {
    color: Colors.warning,
    fontSize: 14,
    fontWeight: '600',
  },
  buttonDisabled: {
    opacity: 0.6,
  },
});
