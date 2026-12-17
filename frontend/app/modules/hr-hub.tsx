import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { ROLE_FILTERS, formatRole } from '../../constants/roles';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { FormProgressSheet } from '../../components/forms/FormProgressSheet';
import { RouteApprovals } from '../../components/forms/RouteApprovals';

import { TopBar, HeaderActions } from '../../components/ui/TopBar';
// Sub-tabs for HR Hub - Role-based access + RBAC permission checks
// Each tab can optionally specify a `perm: [module, action]` for RBAC gating
const HR_TABS_CONFIG = [
  { key: 'overview', label: 'Overview', icon: 'grid-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'] },
  { key: 'employees', label: 'Employees', icon: 'people-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['employees', 'view'] as [string, string] },
  { key: 'forms', label: 'Forms', icon: 'document-text-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['forms', 'view'] as [string, string] },
  { key: 'my-forms', label: 'My Forms', icon: 'document-outline', roles: ['employee', 'manager', 'director'] },
  { key: 'team-reviews', label: 'Team Reviews', icon: 'checkmark-done-outline', roles: ['manager', 'director', 'coo', 'chairman'] },
  { key: 'appraisals', label: 'Appraisals', icon: 'ribbon-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['appraisals', 'view'] as [string, string] },
  { key: 'roles', label: 'Roles', icon: 'shield-checkmark-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['roles_permissions', 'view'] as [string, string] },
  { key: 'branches', label: 'Branches', icon: 'storefront-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['branches', 'view'] as [string, string] },
  { key: 'attendance', label: 'Attendance', icon: 'calendar-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'] },
  { key: 'departments', label: 'Depts', icon: 'business-outline', roles: ['hr', 'coo', 'superadmin', 'chairman'], perm: ['departments', 'view'] as [string, string] },
];

const getHRTabs = (userRole: string, checkPermission?: (module: string, action: string) => boolean) => {
  return HR_TABS_CONFIG.filter(tab => {
    if (!tab.roles.includes(userRole)) {
      // pt.476 — outside the role list only an explicit Permission Center grant opens a tab: "Forms Management"
      // (hr_forms) given to e.g. an L&D employee shows the Forms tab; everything else stays role-based.
      return tab.key === 'forms' && !!checkPermission && checkPermission('hr_forms', 'view');
    }
    if (tab.perm && checkPermission && userRole !== 'superadmin') {
      return checkPermission(tab.perm[0], tab.perm[1]);
    }
    return true;
  });
};

interface DashboardData {
  total_employees: number;
  total_branches: number;
  total_departments: number;
  active_forms: number;
  pending_appraisals: number;
  pending_assessments?: number;
  pending_reviews?: number;
  total_forms?: number;
  employees_by_role?: Record<string, number>;
}

export default function HRHubPage() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const { user, isLoading: authLoading, hasPermission, permissions } = useAuthStore();
  // Set initial tab based on user role
  const getInitialTab = (role: string) => {
    if (['employee'].includes(role)) return 'my-forms';
    if (['manager'].includes(role)) return 'team-reviews';  // Managers should see Team Reviews first
    return 'overview';
  };
  const [activeTab, setActiveTab] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null);
  const [employees, setEmployees] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  // Set initial tab when user loads
  useEffect(() => {
    if (user?.role) {
      if (params.refresh) {
        setActiveTab('my-forms');
      } else if (typeof params.tab === 'string' && params.tab) {
        setActiveTab(params.tab as any);  // pt.479 — deep link from the home progress card
      } else {
        setActiveTab(getInitialTab(user.role));
      }
    }
  }, [user?.role, params.refresh, params.tab]);

  // Fetch RBAC permissions if not loaded
  useEffect(() => {
    if (user?.employee_id && Object.keys(permissions).length === 0) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          useAuthStore.getState().setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {});
    }
  }, [user?.employee_id]);

  // Listen for refresh parameter to reload data
  useEffect(() => {
    if (params.refresh && user) {
      console.log('[HRHub] Refresh triggered, reloading data...');
      setRefreshKey(prev => prev + 1);
      loadData();
    }
  }, [params.refresh]);

  useEffect(() => {
    if (!authLoading && user) {
      loadData();
    }
  }, [authLoading, user]);

  const loadData = async () => {
    try {
      const [dashRes, empRes, deptRes] = await Promise.all([
        api.get('/dashboard/hr'),
        api.get('/users'),
        api.get('/departments'),
      ]);
      
      // Map the API response to our DashboardData interface
      const apiData = dashRes.data;
      const mappedData: DashboardData = {
        total_employees: apiData.employee_stats?.total || 0,
        total_branches: apiData.organization?.branches || 0,
        total_departments: apiData.organization?.departments || 0,
        active_forms: apiData.assessment_stats?.published_forms || 0,
        pending_appraisals: 0,
        pending_assessments: apiData.assessment_stats?.pending_assessments || 0,
        pending_reviews: apiData.assessment_stats?.pending_reviews || 0,
        total_forms: apiData.assessment_stats?.total_forms || 0,
        employees_by_role: apiData.employee_stats?.by_role || {},
      };
      
      setDashboardData(mappedData);
      setEmployees(empRes.data || []);
      setDepartments(deptRes.data || []);
    } catch (error) {
      console.error('Error loading HR data:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const renderTabContent = () => {
    switch (activeTab) {
      case 'overview':
        return <OverviewContent data={dashboardData} router={router} onTabChange={setActiveTab} />;
      case 'employees':
        return <EmployeesContent employees={employees} router={router} />;
      case 'forms':
        return <FormsContent router={router} />;
      case 'my-forms':
        return <MyFormsContent router={router} userId={user?.employee_id} userRole={user?.role} refreshKey={refreshKey} />;
      case 'team-reviews':
        return <TeamReviewsContent router={router} userId={user?.employee_id} userRole={user?.role} />;
      case 'appraisals':
        return <AppraisalsContent router={router} />;
      case 'roles':
        return <RolesPermissionsContent router={router} />;
      case 'branches':
        return <BranchesContent router={router} />;
      case 'attendance':
        return <AttendanceContent />;
      case 'departments':
        return <DepartmentsContent departments={departments} router={router} />;
      default:
        return null;
    }
  };

  // Show loading while auth is being hydrated
  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading HR Hub...'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Don't render anything if user not loaded (will redirect)
  if (!user) {
    return null;
  }

  // Get contextual header button based on active tab — each case checks its own RBAC permission (pt.476: no role gate,
  // so a staff member granted Forms Management in the Permission Center gets the "create form" button too)
  const getHeaderButton = () => {
    switch (activeTab) {
      case 'employees':
        return hasPermission('hr_create_employee', 'add') ? (
          <TouchableOpacity onPress={() => router.push('/hr/create-employee')} style={styles.addButton}>
            <Ionicons name="person-add-outline" size={22} color={Colors.primary} />
          </TouchableOpacity>
        ) : <View style={{ width: 40 }} />;
      case 'departments':
        return hasPermission('hr_departments', 'add') ? (
          <TouchableOpacity onPress={() => router.push('/hr/departments')} style={styles.addButton}>
            <Ionicons name="add-circle-outline" size={22} color={Colors.primary} />
          </TouchableOpacity>
        ) : <View style={{ width: 40 }} />;
      case 'branches':
        return hasPermission('branches', 'add') ? (
          <TouchableOpacity onPress={() => router.push('/hr/branches')} style={styles.addButton}>
            <Ionicons name="add-circle-outline" size={22} color={Colors.primary} />
          </TouchableOpacity>
        ) : <View style={{ width: 40 }} />;
      case 'forms':
        return hasPermission('hr_forms', 'add') ? (
          <TouchableOpacity onPress={() => router.push('/hr/create-form')} style={styles.addButton}>
            <Ionicons name="document-text-outline" size={22} color={Colors.primary} />
          </TouchableOpacity>
        ) : <View style={{ width: 40 }} />;
      default:
        return <View style={{ width: 40 }} />;
    }
  };

  const initialTab = getInitialTab(user?.role || 'employee');
  
  const handleBack = () => {
    // If on a sub-tab, go back to the initial/overview tab first
    if (activeTab !== initialTab) {
      setActiveTab(initialTab);
    } else {
      router.back();
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      {/* Header */}
      <TopBar compact title="HR & Team" onBack={handleBack} right={<HeaderActions>{getHeaderButton()}</HeaderActions>} />

      {/* Sub-tabs */}
      <View style={styles.tabContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabScroll}>
          {getHRTabs(user?.role || 'employee', hasPermission).map((tab) => (
            <TouchableOpacity
              key={tab.key}
              style={[styles.tab, activeTab === tab.key && styles.tabActive]}
              onPress={() => setActiveTab(tab.key)}
              data-testid={`hr-tab-${tab.key}`}
            >
              <Ionicons 
                name={tab.icon as any} 
                size={18} 
                color={activeTab === tab.key ? '#fff' : Colors.textSecondary} 
              />
              <Text style={[styles.tabText, activeTab === tab.key && styles.tabTextActive]}>
                {tab.label}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>
      </View>

      {/* Content */}
      <ScrollView 
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        contentContainerStyle={{ paddingBottom: 100 }}
      >
        {renderTabContent()}
      </ScrollView>
    </SafeAreaView>
  );
}

// ==================== Overview Tab ====================
const OverviewContent: React.FC<{ data: DashboardData | null; router: any; onTabChange: (tab: string) => void }> = ({ data, router, onTabChange }) => {
  const { hasPermission } = useAuthStore();
  const stats = [
    { label: 'Employees', value: data?.total_employees || 0, icon: 'people', color: '#C04365', tab: 'employees' },
    { label: 'Branches', value: data?.total_branches || 0, icon: 'business', color: '#795548', route: '/hr/branches' },
    { label: 'Departments', value: data?.total_departments || 0, icon: 'grid', color: '#3F51B5', tab: 'departments' },
    { label: 'Forms', value: data?.total_forms || 0, icon: 'document-text', color: '#4CAF50', tab: 'forms' },
  ];

  // Redesigned Quick Actions - filtered by permissions
  const allQuickActions: { label: string; icon: any; route: string; color: string; description: string; permission?: string[] }[] = [
    { label: 'Hiring (HR Module)', icon: 'briefcase-outline', route: '/hr/module', color: '#7B1E3A', description: 'Vacancies, candidates, interviews' },
    { label: 'Add Employee', icon: 'person-add-outline', route: '/hr/create-employee', color: '#10b981', description: 'Register new staff', permission: ['hr_create_employee', 'add'] },
    { label: 'Create Form', icon: 'document-attach-outline', route: '/hr/create-form', color: '#3B82F6', description: 'Build assessment', permission: ['hr_forms', 'add'] },
    { label: 'View Forms', icon: 'documents-outline', route: '/hr/forms', color: '#9C27B0', description: 'Manage & assign', permission: ['hr_forms', 'view'] },
    { label: 'Profile Requests', icon: 'person-circle-outline', route: '/hr/profile-requests', color: '#DC2626', description: 'Approve/reject edits', permission: ['employees', 'update'] },
    { label: 'Approvals', icon: 'clipboard-outline', route: '/coo/form-approvals', color: '#F59E0B', description: 'COO approve', permission: ['hr_forms', 'view'] },
  ];
  const quickActions = allQuickActions.filter(a => !a.permission || hasPermission(a.permission[0], a.permission[1]));

  // Get role color helper
  const getRoleColor = (role: string) => {
    const colors: Record<string, string> = {
      employee: '#6B7280',
      manager: '#10B981',
      director: '#3B82F6',
      hr: '#C04365',
      hod: '#8B5CF6',
      coo: '#F59E0B',
      chairman: '#EF4444',
      superadmin: '#1F2937',
    };
    return colors[role.toLowerCase()] || '#6B7280';
  };

  return (
    <View style={styles.tabContent}>
      {/* Organization Overview Stats - Platform Module Style */}
      <Text style={styles.sectionTitle}>Organization Overview</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
        {stats.map((stat, index) => (
          <TouchableOpacity 
            key={index} 
            style={{ width: '48%' as any, backgroundColor: '#fff', borderRadius: 16, padding: 16, borderWidth: 1, borderColor: '#e2e8f0', minHeight: 120, shadowColor: '#000', shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.05, shadowRadius: 8, elevation: 2 }}
            data-testid={`stat-card-${stat.label.toLowerCase()}`}
            onPress={() => {
              if (stat.tab) {
                onTabChange(stat.tab);
              } else if (stat.route) {
                router.push(stat.route);
              }
            }}
          >
            <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: stat.color + '18', alignItems: 'center', justifyContent: 'center', marginBottom: 12 }}>
              <Ionicons name={stat.icon as any} size={22} color={stat.color} />
            </View>
            <Text style={{ fontSize: 14, fontWeight: '600', color: '#111', marginBottom: 4 }}>{stat.label}</Text>
            <Text style={{ fontSize: 11, color: '#888' }}>{stat.value} {stat.label.toLowerCase()}</Text>
          </TouchableOpacity>
        ))}
      </View>

      {/* Assessment Status */}
      {(data?.pending_assessments !== undefined || data?.pending_reviews !== undefined) && (
        <>
          <Text style={styles.sectionTitle}>Assessment Status</Text>
          <View style={styles.assessmentStats}>
            <View style={styles.assessmentItem}>
              <View style={[styles.assessmentDot, { backgroundColor: '#F59E0B' }]} />
              <Text style={styles.assessmentLabel}>Pending Assessments</Text>
              <Text style={styles.assessmentValue}>{data?.pending_assessments || 0}</Text>
            </View>
            <View style={styles.assessmentItem}>
              <View style={[styles.assessmentDot, { backgroundColor: '#EF4444' }]} />
              <Text style={styles.assessmentLabel}>Awaiting Review</Text>
              <Text style={styles.assessmentValue}>{data?.pending_reviews || 0}</Text>
            </View>
            <View style={styles.assessmentItem}>
              <View style={[styles.assessmentDot, { backgroundColor: '#10B981' }]} />
              <Text style={styles.assessmentLabel}>Total Forms</Text>
              <Text style={styles.assessmentValue}>{data?.total_forms || 0}</Text>
            </View>
          </View>
        </>
      )}

      {/* Employees by Role */}
      {data?.employees_by_role && Object.keys(data.employees_by_role).length > 0 && (
        <>
          <Text style={styles.sectionTitle}>Employees by Role</Text>
          <View style={styles.roleList}>
            {Object.entries(data.employees_by_role).map(([role, count]) => (
              <View key={role} style={styles.roleItem}>
                <View style={[styles.roleBadge, { backgroundColor: getRoleColor(role) }]}>
                  <Text style={styles.roleBadgeText}>{role.toUpperCase()}</Text>
                </View>
                <View style={styles.roleBar}>
                  <View 
                    style={[
                      styles.roleBarFill, 
                      { 
                        width: `${Math.min((Number(count) / (data?.total_employees || 1)) * 100, 100)}%`,
                        backgroundColor: getRoleColor(role)
                      }
                    ]} 
                  />
                </View>
                <Text style={styles.roleCount}>{String(count)}</Text>
              </View>
            ))}
          </View>
        </>
      )}

      {/* Quick Actions - Simplified & Purposeful - Only show if user has any actions */}
      {quickActions.length > 0 && (
        <>
          <Text style={styles.sectionTitle}>Quick Actions</Text>
          <View style={styles.actionsGrid}>
            {quickActions.map((action, index) => (
              <TouchableOpacity
                key={index}
                style={styles.actionCard}
                onPress={() => router.push(action.route)}
              >
                <View style={[styles.actionIcon, { backgroundColor: `${action.color}20` }]}>
                  <Ionicons name={action.icon as any} size={22} color={action.color} />
                </View>
                <Text style={styles.actionLabel}>{action.label}</Text>
                {action.description && (
                  <Text style={{ fontSize: 10, color: Colors.textSecondary, marginTop: 2, textAlign: 'center' }}>
                    {action.description}
                  </Text>
                )}
              </TouchableOpacity>
            ))}
          </View>
        </>
      )}
    </View>
  );
};

// ==================== Employees Tab ====================
const EmployeesContent: React.FC<{ employees: any[]; router: any }> = ({ employees, router }) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  
  const roles = ['all', ...ROLE_FILTERS.map((r) => r.id)];
  
  // Only show active employees
  const activeEmployees = employees.filter(emp => emp.is_active !== false);
  
  const filteredEmployees = activeEmployees.filter(emp => {
    const matchesSearch = searchQuery === '' || 
      emp.name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      emp.employee_id?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      emp.designation?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      emp.department?.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesRole = roleFilter === 'all' || emp.role === roleFilter;
    return matchesSearch && matchesRole;
  });

  return (
    <View style={styles.tabContent}>
      {/* Search Bar */}
      <View style={{ marginBottom: 12, backgroundColor: Colors.cardBackground, borderRadius: 10, borderWidth: 1, borderColor: Colors.border, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12 }}>
        <Ionicons name="search" size={18} color={Colors.textSecondary} />
        <TextInput
          style={{ flex: 1, paddingVertical: 10, paddingHorizontal: 8, fontSize: 14, color: Colors.textPrimary }}
          placeholder="Search by name, ID, designation..."
          placeholderTextColor={Colors.textDisabled || '#999'}
          value={searchQuery}
          onChangeText={setSearchQuery}
        />
        {searchQuery.length > 0 && (
          <TouchableOpacity onPress={() => setSearchQuery('')}>
            <Ionicons name="close-circle" size={18} color={Colors.textSecondary} />
          </TouchableOpacity>
        )}
      </View>

      {/* Role Filter */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
        {roles.map((role) => (
          <TouchableOpacity
            key={role}
            style={[styles.filterChip, roleFilter === role && styles.filterChipActive]}
            onPress={() => setRoleFilter(role)}
          >
            <Text style={[styles.filterChipText, roleFilter === role && styles.filterChipTextActive]}>
              {role === 'all' ? 'All' : formatRole(role)}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <View style={styles.resultHeader}>
        <Text style={styles.resultCount}>{filteredEmployees.length} employees</Text>
        <TouchableOpacity onPress={() => router.push('/hr/users')}>
          <Text style={styles.viewAllLink}>Manage All</Text>
        </TouchableOpacity>
      </View>

      {filteredEmployees.slice(0, 20).map((emp) => (
        <TouchableOpacity
          key={emp.employee_id}
          style={styles.employeeCard}
          onPress={() => router.push(`/hr/user-detail?employee_id=${emp.employee_id}`)}
        >
          <View style={styles.employeeAvatar}>
            <Text style={styles.employeeInitials}>
              {emp.name?.split(' ').map((n: string) => n[0]).join('').slice(0, 2).toUpperCase()}
            </Text>
          </View>
          <View style={styles.employeeInfo}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <Text style={[styles.employeeName, { fontSize: 14 }]}>{emp.name}</Text>
              <Text style={{ fontSize: 11, color: Colors.primary, fontWeight: '600' }}>#{emp.employee_id}</Text>
            </View>
            <Text style={styles.employeeRole}>{emp.designation || formatRole(emp.role)}</Text>
          </View>
          <Ionicons name="chevron-forward" size={20} color={Colors.textSecondary} />
        </TouchableOpacity>
      ))}
      
      {filteredEmployees.length > 20 && (
        <TouchableOpacity 
          style={styles.viewMoreButton}
          onPress={() => router.push('/hr/users')}
        >
          <Text style={styles.viewMoreText}>View all {filteredEmployees.length} employees</Text>
        </TouchableOpacity>
      )}
    </View>
  );
};

// ==================== Departments Tab ====================
const DepartmentsContent: React.FC<{ departments: any[]; router: any }> = ({ departments, router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.resultHeader}>
        <Text style={styles.resultCount}>{departments.length} departments</Text>
        <TouchableOpacity onPress={() => router.push('/hr/departments')}>
          <Text style={styles.viewAllLink}>Manage</Text>
        </TouchableOpacity>
      </View>

      {departments.map((dept) => (
        <TouchableOpacity
          key={dept.department_id || dept.name}
          style={styles.departmentCard}
          onPress={() => router.push(`/hr/departments?selected=${dept.name}`)}
        >
          <View style={[styles.deptIcon, { backgroundColor: '#C0436520' }]}>
            <Ionicons name="business-outline" size={22} color="#C04365" />
          </View>
          <View style={styles.deptInfo}>
            <Text style={styles.deptName}>{dept.name}</Text>
            <Text style={styles.deptMeta}>{dept.employee_count || 0} employees</Text>
          </View>
          <View style={[styles.statusBadge, { backgroundColor: dept.is_active !== false ? '#d1fae5' : '#fee2e2' }]}>
            <Text style={[styles.statusText, { color: dept.is_active !== false ? '#059669' : '#dc2626' }]}>
              {dept.is_active !== false ? 'Active' : 'Inactive'}
            </Text>
          </View>
        </TouchableOpacity>
      ))}
      
      <TouchableOpacity 
        style={styles.addDeptButton}
        onPress={() => router.push('/hr/departments')}
      >
        <Ionicons name="add-circle-outline" size={20} color={Colors.primary} />
        <Text style={styles.addDeptText}>Add Department</Text>
      </TouchableOpacity>
    </View>
  );
};

// ==================== Designations Tab ====================
const DesignationsContent: React.FC<{ router: any }> = ({ router }) => {
  const [designations, setDesignations] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDesignations();
  }, []);

  const loadDesignations = async () => {
    try {
      const response = await api.get('/designations');
      setDesignations(response.data.designations || []);
    } catch (error) {
      console.error('Error loading designations:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.tabContent}>
        <ActivityIndicator size="small" color={Colors.primary} />
      </View>
    );
  }

  return (
    <View style={styles.tabContent}>
      <Text style={styles.resultCount}>{designations.length} designations</Text>
      
      <View style={styles.designationGrid}>
        {designations.map((designation, index) => (
          <View key={index} style={styles.designationChip}>
            <Text style={styles.designationText}>{designation}</Text>
          </View>
        ))}
      </View>
      
      <TouchableOpacity 
        style={styles.addDeptButton}
        onPress={() => router.push('/hr/sop-designation-matrix')}
      >
        <Ionicons name="settings-outline" size={20} color={Colors.primary} />
        <Text style={styles.addDeptText}>Manage Designations</Text>
      </TouchableOpacity>
    </View>
  );
};

// ==================== Targets Tab ====================
const TargetsContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#fef3c7' }]}>
          <Ionicons name="flag" size={32} color="#d97706" />
        </View>
        <Text style={styles.featureTitle}>Store Targets</Text>
        <Text style={styles.featureDescription}>
          Set monthly sales and performance targets for each store/branch.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#d97706' }]}
          onPress={() => router.push('/hr/store-targets')}
        >
          <Ionicons name="flag-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Manage Targets</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#dbeafe' }]}>
          <Ionicons name="trophy" size={32} color="#3B82F6" />
        </View>
        <Text style={styles.featureTitle}>Scheme Incentives</Text>
        <Text style={styles.featureDescription}>
          Configure incentive schemes and track performance payouts.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#3B82F6' }]}
          onPress={() => router.push('/hr/scheme-incentives')}
        >
          <Ionicons name="cash-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>View Incentives</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

// ==================== Forms Content ====================
const FormsContent: React.FC<{ router: any }> = ({ router }) => {
  const { hasPermission } = useAuthStore();
  const [forms, setForms] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [progressFor, setProgressFor] = useState<string | null>(null);

  useEffect(() => {
    loadForms();
  }, []);

  const loadForms = async () => {
    try {
      const response = await api.get('/forms');
      setForms(response.data || []);
    } catch (error) {
      console.error('Error loading forms:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.tabContent}>
        <ActivityIndicator size="small" color={Colors.primary} />
      </View>
    );
  }

  // Categorize forms by status
  const draftForms = forms.filter(f => f.status === 'draft');
  const pendingApprovalForms = forms.filter(f => f.status === 'pending_approval');
  const approvedForms = forms.filter(f => f.status === 'approved');
  const publishedForms = forms.filter(f => f.status === 'published');
  const rejectedForms = forms.filter(f => f.status === 'rejected');

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'draft': return '#6B7280';
      case 'pending_approval': return '#F59E0B';
      case 'approved': return '#8BC34A';
      case 'published': return '#10B981';
      case 'rejected': return '#EF4444';
      default: return Colors.textSecondary;
    }
  };

  const renderFormCard = (form: any) => (
    <TouchableOpacity
      key={form.form_id}
      style={styles.listCard}
      onPress={() => router.push(`/hr/form-detail?form_id=${form.form_id}`)}
    >
      <View style={styles.listCardIcon}>
        <Ionicons name="document-text" size={20} color={Colors.primary} />
      </View>
      <View style={styles.listCardContent}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <Text style={styles.listCardTitle}>{form.title}</Text>
          <View style={{ backgroundColor: getStatusColor(form.status) + '20', paddingHorizontal: 8, paddingVertical: 2, borderRadius: 4 }}>
            <Text style={{ color: getStatusColor(form.status), fontSize: 10, fontWeight: '600', textTransform: 'uppercase' }}>
              {form.status?.replace('_', ' ')}
            </Text>
          </View>
        </View>
        <Text style={styles.listCardSubtitle}>{form.questions?.length || 0} questions • {form.form_type}</Text>
      </View>
      {form.status === 'approved' ? (
        <TouchableOpacity 
          style={{ backgroundColor: '#10B981', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 6 }}
          onPress={(e) => { e.stopPropagation(); router.push(`/hr/publish-form?form_id=${form.form_id}`); }}
        >
          <Text style={{ color: '#fff', fontSize: 12, fontWeight: '600' }}>Publish</Text>
        </TouchableOpacity>
      ) : (
        <Ionicons name="chevron-forward" size={20} color={Colors.textDisabled} />
      )}
    </TouchableOpacity>
  );

  return (
    <ScrollView style={styles.tabContent} showsVerticalScrollIndicator={false}>
      {/* Quick Actions - RBAC filtered */}
      <View style={styles.quickActions}>
        {hasPermission('forms', 'add') && (
        <TouchableOpacity
          style={[styles.quickActionBtn, { backgroundColor: '#C04365' }]}
          onPress={() => router.push('/hr/create-form')}
          data-testid="hr-forms-create-btn"
        >
          <Ionicons name="add-circle-outline" size={20} color="#fff" />
          <Text style={styles.quickActionText}>Create Form</Text>
        </TouchableOpacity>
        )}
        {hasPermission('forms', 'view') && (
        <TouchableOpacity
          style={[styles.quickActionBtn, { backgroundColor: '#3B82F6' }]}
          onPress={() => router.push('/hr/forms')}
          data-testid="hr-forms-all-btn"
        >
          <Ionicons name="list-outline" size={20} color="#fff" />
          <Text style={styles.quickActionText}>All Forms</Text>
        </TouchableOpacity>
        )}
        {hasPermission('hr_forms', 'update') && (
        <TouchableOpacity
          style={[styles.quickActionBtn, { backgroundColor: '#0F766E' }]}
          onPress={() => router.push('/hr/form-routes')}
          testID="hr-forms-routes-btn"
        >
          <Ionicons name="git-branch-outline" size={20} color="#fff" />
          <Text style={styles.quickActionText}>Review Routes</Text>
        </TouchableOpacity>
        )}
      </View>

      {/* Summary Stats */}
      <View style={{ flexDirection: 'row', marginBottom: 16, gap: 8, flexWrap: 'wrap' }}>
        <View style={{ flex: 1, minWidth: 70, backgroundColor: '#F3F4F6', padding: 12, borderRadius: 8, alignItems: 'center' }}>
          <Text style={{ fontSize: 20, fontWeight: '700', color: '#6B7280' }}>{draftForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>Drafts</Text>
        </View>
        <View style={{ flex: 1, minWidth: 70, backgroundColor: '#FEF3C7', padding: 12, borderRadius: 8, alignItems: 'center' }}>
          <Text style={{ fontSize: 20, fontWeight: '700', color: '#F59E0B' }}>{pendingApprovalForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>Pending</Text>
        </View>
        <View style={{ flex: 1, minWidth: 70, backgroundColor: '#F1F8E9', padding: 12, borderRadius: 8, alignItems: 'center' }}>
          <Text style={{ fontSize: 20, fontWeight: '700', color: '#8BC34A' }}>{approvedForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>Approved</Text>
        </View>
        <View style={{ flex: 1, minWidth: 70, backgroundColor: '#D1FAE5', padding: 12, borderRadius: 8, alignItems: 'center' }}>
          <Text style={{ fontSize: 20, fontWeight: '700', color: '#10B981' }}>{publishedForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>Published</Text>
        </View>
      </View>

      {/* Draft Forms - Need to Submit for Approval first */}
      {draftForms.length > 0 && (
        <>
          <Text style={styles.sectionHeader}>Draft Forms (Submit for COO Approval)</Text>
          {draftForms.slice(0, 5).map((form: any) => renderFormCard(form))}
          {draftForms.length > 5 && (
            <TouchableOpacity onPress={() => router.push('/hr/forms?status=draft')} style={{ paddingVertical: 8, alignItems: 'center' }}>
              <Text style={{ color: Colors.primary, fontSize: 13 }}>View all {draftForms.length} drafts →</Text>
            </TouchableOpacity>
          )}
        </>
      )}

      {/* Pending Approval Forms */}
      {pendingApprovalForms.length > 0 && (
        <>
          <Text style={[styles.sectionHeader, { marginTop: 16 }]}>Awaiting COO Approval</Text>
          {pendingApprovalForms.slice(0, 5).map((form: any) => renderFormCard(form))}
        </>
      )}

      {/* Approved Forms - Ready to Publish */}
      {approvedForms.length > 0 && (
        <>
          <Text style={[styles.sectionHeader, { marginTop: 16, color: '#8BC34A' }]}>Approved (Ready to Publish)</Text>
          {approvedForms.slice(0, 5).map((form: any) => renderFormCard(form))}
        </>
      )}

      {/* Rejected Forms - Need Resubmission */}
      {rejectedForms.length > 0 && (
        <>
          <Text style={[styles.sectionHeader, { marginTop: 16, color: '#EF4444' }]}>Rejected (Review & Resubmit)</Text>
          {rejectedForms.slice(0, 3).map((form: any) => renderFormCard(form))}
        </>
      )}

      {/* Published Forms - Active */}
      <Text style={[styles.sectionHeader, { marginTop: 16 }]}>Published Forms ({publishedForms.length})</Text>
      {publishedForms.length === 0 ? (
        <View style={styles.emptyState}>
          <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No published forms yet</Text>
          <Text style={{ color: Colors.textSecondary, fontSize: 12, marginTop: 4 }}>Create a form and publish it to get started</Text>
        </View>
      ) : (
        publishedForms.slice(0, 5).map((form: any) => (
          <TouchableOpacity
            key={form.form_id}
            style={styles.listCard}
            onPress={() => router.push(`/review-form?form_id=${form.form_id}`)}
          >
            <View style={styles.listCardIcon}>
              <Ionicons name="checkmark-circle" size={20} color="#10B981" />
            </View>
            <View style={styles.listCardContent}>
              <Text style={styles.listCardTitle}>{form.title}</Text>
              <Text style={styles.listCardSubtitle} numberOfLines={2}>{form.description}</Text>
            </View>
            <View style={{ gap: 6 }}>
              <TouchableOpacity
                style={{ backgroundColor: '#10B981', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}
                onPress={(e) => { e.stopPropagation(); setProgressFor(form.form_id); }}
                testID={`hr-form-progress-${form.form_id}`}
              >
                <Text style={{ color: '#fff', fontSize: 11, fontWeight: '600' }}>Progress</Text>
              </TouchableOpacity>
              <TouchableOpacity 
                style={{ backgroundColor: '#3B82F6', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}
                onPress={(e) => { e.stopPropagation(); router.push(`/hr/form-responses?form_id=${form.form_id}`); }}
              >
                <Text style={{ color: '#fff', fontSize: 11, fontWeight: '600' }}>Responses</Text>
              </TouchableOpacity>
            </View>
          </TouchableOpacity>
        ))
      )}
      <FormProgressSheet formId={progressFor} canNudge={hasPermission('hr_forms', 'update')} onClose={() => setProgressFor(null)} />
      
      <View style={{ height: 40 }} />
    </ScrollView>
  );
};

// ==================== My Forms Content (for employees/managers/directors) ====================
const MyFormsContent: React.FC<{ router: any; userId?: string; userRole?: string; refreshKey?: number }> = ({ router, userId, userRole, refreshKey }) => {
  const [forms, setForms] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadMyForms = async () => {
      if (!userId || !userRole) {
        setLoading(false);
        return;
      }
      
      setLoading(true);
      setError(null);
      console.log(`[MyForms] Loading forms for userId=${userId}, role=${userRole}, refreshKey=${refreshKey}`);
      try {
        const response = await api.get(`/responses/my-forms?employee_id=${userId}&role=${userRole}`);
        console.log(`[MyForms] API returned ${response.data?.length || 0} items`);
        
        // Transform the data to flatten form details
        const transformedForms = (response.data || []).map((item: any) => {
          // Determine status based on has_responded and response_status
          let status = 'pending';
          if (item.has_responded) {
            status = item.response_status || 'submitted';
          }
          
          return {
            form_id: item.form?.form_id || item.assignment?.form_id,
            response_id: item.response_id,
            title: item.form?.title || 'Untitled Form',
            form_type: item.form?.form_type || 'assessment',
            status: status,
            end_date: item.assignment?.end_date,
            submitted_at: item.submitted_at,
            current_reviewer: item.current_reviewer,
          };
        });
        console.log(`[MyForms] Transformed forms:`, transformedForms.length, 'items');
        setForms(transformedForms);
      } catch (err: any) {
        console.error('[MyForms] Error loading my forms:', err);
        setError(err.message || 'Failed to load forms');
      } finally {
        setLoading(false);
      }
    };
    
    if (userId && userRole) {
      loadMyForms();
    } else {
      console.log(`[MyForms] No userId (${userId}) or userRole (${userRole}), skipping load`);
      setLoading(false);
    }
  }, [userId, userRole, refreshKey]);

  if (loading) {
    return (
      <View style={styles.tabContent}>
        <ActivityIndicator size="small" color={Colors.primary} />
      </View>
    );
  }

  const pendingForms = forms.filter(f => !f.status || f.status === 'pending' || f.status === 'assigned');
  const inProgressForms = forms.filter(f => f.status?.startsWith('pending_') && f.status !== 'pending');
  const completedForms = forms.filter(f => f.status === 'approved' || f.status === 'completed' || f.status === 'submitted');
  
  // Debug log
  console.log('MyForms loaded:', forms.length, 'total');
  console.log('Pending:', pendingForms.length, 'In Progress:', inProgressForms.length, 'Completed:', completedForms.length);

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'pending':
      case 'assigned':
        return '#F59E0B'; // Orange - needs action
      case 'pending_manager_review':
        return '#3B82F6'; // Blue - with manager
      case 'pending_director_review':
        return '#8B5CF6'; // Purple - with director
      case 'pending_coo_review':
        return '#EC4899'; // Pink - with COO
      case 'approved':
      case 'completed':
        return '#10B981'; // Green - done
      case 'submitted':
        return '#06B6D4'; // Cyan - submitted
      default:
        return Colors.textSecondary;
    }
  };

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'pending':
      case 'assigned':
        return 'Pending';
      case 'pending_manager_review':
        return 'With Manager';
      case 'pending_director_review':
        return 'With Director';
      case 'pending_coo_review':
        return 'With COO';
      case 'approved':
        return 'Approved';
      case 'completed':
        return 'Completed';
      case 'submitted':
        return 'Submitted';
      default:
        return status || 'Pending';
    }
  };

  const getButtonLabel = (status: string) => {
    switch (status) {
      case 'pending':
      case 'assigned':
        return 'Fill Form';
      case 'pending_manager_review':
      case 'pending_director_review':
      case 'pending_coo_review':
        return 'View Progress';
      case 'approved':
      case 'completed':
        return 'View Result';
      default:
        return 'View';
    }
  };

  const canFillForm = (status: string) => {
    return status === 'pending' || status === 'assigned' || !status;
  };

  return (
    <ScrollView style={styles.tabContent} showsVerticalScrollIndicator={false}>
      {/* Summary Stats */}
      <View style={{ flexDirection: 'row', gap: 8, marginBottom: 16 }}>
        <View style={{ flex: 1, backgroundColor: '#FEF3C7', padding: 14, borderRadius: 10, alignItems: 'center' }}>
          <Text style={{ fontSize: 22, fontWeight: '700', color: '#F59E0B' }}>{pendingForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>To Fill</Text>
        </View>
        <View style={{ flex: 1, backgroundColor: '#EDE9FE', padding: 14, borderRadius: 10, alignItems: 'center' }}>
          <Text style={{ fontSize: 22, fontWeight: '700', color: '#8B5CF6' }}>{inProgressForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>In Review</Text>
        </View>
        <View style={{ flex: 1, backgroundColor: '#D1FAE5', padding: 14, borderRadius: 10, alignItems: 'center' }}>
          <Text style={{ fontSize: 22, fontWeight: '700', color: '#10B981' }}>{completedForms.length}</Text>
          <Text style={{ fontSize: 11, color: Colors.textSecondary }}>Completed</Text>
        </View>
      </View>

      {/* Pending Forms - Need to Fill */}
      {pendingForms.length > 0 && (
        <>
          <Text style={styles.sectionHeader}>Forms to Fill ({pendingForms.length})</Text>
          {pendingForms.map((form: any, index: number) => (
            <TouchableOpacity
              key={form.form_id || index}
              style={styles.listCard}
              onPress={() => router.push(`/fill-form?form_id=${form.form_id}`)}
              data-testid={`pending-form-${form.form_id}`}
            >
              <View style={[styles.listCardIcon, { backgroundColor: getStatusColor(form.status) + '20' }]}>
                <Ionicons name="document-text" size={20} color={getStatusColor(form.status)} />
              </View>
              <View style={styles.listCardContent}>
                <Text style={styles.listCardTitle}>{form.title}</Text>
                <Text style={styles.listCardSubtitle}>
                  {form.form_type?.toUpperCase()} • {getStatusLabel(form.status)}
                </Text>
              </View>
              <TouchableOpacity 
                style={{ backgroundColor: getStatusColor(form.status), paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8 }}
                onPress={() => router.push(`/fill-form?form_id=${form.form_id}`)}
              >
                <Text style={{ color: '#fff', fontSize: 12, fontWeight: '600' }}>Fill Form</Text>
              </TouchableOpacity>
            </TouchableOpacity>
          ))}
        </>
      )}

      {/* In Progress Forms - Submitted, Under Review */}
      {inProgressForms.length > 0 && (
        <>
          <Text style={[styles.sectionHeader, { marginTop: 16 }]}>Under Review ({inProgressForms.length})</Text>
          {inProgressForms.map((form: any, index: number) => {
            // Determine progress step based on status
            const getProgressStep = (status: string) => {
              switch(status) {
                case 'pending_manager_review': return 1;
                case 'pending_director_review': return 2;
                case 'pending_coo_review': return 3;
                default: return 0;
              }
            };
            const progressStep = getProgressStep(form.status);
            
            return (
              <TouchableOpacity
                key={form.form_id || index}
                style={styles.listCard}
                onPress={() => router.push(`/fill-form?form_id=${form.form_id}`)}
                data-testid={`inprogress-form-${form.form_id}`}
              >
                <View style={[styles.listCardIcon, { backgroundColor: getStatusColor(form.status) + '20' }]}>
                  <Ionicons name="time" size={20} color={getStatusColor(form.status)} />
                </View>
                <View style={styles.listCardContent}>
                  <Text style={styles.listCardTitle}>{form.title}</Text>
                  <Text style={styles.listCardSubtitle}>
                    {form.form_type?.toUpperCase()}
                  </Text>
                  {/* Progress Indicator: Self → Manager → Director */}
                  <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 8, gap: 4 }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: '#10B981', justifyContent: 'center', alignItems: 'center' }}>
                        <Ionicons name="checkmark" size={10} color="#fff" />
                      </View>
                      <Text style={{ fontSize: 10, color: '#10B981', fontWeight: '600', marginLeft: 2 }}>Self</Text>
                    </View>
                    <View style={{ width: 12, height: 2, backgroundColor: progressStep >= 1 ? '#10B981' : '#E5E7EB' }} />
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: progressStep >= 2 ? '#10B981' : (progressStep === 1 ? '#F59E0B' : '#E5E7EB'), justifyContent: 'center', alignItems: 'center' }}>
                        <Text style={{ color: '#fff', fontSize: 10, fontWeight: '700' }}>{progressStep >= 2 ? '✓' : (progressStep === 1 ? '⏳' : '○')}</Text>
                      </View>
                      <Text style={{ fontSize: 10, color: progressStep >= 2 ? '#10B981' : (progressStep === 1 ? '#F59E0B' : '#9CA3AF'), fontWeight: '600', marginLeft: 2 }}>Manager</Text>
                    </View>
                    <View style={{ width: 12, height: 2, backgroundColor: progressStep >= 2 ? '#10B981' : '#E5E7EB' }} />
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: progressStep >= 3 ? '#10B981' : (progressStep === 2 ? '#8B5CF6' : '#E5E7EB'), justifyContent: 'center', alignItems: 'center' }}>
                        <Text style={{ color: '#fff', fontSize: 10, fontWeight: '700' }}>{progressStep >= 3 ? '✓' : (progressStep === 2 ? '⏳' : '○')}</Text>
                      </View>
                      <Text style={{ fontSize: 10, color: progressStep >= 3 ? '#10B981' : (progressStep === 2 ? '#8B5CF6' : '#9CA3AF'), fontWeight: '600', marginLeft: 2 }}>Director</Text>
                    </View>
                  </View>
                </View>
                <View style={{ backgroundColor: getStatusColor(form.status) + '20', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}>
                  <Text style={{ color: getStatusColor(form.status), fontSize: 11, fontWeight: '600' }}>View</Text>
                </View>
              </TouchableOpacity>
            );
          })}
        </>
      )}

      {/* Completed Forms */}
      {completedForms.length > 0 && (
        <>
          <Text style={[styles.sectionHeader, { marginTop: 16 }]}>Completed ({completedForms.length})</Text>
          {completedForms.map((form: any, index: number) => (
            <TouchableOpacity
              key={form.form_id || index}
              style={styles.listCard}
              onPress={() => router.push(`/fill-form?form_id=${form.form_id}`)}
              data-testid={`completed-form-${form.form_id}`}
            >
              <View style={[styles.listCardIcon, { backgroundColor: '#D1FAE5' }]}>
                <Ionicons name="checkmark-circle" size={20} color="#10B981" />
              </View>
              <View style={styles.listCardContent}>
                <Text style={styles.listCardTitle}>{form.title}</Text>
                <Text style={styles.listCardSubtitle}>
                  {form.form_type?.toUpperCase()}
                </Text>
                {/* Progress Indicator: All Complete */}
                <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 8, gap: 4 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: '#10B981', justifyContent: 'center', alignItems: 'center' }}>
                      <Ionicons name="checkmark" size={10} color="#fff" />
                    </View>
                    <Text style={{ fontSize: 10, color: '#10B981', fontWeight: '600', marginLeft: 2 }}>Self</Text>
                  </View>
                  <View style={{ width: 12, height: 2, backgroundColor: '#10B981' }} />
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: '#10B981', justifyContent: 'center', alignItems: 'center' }}>
                      <Ionicons name="checkmark" size={10} color="#fff" />
                    </View>
                    <Text style={{ fontSize: 10, color: '#10B981', fontWeight: '600', marginLeft: 2 }}>Manager</Text>
                  </View>
                  <View style={{ width: 12, height: 2, backgroundColor: '#10B981' }} />
                  <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                    <View style={{ width: 18, height: 18, borderRadius: 9, backgroundColor: '#10B981', justifyContent: 'center', alignItems: 'center' }}>
                      <Ionicons name="checkmark" size={10} color="#fff" />
                    </View>
                    <Text style={{ fontSize: 10, color: '#10B981', fontWeight: '600', marginLeft: 2 }}>Director</Text>
                  </View>
                </View>
              </View>
              <View style={{ backgroundColor: '#D1FAE5', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6 }}>
                <Text style={{ color: '#10B981', fontSize: 11, fontWeight: '600' }}>✓ Done</Text>
              </View>
            </TouchableOpacity>
          ))}
        </>
      )}

      {/* Empty State */}
      {forms.length === 0 && (
        <View style={styles.emptyState}>
          <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No forms assigned</Text>
          <Text style={{ color: Colors.textSecondary, fontSize: 12, marginTop: 4, textAlign: 'center' }}>
            Forms assigned to you will appear here
          </Text>
        </View>
      )}

      <View style={{ height: 40 }} />
    </ScrollView>
  );
};

// ==================== Team Reviews Content (for managers/directors to review their team's submissions) ====================
const TeamReviewsContent: React.FC<{ router: any; userId?: string; userRole?: string }> = ({ router, userId, userRole }) => {
  const [pendingReviews, setPendingReviews] = useState<any[]>([]);
  const [routeQueue, setRouteQueue] = useState<any[]>([]);  // pt.479 — routed forms waiting on me
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRouteQueue = async () => {
    if (!userId) return;
    try { const r = await api.get(`/responses/route-queue/${userId}`); setRouteQueue(r.data || []); } catch { setRouteQueue([]); }
  };

  useEffect(() => {
    const loadPendingReviews = async () => {
      if (!userId) {
        setLoading(false);
        return;
      }
      
      setLoading(true);
      setError(null);
      console.log(`[TeamReviews] Loading pending reviews for ${userId} (${userRole})`);
      
      try {
        const response = await api.get(`/responses/pending/${userId}`);
        console.log(`[TeamReviews] API returned ${response.data?.length || 0} pending reviews`);
        setPendingReviews(response.data || []);
        await loadRouteQueue();
      } catch (err: any) {
        console.error('[TeamReviews] Error loading pending reviews:', err);
        setError(err.message || 'Failed to load pending reviews');
      } finally {
        setLoading(false);
      }
    };
    
    loadPendingReviews();
  }, [userId, userRole]);

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'pending_manager_review': return '#F59E0B';
      case 'pending_director_review': return '#3B82F6';
      case 'pending_coo_review': return '#8B5CF6';
      case 'approved': return '#10B981';
      default: return '#6B7280';
    }
  };

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color={Colors.primary} />
        <Text style={styles.loadingText}>Loading pending reviews...</Text>
      </View>
    );
  }

  return (
    <ScrollView style={styles.tabContent} showsVerticalScrollIndicator={false}>
      {/* Summary Cards */}
      <View style={styles.summaryCards}>
        <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7' }]}>
          <Text style={[styles.summaryValue, { color: '#F59E0B' }]}>{pendingReviews.length + routeQueue.length}</Text>
          <Text style={styles.summaryLabel}>Pending Reviews</Text>
        </View>
      </View>

      <RouteApprovals items={routeQueue} actorId={userId || ''} onChanged={loadRouteQueue}
        onReview={(it) => router.push({ pathname: '/review-form', params: { responseId: it.response_id, formId: it.form?.form_id } })} />

      {/* Pending Reviews List */}
      {pendingReviews.length > 0 ? (
        <>
          <Text style={styles.sectionHeader}>Team Members Pending Your Review ({pendingReviews.length})</Text>
          {pendingReviews.map((item: any, index: number) => (
            <TouchableOpacity
              key={item.response_id || index}
              style={styles.listCard}
              onPress={() => router.push(`/review-form?response_id=${item.response_id}&form_id=${item.form?.form_id}`)}
              data-testid={`review-item-${item.response_id}`}
            >
              <View style={[styles.listCardIcon, { backgroundColor: getStatusColor('pending_manager_review') + '20' }]}>
                <Ionicons name="person-circle-outline" size={24} color={getStatusColor('pending_manager_review')} />
              </View>
              <View style={styles.listCardContent}>
                <Text style={styles.listCardTitle}>{item.employee?.name || 'Unknown Employee'}</Text>
                <Text style={styles.listCardSubtitle}>
                  {item.form?.title || 'Assessment Form'}
                </Text>
                <Text style={{ fontSize: 11, color: Colors.textSecondary, marginTop: 2 }}>
                  Score: {item.employee_response?.total_score || 0} • Submitted: {item.employee_response?.submitted_at ? (() => { const d = new Date(item.employee_response.submitted_at); return `${d.getDate().toString().padStart(2,'0')}/${(d.getMonth()+1).toString().padStart(2,'0')}/${d.getFullYear()}`; })() : 'N/A'}
                </Text>
              </View>
              <TouchableOpacity 
                style={{ backgroundColor: '#D98CA0', paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8 }}
                onPress={() => router.push(`/review-form?response_id=${item.response_id}&form_id=${item.form?.form_id}`)}
              >
                <Text style={{ color: '#fff', fontSize: 12, fontWeight: '600' }}>Review</Text>
              </TouchableOpacity>
            </TouchableOpacity>
          ))}
        </>
      ) : (
        <View style={styles.emptyState}>
          <Ionicons name="checkmark-done-circle-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No pending reviews</Text>
          <Text style={{ color: Colors.textSecondary, fontSize: 12, marginTop: 4, textAlign: 'center' }}>
            All team submissions have been reviewed
          </Text>
        </View>
      )}

      <View style={{ height: 40 }} />
    </ScrollView>
  );
};

// ==================== Appraisals Content ====================
const AppraisalsContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      {/* Quick Actions */}
      <View style={styles.quickActions}>
        <TouchableOpacity
          style={[styles.quickActionBtn, { backgroundColor: '#D98CA0' }]}
          onPress={() => router.push('/hr/annual-summary')}
        >
          <Ionicons name="ribbon-outline" size={20} color="#fff" />
          <Text style={styles.quickActionText}>Annual Reviews</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.quickActionBtn, { backgroundColor: '#FF9800' }]}
          onPress={() => router.push('/hr/quarterly-reviews')}
        >
          <Ionicons name="stats-chart-outline" size={20} color="#fff" />
          <Text style={styles.quickActionText}>Quarterly</Text>
        </TouchableOpacity>
      </View>

      {/* Info Cards */}
      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#fce7f3' }]}>
          <Ionicons name="ribbon" size={32} color="#D98CA0" />
        </View>
        <Text style={styles.featureTitle}>Annual Appraisals</Text>
        <Text style={styles.featureDescription}>
          Comprehensive annual performance reviews with promotions and increments.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#D98CA0' }]}
          onPress={() => router.push('/hr/annual-summary')}
        >
          <Ionicons name="arrow-forward" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>View Appraisals</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#ffedd5' }]}>
          <Ionicons name="stats-chart" size={32} color="#FF9800" />
        </View>
        <Text style={styles.featureTitle}>Quarterly Reviews</Text>
        <Text style={styles.featureDescription}>
          Regular quarterly performance check-ins and feedback sessions.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#FF9800' }]}
          onPress={() => router.push('/hr/quarterly-reviews')}
        >
          <Ionicons name="arrow-forward" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>View Reviews</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

// ==================== Branches Content ====================
const BranchesContent: React.FC<{ router: any }> = ({ router }) => {
  const [branches, setBranches] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadBranches();
  }, []);

  const loadBranches = async () => {
    try {
      const response = await api.get('/branches');
      setBranches(response.data || []);
    } catch (error) {
      console.error('Error loading branches:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <View style={styles.tabContent}>
        <ActivityIndicator size="small" color={Colors.primary} />
      </View>
    );
  }

  return (
    <View style={styles.tabContent}>
      <View style={styles.resultHeader}>
        <Text style={styles.resultCount}>{branches.length} branches</Text>
        <TouchableOpacity onPress={() => router.push('/hr/branches')}>
          <Text style={styles.viewAllLink}>Manage</Text>
        </TouchableOpacity>
      </View>

      {branches.map((branch: any) => (
        <TouchableOpacity
          key={branch.branch_id || branch.name}
          style={styles.departmentCard}
          onPress={() => router.push(`/hr/branches`)}
          data-testid={`branch-card-${branch.branch_id}`}
        >
          <View style={[styles.deptIcon, { backgroundColor: '#79554820' }]}>
            <Ionicons name="storefront-outline" size={22} color="#795548" />
          </View>
          <View style={styles.deptInfo}>
            <Text style={styles.deptName}>{branch.name}</Text>
            <Text style={styles.deptMeta}>{branch.location || branch.city || ''}</Text>
          </View>
          <View style={[styles.statusBadge, { backgroundColor: branch.is_active !== false ? '#d1fae5' : '#fee2e2' }]}>
            <Text style={[styles.statusText, { color: branch.is_active !== false ? '#059669' : '#dc2626' }]}>
              {branch.is_active !== false ? 'Active' : 'Inactive'}
            </Text>
          </View>
        </TouchableOpacity>
      ))}

      <TouchableOpacity
        style={styles.addDeptButton}
        onPress={() => router.push('/hr/branches')}
      >
        <Ionicons name="add-circle-outline" size={20} color={Colors.primary} />
        <Text style={styles.addDeptText}>Manage Branches</Text>
      </TouchableOpacity>
    </View>
  );
};

// ==================== Attendance Content (Links to Attendance Module) ====================
const AttendanceContent: React.FC = () => {
  const router = useRouter();
  const attendanceLinks = [
    { title: 'Attendance Dashboard', desc: 'View daily check-ins, check-outs & reports', icon: 'calendar-outline' as const, route: '/attendance' },
    { title: 'BioTime Management', desc: 'Hardware terminal sync & configuration', icon: 'hardware-chip-outline' as const, route: '/api/portal' },
    { title: 'Leave Management', desc: 'Leave requests, balances & approvals', icon: 'airplane-outline' as const, route: '/attendance' },
  ];

  return (
    <View style={styles.tabContent}>
      <Text style={{ fontSize: 16, fontWeight: '700', color: '#111', marginBottom: 16 }}>Attendance Management</Text>
      {attendanceLinks.map((link, idx) => (
        <TouchableOpacity
          key={idx}
          onPress={() => router.push(link.route as any)}
          style={{ flexDirection: 'row', alignItems: 'center', padding: 16, backgroundColor: '#fff', borderRadius: 12, marginBottom: 10, borderWidth: 1, borderColor: '#e2e8f0' }}
          data-testid={`attendance-link-${idx}`}
        >
          <View style={{ width: 44, height: 44, borderRadius: 10, backgroundColor: '#eff6ff', justifyContent: 'center', alignItems: 'center', marginRight: 14 }}>
            <Ionicons name={link.icon} size={22} color="#3B82F6" />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontSize: 15, fontWeight: '600', color: '#111' }}>{link.title}</Text>
            <Text style={{ fontSize: 12, color: '#888', marginTop: 2 }}>{link.desc}</Text>
          </View>
          <Ionicons name="chevron-forward" size={18} color="#ccc" />
        </TouchableOpacity>
      ))}
    </View>
  );
};

// Roles & Permissions Content - Navigate to the full page
const RolesPermissionsContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.sectionCard}>
        <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 16 }}>
          <View style={[styles.featureIcon, { backgroundColor: '#E8F5E9', width: 56, height: 56 }]}>
            <Ionicons name="shield-checkmark" size={28} color="#4CAF50" />
          </View>
          <View style={{ marginLeft: 14, flex: 1 }}>
            <Text style={{ fontSize: 18, fontWeight: '700', color: Colors.textPrimary }}>Roles & Permissions</Text>
            <Text style={{ fontSize: 13, color: Colors.textSecondary, marginTop: 2 }}>
              Control what each role can view, create, edit, or delete
            </Text>
          </View>
        </View>
        
        <View style={{ backgroundColor: Colors.background, borderRadius: 10, padding: 14, marginBottom: 16 }}>
          <Text style={{ fontSize: 13, fontWeight: '600', color: Colors.textPrimary, marginBottom: 8 }}>
            How Permissions Work:
          </Text>
          <View style={{ gap: 6 }}>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>
              • <Text style={{ fontWeight: '600' }}>View</Text> - Can see the module and its data
            </Text>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>
              • <Text style={{ fontWeight: '600' }}>Add</Text> - Can create new items
            </Text>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>
              • <Text style={{ fontWeight: '600' }}>Update</Text> - Can edit existing items
            </Text>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>
              • <Text style={{ fontWeight: '600' }}>Delete</Text> - Can remove items
            </Text>
            <Text style={{ fontSize: 12, color: Colors.textSecondary }}>
              • <Text style={{ fontWeight: '600' }}>Publish/Approve</Text> - Can publish forms or approve requests
            </Text>
          </View>
        </View>

        <TouchableOpacity 
          style={{
            backgroundColor: Colors.primary,
            paddingVertical: 14,
            borderRadius: 10,
            alignItems: 'center',
          }}
          onPress={() => router.push('/admin/roles-permissions')}
        >
          <Text style={{ color: '#fff', fontSize: 15, fontWeight: '600' }}>
            Open Permissions Matrix
          </Text>
        </TouchableOpacity>
        
        <Text style={{ fontSize: 11, color: Colors.textSecondary, textAlign: 'center', marginTop: 12 }}>
          Changes are enforced in both frontend (UI visibility) and backend (API calls)
        </Text>
      </View>
    </View>
  );
};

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
  addButton: {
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
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  tabContainer: {
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tabScroll: {
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  tab: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.background,
    marginRight: 8,
    gap: 6,
  },
  tabActive: {
    backgroundColor: Colors.primary,
  },
  tabText: {
    fontSize: 13,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  tabTextActive: {
    color: '#fff',
  },
  content: {
    flex: 1,
  },
  tabContent: {
    padding: 16,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 24,
  },
  statCard: {
    flex: 1,
    minWidth: '45%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statValue: {
    fontSize: 24,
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
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  actionsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  actionCard: {
    width: '47%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  actionIcon: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  actionLabel: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  filterScroll: {
    marginBottom: 12,
  },
  filterChip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  filterChipActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterChipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  filterChipTextActive: {
    color: '#fff',
    fontWeight: '600',
  },
  resultHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  resultCount: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  viewAllLink: {
    fontSize: 13,
    color: Colors.primary,
    fontWeight: '500',
  },
  employeeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeAvatar: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  employeeInitials: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  employeeInfo: {
    flex: 1,
  },
  employeeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeRole: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeId: {
    fontSize: 11,
    color: Colors.textDisabled,
    marginTop: 1,
  },
  viewMoreButton: {
    alignItems: 'center',
    paddingVertical: 12,
    marginTop: 8,
  },
  viewMoreText: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
  departmentCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  deptIcon: {
    width: 44,
    height: 44,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  deptInfo: {
    flex: 1,
  },
  deptName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  deptMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  addDeptButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    gap: 8,
    marginTop: 8,
  },
  addDeptText: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
  designationGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 16,
  },
  designationChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  designationText: {
    fontSize: 13,
    color: Colors.textPrimary,
  },
  featureCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    alignItems: 'center',
  },
  featureIcon: {
    width: 64,
    height: 64,
    borderRadius: 32,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  featureTitle: {
    fontSize: 17,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  featureDescription: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 16,
  },
  featureButton: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 10,
    gap: 8,
  },
  featureButtonText: {
    fontSize: 15,
    fontWeight: '600',
    color: '#fff',
  },
  // Forms & Appraisals styles
  quickActions: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 20,
  },
  quickActionBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    borderRadius: 12,
    gap: 8,
  },
  quickActionText: {
    fontSize: 14,
    fontWeight: '600',
    color: '#fff',
  },
  listCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  listCardIcon: {
    width: 40,
    height: 40,
    borderRadius: 10,
    backgroundColor: `${Colors.primary}15`,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  listCardContent: {
    flex: 1,
  },
  listCardTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  listCardSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  // Coming Soon styles
  comingSoonCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 30,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  comingSoonTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginTop: 16,
    marginBottom: 8,
  },
  comingSoonText: {
    fontSize: 14,
    color: Colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: 16,
  },
  comingSoonBadge: {
    backgroundColor: '#FF9800',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
  },
  comingSoonBadgeText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#fff',
  },
  // Assessment Status styles
  assessmentStats: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 20,
  },
  assessmentItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  assessmentDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginRight: 12,
  },
  assessmentLabel: {
    flex: 1,
    fontSize: 14,
    color: Colors.textPrimary,
  },
  assessmentValue: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  // Employees by Role styles
  roleList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 20,
  },
  roleItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  roleBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
    minWidth: 80,
  },
  roleBadgeText: {
    fontSize: 10,
    fontWeight: '700',
    color: '#fff',
    textAlign: 'center',
  },
  roleBar: {
    flex: 1,
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    marginHorizontal: 10,
    overflow: 'hidden',
  },
  roleBarFill: {
    height: '100%',
    borderRadius: 4,
  },
  roleCount: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    minWidth: 30,
    textAlign: 'right',
  },
});
