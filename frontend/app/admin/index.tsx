import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Platform,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';

import { BackButton } from '../../components/BackButton';
import { StorageHealthCard } from '../../components/admin/StorageHealthCard';
import { Ionicons } from '@expo/vector-icons';

interface DashboardStats {
  totalUsers: number;
  totalForms: number;
  pendingApprovals: number;
  publishedForms: number;
  totalResponses: number;
  branches: number;
}

export default function AdminDashboard() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [stats, setStats] = useState<DashboardStats>({
    totalUsers: 0,
    totalForms: 0,
    pendingApprovals: 0,
    publishedForms: 0,
    totalResponses: 0,
    branches: 0,
  });
  const [loading, setLoading] = useState(true);
  const [forms, setForms] = useState<any[]>([]);
  const [deleting, setDeleting] = useState<string | null>(null);

  useEffect(() => {
    loadStats();
    loadForms();
  }, []);

  const loadForms = async () => {
    try {
      const response = await api.get('/forms');
      setForms(response.data);
    } catch (error) {
      console.error('Error loading forms:', error);
    }
  };

  const deleteForm = async (formId: string, title: string) => {
    console.log('[Admin] deleteForm called:', { formId, title });
    
    // Platform-specific confirmation dialog
    let confirmed = false;
    try {
      if (Platform.OS === 'web') {
        // Use window.confirm for web (works on both desktop and mobile browsers)
        confirmed = window.confirm(`Are you sure you want to delete "${title}" and all its responses?`);
        console.log('[Admin] window.confirm result:', confirmed);
      } else {
        // Use Alert.alert for native mobile
        confirmed = await new Promise<boolean>((resolve) => {
          Alert.alert(
            'Delete Form',
            `Are you sure you want to delete "${title}" and all its responses?`,
            [
              { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
              { text: 'Delete', style: 'destructive', onPress: () => resolve(true) }
            ],
            { cancelable: false }
          );
        });
      }
    } catch (err) {
      console.error('[Admin] Confirmation dialog error:', err);
      return;
    }

    if (!confirmed) {
      console.log('[Admin] Delete cancelled by user');
      return;
    }

    setDeleting(formId);
    console.log('[Admin] Attempting to delete form:', formId);
    
    try {
      await api.delete(`/forms/${formId}`);
      console.log('[Admin] Delete successful, updating state');
      setForms(prev => prev.filter(f => f.form_id !== formId));
      loadStats();
      if (Platform.OS === 'web') {
        window.alert('Form deleted successfully!');
      } else {
        Alert.alert('Success', 'Form deleted successfully!');
      }
    } catch (error: any) {
      console.error('[Admin] Delete error:', error);
      const errorMsg = error.response?.data?.detail || error.message || 'Failed to delete form';
      if (Platform.OS === 'web') {
        window.alert(`Error: ${errorMsg}`);
      } else {
        Alert.alert('Error', errorMsg);
      }
    } finally {
      setDeleting(null);
    }
  };

  const loadStats = async () => {
    try {
      const response = await api.get('/admin/stats');
      setStats(response.data);
    } catch (error) {
      console.error('Error loading stats:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    router.replace('/login');
  };

  // Check if user has admin access - Only Super Admin
  const hasAdminAccess = user?.role === 'superadmin';

  if (!hasAdminAccess) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed-outline" size={24} color={Colors.error} />
          <Text style={styles.accessDeniedTitle}>Access Denied</Text>
          <Text style={styles.accessDeniedText}>
            Only Super Admin can access the Admin Portal.
          </Text>
          <TouchableOpacity 
            style={styles.backButton}
            onPress={() => router.replace('/(tabs)')}
          >
            <Text style={styles.backButtonText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  const menuItems = [
    {
      title: 'User Management',
      description: 'Add, edit, delete users and manage roles',
      icon: 'people',
      route: '/admin/users',
      color: '#4CAF50',
      stat: stats.totalUsers,
      statLabel: 'Users',
    },
    {
      title: 'Form Management',
      description: 'Create, edit, and manage assessment forms',
      icon: 'document-text',
      route: '/admin/forms',
      color: '#2196F3',
      stat: stats.totalForms,
      statLabel: 'Forms',
    },
    {
      title: 'Settings',
      description: 'Configure app settings, branches, departments',
      icon: 'settings',
      route: '/admin/settings',
      color: '#FF9800',
      stat: stats.branches,
      statLabel: 'Branches',
    },
    {
      title: 'Reports & Analytics',
      description: 'View reports, export data, analytics',
      icon: 'bar-chart',
      route: '/admin/reports',
      color: '#9C27B0',
      stat: stats.totalResponses,
      statLabel: 'Responses',
    },
    {
      title: 'Excel Upload',
      description: 'Upload targets & sales data from Excel',
      icon: 'upload',
      route: '/admin/excel-upload',
      color: '#00BCD4',
      stat: null,
      statLabel: 'Import',
    },
    {
      title: 'Roles & Permissions',
      description: 'Manage user roles and access permissions',
      icon: 'shield-checkmark',
      route: '/admin/roles-permissions',
      color: '#607D8B',
      stat: null,
      statLabel: 'Access Control',
    },
    {
      title: 'Workflow Builder',
      description: 'Design request forms, approval chains & automations',
      icon: 'git-branch',
      route: '/workflows/builder',
      color: '#7E57C2',
      stat: null,
      statLabel: 'No-code',
    },
    {
      title: 'Data Hygiene',
      description: 'Find duplicate branches, blank-branch staff & leftover test data',
      icon: 'pulse',
      route: '/admin/data-hygiene',
      color: '#10B981',
      stat: null,
      statLabel: 'Integrity Check',
    },
    {
      title: 'GP Alerts Center',
      description: 'Gold gross-profit anomalies & MoM trends',
      icon: 'alert-circle',
      route: '/leadership/gp-alerts',
      color: '#EF4444',
      stat: null,
      statLabel: 'Anomalies',
    },
    {
      title: 'Gold Sales Analysis',
      description: 'GP% by branch × purity × year',
      icon: 'analytics',
      route: '/leadership/gold-analysis',
      color: '#D4AF37',
      stat: null,
      statLabel: 'Analytics',
    },
    {
      title: 'Discount Leaderboard',
      description: 'Top discounters by salesperson',
      icon: 'trophy',
      route: '/leadership/discount-leaderboard',
      color: '#B45309',
      stat: null,
      statLabel: 'Margin Watch',
    },
  ];

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <BackButton onPress={() => router.replace('/(tabs)')} />
          <View>
            <Text style={styles.headerTitle}>Admin Portal</Text>
            <Text style={styles.headerSubtitle}>Nishka One</Text>
          </View>
        </View>
        <View style={styles.headerRight}>
          <View style={styles.userInfo}>
            <Text style={styles.userName}>{user?.name}</Text>
            <Text style={styles.userRole}>{user?.role?.toUpperCase()}</Text>
          </View>
          <TouchableOpacity onPress={handleLogout} style={styles.logoutButton}>
            <Ionicons name="exit-outline" size={24} color={Colors.error} />
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Quick Stats */}
        <View style={styles.statsContainer}>
          <View style={[styles.statCard, { backgroundColor: '#E3F2FD' }]}>
            <Ionicons name="people-outline" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalUsers}</Text>
            <Text style={styles.statLabel}>Total Users</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#E8F5E9' }]}>
            <Ionicons name="document-outline" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalForms}</Text>
            <Text style={styles.statLabel}>Total Forms</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#FFF3E0' }]}>
            <Text style={{ fontSize: 24 }}>⏰</Text>
            <Text style={styles.statNumber}>{stats.pendingApprovals}</Text>
            <Text style={styles.statLabel}>Pending</Text>
          </View>
          <View style={[styles.statCard, { backgroundColor: '#F3E5F5' }]}>
            <Ionicons name="checkmark-circle" size={24} color={Colors.textPrimary} />
            <Text style={styles.statNumber}>{stats.totalResponses}</Text>
            <Text style={styles.statLabel}>Responses</Text>
          </View>
        </View>

        {/* Menu Grid */}
        <Text style={styles.sectionTitle}>Management</Text>
        <View style={styles.menuGrid}>
          {menuItems.map((item, index) => (
            <TouchableOpacity
              key={index}
              style={styles.menuCard}
              onPress={() => router.push(item.route as any)}
            >
              <View style={[styles.menuIconContainer, { backgroundColor: item.color + '20' }]}>
                <Text style={{ fontSize: 32, color: item.color }}>•</Text>
              </View>
              <Text style={styles.menuTitle}>{item.title}</Text>
              <Text style={styles.menuDescription}>{item.description}</Text>
              <View style={styles.menuStat}>
                <Text style={[styles.menuStatNumber, { color: item.color }]}>{item.stat}</Text>
                <Text style={styles.menuStatLabel}>{item.statLabel}</Text>
              </View>
            </TouchableOpacity>
          ))}
        </View>

        {/* Quick Actions */}
        <StorageHealthCard />
        <Text style={styles.sectionTitle}>Quick Actions</Text>
        <View style={styles.quickActions}>
          <TouchableOpacity 
            style={styles.quickActionButton}
            onPress={() => router.push('/admin/users?action=create')}
          >
            <Ionicons name="add" size={20} color={Colors.white} />
            <Text style={styles.quickActionText}>Add User</Text>
          </TouchableOpacity>
          <TouchableOpacity 
            style={[styles.quickActionButton, { backgroundColor: '#2196F3' }]}
            onPress={() => router.push('/hr/create-form')}
          >
            <Ionicons name="add" size={20} color={Colors.white} />
            <Text style={styles.quickActionText}>Create Form</Text>
          </TouchableOpacity>
          <TouchableOpacity 
            style={[styles.quickActionButton, { backgroundColor: '#FF9800' }]}
            onPress={() => router.push('/admin/reports')}
          >
            <Text style={{ fontSize: 20, color: Colors.white }}>⬇️</Text>
            <Text style={styles.quickActionText}>Export Data</Text>
          </TouchableOpacity>
        </View>

        {/* Database Actions — pt.586: "delete all forms" switched off for good */}
        {false && <>
        <Text style={styles.sectionTitle}>Database Actions</Text>
        <View style={styles.dangerZone}>
          <TouchableOpacity 
            style={styles.dangerButton}
            onPress={async () => {
              // Platform-specific confirmation
              let confirmed = false;
              if (Platform.OS === 'web') {
                confirmed = window.confirm('⚠️ WARNING: This will delete ALL forms and responses. This action cannot be undone. Are you sure?');
              } else {
                await new Promise<void>((resolve) => {
                  Alert.alert(
                    '⚠️ WARNING',
                    'This will delete ALL forms and responses. This action cannot be undone. Are you sure?',
                    [
                      { text: 'Cancel', style: 'cancel', onPress: () => { confirmed = false; resolve(); } },
                      { text: 'Delete All', style: 'destructive', onPress: () => { confirmed = true; resolve(); } }
                    ],
                    { cancelable: false }
                  );
                });
              }
              
              if (!confirmed) return;
              
              try {
                await api.post('/admin/clear-forms');
                if (Platform.OS === 'web') {
                  window.alert('All forms and responses cleared!');
                } else {
                  Alert.alert('Success', 'All forms and responses cleared!');
                }
                loadStats();
                loadForms();
              } catch (error) {
                if (Platform.OS === 'web') {
                  window.alert('Error clearing data');
                } else {
                  Alert.alert('Error', 'Error clearing data');
                }
              }
            }}
          >
            <Ionicons name="trash-outline" size={20} color={Colors.white} />
            <Text style={styles.dangerButtonText}>Clear All Forms & Responses</Text>
          </TouchableOpacity>
        </View>
        </>}

        {/* Delete Individual Forms */}
        <Text style={styles.sectionTitle}>Delete Individual Forms</Text>
        <View style={styles.formDeleteSection}>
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
                  style={[styles.formViewBtn]}
                  onPress={() => router.push(`/hr/edit-form?form_id=${form.form_id}&view_only=true`)}
                >
                  <Text style={{ color: '#2196F3', fontSize: 12, fontWeight: '600' }}>👁️ View</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={styles.formDeleteBtn}
                  onPress={() => {
                    console.log('[Admin] Delete button clicked for form:', form.form_id, form.title);
                    deleteForm(form.form_id, form.title);
                  }}
                  disabled={deleting === form.form_id}
                  data-testid={`delete-form-${form.form_id}`}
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
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 16,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    ...Platform.select({
      web: {
        boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
      },
    }),
  },
  headerLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  headerBackButton: {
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
    fontSize: 24,
    fontWeight: '700',
    color: Colors.primary,
  },
  headerSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
  },
  userInfo: {
    alignItems: 'flex-end',
  },
  userName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  userRole: {
    fontSize: 12,
    color: Colors.primary,
    fontWeight: '500',
  },
  logoutButton: {
    padding: 8,
    borderRadius: 8,
    backgroundColor: '#FFEBEE',
  },
  content: {
    flex: 1,
    padding: 20,
  },
  statsContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 24,
  },
  statCard: {
    flex: 1,
    minWidth: 150,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
  },
  statNumber: {
    fontSize: 28,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 8,
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  menuGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 16,
    marginBottom: 24,
  },
  menuCard: {
    flex: 1,
    minWidth: 280,
    backgroundColor: Colors.white,
    borderRadius: 16,
    padding: 20,
    ...Platform.select({
      web: {
        boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
      },
      default: {
        elevation: 2,
      },
    }),
  },
  menuIconContainer: {
    width: 56,
    height: 56,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  menuTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  menuDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 12,
  },
  menuStat: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  menuStatNumber: {
    fontSize: 20,
    fontWeight: '700',
  },
  menuStatLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  quickActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 24,
  },
  quickActionButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.primary,
    paddingVertical: 12,
    paddingHorizontal: 20,
    borderRadius: 8,
  },
  quickActionText: {
    color: Colors.white,
    fontWeight: '600',
    fontSize: 14,
  },
  dangerZone: {
    marginBottom: 24,
  },
  dangerButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: Colors.error,
    paddingVertical: 12,
    paddingHorizontal: 20,
    borderRadius: 8,
    alignSelf: 'flex-start',
  },
  dangerButtonText: {
    color: Colors.white,
    fontWeight: '600',
    fontSize: 14,
  },
  accessDenied: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 40,
  },
  accessDeniedTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.error,
    marginTop: 16,
  },
  accessDeniedText: {
    fontSize: 16,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 8,
  },
  backButton: {
    marginTop: 24,
    backgroundColor: Colors.primary,
    paddingVertical: 12,
    paddingHorizontal: 24,
    borderRadius: 8,
  },
  backButtonText: {
    color: Colors.white,
    fontWeight: '600',
  },
  formDeleteSection: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    marginBottom: 24,
  },
  formDeleteRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 8,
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
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
  },
  formViewBtn: {
    backgroundColor: '#E3F2FD',
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 6,
    marginRight: 8,
  },
});
