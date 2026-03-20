import React, { useEffect, useState, useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity, ActivityIndicator, RefreshControl } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { DirhamSymbol } from '../../components/DirhamSymbol';
import { useRouter } from 'expo-router';

interface IncentiveSummary {
  employee_id: string;
  total_schemes_enrolled: number;
  schemes_by_status: Record<string, number>;
  schemes_by_type: Record<string, number>;
  total_first_installments: number;
  gross_incentive_earned: number;
  pending_amount: number;
  eligible_amount: number;
  negative_deductions: number;
  net_payable: number;
  total_paid: number;
  balance_to_pay: number;
}

export default function IncentivesTab() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [summary, setSummary] = useState<IncentiveSummary | null>(null);
  const [schemes, setSchemes] = useState<any[]>([]);

  const loadData = useCallback(async () => {
    if (!user?.employee_id) return;
    
    try {
      const [summaryRes, schemesRes] = await Promise.all([
        api.get(`/scheme-incentives/summary/${user.employee_id}`),
        api.get(`/scheme-incentives?employee_id=${user.employee_id}`).catch(() => ({ data: [] })),
      ]);
      setSummary(summaryRes.data);
      setSchemes(schemesRes.data || []);
    } catch (error) {
      console.error('Error loading incentives:', error);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [user?.employee_id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const onRefresh = () => {
    setRefreshing(true);
    loadData();
  };

  const getStatusColor = (status: string) => {
    switch (status?.toLowerCase()) {
      case 'eligible': return '#10B981';
      case 'active': return '#3B82F6';
      case 'pending': return '#F59E0B';
      case 'completed': return '#8B5CF6';
      case 'closed': return '#6B7280';
      case 'negative': return '#EF4444';
      default: return Colors.textSecondary;
    }
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading your incentives...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView 
        style={styles.scrollView}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} colors={[Colors.primary]} />
        }
        showsVerticalScrollIndicator={false}
      >
        {/* Header */}
        <View style={styles.header}>
          <Text style={styles.headerTitle}>My Incentives</Text>
          <Text style={styles.headerSubtitle}>Track your earnings & rewards</Text>
        </View>

        {summary ? (
          <>
            {/* Summary Cards */}
            <View style={styles.summaryGrid}>
              <View style={[styles.summaryCard, { backgroundColor: '#D1FAE5' }]}>
                <Text style={styles.summaryLabel}>Total Earned</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#10B981" />
                  <Text style={[styles.summaryValue, { color: '#10B981' }]}>
                    {summary.gross_incentive_earned.toLocaleString()}
                  </Text>
                </View>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#DBEAFE' }]}>
                <Text style={styles.summaryLabel}>Paid</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#3B82F6" />
                  <Text style={[styles.summaryValue, { color: '#3B82F6' }]}>
                    {summary.total_paid.toLocaleString()}
                  </Text>
                </View>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#FEF3C7' }]}>
                <Text style={styles.summaryLabel}>Pending</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#F59E0B" />
                  <Text style={[styles.summaryValue, { color: '#F59E0B' }]}>
                    {summary.pending_amount.toLocaleString()}
                  </Text>
                </View>
              </View>
              <View style={[styles.summaryCard, { backgroundColor: '#E0E7FF' }]}>
                <Text style={styles.summaryLabel}>Balance</Text>
                <View style={styles.amountRow}>
                  <DirhamSymbol size={16} color="#6366F1" />
                  <Text style={[styles.summaryValue, { color: '#6366F1' }]}>
                    {summary.balance_to_pay.toLocaleString()}
                  </Text>
                </View>
              </View>
            </View>

            {/* Scheme Stats */}
            <View style={styles.statsCard}>
              <Text style={styles.statsTitle}>My Schemes ({summary.total_schemes_enrolled})</Text>
              <View style={styles.statsGrid}>
                {Object.entries(summary.schemes_by_status || {}).map(([status, count]) => (
                  <View key={status} style={styles.statItem}>
                    <View style={[styles.statDot, { backgroundColor: getStatusColor(status) }]} />
                    <Text style={styles.statText}>{status}: {count}</Text>
                  </View>
                ))}
              </View>
            </View>

            {/* Eligible Amount Highlight */}
            {summary.eligible_amount > 0 && (
              <View style={styles.eligibleCard}>
                <Ionicons name="checkmark-circle" size={24} color="#10B981" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={styles.eligibleLabel}>Eligible to Receive</Text>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={20} color="#10B981" />
                    <Text style={styles.eligibleValue}>{summary.eligible_amount.toLocaleString()}</Text>
                  </View>
                </View>
              </View>
            )}

            {/* Negative Deductions Warning */}
            {summary.negative_deductions > 0 && (
              <View style={[styles.eligibleCard, { backgroundColor: '#FEE2E2', borderColor: '#FECACA' }]}>
                <Ionicons name="warning" size={24} color="#EF4444" />
                <View style={{ flex: 1, marginLeft: 12 }}>
                  <Text style={[styles.eligibleLabel, { color: '#B91C1C' }]}>Deductions</Text>
                  <View style={styles.amountRow}>
                    <DirhamSymbol size={20} color="#EF4444" />
                    <Text style={[styles.eligibleValue, { color: '#EF4444' }]}>
                      -{summary.negative_deductions.toLocaleString()}
                    </Text>
                  </View>
                </View>
              </View>
            )}

            {/* Recent Schemes - Summary Only, No Customer Details */}
            <Text style={styles.sectionTitle}>My Scheme Summary</Text>
            {schemes.length === 0 ? (
              <View style={styles.emptyState}>
                <Ionicons name="folder-open-outline" size={40} color={Colors.textDisabled} />
                <Text style={styles.emptyText}>No scheme records found</Text>
              </View>
            ) : (
              <View style={styles.schemesSummaryCard}>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Total Records</Text>
                  <Text style={styles.schemeSummaryValue}>{schemes.length}</Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Eligible Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#10B981' }]}>
                    {schemes.filter(s => s.status === 'eligible' || s.status === 'Eligible').length}
                  </Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Active Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#3B82F6' }]}>
                    {schemes.filter(s => s.status === 'active' || s.status === 'Active').length}
                  </Text>
                </View>
                <View style={styles.schemeSummaryRow}>
                  <Text style={styles.schemeSummaryLabel}>Completed Schemes</Text>
                  <Text style={[styles.schemeSummaryValue, { color: '#8B5CF6' }]}>
                    {schemes.filter(s => s.status === 'completed' || s.status === 'Completed').length}
                  </Text>
                </View>
              </View>
            )}
          </>
        ) : (
          <View style={styles.emptyState}>
            <Ionicons name="gift-outline" size={64} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>No Incentive Data</Text>
            <Text style={styles.emptySubtext}>
              Your scheme incentive summary will appear here once you have enrolled schemes.
            </Text>
          </View>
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
  scrollView: {
    flex: 1,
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
  header: {
    padding: 20,
    paddingBottom: 12,
  },
  headerTitle: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  headerSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  summaryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: 16,
    gap: 12,
    marginBottom: 16,
  },
  summaryCard: {
    width: '47%',
    padding: 16,
    borderRadius: 12,
  },
  summaryLabel: {
    fontSize: 12,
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
  statsCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statsTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  statItem: {
    flexDirection: 'row',
    alignItems: 'center',
    marginRight: 16,
  },
  statDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 6,
  },
  statText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  eligibleCard: {
    marginHorizontal: 16,
    backgroundColor: '#D1FAE5',
    borderRadius: 12,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#A7F3D0',
  },
  eligibleLabel: {
    fontSize: 12,
    color: '#065F46',
    marginBottom: 2,
  },
  eligibleValue: {
    fontSize: 22,
    fontWeight: '700',
    color: '#10B981',
    marginLeft: 4,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginHorizontal: 16,
    marginBottom: 12,
    marginTop: 8,
  },
  schemeCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  schemeHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  schemeCustomer: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    flex: 1,
  },
  schemeBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  schemeBadgeText: {
    fontSize: 11,
    fontWeight: '600',
    textTransform: 'uppercase',
  },
  schemeType: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginBottom: 10,
  },
  schemeDetails: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  schemeDetailItem: {},
  schemeDetailLabel: {
    fontSize: 10,
    color: Colors.textDisabled,
    marginBottom: 2,
  },
  schemeDetailValue: {
    fontSize: 13,
    color: Colors.textPrimary,
  },
  emptyState: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 60,
    paddingHorizontal: 20,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginTop: 16,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
  emptySubtext: {
    fontSize: 14,
    color: Colors.textDisabled,
    marginTop: 8,
    textAlign: 'center',
  },
  schemesSummaryCard: {
    marginHorizontal: 16,
    backgroundColor: Colors.cardBackground,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  schemeSummaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  schemeSummaryLabel: {
    fontSize: 14,
    color: Colors.textSecondary,
  },
  schemeSummaryValue: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
});
