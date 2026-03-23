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
import { useRouter } from 'expo-router';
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
  if (pct >= 90) return Colors.success;
  if (pct >= 75) return '#8BC34A';
  if (pct >= 60) return Colors.warning;
  if (pct >= 40) return '#FF9800';
  return Colors.error;
};

const getStatusBadge = (status: string) => {
  switch (status?.toLowerCase()) {
    case 'approved':
    case 'completed':
      return { text: 'APPROVED', color: Colors.success };
    case 'pending_director_review':
      return { text: 'DIRECTOR REVIEW', color: Colors.info };
    case 'pending_coo_review':
      return { text: 'COO REVIEW', color: Colors.warning };
    case 'pending_manager_review':
      return { text: 'MANAGER REVIEW', color: Colors.info };
    default:
      return { text: status?.toUpperCase() || 'PENDING', color: Colors.textSecondary };
  }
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
  const [selectedMonth, setSelectedMonth] = useState<number | null>(null); // null = All months
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [submissions, setSubmissions] = useState<any[]>([]);
  const [loadingScores, setLoadingScores] = useState(false);

  useEffect(() => { loadInitialData(); }, []);

  useEffect(() => {
    if (selectedBranch) {
      loadSubmissions();
    }
  }, [selectedForm, selectedBranch, selectedMonth, selectedYear]);

  const loadInitialData = async () => {
    try {
      const [formsRes, branchesRes] = await Promise.all([
        formAPI.getAllForms('published'),
        branchAPI.getAllBranches(),
      ]);
      const publishedForms = formsRes.data || [];
      const allBranches = [
        { branch_id: 'ALL', name: 'All Stores' },
        ...(branchesRes.data || []).filter((b: any) => b.branch_id !== 'HEAD_OFFICE')
      ];
      setForms(publishedForms);
      setBranches(allBranches);

      // Auto-select first branch based on user role
      if (user?.role === 'director' && user?.branch_id) {
        const userBranch = allBranches.find((b: any) => b.branch_id === user.branch_id);
        if (userBranch) setSelectedBranch(userBranch);
      } else {
        setSelectedBranch(allBranches[0]); // "All Stores"
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadSubmissions = async () => {
    if (!selectedBranch) return;
    setLoadingScores(true);
    try {
      const res = await scoresAPI.getFormSubmissions(
        selectedBranch.branch_id,
        selectedForm?.form_id || undefined,
        selectedMonth || undefined,
        selectedYear
      );
      setSubmissions(res.data || []);
    } catch (error) {
      console.error('Error loading submissions:', error);
      setSubmissions([]);
    } finally {
      setLoadingScores(false);
      setRefreshing(false);
    }
  };

  const onRefresh = () => {
    setRefreshing(true);
    loadSubmissions();
  };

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
        <Text style={styles.headerTitle}>Form Scores</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView
        style={styles.content}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={Colors.primary} />
        }
      >
        {/* Form Filter - Vertical Dropdown */}
        <Text style={styles.sectionLabel}>Form (Optional)</Text>
        <ScrollView style={styles.verticalFilterContainer} nestedScrollEnabled={true}>
          <TouchableOpacity
            style={[styles.verticalOption, !selectedForm && styles.verticalOptionActive]}
            onPress={() => setSelectedForm(null)}
          >
            <Text style={[styles.verticalOptionText, !selectedForm && styles.verticalOptionTextActive]}>All Forms</Text>
            {!selectedForm && <Text style={styles.checkMark}>✓</Text>}
          </TouchableOpacity>
          {forms.map((f) => (
            <TouchableOpacity
              key={f.form_id}
              style={[styles.verticalOption, selectedForm?.form_id === f.form_id && styles.verticalOptionActive]}
              onPress={() => setSelectedForm(f)}
            >
              <Text style={[styles.verticalOptionText, selectedForm?.form_id === f.form_id && styles.verticalOptionTextActive]} numberOfLines={2}>
                {f.title}
              </Text>
              {selectedForm?.form_id === f.form_id && <Text style={styles.checkMark}>✓</Text>}
            </TouchableOpacity>
          ))}
        </ScrollView>

        {/* Store Filter - Vertical Dropdown */}
        {!isDirector && (
          <>
            <Text style={styles.sectionLabel}>Store</Text>
            <ScrollView style={styles.verticalFilterContainer} nestedScrollEnabled={true}>
              {branches.map((b) => (
                <TouchableOpacity
                  key={b.branch_id}
                  style={[styles.verticalOption, selectedBranch?.branch_id === b.branch_id && styles.verticalOptionActive]}
                  onPress={() => setSelectedBranch(b)}
                >
                  <Text style={[styles.verticalOptionText, selectedBranch?.branch_id === b.branch_id && styles.verticalOptionTextActive]}>
                    {b.name}
                  </Text>
                  {selectedBranch?.branch_id === b.branch_id && <Text style={styles.checkMark}>✓</Text>}
                </TouchableOpacity>
              ))}
            </ScrollView>
          </>
        )}

        {/* Month Filter - Vertical Dropdown with Year */}
        <View style={styles.monthYearRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.sectionLabel}>Month</Text>
            <ScrollView style={styles.verticalFilterContainer} nestedScrollEnabled={true}>
              <TouchableOpacity
                style={[styles.verticalOption, selectedMonth === null && styles.verticalOptionActive]}
                onPress={() => setSelectedMonth(null)}
              >
                <Text style={[styles.verticalOptionText, selectedMonth === null && styles.verticalOptionTextActive]}>All Months</Text>
                {selectedMonth === null && <Text style={styles.checkMark}>✓</Text>}
              </TouchableOpacity>
              {MONTHS.map((m, i) => (
                <TouchableOpacity
                  key={i}
                  style={[styles.verticalOption, selectedMonth === i + 1 && styles.verticalOptionActive]}
                  onPress={() => setSelectedMonth(i + 1)}
                >
                  <Text style={[styles.verticalOptionText, selectedMonth === i + 1 && styles.verticalOptionTextActive]}>
                    {m}
                  </Text>
                  {selectedMonth === i + 1 && <Text style={styles.checkMark}>✓</Text>}
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
          <View style={{ width: 100, marginLeft: 12 }}>
            <Text style={styles.sectionLabel}>Year</Text>
            <View style={styles.yearSelector}>
              <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
                <Text style={{ fontSize: 18, color: Colors.textPrimary }}>‹</Text>
              </TouchableOpacity>
              <Text style={styles.yearText}>{selectedYear}</Text>
              <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
                <Text style={{ fontSize: 18, color: Colors.textPrimary }}>›</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>

        {/* Results Summary */}
        {selectedBranch && (
          <View style={styles.storeBanner}>
            <Text style={{ fontSize: 20, color: Colors.primary }}>📊</Text>
            <Text style={styles.storeBannerText}>
              {selectedBranch.name} {selectedMonth ? `- ${MONTHS[selectedMonth - 1]}` : ''} {selectedYear}
            </Text>
            <Text style={styles.countBadge}>{submissions.length} submissions</Text>
          </View>
        )}

        {/* Loading */}
        {loadingScores && (
          <ActivityIndicator size="small" color={Colors.primary} style={{ marginVertical: 20 }} />
        )}

        {/* Submissions List */}
        {!loadingScores && submissions.length > 0 && (
          <View style={styles.leaderboard}>
            {submissions.map((sub, index) => {
              const rank = index + 1;
              const pct = sub.percentage || 0;
              const performanceColor = getPerformanceColor(pct);
              const rankColor = getRankColor(rank);
              const statusBadge = getStatusBadge(sub.status);

              return (
                <View key={sub.response_id} style={styles.leaderRow} data-testid={`score-row-${sub.employee_id}`}>
                  {/* Rank */}
                  <View style={[styles.rankBadge, { backgroundColor: rankColor + '20', borderColor: rankColor + '40' }]}>
                    <Text style={[styles.rankText, { color: rankColor }]}>
                      {rank <= 3 ? ['1st', '2nd', '3rd'][rank - 1] : `${rank}th`}
                    </Text>
                  </View>

                  {/* Employee Info */}
                  <View style={styles.empSection}>
                    <View style={styles.empNameRow}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.empName}>{sub.employee_name}</Text>
                        <Text style={styles.empMeta}>{sub.employee_id} • {sub.branch_id}</Text>
                      </View>
                      <View style={[styles.statusBadgeSmall, { backgroundColor: statusBadge.color + '20' }]}>
                        <Text style={[styles.statusBadgeText, { color: statusBadge.color }]}>{statusBadge.text}</Text>
                      </View>
                    </View>

                    {/* Form Title */}
                    <Text style={styles.formTitle}>{sub.form_title}</Text>

                    {/* Scores Row */}
                    <View style={styles.scoresRow}>
                      <View style={styles.scoreBox}>
                        <Text style={styles.scoreLabel}>Self</Text>
                        <Text style={styles.scoreValue}>{sub.self_score}</Text>
                      </View>
                      <View style={styles.scoreBox}>
                        <Text style={styles.scoreLabel}>Manager</Text>
                        <Text style={[styles.scoreValue, { color: Colors.warning }]}>{sub.manager_score ?? '-'}</Text>
                      </View>
                      <View style={styles.scoreBox}>
                        <Text style={styles.scoreLabel}>Director</Text>
                        <Text style={[styles.scoreValue, { color: Colors.info }]}>{sub.director_score ?? '-'}</Text>
                      </View>
                      <View style={[styles.scoreBox, { backgroundColor: performanceColor + '15', borderColor: performanceColor }]}>
                        <Text style={styles.scoreLabel}>Final</Text>
                        <Text style={[styles.scoreValue, { color: performanceColor, fontWeight: '800' }]}>{sub.final_score}</Text>
                      </View>
                    </View>

                    {/* Progress Bar */}
                    <View style={styles.progressContainer}>
                      <View style={styles.progressTrack}>
                        <View style={[styles.progressFill, { width: `${Math.min(pct, 100)}%`, backgroundColor: performanceColor }]} />
                      </View>
                      <Text style={[styles.pctText, { color: performanceColor }]}>{pct.toFixed(1)}%</Text>
                    </View>
                  </View>
                </View>
              );
            })}
          </View>
        )}

        {/* Empty State */}
        {!loadingScores && submissions.length === 0 && selectedBranch && (
          <View style={styles.emptyState}>
            <Text style={{ fontSize: 24, color: Colors.textDisabled }}>📊</Text>
            <Text style={styles.emptyTitle}>No Submissions Found</Text>
            <Text style={styles.emptySubtitle}>
              No assessment submissions found for the selected filters. Try selecting a different store, form, or time period.
            </Text>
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
  chipTextActive: { color: '#fff' },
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
  storeBannerText: { fontSize: 14, fontWeight: '600', color: Colors.primary, flex: 1 },
  countBadge: { fontSize: 12, fontWeight: '700', color: Colors.primary, backgroundColor: Colors.primary + '20', paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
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
  empNameRow: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 4 },
  empName: { fontSize: 15, fontWeight: '600', color: Colors.textPrimary },
  empMeta: { fontSize: 11, color: Colors.textSecondary, marginTop: 2 },
  formTitle: { fontSize: 11, color: Colors.primary, marginBottom: 8, fontWeight: '500' },
  statusBadgeSmall: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6 },
  statusBadgeText: { fontSize: 9, fontWeight: '700' },
  scoresRow: { flexDirection: 'row', gap: 8, marginBottom: 10 },
  scoreBox: { flex: 1, alignItems: 'center', paddingVertical: 6, borderRadius: 8, backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border },
  scoreLabel: { fontSize: 9, color: Colors.textSecondary, marginBottom: 2 },
  scoreValue: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  progressContainer: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  progressTrack: { flex: 1, height: 8, borderRadius: 4, backgroundColor: Colors.border, overflow: 'hidden' },
  progressFill: { height: '100%', borderRadius: 4 },
  pctText: { fontSize: 14, fontWeight: '800', width: 55, textAlign: 'right' },
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
  verticalFilterContainer: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    marginBottom: 16,
    maxHeight: 200,
    overflow: 'hidden',
  },
  verticalOption: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  verticalOptionActive: {
    backgroundColor: Colors.primary + '15',
  },
  verticalOptionText: {
    fontSize: 14,
    color: Colors.textPrimary,
    flex: 1,
  },
  verticalOptionTextActive: {
    color: Colors.primary,
    fontWeight: '600',
  },
  checkMark: {
    fontSize: 16,
    color: Colors.primary,
    fontWeight: '700',
    marginLeft: 8,
  },
  monthYearRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    marginBottom: 16,
  },
  yearSelector: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingVertical: 8,
  },
});
