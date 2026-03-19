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
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuthStore } from '../../store/authStore';
import { api, notificationsAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import { BarChart, PieChart } from 'react-native-gifted-charts';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';

const screenWidth = Dimensions.get('window').width;
const isLargeScreen = screenWidth > 768;

// Module definitions for the Nishka One platform dashboard
const PLATFORM_MODULES = [
  { 
    key: 'sop', 
    icon: 'document-text-outline', 
    title: 'SOP Compliance', 
    description: 'Standard operating procedures & checklists',
    color: '#3F51B5', 
    bgGradient: ['#3F51B5', '#7986CB'],
    route: '/modules/sop-hub', 
    roles: ['all'],
    priority: 0.5
  },
  { 
    key: 'hrms', 
    icon: 'people-outline', 
    title: 'HR & Team', 
    description: 'Manage employees, roles & hierarchy',
    color: '#C04365', 
    bgGradient: ['#C04365', '#D98CA0'],
    route: '/modules/hr-hub', 
    roles: ['hr', 'superadmin', 'coo', 'chairman'],
    priority: 1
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
    priority: 1.5
  },
  { 
    key: 'forms', 
    icon: 'document-text-outline', 
    title: 'Forms & Reviews', 
    description: 'Performance assessments & forms',
    color: '#36121B', 
    bgGradient: ['#36121B', '#967E84'],
    route: '/modules/forms-hub', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'director', 'manager'],
    priority: 2
  },
  { 
    key: 'sales', 
    icon: 'trending-up-outline', 
    title: 'Sales Dashboard', 
    description: 'Track sales & performance metrics',
    color: '#4CAF50', 
    bgGradient: ['#4CAF50', '#81C784'],
    route: '/hr/score-dashboard', 
    roles: ['all'],
    priority: 3
  },
  { 
    key: 'incentives', 
    icon: 'trophy-outline', 
    title: 'Incentives', 
    description: 'Scheme incentives & bonuses',
    color: '#D4AF37', 
    bgGradient: ['#D4AF37', '#F5D78E'],
    route: '/hr/scheme-incentives', 
    roles: ['hr', 'director', 'coo', 'chairman', 'superadmin'],
    priority: 4
  },
  { 
    key: 'attendance', 
    icon: 'calendar-outline', 
    title: 'Attendance', 
    description: 'Time tracking & leave management',
    color: '#2196F3', 
    bgGradient: ['#2196F3', '#64B5F6'],
    route: null, 
    roles: ['all'], 
    comingSoon: true,
    priority: 5
  },
  { 
    key: 'tasks', 
    icon: 'checkbox-outline', 
    title: 'Task Management', 
    description: 'Assign & track daily tasks',
    color: '#967E84', 
    bgGradient: ['#967E84', '#C4B8BB'],
    route: null, 
    roles: ['all'], 
    comingSoon: true,
    priority: 6
  },
  { 
    key: 'tickets', 
    icon: 'ticket-outline', 
    title: 'Support Tickets', 
    description: 'IT helpdesk & issue tracking',
    color: '#9C27B0', 
    bgGradient: ['#9C27B0', '#CE93D8'],
    route: '/modules/tickets-hub', 
    roles: ['all'], 
    comingSoon: false,
    priority: 7
  },
  { 
    key: 'appraisals', 
    icon: 'ribbon-outline', 
    title: 'Appraisals', 
    description: 'Annual reviews & promotions',
    color: '#D98CA0', 
    bgGradient: ['#D98CA0', '#F3C3D0'],
    route: '/hr/annual-summary', 
    roles: ['hr', 'superadmin', 'coo', 'chairman'],
    priority: 8
  },
  { 
    key: 'quarterly', 
    icon: 'stats-chart-outline', 
    title: 'Quarterly Reviews', 
    description: 'Qualitative performance reviews',
    color: '#FF9800', 
    bgGradient: ['#FF9800', '#FFCC80'],
    route: '/hr/quarterly-reviews', 
    roles: ['hr', 'superadmin', 'coo', 'chairman'],
    priority: 9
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
    priority: 10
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
    priority: 11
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
    priority: 12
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
    {!comingSoon && (
      <View style={[styles.platformModuleArrow, { backgroundColor: color + '20' }]}>
        <Ionicons name="chevron-forward" size={18} color={color} />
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
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [modulePermissions, setModulePermissions] = useState<{ [key: string]: boolean }>({});
  const [myIncentives, setMyIncentives] = useState<any>(null);
  const [sopStatus, setSopStatus] = useState<any>(null);
  const [dailyTaskStats, setDailyTaskStats] = useState<any>(null);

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
      const response = await notificationsAPI.getNotifications(user.employee_id, true);
      setUnreadNotifications(response.data.unread_count || 0);
    } catch (error) {
      console.error('Failed to load notification count:', error);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadNotificationCount();
    loadModulePermissions();
    loadMyIncentives();
    loadSopStatus();
    loadDailyTaskStats();
  }, [loadNotificationCount, loadModulePermissions, loadMyIncentives, loadSopStatus, loadDailyTaskStats]);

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
      'tasks': 'tasks',
      'tickets': 'tickets',
      'appraisals': 'appraisals',
      'quarterly': 'quarterly',
      'workflows': 'workflows',
      'reports': 'reports',
      'incidents': 'incidents',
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
      if (role === 'employee') {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for employee
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Manager Dashboard - Can see team details
      if (role === 'manager') {
        const salesRes = await api.get(`/sales/employee/${user.employee_id}?period=${period}`);
        setSalesData(salesRes.data);
        
        const rankingRes = await api.get(`/sales/team-ranking/${user.employee_id}`);
        setRanking(rankingRes.data);
        
        // Category breakdown for manager
        const catRes = await api.get(`/sales/by-category?employee_id=${user.employee_id}&period=${period}`);
        setCategoryBreakdown(catRes.data);
      }
      
      // Director Dashboard - Store Sales
      if (role === 'director' && user.branch_id) {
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
      
      // COO/HOD/Chairman - Total Retail Sales (NOT HR)
      if (['coo', 'hod', 'chairman'].includes(role)) {
        const totalRes = await api.get(`/sales/total-retail?period=${period}`);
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
        
        // Also load total retail sales
        const totalRes = await api.get(`/sales/total-retail?period=${period}`);
        setTotalRetailSales(totalRes.data);
        
        // Category breakdown for all stores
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
  }, [user, period]);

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
  const canSeePeriodFilters = ['director', 'coo', 'hod', 'chairman'].includes(user?.role || '');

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
                <Text style={styles.platformRoleText}>{user?.role?.toUpperCase()}</Text>
              </View>
            </View>
            <View style={styles.platformHeaderRight}>
              <TouchableOpacity 
                style={styles.platformNotificationBtn} 
                onPress={() => router.push('/notifications')}
                data-testid="notification-btn"
              >
                <Ionicons name="notifications-outline" size={24} color={Colors.primaryDark} />
                {unreadNotifications > 0 && (
                  <View style={styles.platformNotificationBadge}>
                    <Text style={styles.platformNotificationBadgeText}>
                      {unreadNotifications > 99 ? '99+' : unreadNotifications}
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
              <Text style={styles.platformWelcomeSubtitle}>Your All-in-One Business Operations Hub</Text>
            </View>
          </View>
        </View>

        {/* Quick Stats Row - Only for HR/SuperAdmin */}
        {['hr', 'superadmin'].includes(user?.role || '') && hrDashboard && (
          <View style={styles.quickStatsRow}>
            <View style={styles.quickStatItem}>
              <Text style={styles.quickStatValue}>{hrDashboard.employee_stats?.total || 0}</Text>
              <Text style={styles.quickStatLabel}>Employees</Text>
            </View>
            <View style={styles.quickStatDivider} />
            <View style={styles.quickStatItem}>
              <Text style={styles.quickStatValue}>{hrDashboard.organization?.branches || 0}</Text>
              <Text style={styles.quickStatLabel}>Branches</Text>
            </View>
            <View style={styles.quickStatDivider} />
            <View style={styles.quickStatItem}>
              <Text style={styles.quickStatValue}>{hrDashboard.assessment_stats?.published_forms || 0}</Text>
              <Text style={styles.quickStatLabel}>Active Forms</Text>
            </View>
          </View>
        )}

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

        {/* Daily Tasks Widget - For employees with tasks */}
        {dailyTaskStats && dailyTaskStats.total > 0 && (
          <TouchableOpacity 
            style={styles.section}
            onPress={() => router.push('/(tabs)/tasks')}
            activeOpacity={0.8}
            testID="daily-tasks-widget"
          >
            <Text style={styles.sectionTitle}>✅ Today's Tasks</Text>
            <View style={styles.dailyTasksWidget}>
              {/* Progress Circle and Stats */}
              <View style={styles.dailyTasksHeader}>
                <View style={[
                  styles.dailyTasksCircle,
                  dailyTaskStats.percentage === 100 && styles.dailyTasksCircleComplete
                ]}>
                  <Text style={[
                    styles.dailyTasksPercent,
                    dailyTaskStats.percentage === 100 && styles.dailyTasksPercentComplete
                  ]}>
                    {dailyTaskStats.percentage}%
                  </Text>
                </View>
                <View style={styles.dailyTasksStats}>
                  <View style={styles.dailyTasksStatRow}>
                    <Ionicons name="checkmark-circle" size={18} color={Colors.success} />
                    <Text style={styles.dailyTasksStatValue}>{dailyTaskStats.completed}</Text>
                    <Text style={styles.dailyTasksStatLabel}>done</Text>
                  </View>
                  <View style={styles.dailyTasksStatRow}>
                    <Ionicons name="time-outline" size={18} color={Colors.warning} />
                    <Text style={styles.dailyTasksStatValue}>{dailyTaskStats.pending}</Text>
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
                      width: `${dailyTaskStats.percentage}%`,
                      backgroundColor: dailyTaskStats.percentage === 100 ? Colors.success : Colors.primary
                    }
                  ]} 
                />
              </View>

              {/* Complete Banner */}
              {dailyTaskStats.percentage === 100 && dailyTaskStats.total > 0 ? (
                <View style={styles.dailyTasksCompleteBanner}>
                  <Ionicons name="trophy" size={16} color="#FFD700" />
                  <Text style={styles.dailyTasksCompleteText}>All tasks completed!</Text>
                </View>
              ) : (
                <View style={styles.dailyTasksTapHint}>
                  <Text style={styles.dailyTasksTapHintText}>Tap to complete your tasks →</Text>
                </View>
              )}
            </View>
          </TouchableOpacity>
        )}

        {/* SOP Compliance Tracker - For all users */}
        {sopStatus && sopStatus.total_applicable > 0 && (
          <TouchableOpacity 
            style={styles.section}
            onPress={() => router.push('/(tabs)/sops')}
            activeOpacity={0.8}
            testID="sop-tracker-widget"
          >
            <Text style={styles.sectionTitle}>📋 SOP Compliance</Text>
            <View style={styles.sopTrackerWidget}>
              {/* Progress Header */}
              <View style={styles.sopTrackerHeader}>
                <View style={styles.sopProgressCircle}>
                  <Text style={styles.sopProgressPercent}>{sopStatus.completion_percentage}%</Text>
                </View>
                <View style={styles.sopTrackerStats}>
                  <View style={styles.sopStatRow}>
                    <Ionicons name="checkmark-circle" size={16} color={Colors.success} />
                    <Text style={styles.sopStatText}>
                      {sopStatus.total_acknowledged} of {sopStatus.total_applicable} SOPs completed
                    </Text>
                  </View>
                  {sopStatus.pending > 0 && (
                    <View style={styles.sopStatRow}>
                      <Ionicons name="time-outline" size={16} color={Colors.warning} />
                      <Text style={styles.sopStatText}>{sopStatus.pending} pending</Text>
                    </View>
                  )}
                  {sopStatus.is_complete && (
                    <View style={styles.sopCompleteBadge}>
                      <Ionicons name="ribbon" size={14} color="#FFFFFF" />
                      <Text style={styles.sopCompleteBadgeText}>All Complete!</Text>
                    </View>
                  )}
                </View>
              </View>

              {/* Progress Bar */}
              <View style={styles.sopProgressBarContainer}>
                <View style={styles.sopProgressBar}>
                  <View 
                    style={[
                      styles.sopProgressFill, 
                      { 
                        width: `${sopStatus.completion_percentage}%`,
                        backgroundColor: sopStatus.is_complete ? Colors.success : Colors.primary
                      }
                    ]} 
                  />
                </View>
              </View>

              {/* Pending SOPs List */}
              {sopStatus.pending_sops && sopStatus.pending_sops.length > 0 && (
                <View style={styles.sopPendingList}>
                  <Text style={styles.sopPendingTitle}>Pending SOPs:</Text>
                  {sopStatus.pending_sops.slice(0, 3).map((sop: any) => (
                    <View key={sop.sop_code} style={styles.sopPendingItem}>
                      <View style={styles.sopPendingDot} />
                      <Text style={styles.sopPendingText} numberOfLines={1}>{sop.title}</Text>
                    </View>
                  ))}
                  {sopStatus.pending > 3 && (
                    <Text style={styles.sopPendingMore}>+{sopStatus.pending - 3} more</Text>
                  )}
                </View>
              )}

              <View style={styles.sopTrackerTapHint}>
                <Text style={styles.sopTrackerTapHintText}>Tap to view all SOPs →</Text>
              </View>
            </View>
          </TouchableOpacity>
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

            {/* Earnings Card */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>💰 Your Earnings</Text>
              <View style={styles.earningsCard}>
                <Text style={{ fontSize: 28 }}>💰</Text>
                <View style={styles.earningsInfo}>
                  <Text style={styles.earningsLabel}>Incentive Earned This Month</Text>
                  <CurrencyValue value={salesData.total_incentive || 0} size={28} />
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

            {/* Sales Chart */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📈 Daily Sales (Last 7 Days)</Text>
              <View style={styles.chartCard}>
                {salesData.daily_breakdown?.length > 0 ? (
                  <BarChart
                    data={prepareSalesChartData()}
                    barWidth={28}
                    spacing={16}
                    roundedTop
                    hideRules
                    xAxisThickness={0}
                    yAxisThickness={0}
                    yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    xAxisLabelTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                    noOfSections={4}
                    maxValue={Math.max(...prepareSalesChartData().map((d: any) => d.value)) * 1.2}
                    isAnimated
                  />
                ) : (
                  <Text style={styles.noDataText}>No sales data available</Text>
                )}
                <View style={styles.chartNoteContainer}>
                  <Text style={styles.chartNoteText}>Values in </Text>
                  <DirhamSymbol size={10} />
                  <Text style={styles.chartNoteText}> thousands</Text>
                </View>
              </View>
            </View>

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

            {/* My Scheme Incentives Widget - For all employees */}
            {myIncentives && myIncentives.total_schemes_enrolled > 0 && (
              <TouchableOpacity 
                style={styles.section}
                onPress={() => router.push('/hr/scheme-incentives')}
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
        {user?.role === 'director' && storeSales && (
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
                        <Text style={{ fontSize: 10, color: Colors.textSecondary }}>{emp.role.toUpperCase()}</Text>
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
        {['coo', 'hod', 'chairman'].includes(user?.role || '') && totalRetailSales && (
          <>
            {/* COO Form Approval Quick Action */}
            {user?.role === 'coo' && (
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

            {/* Total Retail Overview */}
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

            {/* Store Breakdown List */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>🏪 All Stores Performance</Text>
              <View style={styles.storeList}>
                {totalRetailSales.store_breakdown?.map((store: any, i: number) => (
                  <View key={store.branch_id} style={styles.storeItem}>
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
                  </View>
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

        {/* ============ HR / SUPER ADMIN DASHBOARD ============ */}
        {['hr', 'superadmin'].includes(user?.role || '') && hrDashboard && (
          <>
            {/* Organization Overview */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>👥 Organization Overview</Text>
              <View style={styles.hrStatsGrid}>
                <View style={styles.hrStatCard} data-testid="stat-total-employees">
                  <Text style={{ fontSize: 28 }}>👥</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.employee_stats?.total || 0}</Text>
                  <Text style={styles.hrStatLabel}>Total Employees</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-branches">
                  <Text style={{ fontSize: 28 }}>🏢</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.organization?.branches || 0}</Text>
                  <Text style={styles.hrStatLabel}>Branches</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-departments">
                  <Text style={{ fontSize: 28 }}>📊</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.organization?.departments || 0}</Text>
                  <Text style={styles.hrStatLabel}>Departments</Text>
                </View>
                <View style={styles.hrStatCard} data-testid="stat-active-forms">
                  <Text style={{ fontSize: 28 }}>📄</Text>
                  <Text style={styles.hrStatValue}>{hrDashboard.assessment_stats?.published_forms || 0}</Text>
                  <Text style={styles.hrStatLabel}>Active Forms</Text>
                </View>
              </View>
            </View>

            {/* Assessment Stats */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📋 Assessment Status</Text>
              <View style={styles.hrAssessmentStats}>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#F39C12' }]} />
                  <Text style={styles.hrAssessmentLabel}>Pending Assessments</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.pending_assessments || 0}</Text>
                </View>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#E74C3C' }]} />
                  <Text style={styles.hrAssessmentLabel}>Awaiting Review</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.pending_reviews || 0}</Text>
                </View>
                <View style={styles.hrAssessmentItem}>
                  <View style={[styles.hrAssessmentDot, { backgroundColor: '#2ECC71' }]} />
                  <Text style={styles.hrAssessmentLabel}>Total Forms</Text>
                  <Text style={styles.hrAssessmentValue}>{hrDashboard.assessment_stats?.total_forms || 0}</Text>
                </View>
              </View>
            </View>

            {/* Employee Distribution by Role */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>📊 Employees by Role</Text>
              <View style={styles.hrRoleList}>
                {hrDashboard.employee_stats?.by_role && Object.entries(hrDashboard.employee_stats.by_role).map(([role, count]) => (
                  <View key={role} style={styles.hrRoleItem}>
                    <View style={[styles.hrRoleBadge, { backgroundColor: getRoleColor(role) }]}>
                      <Text style={styles.hrRoleBadgeText}>{role.toUpperCase()}</Text>
                    </View>
                    <View style={styles.hrRoleBar}>
                      <View 
                        style={[
                          styles.hrRoleBarFill, 
                          { 
                            width: `${Math.min((Number(count) / (hrDashboard.employee_stats?.total || 1)) * 100, 100)}%`,
                            backgroundColor: getRoleColor(role)
                          }
                        ]} 
                      />
                    </View>
                    <Text style={styles.hrRoleCount}>{String(count)}</Text>
                  </View>
                ))}
              </View>
            </View>

            {/* Quick Actions */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Quick Actions</Text>
              <View style={styles.hrQuickActions}>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/create-user')}>
                  <Text style={{ fontSize: 22 }}>➕</Text>
                  <Text style={styles.hrActionText}>Add Employee</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/users')}>
                  <Text style={{ fontSize: 22 }}>👥</Text>
                  <Text style={styles.hrActionText}>Manage Users</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/forms')}>
                  <Text style={{ fontSize: 22 }}>📋</Text>
                  <Text style={styles.hrActionText}>View Forms</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/departments')}>
                  <Text style={{ fontSize: 22 }}>📊</Text>
                  <Text style={styles.hrActionText}>Departments</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/metrics')}>
                  <Text style={{ fontSize: 22 }}>📈</Text>
                  <Text style={styles.hrActionText}>Add Metrics</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.hrActionBtn} onPress={() => router.push('/hr/publish-form')}>
                  <Text style={{ fontSize: 22 }}>📤</Text>
                  <Text style={styles.hrActionText}>Publish Form</Text>
                </TouchableOpacity>
              </View>
            </View>
          </>
        )}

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
    fontSize: 22,
    fontWeight: 'bold',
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
});
