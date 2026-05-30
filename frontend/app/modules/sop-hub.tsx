import React, { useEffect, useState, useMemo } from 'react';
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
import { BackButton } from '../../components/BackButton';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api, sopAPI } from '../../services/api';

// Sub-tabs for SOP Hub with sub-module RBAC mapping.
// v213.89 — "Search" replaces "Library" as the primary discovery surface.
// Library is kept as a secondary tab so legacy browse still works.
const SOP_TABS = [
  { key: 'daily-tasks', label: 'Daily Tasks', icon: 'checkbox-outline', rbacModule: 'sop_daily', rbacAction: 'view' },
  { key: 'search',     label: '🔍 Search',  icon: 'search-outline',   rbacModule: 'sop_library', rbacAction: 'view' },
  { key: 'my-sops',    label: 'My SOPs',    icon: 'list-outline',     rbacModule: 'sop_library', rbacAction: 'view' },
  { key: 'library',    label: 'Library',    icon: 'library-outline',  rbacModule: 'sop_library', rbacAction: 'view' },
  { key: 'ai-generator', label: 'AI Generator', icon: 'sparkles-outline', rbacModule: 'sop_generate', rbacAction: 'view' },
  { key: 'assignments', label: 'Assignments', icon: 'git-branch-outline', rbacModule: 'sop', rbacAction: 'add' },
  { key: 'by-role', label: 'By Role', icon: 'people-outline', rbacModule: 'sop', rbacAction: 'add' },
];

interface SOP {
  sop_code: string;
  title: string;
  category: string;
  status: string;
  description: string;
  steps: any[];
  roles_applicable: string[];
}

// Director+ / SuperAdmin roles allowed to see the full-browse "Library" tab.
// Regular employees & managers use Search (search-first + browse-by-department).
const SOP_LIBRARY_ROLES = new Set([
  'superadmin', 'chairman', 'coo', 'cfo', 'ceo',
  'director', 'regional_head', 'national_head', 'zonal_head', 'regional_director',
]);

export default function SOPHubPage() {
  const router = useRouter();
  const { user, isLoading: authLoading, hasPermission, setPermissions, permissions } = useAuthStore();
  const [activeTab, setActiveTab] = useState('daily-tasks');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [mySops, setMySops] = useState<SOP[]>([]);
  const [completionStatus, setCompletionStatus] = useState<any>(null);
  const [dailyTaskStats, setDailyTaskStats] = useState<any>(null);
  const [permissionsLoaded, setPermissionsLoaded] = useState(false);

  // Filter tabs by sub-module RBAC permissions - use useMemo to recalculate when permissions change
  const visibleTabs = useMemo(() => {
    // Check permissions directly instead of using hasPermission function
    const checkPermission = (module: string, action: string) => {
      if (!user) return false;
      if (user.role === 'superadmin') return true;
      const modulePerms = permissions[module] || [];
      return modulePerms.includes(action);
    };
    
    return SOP_TABS.filter(t => {
      if (!checkPermission(t.rbacModule, t.rbacAction)) return false;
      // v213.92 — "Library" (full browse) is Director+ / SuperAdmin only.
      // Employees & managers discover SOPs via Search (search + browse-by-dept).
      if (t.key === 'library' && !SOP_LIBRARY_ROLES.has((user?.role || '').toLowerCase())) {
        return false;
      }
      return true;
    });
  }, [permissions, user?.role, user]);

  // Redirect to login if not authenticated after loading completes
  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  // Load permissions if not already loaded
  useEffect(() => {
    const loadPermissions = async () => {
      if (user?.employee_id && Object.keys(permissions).length === 0 && !permissionsLoaded) {
        try {
          const rbacRes = await api.get(`/user-rbac/${user.employee_id}`);
          if (rbacRes.data?.effective_permissions) {
            setPermissions(rbacRes.data.effective_permissions);
          }
        } catch (e) {
          console.log('Could not fetch RBAC permissions:', e);
        }
        setPermissionsLoaded(true);
      }
    };
    loadPermissions();
  }, [user?.employee_id, permissions, permissionsLoaded]);

  useEffect(() => {
    if (!authLoading && user?.employee_id) {
      loadData();
    }
  }, [authLoading, user?.employee_id]);

  const loadData = async () => {
    if (!user?.employee_id) {
      setLoading(false);
      return;
    }
    
    try {
      const [allSopsRes, completionRes, tasksRes] = await Promise.all([
        sopAPI.getAll(),
        api.get(`/sops/completion-status/${user.employee_id}`),
        api.get(`/tasks/unified/${user.employee_id}`),
      ]);
      setSOPs(allSopsRes.data || []);
      setCompletionStatus(completionRes.data);
      setDailyTaskStats(tasksRes.data?.stats || null);
      
      // Filter SOPs applicable to this user
      const userRole = user?.role || 'employee';
      const applicable = (allSopsRes.data || []).filter((sop: SOP) => 
        sop.status === 'active' && 
        (sop.roles_applicable?.includes(userRole) || sop.roles_applicable?.includes('all'))
      );
      setMySops(applicable);
    } catch (error) {
      console.error('Error loading SOPs:', error);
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
      case 'daily-tasks':
        return <DailyTasksContent stats={dailyTaskStats} router={router} employeeId={user?.employee_id} />;
      case 'my-sops':
        return <MySOPsContent sops={mySops} completion={completionStatus} router={router} />;
      case 'library':
        return <SOPLibraryContent sops={sops} router={router} />;
      case 'ai-generator':
        return <AIGeneratorContent router={router} />;
      case 'assignments':
        return <AssignmentsContent router={router} />;
      case 'by-role':
        return <ByRoleContent router={router} />;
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
          <Text style={styles.loadingText}>{authLoading ? 'Authenticating...' : 'Loading SOP Hub...'}</Text>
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
        <BackButton />
        <Text style={styles.headerTitle}>SOP Compliance</Text>
        <View style={{ width: 40 }} />
      </View>

      {/* Sub-tabs */}
      <View style={styles.tabContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabScroll}>
          {visibleTabs.map((tab) => (
            <TouchableOpacity
              key={tab.key}
              style={[styles.tab, activeTab === tab.key && styles.tabActive]}
              onPress={() => {
                // v213.89 — Search tab navigates to the dedicated KB page
                // (search-first UX with role-cascaded visibility).
                if (tab.key === 'search') {
                  router.push('/sop-kb' as any);
                  return;
                }
                setActiveTab(tab.key);
              }}
              data-testid={`tab-${tab.key}`}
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

// ==================== Daily Tasks Tab ====================
const DailyTasksContent: React.FC<{ stats: any; router: any; employeeId?: string }> = ({ stats, router, employeeId }) => {
  const [tasks, setTasks] = useState<any[]>([]);
  const [loadingTasks, setLoadingTasks] = useState(true);

  useEffect(() => {
    if (employeeId) {
      loadTasks();
    }
  }, [employeeId]);

  const loadTasks = async () => {
    try {
      const response = await api.get(`/tasks/unified/${employeeId}`);
      setTasks(response.data?.tasks || []);
    } catch (error) {
      console.error('Error loading tasks:', error);
    } finally {
      setLoadingTasks(false);
    }
  };

  const completeTask = async (taskId: string, taskType: string) => {
    try {
      if (taskType === 'sop') {
        await api.post('/sops/daily-task/complete', { task_id: taskId, employee_id: employeeId });
      } else {
        await api.post(`/tasks/${taskId}/complete`, { employee_id: employeeId });
      }
      loadTasks();
    } catch (error) {
      console.error('Error completing task:', error);
    }
  };

  const percentage = stats?.percentage || 0;
  const completed = stats?.completed || 0;
  const pending = stats?.pending || 0;
  const total = stats?.total || 0;

  return (
    <View style={styles.tabContent}>
      {/* Progress Summary Card */}
      <View style={styles.dailyTasksWidget}>
        <View style={styles.dailyTasksHeader}>
          <View style={[
            styles.dailyTasksCircle,
            percentage === 100 && styles.dailyTasksCircleComplete
          ]}>
            <Text style={[
              styles.dailyTasksPercent,
              percentage === 100 && styles.dailyTasksPercentComplete
            ]}>
              {percentage}%
            </Text>
          </View>
          <View style={styles.dailyTasksStats}>
            <View style={styles.dailyTasksStatRow}>
              <Ionicons name="checkmark-circle" size={18} color={Colors.success} />
              <Text style={styles.dailyTasksStatValue}>{completed}</Text>
              <Text style={styles.dailyTasksStatLabel}>done</Text>
            </View>
            <View style={styles.dailyTasksStatRow}>
              <Ionicons name="time-outline" size={18} color={Colors.warning} />
              <Text style={styles.dailyTasksStatValue}>{pending}</Text>
              <Text style={styles.dailyTasksStatLabel}>pending</Text>
            </View>
          </View>
        </View>

        {/* Progress Bar */}
        <View style={styles.dailyTasksProgressBar}>
          <View 
            style={[
              styles.dailyTasksProgressFill, 
              { 
                width: `${percentage}%`,
                backgroundColor: percentage === 100 ? Colors.success : Colors.primary
              }
            ]} 
          />
        </View>

        {/* Complete Banner */}
        {percentage === 100 && total > 0 && (
          <View style={styles.dailyTasksCompleteBanner}>
            <Ionicons name="trophy" size={16} color="#FFD700" />
            <Text style={styles.dailyTasksCompleteText}>All tasks completed!</Text>
          </View>
        )}
      </View>

      {/* Task List */}
      <View style={styles.sectionHeader}>
        <Ionicons name="list-outline" size={20} color={Colors.primary} />
        <Text style={styles.sectionTitle}>Today's Checklist</Text>
      </View>

      {loadingTasks ? (
        <ActivityIndicator size="small" color={Colors.primary} style={{ marginTop: 20 }} />
      ) : tasks.length === 0 ? (
        <View style={styles.emptyState}>
          <Ionicons name="checkbox-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No tasks for today</Text>
        </View>
      ) : (
        tasks.map((task: any, index: number) => (
          <TouchableOpacity
            key={task.id || index}
            style={[styles.taskCard, task.completed && styles.taskCardCompleted]}
            onPress={() => !task.completed && completeTask(task.id, task.type)}
            disabled={task.completed}
          >
            <View style={styles.taskCheckbox}>
              {task.completed ? (
                <Ionicons name="checkmark-circle" size={24} color={Colors.success} />
              ) : (
                <Ionicons name="ellipse-outline" size={24} color={Colors.border} />
              )}
            </View>
            <View style={styles.taskContent}>
              <Text style={[styles.taskTitle, task.completed && styles.taskTitleCompleted]}>
                {task.title}
              </Text>
              {task.sop_code && (
                <Text style={styles.taskMeta}>SOP: {task.sop_code}</Text>
              )}
              {task.completed_at && (
                <Text style={styles.taskCompletedTime}>
                  Completed at {new Date(task.completed_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </Text>
              )}
            </View>
            {task.type === 'manual' && (
              <View style={styles.taskTypeBadge}>
                <Text style={styles.taskTypeBadgeText}>Assigned</Text>
              </View>
            )}
          </TouchableOpacity>
        ))
      )}
    </View>
  );
};

// ==================== My SOPs Tab ====================
const MySOPsContent: React.FC<{ sops: SOP[]; completion: any; router: any }> = ({ sops, completion, router }) => {
  return (
    <View style={styles.tabContent}>
      {/* Completion Summary */}
      {completion && (
        <View style={styles.summaryCard}>
          <View style={styles.summaryRow}>
            <View style={styles.summaryCircle}>
              <Text style={styles.summaryPercent}>{completion.completion_percentage || 0}%</Text>
            </View>
            <View style={styles.summaryDetails}>
              <Text style={styles.summaryLabel}>SOP Compliance</Text>
              <Text style={styles.summaryValue}>
                {completion.total_acknowledged || 0} of {completion.total_applicable || 0} completed
              </Text>
              <Text style={styles.summaryPending}>{completion.pending || 0} pending</Text>
            </View>
          </View>
        </View>
      )}

      {/* Daily Checklist */}
      <View style={styles.sectionHeader}>
        <Ionicons name="checkbox-outline" size={20} color={Colors.primary} />
        <Text style={styles.sectionTitle}>My Assigned SOPs</Text>
      </View>

      {sops.length === 0 ? (
        <View style={styles.emptyState}>
          <Ionicons name="document-outline" size={48} color={Colors.textDisabled} />
          <Text style={styles.emptyText}>No SOPs assigned to you</Text>
        </View>
      ) : (
        sops.map((sop) => (
          <TouchableOpacity
            key={sop.sop_code}
            style={styles.sopCard}
            onPress={() => router.push(`/sop/${sop.sop_code}`)}
          >
            <View style={styles.sopCardHeader}>
              <Text style={styles.sopCode}>{String(sop.sop_code || '')}</Text>
              <View style={[styles.statusBadge, { backgroundColor: '#d1fae5' }]}>
                <Text style={[styles.statusText, { color: '#059669' }]}>Active</Text>
              </View>
            </View>
            <Text style={styles.sopTitle}>{String(sop.title || '')}</Text>
            <Text style={styles.sopDescription} numberOfLines={2}>{String(sop.description || '')}</Text>
            <View style={styles.sopMeta}>
              <Ionicons name="list-outline" size={14} color={Colors.textSecondary} />
              <Text style={styles.sopMetaText}>{sop.steps?.length || 0} steps</Text>
            </View>
          </TouchableOpacity>
        ))
      )}
    </View>
  );
};

// ==================== Library Tab ====================
const SOPLibraryContent: React.FC<{ sops: SOP[]; router: any }> = ({ sops, router }) => {
  const [filter, setFilter] = useState('all');
  const categories = ['all', 'store_operations', 'sales', 'inventory', 'security', 'finance', 'hr'];
  
  const filteredSops = filter === 'all' ? sops : sops.filter(s => s.category === filter);

  const formatCategory = (cat: string) => {
    if (cat === 'all') return 'All';
    return cat.split('_').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
  };

  return (
    <View style={styles.tabContent}>
      {/* Category Filter */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
        {categories.map((cat) => (
          <TouchableOpacity
            key={cat}
            style={[styles.filterChip, filter === cat && styles.filterChipActive]}
            onPress={() => setFilter(cat)}
          >
            <Text style={[styles.filterChipText, filter === cat && styles.filterChipTextActive]}>
              {formatCategory(cat)}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <Text style={styles.resultCount}>{filteredSops.length} SOPs found</Text>

      {filteredSops.map((sop) => (
        <TouchableOpacity
          key={sop.sop_code}
          style={styles.sopCard}
          onPress={() => router.push(`/sop/${sop.sop_code}`)}
        >
          <View style={styles.sopCardHeader}>
            <Text style={styles.sopCode}>{String(sop.sop_code || '')}</Text>
            <View style={[
              styles.statusBadge, 
              { backgroundColor: sop.status === 'active' ? '#d1fae5' : '#fef3c7' }
            ]}>
              <Text style={[
                styles.statusText, 
                { color: sop.status === 'active' ? '#059669' : '#d97706' }
              ]}>
                {String(sop.status || 'draft')}
              </Text>
            </View>
          </View>
          <Text style={styles.sopTitle}>{String(sop.title || '')}</Text>
          <Text style={styles.sopDescription} numberOfLines={2}>{String(sop.description || '')}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
};

// ==================== AI Generator Tab ====================
const AIGeneratorContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.featureCard}>
        <View style={styles.featureIcon}>
          <Ionicons name="sparkles" size={32} color="#8B5CF6" />
        </View>
        <Text style={styles.featureTitle}>AI SOP Generator</Text>
        <Text style={styles.featureDescription}>
          Upload a PDF document containing your procedure, and our AI will automatically structure it into a standardized SOP format.
        </Text>
        <TouchableOpacity
          style={styles.featureButton}
          onPress={() => router.push('/hr/sop-from-pdf')}
        >
          <Ionicons name="cloud-upload-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Upload PDF</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#fef3c7' }]}>
          <Ionicons name="create-outline" size={32} color="#d97706" />
        </View>
        <Text style={styles.featureTitle}>Create Manually</Text>
        <Text style={styles.featureDescription}>
          Create a new SOP from scratch with our step-by-step form builder.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#d97706' }]}
          onPress={() => router.push('/hr/sop-edit')}
        >
          <Ionicons name="add-circle-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Create SOP</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

// ==================== Assignments Tab ====================
const AssignmentsContent: React.FC<{ router: any }> = ({ router }) => {
  return (
    <View style={styles.tabContent}>
      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#e0e7ff' }]}>
          <Ionicons name="grid-outline" size={32} color="#6366F1" />
        </View>
        <Text style={styles.featureTitle}>Assignment Matrix</Text>
        <Text style={styles.featureDescription}>
          Assign SOPs to specific designations (e.g., Store Manager, Guest Relations Executive) or individual employees.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#6366F1' }]}
          onPress={() => router.push('/hr/sop-designation-matrix')}
        >
          <Ionicons name="apps-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Open Matrix</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.featureCard}>
        <View style={[styles.featureIcon, { backgroundColor: '#dbeafe' }]}>
          <Ionicons name="people-outline" size={32} color="#3B82F6" />
        </View>
        <Text style={styles.featureTitle}>Role Matrix</Text>
        <Text style={styles.featureDescription}>
          Bulk assign SOPs to roles (Employee, Manager, Director, etc.) across the organization.
        </Text>
        <TouchableOpacity
          style={[styles.featureButton, { backgroundColor: '#3B82F6' }]}
          onPress={() => router.push('/hr/sop-roles-matrix')}
        >
          <Ionicons name="checkbox-outline" size={20} color="#fff" />
          <Text style={styles.featureButtonText}>Role Matrix</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
};

// ==================== By Role Tab ====================
const ByRoleContent: React.FC<{ router: any }> = ({ router }) => {
  const roles = [
    { key: 'employee', label: 'Employee', icon: 'person-outline', color: '#10b981' },
    { key: 'manager', label: 'Manager', icon: 'briefcase-outline', color: '#3B82F6' },
    { key: 'director', label: 'Director', icon: 'business-outline', color: '#8B5CF6' },
    { key: 'hr', label: 'HR', icon: 'people-outline', color: '#C04365' },
    { key: 'coo', label: 'COO', icon: 'ribbon-outline', color: '#D4AF37' },
    { key: 'chairman', label: 'Chairman', icon: 'diamond-outline', color: '#6B7280' },
  ];

  return (
    <View style={styles.tabContent}>
      <Text style={styles.sectionTitle}>View SOPs by Role</Text>
      <Text style={styles.sectionSubtitle}>Tap a role to see all SOPs assigned to it</Text>
      
      <View style={styles.roleGrid}>
        {roles.map((role) => (
          <TouchableOpacity
            key={role.key}
            style={styles.roleCard}
            onPress={() => router.push(`/hr/sop-by-role?role=${role.key}`)}
          >
            <View style={[styles.roleIcon, { backgroundColor: `${role.color}20` }]}>
              <Ionicons name={role.icon as any} size={24} color={role.color} />
            </View>
            <Text style={styles.roleLabel}>{role.label}</Text>
            <Ionicons name="chevron-forward" size={16} color={Colors.textSecondary} />
          </TouchableOpacity>
        ))}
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
  summaryCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  summaryCircle: {
    width: 70,
    height: 70,
    borderRadius: 35,
    borderWidth: 4,
    borderColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  summaryPercent: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.primary,
  },
  summaryDetails: {
    marginLeft: 16,
    flex: 1,
  },
  summaryLabel: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  summaryValue: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  summaryPending: {
    fontSize: 13,
    color: '#d97706',
    marginTop: 2,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  sectionSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: -8,
    marginBottom: 16,
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 12,
  },
  sopCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopCardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },
  sopCode: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  sopTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  sopDescription: {
    fontSize: 13,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  sopMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
    gap: 4,
  },
  sopMetaText: {
    fontSize: 12,
    color: Colors.textSecondary,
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
  resultCount: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginBottom: 12,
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
    backgroundColor: '#ede9fe',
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
    backgroundColor: '#8B5CF6',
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
  roleGrid: {
    gap: 10,
  },
  roleCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  roleIcon: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 12,
  },
  roleLabel: {
    flex: 1,
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  // Daily Tasks Styles
  dailyTasksWidget: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  dailyTasksHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
  },
  dailyTasksCircle: {
    width: 80,
    height: 80,
    borderRadius: 40,
    borderWidth: 4,
    borderColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dailyTasksCircleComplete: {
    borderColor: Colors.success,
    backgroundColor: '#d1fae520',
  },
  dailyTasksPercent: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.primary,
  },
  dailyTasksPercentComplete: {
    color: Colors.success,
  },
  dailyTasksStats: {
    flex: 1,
    gap: 8,
  },
  dailyTasksStatRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  dailyTasksStatValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  dailyTasksStatLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  dailyTasksProgressBar: {
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    marginTop: 16,
    overflow: 'hidden',
  },
  dailyTasksProgressFill: {
    height: '100%',
    borderRadius: 4,
  },
  dailyTasksCompleteBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 12,
    gap: 8,
  },
  dailyTasksCompleteText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.success,
  },
  // Task Card Styles
  taskCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  taskCardCompleted: {
    backgroundColor: '#f0fdf4',
    borderColor: '#bbf7d0',
  },
  taskCheckbox: {
    marginRight: 12,
    marginTop: 2,
  },
  taskContent: {
    flex: 1,
  },
  taskTitle: {
    fontSize: 15,
    fontWeight: '500',
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  taskTitleCompleted: {
    textDecorationLine: 'line-through',
    color: Colors.textSecondary,
  },
  taskMeta: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  taskCompletedTime: {
    fontSize: 11,
    color: Colors.success,
    marginTop: 4,
  },
  taskTypeBadge: {
    backgroundColor: '#e0e7ff',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  taskTypeBadgeText: {
    fontSize: 10,
    fontWeight: '600',
    color: '#4f46e5',
  },
});
