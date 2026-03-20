import React, { useEffect, useState, useCallback } from 'react';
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
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Picker } from '@react-native-picker/picker';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { DirhamSymbol } from '../../components/DirhamSymbol';

// Period filter options
const PERIOD_OPTIONS = [
  { label: 'All Time', value: 'all' },
  { label: 'This Month', value: 'month' },
  { label: 'This Quarter', value: 'quarter' },
  { label: 'This Year', value: 'year' },
  { label: 'Last 30 Days', value: '30days' },
  { label: 'Last 90 Days', value: '90days' },
];

export default function DirectorSchemePerformancePage() {
  const router = useRouter();
  const { user, isLoading: authLoading } = useAuthStore();

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [branchData, setBranchData] = useState<any>(null);
  const [employees, setEmployees] = useState<any[]>([]);
  const [periodFilter, setPeriodFilter] = useState('all');
  const [sortBy, setSortBy] = useState<'incentive' | 'schemes' | 'name'>('incentive');

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace('/login');
    }
  }, [authLoading, user]);

  useEffect(() => {
    if (!authLoading && user?.branch_id) {
      loadData();
    }
  }, [authLoading, user, periodFilter]);

  const loadData = async () => {
    if (!user?.branch_id) return;
    
    try {
      // Get branch performance data
      const params = new URLSearchParams();
      if (periodFilter !== 'all') {
        const now = new Date();
        let startDate: Date;
        
        switch (periodFilter) {
          case 'month':
            startDate = new Date(now.getFullYear(), now.getMonth(), 1);
            break;
          case 'quarter':
            const quarter = Math.floor(now.getMonth() / 3);
            startDate = new Date(now.getFullYear(), quarter * 3, 1);
            break;
          case 'year':
            startDate = new Date(now.getFullYear(), 0, 1);
            break;
          case '30days':
            startDate = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
            break;
          case '90days':
            startDate = new Date(now.getTime() - 90 * 24 * 60 * 60 * 1000);
            break;
          default:
            startDate = new Date(2020, 0, 1);
        }
        params.append('start_date', startDate.toISOString().split('T')[0]);
        params.append('end_date', now.toISOString().split('T')[0]);
      }

      const response = await api.get(`/scheme-incentives/branch-performance/${user.branch_id}?${params.toString()}`);
      setBranchData(response.data);
      
      // Sort employees
      if (response.data?.employees) {
        const sorted = [...response.data.employees].sort((a, b) => {
          if (sortBy === 'incentive') return (b.gross_incentive || 0) - (a.gross_incentive || 0);
          if (sortBy === 'schemes') return (b.total_schemes || 0) - (a.total_schemes || 0);
          return (a.employee_name || '').localeCompare(b.employee_name || '');
        });
        setEmployees(sorted);
      }
    } catch (error) {
      console.error('Error loading branch performance:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const onRefresh = useCallback(() => {
    setRefreshing(true);
    loadData();
  }, [user, periodFilter]);

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'eligible': return '#10B981';
      case 'active': return '#3B82F6';
      case 'pending': return '#F59E0B';
      case 'completed': return '#8B5CF6';
      case 'closed': return '#6B7280';
      default: return Colors.textSecondary;
    }
  };

  if (authLoading || loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading branch performance...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user) return null;

  // Check if user is a director
  if (!['director', 'coo', 'chairman', 'superadmin'].includes(user.role || '')) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.accessDenied}>
          <Ionicons name="lock-closed" size={64} color={Colors.textDisabled} />
          <Text style={styles.accessDeniedText}>Access Denied</Text>
          <Text style={styles.accessDeniedSubtext}>This page is only available to Directors</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container} data-testid="director-scheme-performance">
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton}>
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>My Branch Performance</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView
        style={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[Colors.primary]} />}
        showsVerticalScrollIndicator={false}
      >
        {/* Branch Info */}
        <View style={styles.branchCard}>
          <View style={styles.branchHeader}>
            <Ionicons name="business" size={24} color={Colors.primary} />
            <Text style={styles.branchName}>{branchData?.branch_name || user.branch_name || 'My Branch'}</Text>
          </View>
          <Text style={styles.branchSubtext}>
            {employees.length} employees in your branch
          </Text>
        </View>

        {/* Period Filter */}
        <View style={styles.filterSection}>
          <Text style={styles.filterLabel}>Filter by Period:</Text>
          <View style={styles.pickerContainer}>
            <Picker
              selectedValue={periodFilter}
              onValueChange={setPeriodFilter}
              style={styles.picker}
            >
              {PERIOD_OPTIONS.map(opt => (
                <Picker.Item key={opt.value} label={opt.label} value={opt.value} />
              ))}
            </Picker>
          </View>
        </View>

        {/* Branch Summary */}
        {branchData?.totals && (
          <View style={styles.summaryGrid}>
            <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5' }]}>
              <Text style={styles.summaryLabel}>Gross Incentives</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={14} color="#10B981" />
                <Text style={[styles.summaryValue, { color: '#10B981' }]}>
                  {(branchData.totals.gross_incentive || 0).toLocaleString()}
                </Text>
              </View>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE' }]}>
              <Text style={styles.summaryLabel}>Total Schemes</Text>
              <Text style={[styles.summaryValue, { color: '#3B82F6' }]}>
                {branchData.totals.total_schemes || 0}
              </Text>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7' }]}>
              <Text style={styles.summaryLabel}>Eligible</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={14} color="#F59E0B" />
                <Text style={[styles.summaryValue, { color: '#F59E0B' }]}>
                  {(branchData.totals.eligible || 0).toLocaleString()}
                </Text>
              </View>
            </View>
            <View style={[styles.summaryCard, { backgroundColor: '#E0E7FF' }]}>
              <Text style={styles.summaryLabel}>Net Earned</Text>
              <View style={styles.amountRow}>
                <DirhamSymbol size={14} color="#6366F1" />
                <Text style={[styles.summaryValue, { color: '#6366F1' }]}>
                  {(branchData.totals.net_earned || 0).toLocaleString()}
                </Text>
              </View>
            </View>
          </View>
        )}

        {/* Sort Options */}
        <View style={styles.sortSection}>
          <Text style={styles.sectionTitle}>Employee Rankings</Text>
          <View style={styles.sortButtons}>
            <TouchableOpacity 
              style={[styles.sortBtn, sortBy === 'incentive' && styles.sortBtnActive]}
              onPress={() => setSortBy('incentive')}
            >
              <Text style={[styles.sortBtnText, sortBy === 'incentive' && styles.sortBtnTextActive]}>By Incentive</Text>
            </TouchableOpacity>
            <TouchableOpacity 
              style={[styles.sortBtn, sortBy === 'schemes' && styles.sortBtnActive]}
              onPress={() => setSortBy('schemes')}
            >
              <Text style={[styles.sortBtnText, sortBy === 'schemes' && styles.sortBtnTextActive]}>By Schemes</Text>
            </TouchableOpacity>
            <TouchableOpacity 
              style={[styles.sortBtn, sortBy === 'name' && styles.sortBtnActive]}
              onPress={() => setSortBy('name')}
            >
              <Text style={[styles.sortBtnText, sortBy === 'name' && styles.sortBtnTextActive]}>By Name</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Employee List */}
        {employees.length === 0 ? (
          <View style={styles.emptyState}>
            <Ionicons name="people-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyText}>No employee data found</Text>
          </View>
        ) : (
          employees.map((emp, index) => (
            <View key={emp.employee_id} style={styles.employeeCard}>
              <View style={styles.rankBadge}>
                <Text style={styles.rankText}>#{index + 1}</Text>
              </View>
              <View style={styles.employeeInfo}>
                <Text style={styles.employeeName}>{emp.employee_name}</Text>
                <Text style={styles.employeeId}>{emp.employee_id}</Text>
              </View>
              <View style={styles.employeeStats}>
                <View style={styles.statItem}>
                  <Text style={styles.statValue}>{emp.total_schemes || 0}</Text>
                  <Text style={styles.statLabel}>Schemes</Text>
                </View>
                <View style={styles.statItem}>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={12} color="#10B981" />
                    <Text style={[styles.statValue, { color: '#10B981' }]}>
                      {(emp.gross_incentive || 0).toLocaleString()}
                    </Text>
                  </View>
                  <Text style={styles.statLabel}>Gross</Text>
                </View>
                <View style={styles.statItem}>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={12} color="#3B82F6" />
                    <Text style={[styles.statValue, { color: '#3B82F6' }]}>
                      {(emp.net_earned || 0).toLocaleString()}
                    </Text>
                  </View>
                  <Text style={styles.statLabel}>Net</Text>
                </View>
              </View>
              {/* Status breakdown */}
              <View style={styles.statusBreakdown}>
                {emp.eligible > 0 && (
                  <View style={[styles.statusPill, { backgroundColor: getStatusColor('eligible') + '20' }]}>
                    <Text style={[styles.statusPillText, { color: getStatusColor('eligible') }]}>
                      Eligible: {emp.eligible.toLocaleString()} AED
                    </Text>
                  </View>
                )}
                {emp.pending > 0 && (
                  <View style={[styles.statusPill, { backgroundColor: getStatusColor('pending') + '20' }]}>
                    <Text style={[styles.statusPillText, { color: getStatusColor('pending') }]}>
                      Pending: {emp.pending.toLocaleString()} AED
                    </Text>
                  </View>
                )}
                {emp.deducted > 0 && (
                  <View style={[styles.statusPill, { backgroundColor: '#EF444420' }]}>
                    <Text style={[styles.statusPillText, { color: '#EF4444' }]}>
                      Deducted: {emp.deducted.toLocaleString()} AED
                    </Text>
                  </View>
                )}
              </View>
            </View>
          ))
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
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: Colors.textSecondary,
  },
  accessDenied: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 40,
  },
  accessDeniedText: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  accessDeniedSubtext: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 8,
    textAlign: 'center',
  },
  content: {
    flex: 1,
    padding: 16,
  },
  branchCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  branchHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  branchName: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  branchSubtext: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
    marginLeft: 34,
  },
  filterSection: {
    marginBottom: 16,
  },
  filterLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  pickerContainer: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    overflow: 'hidden',
  },
  picker: {
    height: 50,
    color: Colors.textPrimary,
  },
  summaryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginBottom: 20,
  },
  summaryCard: {
    flex: 1,
    minWidth: '45%',
    padding: 14,
    borderRadius: 12,
    alignItems: 'center',
  },
  summaryLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginBottom: 4,
  },
  summaryValue: {
    fontSize: 20,
    fontWeight: '700',
    marginLeft: 4,
  },
  amountRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  sortSection: {
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  sortButtons: {
    flexDirection: 'row',
    gap: 8,
  },
  sortBtn: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  sortBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  sortBtnText: {
    fontSize: 12,
    fontWeight: '500',
    color: Colors.textSecondary,
  },
  sortBtnTextActive: {
    color: '#fff',
  },
  employeeCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  rankBadge: {
    position: 'absolute',
    top: 10,
    right: 10,
    backgroundColor: Colors.primary + '20',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  rankText: {
    fontSize: 12,
    fontWeight: '700',
    color: Colors.primary,
  },
  employeeInfo: {
    marginBottom: 10,
  },
  employeeName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeId: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeStats: {
    flexDirection: 'row',
    gap: 20,
    marginBottom: 10,
  },
  statItem: {
    alignItems: 'center',
  },
  statValue: {
    fontSize: 16,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  statLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  statusBreakdown: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  statusPill: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
  },
  statusPillText: {
    fontSize: 10,
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  emptyState: {
    alignItems: 'center',
    paddingVertical: 40,
  },
  emptyText: {
    fontSize: 16,
    color: Colors.textSecondary,
    marginTop: 12,
  },
});
