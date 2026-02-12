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
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { dashboardAPI, formAPI, userAPI, branchAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import Colors from '../../constants/Colors';

export default function HRPanel() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardData, setDashboardData] = useState<any>(null);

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

  useEffect(() => {
    loadDashboard();
  }, []);

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboard();
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color="#D4AF37" />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>HR Control Panel</Text>
      </View>

      <ScrollView
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#D4AF37" />
        }
      >
        {/* Quick Stats */}
        <View style={styles.statsContainer}>
          <View style={styles.statCard}>
            <Ionicons name="people" size={32} color="#D4AF37" />
            <Text style={styles.statValue}>{dashboardData?.total_employees || 0}</Text>
            <Text style={styles.statLabel}>Employees</Text>
          </View>
          <View style={styles.statCard}>
            <Ionicons name="business" size={32} color="#2196F3" />
            <Text style={styles.statValue}>{dashboardData?.total_branches || 0}</Text>
            <Text style={styles.statLabel}>Branches</Text>
          </View>
          <View style={styles.statCard}>
            <Ionicons name="document-text" size={32} color="#4CAF50" />
            <Text style={styles.statValue}>{dashboardData?.total_forms || 0}</Text>
            <Text style={styles.statLabel}>Forms</Text>
          </View>
        </View>

        {/* Quick Actions */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Actions</Text>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/create-form')}
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="create-outline" size={32} color={Colors.primary} />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>Create New Form</Text>
              <Text style={styles.actionSubtitle}>Build performance review with 9 categories</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color={Colors.textDisabled} />
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/forms')}
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="list-outline" size={32} color="#2196F3" />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>View All Forms</Text>
              <Text style={styles.actionSubtitle}>Manage & publish forms</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color="#666" />
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/create-user')}
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="person-add-outline" size={32} color="#4CAF50" />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>Add Employee</Text>
              <Text style={styles.actionSubtitle}>Create new user account</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color="#666" />
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/departments')}
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="business-outline" size={32} color={Colors.info} />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>Departments</Text>
              <Text style={styles.actionSubtitle}>Add / edit / deactivate departments</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color={Colors.textDisabled} />
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/users')}
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="people-outline" size={32} color="#FF9800" />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>Manage Users</Text>
              <Text style={styles.actionSubtitle}>View & edit employees</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color="#666" />
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.actionCard}
            onPress={() => router.push('/hr/store-targets')}
            data-testid="store-targets-btn"
          >
            <View style={styles.actionIconContainer}>
              <Ionicons name="flag-outline" size={32} color="#E91E63" />
            </View>
            <View style={styles.actionContent}>
              <Text style={styles.actionTitle}>Store Targets</Text>
              <Text style={styles.actionSubtitle}>Set monthly targets per store</Text>
            </View>
            <Ionicons name="chevron-forward" size={24} color={Colors.textDisabled} />
          </TouchableOpacity>
        </View>

        {/* System Overview */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>System Overview</Text>
          <View style={styles.overviewCard}>
            <View style={styles.overviewRow}>
              <Text style={styles.overviewLabel}>Total Managers</Text>
              <Text style={styles.overviewValue}>{dashboardData?.total_managers || 0}</Text>
            </View>
            <View style={styles.overviewRow}>
              <Text style={styles.overviewLabel}>Total Directors</Text>
              <Text style={styles.overviewValue}>{dashboardData?.total_directors || 0}</Text>
            </View>
            <View style={styles.overviewRow}>
              <Text style={styles.overviewLabel}>Total Responses</Text>
              <Text style={styles.overviewValue}>{dashboardData?.total_responses || 0}</Text>
            </View>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
  },
  header: {
    paddingHorizontal: 24,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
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
    paddingHorizontal: 24,
    paddingVertical: 16,
    gap: 12,
  },
  statCard: {
    flex: 1,
    backgroundColor: '#16213e',
    padding: 16,
    borderRadius: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  statValue: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
    marginTop: 8,
  },
  statLabel: {
    fontSize: 12,
    color: '#999',
    marginTop: 4,
  },
  section: {
    paddingHorizontal: 24,
    paddingVertical: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 16,
  },
  actionCard: {
    backgroundColor: '#16213e',
    borderRadius: 12,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  actionIconContainer: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: '#1a1a2e',
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: 16,
  },
  actionContent: {
    flex: 1,
  },
  actionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
    marginBottom: 4,
  },
  actionSubtitle: {
    fontSize: 13,
    color: '#999',
  },
  overviewCard: {
    backgroundColor: '#16213e',
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  overviewRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  overviewLabel: {
    fontSize: 14,
    color: '#999',
  },
  overviewValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#fff',
  },
});