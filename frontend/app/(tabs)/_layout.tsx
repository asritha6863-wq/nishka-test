import { Tabs, Redirect, usePathname } from 'expo-router';
import { useEffect, useRef, useState, useCallback } from 'react';
import { useAuthStore } from '../../store/authStore';
import { useModulesStore } from '../../store/modulesStore';
import { useNotificationStore } from '../../store/notificationStore';
import { useTaskBadgeStore } from '../../store/taskBadgeStore';
import Colors from '../../constants/Colors';
import { Text, View, Platform, useWindowDimensions } from 'react-native';
import { api } from '../../services/api';

// Tab bar icons using emoji for web compatibility
const TabIcon = ({ emoji, focused, color }: { emoji: string; focused: boolean; color: string }) => (
  <View style={{ opacity: focused ? 1 : 0.85 }}>
    <Text style={{ fontSize: 22 }}>{emoji}</Text>
  </View>
);

// Tab icon with notification badge
const TabIconWithBadge = ({ emoji, focused, color, badgeCount }: { emoji: string; focused: boolean; color: string; badgeCount: number }) => (
  <View style={{ opacity: focused ? 1 : 0.85, position: 'relative' }}>
    <Text style={{ fontSize: 22 }}>{emoji}</Text>
    {badgeCount > 0 && (
      <View style={{
        position: 'absolute',
        top: -4,
        right: -10,
        backgroundColor: '#EF4444',
        borderRadius: 9,
        minWidth: 18,
        height: 18,
        justifyContent: 'center',
        alignItems: 'center',
        paddingHorizontal: 4,
        borderWidth: 2,
        borderColor: Colors.cardBackground,
      }}>
        <Text style={{ color: '#FFFFFF', fontSize: 10, fontWeight: 'bold' }}>
          {badgeCount > 99 ? '99+' : badgeCount}
        </Text>
      </View>
    )}
  </View>
);

// Role-based tab configuration
const getTabsForRole = (role: string) => {
  const roleConfig: Record<string, { tabs: string[], labels: Record<string, string> }> = {
    // Employee: Home, Assessments, SOPs, Incentives, Profile.
    // Sales tab is intentionally hidden — employees see ONLY their personal
    // numbers (sales/GP achievement + incentive earned + next-slab forecast)
    // inside the Incentives tab. They must never see company-wide turnover.
    employee: {
      tabs: ['index', 'assessments', 'sops', 'incentives', 'profile'],
      labels: { index: 'Home', assessments: 'Assessments', sops: 'SOPs', incentives: 'Incentives', profile: 'Profile' }
    },
    // MD: Home, Sales, Team, Admin, Profile (excluded from My Incentives per policy)
    md: {
      tabs: ['index', 'sales', 'team', 'hr', 'profile'],
      labels: { index: 'Home', sales: 'Sales', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    // Manager: Home, Sales, My Incentives, SOPs, Team, Profile
    manager: {
      tabs: ['index', 'sales', 'incentives', 'sops', 'team', 'profile'],
      labels: { index: 'Home', sales: 'Sales', incentives: 'My Incentives', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Director: Home, Sales, SOPs, Team, Profile
    director: {
      tabs: ['index', 'sales', 'sops', 'team', 'profile'],
      labels: { index: 'Home', sales: 'Sales', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Cluster Director: Home, Sales, SOPs, Team, Profile
    cluster_director: {
      tabs: ['index', 'sales', 'sops', 'team', 'profile'],
      labels: { index: 'Home', sales: 'Sales', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Zonal Director: Home, Sales, SOPs, Team, Profile
    zonal_director: {
      tabs: ['index', 'sales', 'sops', 'team', 'profile'],
      labels: { index: 'Home', sales: 'Sales', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // HR/Admin: Home, Team, Admin, Sales, My Incentives, Profile
    hr: {
      tabs: ['index', 'team', 'hr', 'sales', 'incentives', 'profile'],
      labels: { index: 'Home', team: 'Team', hr: 'Admin', sales: 'Sales', incentives: 'My Incentives', profile: 'Profile' }
    },
    // COO/Chairman: Home, Sales, Team, Admin, Profile (excluded from My Incentives per policy)
    coo: {
      tabs: ['index', 'sales', 'team', 'hr', 'profile'],
      labels: { index: 'Home', sales: 'Sales', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    chairman: {
      tabs: ['index', 'sales', 'team', 'hr', 'profile'],
      labels: { index: 'Home', sales: 'Sales', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    hod: {
      tabs: ['index', 'sales', 'incentives', 'team', 'hr', 'profile'],
      labels: { index: 'Home', sales: 'Sales', incentives: 'My Incentives', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    // Super Admin: Full access
    superadmin: {
      tabs: ['index', 'sales', 'incentives', 'team', 'hr', 'profile'],
      labels: { index: 'Home', sales: 'Sales', incentives: 'My Incentives', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
  };

  return roleConfig[role] || roleConfig.employee;
};

// Tab icons mapping
const tabIcons: Record<string, string> = {
  index: '🏠',
  team: '👥',
  hr: '⚙️',
  profile: '👤',
  incentives: '💰',
  sops: '📋',
  sales: '📊',
  analytics: '📈',
  reports: '📑',
  assessments: '📝',
  tasks: '📌',
};

// Map tab names to module permission keys
const TAB_PERMISSION_MAP: Record<string, string> = {
  sales: 'sales',
  sops: 'sop',
  team: 'hr_team',
  assessments: 'appraisals',
  incentives: 'incentives',
  tasks: 'tasks',
  reports: 'reports',
};

export default function TabsLayout() {
  const user = useAuthStore((state) => state.user);
  const isLoading = useAuthStore((state) => state.isLoading);
  const unreadCount = useNotificationStore((state) => state.unreadCount);
  const fetchUnreadCount = useNotificationStore((state) => state.fetchUnreadCount);
  const tasksUnread = useTaskBadgeStore((state) => state.unread);
  const fetchTasksUnread = useTaskBadgeStore((state) => state.fetchUnread);
  const role = user?.role || 'employee';
  const config = getTabsForRole(role);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // pt.263 — shared modules store (cached, deduped with the Home screen)
  const modulePerms = useModulesStore((s) => s.modules);
  const loadModulesStore = useModulesStore((s) => s.load);
  // Admin (gear) tab allowlist — configurable from HR → Admin Tab Access.
  // Defaults to the historical hardcoded set until the backend value loads.
  const [adminTabIds, setAdminTabIds] = useState<string[]>(['007', '110']);

  // Fetch the configurable Admin-tab allowlist once on mount.
  useEffect(() => {
    api.get('/settings/admin-tab-access')
      .then((res) => {
        const ids = res.data?.employee_ids;
        if (Array.isArray(ids)) setAdminTabIds(ids.map((x: any) => String(x)));
      })
      .catch(() => {});
  }, []);

  // Fetch module permissions for the logged-in user
  const loadModulePerms = useCallback(async () => {
    if (!user?.employee_id) return;
    await loadModulesStore(user.employee_id);
  }, [user?.employee_id, loadModulesStore]);

  useEffect(() => { loadModulePerms(); }, [loadModulePerms]);

  // Background polling for notification count every 30 seconds + module permission refresh
  useEffect(() => {
    if (!user?.employee_id) return;

    // Initial fetch
    fetchUnreadCount(user.employee_id);
    fetchTasksUnread(user.employee_id);

    // Poll every 30 seconds for notifications, every 60s for module permissions
    pollingRef.current = setInterval(() => {
      fetchUnreadCount(user.employee_id);
      fetchTasksUnread(user.employee_id);
    }, 30000);
    const modInterval = setInterval(() => { loadModulePerms(); }, 60000);

    // Web: also refresh on visibility change
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const handleVisibility = () => {
        if (document.visibilityState === 'visible' && user?.employee_id) {
          fetchUnreadCount(user.employee_id);
          fetchTasksUnread(user.employee_id);
          loadModulePerms();
        }
      };
      document.addEventListener('visibilitychange', handleVisibility);
      return () => {
        if (pollingRef.current) clearInterval(pollingRef.current);
        clearInterval(modInterval);
        document.removeEventListener('visibilitychange', handleVisibility);
      };
    }

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
      clearInterval(modInterval);
    };
  }, [user?.employee_id]);

  // Admin (⚙️) tab is restricted to SuperAdmin plus a configurable allowlist of
  // employee IDs (managed at HR → Admin Tab Access; defaults to 007 + 110).
  // No other role — including other COO/Chairman/HOD/MD/HR — sees the gear
  // unless explicitly added. Jiji's visible sub-sections INSIDE Admin still
  // follow her module permissions, configured via Module Access Settings.

  // Check if a tab should be visible: must be in role config AND allowed by module permissions
  const isTabVisible = (tabName: string) => {
    // Admin tab gate — overrides role config so leadership roles lose the gear.
    if (tabName === 'hr') {
      const eid = (user?.employee_id || '').toString().toLowerCase();
      const isSuper = (user?.role || '').toLowerCase() === 'superadmin';
      return isSuper || adminTabIds.some((id) => String(id).toLowerCase() === eid);
    }
    if (!config.tabs.includes(tabName)) {
      // pt.404 — a Sales grant in the Permission Center beats the role's static tab list (e.g. an Employee given all-store sales)
      return tabName === 'sales' && modulePerms.sales === true;
    }
    // index, profile are always shown if in role config
    if (['index', 'profile'].includes(tabName)) return true;
    // pt.398 — until the server's module answer is in, show only Home / Profile (no role-based guessing)
    if (Object.keys(modulePerms).length === 0) return false;
    const permKey = TAB_PERMISSION_MAP[tabName];
    if (permKey && modulePerms.hasOwnProperty(permKey)) return !!modulePerms[permKey];
    return true;
  };
  
  // the tile Home has no bottom bar (every tab is a Home tile, Profile is in its header); the other tab screens keep it for now
  const pathNow = usePathname();
  // screens already in the tile look (dark header with Back / Home) need no bar either
  const hideBar = ['/', '/index', '/incentives'].includes(pathNow);
  // pt.639 — Tasks and My Incentives open from a Home card even when they are not in this person's tab bar. Since Expo Router 58
  // `href: null` shuts the route itself (the card bounced back to Home / a blank screen), so these two only hide their tab button.
  const offBar = (tab: string, path: string) => (isTabVisible(tab) ? { href: path as any } : { tabBarItemStyle: { display: 'none' as const } });

  // Get label for a tab
  const getTabLabel = (tabName: string) => config.labels[tabName] || (tabName === 'sales' ? 'Sales' : tabName);

  // pt.620 — nobody is signed in here: the sign-in screen, never an empty Home / Profile
  if (!user) return isLoading ? null : <Redirect href="/login" />;

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: Colors.primary,
        tabBarInactiveTintColor: '#333333',
        tabBarLabelStyle: {
          fontWeight: '600',
          fontSize: 11,
        },
        tabBarStyle: {
          backgroundColor: Colors.cardBackground,
          borderTopColor: Colors.border,
          borderTopWidth: 1,
          ...(hideBar ? { display: 'none' as const } : {}),
        },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: getTabLabel('index'),
          tabBarIcon: ({ color, focused }) => (
            <TabIconWithBadge emoji={tabIcons.index} focused={focused} color={color} badgeCount={unreadCount} />
          ),
        }}
      />
      <Tabs.Screen
        name="incentives"
        options={{
          title: getTabLabel('incentives'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.incentives} focused={focused} color={color} />
          ),
          ...offBar('incentives', '/incentives'),
        }}
      />
      <Tabs.Screen
        name="tasks"
        options={{
          title: getTabLabel('tasks'),
          tabBarIcon: ({ color, focused }) => (
            <TabIconWithBadge emoji={tabIcons.tasks} focused={focused} color={color} badgeCount={tasksUnread} />
          ),
          ...offBar('tasks', '/tasks'),
        }}
      />
      <Tabs.Screen
        name="sops"
        options={{
          title: getTabLabel('sops'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.sops} focused={focused} color={color} />
          ),
          href: isTabVisible('sops') ? '/sops' : null,
        }}
      />
      <Tabs.Screen
        name="sales"
        options={{
          title: getTabLabel('sales'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.sales} focused={focused} color={color} />
          ),
          href: isTabVisible('sales') ? '/sales' : null,
        }}
      />
      <Tabs.Screen
        name="analytics"
        options={{
          title: getTabLabel('analytics'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.analytics} focused={focused} color={color} />
          ),
          href: isTabVisible('analytics') ? '/analytics' : null,
        }}
      />
      <Tabs.Screen
        name="team"
        options={{
          title: getTabLabel('team'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.team} focused={focused} color={color} />
          ),
          href: isTabVisible('team') ? '/team' : null,
        }}
      />
      <Tabs.Screen
        name="hr"
        options={{
          title: getTabLabel('hr'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.hr} focused={focused} color={color} />
          ),
          href: isTabVisible('hr') ? '/hr' : null,
        }}
      />
      <Tabs.Screen
        name="reports"
        options={{
          title: getTabLabel('reports'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.reports} focused={focused} color={color} />
          ),
          href: isTabVisible('reports') ? '/reports' : null,
        }}
      />
      <Tabs.Screen
        name="assessments"
        options={{
          title: getTabLabel('assessments'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.assessments} focused={focused} color={color} />
          ),
          href: isTabVisible('assessments') ? '/assessments' : null,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: getTabLabel('profile'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.profile} focused={focused} color={color} />
          ),
        }}
      />
    </Tabs>
  );
}
