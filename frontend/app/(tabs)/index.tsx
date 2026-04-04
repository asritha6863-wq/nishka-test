import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Dimensions,
  Image,
  Platform,
  Modal,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { LinearGradient } from 'expo-linear-gradient';
import { useAuthStore } from '../../store/authStore';
import { useNotificationStore } from '../../store/notificationStore';
import { api, notificationsAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import { BarChart, PieChart } from 'react-native-gifted-charts';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

const screenWidth = Dimensions.get('window').width;
const isLargeScreen = screenWidth > 768;

const PRIORITY_COLORS: Record<string, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#EAB308',
  low: '#3B82F6',
};

// Module definitions for the Nishka One platform dashboard
// Reorganized: SOP Platform contains SOPs, HR & Team contains Forms/Attendance/Appraisals
const PLATFORM_MODULES = [
  { 
    key: 'sop', 
    icon: 'document-text-outline', 
    title: 'SOP Platform', 
    description: 'SOPs, compliance tracking & checklists',
    color: '#3F51B5', 
    bgGradient: ['#3F51B5', '#7986CB'],
    route: '/modules/sop-hub', 
    roles: ['all'],
    priority: 1
  },
  { 
    key: 'hrms', 
    icon: 'people-outline', 
    title: 'HR & Team', 
    description: 'Forms, reviews, attendance & employees',
    color: '#C04365', 
    bgGradient: ['#C04365', '#D98CA0'],
    route: '/modules/hr-hub', 
    roles: ['all'],
    priority: 2
  },
  { 
    key: 'branches', 
    icon: 'business-outline', 
    title: 'Branch Management', 
    description: 'Manage branches & assign approvers',
    color: '#795548', 
    bgGradient: ['#795548', '#A1887F'],
    route: '/hr/branches', 
    roles: ['hr', 'superadmin', 'coo'],
    priority: 3
  },
  { 
    key: 'tickets', 
    icon: 'ticket-outline', 
    title: 'Helpdesk', 
    description: 'Support tickets & requests',
    color: '#9C27B0', 
    bgGradient: ['#9C27B0', '#CE93D8'],
    route: '/modules/tickets-hub', 
    roles: ['all'], 
    comingSoon: false,
    priority: 4
  },
  { 
    key: 'sales', 
    icon: 'bar-chart-outline', 
    title: 'Form Scores', 
    description: 'View employee form scores by branch',
    color: '#4CAF50', 
    bgGradient: ['#4CAF50', '#81C784'],
    route: '/hr/score-dashboard', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'director', 'cluster_director', 'zonal_director'],
    priority: 5
  },
  { 
    key: 'incentives', 
    icon: 'trophy-outline', 
    title: 'Incentives', 
    description: 'Scheme incentives & bonuses',
    color: '#D4AF37', 
    bgGradient: ['#D4AF37', '#F5D78E'],
    route: '/incentives', 
    roles: ['all'],
    priority: 6
  },
  { 
    key: 'attendance', 
    icon: 'time-outline', 
    title: 'Attendance & Leave', 
    description: 'Track attendance & manage leave',
    color: '#0288D1', 
    bgGradient: ['#0288D1', '#4FC3F7'],
    route: '/attendance', 
    roles: ['all'], 
    comingSoon: false,
    priority: 6.2
  },
  { 
    key: 'payroll', 
    icon: 'wallet-outline', 
    title: 'Payslips', 
    description: 'View salary & download payslips',
    color: '#2E7D32', 
    bgGradient: ['#2E7D32', '#66BB6A'],
    route: '/payroll/payslips', 
    roles: ['all'], 
    comingSoon: false,
    priority: 6.3
  },
  { 
    key: 'branch-performance', 
    icon: 'analytics-outline', 
    title: 'Branch Performance', 
    description: 'Your branch scheme performance',
    color: '#00897B', 
    bgGradient: ['#00897B', '#4DB6AC'],
    route: '/director/scheme-performance', 
    roles: ['director', 'cluster_director', 'zonal_director'],
    priority: 6.5
  },
  { 
    key: 'workflows', 
    icon: 'git-network-outline', 
    title: 'Workflow Builder', 
    description: 'Custom approval workflows',
    color: '#00BCD4', 
    bgGradient: ['#00BCD4', '#80DEEA'],
    route: null, 
    roles: ['hr', 'superadmin'], 
    comingSoon: true,
    priority: 7
  },
  { 
    key: 'reports', 
    icon: 'pie-chart-outline', 
    title: 'Reports & Analytics', 
    description: 'Insights & data visualization',
    color: '#607D8B', 
    bgGradient: ['#607D8B', '#90A4AE'],
    route: null, 
    roles: ['hr', 'superadmin', 'coo', 'chairman'], 
    comingSoon: true,
    priority: 8
  },
  { 
    key: 'incidents', 
    icon: 'warning-outline', 
    title: 'Incident Reports', 
    description: 'Log & track workplace incidents',
    color: '#F44336', 
    bgGradient: ['#F44336', '#EF9A9A'],
    route: null, 
    roles: ['all'], 
    comingSoon: true,
    priority: 9
  },
  { 
    key: 'task-management', 
    icon: 'checkbox-outline', 
    title: 'Task Management', 
    description: 'Assign, track & manage tasks',
    color: '#FF6F00', 
    bgGradient: ['#FF6F00', '#FFB74D'],
    route: null, 
    roles: ['all'], 
    comingSoon: true,
    priority: 10
  },
];

// Legacy MODULES array for backward compatibility (if needed elsewhere)
const MODULES = PLATFORM_MODULES;

// Currency display component with Dirham symbol (always black numbers)
const CurrencyValue: React.FC<{ value: number; size?: number; style?: any }> = ({ 
  value, 
  size = 14, 
  style 
}) => (
  <View style={[{ flexDirection: 'row', alignItems: 'center' }, style]}>
    <DirhamSymbol size={size} />
    <Text style={{ fontSize: size, color: '#000000', marginLeft: 6, fontWeight: 'bold' }}>
      {value.toLocaleString()}
    </Text>
  </View>
);

// Enhanced Module Card Component for Platform Hub
const PlatformModuleCard: React.FC<{
  icon: string;
  title: string;
  description: string;
  color: string;
  onPress: () => void;
  comingSoon?: boolean;
  isLarge?: boolean;
}> = ({ icon, title, description, color, onPress, comingSoon, isLarge }) => (
  <TouchableOpacity
    style={[
      styles.platformModuleCard,
      isLarge && styles.platformModuleCardLarge,
      comingSoon && styles.platformModuleCardDisabled
    ]}
    onPress={onPress}
    activeOpacity={0.85}
    disabled={comingSoon}
    data-testid={`module-${title.toLowerCase().replace(/\s+/g, '-')}`}
  >
    <View style={[styles.platformModuleIconWrap, { backgroundColor: color }]}>
      <Ionicons name={icon as any} size={isLarge ? 28 : 24} color="#FFFFFF" />
    </View>
    <View style={styles.platformModuleContent}>
      <Text style={styles.platformModuleTitle} numberOfLines={1}>{title}</Text>
      <Text style={styles.platformModuleDesc} numberOfLines={2}>{description}</Text>
    </View>
    {comingSoon && (
      <View style={styles.comingSoonBadgeLarge}>
        <Text style={styles.comingSoonBadgeText}>COMING SOON</Text>
      </View>
    )}
  </TouchableOpacity>
);

// Quick Access Module Card (smaller horizontal cards)
const QuickAccessCard: React.FC<{
  icon: string;
  title: string;
  color: string;
  onPress: () => void;
  comingSoon?: boolean;
}> = ({ icon, title, color, onPress, comingSoon }) => (
  <TouchableOpacity
    style={[styles.quickAccessCard, comingSoon && styles.quickAccessCardDisabled]}
    onPress={onPress}
    activeOpacity={0.8}
    disabled={comingSoon}
    data-testid={`quick-${title.toLowerCase().replace(/\s+/g, '-')}`}
  >
    <View style={[styles.quickAccessIcon, { backgroundColor: color }]}>
      <Ionicons name={icon as any} size={20} color="#FFFFFF" />
    </View>
    <Text style={styles.quickAccessTitle} numberOfLines={1}>{title}</Text>
    {comingSoon && (
      <View style={styles.quickAccessBadge}>
        <Text style={styles.quickAccessBadgeText}>SOON</Text>
      </View>
    )}
  </TouchableOpacity>
);

// Legacy Module Card Component (kept for backward compatibility)
const ModuleCard: React.FC<{
  icon: string;
  title: string;
  color: string;
  onPress: () => void;
  comingSoon?: boolean;
}> = ({ icon, title, color, onPress, comingSoon }) => (
  <TouchableOpacity
    style={[styles.moduleCard, comingSoon && styles.moduleCardDisabled]}
    onPress={onPress}
    activeOpacity={0.8}
    disabled={comingSoon}
    testID={`module-${title.toLowerCase().replace(/\s/g, '-')}`}
  >
    <View style={[styles.moduleIconContainer, { backgroundColor: color + '15' }]}>
      <Ionicons name={icon as any} size={24} color={color} />
    </View>
    <Text style={styles.moduleTitle}>{title}</Text>
    {comingSoon && (
      <View style={styles.comingSoonBadge}>
        <Text style={styles.comingSoonText}>SOON</Text>
      </View>
    )}
  </TouchableOpacity>
);

export default function Home() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [salesData, setSalesData] = useState<any>(null);
  const [ranking, setRanking] = useState<any>(null);
  const [storeSales, setStoreSales] = useState<any>(null);
  const [totalRetailSales, setTotalRetailSales] = useState<any>(null);
  const [hrDashboard, setHrDashboard] = useState<any>(null);
  const [categoryBreakdown, setCategoryBreakdown] = useState<any>(null);
  const [storeRanking, setStoreRanking] = useState<any[]>([]);
  const [employeePositions, setEmployeePositions] = useState<any[]>([]);
  const [period, setPeriod] = useState<'day' | 'month' | 'year'>('month');
  const [branchDrilldown, setBranchDrilldown] = useState<any>(null);
  const [drilldownLoading, setDrilldownLoading] = useState(false);
  const [showDrilldownModal, setShowDrilldownModal] = useState(false);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  // Use shared notification store for badge count
  const globalUnreadCount = useNotificationStore((state) => state.unreadCount);
  const fetchGlobalUnreadCount = useNotificationStore((state) => state.fetchUnreadCount);
  const [modulePermissions, setModulePermissions] = useState<{ [key: string]: boolean }>({});
  const [myIncentives, setMyIncentives] = useState<any>(null);
  const [sopStatus, setSopStatus] = useState<any>(null);
  const [dailyTaskStats, setDailyTaskStats] = useState<any>(null);
  const [celebrations, setCelebrations] = useState<any>(null);
  const [teamDashboard, setTeamDashboard] = useState<any>(null);
  // Check if user is HR/Admin level
  const isAdminLevel = ['hr', 'coo', 'chairman', 'superadmin', 'md'].includes(user?.role || '');

  // Load celebrations (birthdays, anniversaries)
  const loadCelebrations = useCallback(async () => {
    try {
      const response = await api.get('/celebrations/today');
      setCelebrations(response.data);
    } catch (error) {
      console.error('Failed to load celebrations:', error);
    }
  }, []);

  // Load team dashboard (ticket stats per team member, escalated tickets)
  const loadTeamDashboard = useCallback(async () => {
    if (!user?.employee_id) return;
    // Only load for roles that manage people
    const managerRoles = ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'coo', 'chairman', 'md', 'superadmin', 'hr'];
    if (!managerRoles.includes(user?.role || '')) return;
    try {
      const response = await api.get(`/tickets/team-dashboard/${user.employee_id}`);
      setTeamDashboard(response.data);
    } catch (error) {
      console.error('Failed to load team dashboard:', error);
    }
  }, [user?.employee_id, user?.role]);

  // Load branch drill-down (employee-level sales) for executives
  const loadBranchDrilldown = useCallback(async (branchId: string) => {
    setDrilldownLoading(true);
    setShowDrilldownModal(true);
    try {
      const response = await api.get(`/sales/branch-drilldown/${branchId}?period=${period}`);
      setBranchDrilldown(response.data);
    } catch (error) {
      console.error('Failed to load branch drill-down:', error);
      setBranchDrilldown(null);
    } finally {
      setDrilldownLoading(false);
    }
  }, [period]);

  // Load daily task stats (unified - includes both SOP and manual tasks)
  const loadDailyTaskStats = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/tasks/unified/${user.employee_id}`);
      setDailyTaskStats(response.data.stats);
    } catch (error) {
      console.error('Failed to load daily task stats:', error);
    }
  }, [user?.employee_id]);

  // Load SOP completion status
  const loadSopStatus = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/sops/completion-status/${user.employee_id}`);
      setSopStatus(response.data);
    } catch (error) {
      console.error('Failed to load SOP status:', error);
    }
  }, [user?.employee_id]);

  // Load user's incentive summary
  const loadMyIncentives = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/scheme-incentives/summary/${user.employee_id}`);
      setMyIncentives(response.data);
    } catch (error) {
      console.error('Failed to load incentives:', error);
    }
  }, [user?.employee_id]);

  // Load user's module permissions
  const loadModulePermissions = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      const response = await api.get(`/my-modules/${user.employee_id}`);
      setModulePermissions(response.data.modules || {});
    } catch (error) {
      console.error('Failed to load module permissions:', error);
      // Fall back to showing all modules on error
      setModulePermissions({});
    }
  }, [user?.employee_id]);

  const loadNotificationCount = useCallback(async () => {
    if (!user?.employee_id) return;
    try {
      await fetchGlobalUnreadCount(user.employee_id);
      // Sync local state from global store for the header bell icon
      setUnreadNotifications(useNotificationStore.getState().unreadCount);
    } catch (error) {
      console.error('Failed to load notification count:', error);
    }
  }, [user?.employee_id, fetchGlobalUnreadCount]);

  // Refresh notification count every time dashboard comes into focus (web-compatible)
  useEffect(() => {
    // Initial load
    loadNotificationCount();
    
    // For web: use visibility change event
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const handleVisibilityChange = () => {
        if (document.visibilityState === 'visible') {
          loadNotificationCount();
        }
      };
      document.addEventListener('visibilitychange', handleVisibilityChange);
      return () => {
        document.removeEventListener('visibilitychange', handleVisibilityChange);
      };
    }
  }, [loadNotificationCount]);

  useEffect(() => {
    loadNotificationCount();
    loadModulePermissions();
    loadMyIncentives();
    loadSopStatus();
    loadDailyTaskStats();
    loadCelebrations();
    loadTeamDashboard();
  }, [loadNotificationCount, loadModulePermissions, loadMyIncentives, loadSopStatus, loadDailyTaskStats, loadCelebrations, loadTeamDashboard]);

  // Fetch RBAC granular permissions when user is available
  useEffect(() => {
    if (user?.employee_id) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          useAuthStore.getState().setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {});
    }
  }, [user?.employee_id]);

  // Filter modules based on permissions
  const getFilteredModules = () => {
    // If no permissions loaded yet, show all by default for the role
    if (Object.keys(modulePermissions).length === 0) {
      return PLATFORM_MODULES.filter(m => m.roles.includes('all') || m.roles.includes(user?.role || ''));
    }
    
    // Map module keys to permission keys
    const moduleKeyMap: { [key: string]: string } = {
      'hrms': 'hr_team',
      'forms': 'forms',
      'sales': 'sales',
      'incentives': 'incentives',
      'attendance': 'attendance',
      'payroll': 'attendance',
      'tasks': 'tasks',
      'task-management': 'tasks',
      'tickets': 'tickets',
      'appraisals': 'appraisals',
      'quarterly': 'quarterly',
      'workflows': 'workflows',
      'reports': 'reports',
      'incidents': 'incidents',
      'branch-performance': 'branch-performance',
      'branches': 'branches',
    };
    
    return PLATFORM_MODULES.filter(m => {
      const permissionKey = moduleKeyMap[m.key] || m.key;
      // If permission exists and is false, hide the module
      if (modulePermissions.hasOwnProperty(permissionKey)) {
        return modulePermissions[permissionKey];
      }
      // Fall back to role-based check
      return m.roles.includes('all') || m.roles.includes(user?.role || '');
    });
  };

  const loadDashboard = async () => {
    if (!user) {
      setLoading(false);
      return;
    }

    try {
      const role = user.role;
      console.log('Loading dashboard for role:', role);
      
      // Employee Dashboard - Own sales & ranking only
      if (role === 'employee' && modulePermissions.incentives !== false) {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for employee
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Manager Dashboard - Can see team details
      if (role === 'manager' && modulePermissions.incentives !== false) {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for manager
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Director Dashboard - Store Sales
      if (['director', 'cluster_director', 'zonal_director'].includes(role) && user.branch_id && modulePermissions.incentives !== false) {
        const storeRes = await api.get(`/sales/store/${user.branch_id}?period=${period}`);
        setStoreSales(storeRes.data);
        
        // Category breakdown for store
        const catRes = await api.get(`/sales/by-category?branch_id=${user.branch_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);

        // Store ranking for director view
        try {
          const rankRes = await api.get('/reports/store-ranking');
          setStoreRanking(rankRes.data);
        } catch(e) {}
        
        // Employee positions in director's store
        try {
          const posRes = await api.get(`/reports/employee-positions/${user.branch_id}`);
          setEmployeePositions(posRes.data);
        } catch(e) {}
      }
      
      // COO/HOD/Chairman - Total Retail Sales (only if sales module is enabled)
      if (['coo', 'hod', 'chairman', 'md'].includes(role) && modulePermissions.sales !== false && modulePermissions.incentives !== false) {
        const totalRes = await api.get(`/sales/total-retail?period=${period}&employee_id=${user?.employee_id}`);
        setTotalRetailSales(totalRes.data);
        
        // Category breakdown for all stores
        const catRes = await api.get(`/sales/by-category?period=${period}`);
        setCategoryBreakdown(catRes.data);

        // Store ranking for COO/Chairman
        try {
          const rankRes = await api.get('/reports/store-ranking');
          setStoreRanking(rankRes.data);
        } catch(e) {}
      }
      
      // HR Dashboard - Organization stats (no sales)
      if (role === 'hr') {
        console.log('Fetching HR dashboard data...');
        const hrRes = await api.get('/dashboard/hr');
        console.log('HR dashboard response:', hrRes.data);
        setHrDashboard(hrRes.data);
      }
      
      // Super Admin Dashboard - Full organization stats + sales
      if (role === 'superadmin') {
        console.log('Fetching Super Admin dashboard data...');
        const hrRes = await api.get('/dashboard/hr');
        setHrDashboard(hrRes.data);
        
        // Also load total retail sales (superadmin sees all)
        const totalRes = await api.get(`/sales/total-retail?period=${period}&employee_id=${user?.employee_id}`);
        setTotalRetailSales(totalRes.data);
        
        // Category breakdown for all stores
        const catRes = await api.get(`/sales/by-category?period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Director/Manager - Load scoped sales if sales module is enabled
      if (['director', 'cluster_director', 'zonal_director', 'manager'].includes(role) && modulePermissions.sales !== false && modulePermissions.incentives !== false) {
        const totalRes = await api.get(`/sales/total-retail?period=${period}&employee_id=${user?.employee_id}`);
        setTotalRetailSales(totalRes.data);
        
        const catRes = await api.get(`/sales/by-category?period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
    } catch (error) {
      console.error('Error loading dashboard:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [user, period, modulePermissions]);

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboard();
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  };

  // Check if user can see period filters (Director, COO, HOD, Chairman)
  const canSeePeriodFilters = ['director', 'cluster_director', 'zonal_director', 'coo', 'hod', 'chairman', 'md'].includes(user?.role || '');

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" textColor="#D4AF37" />
          <Text style={styles.loadingText}>Loading Dashboard...</Text>
        </View>
      </SafeAreaView>
    );
  }

  // Prepare chart data
  const prepareSalesChartData = () => {
    if (!salesData?.daily_breakdown) return [];
    return salesData.daily_breakdown.slice(-7).map((d: any) => ({
      value: d.sales / 1000, // In thousands
      label: d.date.slice(-2), // Just day number
      frontColor: '#D4AF37',
    }));
  };

  const prepareStoreSalesChartData = () => {
    if (!storeSales?.employee_breakdown) return [];
    return storeSales.employee_breakdown.slice(0, 5).map((e: any, i: number) => ({
      value: e.sales / 1000,
      label: e.name?.split(' ')[0] || `E${i+1}`,
      frontColor: i === 0 ? '#D4AF37' : i === 1 ? '#C0C0C0' : '#CD7F32',
    }));
  };

  const prepareTotalRetailChartData = () => {
    if (!totalRetailSales?.store_breakdown) return [];
    return totalRetailSales.store_breakdown.slice(0, 6).map((s: any, i: number) => ({
      value: s.sales / 1000,
      label: s.branch_name?.substring(0, 6) || `Store${i+1}`,
      frontColor: '#D4AF37',
    }));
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

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        {/* Modern Platform Header */}
        <View style={styles.platformHeader}>
          <View style={styles.platformHeaderContent}>
            <View style={styles.platformHeaderLeft}>
              <Text style={styles.platformGreeting}>{getGreeting()},</Text>
              <Text style={styles.platformUserName}>{user?.name}</Text>
              <View style={styles.platformRoleBadge}>
                <Ionicons name="shield-checkmark" size={12} color={Colors.white} />
                <Text style={styles.platformRoleText}>{user?.role?.toUpperCase() || 'EMPLOYEE'}</Text>
              </View>
            </View>
            <View style={styles.platformHeaderRight}>
              <TouchableOpacity 
                style={styles.platformNotificationBtn} 
                onPress={() => router.push('/notifications')}
                data-testid="notification-btn"
              >
                <Ionicons name="notifications-outline" size={24} color={Colors.primaryDark} />
                {globalUnreadCount > 0 && (
                  <View style={styles.platformNotificationBadge}>
                    <Text style={styles.platformNotificationBadgeText}>
                      {globalUnreadCount > 99 ? '99+' : globalUnreadCount}
                    </Text>
                  </View>
                )}
              </TouchableOpacity>
            </View>
          </View>
          
          {/* Platform Welcome Card */}
          <View style={styles.platformWelcomeCard}>
            <View style={styles.platformWelcomeLogoWrap}>
              <Image 
                source={require('../../assets/images/nishka_emblem.png')} 
                style={styles.platformWelcomeLogo}
                resizeMode="contain"
              />
            </View>
            <View style={styles.platformWelcomeContent}>
              <Text style={styles.platformWelcomeTitle}>Nishka One</Text>
              <Text style={styles.platformWelcomeSubtitle}>Simply Seamless</Text>
            </View>
          </View>
        </View>

        {/* Celebrations Banner - Birthdays, Anniversaries */}
        {celebrations && celebrations.total_celebrations > 0 && (
          <View style={styles.celebrationsBanner}>
            <LinearGradient
              colors={['#FFD54F', '#FFA726']}
              start={{ x: 0, y: 0 }}
              end={{ x: 1, y: 0 }}
              style={styles.celebrationsGradient}
            >
              <View style={styles.celebrationsContent}>
                <Text style={styles.celebrationsIcon}>🎉</Text>
                <View style={styles.celebrationsText}>
                  <Text style={styles.celebrationsTitle}>Today's Celebrations!</Text>
                  <View style={styles.celebrationsList}>
                    {celebrations.birthdays?.map((b: any, i: number) => (
                      <Text key={`bday-${i}`} style={styles.celebrationItem}>
                        🎂 {b.name} - {b.message}
                      </Text>
                    ))}
                    {celebrations.work_anniversaries?.map((w: any, i: number) => (
                      <Text key={`work-${i}`} style={styles.celebrationItem}>
                        🏆 {w.name} - {w.message}
                      </Text>
                    ))}
                    {celebrations.wedding_anniversaries?.map((w: any, i: number) => (
                      <Text key={`wedding-${i}`} style={styles.celebrationItem}>
                        💒 {w.name} - {w.message}
                      </Text>
                    ))}
                  </View>
                </View>
              </View>
            </LinearGradient>
          </View>
        )}

        {/* Quick Stats Row - Only for HR/SuperAdmin */}
        {['hr', 'superadmin'].includes(user?.role || '') && hrDashboard && (
          <View style={styles.quickStatsRow}>
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/users')} data-testid="hr-stat-employees">
              <Text style={styles.quickStatValue}>{hrDashboard.employee_stats?.total || 0}</Text>
              <Text style={styles.quickStatLabel}>Employees</Text>
            </TouchableOpacity>
            <View style={styles.quickStatDivider} />
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/branches')} data-testid="hr-stat-branches">
              <Text style={styles.quickStatValue}>{hrDashboard.organization?.branches || 0}</Text>
              <Text style={styles.quickStatLabel}>Branches</Text>
            </TouchableOpacity>
            <View style={styles.quickStatDivider} />
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/forms')} data-testid="hr-stat-forms">
              <Text style={styles.quickStatValue}>{hrDashboard.assessment_stats?.published_forms || 0}</Text>
              <Text style={styles.quickStatLabel}>Active Forms</Text>
            </TouchableOpacity>
          </View>
        )}

        {/* Document Expiry Alerts moved to HR Hub & Team sections */}

        {/* Platform Modules Grid */}
        <View style={styles.platformModulesSection}>
          <View style={styles.platformSectionHeader}>
            <Text style={styles.platformSectionTitle}>Platform Modules</Text>
            <Text style={styles.platformSectionSubtitle}>Access all your business tools</Text>
          </View>
          <View style={styles.platformModulesGrid}>
            {getFilteredModules()
              .sort((a, b) => a.priority - b.priority)
              .map((module) => (
                <PlatformModuleCard
                  key={module.key}
                  icon={module.icon}
                  title={module.title}
                  description={module.description}
                  color={module.color}
                  comingSoon={module.comingSoon}
                  onPress={() => {
                    if (module.route) {
                      router.push(module.route as any);
                    }
                  }}
                />
              ))}
          </View>
        </View>

        {/* ============ MY TEAM & ESCALATED TICKETS WIDGET ============ */}
        {teamDashboard && teamDashboard.team_count > 0 && (
          <>
            {/* Team Summary Stats */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>
                <Ionicons name="people" size={18} color={Colors.textPrimary} /> My Team
              </Text>
              <View style={styles.teamSummaryRow} data-testid="team-summary-row">
                <View style={[styles.teamStatCard, { borderLeftColor: '#3B82F6' }]}>
                  <Text style={styles.teamStatValue}>{teamDashboard.team_count}</Text>
                  <Text style={styles.teamStatLabel}>Members</Text>
                </View>
                <View style={[styles.teamStatCard, { borderLeftColor: '#F59E0B' }]}>
                  <Text style={styles.teamStatValue}>{teamDashboard.summary?.total_open || 0}</Text>
                  <Text style={styles.teamStatLabel}>Open Tickets</Text>
                </View>
                <View style={[styles.teamStatCard, { borderLeftColor: '#EF4444' }]}>
                  <Text style={[styles.teamStatValue, { color: '#EF4444' }]}>{teamDashboard.summary?.total_escalated || 0}</Text>
                  <Text style={styles.teamStatLabel}>Escalated</Text>
                </View>
                <View style={[styles.teamStatCard, { borderLeftColor: '#F97316' }]}>
                  <Text style={[styles.teamStatValue, { color: '#F97316' }]}>{teamDashboard.summary?.total_sla_breached || 0}</Text>
                  <Text style={styles.teamStatLabel}>SLA Breach</Text>
                </View>
              </View>
            </View>

            {/* SLA Breached Tickets */}
            {teamDashboard.sla_breached_tickets?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>
                  <Ionicons name="alert-circle" size={18} color="#F97316" /> SLA Breached Tickets
                </Text>
                <View style={styles.card} data-testid="sla-breached-tickets">
                  {teamDashboard.sla_breached_tickets.slice(0, 5).map((ticket: any) => (
                    <TouchableOpacity
                      key={ticket.ticket_id}
                      style={styles.teamTicketRow}
                      onPress={() => router.push(`/tickets/${ticket.ticket_id}` as any)}
                      data-testid={`sla-ticket-${ticket.ticket_id}`}
                    >
                      <View style={[styles.teamTicketPriority, { backgroundColor: PRIORITY_COLORS[ticket.priority] || '#6B7280' }]}>
                        <Text style={styles.teamTicketPriorityText}>{ticket.priority?.toUpperCase()?.charAt(0)}</Text>
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.teamTicketTitle} numberOfLines={1}>{ticket.title}</Text>
                        <Text style={styles.teamTicketMeta}>{ticket.ticket_id} - {ticket.created_by_name}</Text>
                      </View>
                      <View style={styles.teamTicketBadge}>
                        <Text style={[styles.teamTicketBadgeText, { color: '#F97316' }]}>SLA BREACH</Text>
                      </View>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            )}

            {/* Escalated Tickets */}
            {teamDashboard.escalated_tickets?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>
                  <Ionicons name="warning" size={18} color="#EF4444" /> Escalated Tickets
                </Text>
                <View style={styles.card} data-testid="escalated-tickets">
                  {teamDashboard.escalated_tickets.slice(0, 5).map((ticket: any) => (
                    <TouchableOpacity
                      key={ticket.ticket_id}
                      style={styles.teamTicketRow}
                      onPress={() => router.push(`/tickets/${ticket.ticket_id}` as any)}
                      data-testid={`esc-ticket-${ticket.ticket_id}`}
                    >
                      <View style={[styles.teamTicketPriority, { backgroundColor: '#EF4444' }]}>
                        <Ionicons name="arrow-up" size={14} color="#FFF" />
                      </View>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.teamTicketTitle} numberOfLines={1}>{ticket.title}</Text>
                        <Text style={styles.teamTicketMeta}>{ticket.ticket_id} - {ticket.assigned_to_name || ticket.created_by_name}</Text>
                      </View>
                      <View style={[styles.teamTicketBadge, { backgroundColor: '#FEE2E2' }]}>
                        <Text style={[styles.teamTicketBadgeText, { color: '#EF4444' }]}>ESCALATED</Text>
                      </View>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            )}

            {/* Team Members with Ticket Stats */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>
                <Ionicons name="list" size={18} color={Colors.textPrimary} /> Team Members ({teamDashboard.team_count})
              </Text>
              <View style={styles.card} data-testid="team-members-list">
                {teamDashboard.team_members
                  ?.sort((a: any, b: any) => (b.open_tickets + b.escalated + b.sla_breached) - (a.open_tickets + a.escalated + a.sla_breached))
                  .slice(0, 15)
                  .map((member: any) => (
                  <View key={member.employee_id} style={styles.teamMemberRow} data-testid={`team-member-${member.employee_id}`}>
                    <View style={styles.teamMemberAvatar}>
                      {member.profile_picture ? (
                        <Image source={{ uri: member.profile_picture }} style={styles.teamMemberAvatarImg} />
                      ) : (
                        <Ionicons name="person" size={18} color={Colors.textSecondary} />
                      )}
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.teamMemberName} numberOfLines={1}>{member.name}</Text>
                      <Text style={styles.teamMemberMeta}>{member.role?.toUpperCase()} {member.designation ? `| ${member.designation}` : ''} {member.branch_id ? `- ${member.branch_id}` : ''}</Text>
                    </View>
                    <View style={styles.teamMemberStats}>
                      {member.open_tickets > 0 && (
                        <View style={[styles.teamMemberBadge, { backgroundColor: '#DBEAFE' }]}>
                          <Text style={[styles.teamMemberBadgeText, { color: '#2563EB' }]}>{member.open_tickets}</Text>
                        </View>
                      )}
                      {member.sla_breached > 0 && (
                        <View style={[styles.teamMemberBadge, { backgroundColor: '#FEF3C7' }]}>
                          <Text style={[styles.teamMemberBadgeText, { color: '#D97706' }]}>{member.sla_breached} SLA</Text>
                        </View>
                      )}
                      {member.escalated > 0 && (
                        <View style={[styles.teamMemberBadge, { backgroundColor: '#FEE2E2' }]}>
                          <Text style={[styles.teamMemberBadgeText, { color: '#DC2626' }]}>{member.escalated} ESC</Text>
                        </View>
                      )}
                    </View>
                  </View>
                ))}
              </View>
            </View>
          </>
        )}

        {/* Period Filter - Only for Director, COO, HOD, Chairman */}
        {canSeePeriodFilters && (
          <View style={styles.periodFilter}>
            {(['day', 'month', 'year'] as const).map((p) => (
              <TouchableOpacity
                key={p}
                style={[styles.periodBtn, period === p && styles.periodBtnActive]}
                onPress={() => setPeriod(p)}
              >
                <Text style={[styles.periodBtnText, period === p && styles.periodBtnTextActive]}>
                  {p.charAt(0).toUpperCase() + p.slice(1)}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        {/* ============ EMPLOYEE DASHBOARD ============ */}
        {['employee', 'manager'].includes(user?.role || '') && salesData && (
          <>
            {/* Team Ranking - Employee sees only their rank, Manager sees team list */}
            {ranking && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>🏆 Your Ranking</Text>
                <View style={styles.rankingCard}>
                  <View style={styles.yourRank}>
                    <Text style={styles.yourRankLabel}>Your Rank in Team</Text>
                    <Text style={styles.yourRankValue}>#{ranking.rank}</Text>
                    <Text style={styles.yourRankTotal}>of {ranking.total_team_members} team members</Text>
                  </View>
                  
                  {/* Only Managers can see team rankings list */}
                  {user?.role === 'manager' && (
                    <View style={styles.rankingList}>
                      <Text style={styles.rankingListTitle}>Team Performance</Text>
                      {ranking.team_rankings?.slice(0, 5).map((r: any, i: number) => (
                          <View 
                            key={r.employee_id} 
                            style={[
                              styles.rankItem,
                              r.employee_id === user?.employee_id && styles.rankItemHighlight
                            ]}
                          >
                            <Text style={styles.rankNumber}>#{i + 1}</Text>
                            <Text style={styles.rankName}>{r.name}</Text>
                            <CurrencyValue value={r.total_sales || 0} size={14} />
                          </View>
                      ))}
                    </View>
                  )}
                </View>
              </View>
            )}

            {/* Achievement Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Your Performance</Text>
              <View style={styles.achievementCard}>
                <View style={styles.achievementRow}>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Total Sales</Text>
                    <CurrencyValue value={salesData.total_sales || 0} size={28} />
                  </View>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Target</Text>
                    <CurrencyValue value={salesData.total_target || 0} size={18} />
                  </View>
                </View>
                
                {/* Progress Bar */}
                <View style={styles.progressContainer}>
                  <View style={styles.progressBar}>
                    <View 
                      style={[
                        styles.progressFill, 
                        { width: `${Math.min(salesData.achievement_percentage || 0, 100)}%` }
                      ]} 
                    />
                  </View>
                  <Text style={styles.progressText}>{salesData.achievement_percentage || 0}% Achieved</Text>
                </View>
              </View>
            </View>

            {/* Earnings Card - Split into categories */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>💰 Your Earnings</Text>
              <View style={styles.earningsCardExpanded}>
                {/* Sales Incentive */}
                <View style={styles.earningsRow}>
                  <View style={styles.earningsIconContainer}>
                    <Text style={{ fontSize: 24 }}>📈</Text>
                  </View>
                  <View style={styles.earningsRowInfo}>
                    <Text style={styles.earningsRowLabel}>Sales Incentive</Text>
                    <Text style={styles.earningsRowDesc}>Commission from sales</Text>
                  </View>
                  <CurrencyValue value={salesData.total_incentive || 0} size={18} />
                </View>

                <View style={styles.earningsDivider} />

                {/* Scheme Incentive */}
                <View style={styles.earningsRow}>
                  <View style={styles.earningsIconContainer}>
                    <Text style={{ fontSize: 24 }}>💎</Text>
                  </View>
                  <View style={styles.earningsRowInfo}>
                    <Text style={styles.earningsRowLabel}>Scheme Incentive</Text>
                    <Text style={styles.earningsRowDesc}>Golden Bonanza & Future</Text>
                  </View>
                  <CurrencyValue value={myIncentives?.gross_incentive_earned || 0} size={18} />
                </View>

                <View style={styles.earningsDivider} />

                {/* Other Incentive */}
                <View style={styles.earningsRow}>
                  <View style={styles.earningsIconContainer}>
                    <Text style={{ fontSize: 24 }}>🎁</Text>
                  </View>
                  <View style={styles.earningsRowInfo}>
                    <Text style={styles.earningsRowLabel}>Other Incentive</Text>
                    <Text style={styles.earningsRowDesc}>Bonuses & rewards</Text>
                  </View>
                  <CurrencyValue value={0} size={18} />
                </View>

                {/* Total */}
                <View style={styles.earningsTotalRow}>
                  <Text style={styles.earningsTotalLabel}>Total Earnings</Text>
                  <CurrencyValue value={(salesData.total_incentive || 0) + (myIncentives?.gross_incentive_earned || 0)} size={22} />
                </View>
              </View>
            </View>

            {/* Category Breakdown */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* My Scheme Incentives Widget - For all employees */}
            {myIncentives && myIncentives.total_schemes_enrolled > 0 && (
              <TouchableOpacity 
                style={styles.section}
                onPress={() => router.push('/incentives')}
                activeOpacity={0.8}
              >
                <Text style={styles.sectionTitle}>💎 My Scheme Incentives</Text>
                <View style={styles.incentiveWidget}>
                  <View style={styles.incentiveWidgetHeader}>
                    <View style={styles.incentiveWidgetStat}>
                      <Text style={styles.incentiveWidgetValue}>{myIncentives.total_schemes_enrolled}</Text>
                      <Text style={styles.incentiveWidgetLabel}>Schemes</Text>
                    </View>
                    <View style={styles.incentiveWidgetDivider} />
                    <View style={styles.incentiveWidgetStat}>
                      <Text style={[styles.incentiveWidgetValue, { color: Colors.success }]}>
                        {myIncentives.gross_incentive_earned} AED
                      </Text>
                      <Text style={styles.incentiveWidgetLabel}>Earned</Text>
                    </View>
                    <View style={styles.incentiveWidgetDivider} />
                    <View style={styles.incentiveWidgetStat}>
                      <Text style={[styles.incentiveWidgetValue, { color: Colors.warning }]}>
                        {myIncentives.pending_amount} AED
                      </Text>
                      <Text style={styles.incentiveWidgetLabel}>Pending</Text>
                    </View>
                  </View>
                  <View style={styles.incentiveWidgetFooter}>
                    <View style={styles.incentiveWidgetRow}>
                      <Text style={styles.incentiveWidgetFooterLabel}>Eligible:</Text>
                      <Text style={[styles.incentiveWidgetFooterValue, { color: Colors.info }]}>
                        {myIncentives.eligible_amount} AED
                      </Text>
                    </View>
                    {myIncentives.negative_deductions > 0 && (
                      <View style={styles.incentiveWidgetRow}>
                        <Text style={styles.incentiveWidgetFooterLabel}>Deductions:</Text>
                        <Text style={[styles.incentiveWidgetFooterValue, { color: Colors.error }]}>
                          -{myIncentives.negative_deductions} AED
                        </Text>
                      </View>
                    )}
                    <View style={styles.incentiveWidgetRow}>
                      <Text style={styles.incentiveWidgetFooterLabel}>Paid:</Text>
                      <Text style={styles.incentiveWidgetFooterValue}>{myIncentives.total_paid} AED</Text>
                    </View>
                    <View style={[styles.incentiveWidgetRow, styles.incentiveWidgetBalance]}>
                      <Text style={styles.incentiveWidgetBalanceLabel}>Balance to Receive:</Text>
                      <Text style={styles.incentiveWidgetBalanceValue}>
                        {myIncentives.balance_to_pay} AED
                      </Text>
                    </View>
                  </View>
                  <View style={styles.incentiveWidgetTapHint}>
                    <Text style={styles.incentiveWidgetTapHintText}>Tap to view details →</Text>
                  </View>
                </View>
              </TouchableOpacity>
            )}
          </>
        )}

        {/* ============ DIRECTOR DASHBOARD ============ */}
        {['director', 'cluster_director', 'zonal_director'].includes(user?.role || '') && storeSales && (
          <>
            {/* Store Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏪 Store Performance - {storeSales.branch_name}</Text>
              <View style={styles.achievementCard}>
                <View style={styles.achievementRow}>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Total Store Sales</Text>
                    <CurrencyValue value={storeSales.total_sales || 0} size={28} />
                  </View>
                  <View style={styles.achievementItem}>
                    <Text style={styles.achievementLabel}>Store Target</Text>
                    <CurrencyValue value={storeSales.store_target || 0} size={18} />
                  </View>
                </View>
                
                <View style={styles.progressContainer}>
                  <View style={styles.progressBar}>
                    <View 
                      style={[
                        styles.progressFill, 
                        { width: `${Math.min(storeSales.achievement_percentage || 0, 100)}%` }
                      ]} 
                    />
                  </View>
                  <Text style={styles.progressText}>{storeSales.achievement_percentage || 0}% Achieved</Text>
                </View>
              </View>
            </View>

            {/* Category Breakdown for Store */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Store Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Employee Performance Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>👥 Employee Sales (Top 5)</Text>
              <View style={styles.chartCard}>
                {storeSales.employee_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareStoreSalesChartData()}
                    barWidth={35}
                    spacing={20}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    noOfSections={4}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No employee data</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

            {/* Employee Breakdown List */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📋 All Employee Sales</Text>
              <View style={styles.employeeList}>
                {storeSales.employee_breakdown?.map((emp: any, i: number) => (
                  <View key={emp.employee_id} style={styles.employeeItem}>
                    {/* Profile Picture or Rank */}
                    {emp.profile_picture ? (
                      <Image 
                        source={{ uri: emp.profile_picture }} 
                        style={styles.employeeAvatar}
                      />
                    ) : (
                      <View style={styles.employeeRank}>
                        <Text style={styles.employeeRankText}>#{i + 1}</Text>
                      </View>
                    )}
                    <View style={styles.employeeInfo}>
                      <Text style={styles.employeeName}>{emp.name}</Text>
                      <Text style={styles.employeeId}>{emp.employee_id}</Text>
                    </View>
                    <View style={styles.employeeSales}>
                      <CurrencyValue value={emp.sales || 0} size={14} />
                      <View style={styles.incentiveContainer}>
                        <Text style={styles.employeeIncentivePlus}>+</Text>
                        <CurrencyValue value={emp.incentive || 0} size={11} />
                      </View>
                    </View>
                  </View>
                ))}
              </View>
            </View>

            {/* Store Ranking - All Stores Comparison */}
            {storeRanking.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>📊 All Stores Ranking</Text>
                <View style={styles.card}>
                  {storeRanking.map((store, i) => (
                    <View key={store.branch_id} style={[styles.storeRankRow, store.branch_id === user?.branch_id && { backgroundColor: Colors.primaryLight }]}>
                      <Text style={[styles.storeRankNum, { color: i === 0 ? '#4CAF50' : i === 1 ? '#FF9800' : i === 2 ? '#F44336' : Colors.textSecondary }]}>#{store.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{store.branch_name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{store.director_name}</Text>
                      </View>
                      <Text style={styles.storeRankScore}>{store.avg_score}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Employee Positions in My Store */}
            {employeePositions.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>👥 My Employees Ranking</Text>
                <View style={styles.card}>
                  {employeePositions.map((emp) => (
                    <View key={emp.employee_id} style={styles.storeRankRow}>
                      <Text style={[styles.storeRankNum, { color: emp.rank <= 3 ? '#4CAF50' : Colors.textSecondary }]}>#{emp.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{emp.name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{emp.role?.toUpperCase() || emp.designation}</Text>
                      </View>
                      <Text style={styles.storeRankScore}>{emp.avg_score}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}
          </>
        )}

        {/* ============ COO/HOD/CHAIRMAN DASHBOARD ============ */}
        {['coo', 'hod', 'chairman', 'md'].includes(user?.role || '') && (
          <>
            {/* COO Form Approval Quick Action - only show if Forms module is accessible */}
            {user?.role === 'coo' && modulePermissions.forms !== false && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Form Approvals</Text>
                <TouchableOpacity 
                  style={styles.approvalCard}
                  onPress={() => router.push('/coo/form-approvals')}
                >
                  <View style={styles.approvalIconContainer}>
                    <Text style={{ fontSize: 24 }}>📝</Text>
                  </View>
                  <View style={styles.approvalContent}>
                    <Text style={styles.approvalTitle}>Review & Approve Forms</Text>
                    <Text style={styles.approvalSubtext}>Approve, reject or recall performance review forms</Text>
                  </View>
                  <Text style={{ fontSize: 20, color: Colors.textSecondary }}>›</Text>
                </TouchableOpacity>
              </View>
            )}

            {/* Total Retail Overview - only show if incentives/sales module is accessible */}
            {modulePermissions.incentives !== false && modulePermissions.sales !== false && totalRetailSales && (
            <>
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏢 Total Retail Sales</Text>
              <View style={styles.totalRetailCard}>
                <CurrencyValue value={totalRetailSales.total_sales || 0} size={36} />
                <View style={styles.totalIncentiveRow}>
                  <Text style={styles.totalRetailLabel}>Total Incentives: </Text>
                  <CurrencyValue value={totalRetailSales.total_incentive || 0} size={14} />
                </View>
              </View>
            </View>

            {/* Store Performance Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Store-wise Sales</Text>
              <View style={styles.chartCard}>
                {totalRetailSales.store_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareTotalRetailChartData()}
                    barWidth={30}
                    spacing={15}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 9 }}
                    noOfSections={4}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No store data</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

            {/* Store Breakdown List - Clickable for drill-down */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏪 All Stores Performance</Text>
              <Text style={{ fontSize: 12, color: Colors.textSecondary, marginBottom: 8, paddingHorizontal: 0 }}>Tap a store to view employee sales</Text>
              <View style={styles.storeList}>
                {totalRetailSales.store_breakdown?.map((store: any, i: number) => (
                  <TouchableOpacity
                    key={store.branch_id}
                    style={styles.storeItem}
                    activeOpacity={0.7}
                    onPress={() => loadBranchDrilldown(store.branch_id)}
                    data-testid={`store-drilldown-${store.branch_id}`}
                    testID={`store-drilldown-${store.branch_id}`}
                  >
                    <View style={[styles.storeRank, i === 0 && styles.storeRankGold]}>
                      <Text style={styles.storeRankText}>#{i + 1}</Text>
                    </View>
                    <View style={styles.storeInfo}>
                      <Text style={styles.storeName}>{store.branch_name}</Text>
                      <Text style={styles.storeId}>{store.branch_id}</Text>
                    </View>
                    <View style={styles.storeSales}>
                      <CurrencyValue value={store.sales || 0} size={16} />
                    </View>
                    <Ionicons name="chevron-forward" size={18} color={Colors.textSecondary} />
                  </TouchableOpacity>
                ))}
              </View>
            </View>

            {/* Category Breakdown for Total Sales */}
            {categoryBreakdown && categoryBreakdown.breakdown?.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>💎 Total Sales by Category</Text>
                <View style={styles.categoryContainer}>
                  {categoryBreakdown.breakdown.map((cat: any, i: number) => (
                    <View key={cat.category || i} style={styles.categoryItem}>
                      <View style={[styles.categoryColor, { backgroundColor: cat.color || '#888' }]} />
                      <View style={styles.categoryInfo}>
                        <Text style={styles.categoryName}>{cat.display_name}</Text>
                        <Text style={styles.categoryPercentage}>{cat.percentage}%</Text>
                      </View>
                      <CurrencyValue value={cat.sales || 0} size={14} />
                    </View>
                  ))}
                </View>
              </View>
            )}
            </>
            )}

            {/* Store Performance Ranking for COO/Chairman */}
            {storeRanking.length > 0 && (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>🏆 Store Performance Ranking</Text>
                <View style={styles.card}>
                  {storeRanking.map((store: any, i: number) => (
                    <View key={store.branch_id} style={styles.storeRankRow}>
                      <Text style={[styles.storeRankNum, { color: i === 0 ? '#4CAF50' : i === 1 ? '#FF9800' : i === 2 ? '#F44336' : Colors.textSecondary }]}>#{store.rank}</Text>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.storeRankName}>{store.branch_name}</Text>
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{store.director_name} | {store.total_employees} emp</Text>
                      </View>
                      <View style={{ alignItems: 'flex-end' }}>
                        <Text style={styles.storeRankScore}>{store.avg_score}</Text>
                        <Text style={{ fontSize: 9, color: Colors.textSecondary }}>{store.submissions} reviews</Text>
                      </View>
                    </View>
                  ))}
                </View>
              </View>
            )}
          </>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>

      {/* Branch Drill-down Modal */}
      <Modal
        visible={showDrilldownModal}
        animationType="slide"
        transparent={true}
        onRequestClose={() => setShowDrilldownModal(false)}
      >
        <View style={styles.drilldownOverlay}>
          <View style={styles.drilldownModal}>
            {/* Modal Header */}
            <View style={styles.drilldownHeader}>
              <View style={{ flex: 1 }}>
                <Text style={styles.drilldownTitle} data-testid="drilldown-branch-name">
                  {branchDrilldown?.branch_name || 'Loading...'}
                </Text>
                <Text style={styles.drilldownSubtitle}>Employee Sales Breakdown</Text>
              </View>
              <TouchableOpacity
                style={styles.drilldownCloseBtn}
                onPress={() => setShowDrilldownModal(false)}
                data-testid="drilldown-close-btn"
              >
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>

            {/* Modal Content */}
            {drilldownLoading ? (
              <View style={styles.drilldownLoadingContainer}>
                <ActivityIndicator size="large" color={Colors.primary} />
                <Text style={styles.drilldownLoadingText}>Loading employee data...</Text>
              </View>
            ) : branchDrilldown?.employee_breakdown?.length > 0 ? (
              <ScrollView style={styles.drilldownScrollView} showsVerticalScrollIndicator={false}>
                {branchDrilldown.employee_breakdown.map((emp: any, i: number) => (
                  <View key={emp.employee_id} style={styles.drilldownEmpRow} data-testid={`drilldown-emp-${emp.employee_id}`}>
                    <View style={[styles.drilldownEmpRank, i === 0 && { backgroundColor: Colors.primary }]}>
                      <Text style={styles.drilldownEmpRankText}>#{i + 1}</Text>
                    </View>
                    <View style={styles.drilldownEmpInfo}>
                      <Text style={styles.drilldownEmpName}>{emp.name}</Text>
                      <Text style={styles.drilldownEmpId}>{emp.employee_id}</Text>
                    </View>
                    <View style={styles.drilldownEmpSales}>
                      <CurrencyValue value={emp.total_sales || 0} size={15} />
                      {emp.total_incentive > 0 && (
                        <View style={{ flexDirection: 'row', alignItems: 'center', marginTop: 2 }}>
                          <Text style={{ color: Colors.success, fontSize: 11 }}>+</Text>
                          <CurrencyValue value={emp.total_incentive} size={11} />
                        </View>
                      )}
                    </View>
                  </View>
                ))}
              </ScrollView>
            ) : (
              <View style={styles.drilldownLoadingContainer}>
                <Ionicons name="analytics-outline" size={48} color={Colors.textSecondary} />
                <Text style={styles.drilldownLoadingText}>No employee sales data found</Text>
              </View>
            )}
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
  loadingText: {
    color: Colors.textSecondary,
    marginTop: 12,
  },
  scrollView: {
    flex: 1,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 20,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  greeting: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  userName: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  notificationBtn: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  notificationBadge: {
    position: 'absolute',
    top: 0,
    right: 0,
    backgroundColor: Colors.primary,
    borderRadius: 10,
    minWidth: 18,
    height: 18,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  notificationBadgeText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: 'bold',
  },
  roleContainer: {
    backgroundColor: Colors.primary,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  roleText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  periodFilter: {
    flexDirection: 'row',
    paddingHorizontal: 20,
    marginBottom: 16,
    marginTop: 16,
    gap: 10,
  },
  periodBtn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    backgroundColor: Colors.cardBackground,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  periodBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  periodBtnText: {
    color: Colors.textSecondary,
    fontWeight: '600',
  },
  periodBtnTextActive: {
    color: Colors.white,
  },
  section: {
    paddingHorizontal: 20,
    marginBottom: 20,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  achievementCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: Colors.primary,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  achievementRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 16,
  },
  achievementItem: {
    alignItems: 'center',
  },
  achievementLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginBottom: 4,
  },
  achievementValue: {
    color: Colors.primary,
    fontSize: 28,
    fontWeight: 'bold',
  },
  achievementValueSmall: {
    color: Colors.textPrimary,
    fontSize: 18,
    fontWeight: '600',
  },
  progressContainer: {
    marginTop: 8,
  },
  progressBar: {
    height: 12,
    backgroundColor: Colors.border,
    borderRadius: 6,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: Colors.primary,
    borderRadius: 6,
  },
  progressText: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: 'bold',
    textAlign: 'center',
    marginTop: 8,
  },
  earningsCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 20,
    gap: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  earningsCardExpanded: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  earningsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    gap: 12,
  },
  earningsIconContainer: {
    width: 44,
    height: 44,
    borderRadius: 12,
    backgroundColor: Colors.backgroundLight,
    alignItems: 'center',
    justifyContent: 'center',
  },
  earningsRowInfo: {
    flex: 1,
  },
  earningsRowLabel: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  earningsRowDesc: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  earningsDivider: {
    height: 1,
    backgroundColor: Colors.border,
    marginVertical: 4,
  },
  earningsTotalRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingTop: 16,
    marginTop: 8,
    borderTopWidth: 2,
    borderTopColor: Colors.primary,
  },
  earningsTotalLabel: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  earningsInfo: {
    flex: 1,
  },
  earningsLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  earningsValue: {
    color: Colors.success,
    fontSize: 28,
    fontWeight: 'bold',
  },
  chartCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  chartNote: {
    color: Colors.textSecondary,
    fontSize: 10,
    textAlign: 'center',
    marginTop: 8,
  },
  chartNoteContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  chartNoteText: {
    color: Colors.textSecondary,
    fontSize: 10,
  },
  card: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  storeRankRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  storeRankNum: {
    width: 30,
    fontSize: 16,
    fontWeight: '800',
    textAlign: 'center',
  },
  storeRankName: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  storeRankScore: {
    fontSize: 16,
    fontWeight: '800',
    color: Colors.primary,
  },
  noDataText: {
    color: Colors.textSecondary,
    textAlign: 'center',
    padding: 40,
  },
  rankingCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  yourRank: {
    alignItems: 'center',
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    marginBottom: 16,
  },
  yourRankLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  yourRankValue: {
    color: Colors.primary,
    fontSize: 48,
    fontWeight: 'bold',
  },
  yourRankTotal: {
    color: Colors.textSecondary,
    fontSize: 12,
  },
  rankingList: {
    gap: 8,
  },
  rankItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    backgroundColor: Colors.background,
    borderRadius: 8,
  },
  rankItemHighlight: {
    backgroundColor: Colors.primaryLight,
    borderWidth: 1,
    borderColor: Colors.primary,
  },
  rankNumber: {
    width: 40,
    color: Colors.primary,
    fontWeight: 'bold',
  },
  rankName: {
    flex: 1,
    color: Colors.textPrimary,
  },
  rankSales: {
    color: Colors.success,
    fontWeight: 'bold',
  },
  totalRetailCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 24,
    alignItems: 'center',
    borderWidth: 2,
    borderColor: Colors.primary,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  totalRetailValue: {
    color: Colors.primary,
    fontSize: 36,
    fontWeight: 'bold',
  },
  totalRetailLabel: {
    color: Colors.textSecondary,
    fontSize: 14,
    marginTop: 8,
  },
  totalIncentiveRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 8,
  },
  employeeList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  employeeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  employeeRank: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  employeeRankText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  employeeAvatar: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: Colors.primary,
  },
  employeeInfo: {
    flex: 1,
    marginLeft: 12,
  },
  employeeName: {
    color: Colors.textPrimary,
    fontWeight: '600',
  },
  employeeId: {
    color: Colors.textSecondary,
    fontSize: 11,
  },
  employeeSales: {
    alignItems: 'flex-end',
  },
  employeeSalesValue: {
    color: Colors.primary,
    fontWeight: 'bold',
  },
  employeeIncentive: {
    color: Colors.success,
    fontSize: 11,
  },
  incentiveContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 2,
  },
  employeeIncentivePlus: {
    color: Colors.success,
    fontSize: 11,
    marginRight: 1,
  },
  storeList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  storeItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  storeRank: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  storeRankGold: {
    backgroundColor: Colors.primary,
  },
  storeRankText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  storeInfo: {
    flex: 1,
    marginLeft: 12,
  },
  storeName: {
    color: Colors.textPrimary,
    fontWeight: '600',
  },
  storeId: {
    color: Colors.textSecondary,
    fontSize: 11,
  },
  storeSales: {
    alignItems: 'flex-end',
  },
  storeSalesValue: {
    color: Colors.primary,
    fontWeight: 'bold',
    fontSize: 16,
  },
  // HR Dashboard Styles
  hrStatsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    gap: 12,
  },
  hrStatCard: {
    width: '48%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrStatValue: {
    color: Colors.textPrimary,
    fontSize: 28,
    fontWeight: 'bold',
    marginTop: 8,
  },
  hrStatLabel: {
    color: Colors.textSecondary,
    fontSize: 12,
    marginTop: 4,
  },
  hrAssessmentStats: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrAssessmentItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  hrAssessmentDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    marginRight: 12,
  },
  hrAssessmentLabel: {
    flex: 1,
    color: Colors.textSecondary,
    fontSize: 14,
  },
  hrAssessmentValue: {
    color: Colors.textPrimary,
    fontSize: 18,
    fontWeight: 'bold',
  },
  hrRoleList: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrRoleItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  hrRoleBadge: {
    width: 80,
    paddingVertical: 4,
    borderRadius: 4,
    alignItems: 'center',
  },
  hrRoleBadgeText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: 'bold',
  },
  hrRoleBar: {
    flex: 1,
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    marginHorizontal: 12,
    overflow: 'hidden',
  },
  hrRoleBarFill: {
    height: '100%',
    borderRadius: 4,
  },
  hrRoleCount: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: 'bold',
    width: 30,
    textAlign: 'right',
  },
  hrQuickActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-start',
    gap: 12,
  },
  hrActionBtn: {
    width: '31%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  hrActionText: {
    color: Colors.textPrimary,
    fontSize: 12,
    marginTop: 8,
    fontWeight: '600',
  },
  // Category Breakdown Styles
  categoryContainer: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  categoryItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  categoryColor: {
    width: 16,
    height: 16,
    borderRadius: 8,
    marginRight: 12,
  },
  categoryInfo: {
    flex: 1,
  },
  categoryName: {
    color: Colors.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },
  categoryPercentage: {
    color: Colors.textSecondary,
    fontSize: 11,
    marginTop: 2,
  },
  categoryValue: {
    color: Colors.primary,
    fontSize: 14,
    fontWeight: 'bold',
  },
  // COO Form Approval Styles
  approvalCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  approvalIconContainer: {
    width: 50,
    height: 50,
    borderRadius: 25,
    backgroundColor: Colors.primaryLight,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 14,
  },
  approvalContent: {
    flex: 1,
  },
  approvalTitle: {
    color: Colors.textPrimary,
    fontSize: 16,
    fontWeight: 'bold',
    marginBottom: 4,
  },
  approvalSubtext: {
    color: Colors.textSecondary,
    fontSize: 13,
  },
  rankingListTitle: {
    color: Colors.textSecondary,
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 8,
  },
  
  // ========== NEW PLATFORM DASHBOARD STYLES ==========
  
  // Platform Header
  platformHeader: {
    backgroundColor: Colors.cardBackground,
    paddingBottom: 16,
    borderBottomLeftRadius: 24,
    borderBottomRightRadius: 24,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.08,
    shadowRadius: 12,
    elevation: 5,
  },
  platformHeaderContent: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 12,
  },
  platformHeaderLeft: {
    flex: 1,
  },
  platformGreeting: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 2,
  },
  platformUserName: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  platformRoleBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
    alignSelf: 'flex-start',
    gap: 4,
  },
  platformRoleText: {
    color: Colors.white,
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  platformHeaderRight: {
    alignItems: 'flex-end',
  },
  platformNotificationBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: Colors.whisperWhite,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  platformNotificationBadge: {
    position: 'absolute',
    top: -2,
    right: -2,
    backgroundColor: Colors.error,
    borderRadius: 10,
    minWidth: 18,
    height: 18,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
    borderWidth: 2,
    borderColor: Colors.white,
  },
  platformNotificationBadgeText: {
    color: Colors.white,
    fontSize: 9,
    fontWeight: 'bold',
  },
  
  // Platform Welcome Card
  platformWelcomeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.primary,
    marginHorizontal: 16,
    marginTop: 4,
    paddingVertical: 16,
    paddingHorizontal: 20,
    borderRadius: 16,
    gap: 16,
  },
  platformWelcomeIcon: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  platformWelcomeLogoWrap: {
    width: 60,
    height: 60,
    borderRadius: 12,
    backgroundColor: Colors.white,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 6,
  },
  platformWelcomeLogo: {
    width: 48,
    height: 48,
  },
  platformWelcomeContent: {
    flex: 1,
  },
  platformWelcomeTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.white,
    marginBottom: 2,
  },
  platformWelcomeSubtitle: {
    fontSize: 12,
    color: 'rgba(255,255,255,0.85)',
  },
  
  // Quick Stats Row
  quickStatsRow: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
    marginHorizontal: 16,
    marginTop: 16,
    paddingVertical: 16,
    paddingHorizontal: 12,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  quickStatItem: {
    alignItems: 'center',
    flex: 1,
  },
  quickStatValue: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.primary,
  },
  quickStatLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  quickStatDivider: {
    width: 1,
    height: 36,
    backgroundColor: Colors.border,
  },
  
  // Platform Modules Section
  platformModulesSection: {
    paddingTop: 20,
    paddingHorizontal: 16,
  },
  platformSectionHeader: {
    marginBottom: 16,
  },
  platformSectionTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 2,
  },
  platformSectionSubtitle: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  platformModulesGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginBottom: 20,
  },
  
  // Platform Module Card
  platformModuleCard: {
    width: '48%',
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 8,
    elevation: 2,
    position: 'relative',
    minHeight: 120,
  } as any,
  platformModuleCardLarge: {
    minHeight: 140,
  },
  platformModuleCardDisabled: {
    opacity: 0.7,
  },
  platformModuleIconWrap: {
    width: 44,
    height: 44,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  platformModuleContent: {
    flex: 1,
  },
  platformModuleTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 4,
  },
  platformModuleDesc: {
    fontSize: 11,
    color: Colors.textSecondary,
    lineHeight: 15,
  },
  platformModuleArrow: {
    position: 'absolute',
    bottom: 12,
    right: 12,
    width: 28,
    height: 28,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  comingSoonBadgeLarge: {
    position: 'absolute',
    top: 12,
    right: 12,
    backgroundColor: Colors.warning,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  comingSoonBadgeText: {
    color: Colors.white,
    fontSize: 8,
    fontWeight: '700',
    letterSpacing: 0.3,
  },
  
  // Quick Access Cards (horizontal scroll)
  quickAccessCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 12,
    alignItems: 'center',
    minWidth: 80,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 10,
    position: 'relative',
  },
  quickAccessCardDisabled: {
    opacity: 0.6,
  },
  quickAccessIcon: {
    width: 36,
    height: 36,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  quickAccessTitle: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  quickAccessBadge: {
    position: 'absolute',
    top: 4,
    right: 4,
    backgroundColor: Colors.warning,
    paddingHorizontal: 4,
    paddingVertical: 1,
    borderRadius: 4,
  },
  quickAccessBadgeText: {
    color: Colors.white,
    fontSize: 7,
    fontWeight: '700',
  },
  
  // Legacy Module Card Styles (for backward compatibility)
  moduleCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    alignItems: 'center',
    minWidth: 90,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 12,
    position: 'relative',
  },
  moduleCardDisabled: {
    opacity: 0.6,
  },
  moduleIconContainer: {
    width: 44,
    height: 44,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  moduleTitle: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
    textAlign: 'center',
  },
  comingSoonBadge: {
    position: 'absolute',
    top: 4,
    right: 4,
    backgroundColor: Colors.warning,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
  },
  comingSoonText: {
    color: Colors.white,
    fontSize: 8,
    fontWeight: '700',
  },
  modulesSection: {
    paddingVertical: 12,
  },
  modulesSectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
    paddingHorizontal: 20,
    marginBottom: 12,
  },
  modulesContainer: {
    paddingHorizontal: 16,
  },
  
  // Incentive Widget Styles
  incentiveWidget: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  incentiveWidgetHeader: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    alignItems: 'center',
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  incentiveWidgetStat: {
    alignItems: 'center',
    flex: 1,
  },
  incentiveWidgetValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.primary,
  },
  incentiveWidgetLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  incentiveWidgetDivider: {
    width: 1,
    height: 40,
    backgroundColor: Colors.border,
  },
  incentiveWidgetFooter: {
    marginTop: 12,
    gap: 8,
  },
  incentiveWidgetRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  incentiveWidgetFooterLabel: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  incentiveWidgetFooterValue: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  incentiveWidgetBalance: {
    marginTop: 8,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  incentiveWidgetBalanceLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  incentiveWidgetBalanceValue: {
    fontSize: 18,
    fontWeight: '700',
    color: '#4CAF50',
  },
  incentiveWidgetTapHint: {
    marginTop: 12,
    alignItems: 'center',
  },
  incentiveWidgetTapHintText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
  },
  // SOP Tracker Widget Styles
  sopTrackerWidget: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sopTrackerHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  sopProgressCircle: {
    width: 60,
    height: 60,
    borderRadius: 30,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 16,
    borderWidth: 3,
    borderColor: Colors.primary,
  },
  sopProgressPercent: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.primary,
  },
  sopTrackerStats: {
    flex: 1,
  },
  sopStatRow: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 4,
    gap: 6,
  },
  sopStatText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  sopCompleteBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.success,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
    alignSelf: 'flex-start',
    marginTop: 4,
    gap: 4,
  },
  sopCompleteBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#FFFFFF',
  },
  sopProgressBarContainer: {
    marginBottom: 12,
  },
  sopProgressBar: {
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    overflow: 'hidden',
  },
  sopProgressFill: {
    height: '100%',
    borderRadius: 4,
  },
  sopPendingList: {
    backgroundColor: Colors.background,
    borderRadius: 8,
    padding: 12,
    marginBottom: 8,
  },
  sopPendingTitle: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  sopPendingItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 6,
    gap: 8,
  },
  sopPendingDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: Colors.warning,
  },
  sopPendingText: {
    fontSize: 12,
    color: Colors.textSecondary,
    flex: 1,
  },
  sopPendingMore: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
    marginTop: 4,
  },
  sopTrackerTapHint: {
    alignItems: 'center',
    marginTop: 4,
  },
  sopTrackerTapHintText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
  },
  // Daily Tasks Widget Styles
  dailyTasksWidget: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  dailyTasksHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
  },
  dailyTasksCircle: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: Colors.primary + '15',
    justifyContent: 'center',
    alignItems: 'center',
    marginRight: 16,
    borderWidth: 4,
    borderColor: Colors.primary,
  },
  dailyTasksCircleComplete: {
    backgroundColor: Colors.success + '15',
    borderColor: Colors.success,
  },
  dailyTasksPercent: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.primary,
  },
  dailyTasksPercentComplete: {
    color: Colors.success,
  },
  dailyTasksStats: {
    flex: 1,
    flexDirection: 'row',
    justifyContent: 'space-around',
  },
  dailyTasksStatRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  dailyTasksStatValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  dailyTasksStatLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  dailyTasksProgressBar: {
    height: 8,
    backgroundColor: Colors.border,
    borderRadius: 4,
    overflow: 'hidden',
    marginBottom: 12,
  },
  dailyTasksProgressFill: {
    height: '100%',
    borderRadius: 4,
  },
  dailyTasksCompleteBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.success + '15',
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 8,
    gap: 8,
  },
  dailyTasksCompleteText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.success,
  },
  dailyTasksTapHint: {
    alignItems: 'center',
  },
  dailyTasksTapHintText: {
    fontSize: 11,
    color: Colors.primary,
    fontWeight: '500',
  },
  // Celebrations Banner Styles
  celebrationsBanner: {
    marginHorizontal: 16,
    marginBottom: 16,
    borderRadius: 16,
    overflow: 'hidden',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 4,
    elevation: 3,
  },
  celebrationsGradient: {
    padding: 16,
  },
  celebrationsContent: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 12,
  },
  celebrationsIcon: {
    fontSize: 32,
  },
  celebrationsText: {
    flex: 1,
  },
  celebrationsTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: '#5D4037',
    marginBottom: 8,
  },
  celebrationsList: {
    gap: 4,
  },
  celebrationItem: {
    fontSize: 13,
    color: '#5D4037',
    fontWeight: '500',
  },
  // Branch Drill-down Modal Styles
  drilldownOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  drilldownModal: {
    backgroundColor: Colors.cardBackground,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    maxHeight: '85%',
    minHeight: '40%',
    paddingBottom: 20,
  },
  drilldownHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingTop: 20,
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  drilldownTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  drilldownSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  drilldownCloseBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.background,
    alignItems: 'center',
    justifyContent: 'center',
  },
  drilldownLoadingContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 60,
    gap: 12,
  },
  drilldownLoadingText: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  drilldownScrollView: {
    paddingHorizontal: 16,
    paddingTop: 8,
  },
  drilldownEmpRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    paddingHorizontal: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  drilldownEmpRank: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: Colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  drilldownEmpRankText: {
    color: Colors.white,
    fontWeight: 'bold',
    fontSize: 12,
  },
  drilldownEmpInfo: {
    flex: 1,
    marginLeft: 12,
  },
  drilldownEmpName: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  drilldownEmpId: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 1,
  },
  drilldownEmpSales: {
    alignItems: 'flex-end',
  },
  // Team Dashboard Styles
  teamSummaryRow: {
    flexDirection: 'row',
    gap: 8,
  },
  teamStatCard: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 12,
    borderLeftWidth: 3,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  teamStatValue: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  teamStatLabel: {
    fontSize: 10,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  teamTicketRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    gap: 10,
  },
  teamTicketPriority: {
    width: 28,
    height: 28,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  teamTicketPriorityText: {
    color: '#FFF',
    fontSize: 12,
    fontWeight: '700',
  },
  teamTicketTitle: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  teamTicketMeta: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 1,
  },
  teamTicketBadge: {
    backgroundColor: '#FEF3C7',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 4,
  },
  teamTicketBadgeText: {
    fontSize: 9,
    fontWeight: '700',
  },
  teamMemberRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
    gap: 10,
  },
  teamMemberAvatar: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: Colors.backgroundLight,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  teamMemberAvatarImg: {
    width: 36,
    height: 36,
    borderRadius: 18,
  },
  teamMemberName: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  teamMemberMeta: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 1,
  },
  teamMemberStats: {
    flexDirection: 'row',
    gap: 4,
  },
  teamMemberBadge: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  teamMemberBadgeText: {
    fontSize: 10,
    fontWeight: '700',
  },
});
