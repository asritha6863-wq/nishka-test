import { Tabs } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';
import { Text, View } from 'react-native';

// Tab bar icons using emoji for web compatibility
const TabIcon = ({ emoji, focused, color }: { emoji: string; focused: boolean; color: string }) => (
  <View style={{ opacity: focused ? 1 : 0.85 }}>
    <Text style={{ fontSize: 22 }}>{emoji}</Text>
  </View>
);

// Role-based tab configuration
const getTabsForRole = (role: string) => {
  const roleConfig: Record<string, { tabs: string[], labels: Record<string, string> }> = {
    // Employee: Home, Assessments, SOPs, Incentives, Profile
    employee: {
      tabs: ['index', 'assessments', 'sops', 'incentives', 'profile'],
      labels: { index: 'Home', assessments: 'Assessments', sops: 'SOPs', incentives: 'Incentives', profile: 'Profile' }
    },
    // MD: Home, Analytics, Team, Admin, Profile
    md: {
      tabs: ['index', 'analytics', 'team', 'hr', 'profile'],
      labels: { index: 'Home', analytics: 'Analytics', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    // Manager: Home, Assignments, SOPs, Team, Profile
    manager: {
      tabs: ['index', 'tasks', 'sops', 'team', 'profile'],
      labels: { index: 'Home', tasks: 'Assignments', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Director: Home, Assignments, SOPs, Team, Profile
    director: {
      tabs: ['index', 'tasks', 'sops', 'team', 'profile'],
      labels: { index: 'Home', tasks: 'Assignments', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Cluster Director: Home, Assignments, SOPs, Team, Profile
    cluster_director: {
      tabs: ['index', 'tasks', 'sops', 'team', 'profile'],
      labels: { index: 'Home', tasks: 'Assignments', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // Zonal Director: Home, Assignments, SOPs, Team, Profile
    zonal_director: {
      tabs: ['index', 'tasks', 'sops', 'team', 'profile'],
      labels: { index: 'Home', tasks: 'Assignments', sops: 'SOPs', team: 'Team', profile: 'Profile' }
    },
    // HR/Admin: Home, Team, Admin, Reports, Profile
    hr: {
      tabs: ['index', 'team', 'hr', 'reports', 'profile'],
      labels: { index: 'Home', team: 'Team', hr: 'Admin', reports: 'Reports', profile: 'Profile' }
    },
    // COO/Chairman/HOD: Home, Analytics, Team, Admin, Profile
    coo: {
      tabs: ['index', 'analytics', 'team', 'hr', 'profile'],
      labels: { index: 'Home', analytics: 'Analytics', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    chairman: {
      tabs: ['index', 'analytics', 'team', 'hr', 'profile'],
      labels: { index: 'Home', analytics: 'Analytics', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    hod: {
      tabs: ['index', 'analytics', 'team', 'hr', 'profile'],
      labels: { index: 'Home', analytics: 'Analytics', team: 'Team', hr: 'Admin', profile: 'Profile' }
    },
    // Super Admin: Full access
    superadmin: {
      tabs: ['index', 'analytics', 'team', 'hr', 'profile'],
      labels: { index: 'Home', analytics: 'Analytics', team: 'Team', hr: 'Admin', profile: 'Profile' }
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

export default function TabsLayout() {
  const user = useAuthStore((state) => state.user);
  const role = user?.role || 'employee';
  const config = getTabsForRole(role);

  // Check if a tab should be visible for the current role
  const isTabVisible = (tabName: string) => config.tabs.includes(tabName);
  
  // Get label for a tab
  const getTabLabel = (tabName: string) => config.labels[tabName] || tabName;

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
        },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: getTabLabel('index'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.index} focused={focused} color={color} />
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
          href: isTabVisible('incentives') ? '/incentives' : null,
        }}
      />
      <Tabs.Screen
        name="tasks"
        options={{
          title: getTabLabel('tasks'),
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji={tabIcons.tasks} focused={focused} color={color} />
          ),
          href: isTabVisible('tasks') ? '/tasks' : null,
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
