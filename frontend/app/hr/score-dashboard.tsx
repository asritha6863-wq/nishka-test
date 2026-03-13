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
import { useRouter, useNavigation } from 'expo-router';
import { formAPI, branchAPI, scoresAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';
import { Colors } from '../../constants/Colors';

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'
];

const getRankColor = (rank: number) => {
  if (rank === 1) return '#FFD700';
  if (rank === 2) return '#C0C0C0';
  if (rank === 3) return '#CD7F32';
  return Colors.textSecondary;
};

const getPerformanceColor = (pct: number) => {
  if (pct >= 100) return Colors.success;
  if (pct >= 80) return '#8BC34A';
  if (pct >= 60) return Colors.warning;
  if (pct >= 40) return '#FF9800';
  return Colors.error;
};

export default function ScoreDashboard() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [branches, setBranches] = useState<any[]>([]);
  const [selectedForm, setSelectedForm] = useState<any>(null);
  const [selectedBranch, setSelectedBranch] = useState<any>(null);
  const [selectedMonth, setSelectedMonth] = useState(new Date().getMonth() + 1);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [scores, setScores] = useState<any[]>([]);
  const [loadingScores, setLoadingScores] = useState(false);

  useEffect(() => { loadInitialData(); }, []);

  useEffect(() => {
    if (selectedForm && selectedBranch) {
      loadScores();
    }
  }, [selectedForm, selectedBranch, selectedMonth, selectedYear]);

  const loadInitialData = async () => {
    try {
      const [formsRes, branchesRes] = await Promise.all([
        formAPI.getAllForms('published'),
        branchAPI.getAllBranches(),
      ]);
      const publishedForms = formsRes.data || [];
      const allBranches = (branchesRes.data || []).filter((b: any) => b.branch_id !== 'HEAD_OFFICE');
      setForms(publishedForms);
      setBranches(allBranches);

      // Auto-select first form and branch based on user role
      if (publishedForms.length > 0) setSelectedForm(publishedForms[0]);
      if (user?.role === 'director' && user?.branch_id) {
        const userBranch = allBranches.find((b: any) => b.branch_id === user.branch_id);
        if (userBranch) setSelectedBranch(userBranch);
      } else if (allBranches.length > 0) {
        setSelectedBranch(allBranches[0]);
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadScores = async () => {
    if (!selectedForm || !selectedBranch) return;
    setLoadingScores(true);
    try {
      const res = await scoresAPI.getStoreSummary(
        selectedBranch.branch_id,
        selectedForm.form_id,
        selectedMonth,
        selectedYear
      );
      setScores(res.data || []);
    } catch (error) {
      console.error('Error loading scores:', error);
      setScores([]);
    } finally {
      setLoadingScores(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadScores();
  };

  // Determine if user is Director (limited to own branch)
  const isDirector = user?.role === 'director';

  if (loading) {
    return (
      <SafeAreaView style={styles.container}>
        <ActivityIndicator size="large" color={Colors.primary} style={{ marginTop: 40 }} />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backBtn} data-testid="back-button">
          <Text style={{ fontSize: 24, color: Colors.textPrimary }}>←</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Score Dashboard</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView
        style={styles.content}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />
        }
      >
        {/* Form Selector */}
        <Text style={styles.sectionLabel}>Form</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
          {forms.map((f) => (
            <TouchableOpacity
              key={f.form_id}
              style={[styles.chip, selectedForm?.form_id === f.form_id && styles.chipActive]}
              onPress={() => setSelectedForm(f)}
            >
              <Text style={[styles.chipText, selectedForm?.form_id === f.form_id && styles.chipTextActive]}>
                {f.title}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        {/* Branch Selector (COO/HR see all, Director sees own) */}
        {!isDirector && (
          <>
            <Text style={styles.sectionLabel}>Store</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
              {branches.map((b) => (
                <TouchableOpacity
                  key={b.branch_id}
                  style={[styles.chip, selectedBranch?.branch_id === b.branch_id && styles.chipActive]}
                  onPress={() => setSelectedBranch(b)}
                >
                  <Text style={[styles.chipText, selectedBranch?.branch_id === b.branch_id && styles.chipTextActive]}>
                    {b.name}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </>
        )}

        {/* Period */}
        <View style={styles.periodRow}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flex: 1 }}>
            {MONTHS.map((m, i) => (
              <TouchableOpacity
                key={i}
                style={[styles.monthChip, selectedMonth === i + 1 && styles.chipActive]}
                onPress={() => setSelectedMonth(i + 1)}
              >
                <Text style={[styles.monthText, selectedMonth === i + 1 && styles.chipTextActive]}>
                  {m.slice(0, 3)}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          <View style={styles.yearRow}>
            <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
              <Text style={{ fontSize: 16, color: Colors.textPrimary }}>‹</Text>
            </TouchableOpacity>
            <Text style={styles.yearText}>{selectedYear}</Text>
            <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
              <Text style={{ fontSize: 16, color: Colors.textPrimary }}>›</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Store Banner */}
        {selectedBranch && (
          <View style={styles.storeBanner}>
            <Text style={{ fontSize: 20, color: Colors.primary }}>🏪</Text>
            <Text style={styles.storeBannerText}>
              {selectedBranch.name} - {MONTHS[selectedMonth - 1]} {selectedYear}
            </Text>
          </View>
        )}

        {/* Loading */}
        {loadingScores && (
          <ActivityIndicator size="small" color={Colors.primary} style={{ marginVertical: 20 }} />
        )}

        {/* Leaderboard */}
        {!loadingScores && scores.length > 0 && (
          <View style={styles.leaderboard}>
            {scores.map((emp, index) => {
              const rank = index + 1;
              const pct = emp.percentage || 0;
              const performanceColor = getPerformanceColor(pct);
              const rankColor = getRankColor(rank);

              return (
                <View key={emp.employee_id} style={styles.leaderRow} data-testid={`score-row-${emp.employee_id}`}>
                  {/* Rank */}
                  <View style={[styles.rankBadge, { backgroundColor: rankColor + '20', borderColor: rankColor + '40' }]}>
                    <Text style={[styles.rankText, { color: rankColor }]}>
                      {rank <= 3 ? ['1st', '2nd', '3rd'][rank - 1] : `${rank}th`}
                    </Text>
                  </View>

                  {/* Employee Info */}
                  <View style={styles.empSection}>
                    <View style={styles.empNameRow}>
                      <Text style={styles.empName}>{emp.employee_name}</Text>
                      <View style={styles.statusDots}>
                        {emp.has_targets && (
                          <View style={[styles.statusDot, { backgroundColor: Colors.success }]} />
                        )}
                        {emp.has_response && (
                          <View style={[styles.statusDot, { backgroundColor: Colors.info }]} />
                        )}
                      </View>
                    </View>

                    {/* Progress Bar */}
                    <View style={styles.progressContainer}>
                      <View style={styles.progressTrack}>
                        <View
                          style={[
                            styles.progressFill,
                            { width: `${Math.min(pct, 100)}%`, backgroundColor: performanceColor }
                          ]}
                        />
                      </View>
                      <Text style={[styles.pctText, { color: performanceColor }]}>
                        {pct.toFixed(1)}%
                      </Text>
                    </View>

                    {/* Score Detail */}
                    <View style={styles.scoreDetail}>
                      <Text style={styles.scoreText}>
                        Score: {emp.total_score.toFixed(1)} / {emp.total_max_score.toFixed(1)}
                      </Text>
                      {!emp.has_targets && (
                        <Text style={styles.noTargetLabel}>No targets assigned</Text>
                      )}
                      {emp.has_targets && !emp.has_response && (
                        <Text style={styles.pendingLabel}>Pending submission</Text>
                      )}
                    </View>
                  </View>
                </View>
              );
            })}

            {/* Legend */}
            <View style={styles.legend}>
              <View style={styles.legendItem}>
                <View style={[styles.statusDot, { backgroundColor: Colors.success }]} />
                <Text style={styles.legendText}>Targets set</Text>
              </View>
              <View style={styles.legendItem}>
                <View style={[styles.statusDot, { backgroundColor: Colors.info }]} />
                <Text style={styles.legendText}>Response submitted</Text>
              </View>
            </View>
          </View>
        )}

        {/* Empty State */}
        {!loadingScores && scores.length === 0 && selectedForm && selectedBranch && (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 24, color: Colors.textDisabled }}>📊</Text>
            <Text style={styles.emptyTitle}>No Scores Available</Text>
            <Text style={styles.emptySubtitle}>
              No employees found in this store, or targets haven't been set for this period.
            </Text>
          </View>
        )}

        {!selectedForm && (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 24, color: Colors.textDisabled }}>📄</Text>
            <Text style={styles.emptyTitle}>Select a Form</Text>
            <Text style={styles.emptySubtitle}>Choose a published form to view scores.</Text>
          </View>
        )}

        <View style={{ height: 40 }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: Colors.background },
  header: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 14,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  backBtn: { padding: 12, paddingHorizontal: 16, borderRadius: 12, backgroundColor: '#FFFFFF', marginRight: 16, shadowColor: '#000', shadowOffset: { width: 0, height: 1 }, shadowOpacity: 0.1, shadowRadius: 2, elevation: 2 },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  content: { flex: 1, padding: 16 },
  sectionLabel: { fontSize: 12, fontWeight: '600', color: Colors.textSecondary, marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 },
  chip: {
    paddingHorizontal: 14, paddingVertical: 9, borderRadius: 20, marginRight: 8,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  chipActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText: { fontSize: 13, color: Colors.textSecondary, fontWeight: '500' },
  chipTextActive: { color: Colors.textPrimary },
  periodRow: { flexDirection: 'row', alignItems: 'center', marginBottom: 16, gap: 10 },
  monthChip: {
    paddingHorizontal: 10, paddingVertical: 7, borderRadius: 14, marginRight: 4,
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  monthText: { fontSize: 11, color: Colors.textSecondary, fontWeight: '500' },
  yearRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  yearBtn: {
    width: 28, height: 28, borderRadius: 14, alignItems: 'center', justifyContent: 'center',
    backgroundColor: Colors.cardBackground, borderWidth: 1, borderColor: Colors.border,
  },
  yearText: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  storeBanner: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: Colors.primary + '10', borderRadius: 10, padding: 12, marginBottom: 16,
    borderWidth: 1, borderColor: Colors.primary + '25',
  },
  storeBannerText: { fontSize: 14, fontWeight: '600', color: Colors.primary },
  leaderboard: { gap: 0 },
  leaderRow: {
    flexDirection: 'row', alignItems: 'flex-start',
    backgroundColor: Colors.cardBackground, borderRadius: 12, padding: 14, marginBottom: 10,
    borderWidth: 1, borderColor: Colors.border, gap: 12,
  },
  rankBadge: {
    width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center',
    borderWidth: 1.5, marginTop: 4,
  },
  rankText: { fontSize: 12, fontWeight: '800' },
  empSection: { flex: 1 },
  empNameRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 },
  empName: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  statusDots: { flexDirection: 'row', gap: 4 },
  statusDot: { width: 8, height: 8, borderRadius: 4 },
  progressContainer: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 6 },
  progressTrack: {
    flex: 1, height: 8, borderRadius: 4, backgroundColor: Colors.border, overflow: 'hidden',
  },
  progressFill: { height: '100%', borderRadius: 4 },
  pctText: { fontSize: 14, fontWeight: '800', width: 55, textAlign: 'right' },
  scoreDetail: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  scoreText: { fontSize: 12, color: Colors.textSecondary, fontWeight: '500' },
  noTargetLabel: { fontSize: 11, color: Colors.warning, fontWeight: '500' },
  pendingLabel: { fontSize: 11, color: Colors.info, fontWeight: '500' },
  legend: { flexDirection: 'row', gap: 16, marginTop: 12, paddingHorizontal: 4 },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  legendText: { fontSize: 11, color: Colors.textSecondary },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
});
