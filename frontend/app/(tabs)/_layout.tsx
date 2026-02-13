import { Tabs } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import Colors from '../../constants/Colors';

export default function TabsLayout() {
  const user = useAuthStore((state) => state.user);
  
  // Roles that can see Team tab:
  // - Manager: sees their employees
  // - Director: sees managers and employees
  // - HOD: sees their respective team (managers + employees)
  // - COO: sees all teams
  // - HR: sees all employees
  // - Chairman: sees HODs, COO, and Retail Directors
  // - Super Admin: sees everything
  const canSeeTeam = ['manager', 'director', 'hod', 'coo', 'hr', 'chairman', 'superadmin'].includes(user?.role || '');
  
  // Roles that can see HR Panel:
  // - HR and Super Admin only
  const canSeeHRPanel = ['hr', 'superadmin'].includes(user?.role || '');

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: Colors.primary,
        tabBarInactiveTintColor: Colors.textDisabled,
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
          title: 'Home',
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "home" : "home-outline"} size={size} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="assessments"
        options={{
          title: 'Assessments',
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "clipboard" : "clipboard-outline"} size={size} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="team"
        options={{
          title: 'Team',
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "people" : "people-outline"} size={size} color={color} />
          ),
          href: canSeeTeam ? '/team' : null, // Hide tab for employees
        }}
      />
      <Tabs.Screen
        name="hr"
        options={{
          title: 'HR Panel',
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "grid" : "grid-outline"} size={size} color={color} />
          ),
          href: canSeeHRPanel ? '/hr' : null, // Hide tab for non-HR roles
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Profile',
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "person-circle" : "person-circle-outline"} size={size} color={color} />
          ),
        }}
      />
    </Tabs>
  );
}