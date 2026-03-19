import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';

// Sub-tabs for HR Hub
const HR_TABS = [
  { key: 'overview', label: 'Overview', icon: 'grid-outline' },
  { key: 'employees', label: 'Employees', icon: 'people-outline' },
  { key: 'departments', label: 'Departments', icon: 'business-outline' },
  { key: 'designations', label: 'Designations', icon: 'briefcase-outline' },
  { key: 'targets', label: 'Targets', icon: 'flag-outline' },
];

interface DashboardData {
  total_employees: number;
  total_branches: number;
  total_departments: number;
  active_forms: number;
  pending_appraisals: number;
}

export default function HRHubPage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuthStore();
  const [activeTab, setActiveTab] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null);
  const [employees, setEmployees] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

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
      setDashboardData(dashRes.data);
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
        return <OverviewContent data={dashboardData} router={router} />;
      case 'employees':
        return <EmployeesContent employees={employees} router={router} />;
      case 'departments':
        return <DepartmentsContent departments={departments} router={router} />;
      case 'designations':
        return <DesignationsContent router={router} />;
      case 'targets':
        return <TargetsContent router={router} />;
      default:
        return null;
    }
  };

  // Show loading while auth is being hydrated
  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container}>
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

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>HR & Team</Text>
        <TouchableOpacity onPress={() => router.push('/hr/create-user')} style={styles.addButton}>
          <Ionicons name="person-add-outline" size={22} color={Colors.primary} />
        </TouchableOpacity>
      </View>

      {/* Sub-tabs */}
      <View style={styles.tabContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabScroll}>
          {HR_TABS.map((tab) => (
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
const OverviewContent: React.FC<{ data: DashboardData | null; router: any }> = ({ data, router }) => {
  const stats = [
    { label: 'Total Employees', value: data?.total_employees || 0, icon: 'people', color: '#C04365' },
    { label: 'Branches', value: data?.total_branches || 0, icon: 'business', color: '#795548' },
    { label: 'Departments', value: data?.total_departments || 0, icon: 'grid', color: '#3F51B5' },
    { label: 'Active Forms', value: data?.active_forms || 0, icon: 'document-text', color: '#4CAF50' },
  ];

  const quickActions = [
    { label: 'Add Employee', icon: 'person-add-outline', route: '/hr/create-user', color: '#10b981' },
    { label: 'Manage Users', icon: 'people-outline', route: '/hr/users', color: '#C04365' },
    { label: 'Organization Chart', icon: 'git-network-outline', route: '/hr/org-chart', color: '#8B5CF6' },
    { label: 'Bulk Import', icon: 'cloud-upload-outline', route: '/hr/import-users', color: '#3B82F6' },
  ];

  return (
    <View style={styles.tabContent}>
      {/* Stats Grid */}
      <View style={styles.statsGrid}>
        {stats.map((stat, index) => (
          <View key={index} style={styles.statCard}>
            <Ionicons name={stat.icon as any} size={24} color={stat.color} />
            <Text style={styles.statValue}>{stat.value}</Text>
            <Text style={styles.statLabel}>{stat.label}</Text>
          </View>
        ))}
      </View>

      {/* Quick Actions */}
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
          </TouchableOpacity>
        ))}
      </View>
    </View>
  );
};

// ==================== Employees Tab ====================
const EmployeesContent: React.FC<{ employees: any[]; router: any }> = ({ employees, router }) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  
  const roles = ['all', 'employee', 'manager', 'director', 'hr', 'coo'];
  
  const filteredEmployees = employees.filter(emp => {
    const matchesSearch = searchQuery === '' || 
      emp.name?.toLowerCase().includes(searchQuery.toLowerCase()) ||
      emp.employee_id?.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesRole = roleFilter === 'all' || emp.role === roleFilter;
    return matchesSearch && matchesRole;
  });

  return (
    <View style={styles.tabContent}>
      {/* Role Filter */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
        {roles.map((role) => (
          <TouchableOpacity
            key={role}
            style={[styles.filterChip, roleFilter === role && styles.filterChipActive]}
            onPress={() => setRoleFilter(role)}
          >
            <Text style={[styles.filterChipText, roleFilter === role && styles.filterChipTextActive]}>
              {role === 'all' ? 'All' : role.charAt(0).toUpperCase() + role.slice(1)}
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
            <Text style={styles.employeeName}>{emp.name}</Text>
            <Text style={styles.employeeRole}>{emp.designation || emp.role}</Text>
            <Text style={styles.employeeId}>{emp.employee_id}</Text>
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
});
