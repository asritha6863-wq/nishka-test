import React, { useEffect, useState, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Image,
  Platform,
  useWindowDimensions,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { LinearGradient } from 'expo-linear-gradient';
import { useAuthStore } from '../../store/authStore';
import { PasswordGoLiveBanner } from '../../components/home/PasswordGoLiveBanner';
import { PushAlertsCard } from '../../components/PushAlertsCard';
import { AppUpdateBanner } from '../../components/home/AppUpdateBanner';
import { FormProgressHomeCard } from '../../components/forms/FormProgressHomeCard';
import { RouteQueueHomeCard } from '../../components/forms/RouteQueueHomeCard';
import { PrivateAnswersHomeCard } from '../../components/forms/PrivateAnswersHomeCard';
import { useNotificationStore } from '../../store/notificationStore';
import { useTaskBadgeStore } from '../../store/taskBadgeStore';
import { useModulesStore } from '../../store/modulesStore';
import { api } from '../../services/api';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { LeadershipAlertsCard } from '../../components/LeadershipAlertsCard';
import { MyConversionCard } from '../../components/MyConversionCard';
import { SecurityTodayCard } from '../../components/SecurityTodayCard';
import { DeliveryTickBoardCard } from '../../components/DeliveryTickBoardCard';
import { EscalationBoardCard } from '../../components/home/EscalationBoardCard';
import { MyReadStreakCard } from '../../components/MyReadStreakCard';
import { MyRequisitionsCard } from '../../components/MyRequisitionsCard';
import { PunchCard } from '../../components/PunchCard';
import { MyDutyCard } from '../../components/MyDutyCard';
import { MyAssetsCard } from '../../components/assets/MyAssetsCard';
import { SignaturesPendingCard } from '../../components/SignaturesPendingCard';
import { LicenceRenewalsCard } from '../../components/home/LicenceRenewalsCard';
import { SpendCard } from '../../components/SpendCard';
import { ChatButton } from '../../components/chat/ChatButton';
import { DesktopHome } from '../../components/home/DesktopHome';
import { DeptBudgetCard } from '../../components/home/DeptBudgetCard';
import { MyWorkCard } from '../../components/home/MyWorkCard';
import { TasksTodayCard } from '../../components/tasks/TasksTodayCard';

// Module definitions for the Nishka One platform dashboard
const PLATFORM_MODULES = [
  {
    key: 'ai-search', icon: 'sparkles-outline', title: 'Nishka AI',
    description: 'Chat about sales, walk-ins, incentives, scheme customers & SOP policies',
    color: '#7C3AED', route: '/ai/assistant',
    roles: ['superadmin', 'coo', 'chairman', 'md', 'director', 'cluster_director', 'zonal_director', 'hr'], priority: 0.5
  },
  { 
    key: 'sop', icon: 'document-text-outline', title: 'SOP Platform', 
    description: 'SOPs, compliance tracking & checklists',
    color: '#3F51B5', route: '/modules/sop-hub', roles: ['all'], priority: 1
  },
  { 
    key: 'hrms', icon: 'people-outline', title: 'HR & Team', 
    description: 'Forms, reviews, attendance & employees',
    color: '#C04365', route: '/modules/hr-hub', roles: ['all'], priority: 2
  },
  {
    key: 'hr-module', icon: 'briefcase-outline', title: 'HR Module',
    description: 'Vacancies, hiring, interviews & your HR tasks',
    color: '#7B1E3A', route: '/hr/module', roles: ['all'], priority: 2.1
  },
  {
    key: 'chairman-report', icon: 'mic-outline', title: "Chairman's report",
    description: 'Everything that needs you, in text and voice',
    color: '#5B2A86', route: '/chairman/report', roles: ['superadmin', 'chairman', 'md'], priority: 0.5
  },
  {
    key: 'internal-control', icon: 'shield-checkmark-outline', title: 'Internal Control',
    description: 'Budgets, purchase checks, projects & audit views',
    color: '#1F5F5B', route: '/ic', roles: ['superadmin', 'chairman', 'md'], priority: 2.2
  },
  { 
    key: 'tickets', icon: 'ticket-outline', title: 'Helpdesk', 
    description: 'Support tickets & requests',
    color: '#9C27B0', route: '/modules/tickets-hub', roles: ['all'], priority: 4
  },
  {
    key: 'training', icon: 'school-outline', title: 'Training',
    description: 'Your trainings, the calendar & attendance',
    color: '#B45309', route: '/training', roles: ['all'], priority: 4.2
  },
  { 
    key: 'sales-turnover', icon: 'trending-up-outline', title: 'Sales & Turnover', 
    description: 'Store sales, ranking & performance',
    color: '#1565C0', route: '/(tabs)/sales', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'md', 'director', 'cluster_director', 'zonal_director', 'manager', 'hod'], priority: 4.5
  },
  { 
    key: 'form-scores', icon: 'bar-chart-outline', title: 'Form Scores', 
    description: 'View employee form scores by branch',
    color: '#4CAF50', route: '/hr/score-dashboard', 
    roles: ['hr', 'superadmin', 'coo', 'chairman', 'director', 'cluster_director', 'zonal_director'], priority: 5
  },
  { 
    key: 'incentives', icon: 'trophy-outline', title: 'Incentives', 
    description: 'Scheme incentives & bonuses',
    color: '#D4AF37', route: '/incentives', roles: ['all'], priority: 6
  },
  { 
    key: 'attendance', icon: 'time-outline', title: 'Attendance, Leave & Payslips', 
    description: 'Punch in / out, leave & payslips',
    // pt.447 — right after Ask Nishka (first tile for staff without it) so punch-in is one tap from the home screen
    color: '#0288D1', route: '/attendance', roles: ['all'], priority: 0.6
  },
  {
    // pt.634 — My Duty for every employee: own published duties + duty swaps (Permission Center → My Duty: View / Swap duty)
    key: 'my-duty', icon: 'calendar-number-outline', title: 'My Duty',
    description: 'Your shifts, weekly off & duty swaps',
    color: '#4338CA', route: '/attendance/my-roster', roles: ['all'], priority: 0.7
  },
  {
    // pt.526 — salaries from one Excel sheet (Permission Center 'Employee Salaries': HR / Super Admin / 007 by default)
    key: 'salaries', icon: 'cash-outline', title: 'Employee Salaries',
    description: 'Salary sheet upload & list',
    color: '#047857', route: '/payroll/salaries', roles: ['hr', 'superadmin'], priority: 6.3
  },
  {
    // pt.418 — Duty Roster planning for store managers / Store Directors / HR (shown only to people with roster authority — server rule)
    key: 'duty-roster', icon: 'calendar-outline', title: 'Duty Roster',
    description: 'Plan shifts, approve, swaps & attendance match',
    color: '#5B21B6', route: '/duty-roster',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.25
  },
  { 
    key: 'crm', icon: 'people-circle-outline', title: 'CRM', 
    description: 'Customer relationships & lead tracking',
    color: '#E91E63', route: '/crm', roles: ['all'], priority: 6.4
  },
  { 
    key: 'walk-ins', icon: 'footsteps-outline', title: 'Walk-In Tracker', 
    description: 'Foot traffic analytics & peak hours',
    color: '#FF6F00', route: '/walk-ins', 
    roles: ['all'], priority: 6.45
  },
  { 
    key: 'branch-performance', icon: 'analytics-outline', title: 'Branch Performance', 
    description: 'Sales, GP & scheme breakdown',
    color: '#00897B', route: '/director/scheme-performance', 
    roles: ['director', 'cluster_director', 'zonal_director'], priority: 6.5
  },
  {
    key: 'branch-compare', icon: 'git-compare-outline', title: 'Compare Branches',
    description: 'Head-to-head Sales / GP / Schemes',
    color: '#6366F1', route: '/director/branch-compare',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.51
  },
  {
    key: 'top-salespeople', icon: 'trophy-outline', title: 'Top Salespeople',
    description: 'Company-wide leaderboard',
    color: '#F59E0B', route: '/director/top-salespeople',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.52
  },
  {
    key: 'my-team', icon: 'people-outline', title: 'My Team',
    description: 'Everyone you own — sales vs target at a glance',
    color: '#0EA5E9', route: '/director/my-team',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.53
  },
  {
    key: 'unassigned-staff', icon: 'person-add-outline', title: 'Unassigned Staff',
    description: 'Salespeople with no director — fix before targets',
    color: '#DC2626', route: '/director/unassigned-staff',
    roles: ['director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.54
  },
  { 
    key: 'sales-targets', icon: 'flag-outline', title: 'Set Sales Targets', 
    description: 'Salesperson Sales & GP targets',
    color: '#C04365', route: '/director/employee-sales-targets', 
    roles: ['director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.6
  },
  {
    // pt.381 — Monday scheme payout sheets (new enrolments at policy rate − staged clawbacks) + editable policy
    key: 'scheme-payouts', icon: 'cash-outline', title: 'Scheme Payouts',
    description: 'Monday incentive sheets · mark paid · policy',
    color: '#9D174D', route: '/scheme/payouts',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.62
  },
  {
    // pt.381 — scheme customer CRM: payments made, due / overdue / stopped, incentive stage
    key: 'scheme-customers', icon: 'people-circle-outline', title: 'Scheme Customers',
    description: 'Who paid, who is overdue, who stopped',
    color: '#BE185D', route: '/scheme/customers',
    roles: ['all'], priority: 6.63
  },
  {
    // pt.385 — follow-up desk: only due / overdue / stopped customers to call or WhatsApp; granted per employee in the Permission Center
    key: 'scheme-followup', icon: 'call-outline', title: 'Scheme Follow-up',
    description: 'Customers to call · WhatsApp · log reminders',
    color: '#9D174D', route: '/scheme/followup',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.64
  },
  { 
    key: 'target-audit', icon: 'receipt-outline', title: 'Target Audit Log', 
    description: 'History of Sales/GP target changes',
    color: '#B45309', route: '/director/target-audit', 
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.65
  },
  { 
    key: 'performance-review', icon: 'speedometer-outline', title: 'Performance Review', 
    description: 'Monthly hit/miss + category breakdown',
    color: '#7C3AED', route: '/director/performance-review', 
    roles: ['director', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.7
  },
  { 
    key: 'stock-turn', icon: 'cube-outline', title: 'Stock Turn', 
    description: 'Inventory velocity by category & product',
    color: '#0D9488', route: '/director/stock-turn', 
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.75
  },
  {
    // pt.306 — Procurement is its own module (not for every employee): requests, approvals, POs & spend
    key: 'procurement', icon: 'cart-outline', title: 'Procurement',
    description: 'Purchase requests, approvals, POs & spend',
    color: '#0F766E', route: '/procurement',
    roles: ['manager', 'director', 'cluster_director', 'zonal_director', 'hod', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.76
  },
  {
    // pt.308 — IT asset register: laptops, desktops, mobiles, SIMs, cameras — who has what, what it's worth
    key: 'assets', icon: 'laptop-outline', title: 'IT Assets',
    description: 'Register, hand-over, warranty & value',
    color: '#0E7490', route: '/it-assets',
    roles: ['director', 'cluster_director', 'zonal_director', 'hod', 'hr', 'coo', 'chairman', 'md', 'superadmin'], priority: 6.77
  },
  {
    // pt.353 — Travel requests: raise, approve, choose options, tickets & vouchers. Visibility = Permission Center tick (RBAC key `travel`).
    key: 'travel', icon: 'airplane-outline', title: 'Travel',
    description: 'Trips, approvals, tickets & vouchers',
    color: '#1D4ED8', route: '/travel',
    roles: ['all'], priority: 6.772
  },
  {
    // pt.317 — WhatsApp delivery board: IT team (dept IT) + 007 / 107 + SuperAdmin (see getVisibleModules special-case)
    key: 'whatsapp-delivery', icon: 'logo-whatsapp', title: 'WhatsApp Delivery',
    description: 'Sent · delivered · read — flagged numbers',
    color: '#128C7E', route: '/whatsapp-delivery',
    roles: ['superadmin', 'coo'], priority: 6.775
  },
  {
    // pt.533 — Message Log: every WhatsApp / e-mail / in-app message to one person (Super Admin / 007 / HR)
    key: 'message-log', icon: 'mail-open-outline', title: 'Message Log',
    description: 'What was sent to a person — and did it arrive',
    color: '#C04365', route: '/message-log',
    roles: ['superadmin', 'hr'], priority: 6.776
  },
  {
    key: 'security-log', icon: 'shield-checkmark-outline', title: 'Security Log',
    description: 'Blocked screenshot attempts — who, when & where',
    color: '#EF4444', route: '/security-log',
    roles: ['director', 'cluster_director', 'zonal_director', 'coo', 'chairman', 'md', 'superadmin', 'hr'], priority: 6.78
  },
  { 
    key: 'incentive-audit', icon: 'shield-checkmark-outline', title: 'Incentive Audit', 
    description: 'Retroactive top-up owed (pieces fix)',
    color: '#B45309', route: '/director/incentive-audit', 
    roles: ['director', 'coo', 'chairman', 'md', 'hr', 'superadmin'], priority: 6.8
  },
  {
    key: 'profit-warnings', icon: 'alert-circle-outline', title: 'Profit Warnings',
    description: 'Capped bills to review before payout',
    color: '#DC2626', route: '/director/profit-warnings',
    roles: ['director', 'zonal_director', 'cluster_director', 'coo', 'chairman', 'md', 'hr', 'superadmin'], priority: 6.81
  },
  {
    key: 'leadership-reports', icon: 'podium-outline', title: 'Leadership Reports',
    description: 'GP alerts, gold sales analysis & discount leaderboard',
    color: '#7C2D12', route: '/leadership', roles: ['superadmin'], priority: 6.82
  },
  { 
    key: 'workflow-hub', icon: 'git-network-outline', title: 'Workflows', 
    description: 'Requests, approvals & automations',
    color: '#00BCD4', route: '/workflows', roles: ['superadmin', 'coo'], priority: 7
  },
  { 
    key: 'reports', icon: 'pie-chart-outline', title: 'Reports & Analytics', 
    description: 'Insights & data visualization',
    color: '#607D8B', route: '/(tabs)/analytics', roles: ['hr', 'superadmin', 'coo', 'chairman', 'md', 'hod', 'director', 'cluster_director', 'zonal_director'], priority: 8
  },
  { 
    key: 'incidents', icon: 'warning-outline', title: 'Incident Reports', 
    description: 'Log & track workplace incidents',
    color: '#F44336', route: null, roles: ['all'], comingSoon: true, priority: 9
  },
  { 
    key: 'task-management', icon: 'checkbox-outline', title: 'Tasks',
    description: 'My tasks today, team tasks and reviews',
    color: '#FF6F00', route: '/task', roles: ['all'], priority: 10
  },
];

// Platform Module Card
const PlatformModuleCard: React.FC<{
  icon: string; title: string; description: string; color: string;
  onPress: () => void; comingSoon?: boolean; badgeCount?: number;
}> = ({ icon, title, description, color, onPress, comingSoon, badgeCount }) => {
  const { width: winW } = useWindowDimensions();
  return (
  <TouchableOpacity
    style={[styles.moduleCard, winW >= 600 && styles.moduleCardThird, comingSoon && styles.moduleCardDisabled]}
    onPress={onPress}
    activeOpacity={0.85}
    disabled={comingSoon}
    testID={`module-${title.toLowerCase().replace(/\s+/g, '-')}`}
    data-testid={`module-${title.toLowerCase().replace(/\s+/g, '-')}`}
  >
    <View style={[styles.moduleIconWrap, { backgroundColor: color }]}>
      <Ionicons name={icon as any} size={24} color="#FFFFFF" />
    </View>
    <View style={styles.moduleContent}>
      <Text style={styles.moduleTitle} numberOfLines={1}>{title}</Text>
      <Text style={styles.moduleDesc} numberOfLines={2}>{description}</Text>
    </View>
    {!comingSoon && !!badgeCount && badgeCount > 0 && (
      <View style={styles.moduleBadge} testID="task-unread-badge" data-testid="task-unread-badge">
        <Text style={styles.moduleBadgeText}>{badgeCount > 99 ? '99+' : badgeCount}</Text>
      </View>
    )}
    {comingSoon && (
      <View style={styles.comingSoonBadge}>
        <Text style={styles.comingSoonText}>COMING SOON</Text>
      </View>
    )}
  </TouchableOpacity>
  );
};

export default function Home() {
  const router = useRouter();
  const { width: screenW } = useWindowDimensions();
  const user = useAuthStore((state) => state.user);
  // pt.500 — Security today, Daily Sales ticks, Escalation board and Leadership alerts: 007 and the SuperAdmin account only
  const ownerCards = user?.employee_id === '007' || user?.role === 'superadmin';
  const hasPermission = useAuthStore((state) => state.hasPermission);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [hrDashboard, setHrDashboard] = useState<any>(null);
  const [celebrations, setCelebrations] = useState<any>(null);
  const globalUnreadCount = useNotificationStore((state) => state.unreadCount);
  const fetchGlobalUnreadCount = useNotificationStore((state) => state.fetchUnreadCount);
  const tasksUnread = useTaskBadgeStore((state) => state.unread);
  const fetchTasksUnread = useTaskBadgeStore((state) => state.fetchUnread);
  // pt.263 — modules come from the shared store: cached copy renders instantly,
  // background refresh failures never blank the grid.
  const modulePermissions = useModulesStore((s) => s.modules);
  const permissionsLoaded = useModulesStore((s) => s.loaded);
  const modulesError = useModulesStore((s) => s.error);
  const modulesAttempt = useModulesStore((s) => s.attempt);
  const loadModulesStore = useModulesStore((s) => s.load);
  // pt.264 — tiles first: the Security / Leadership / celebrations cards (and
  // their API calls) wait until modules are in, or 1.2 s at most.
  const [deferReady, setDeferReady] = useState(false);

  const loadCelebrations = useCallback(async () => {
    try {
      const response = await api.get('/celebrations/today');
      setCelebrations(response.data);
    } catch (error) { /* silent */ }
  }, []);

  const loadModulePermissions = useCallback(async () => {
    if (!user?.employee_id) return;
    await loadModulesStore(user.employee_id);
  }, [user?.employee_id, loadModulesStore]);

  const loadNotificationCount = useCallback(async () => {
    if (!user?.employee_id) return;
    try { await fetchGlobalUnreadCount(user.employee_id); } catch { /* silent */ }
    try { await fetchTasksUnread(user.employee_id); } catch { /* silent */ }
  }, [user?.employee_id, fetchGlobalUnreadCount, fetchTasksUnread]);

  // pt.419 — Duty Roster tile badge = rosters + change requests + swaps waiting for this person's decision
  const [dutyPending, setDutyPending] = useState(0);
  useEffect(() => {
    if (!deferReady || !user?.employee_id || !modulePermissions?.duty_roster) return;
    api.get('/duty-roster/me', { params: { employee_id: user.employee_id } })
      .then((res) => { const p = res.data?.pending || {}; setDutyPending((p.rosters || 0) + (p.changes || 0) + (p.swaps || 0)); })
      .catch(() => setDutyPending(0));
  }, [deferReady, user?.employee_id, modulePermissions?.duty_roster]);

  // Fetch RBAC permissions (after the first paint — pt.264)
  useEffect(() => {
    if (user?.employee_id && deferReady) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) {
          useAuthStore.getState().setPermissions(res.data.effective_permissions);
        }
      }).catch(() => {});
    }
  }, [user?.employee_id, deferReady]);

  useEffect(() => {
    if (permissionsLoaded) setDeferReady(true);
  }, [permissionsLoaded]);

  useEffect(() => {
    if (!deferReady) return;
    loadNotificationCount();
    loadCelebrations();
  }, [deferReady, loadNotificationCount, loadCelebrations]);

  useEffect(() => {
    loadModulePermissions();
    const staggerTimer = setTimeout(() => setDeferReady(true), 1200);
    // Web: refresh modules + notifications on visibility change (handles real-time permission updates)
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const h = () => {
        if (document.visibilityState === 'visible') {
          loadNotificationCount();
          loadModulePermissions();
          // Also refresh RBAC permissions from backend
          if (user?.employee_id) {
            api.get(`/user-rbac/${user.employee_id}`).then(res => {
              if (res.data?.effective_permissions) {
                useAuthStore.getState().setPermissions(res.data.effective_permissions);
              }
            }).catch(() => {});
          }
        }
      };
      document.addEventListener('visibilitychange', h);
      // Periodic refresh every 60s to pick up permission changes while app is active
      const interval = setInterval(() => { loadModulePermissions(); }, 60000);
      return () => { clearTimeout(staggerTimer); document.removeEventListener('visibilitychange', h); clearInterval(interval); };
    }
    return () => clearTimeout(staggerTimer);
  }, [loadNotificationCount, loadModulePermissions, loadCelebrations, user?.employee_id]);

  // Load HR dashboard stats for admin roles
  useEffect(() => {
    if (!user) { setLoading(false); return; }
    const load = async () => {
      try {
        if (['hr', 'superadmin'].includes(user.role || '')) {
          const hrRes = await api.get('/dashboard/hr');
          setHrDashboard(hrRes.data);
        }
      } catch { /* silent */ }
      setLoading(false);
      setRefreshing(false);
    };
    load();
  }, [user, modulePermissions]);

  const onRefresh = () => {
    setRefreshing(true);
    loadCelebrations();
    loadModulePermissions();
    loadNotificationCount();
    if (['hr', 'superadmin'].includes(user?.role || '')) {
      api.get('/dashboard/hr').then(r => setHrDashboard(r.data)).catch(() => {});
    }
    setTimeout(() => setRefreshing(false), 1000);
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  };

  // pt.398 — Home cards obey the same server answer as the tiles (role/Permission Center/Override), never a role list alone
  const hasModule = (key: string) => !!(modulePermissions[key] ?? modulePermissions[key.replace(/-/g, '_')]);

  // Filter modules based on permissions
  const getFilteredModules = () => {
    const moduleKeyMap: { [key: string]: string } = {
      'hrms': 'hr_team', 'forms': 'forms', 'sales': 'sales',
      'sales-turnover': 'sales-turnover',
      'incentives': 'incentives', 'attendance': 'attendance', 'payroll': 'attendance',
      'tasks': 'tasks', 'task-management': 'tasks', 'tickets': 'tickets',
      'appraisals': 'appraisals', 'quarterly': 'quarterly', 'workflows': 'workflows', 'workflow-hub': 'workflows',
      'reports': 'reports', 'incidents': 'incidents', 'crm': 'crm',
      'walk-ins': 'walk_ins',
      // v213.47 — Sales dashboard sub-tiles wired into RBAC, one key per tile.
      'branch-performance': 'branch-performance',
      'branch-compare':     'branch-compare',
      'top-salespeople':    'top-salespeople',
      'sales-targets':      'sales-targets',
      'performance-review': 'performance-review',
      'incentive-audit':    'incentive-audit',
      'profit-warnings':    'profit-warnings',
      'stock-turn':         'stock-turn',
      'procurement':        'procurement',
      'assets':             'assets',
      'travel':             'travel',
      'scheme-followup':    'scheme_followup',
      'duty-roster':        'duty_roster',
      'my-duty':            'my_duty',
    };
    // Wait until permissions are loaded to avoid flashing all modules
    if (!permissionsLoaded) return [];
    // pt.398 — the server's /my-modules answer (registry-driven: role defaults → Permission Center → per-user Override)
    // is the ONLY source of truth. No role-based fallback: a tile the server did not grant is never shown, so what the
    // admin ticks in the Permission Center / Override is exactly what the employee sees. The WhatsApp allow-list,
    // procurement / IT-asset rules are now applied server-side on the same answer.
    const permissionsEmpty = Object.keys(modulePermissions).length === 0;
    if (permissionsEmpty) return [];
    return PLATFORM_MODULES.filter(m => {
      const permKey = moduleKeyMap[m.key] || m.key;
      if (modulePermissions.hasOwnProperty(permKey)) return !!modulePermissions[permKey];
      return !!modulePermissions[m.key.replace(/-/g, '_')];
    });
  };

  // wide web screens get the sidebar Home (same permissions as the phone Home); phones keep the tile Home
  if (Platform.OS === 'web' && screenW >= 1000 && !loading && permissionsLoaded) {
    return <DesktopHome user={user} modules={getFilteredModules() as any} hrDashboard={hrDashboard} unread={globalUnreadCount} />;
  }
  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.center}><ActivityIndicator size="large" color={Colors.primary} /></View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        style={styles.scrollView}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />}
      >
        {/* Header */}
        <View style={styles.header}>
          <View style={styles.headerRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.greeting}>{getGreeting()},</Text>
              <Text style={styles.userName}>{user?.display_name || user?.name}</Text>
              <View style={styles.roleBadge}>
                <Ionicons name="shield-checkmark" size={12} color={Colors.white} />
                <Text style={styles.roleText}>{user?.role?.toUpperCase() || 'EMPLOYEE'}</Text>
              </View>
            </View>
            {hasModule('chat') && <ChatButton />}
            <TouchableOpacity style={styles.notifBtn} onPress={() => router.push('/notifications')} data-testid="notification-btn">
              <Ionicons name="notifications-outline" size={24} color={Colors.primaryDark} />
              {globalUnreadCount > 0 && (
                <View style={styles.notifBadge}>
                  <Text style={styles.notifBadgeText}>{globalUnreadCount > 99 ? '99+' : globalUnreadCount}</Text>
                </View>
              )}
            </TouchableOpacity>
          </View>
          {/* Nishka One brand card */}
          <View style={styles.brandCard}>
            <View style={styles.brandLogoWrap}>
              <Image source={require('../../assets/images/nishka_emblem.png')} style={styles.brandLogo} resizeMode="contain" />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.brandTitle}>Nishka One</Text>
              <Text style={styles.brandSub}>Simply Seamless</Text>
            </View>
          </View>
        </View>

        {/* pt.401 — gentle "update your app" nudge for older app builds */}
        <AppUpdateBanner employeeId={user?.employee_id} />

        {/* pt.322 — password go-live nudge for DOB-default users */}
        <PasswordGoLiveBanner employeeId={user?.employee_id} />

        {/* pt.425 — phone alerts opt-in (hidden once on / blocked / unsupported) */}
        <PushAlertsCard compact showPrefsLink={false} />

        {/* pt.432 — today's punch-in status · one tap to Attendance (hidden for BioTime-only staff) */}
        {deferReady && <PunchCard />}
        {deferReady && hasModule('my-duty') && <MyDutyCard />}
        {/* Tasks phase 1 — My tasks today (same server grant as the Tasks tab) */}
        {deferReady && <MyWorkCard />}
        {deferReady && hasModule('tasks') && <TasksTodayCard />}
        {deferReady && <DeptBudgetCard />}

        {/* Celebrations Banner */}
        {celebrations && celebrations.total_celebrations > 0 && (
          <View style={styles.celebBanner}>
            <LinearGradient colors={['#FFD54F', '#FFA726']} start={{ x: 0, y: 0 }} end={{ x: 1, y: 0 }} style={styles.celebGradient}>
              <View style={styles.celebContent}>
                <Ionicons name="gift-outline" size={32} color={Colors.textPrimary} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.celebTitle}>Today's Celebrations!</Text>
                  {celebrations.birthdays?.map((b: any, i: number) => (
                    <Text key={`b-${i}`} style={styles.celebItem}>🎂 {b.name} - {b.message}</Text>
                  ))}
                  {celebrations.work_anniversaries?.map((w: any, i: number) => (
                    <Text key={`w-${i}`} style={styles.celebItem}>🏆 {w.name} - {w.message}</Text>
                  ))}
                  {celebrations.wedding_anniversaries?.map((w: any, i: number) => (
                    <Text key={`wd-${i}`} style={styles.celebItem}>💒 {w.name} - {w.message}</Text>
                  ))}
                </View>
              </View>
            </LinearGradient>
          </View>
        )}

        {/* pt.108 — My Conversion (own attended → billed → conversion%, any staff) */}
        {deferReady && <MyConversionCard />}

        {/* pt.275 — My Requisitions (store managers / requesters / approvers; hides itself when nothing in Procurement). pt.398: needs the Procurement module */}
        {deferReady && hasModule('procurement') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <MyRequisitionsCard />
          </View>
        )}

        {/* pt.346 — Signature Status Board (POs waiting on signatures · "your signature is needed"; hides itself when empty) */}
        {deferReady && !!user?.employee_id && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <SignaturesPendingCard employeeId={String(user.employee_id)} />
          </View>
        )}

        {/* pt.502 — store licences expiring within 60 days (007 / renewal team / HR / store directors; hides itself when empty) */}
        {deferReady && !!user?.employee_id && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <LicenceRenewalsCard />
          </View>
        )}

        {/* pt.308 — My assets (what IT registered to me + hand-overs I must confirm; hides itself when empty) */}
        {deferReady && (
          <View style={{ paddingHorizontal: 4, marginTop: 4 }}>
            <MyAssetsCard />
          </View>
        )}

        {/* pt.285 — Approved spend by category (Finance / Budget / Operations approvers, procurement, admins; hides itself on 403). pt.398: needs the Procurement module */}
        {deferReady && hasModule('procurement') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <SpendCard />
          </View>
        )}

        {/* pt.249 — Security today (admins / HR / leadership; card hides itself on 403). pt.264: mounts after the tiles */}
        {deferReady && ownerCards && hasModule('security-log') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <SecurityTodayCard />
          </View>
        )}

        {/* pt.271 — personal Daily Sales read streak (every WhatsApp recipient; hides for others) */}
        {deferReady && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <MyReadStreakCard />
          </View>
        )}

        {/* pt.268 — Daily Sales WhatsApp delivery ticks. pt.294/pt.501: 007 and the SuperAdmin account ONLY; hides itself on 403 */}
        {deferReady && ownerCards && hasModule('whatsapp-delivery') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <DeliveryTickBoardCard />
          </View>
        )}

        {/* pt.325 — Escalation board: emergency + escalated helpdesk tickets. IT team / routing contacts / leadership; hides itself on 403. pt.398: needs the Helpdesk module */}
        {deferReady && ownerCards && hasModule('tickets') && hasModule('escalation_board') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <EscalationBoardCard />
          </View>
        )}

        {/* Leadership Alerts — Gold GP anomalies (leadership roles only). pt.264: mounts after the tiles */}
        {deferReady && ownerCards && hasModule('profit-warnings') && (
          <View style={{ paddingHorizontal: 20, marginTop: 12 }}>
            <LeadershipAlertsCard />
          </View>
        )}

        {/* Quick Stats - HR/SuperAdmin only */}
        <RouteQueueHomeCard employeeId={user?.employee_id} />
        {!!user?.employee_id && <PrivateAnswersHomeCard />}
        {!['employee', 'staff'].includes(user?.role || '') && <FormProgressHomeCard />}
        {['hr', 'superadmin'].includes(user?.role || '') && hasModule('hrms') && hrDashboard && (
          <View style={styles.quickStats}>
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/users')} data-testid="hr-stat-employees">
              <Text style={styles.quickStatVal}>{hrDashboard.employee_stats?.total || 0}</Text>
              <Text style={styles.quickStatLabel}>Employees</Text>
            </TouchableOpacity>
            <View style={styles.quickStatDiv} />
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/branches')} data-testid="hr-stat-branches">
              <Text style={styles.quickStatVal}>{hrDashboard.organization?.branches || 0}</Text>
              <Text style={styles.quickStatLabel}>Branches</Text>
            </TouchableOpacity>
            <View style={styles.quickStatDiv} />
            <TouchableOpacity style={styles.quickStatItem} onPress={() => router.push('/hr/forms')} data-testid="hr-stat-forms">
              <Text style={styles.quickStatVal}>{hrDashboard.assessment_stats?.published_forms || 0}</Text>
              <Text style={styles.quickStatLabel}>Active Forms</Text>
            </TouchableOpacity>
          </View>
        )}

        {/* Platform Modules Grid */}
        <View style={styles.modulesSection}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Platform Modules</Text>
            <Text style={styles.sectionSub}>Access all your business tools</Text>
          </View>
          <View style={styles.modulesGrid}>
            {!permissionsLoaded && !modulesError ? (
              <View style={{ width: '100%', padding: 30, alignItems: 'center' }} testID="modules-loading" data-testid="modules-loading">
                <ActivityIndicator size="small" color={Colors.primary} />
                <Text style={{ color: '#9CA3AF', fontSize: 12, marginTop: 8 }}>
                  {modulesAttempt > 1 ? `Server is slow — retrying (${modulesAttempt}/3)…` : 'Loading modules...'}
                </Text>
              </View>
            ) : !permissionsLoaded && modulesError ? (
              <View style={{ width: '100%', padding: 24, alignItems: 'center' }} testID="modules-error" data-testid="modules-error">
                <Text style={{ color: '#B91C1C', fontSize: 13, fontWeight: '700', marginBottom: 4 }}>Couldn&apos;t load your modules</Text>
                <Text style={{ color: '#9CA3AF', fontSize: 12, marginBottom: 12, textAlign: 'center' }}>The server took too long to respond. Please try again.</Text>
                <TouchableOpacity
                  onPress={() => { loadModulePermissions(); }}
                  style={{ backgroundColor: Colors.primary, paddingHorizontal: 22, paddingVertical: 10, borderRadius: 8 }}
                  testID="modules-retry-btn"
                  data-testid="modules-retry-btn"
                >
                  <Text style={{ color: '#fff', fontSize: 13, fontWeight: '600' }}>Retry</Text>
                </TouchableOpacity>
              </View>
            ) : (
              <>
                {modulesError && (
                  <TouchableOpacity
                    onPress={() => { loadModulePermissions(); }}
                    style={{ width: '100%', flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: '#FFFBEB', borderWidth: 1, borderColor: '#FCD34D', borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8, marginBottom: 10 }}
                    testID="modules-stale-notice"
                    data-testid="modules-stale-notice"
                  >
                    <Ionicons name="cloud-offline-outline" size={16} color="#B45309" />
                    <Text style={{ flex: 1, color: '#92400E', fontSize: 12 }}>Couldn&apos;t refresh your modules — showing the last known list. Tap to retry.</Text>
                  </TouchableOpacity>
                )}
                {getFilteredModules().length === 0 && (
                  <View style={{ width: '100%', padding: 22, alignItems: 'center', backgroundColor: '#FAFAFA', borderRadius: 10, borderWidth: 1, borderColor: '#EEE' }} testID="modules-empty" data-testid="modules-empty">
                    <Ionicons name="lock-closed-outline" size={20} color="#9CA3AF" />
                    <Text style={{ color: '#6B7280', fontSize: 12.5, marginTop: 6, textAlign: 'center' }}>No modules are enabled for you yet. Your admin controls this in the Permission Center.</Text>
                  </View>
                )}
                {getFilteredModules()
              .sort((a, b) => a.priority - b.priority)
              .map((mod) => (
                <PlatformModuleCard
                  key={mod.key}
                  icon={mod.icon}
                  title={mod.title}
                  description={mod.description}
                  color={mod.color}
                  comingSoon={mod.comingSoon}
                  badgeCount={mod.key === 'task-management' ? tasksUnread : mod.key === 'duty-roster' ? dutyPending : 0}
                  onPress={() => { if (mod.route) router.push(mod.route as any); }}
                />
              ))}
              </>
            )}
          </View>
        </View>

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  scrollView: { flex: 1 },
  center: { flex: 1, justifyContent: 'center', alignItems: 'center' },

  // Header
  header: {
    backgroundColor: Colors.cardBackground, paddingBottom: 16,
    borderBottomLeftRadius: 24, borderBottomRightRadius: 24,
    shadowColor: '#000', shadowOffset: { width: 0, height: 4 }, shadowOpacity: 0.08, shadowRadius: 12, elevation: 5,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 12 },
  greeting: { fontSize: 14, color: Colors.textSecondary, marginBottom: 2 },
  userName: { fontSize: 24, fontWeight: '700', color: Colors.textPrimary, marginBottom: 8 },
  roleBadge: { flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.primary, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12, alignSelf: 'flex-start', gap: 4 },
  roleText: { color: Colors.white, fontSize: 10, fontWeight: '700', letterSpacing: 0.5 },
  notifBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: Colors.whisperWhite, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: Colors.border },
  notifBadge: { position: 'absolute', top: -2, right: -2, backgroundColor: Colors.error, borderRadius: 10, minWidth: 18, height: 18, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4, borderWidth: 2, borderColor: Colors.white },
  notifBadgeText: { color: Colors.white, fontSize: 9, fontWeight: 'bold' },

  // Brand Card
  brandCard: { flexDirection: 'row', alignItems: 'center', backgroundColor: Colors.primary, marginHorizontal: 16, marginTop: 4, paddingVertical: 16, paddingHorizontal: 20, borderRadius: 16, gap: 16 },
  brandLogoWrap: { width: 60, height: 60, borderRadius: 12, backgroundColor: Colors.white, alignItems: 'center', justifyContent: 'center', padding: 6 },
  brandLogo: { width: 48, height: 48 },
  brandTitle: { fontSize: 20, fontWeight: '700', color: Colors.white, marginBottom: 2 },
  brandSub: { fontSize: 12, color: 'rgba(255,255,255,0.85)' },

  // Celebrations
  celebBanner: { marginHorizontal: 16, marginBottom: 16, borderRadius: 16, overflow: 'hidden', shadowColor: '#000', shadowOffset: { width: 0, height: 2 }, shadowOpacity: 0.1, shadowRadius: 4, elevation: 3 },
  celebGradient: { padding: 16 },
  celebContent: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 },
  celebTitle: { fontSize: 16, fontWeight: '700', color: '#5D4037', marginBottom: 8 },
  celebItem: { fontSize: 13, color: '#5D4037', fontWeight: '500', marginBottom: 4 },

  // Quick Stats
  quickStats: { flexDirection: 'row', justifyContent: 'space-around', alignItems: 'center', backgroundColor: Colors.cardBackground, marginHorizontal: 16, marginTop: 16, paddingVertical: 16, paddingHorizontal: 12, borderRadius: 16, borderWidth: 1, borderColor: Colors.border },
  quickStatItem: { alignItems: 'center', flex: 1 },
  quickStatVal: { fontSize: 24, fontWeight: '700', color: Colors.primary },
  quickStatLabel: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  quickStatDiv: { width: 1, height: 36, backgroundColor: Colors.border },

  // Modules Section
  modulesSection: { paddingTop: 20, paddingHorizontal: 16 },
  sectionHeader: { marginBottom: 16 },
  sectionTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary, marginBottom: 2 },
  sectionSub: { fontSize: 13, color: Colors.textSecondary },
  modulesGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginBottom: 20 },

  // Module Card
  moduleCard: {
    width: '48%' as any, backgroundColor: Colors.cardBackground, borderRadius: 16, padding: 16,
    borderWidth: 1, borderColor: Colors.border, shadowColor: '#000', shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05, shadowRadius: 8, elevation: 2, position: 'relative' as any, minHeight: 120,
  },
  moduleCardThird: { width: (Platform.OS === 'web' ? 'calc((100% - 24px) / 3)' : '31.5%') as any },
  moduleCardDisabled: { opacity: 0.7 },
  moduleIconWrap: { width: 44, height: 44, borderRadius: 12, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  moduleContent: { flex: 1 },
  moduleTitle: { fontSize: 14, fontWeight: '600', color: Colors.textPrimary, marginBottom: 4 },
  moduleDesc: { fontSize: 11, color: Colors.textSecondary, lineHeight: 15 },
  comingSoonBadge: { position: 'absolute' as any, top: 12, right: 12, backgroundColor: Colors.warning, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8 },
  comingSoonText: { color: Colors.white, fontSize: 8, fontWeight: '700', letterSpacing: 0.3 },
  moduleBadge: { position: 'absolute' as any, top: 10, right: 10, minWidth: 20, height: 20, paddingHorizontal: 5, borderRadius: 10, backgroundColor: '#EF4444', alignItems: 'center', justifyContent: 'center' },
  moduleBadgeText: { color: Colors.white, fontSize: 11, fontWeight: '800' },
});
