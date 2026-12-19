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
import { useAuthStore } from '../../store/authStore';
import { dashboardAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import { Colors } from '../../constants/Colors';
import { api } from '../../services/api';
import { Ionicons } from '@expo/vector-icons';

import { TopBar } from '../../components/ui/TopBar';
// Each action has an optional RBAC gate: [module, action]
// If no permission is specified, the tile is visible to all who reach this tab
const actions: { route: string; emoji: string; color: string; title: string; sub: string; perm?: [string, string]; fullAccess?: boolean; staffAdmin?: boolean }[] = [
  { route: '/admin/control', emoji: '🛠️', color: '#C04365', title: 'Admin: users, access & masters', sub: 'Create users · module access · masters, in one place' },
  { route: '/admin/import-users', emoji: '📥', color: '#7C3AED', title: 'Import Users', sub: 'Bring in existing staff from an Excel file', perm: ['employees', 'add'] },
  { route: '/hr/create-form', emoji: '📝', color: Colors.primary, title: 'Create New Form', sub: 'Build performance review with 9 categories', perm: ['forms', 'add'] },
  { route: '/hr/forms', emoji: '📋', color: Colors.info, title: 'View All Forms', sub: 'Manage & publish forms', perm: ['forms', 'view'] },
  { route: '/hr/profile-requests', emoji: '🔔', color: '#DC2626', title: 'Profile Requests', sub: 'Approve/reject employee profile edits', perm: ['employees', 'update'] },
  { route: '/hr/create-employee', emoji: '➕', color: Colors.success, title: 'Add Employee', sub: 'Create new user account', perm: ['employees', 'add'] },
  { route: '/hr/departments', emoji: '🏢', color: Colors.info, title: 'Departments', sub: 'Add / edit / deactivate departments', perm: ['departments', 'view'] },
  { route: '/hr/users', emoji: '👥', color: Colors.warning, title: 'Manage Users', sub: 'View & edit employees', perm: ['employees', 'update'] },
  { route: '/hr/shared-mobiles', emoji: '📱', color: '#9D174D', title: 'Shared Mobiles', sub: 'Staff records on the same mobile number', staffAdmin: true },
  { route: '/hr/store-targets', emoji: '🎯', color: '#E91E63', title: 'Store Targets', sub: 'Set monthly targets per store', perm: ['forms', 'view'] },
  { route: '/hr/sop-from-pdf', emoji: '🤖', color: '#8B5CF6', title: 'AI SOP Generator', sub: 'Generate SOP from PDF documents', perm: ['sop', 'add'] },
  { route: '/hr/sop-designation-matrix', emoji: '📊', color: '#6366F1', title: 'SOP Assignment Matrix', sub: 'Assign SOPs to designations & employees', perm: ['sop', 'update'] },
  { route: '/hr/sop-roles-matrix', emoji: '📑', color: '#3F51B5', title: 'SOP Role Matrix', sub: 'Assign SOPs to roles in bulk', perm: ['sop', 'update'] },
  { route: '/hr/sop-by-role', emoji: '👤', color: '#009688', title: 'SOPs by Role', sub: 'View SOPs assigned per role', perm: ['sop', 'view'] },
  { route: '/hr/score-dashboard', emoji: '📊', color: '#9C27B0', title: 'Score Dashboard', sub: 'View employee performance scores', perm: ['forms', 'view'] },
  { route: '/hr/scheme-incentives', emoji: '💎', color: '#D4AF37', title: 'Scheme Incentives', sub: 'Golden Bonanza & Golden Future', perm: ['incentives', 'view'] },
  { route: '/hr/quarterly-reviews', emoji: '📅', color: '#00BCD4', title: 'Quarterly Reviews', sub: '100% qualitative assessments', perm: ['appraisals', 'view'] },
  { route: '/hr/annual-summary', emoji: '📈', color: '#FF5722', title: 'Annual Summary', sub: 'Yearly performance reports', perm: ['appraisals', 'view'] },
  { route: '/admin/roles-permissions', emoji: '🔐', color: '#607D8B', title: 'Roles & Permissions', sub: 'Manage module access per role (incl. Walk-Ins)', perm: ['roles_permissions', 'view'] },
  { route: '/hr/admin-tab-access', emoji: '🛡️', color: '#455A64', title: 'Admin Tab Access', sub: 'Control who sees the Admin (⚙️) tab', fullAccess: true },
  { route: '/workflows', emoji: '🔀', color: '#00BCD4', title: 'Workflows', sub: 'Build approval workflows · My Requests · Approvals' },
];

export default function HRPanel() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const hasPermission = useAuthStore((state) => state.hasPermission);
  const setPermissions = useAuthStore((state) => state.setPermissions);
  const permissions = useAuthStore((state) => state.permissions);
  const isFullAccess = (user?.role || '').toLowerCase() === 'superadmin' || String(user?.employee_id || '') === '007';
  const isStaffAdmin = isFullAccess || (user?.role || '').toLowerCase() === 'hr' || user?.is_admin === true;   // pt.604 — mirrors the server gate
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardData, setDashboardData] = useState<any>(null);

  // Fetch RBAC permissions on mount if not loaded
  useEffect(() => {
    if (user?.employee_id && Object.keys(permissions).length === 0) {
      api.get(`/user-rbac/${user.employee_id}`).then(res => {
        if (res.data?.effective_permissions) setPermissions(res.data.effective_permissions);
      }).catch(() => {});
    }
  }, [user?.employee_id]);

  const loadDashboard = async () => {
    try {
      const response = await dashboardAPI.getHRDashboard();
      setDashboardData(response.data);
    } catch (error) {
      console.error('Error loading dashboard:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => { loadDashboard(); }, [user]);

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboard();
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} edges={['bottom', 'left', 'right']}>
      <TopBar compact title="HR Control Panel" back={false} />

      <ScrollView
        style={styles.scrollView}
        contentContainerStyle={{ paddingBottom: 100 }}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />
        }
      >
        {/* Quick Stats */}
        <View style={styles.statsContainer}>
          <View style={styles.statCard}>
            <Ionicons name="people-outline" size={26} color={Colors.textPrimary} />
            <Text style={styles.statValue}>{dashboardData?.employee_stats?.total || 0}</Text>
            <Text style={styles.statLabel}>Employees</Text>
          </View>
          <View style={styles.statCard}>
            <Ionicons name="business-outline" size={26} color={Colors.textPrimary} />
            <Text style={styles.statValue}>{dashboardData?.organization?.branches || 0}</Text>
            <Text style={styles.statLabel}>Branches</Text>
          </View>
          <View style={styles.statCard}>
            <Ionicons name="document-outline" size={26} color={Colors.textPrimary} />
            <Text style={styles.statValue}>{dashboardData?.assessment_stats?.published_forms || 0}</Text>
            <Text style={styles.statLabel}>Forms</Text>
          </View>
        </View>

        {/* Quick Actions — filtered by RBAC */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Actions</Text>
          {actions
            .filter((a) => (a.staffAdmin ? isStaffAdmin : a.fullAccess ? isFullAccess : (!a.perm || hasPermission(a.perm[0], a.perm[1]))))
            .map((a) => (
            <TouchableOpacity
              key={a.route}
              style={styles.actionCard}
              onPress={() => router.push(a.route as any)}
              testID={`hr-action-${a.route.split('/').pop()}`}
              data-testid={`hr-action-${a.route.split('/').pop()}`}
            >
              <View style={[styles.actionIconContainer, { backgroundColor: a.color + '15' }]}>
                <Text style={{ fontSize: 22 }}>{a.emoji}</Text>
              </View>
              <View style={styles.actionContent}>
                <Text style={styles.actionTitle}>{a.title}</Text>
                <Text style={styles.actionSubtitle}>{a.sub}</Text>
              </View>
              <Text style={{ fontSize: 18, color: Colors.textDisabled }}>›</Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* System Overview */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>System Overview</Text>
          <View style={styles.overviewCard}>
            <View style={styles.overviewRow}>
              <Text style={styles.overviewLabel}>Total Managers</Text>
              <Text style={styles.overviewValue}>{dashboardData?.employee_stats?.by_role?.manager || 0}</Text>
            </View>
            <View style={styles.overviewRow}>
              <Text style={styles.overviewLabel}>Total Directors</Text>
              <Text style={styles.overviewValue}>{dashboardData?.employee_stats?.by_role?.director || 0}</Text>
            </View>
            <View style={[styles.overviewRow, { borderBottomWidth: 0 }]}>
              <Text style={styles.overviewLabel}>Total Responses</Text>
              <Text style={styles.overviewValue}>{dashboardData?.assessment_stats?.total_responses || 0}</Text>
            </View>
          </View>
        </View>

        <View style={{ height: 30 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  header: {
    paddingHorizontal: 24,
    paddingVertical: 16,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  headerTitle: {
    fontSize: 22,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  scrollView: {
    flex: 1,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  statsContainer: {
    flexDirection: 'row',
    paddingHorizontal: 16,
    paddingVertical: 16,
    gap: 10,
  },
  statCard: {
    flex: 1,
    backgroundColor: Colors.cardBackground,
    padding: 16,
    borderRadius: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statValue: {
    fontSize: 22,
    fontWeight: '800',
    color: Colors.textPrimary,
    marginTop: 6,
  },
  statLabel: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
    fontWeight: '500',
  },
  section: {
    paddingHorizontal: 16,
    paddingTop: 8,
    paddingBottom: 8,
  },
  sectionTitle: {
    fontSize: 17,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  actionCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  actionIconContainer: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 14,
  },
  actionContent: {
    flex: 1,
  },
  actionTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 2,
  },
  actionSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  overviewCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  overviewRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  overviewLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
    fontWeight: '500',
  },
  overviewValue: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
});
