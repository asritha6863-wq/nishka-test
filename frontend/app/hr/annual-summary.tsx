import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Platform,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import Colors from '../../constants/Colors';
import { BarChart } from 'react-native-gifted-charts';

interface EmployeeSummary {
  employee_id: string;
  name: string;
  role: string;
  department: string;
  branch_name: string;
  total_reviews: number;
  avg_score: number;
  reviews: {
    form_title: string;
    form_type: string;
    score: number;
    completed_date: string;
  }[];
}

export default function AnnualSummary() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [summaries, setSummaries] = useState<EmployeeSummary[]>([]);
  const [selectedEmployee, setSelectedEmployee] = useState<EmployeeSummary | null>(null);

  const years = [2024, 2025, 2026];

  useEffect(() => {
    loadSummaries();
  }, [selectedYear]);

  const loadSummaries = async () => {
    setLoading(true);
    try {
      const res = await api.get(`/reports/annual-summary?year=${selectedYear}`);
      setSummaries(res.data || []);
    } catch (error) {
      console.error('Error loading annual summaries:', error);
      setSummaries([]);
    } finally {
      setLoading(false);
    }
  };

  const getScoreColor = (score: number) => {
    if (score >= 80) return '#4CAF50';
    if (score >= 60) return '#FF9800';
    return '#F44336';
  };

  const getChartData = (employee: EmployeeSummary) => {
    return employee.reviews.map((r, i) => ({
      value: r.score,
      label: r.form_type.substring(0, 3).toUpperCase(),
      frontColor: getScoreColor(r.score),
    }));
  };

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={Colors.primary} />
          <Text style={styles.loadingText}>Loading Annual Summaries...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity style={styles.backButton} onPress={() => router.back()}>
          <Text style={{ fontSize: 18 }}>←</Text>
        </TouchableOpacity>
        <View>
          <Text style={styles.headerTitle}>Annual Summary Reports</Text>
          <Text style={styles.headerSubtitle}>Consolidated Performance Overview</Text>
        </View>
      </View>

      {/* Year Selector */}
      <View style={styles.yearSelector}>
        {years.map(year => (
          <TouchableOpacity
            key={year}
            style={[styles.yearBtn, selectedYear === year && styles.yearBtnActive]}
            onPress={() => setSelectedYear(year)}
          >
            <Text style={[styles.yearBtnText, selectedYear === year && styles.yearBtnTextActive]}>
              {year}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView style={styles.content} showsVerticalScrollIndicator={false}>
        {/* Summary Stats */}
        <View style={styles.statsRow}>
          <View style={styles.statCard}>
            <Text style={styles.statValue}>{summaries.length}</Text>
            <Text style={styles.statLabel}>Employees</Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statValue}>
              {summaries.reduce((sum, s) => sum + s.total_reviews, 0)}
            </Text>
            <Text style={styles.statLabel}>Total Reviews</Text>
          </View>
          <View style={styles.statCard}>
            <Text style={[styles.statValue, { color: Colors.success }]}>
              {summaries.length > 0 
                ? (summaries.reduce((sum, s) => sum + s.avg_score, 0) / summaries.length).toFixed(1)
                : '0'}%
            </Text>
            <Text style={styles.statLabel}>Avg Score</Text>
          </View>
        </View>

        {/* Employee Summary Cards */}
        <Text style={styles.sectionTitle}>👥 Employee Performance Summary</Text>
        
        {summaries.length === 0 ? (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 48, marginBottom: 16 }}>📊</Text>
            <Text style={styles.emptyTitle}>No Data Available</Text>
            <Text style={styles.emptyText}>No completed reviews found for {selectedYear}</Text>
          </View>
        ) : (
          summaries.map((employee) => (
            <TouchableOpacity
              key={employee.employee_id}
              style={[
                styles.employeeCard,
                selectedEmployee?.employee_id === employee.employee_id && styles.employeeCardSelected
              ]}
              onPress={() => setSelectedEmployee(
                selectedEmployee?.employee_id === employee.employee_id ? null : employee
              )}
            >
              <View style={styles.employeeHeader}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.employeeName}>{employee.name}</Text>
                  <Text style={styles.employeeRole}>
                    {employee.role.toUpperCase()} • {employee.department}
                  </Text>
                  <Text style={styles.employeeBranch}>{employee.branch_name}</Text>
                </View>
                <View style={styles.scoreCircle}>
                  <Text style={[styles.scoreValue, { color: getScoreColor(employee.avg_score) }]}>
                    {employee.avg_score.toFixed(1)}%
                  </Text>
                  <Text style={styles.scoreLabel}>Avg</Text>
                </View>
              </View>

              {/* Expanded Details */}
              {selectedEmployee?.employee_id === employee.employee_id && (
                <View style={styles.expandedSection}>
                  <Text style={styles.expandedTitle}>Performance Breakdown</Text>
                  
                  {/* Chart */}
                  {employee.reviews.length > 0 && (
                    <View style={styles.chartContainer}>
                      <BarChart
                        data={getChartData(employee)}
                        barWidth={40}
                        spacing={20}
                        roundedTop
                        hideRules
                        xAxisThickness={0}
                        yAxisThickness={0}
                        yAxisTextStyle={{ color: Colors.textSecondary, fontSize: 10 }}
                        noOfSections={4}
                        maxValue={100}
                        isAnimated
                      />
                    </View>
                  )}

                  {/* Reviews List */}
                  <View style={styles.reviewsList}>
                    {employee.reviews.map((review, idx) => (
                      <View key={idx} style={styles.reviewItem}>
                        <View style={{ flex: 1 }}>
                          <Text style={styles.reviewTitle}>{review.form_title}</Text>
                          <Text style={styles.reviewMeta}>
                            {review.form_type.toUpperCase()} • {review.completed_date}
                          </Text>
                        </View>
                        <Text style={[styles.reviewScore, { color: getScoreColor(review.score) }]}>
                          {review.score.toFixed(1)}%
                        </Text>
                      </View>
                    ))}
                  </View>
                </View>
              )}
            </TouchableOpacity>
          ))
        )}

        <View style={{ height: 100 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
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
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    padding: 12,
    paddingHorizontal: 16,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    marginRight: 16,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2,
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Colors.primary,
  },
  headerSubtitle: {
    fontSize: 12,
    color: Colors.textSecondary,
  },
  yearSelector: {
    flexDirection: 'row',
    padding: 16,
    gap: 12,
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  yearBtn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 10,
    backgroundColor: Colors.background,
    alignItems: 'center',
  },
  yearBtnActive: {
    backgroundColor: Colors.primary,
  },
  yearBtnText: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textSecondary,
  },
  yearBtnTextActive: {
    color: Colors.white,
  },
  content: {
    flex: 1,
    padding: 16,
  },
  statsRow: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 24,
  },
  statCard: {
    flex: 1,
    backgroundColor: Colors.white,
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: Colors.border,
  },
  statValue: {
    fontSize: 24,
    fontWeight: '700',
    color: Colors.primary,
  },
  statLabel: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 16,
  },
  emptyState: {
    alignItems: 'center',
    padding: 40,
    backgroundColor: Colors.white,
    borderRadius: 12,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  emptyText: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginTop: 8,
  },
  employeeCard: {
    backgroundColor: Colors.white,
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  employeeCardSelected: {
    borderColor: Colors.primary,
    borderWidth: 2,
  },
  employeeHeader: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  employeeName: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.textPrimary,
  },
  employeeRole: {
    fontSize: 12,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  employeeBranch: {
    fontSize: 11,
    color: Colors.primary,
    marginTop: 2,
  },
  scoreCircle: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: Colors.background,
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 3,
    borderColor: Colors.primary,
  },
  scoreValue: {
    fontSize: 16,
    fontWeight: '700',
  },
  scoreLabel: {
    fontSize: 10,
    color: Colors.textSecondary,
  },
  expandedSection: {
    marginTop: 16,
    paddingTop: 16,
    borderTopWidth: 1,
    borderTopColor: Colors.border,
  },
  expandedTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 12,
  },
  chartContainer: {
    alignItems: 'center',
    marginBottom: 16,
  },
  reviewsList: {
    gap: 8,
  },
  reviewItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 12,
    backgroundColor: Colors.background,
    borderRadius: 8,
  },
  reviewTitle: {
    fontSize: 13,
    fontWeight: '500',
    color: Colors.textPrimary,
  },
  reviewMeta: {
    fontSize: 11,
    color: Colors.textSecondary,
    marginTop: 2,
  },
  reviewScore: {
    fontSize: 16,
    fontWeight: '700',
  },
});
