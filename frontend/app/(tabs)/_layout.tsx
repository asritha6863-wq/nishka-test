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
        tabBarInactiveTintColor: '#1A1A1A',
        tabBarLabelStyle: {
          fontWeight: '700',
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
          title: 'Home',
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji="🏠" focused={focused} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="assessments"
        options={{
          title: 'Assessments',
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji="📋" focused={focused} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="team"
        options={{
          title: 'Team',
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji="👥" focused={focused} color={color} />
          ),
          href: canSeeTeam ? '/team' : null, // Hide tab for employees
        }}
      />
      <Tabs.Screen
        name="hr"
        options={{
          title: 'HR Panel',
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji="⚙️" focused={focused} color={color} />
          ),
          href: canSeeHRPanel ? '/hr' : null, // Hide tab for non-HR roles
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Profile',
          tabBarIcon: ({ color, focused }) => (
            <TabIcon emoji="👤" focused={focused} color={color} />
          ),
        }}
      />
    </Tabs>
  );
}