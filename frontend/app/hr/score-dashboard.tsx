import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  RefreshControl,
  Modal,
  TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { formAPI, branchAPI, scoresAPI, api } from '../../services/api';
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

// Dropdown Component
const Dropdown = ({ 
  label, 
  value, 
  options, 
  onSelect, 
  placeholder = 'Select...' 
}: {
  label: string;
  value: string;
  options: { label: string; value: any }[];
  onSelect: (value: any) => void;
  placeholder?: string;
}) => {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <View style={styles.dropdownContainer}>
      <Text style={styles.dropdownLabel}>{label}</Text>
      <TouchableOpacity 
        style={styles.dropdownButton} 
        onPress={() => setIsOpen(true)}
        activeOpacity={0.7}
      >
        <Text style={styles.dropdownButtonText} numberOfLines={1}>
          {value || placeholder}
        </Text>
        <Ionicons name="chevron-down" size={18} color={Colors.textSecondary} />
      </TouchableOpacity>

      <Modal
        visible={isOpen}
        transparent={true}
        animationType="fade"
        onRequestClose={() => setIsOpen(false)}
      >
        <TouchableOpacity 
          style={styles.modalOverlay} 
          activeOpacity={1} 
          onPress={() => setIsOpen(false)}
        >
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{label}</Text>
              <TouchableOpacity onPress={() => setIsOpen(false)}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            <ScrollView style={styles.modalList} showsVerticalScrollIndicator={true}>
              {options.map((option, index) => (
                <TouchableOpacity
                  key={index}
                  style={[
                    styles.modalOption,
                    value === option.label && styles.modalOptionActive
                  ]}
                  onPress={() => {
                    onSelect(option.value);
                    setIsOpen(false);
                  }}
                >
                  <Text style={[
                    styles.modalOptionText,
                    value === option.label && styles.modalOptionTextActive
                  ]}>
                    {option.label}
                  </Text>
                  {value === option.label && (
                    <Ionicons name="checkmark" size={20} color={Colors.primary} />
                  )}
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        </TouchableOpacity>
      </Modal>
    </View>
  );
};

// Searchable Dropdown Component (for Employee filter)
const SearchableDropdown = ({ 
  label, 
  value, 
  options, 
  onSelect, 
  placeholder = 'Select...' 
}: {
  label: string;
  value: string;
  options: { label: string; value: any; subtitle?: string }[];
  onSelect: (value: any) => void;
  placeholder?: string;
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [searchText, setSearchText] = useState('');

  const filteredOptions = options.filter(opt => 
    opt.label.toLowerCase().includes(searchText.toLowerCase()) ||
    (opt.subtitle && opt.subtitle.toLowerCase().includes(searchText.toLowerCase()))
  );

  return (
    <View style={styles.dropdownContainer}>
      <Text style={styles.dropdownLabel}>{label}</Text>
      <TouchableOpacity 
        style={styles.dropdownButton} 
        onPress={() => setIsOpen(true)}
        activeOpacity={0.7}
      >
        <Text style={styles.dropdownButtonText} numberOfLines={1}>
          {value || placeholder}
        </Text>
        <Ionicons name="chevron-down" size={18} color={Colors.textSecondary} />
      </TouchableOpacity>

      <Modal
        visible={isOpen}
        transparent={true}
        animationType="fade"
        onRequestClose={() => { setIsOpen(false); setSearchText(''); }}
      >
        <TouchableOpacity 
          style={styles.modalOverlay} 
          activeOpacity={1} 
          onPress={() => { setIsOpen(false); setSearchText(''); }}
        >
          <View style={[styles.modalContent, { maxHeight: '80%' }]}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{label}</Text>
              <TouchableOpacity onPress={() => { setIsOpen(false); setSearchText(''); }}>
                <Ionicons name="close" size={24} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
            
            {/* Search Input */}
            <View style={styles.searchContainer}>
              <Ionicons name="search" size={18} color={Colors.textSecondary} />
              <TextInput
                style={styles.searchInput}
                placeholder="Search employee..."
                placeholderTextColor={Colors.textDisabled}
                value={searchText}
                onChangeText={setSearchText}
                autoFocus={true}
              />
              {searchText.length > 0 && (
                <TouchableOpacity onPress={() => setSearchText('')}>
                  <Ionicons name="close-circle" size={18} color={Colors.textSecondary} />
                </TouchableOpacity>
              )}
            </View>
            
            <ScrollView style={styles.modalList} showsVerticalScrollIndicator={true}>
              {filteredOptions.length === 0 ? (
                <View style={{ padding: 20, alignItems: 'center' }}>
                  <Ionicons name="search-outline" size={32} color={Colors.textDisabled} />
                  <Text style={{ color: Colors.textSecondary, marginTop: 8 }}>No employees found</Text>
                </View>
              ) : (
                filteredOptions.map((option, index) => (
                  <TouchableOpacity
                    key={index}
                    style={[
                      styles.modalOption,
                      value === option.label && styles.modalOptionActive
                    ]}
                    onPress={() => {
                      onSelect(option.value);
                      setIsOpen(false);
                      setSearchText('');
                    }}
                  >
                    <View style={{ flex: 1 }}>
                      <Text style={[
                        styles.modalOptionText,
                        value === option.label && styles.modalOptionTextActive
                      ]}>
                        {option.label}
                      </Text>
                      {option.subtitle && (
                        <Text style={{ fontSize: 11, color: Colors.textSecondary, marginTop: 2 }}>
                          {option.subtitle}
                        </Text>
                      )}
                    </View>
                    {value === option.label && (
                      <Ionicons name="checkmark" size={20} color={Colors.primary} />
                    )}
                  </TouchableOpacity>
                ))
              )}
            </ScrollView>
          </View>
        </TouchableOpacity>
      </Modal>
    </View>
  );
};

export default function ScoreDashboard() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [forms, setForms] = useState<any[]>([]);
  const [branches, setBranches] = useState<any[]>([]);
  const [employees, setEmployees] = useState<any[]>([]);
  const [selectedForm, setSelectedForm] = useState<any>(null);
  const [selectedBranch, setSelectedBranch] = useState<any>(null);
  const [selectedEmployee, setSelectedEmployee] = useState<any>(null);
  const [selectedMonth, setSelectedMonth] = useState<number | null>(null);
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [submissions, setSubmissions] = useState<any[]>([]);
  const [loadingScores, setLoadingScores] = useState(false);

  useEffect(() => { loadInitialData(); }, []);

  useEffect(() => {
    if (selectedBranch) {
      loadSubmissions();
      loadEmployees();
    }
  }, [selectedForm, selectedBranch, selectedMonth, selectedYear]);

  // Reload submissions when employee filter changes
  useEffect(() => {
    if (selectedBranch) {
      loadSubmissions();
    }
  }, [selectedEmployee]);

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

      if (user?.role === 'director' && user?.branch_id) {
        const userBranch = allBranches.find((b: any) => b.branch_id === user.branch_id);
        if (userBranch) setSelectedBranch(userBranch);
      } else {
        setSelectedBranch(allBranches[0]);
      }
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadEmployees = async () => {
    try {
      const res = await api.get('/users');
      let emps = (res.data || []).filter((u: any) => u.is_active !== false);
      
      // Filter by branch if not "ALL"
      if (selectedBranch && selectedBranch.branch_id !== 'ALL') {
        emps = emps.filter((u: any) => u.branch_id === selectedBranch.branch_id);
      }
      
      setEmployees(emps);
    } catch (error) {
      console.error('Error loading employees:', error);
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
      let data = res.data || [];
      
      // Filter by selected employee if any
      if (selectedEmployee) {
        data = data.filter((sub: any) => sub.employee_id === selectedEmployee.employee_id);
      }
      
      setSubmissions(data);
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

  // Build dropdown options
  const formOptions = [
    { label: 'All Forms', value: null },
    ...forms.map(f => ({ label: f.title, value: f }))
  ];

  const branchOptions = branches.map(b => ({ label: b.name, value: b }));

  const monthOptions = [
    { label: 'All Months', value: null },
    ...MONTHS.map((m, i) => ({ label: m, value: i + 1 }))
  ];

  const employeeOptions = [
    { label: 'All Employees', value: null, subtitle: `${employees.length} employees in selected branch` },
    ...employees.map(e => ({ 
      label: `${e.name} (${e.employee_id})`, 
      value: e,
      subtitle: `${e.role?.charAt(0).toUpperCase() + e.role?.slice(1) || ''} • ${e.branch_id || ''}`
    }))
  ];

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
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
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
        {/* Filters Row */}
        <View style={styles.filtersContainer}>
          {/* Form Dropdown */}
          <View style={{ flex: 1 }}>
            <Dropdown
              label="Form"
              value={selectedForm?.title || 'All Forms'}
              options={formOptions}
              onSelect={setSelectedForm}
              placeholder="Select Form"
            />
          </View>

          {/* Store Dropdown - Only for non-directors */}
          {!isDirector && (
            <View style={{ flex: 1 }}>
              <Dropdown
                label="Store"
                value={selectedBranch?.name || 'Select Store'}
                options={branchOptions}
                onSelect={setSelectedBranch}
                placeholder="Select Store"
              />
            </View>
          )}
        </View>

        {/* Month and Year Row */}
        <View style={styles.filtersContainer}>
          <View style={{ flex: 1 }}>
            <Dropdown
              label="Month"
              value={selectedMonth ? MONTHS[selectedMonth - 1] : 'All Months'}
              options={monthOptions}
              onSelect={setSelectedMonth}
              placeholder="Select Month"
            />
          </View>
          
          <View style={{ flex: 1 }}>
            <Text style={styles.dropdownLabel}>Year</Text>
            <View style={styles.yearSelector}>
              <TouchableOpacity onPress={() => setSelectedYear(y => y - 1)} style={styles.yearBtn}>
                <Ionicons name="chevron-back" size={20} color={Colors.textPrimary} />
              </TouchableOpacity>
              <Text style={styles.yearText}>{selectedYear}</Text>
              <TouchableOpacity onPress={() => setSelectedYear(y => y + 1)} style={styles.yearBtn}>
                <Ionicons name="chevron-forward" size={20} color={Colors.textPrimary} />
              </TouchableOpacity>
            </View>
          </View>
        </View>

        {/* Employee Filter - Searchable */}
        <View style={{ marginBottom: 12 }}>
          <SearchableDropdown
            label="Employee (Optional)"
            value={selectedEmployee ? `${selectedEmployee.name} (${selectedEmployee.employee_id})` : 'All Employees'}
            options={employeeOptions}
            onSelect={(val) => setSelectedEmployee(val)}
            placeholder="Search employee..."
          />
        </View>

        {/* Results Summary */}
        {selectedBranch && (
          <View style={styles.storeBanner}>
            <Ionicons name="stats-chart" size={20} color={Colors.primary} />
            <Text style={styles.storeBannerText}>
              {selectedBranch.name} {selectedMonth ? `• ${MONTHS[selectedMonth - 1]}` : ''} {selectedYear}
            </Text>
            <Text style={styles.countBadge}>{submissions.length}</Text>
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
            <Ionicons name="document-text-outline" size={48} color={Colors.textDisabled} />
            <Text style={styles.emptyTitle}>No Submissions Found</Text>
            <Text style={styles.emptySubtitle}>
              No assessment submissions found for the selected filters.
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
  backBtn: { 
    width: 40, height: 40, alignItems: 'center', justifyContent: 'center',
    borderRadius: 20, backgroundColor: Colors.background,
  },
  headerTitle: { fontSize: 18, fontWeight: '700', color: Colors.textPrimary },
  content: { flex: 1, padding: 16 },
  
  // Filters
  filtersContainer: { flexDirection: 'row', gap: 12, marginBottom: 12 },
  dropdownContainer: { marginBottom: 4 },
  dropdownLabel: { 
    fontSize: 12, fontWeight: '600', color: Colors.textSecondary, 
    marginBottom: 6, textTransform: 'uppercase', letterSpacing: 0.5 
  },
  dropdownButton: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground, borderRadius: 10,
    borderWidth: 1, borderColor: Colors.border,
    paddingHorizontal: 14, paddingVertical: 12,
  },
  dropdownButtonText: { 
    fontSize: 14, color: Colors.textPrimary, fontWeight: '500', flex: 1, marginRight: 8 
  },
  
  // Modal
  modalOverlay: {
    flex: 1, backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'center', alignItems: 'center', padding: 20,
  },
  modalContent: {
    backgroundColor: Colors.cardBackground, borderRadius: 16,
    width: '100%', maxWidth: 400, maxHeight: '70%',
    overflow: 'hidden',
  },
  modalHeader: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 14,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  modalTitle: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  modalList: { maxHeight: 400 },
  modalOption: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    paddingHorizontal: 16, paddingVertical: 14,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  modalOptionActive: { backgroundColor: Colors.primary + '10' },
  modalOptionText: { fontSize: 15, color: Colors.textPrimary },
  modalOptionTextActive: { color: Colors.primary, fontWeight: '600' },
  
  // Search Container
  searchContainer: {
    flexDirection: 'row', alignItems: 'center', gap: 10,
    paddingHorizontal: 14, paddingVertical: 10,
    backgroundColor: Colors.background, borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  searchInput: {
    flex: 1, fontSize: 15, color: Colors.textPrimary, paddingVertical: 6,
  },
  
  // Year Selector
  yearSelector: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    backgroundColor: Colors.cardBackground, borderRadius: 10,
    borderWidth: 1, borderColor: Colors.border,
    paddingVertical: 8, paddingHorizontal: 4,
  },
  yearBtn: {
    width: 36, height: 36, alignItems: 'center', justifyContent: 'center',
    borderRadius: 18, backgroundColor: Colors.background,
  },
  yearText: { fontSize: 16, fontWeight: '700', color: Colors.textPrimary },
  
  // Results
  storeBanner: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: Colors.primary + '10', borderRadius: 10, padding: 12, marginBottom: 16,
    borderWidth: 1, borderColor: Colors.primary + '25',
  },
  storeBannerText: { fontSize: 14, fontWeight: '600', color: Colors.primary, flex: 1 },
  countBadge: { 
    fontSize: 14, fontWeight: '700', color: Colors.primary, 
    backgroundColor: Colors.primary + '20', paddingHorizontal: 12, paddingVertical: 4, borderRadius: 12 
  },
  
  // Leaderboard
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
  scoreBox: { 
    flex: 1, alignItems: 'center', paddingVertical: 6, borderRadius: 8, 
    backgroundColor: Colors.background, borderWidth: 1, borderColor: Colors.border 
  },
  scoreLabel: { fontSize: 9, color: Colors.textSecondary, marginBottom: 2 },
  scoreValue: { fontSize: 14, fontWeight: '700', color: Colors.textPrimary },
  progressContainer: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  progressTrack: { flex: 1, height: 8, borderRadius: 4, backgroundColor: Colors.border, overflow: 'hidden' },
  progressFill: { height: '100%', borderRadius: 4 },
  pctText: { fontSize: 14, fontWeight: '800', width: 55, textAlign: 'right' },
  
  // Empty
  emptyState: { alignItems: 'center', paddingVertical: 40 },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: Colors.textPrimary, marginTop: 12 },
  emptySubtitle: { fontSize: 13, color: Colors.textSecondary, textAlign: 'center', marginTop: 6, maxWidth: 280 },
});
