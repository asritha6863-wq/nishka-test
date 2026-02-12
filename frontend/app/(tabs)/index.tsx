import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Alert,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAuthStore } from '../../store/authStore';
import { dashboardAPI, assessmentAPI, targetAPI } from '../../services/api';
import { useRouter } from 'expo-router';
import { BarChart } from 'react-native-gifted-charts';

export default function Home() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [dashboardData, setDashboardData] = useState<any>(null);
  const [recentAssessments, setRecentAssessments] = useState<any[]>([]);
  const [targets, setTargets] = useState<any[]>([]);

  // Perform logout action
  const performLogout = async () => {
    try {
      await logout();
      router.replace('/login');
    } catch (error) {
      console.error('Logout error:', error);
      router.replace('/login');
    }
  };

  // Quick logout function with platform-specific confirmation
  const handleQuickLogout = () => {
    if (Platform.OS === 'web') {
      if (window.confirm('Logout and switch to another user?')) {
        performLogout();
      }
    } else {
      Alert.alert(
        'Switch User',
        'Logout and switch to another user?',
        [
          { text: 'Cancel', style: 'cancel' },
          {
            text: 'Logout',
            onPress: performLogout,
            style: 'destructive',
          },
        ]
      );
    }
  };

  const loadDashboard = async () => {
    if (!user) return;

    try {
      let response;
      if (user.role === 'hr') {
        response = await dashboardAPI.getHRDashboard();
      } else if (user.role === 'manager') {
        response = await dashboardAPI.getManagerDashboard(user.employee_id);
      } else {
        response = await dashboardAPI.getEmployeeDashboard(user.employee_id);
        const assessmentsRes = await assessmentAPI.getEmployeeAssessments(user.employee_id);
        setRecentAssessments(assessmentsRes.data.slice(0, 3));
      }
      setDashboardData(response.data);
      
      // Load targets for the current month (for employees, managers, directors)
      if (['employee', 'manager', 'director', 'hod'].includes(user.role)) {
        try {
          const currentMonth = new Date().getMonth() + 1;
          const currentYear = new Date().getFullYear();
          const targetsRes = await targetAPI.getEmployeeTargets(user.employee_id);
          // Filter for current month/year
          const currentTargets = targetsRes.data.filter((t: any) => 
            t.month === currentMonth && t.year === currentYear
          );
          setTargets(currentTargets);
        } catch (err) {
          console.log('No targets found');
          setTargets([]);
        }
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
  }, [user]);

  const onRefresh = () => {
    setRefreshing(true);
    loadDashboard();
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good Morning';
    if (hour < 18) return 'Good Afternoon';
    return 'Good Evening';
  };

  const getMonthName = (month: number) => {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return months[month - 1];
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'approved': return '#4CAF50';
      case 'submitted': return '#FF9800';
      case 'rejected': return '#F44336';
      default: return '#666';
    }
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
      <ScrollView
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor="#D4AF37" />
        }
      >
        {/* Header */}
        <View style={styles.header}>
          <View>
            <Text style={styles.greeting}>{getGreeting()},</Text>
            <Text style={styles.userName}>{user?.name}</Text>
          </View>
          <View style={styles.headerRight}>
            <View style={styles.roleContainer}>
              <Text style={styles.roleText}>{user?.role.toUpperCase()}</Text>
            </View>
            <TouchableOpacity style={styles.logoutBtn} onPress={handleQuickLogout}>
              <Ionicons name="log-out-outline" size={22} color="#F44336" />
            </TouchableOpacity>
          </View>
        </View>

        {/* Employee Dashboard */}
        {user?.role === 'employee' && dashboardData && (
          <>
            {/* Stats Cards */}
            <View style={styles.statsContainer}>
              <View style={styles.statCard}>
                <Ionicons name="trophy" size={32} color="#D4AF37" />
                <Text style={styles.statValue}>{dashboardData.year_average || 0}</Text>
                <Text style={styles.statLabel}>Avg Score</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="checkmark-circle" size={32} color="#4CAF50" />
                <Text style={styles.statValue}>{dashboardData.approved_count || 0}</Text>
                <Text style={styles.statLabel}>Approved</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="document-text" size={32} color="#2196F3" />
                <Text style={styles.statValue}>{dashboardData.total_assessments || 0}</Text>
                <Text style={styles.statLabel}>Assessments</Text>
              </View>
            </View>

            {/* Monthly Targets Section */}
            {targets.length > 0 && (
              <View style={styles.section}>
                <View style={styles.sectionHeader}>
                  <Text style={styles.sectionTitle}>🎯 Monthly Targets</Text>
                  <Text style={styles.monthLabel}>
                    {new Date().toLocaleString('default', { month: 'long', year: 'numeric' })}
                  </Text>
                </View>
                <View style={styles.targetsCard}>
                  {targets.map((target, index) => (
                    <View key={target.id || index} style={styles.targetRow}>
                      <View style={styles.targetInfo}>
                        <Ionicons name="flag" size={20} color="#D4AF37" />
                        <Text style={styles.targetLabel}>
                          Target {index + 1}
                        </Text>
                      </View>
                      <View style={styles.targetValueContainer}>
                        <Text style={styles.targetValue}>
                          ₹{target.target_value?.toLocaleString() || '0'}
                        </Text>
                        <Text style={styles.targetSubtext}>to achieve</Text>
                      </View>
                    </View>
                  ))}
                  <View style={styles.targetNote}>
                    <Ionicons name="information-circle-outline" size={16} color="#888" />
                    <Text style={styles.targetNoteText}>
                      Weekly achievements will be updated from ERP/backend
                    </Text>
                  </View>
                </View>
              </View>
            )}

            {targets.length === 0 && (
              <View style={styles.section}>
                <View style={styles.sectionHeader}>
                  <Text style={styles.sectionTitle}>🎯 Monthly Targets</Text>
                </View>
                <View style={styles.noTargetsCard}>
                  <Ionicons name="flag-outline" size={32} color="#888" />
                  <Text style={styles.noTargetsText}>No targets set for this month</Text>
                  <Text style={styles.noTargetsSubtext}>Contact HR to set your monthly targets</Text>
                </View>
              </View>
            )}

            {/* Performance Breakdown */}
            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Performance Overview</Text>
              <View style={styles.performanceCard}>
                <View style={styles.performanceRow}>
                  <Text style={styles.performanceLabel}>Quantitative</Text>
                  <Text style={styles.performanceValue}>{dashboardData.quantitative_average || 0}/70</Text>
                </View>
                <View style={styles.progressBar}>
                  <View style={[styles.progressFill, { width: `${((dashboardData.quantitative_average || 0) / 70) * 100}%` }]} />
                </View>
                <View style={styles.performanceRow}>
                  <Text style={styles.performanceLabel}>Qualitative</Text>
                  <Text style={styles.performanceValue}>{dashboardData.qualitative_average || 0}/30</Text>
                </View>
                <View style={styles.progressBar}>
                  <View style={[styles.progressFill, { width: `${((dashboardData.qualitative_average || 0) / 30) * 100}%`, backgroundColor: '#9C27B0' }]} />
                </View>
              </View>
            </View>

            {/* Recent Assessments */}
            <View style={styles.section}>
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionTitle}>Recent Assessments</Text>
                <TouchableOpacity onPress={() => router.push('/assessments')}>
                  <Text style={styles.viewAllText}>View All</Text>
                </TouchableOpacity>
              </View>
              {recentAssessments.map((assessment) => (
                <View key={assessment.id} style={styles.assessmentCard}>
                  <View style={styles.assessmentHeader}>
                    <Text style={styles.assessmentMonth}>{getMonthName(assessment.month)} {assessment.year}</Text>
                    <View style={[styles.statusBadge, { backgroundColor: getStatusColor(assessment.status) }]}>
                      <Text style={styles.statusText}>{assessment.status.toUpperCase()}</Text>
                    </View>
                  </View>
                  <Text style={styles.assessmentScore}>Score: {assessment.total_score}/100</Text>
                </View>
              ))}
            </View>
          </>
        )}

        {/* Manager Dashboard */}
        {user?.role === 'manager' && dashboardData && (
          <>
            <View style={styles.statsContainer}>
              <View style={styles.statCard}>
                <Ionicons name="people" size={32} color="#D4AF37" />
                <Text style={styles.statValue}>{dashboardData.team_size || 0}</Text>
                <Text style={styles.statLabel}>Team Size</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="time" size={32} color="#FF9800" />
                <Text style={styles.statValue}>{dashboardData.pending_reviews || 0}</Text>
                <Text style={styles.statLabel}>Pending</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="checkmark-done" size={32} color="#4CAF50" />
                <Text style={styles.statValue}>{dashboardData.approved_count || 0}</Text>
                <Text style={styles.statLabel}>Approved</Text>
              </View>
            </View>

            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Action Required</Text>
              <TouchableOpacity
                style={styles.actionButton}
                onPress={() => router.push('/team')}
              >
                <Ionicons name="document-text" size={24} color="#fff" />
                <Text style={styles.actionButtonText}>Review {dashboardData.pending_reviews} Assessments</Text>
                <Ionicons name="chevron-forward" size={24} color="#fff" />
              </TouchableOpacity>
            </View>
          </>
        )}

        {/* HR Dashboard */}
        {user?.role === 'hr' && dashboardData && (
          <>
            <View style={styles.statsContainer}>
              <View style={styles.statCard}>
                <Ionicons name="people" size={32} color="#D4AF37" />
                <Text style={styles.statValue}>{dashboardData.total_employees || 0}</Text>
                <Text style={styles.statLabel}>Employees</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="person" size={32} color="#2196F3" />
                <Text style={styles.statValue}>{dashboardData.total_managers || 0}</Text>
                <Text style={styles.statLabel}>Managers</Text>
              </View>
              <View style={styles.statCard}>
                <Ionicons name="trending-up" size={32} color="#4CAF50" />
                <Text style={styles.statValue}>{dashboardData.average_performance || 0}</Text>
                <Text style={styles.statLabel}>Avg Perf</Text>
              </View>
            </View>

            <View style={styles.section}>
              <Text style={styles.sectionTitle}>System Overview</Text>
              <View style={styles.hrCard}>
                <View style={styles.hrRow}>
                  <Text style={styles.hrLabel}>Total Assessments</Text>
                  <Text style={styles.hrValue}>{dashboardData.total_assessments || 0}</Text>
                </View>
                <View style={styles.hrRow}>
                  <Text style={styles.hrLabel}>Approved</Text>
                  <Text style={[styles.hrValue, { color: '#4CAF50' }]}>{dashboardData.approved_assessments || 0}</Text>
                </View>
                <View style={styles.hrRow}>
                  <Text style={styles.hrLabel}>Pending Reviews</Text>
                  <Text style={[styles.hrValue, { color: '#FF9800' }]}>{dashboardData.pending_reviews || 0}</Text>
                </View>
              </View>
            </View>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#1a1a2e',
  },
  scrollView: {
    flex: 1,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 24,
  },
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  logoutBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: '#16213e',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: '#F44336',
  },
  greeting: {
    fontSize: 16,
    color: '#999',
  },
  userName: {
    fontSize: 24,
    fontWeight: 'bold',
    color: '#fff',
    marginTop: 4,
  },
  roleContainer: {
    backgroundColor: '#D4AF37',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  roleText: {
    color: '#1a1a2e',
    fontWeight: 'bold',
    fontSize: 12,
  },
  statsContainer: {
    flexDirection: 'row',
    paddingHorizontal: 24,
    marginBottom: 24,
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
    marginBottom: 24,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: 'bold',
    color: '#fff',
    marginBottom: 16,
  },
  viewAllText: {
    color: '#D4AF37',
    fontSize: 14,
  },
  performanceCard: {
    backgroundColor: '#16213e',
    padding: 20,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  performanceRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  performanceLabel: {
    fontSize: 14,
    color: '#999',
  },
  performanceValue: {
    fontSize: 14,
    fontWeight: 'bold',
    color: '#fff',
  },
  progressBar: {
    height: 8,
    backgroundColor: '#2a3f5f',
    borderRadius: 4,
    overflow: 'hidden',
    marginBottom: 16,
  },
  progressFill: {
    height: '100%',
    backgroundColor: '#D4AF37',
  },
  assessmentCard: {
    backgroundColor: '#16213e',
    padding: 16,
    borderRadius: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  assessmentHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  assessmentMonth: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#fff',
  },
  statusBadge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  statusText: {
    color: '#fff',
    fontSize: 10,
    fontWeight: 'bold',
  },
  assessmentScore: {
    fontSize: 14,
    color: '#D4AF37',
  },
  actionButton: {
    backgroundColor: '#D4AF37',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 20,
    borderRadius: 12,
  },
  actionButtonText: {
    flex: 1,
    marginLeft: 12,
    fontSize: 16,
    fontWeight: 'bold',
    color: '#1a1a2e',
  },
  hrCard: {
    backgroundColor: '#16213e',
    padding: 20,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  hrRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  hrLabel: {
    fontSize: 14,
    color: '#999',
  },
  hrValue: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#fff',
  },
  // Targets section styles
  monthLabel: {
    fontSize: 12,
    color: '#D4AF37',
    fontWeight: '500',
  },
  targetsCard: {
    backgroundColor: '#16213e',
    padding: 16,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#D4AF37',
  },
  targetRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#2a3f5f',
  },
  targetInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  targetLabel: {
    fontSize: 14,
    color: '#fff',
    fontWeight: '500',
  },
  targetValueContainer: {
    alignItems: 'flex-end',
  },
  targetValue: {
    fontSize: 20,
    fontWeight: 'bold',
    color: '#D4AF37',
  },
  targetSubtext: {
    fontSize: 11,
    color: '#888',
  },
  targetNote: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 12,
    paddingTop: 12,
  },
  targetNoteText: {
    fontSize: 12,
    color: '#888',
    flex: 1,
  },
  noTargetsCard: {
    backgroundColor: '#16213e',
    padding: 24,
    borderRadius: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#2a3f5f',
  },
  noTargetsText: {
    fontSize: 16,
    color: '#fff',
    marginTop: 12,
  },
  noTargetsSubtext: {
    fontSize: 12,
    color: '#888',
    marginTop: 4,
  },
});